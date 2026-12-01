"""Invention Memory, hybrid sqlite-vec + FTS5 retrieval, recall_invention, and cache-safe prompt assembly."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Callable

import sqlite_vec

from inventit.adapters.embeddings import cosine_similarity_from_l2, embed_text
from inventit.config import Settings

MEMORY_KINDS = (
    "distinction",
    "rejection",
    "drift_correction",
    "rationale",
    "video_grounding",
)

GUARDRAIL_KINDS = ("drift_correction", "rejection", "distinction")
MECHANISM_KINDS = ("rationale", "video_grounding")
RECALL_SCOPES = ("guardrails", "mechanism", "comparisons", "chat", "verdict", "all_invention")

DEDUP_COSINE_THRESHOLD = 0.88
HYBRID_MIN_SCORE = 0.18
LEXICAL_MIN_SCORE = 0.15
GUARD_PRIORITY_BOOST = 0.08

EmbedFn = Callable[[str], list[float] | None]

# Exact contract from docs/invention-memory.md Section 8
REASONING_ANCHOR_PROTOCOL = """INVENTION ANCHOR PROTOCOL:
1. You are working on ONE novel invention that does not exist in your training weights.
   Never complete missing details from the nearest familiar product, patent, or industry norm.
2. AUTHORITY ORDER:
   (a) Confirmed Spec entries in <invention_identity> are current truth.
   (b) <invention_guardrails> list rejected branches, caught drift, and distinctions from lookalikes. Do not re-propose rejected branches unless the inventor explicitly asks to reopen them.
   (c) <external_comparison> records describe OTHER people's patents or products—never copy their parts, buyers, or claims into this invention.
   (d) Chat history and unconfirmed assumptions are discussion/hypotheses, not confirmed spec.
