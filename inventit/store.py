"""Scoped persistence for inventions, live specs, memory sync stubs, verdicts, and usage."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from inventit.config import Settings

SPEC_BLOCKS = (
    "concept_mechanism",
    "how_it_differs",
    "key_constraints",
    "rejected_paths",
)

# Contest deadline: December 2, 2026 at 9:00 PM ET (02:00 UTC Dec 3, 2026)
CONTEST_DEADLINE_UTC = datetime(2026, 12, 3, 2, 0, 0, tzinfo=timezone.utc)

# Muse Ember <=200K standard rates per 1M tokens (docs/structure.md)
UNCACHED_INPUT_RATE_PER_M = 0.10
CACHED_INPUT_RATE_PER_M = 0.004
OUTPUT_RATE_PER_M = 0.50


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def compute_ember_cost_usd(
    input_tokens: int | None,
    cached_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Compute exact response cost from returned token counts. Unknown counts stay None."""
    if input_tokens is None or output_tokens is None:
        return None
    cached = cached_tokens if cached_tokens is not None else 0
    uncached = max(0, input_tokens - cached)
    return (
        (uncached * UNCACHED_INPUT_RATE_PER_M / 1_000_000.0)
        + (cached * CACHED_INPUT_RATE_PER_M / 1_000_000.0)
        + (output_tokens * OUTPUT_RATE_PER_M / 1_000_000.0)
    )


def usage_summary(conn: sqlite3.Connection, settings: Settings, *, limit: int = 50) -> dict[str, Any]:
    totals_row = conn.execute(
        """
        SELECT
            COUNT(*) AS call_count,
            COALESCE(SUM(CASE WHEN cost_usd IS NOT NULL THEN cost_usd ELSE 0.0 END), 0.0) AS total_usd,
            COALESCE(SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END), 0) AS unknown_count,
            COALESCE(SUM(COALESCE(input_tokens, 0)), 0) AS total_input_tokens,
            COALESCE(SUM(COALESCE(cached_tokens, 0)), 0) AS total_cached_tokens,
            COALESCE(SUM(COALESCE(output_tokens, 0)), 0) AS total_output_tokens,
            COALESCE(SUM(COALESCE(reasoning_tokens, 0)), 0) AS total_reasoning_tokens
        FROM usage_events
        """
    ).fetchone()

    recent_rows = conn.execute(
        """
        SELECT u.*, i.name AS invention_name
        FROM usage_events u
        LEFT JOIN inventions i ON i.id = u.invention_id
        ORDER BY u.created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()

    now_utc = datetime.now(timezone.utc)
    in_contest_window = now_utc <= CONTEST_DEADLINE_UTC
    total_usd = float(totals_row["total_usd"] or 0.0)
    unknown_count = int(totals_row["unknown_count"] or 0)
    warn_active = bool(in_contest_window and total_usd >= settings.spend_warn_usd)

    return {
        "call_count": int(totals_row["call_count"] or 0),
        "total_usd": round(total_usd, 6),
        "incomplete": unknown_count > 0,
        "unknown_count": unknown_count,
        "total_input_tokens": int(totals_row["total_input_tokens"] or 0),
        "total_cached_tokens": int(totals_row["total_cached_tokens"] or 0),
        "total_output_tokens": int(totals_row["total_output_tokens"] or 0),
        "total_reasoning_tokens": int(totals_row["total_reasoning_tokens"] or 0),
        "threshold_usd": settings.spend_warn_usd,
        "in_contest_window": in_contest_window,
        "warn_active": warn_active,
        "events": [dict(r) for r in recent_rows],
    }


def record_usage_event(
    conn: sqlite3.Connection,
    *,
    invention_id: str | None,
    step_kind: str,
    model: str,
    response_id: str | None = None,
    input_tokens: int | None = None,
    cached_tokens: int | None = None,
    output_tokens: int | None = None,
    reasoning_tokens: int | None = None,
    failed: bool = False,
) -> dict[str, Any]:
    """Persist one Muse Ember API call into usage_events with exact or unknown cost."""
    cost_usd = None if failed else compute_ember_cost_usd(input_tokens, cached_tokens, output_tokens)
    if failed:
        status = "failed"
    elif cost_usd is None:
        status = "unknown_usage"
    else:
        status = "succeeded"

    event_id = new_id("usg")
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO usage_events (
            id, invention_id, step_kind, model, response_id,
            input_tokens, cached_tokens, output_tokens, reasoning_tokens,
            cost_usd, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            invention_id,
            step_kind,
            model,
            response_id,
            input_tokens,
            cached_tokens,
            output_tokens,
            reasoning_tokens,
            cost_usd,
            status,
            now,
        ),
    )
    conn.commit()
    return {
        "id": event_id,
        "step_kind": step_kind,
        "cost_usd": cost_usd,
        "status": status,
        "created_at": now,
    }


def _latest_assessment_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT a.*
        FROM assessments a
        INNER JOIN (
            SELECT invention_id, MAX(created_at) AS latest_created
            FROM assessments
            GROUP BY invention_id
        ) latest
            ON a.invention_id = latest.invention_id
           AND a.created_at = latest.latest_created
        """
    ).fetchall()
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        item["is_preliminary"] = bool(item["is_preliminary"])
        try:
            item["criteria"] = json.loads(item.pop("criteria_json", "{}") or "{}")
        except json.JSONDecodeError:
            item["criteria"] = {}
        result[item["invention_id"]] = item
    return result


def list_inventions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            i.*,
            (SELECT COUNT(*) FROM spec_entries s WHERE s.invention_id = i.id AND s.status = 'proposed') AS pending_proposals
        FROM inventions i
        ORDER BY i.updated_at DESC
        """
    ).fetchall()
    assessments = _latest_assessment_map(conn)

    items: list[dict[str, Any]] = []
    for row in rows:
        inv = dict(row)
        inv["latest_assessment"] = assessments.get(inv["id"])
        items.append(inv)

    # Sort rule (docs/screens.md & docs/rating.md):
    # High-confidence (>= 0.75) with a score sort first by potential_score DESC;
    # preliminary or unrated items stay visible below, ordered by updated_at DESC.
    def sort_key(item: dict[str, Any]) -> tuple[int, float, str]:
        ass = item.get("latest_assessment")
        if ass and not ass["is_preliminary"] and ass.get("potential_score") is not None:
            return (0, -float(ass["potential_score"]), item["updated_at"])
        return (1, 0.0, "")

    high_conf = [x for x in items if sort_key(x)[0] == 0]
    high_conf.sort(key=lambda x: (-float(x["latest_assessment"]["potential_score"]), x["updated_at"]))
    prelim_or_unrated = [x for x in items if sort_key(x)[0] == 1]
    return high_conf + prelim_or_unrated


def create_invention(conn: sqlite3.Connection, name: str, starter_sentence: str) -> dict[str, Any]:
    clean_name = name.strip()
    clean_sentence = starter_sentence.strip()
    if not clean_name:
        raise ValueError("Invention name is required.")
    if not clean_sentence:
        raise ValueError("A one-sentence description is required.")

    now = utc_now_iso()
    inv_id = new_id("inv")
    entry_id = new_id("spc")

    conn.execute(
        """
        INSERT INTO inventions (id, name, starter_sentence, spec_version, created_at, updated_at)
        VALUES (?, ?, ?, 1, ?, ?)
        """,
        (inv_id, clean_name, clean_sentence, now, now),
    )
    conn.execute(
        """
        INSERT INTO spec_entries (
            id, invention_id, block, status, text, reason, target_entry_id, source, spec_version, created_at, updated_at
        )
        VALUES (?, ?, 'concept_mechanism', 'confirmed', ?, '', NULL, 'inventor', 1, ?, ?)
        """,
        (entry_id, inv_id, clean_sentence, now, now),
    )
    conn.commit()
    detail = get_invention_detail(conn, inv_id)
    assert detail is not None
    return detail


def delete_invention(conn: sqlite3.Connection, invention_id: str) -> bool:
    # Clean up virtual tables explicitly since SQLite virtual tables don't participate in FK CASCADE
    conn.execute("DELETE FROM vec_memory_items WHERE invention_id = ?", (invention_id,))
    conn.execute("DELETE FROM fts_memory_items WHERE invention_id = ?", (invention_id,))
    conn.execute("DELETE FROM vec_conversation_turns WHERE invention_id = ?", (invention_id,))
    cur = conn.execute("DELETE FROM inventions WHERE id = ?", (invention_id,))
    conn.commit()
    return cur.rowcount > 0


def _bump_spec_version(conn: sqlite3.Connection, invention_id: str, now: str) -> int:
    conn.execute(
        "UPDATE inventions SET spec_version = spec_version + 1, updated_at = ? WHERE id = ?",
        (now, invention_id),
    )
    row = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not row:
        raise KeyError(f"Invention '{invention_id}' not found.")
    return int(row["spec_version"])


def _supersede_memory_for_spec_entry(conn: sqlite3.Connection, spec_entry_id: str, new_version: int) -> None:
    to_retire = conn.execute(
        "SELECT id FROM memory_items WHERE spec_entry_id = ? AND status = 'active'",
        (spec_entry_id,),
    ).fetchall()
    if not to_retire:
        return
    conn.execute(
        """
        UPDATE memory_items
        SET status = 'superseded', superseded_version = ?
        WHERE spec_entry_id = ? AND status = 'active'
        """,
        (new_version, spec_entry_id),
    )
    for r in to_retire:
        conn.execute("DELETE FROM fts_memory_items WHERE memory_id = ?", (r["id"],))


def _record_lexical_memory(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    kind: str,
    summary_text: str,
    detail: dict[str, Any],
    source_type: str,
    spec_entry_id: str | None,
    version: int,
    now: str,
) -> str:
    mem_id = new_id("mem")
    conn.execute(
        """
        INSERT INTO memory_items (
            id, invention_id, kind, status, summary_text, detail_json,
            source_type, spec_entry_id, asset_id, created_version, created_at
        )
        VALUES (?, ?, ?, 'active', ?, ?, ?, ?, NULL, ?, ?)
        """,
        (
            mem_id,
            invention_id,
            kind,
            summary_text,
            json.dumps(detail),
            source_type,
            spec_entry_id,
            version,
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO fts_memory_items (memory_id, invention_id, kind, summary_text)
        VALUES (?, ?, ?, ?)
        """,
        (mem_id, invention_id, kind, summary_text),
    )
    return mem_id