3. BEFORE ASSUMING: If you are uncertain about a mechanism detail, power source, material, dimension, target user, or whether an idea was already rejected, call `recall_invention` before committing to your answer.
4. UNKNOWN STAYS UNKNOWN: If `recall_invention` returns NO_RECORD_IN_INVENTION and the Confirmed Spec does not state it, keep it unknown, ask in chat, or surface it under Likely Troubles & Unknowns. Never state an unconfirmed guess as a fact about the invention."""

# Exact Responses API function tool definition from docs/invention-memory.md Section 4.2
RECALL_INVENTION_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "recall_invention",
    "description": (
        "Look up this invention's rejected branches, distinctions from lookalikes, "
        "mechanism rationales, video kinematics, comparison cards, or viability verdict & criteria evaluations BEFORE assuming "
        "a part, material, power source, buyer, or claim."
    ),
    "strict": True,
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Specific part, constraint, mechanism question, or patent/product identifier.",
            },
            "scope": {
                "type": "string",
                "enum": list(RECALL_SCOPES),
            },
        },
        "required": ["query", "scope"],
        "additionalProperties": False,
    },
}

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "what",
        "how",
        "why",
        "does",
        "did",
        "have",
        "has",
        "had",
        "into",
        "about",
        "any",
        "our",
        "your",
        "can",
        "will",
        "not",
        "use",
        "used",
        "using",
    }
)


def format_no_record_miss(query: str) -> str:
    """Explicit miss rule (docs/invention-memory.md Section 4.2)."""
    clean_q = query.strip()
    return (
        f'NO_RECORD_IN_INVENTION: No confirmed entry, rejection, or rationale matched "{clean_q}".\n'
        "Do not fill the gap from a familiar product. Treat it as an open unknown, ask the inventor, "
        "or list it under Likely Troubles & Unknowns."
    )


def _resolve_embed_fn(settings: Settings | None, embed_fn: EmbedFn | None) -> EmbedFn:
    if embed_fn is not None:
        return embed_fn
    if settings is not None:
        return lambda text: embed_text(settings, text)
    return lambda _text: None


def _extract_search_tokens(query: str, *, max_tokens: int = 16) -> list[str]:
    tokens: list[str] = []
    seen: set[str] = set()
    for match in _TOKEN_RE.finditer(query):
        tok = match.group(0)
        low = tok.lower()
        if len(low) < 2 and not low.isdigit():
            continue
        if low in _STOPWORDS:
            continue
        if low not in seen:
            seen.add(low)
            tokens.append(low)
        if len(tokens) >= max_tokens:
            break
    # If every word was a stopword/short token, keep raw alphanumeric tokens
    if not tokens:
        for match in _TOKEN_RE.finditer(query):
            low = match.group(0).lower()
            if low and low not in seen:
                seen.add(low)
                tokens.append(low)
            if len(tokens) >= max_tokens:
                break
    return tokens


def build_fts5_match_expr(query: str) -> str | None:
    """Build an injection-safe FTS5 OR expression from arbitrary user/model queries."""
    tokens = _extract_search_tokens(query)
    if not tokens:
        return None
    return " OR ".join(f'"{t}"' for t in tokens)


def supersede_memory_rows(
    conn: sqlite3.Connection,
    memory_ids: list[str],
    *,
    new_version: int,
    superseded_by_id: str | None = None,
) -> None:
    """Flip active memory rows to superseded and remove them from active vector/FTS indices."""
    if not memory_ids:
        return
    for mem_id in memory_ids:
        conn.execute(
            """
            UPDATE memory_items
            SET status = 'superseded',
                superseded_version = ?,
                superseded_by_id = COALESCE(?, superseded_by_id)
            WHERE id = ? AND status = 'active'
            """,
            (new_version, superseded_by_id, mem_id),
        )
        conn.execute("DELETE FROM fts_memory_items WHERE memory_id = ?", (mem_id,))
        conn.execute("DELETE FROM vec_memory_items WHERE memory_id = ?", (mem_id,))


def supersede_memory_for_spec_entry(
    conn: sqlite3.Connection,
    spec_entry_id: str,
    new_version: int,
    *,
    superseded_by_id: str | None = None,
) -> list[str]:
    """Retire all active memory rows linked to a Spec entry before it is edited, replaced, or deleted."""
    rows = conn.execute(
        "SELECT id FROM memory_items WHERE spec_entry_id = ? AND status = 'active'",
        (spec_entry_id,),
    ).fetchall()
    ids = [r["id"] for r in rows]
    supersede_memory_rows(conn, ids, new_version=new_version, superseded_by_id=superseded_by_id)
    return ids


def write_memory_item(
    conn: sqlite3.Connection,
    *,
    mem_id: str,
    invention_id: str,
    kind: str,
    summary_text: str,
    detail: dict[str, Any],
    source_type: str,
    version: int,
    now: str,
    spec_entry_id: str | None = None,
    asset_id: str | None = None,
    supersedes_ids: list[str] | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Write an active memory record, deduplicating >0.88 cosine matches and indexing into FTS5 + sqlite-vec."""
    if kind not in MEMORY_KINDS:
        raise ValueError(f"Unsupported memory kind '{kind}'.")
    clean_summary = summary_text.strip()
    if not clean_summary:
        raise ValueError("Memory summary_text cannot be empty.")

    embedder = _resolve_embed_fn(settings, embed_fn)
    vec = embedder(clean_summary)

    # Local deduplication on write (docs/invention-memory.md Section 6 rule 4):
    # Check active rows of the same (invention_id, kind) that are unlinked or share the same spec_entry_id.
    dedup_retired: list[str] = []
    if vec is not None:
        vec_hits = conn.execute(
            """
            SELECT memory_id, distance
            FROM vec_memory_items
            WHERE embedding MATCH ? AND k = 10 AND invention_id = ?
            """,
            (sqlite_vec.serialize_float32(vec), invention_id),
        ).fetchall()
        for vh in vec_hits:
            cos_sim = cosine_similarity_from_l2(vh["distance"])
            if cos_sim <= DEDUP_COSINE_THRESHOLD:
                continue
            cand = conn.execute(
                """
                SELECT id, kind, status, spec_entry_id
                FROM memory_items
                WHERE id = ? AND invention_id = ? AND status = 'active'
                """,
                (vh["memory_id"], invention_id),
            ).fetchone()
            if cand and cand["kind"] == kind:
                if cand["spec_entry_id"] is None or cand["spec_entry_id"] == spec_entry_id:
                    dedup_retired.append(cand["id"])
    else:
        # Exact normalized text deduplication when Ollama embeddings are offline
        norm_new = " ".join(clean_summary.lower().split())
        active_same = conn.execute(
            """
            SELECT id, summary_text, spec_entry_id
            FROM memory_items
            WHERE invention_id = ? AND kind = ? AND status = 'active'
            """,
            (invention_id, kind),
        ).fetchall()
        for row in active_same:
            if row["spec_entry_id"] is None or row["spec_entry_id"] == spec_entry_id:
                if " ".join(str(row["summary_text"]).lower().split()) == norm_new:
                    dedup_retired.append(row["id"])

    if dedup_retired:
        supersede_memory_rows(conn, dedup_retired, new_version=version, superseded_by_id=mem_id)

    if supersedes_ids:
        conn.execute(
            f"UPDATE memory_items SET superseded_by_id = ? WHERE id IN ({','.join('?' for _ in supersedes_ids)})",
            (mem_id, *supersedes_ids),
        )

    conn.execute(
        """
        INSERT INTO memory_items (
            id, invention_id, kind, status, summary_text, detail_json,
            source_type, spec_entry_id, asset_id, created_version, created_at
        )
        VALUES (?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            mem_id,
            invention_id,
            kind,
            clean_summary,
            json.dumps(detail),
            source_type,
            spec_entry_id,
            asset_id,
            version,
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO fts_memory_items (memory_id, invention_id, kind, summary_text)
        VALUES (?, ?, ?, ?)
        """,
        (mem_id, invention_id, kind, clean_summary),
    )
    if vec is not None:
        conn.execute(
            """
            INSERT OR REPLACE INTO vec_memory_items (memory_id, invention_id, embedding)
            VALUES (?, ?, ?)
            """,
            (mem_id, invention_id, sqlite_vec.serialize_float32(vec)),
        )

    return {
        "id": mem_id,
        "kind": kind,
        "embedded": vec is not None,
        "dedup_superseded_ids": dedup_retired,
    }


def index_conversation_turn(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    turn_id: str,
    text: str,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> bool:
    """Embed a conversation message into vec_conversation_turns when local Ollama is available."""
    embedder = _resolve_embed_fn(settings, embed_fn)
    vec = embedder(text)
    if vec is None:
        return False
    conn.execute("DELETE FROM vec_conversation_turns WHERE turn_id = ?", (turn_id,))
    conn.execute(
        """
        INSERT INTO vec_conversation_turns (turn_id, invention_id, embedding)
        VALUES (?, ?, ?)
        """,
        (turn_id, invention_id, sqlite_vec.serialize_float32(vec)),
    )
    return True


def search_memory_items(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    query: str,
    kinds: tuple[str, ...] | None = None,
    limit: int = 5,
    min_score: float | None = None,
    apply_guard_boost: bool = True,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Hybrid search (0.70 * sqlite-vec + 0.30 * FTS5 + kind_boost) strictly inside one invention_id."""
    embedder = _resolve_embed_fn(settings, embed_fn)
    query_vec = embedder(query)
    mode = "hybrid" if query_vec is not None else "lexical_only"

    vec_scores: dict[str, float] = {}
    if query_vec is not None:
        vec_rows = conn.execute(
            """
            SELECT memory_id, distance
            FROM vec_memory_items
            WHERE embedding MATCH ? AND k = 24 AND invention_id = ?
            """,
            (sqlite_vec.serialize_float32(query_vec), invention_id),
        ).fetchall()
        for r in vec_rows:
            vec_scores[r["memory_id"]] = cosine_similarity_from_l2(r["distance"])

    fts_scores: dict[str, float] = {}
    match_expr = build_fts5_match_expr(query)
    if match_expr:
        fts_rows = conn.execute(
            """
            SELECT memory_id, -bm25(fts_memory_items) AS raw_bm25
            FROM fts_memory_items
            WHERE fts_memory_items MATCH ? AND invention_id = ?
            LIMIT 24
            """,
            (match_expr, invention_id),
        ).fetchall()
        max_bm25 = max((max(0.0, float(r["raw_bm25"] or 0.0)) for r in fts_rows), default=0.0)
        for r in fts_rows:
            raw = max(0.0, float(r["raw_bm25"] or 0.0))
            if max_bm25 > 0.0:
                # Smoothly normalize BM25 into (0, 1] while preserving multi-term separation
                fts_scores[r["memory_id"]] = min(1.0, 0.5 * (raw / max_bm25) + 0.5 * (raw / (raw + 1.5)))

    candidate_ids = list(set(vec_scores.keys()) | set(fts_scores.keys()))
    if not candidate_ids:
        return {"mode": mode, "items": []}

    placeholders = ",".join("?" for _ in candidate_ids)
    params: list[Any] = [invention_id, *candidate_ids]
    kind_clause = ""
    if kinds:
        kind_placeholders = ",".join("?" for _ in kinds)
        kind_clause = f" AND kind IN ({kind_placeholders})"
        params.extend(kinds)

    rows = conn.execute(
        f"""
        SELECT *
        FROM memory_items
        WHERE invention_id = ?
          AND status = 'active'
          AND id IN ({placeholders})
          {kind_clause}
        """,
        params,
    ).fetchall()

    threshold = min_score if min_score is not None else (HYBRID_MIN_SCORE if mode == "hybrid" else LEXICAL_MIN_SCORE)
    scored: list[dict[str, Any]] = []
    for row in rows:
        mid = row["id"]
        cos = vec_scores.get(mid, 0.0)
        bm25 = fts_scores.get(mid, 0.0)
        boost = (
            GUARD_PRIORITY_BOOST
            if apply_guard_boost and row["kind"] in ("drift_correction", "rejection")
            else 0.0
        )
        if mode == "hybrid":
            score = 0.70 * cos + 0.30 * bm25 + boost
        else:
            if bm25 <= 0.0:
                continue
            score = bm25 + boost

        if score < threshold:
            continue

        item = dict(row)
        try:
            item["detail"] = json.loads(item.pop("detail_json", "{}") or "{}")
        except json.JSONDecodeError:
            item["detail"] = {}
        item["score"] = round(score, 4)
        item["vec_similarity"] = round(cos, 4) if mode == "hybrid" else None
        item["fts_score"] = round(bm25, 4)
        scored.append(item)

    scored.sort(key=lambda x: (-x["score"], x["created_at"]))
    return {"mode": mode, "items": scored[:limit]}


def build_identity_frame(conn: sqlite3.Connection, invention_id: str) -> dict[str, Any]:
    """Deterministically assemble <invention_identity> by primary key (never vector search)."""
    inv = conn.execute("SELECT * FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    rows = conn.execute(
        """
        SELECT id, block, text, reason
        FROM spec_entries
        WHERE invention_id = ?
          AND status = 'confirmed'
          AND block IN ('concept_mechanism', 'how_it_differs', 'key_constraints')
        ORDER BY created_at ASC, id ASC
        """,
        (invention_id,),
    ).fetchall()

    by_block: dict[str, list[sqlite3.Row]] = {
        "concept_mechanism": [],
        "how_it_differs": [],
        "key_constraints": [],
    }
    for r in rows:
        by_block[r["block"]].append(r)

    def _fmt_entries(entries: list[sqlite3.Row]) -> str:
        if not entries:
            return "  - (None confirmed yet — treat as open unknown; do not assume.)"
        lines: list[str] = []
        for e in entries:
            why = f" (Why: {e['reason']})" if e["reason"] else ""
            lines.append(f"  - [{e['id']}] {e['text']}{why}")
        return "\n".join(lines)

    xml_block = (
        f'<invention_identity invention_id="{inv["id"]}" spec_version="{inv["spec_version"]}">\n'
        f'Title: {inv["name"]}\n\n'
        f"1. Concept & mechanism (Confirmed):\n{_fmt_entries(by_block['concept_mechanism'])}\n\n"
        f"2. How it differs / Not this (Confirmed):\n{_fmt_entries(by_block['how_it_differs'])}\n\n"
        f"3. Key constraints (Confirmed):\n{_fmt_entries(by_block['key_constraints'])}\n"
        f"</invention_identity>"
    )
    return {
        "invention_id": inv["id"],
        "name": inv["name"],
        "spec_version": int(inv["spec_version"]),
        "identity_xml": xml_block,
    }


def build_front_instructions(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    step_instructions: str,
) -> dict[str, Any]:
    """Assemble the static cacheable prefix: Reasoning Anchor Protocol + Identity Frame + Step Contract."""
    identity = build_identity_frame(conn, invention_id)
    instructions = (
        f"{REASONING_ANCHOR_PROTOCOL}\n\n"
        f"{identity['identity_xml']}\n\n"
        f"{step_instructions.strip()}"
    )
    return {
        "instructions": instructions,
        "spec_version": identity["spec_version"],
        "identity_xml": identity["identity_xml"],
    }


def _retrieve_older_exchanges(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    older_messages: list[dict[str, Any]],
    query: str,
    limit: int = 3,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> list[dict[str, Any]]:
    if not older_messages:
        return []

    by_id = {m["id"]: m for m in older_messages}
    embedder = _resolve_embed_fn(settings, embed_fn)
    query_vec = embedder(query)

    scored_ids: dict[str, float] = {}
    if query_vec is not None:
        vrows = conn.execute(
            """
            SELECT turn_id, distance
            FROM vec_conversation_turns
            WHERE embedding MATCH ? AND k = 12 AND invention_id = ?
            """,
            (sqlite_vec.serialize_float32(query_vec), invention_id),
        ).fetchall()
        for vr in vrows:
            if vr["turn_id"] in by_id:
                cos = cosine_similarity_from_l2(vr["distance"])
                if cos >= 0.25:
                    scored_ids[vr["turn_id"]] = 0.70 * cos

    tokens = _extract_search_tokens(query)
    if tokens:
        for m in older_messages:
            low_content = m["content"].lower()
            hits = sum(1 for t in tokens if t in low_content)
            if hits > 0:
                lex = min(1.0, hits / max(1, min(len(tokens), 4)))
                prev = scored_ids.get(m["id"], 0.0)
                scored_ids[m["id"]] = prev + (0.30 * lex if query_vec is not None else lex)

    ranked = sorted(scored_ids.items(), key=lambda kv: -kv[1])[:limit]
    return [by_id[mid] for mid, score in ranked if score >= 0.20]


def build_dynamic_turn_context(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    current_ask: str,
    step_type: str = "chat",
    extra_evidence_xml: str | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Assemble post-cache-boundary context: <invention_guardrails>, step evidence, 3-turn chat tail, and ask."""
    search_query = f"{step_type} {current_ask}".strip()

    guard_res = search_memory_items(
        conn,
        invention_id=invention_id,
        query=search_query,
        kinds=GUARDRAIL_KINDS,
        limit=3,
        apply_guard_boost=True,
        settings=settings,
        embed_fn=embed_fn,
    )
    mech_res = search_memory_items(
        conn,
        invention_id=invention_id,
        query=search_query,
        kinds=MECHANISM_KINDS,
        limit=2,
        apply_guard_boost=False,
        settings=settings,
        embed_fn=embed_fn,
    )

    guardrails = guard_res["items"]
    mechanisms = mech_res["items"]
    retrieval_mode = guard_res["mode"]

    guardrails_xml = ""
    if guardrails or mechanisms:
        lines = [f'<invention_guardrails retrieval_mode="{retrieval_mode}">']
        if guardrails:
            lines.append("Active boundaries & rejected branches (do not violate or re-propose):")
            for g in guardrails:
                lines.append(f"  - [{g['kind'].upper()}] {g['summary_text']}")
        if mechanisms:
            lines.append("Confirmed mechanism rationales & walkthrough kinematics:")
            for m in mechanisms:
                lines.append(f"  - [{m['kind'].upper()}] {m['summary_text']}")
        lines.append("</invention_guardrails>")
        guardrails_xml = "\n".join(lines)

    # Conversation history: last 3 turns (up to 6 messages) verbatim + up to 3 retrieved older messages
    chat_rows = conn.execute(
        """
        SELECT id, role, content, created_at
        FROM messages
        WHERE invention_id = ? AND role IN ('inventor', 'ember')
        ORDER BY created_at ASC, id ASC
        """,
        (invention_id,),
    ).fetchall()
    all_chat = [dict(r) for r in chat_rows]
    verbatim_tail = all_chat[-6:] if len(all_chat) > 6 else all_chat
    older_pool = all_chat[:-6] if len(all_chat) > 6 else []

    older_hits = _retrieve_older_exchanges(
        conn,
        invention_id=invention_id,
        older_messages=older_pool,
        query=current_ask,
        limit=3,
        settings=settings,
        embed_fn=embed_fn,
    )
    earlier_xml = ""
    if older_hits:
        elines = ['<earlier_discussion status="discussion_not_confirmed">']
        for om in older_hits:
            speaker = "Inventor" if om["role"] == "inventor" else "Ember"
            elines.append(f"  - [{speaker}] {om['content']}")
        elines.append("</earlier_discussion>")
        earlier_xml = "\n".join(elines)

    input_items: list[dict[str, Any]] = []
    dynamic_blocks = [b for b in (extra_evidence_xml, guardrails_xml, earlier_xml) if b]
    if dynamic_blocks:
        input_items.append(
            {
                "role": "developer",
                "content": "\n\n".join(dynamic_blocks),
            }
        )

    for m in verbatim_tail:
        input_items.append(
            {
                "role": "user" if m["role"] == "inventor" else "assistant",
                "content": m["content"],
            }
        )

    input_items.append({"role": "user", "content": current_ask})

    return {
        "input_items": input_items,
        "retrieval_mode": retrieval_mode,
        "guardrails_xml": guardrails_xml,
        "guardrail_ids": [g["id"] for g in guardrails] + [m["id"] for m in mechanisms],
        "verbatim_count": len(verbatim_tail),
        "retrieved_chat_count": len(older_hits),
    }


def _lexical_match_spec_entries(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    query: str,
    blocks: tuple[str, ...],
    limit: int = 4,
) -> list[dict[str, Any]]:
    tokens = _extract_search_tokens(query)
    if not tokens:
        return []
    placeholders = ",".join("?" for _ in blocks)
    rows = conn.execute(
        f"""
        SELECT id, block, status, text, reason
        FROM spec_entries
        WHERE invention_id = ?
          AND status IN ('confirmed', 'rejected')
          AND block IN ({placeholders})
        ORDER BY created_at DESC
        """,
        (invention_id, *blocks),
    ).fetchall()
    matched: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        haystack = f"{r['text']} {r['reason']}".lower()
        hits = sum(1 for t in tokens if t in haystack)
        if hits > 0:
            matched.append((hits, dict(r)))
    matched.sort(key=lambda x: -x[0])
    return [item for _, item in matched[:limit]]


def _search_comparisons(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT *
        FROM comparison_cards
        WHERE invention_id = ? AND archived = 0
        ORDER BY created_at DESC
        """,
        (invention_id,),
    ).fetchall()
    if not rows:
        return []
    tokens = _extract_search_tokens(query)
    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        card = dict(r)
        haystack = (
            f"{card['external_id_or_url']} {card['title']} "
            f"{card['shared_function']} {card['how_invention_differs']} {card['evidence_json']}"
        ).lower()
        hits = sum(1 for t in tokens if t in haystack) if tokens else 0
        if hits > 0:
            scored.append((hits, card))
    scored.sort(key=lambda x: -x[0])
    return [c for _, c in scored[:limit]]


def execute_recall_invention(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    query: str,
    scope: str = "all_invention",
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Execute mid-reasoning recall_invention strictly inside invention_id (docs/invention-memory.md 4.2)."""
    clean_query = (query or "").strip()
    norm_scope = scope if scope in RECALL_SCOPES else "all_invention"
    if not clean_query:
        miss = format_no_record_miss("")
        return {
            "query": "",
            "scope": norm_scope,
            "is_miss": True,
            "hit_count": 0,
            "retrieval_mode": "lexical_only",
            "tool_output": miss,
            "display_summary": miss,
            "hits": [],
        }

    sections: list[str] = []
    hits_meta: list[dict[str, Any]] = []
    retrieval_mode = "lexical_only"

    # 1. Guardrails scope
    if norm_scope in ("guardrails", "all_invention"):
        gres = search_memory_items(
            conn,
            invention_id=invention_id,
            query=clean_query,
            kinds=GUARDRAIL_KINDS,
            limit=4,
            apply_guard_boost=True,
            settings=settings,
            embed_fn=embed_fn,
        )
        retrieval_mode = gres["mode"]
        for item in gres["items"]:
            sections.append(f"[MEMORY:{item['kind'].upper()}] {item['summary_text']}")
            hits_meta.append({"layer": "memory", "id": item["id"], "kind": item["kind"], "text": item["summary_text"]})

        spec_guards = _lexical_match_spec_entries(
            conn,
            invention_id=invention_id,
            query=clean_query,
            blocks=("how_it_differs", "key_constraints", "rejected_paths"),
            limit=3,
        )
        seen_texts = {h["text"] for h in hits_meta}
        for sg in spec_guards:
            line = f"{sg['text']}" + (f" (Reason: {sg['reason']})" if sg["reason"] else "")
            if line not in seen_texts and sg["text"] not in seen_texts:
                sections.append(f"[SPEC:{sg['block'].upper()}:{sg['status'].upper()}] {line}")
                hits_meta.append({"layer": "spec", "id": sg["id"], "kind": sg["block"], "text": line})

    # 2. Mechanism & video kinematics scope
    if norm_scope in ("mechanism", "all_invention"):
        mres = search_memory_items(
            conn,
            invention_id=invention_id,
            query=clean_query,
            kinds=MECHANISM_KINDS,
            limit=4,
            apply_guard_boost=False,
            settings=settings,
            embed_fn=embed_fn,
        )
        if mres["mode"] == "hybrid":
            retrieval_mode = "hybrid"
        for item in mres["items"]:
            sections.append(f"[MEMORY:{item['kind'].upper()}] {item['summary_text']}")
            hits_meta.append({"layer": "memory", "id": item["id"], "kind": item["kind"], "text": item["summary_text"]})

        spec_mechs = _lexical_match_spec_entries(
            conn,
            invention_id=invention_id,
            query=clean_query,
            blocks=("concept_mechanism", "key_constraints"),
            limit=3,
        )
        seen_texts = {h["text"] for h in hits_meta}
        for sm in spec_mechs:
            line = f"{sm['text']}" + (f" (Why: {sm['reason']})" if sm["reason"] else "")
            if line not in seen_texts and sm["text"] not in seen_texts:
                sections.append(f"[SPEC:{sm['block'].upper()}:CONFIRMED] {line}")
                hits_meta.append({"layer": "spec", "id": sm["id"], "kind": sm["block"], "text": line})

    # 3. Isolated external comparisons scope (wrapped in <external_comparison> per Section 7.2)
    if norm_scope == "comparisons":
        cards = _search_comparisons(conn, invention_id=invention_id, query=clean_query, limit=4)
        for c in cards:
            comp_xml = (
                f'<external_comparison kind="{c["kind"]}" source="{c["external_id_or_url"]}">\n'
                f"  Title: {c['title']}\n"
                f"  Shared job: {c['shared_function']}\n"
                f"  Why THIS invention differs: {c['how_invention_differs']}\n"
                f"</external_comparison>"
            )
            sections.append(comp_xml)
            hits_meta.append(
                {
                    "layer": "comparison",
                    "id": c["id"],
                    "kind": c["kind"],
                    "text": f"{c['title']} ({c['external_id_or_url']}) — Differs: {c['how_invention_differs']}",
                }
            )

    # 4. Discussion history scope (labeled discussion_not_confirmed)
    if norm_scope in ("chat", "all_invention") and (norm_scope == "chat" or not hits_meta):
        chat_rows = conn.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE invention_id = ? AND role IN ('inventor', 'ember')
            ORDER BY created_at ASC
            """,
            (invention_id,),
        ).fetchall()
        chat_hits = _retrieve_older_exchanges(
            conn,
            invention_id=invention_id,
            older_messages=[dict(r) for r in chat_rows],
            query=clean_query,
            limit=3,
            settings=settings,
            embed_fn=embed_fn,
        )
        for ch in chat_hits:
            who = "Inventor" if ch["role"] == "inventor" else "Ember"
            snippet = ch["content"][:320] + ("…" if len(ch["content"]) > 320 else "")
            sections.append(f'[CHAT:discussion_not_confirmed:{who}] "{snippet}"')
            hits_meta.append({"layer": "chat", "id": ch["id"], "kind": "discussion_not_confirmed", "text": snippet})

    # 5. Viability verdict & assessment evaluations scope
    if norm_scope in ("verdict", "all_invention"):
        from inventit.topic_context import get_verdict_recall_items

        v_sections, v_hits = get_verdict_recall_items(conn, invention_id, clean_query)
        if v_sections:
            sections.extend(v_sections)
            hits_meta.extend(v_hits)

    if not sections:
        miss = format_no_record_miss(clean_query)
        return {
            "query": clean_query,
            "scope": norm_scope,
            "is_miss": True,
            "hit_count": 0,
            "retrieval_mode": retrieval_mode,
            "tool_output": miss,
            "display_summary": miss,
            "hits": [],
        }

    header = (
        f'RECALL_RESULT (invention_id="{invention_id}", scope="{norm_scope}", '
        f'mode="{retrieval_mode}", hits={len(sections)}):'
    )
    tool_output = header + "\n" + "\n".join(f"- {s}" for s in sections)
    display_lines = [f"{len(sections)} match{'es' if len(sections) != 1 else ''} ({retrieval_mode}):"]
    for h in hits_meta[:4]:
        display_lines.append(f"• [{h['kind']}] {h['text']}")
    return {
        "query": clean_query,
        "scope": norm_scope,
        "is_miss": False,
        "hit_count": len(sections),
        "retrieval_mode": retrieval_mode,
        "tool_output": tool_output,
        "display_summary": "\n".join(display_lines),
        "hits": hits_meta,
    }


def list_invention_memories(conn: sqlite3.Connection, invention_id: str) -> list[dict[str, Any]]:
    """Return active and superseded memory_items scoped to invention_id for inspection and debugging."""
    rows = conn.execute(
        """
        SELECT *
        FROM memory_items
        WHERE invention_id = ?
        ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, created_version DESC, created_at DESC
        """,
        (invention_id,),
    ).fetchall()
    items: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        try:
            item["detail"] = json.loads(item.pop("detail_json", "{}") or "{}")
        except json.JSONDecodeError:
            item["detail"] = {}
        items.append(item)
    return items