def add_spec_entry(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    block: str,
    text: str,
    reason: str = "",
) -> dict[str, Any]:
    if block not in SPEC_BLOCKS:
        raise ValueError(f"Invalid spec block '{block}'.")
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Spec entry text cannot be empty.")

    inv = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)
    status = "rejected" if block == "rejected_paths" else "confirmed"
    entry_id = new_id("spc")

    conn.execute(
        """
        INSERT INTO spec_entries (
            id, invention_id, block, status, text, reason, target_entry_id, source, spec_version, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, NULL, 'inventor', ?, ?, ?)
        """,
        (entry_id, invention_id, block, status, clean_text, reason.strip(), new_ver, now, now),
    )

    if block == "rejected_paths":
        summary = f"Rejected: {clean_text}" + (f" — Reason: {reason.strip()}" if reason.strip() else "")
        _record_lexical_memory(
            conn,
            invention_id=invention_id,
            kind="rejection",
            summary_text=summary,
            detail={"rejected_claim": clean_text, "reason": reason.strip()},
            source_type="inventor",
            spec_entry_id=entry_id,
            version=new_ver,
            now=now,
        )
    elif block == "how_it_differs":
        _record_lexical_memory(
            conn,
            invention_id=invention_id,
            kind="distinction",
            summary_text=clean_text,
            detail={"fork": clean_text},
            source_type="inventor",
            spec_entry_id=entry_id,
            version=new_ver,
            now=now,
        )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def update_spec_entry(
    conn: sqlite3.Connection,
    invention_id: str,
    entry_id: str,
    *,
    text: str,
    reason: str | None = None,
) -> dict[str, Any]:
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Spec entry text cannot be empty.")

    existing = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
        (entry_id, invention_id),
    ).fetchone()
    if not existing:
        raise KeyError("Spec entry not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)
    _supersede_memory_for_spec_entry(conn, entry_id, new_ver)

    next_reason = reason.strip() if reason is not None else existing["reason"]
    next_status = "rejected" if existing["block"] == "rejected_paths" else "confirmed"

    conn.execute(
        """
        UPDATE spec_entries
        SET text = ?, reason = ?, status = ?, target_entry_id = NULL, source = 'inventor', spec_version = ?, updated_at = ?
        WHERE id = ? AND invention_id = ?
        """,
        (clean_text, next_reason, next_status, new_ver, now, entry_id, invention_id),
    )

    if existing["block"] == "how_it_differs":
        _record_lexical_memory(
            conn,
            invention_id=invention_id,
            kind="distinction",
            summary_text=clean_text,
            detail={"fork": clean_text},
            source_type="inventor",
            spec_entry_id=entry_id,
            version=new_ver,
            now=now,
        )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def delete_spec_entry(conn: sqlite3.Connection, invention_id: str, entry_id: str) -> dict[str, Any]:
    existing = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
        (entry_id, invention_id),
    ).fetchone()
    if not existing:
        raise KeyError("Spec entry not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)
    _supersede_memory_for_spec_entry(conn, entry_id, new_ver)
    conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (entry_id, invention_id))
    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def accept_spec_proposal(conn: sqlite3.Connection, invention_id: str, proposal_id: str) -> dict[str, Any]:
    proposal = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ? AND status = 'proposed'",
        (proposal_id, invention_id),
    ).fetchone()
    if not proposal:
        raise KeyError("Pending proposal not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)

    target_id = proposal["target_entry_id"]
    final_entry_id = proposal_id

    if target_id:
        target = conn.execute(
            "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
            (target_id, invention_id),
        ).fetchone()
        if target:
            _supersede_memory_for_spec_entry(conn, target_id, new_ver)
            conn.execute(
                """
                UPDATE spec_entries
                SET text = ?, reason = ?, source = ?, spec_version = ?, updated_at = ?
                WHERE id = ? AND invention_id = ?
                """,
                (proposal["text"], proposal["reason"], proposal["source"], new_ver, now, target_id, invention_id),
            )
            conn.execute("DELETE FROM spec_entries WHERE id = ?", (proposal_id,))
            final_entry_id = target_id
        else:
            conn.execute(
                """
                UPDATE spec_entries
                SET status = 'confirmed', target_entry_id = NULL, spec_version = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_ver, now, proposal_id),
            )
    else:
        next_status = "rejected" if proposal["block"] == "rejected_paths" else "confirmed"
        conn.execute(
            """
            UPDATE spec_entries
            SET status = ?, spec_version = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_status, new_ver, now, proposal_id),
        )

    mem_kind = "distinction" if proposal["block"] == "how_it_differs" else "rationale"
    _record_lexical_memory(
        conn,
        invention_id=invention_id,
        kind=mem_kind,
        summary_text=proposal["text"] + (f" — {proposal['reason']}" if proposal["reason"] else ""),
        detail={"claim": proposal["text"], "because": proposal["reason"]},
        source_type="accepted_proposal",
        spec_entry_id=final_entry_id,
        version=new_ver,
        now=now,
    )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def reject_spec_proposal(
    conn: sqlite3.Connection,
    invention_id: str,
    proposal_id: str,
    *,
    reason: str = "",
) -> dict[str, Any]:
    proposal = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ? AND status = 'proposed'",
        (proposal_id, invention_id),
    ).fetchone()
    if not proposal:
        raise KeyError("Pending proposal not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)
    rej_reason = reason.strip() or proposal["reason"] or "Rejected by inventor"

    # Move proposal into Rejected paths without touching any targeted Confirmed entry
    conn.execute(
        """
        UPDATE spec_entries
        SET block = 'rejected_paths',
            status = 'rejected',
            reason = ?,
            target_entry_id = NULL,
            spec_version = ?,
            updated_at = ?
        WHERE id = ? AND invention_id = ?
        """,
        (rej_reason, new_ver, now, proposal_id, invention_id),
    )

    _record_lexical_memory(
        conn,
        invention_id=invention_id,
        kind="rejection",
        summary_text=f"Rejected: {proposal['text']} — Reason: {rej_reason}",
        detail={"rejected_claim": proposal["text"], "reason": rej_reason},
        source_type="rejected_proposal",
        spec_entry_id=proposal_id,
        version=new_ver,
        now=now,
    )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def get_invention_detail(conn: sqlite3.Connection, invention_id: str) -> dict[str, Any] | None:
    inv_row = conn.execute("SELECT * FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv_row:
        return None

    spec_rows = conn.execute(
        """
        SELECT * FROM spec_entries
        WHERE invention_id = ?
        ORDER BY CASE status WHEN 'confirmed' THEN 0 WHEN 'proposed' THEN 1 ELSE 2 END, created_at ASC
        """,
        (invention_id,),
    ).fetchall()

    grouped_spec: dict[str, list[dict[str, Any]]] = {b: [] for b in SPEC_BLOCKS}
    entry_lookup = {r["id"]: dict(r) for r in spec_rows}
    pending_count = 0
    for r in spec_rows:
        item = dict(r)
        if item["status"] == "proposed":
            pending_count += 1
            if item.get("target_entry_id") and item["target_entry_id"] in entry_lookup:
                item["target_text"] = entry_lookup[item["target_entry_id"]]["text"]
        grouped_spec.setdefault(item["block"], []).append(item)

    msg_rows = conn.execute(
        "SELECT * FROM messages WHERE invention_id = ? ORDER BY created_at ASC",
        (invention_id,),
    ).fetchall()
    messages: list[dict[str, Any]] = []
    for r in msg_rows:
        m = dict(r)
        try:
            m["metadata"] = json.loads(m.pop("metadata_json", "{}") or "{}")
        except json.JSONDecodeError:
            m["metadata"] = {}
        messages.append(m)

    asset_rows = conn.execute(
        "SELECT * FROM video_assets WHERE invention_id = ? ORDER BY created_at DESC",
        (invention_id,),
    ).fetchall()
    video_assets: list[dict[str, Any]] = []
    for r in asset_rows:
        a = dict(r)
        try:
            a["views"] = json.loads(a.pop("views_json", "{}") or "{}")
        except json.JSONDecodeError:
            a["views"] = {}
        video_assets.append(a)

    verdict_rows = conn.execute(
        "SELECT * FROM verdict_reports WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    verdict_reports: dict[str, dict[str, Any]] = {}
    for r in verdict_rows:
        v = dict(r)
        try:
            v["payload"] = json.loads(v.pop("payload_json", "{}") or "{}")
        except json.JSONDecodeError:
            v["payload"] = {}
        verdict_reports[v["section"]] = v

    comp_rows = conn.execute(
        "SELECT * FROM comparison_cards WHERE invention_id = ? AND archived = 0 ORDER BY created_at DESC",
        (invention_id,),
    ).fetchall()
    comparisons: dict[str, list[dict[str, Any]]] = {"patent": [], "product": []}
    for r in comp_rows:
        c = dict(r)
        try:
            c["evidence"] = json.loads(c.pop("evidence_json", "{}") or "{}")
        except json.JSONDecodeError:
            c["evidence"] = {}
        comparisons.setdefault(c["kind"], []).append(c)

    ass_rows = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC LIMIT 5",
        (invention_id,),
    ).fetchall()
    assessments: list[dict[str, Any]] = []
    for r in ass_rows:
        a = dict(r)
        a["is_preliminary"] = bool(a["is_preliminary"])
        try:
            a["criteria"] = json.loads(a.pop("criteria_json", "{}") or "{}")
        except json.JSONDecodeError:
            a["criteria"] = {}
        assessments.append(a)

    mem_counts_rows = conn.execute(
        """
        SELECT kind, COUNT(*) AS cnt
        FROM memory_items
        WHERE invention_id = ? AND status = 'active'
        GROUP BY kind
        """,
        (invention_id,),
    ).fetchall()
    memory_counts = {r["kind"]: int(r["cnt"]) for r in mem_counts_rows}

    return {
        "invention": dict(inv_row),
        "pending_proposals": pending_count,
        "spec": grouped_spec,
        "messages": messages,
        "video_assets": video_assets,
        "verdict_reports": verdict_reports,
        "comparisons": comparisons,
        "latest_assessment": assessments[0] if assessments else None,
        "assessment_history": assessments,
        "memory_counts": memory_counts,
    }
