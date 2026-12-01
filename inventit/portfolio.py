"""Phase 5: Portfolio relative ranking calibration & macro strategy advisor.

Operates strictly on finalized SQLite dossiers (Confirmed Spec + Viability Verdict + Assessments).
Never reads private per-invention chat threads or unaccepted proposals, and never mutates individual specs.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from inventit.adapters.ember import (
    EmberCallError,
    EmberKeyMissingError,
    TransportFn,
    VALID_REASONING_EFFORTS,
    _parse_json_object,
    extract_output_text,
    extract_usage_counts,
    post_meta_json,
)
from inventit.config import Settings
from inventit.store import new_id, record_usage_event, usage_summary, utc_now_iso

MAX_COHORT_SIZE = 8
MAX_CHAT_DOSSIERS = 5
DEFAULT_BAND_POINTS = 7.0
# ~3,800 chars + ~150-token instructions stays strictly under 1,500 input tokens
MAX_PORTFOLIO_CHAT_INPUT_CHARS = 3800

PORTFOLIO_CALIBRATE_INSTRUCTIONS = """TASK: PORTFOLIO RELATIVE RANKING CALIBRATION
You are Muse Ember calibrating the relative build-and-market priority across a cohort of vetted inventions.
Each invention already has an isolated 0-100 Potential Score on its own scorecard. Do NOT erase or rewrite isolated criteria; instead, calibrate RELATIVE execution priority across this cohort.

Evaluate real-world solo/small-team execution reality across four comparative axes:
1. Incumbent Moat & Price Floor: Entrenched brand-name products already solving 90% of the job vs. weak, fragile, or partial workarounds.
2. Regulatory & Certification Gates: Mandatory FCC RF testing, ANSI/EPA NRR hearing-protection certification, UL/FDA compliance, or safety liability vs. uncertified mechanical/venue/consumer builds.
3. Patent Whitespace vs. Crowding: Clean mechanistic separation vs. crowded utility patent thickets.
4. Prototype-to-First-Dollar Friction: Simple molding, off-the-shelf bench assembly, or small-fleet venue rental vs. custom DSP/RF firmware + acoustic/industrial tooling.

Rules:
- Rank every invention in <invention_dossiers> from 1 (best real-world bet in this cohort) to N.
- Assign `priority_adjustment` between -15.0 and +15.0 reflecting relative execution advantage or friction compared to its isolated score, so that `isolated_score + priority_adjustment` strictly matches your `cohort_rank` ordering from highest to lowest.
- Ground every label and `rationale` in concrete facts present in that invention's dossier (competitor names/prices, certifications, mechanism complexity, patent separation). Never invent facts."""

PORTFOLIO_CALIBRATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "cohort_takeaway": {
            "type": "string",
            "description": "1-2 crisp sentences explaining the decisive execution difference across this cohort.",
        },
        "calibrations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "invention_id": {"type": "string"},
                    "cohort_rank": {"type": "integer"},
                    "priority_adjustment": {
                        "type": "number",
                        "description": "Relative priority delta (-15.0 to +15.0) added to isolated score for stack-ranking.",
                    },
                    "patent_freedom_label": {
                        "type": "string",
                        "description": "Short 2-5 word badge, e.g. 'High · Clear separation' or 'Low · Crowded RF art'.",
                    },
                    "build_complexity_label": {
                        "type": "string",
                        "description": "Short 2-6 word badge, e.g. 'Moderate · Off-the-shelf + bladder' or 'High · NRR + FCC + DSP'.",
                    },
                    "market_crowding_label": {
                        "type": "string",
                        "description": "Short 2-6 word badge, e.g. 'Low · Weak workarounds' or 'High · $48-$110 3M incumbents'.",
                    },
                    "rationale": {
                        "type": "string",
                        "description": "1-2 plain-English sentences explaining why this idea ranks here vs. its cohort peers.",
                    },
                },
                "required": [
                    "invention_id",
                    "cohort_rank",
                    "priority_adjustment",
                    "patent_freedom_label",
                    "build_complexity_label",
                    "market_crowding_label",
                    "rationale",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["cohort_takeaway", "calibrations"],
    "additionalProperties": False,
}

PORTFOLIO_CHAT_INSTRUCTIONS = """TASK: PORTFOLIO STRATEGY ADVISOR
You advise the inventor across their vetted invention dossiers on capital allocation, build sequencing, patent defensibility, regulatory friction, and speed-to-first-dollar.
Rules:
- Base comparisons strictly on <portfolio_dossiers>. Do not invent external patents, prices, or specs not in the dossiers.
- Be candid and decisive: name concrete trade-offs (tooling, certifications like FCC/NRR, incumbent price floors, venue vs. retail routes) and recommend a clear priority order when asked.
- Keep `reply` tight, well-structured, and actionable (2-4 short paragraphs or crisp bullet points)."""

PORTFOLIO_CHAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reply": {
            "type": "string",
            "description": "Candid, concrete comparative strategy response grounded in the dossiers.",
        },
        "recommended_first_id": {
            "anyOf": [{"type": "string"}, {"type": "null"}],
            "description": "Exact invention_id of the #1 recommended bet if applicable, else null.",
        },
        "highlights": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "invention_id": {"type": "string"},
                    "tag": {
                        "type": "string",
                        "description": "Short label, e.g. '#1 Build First', 'Regulatory Trap', 'Licensing Play'.",
                    },
                    "summary": {
                        "type": "string",
                        "description": "One concise sentence takeaway for this invention.",
                    },
                },
                "required": ["invention_id", "tag", "summary"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["reply", "recommended_first_id", "highlights"],
    "additionalProperties": False,
}


def _truncate_clean(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_chars:
        return clean
    cut = clean[: max(12, max_chars - 1)]
    last_space = cut.rfind(" ")
    if last_space > max_chars // 2:
        cut = cut[:last_space]
    return cut.rstrip(" ,;:-") + "…"


def _derive_patent_summary(
    pat_report: dict[str, Any] | None,
    patent_cards: list[dict[str, Any]],
) -> dict[str, Any]:
    if not pat_report or pat_report.get("status") != "succeeded":
        return {
            "label": "Unchecked",
            "tone": "neutral",
            "detail": "Patent search not run yet",
            "close_count": 0,
            "adjacent_count": 0,
            "total_count": len(patent_cards),
        }

    payload = pat_report.get("payload") or {}
    closeness = str(payload.get("overall_closeness") or "").strip()
    close_pubs: list[str] = []
    adj_pubs: list[str] = []
    for c in patent_cards:
        ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
        cl = str(ev.get("closeness") or "").lower()
        pub = str(ev.get("publication_number") or c.get("external_id_or_url") or c.get("title") or "")[:24]
        if "close" in cl or "high" in cl or "direct" in cl:
            close_pubs.append(pub)
        elif "adjacent" in cl or "moderate" in cl or "partial" in cl:
            adj_pubs.append(pub)

    total = len(patent_cards)
    if closeness == "high_overlap" or close_pubs:
        tone = "bad"
        label = f"Low · {len(close_pubs) or 1} close art"
    elif closeness == "moderate_crowding" or adj_pubs:
        tone = "warn"
        label = f"Moderate · {len(adj_pubs) or total} adjacent"
    elif closeness == "clear_separation":
        tone = "good"
        label = f"High · Clear ({total} checked)"
    else:
        tone = "neutral"
        label = f"Checked ({total} records)"

    notable = (close_pubs + adj_pubs)[:2]
    detail = (
        f"{closeness.replace('_', ' ') or 'checked'}; {total} patents ({len(close_pubs)} close, {len(adj_pubs)} adjacent)"
        + (f" [{', '.join(notable)}]" if notable else "")
    )
    return {
        "label": label,
        "tone": tone,
        "detail": detail,
        "close_count": len(close_pubs),
        "adjacent_count": len(adj_pubs),
        "total_count": total,
    }


def _derive_build_summary(ease_report: dict[str, Any] | None) -> dict[str, Any]:
    if not ease_report or ease_report.get("status") != "succeeded":
        return {
            "label": "Unchecked",
            "tone": "neutral",
            "difficulty": "unknown",
            "top_route": "",
            "top_troubles": [],
            "detail": "Build & troubles check not run yet",
        }

    payload = ease_report.get("payload") or {}
    diff = str(payload.get("difficulty_level") or "unknown").lower().strip()
    paths = payload.get("realistic_paths_to_market") if isinstance(payload.get("realistic_paths_to_market"), list) else []
    troubles = payload.get("likely_troubles") if isinstance(payload.get("likely_troubles"), list) else []

    top_route = ""
    if paths and isinstance(paths[0], dict):
        top_route = _truncate_clean(str(paths[0].get("route") or ""), 75)

    trouble_titles: list[str] = []
    for t in troubles[:3]:
        if isinstance(t, dict) and t.get("title"):
            trouble_titles.append(_truncate_clean(str(t["title"]), 55))

    if diff in ("low", "easy", "simple"):
        tone = "good"
        label = "Low · Simple build"
    elif diff in ("moderate", "medium"):
        tone = "warn"
        label = "Moderate · Custom integration"
    elif diff in ("high", "hard", "severe", "very_high"):
        tone = "bad"
        label = f"High · {trouble_titles[0] if trouble_titles else 'Complex engineering'}"
    else:
        tone = "neutral"
        label = diff.replace("_", " ").title() if diff != "unknown" else "Evaluated"

    detail_parts = [f"Difficulty: {diff}"]
    if top_route:
        detail_parts.append(f"Best route: {top_route}")
    if trouble_titles:
        detail_parts.append(f"Hurdles: {'; '.join(trouble_titles[:2])}")

    return {
        "label": _truncate_clean(label, 42),
        "tone": tone,
        "difficulty": diff,
        "top_route": top_route,
        "top_troubles": trouble_titles,
        "detail": " | ".join(detail_parts),
    }


def _derive_market_summary(
    mkt_report: dict[str, Any] | None,
    product_cards: list[dict[str, Any]],
) -> dict[str, Any]:
    if not mkt_report or mkt_report.get("status") != "succeeded":
        return {
            "label": "Unchecked",
            "tone": "neutral",
            "direct_count": 0,
            "workaround_count": 0,
            "total_count": len(product_cards),
            "detail": "Market bloat check not run yet",
        }

    payload = mkt_report.get("payload") or {}
    vtag = str(payload.get("verdict_tag") or "").lower().strip()

    direct_items: list[str] = []
    workaround_items: list[str] = []
    prices: list[str] = []
    for c in product_cards:
        ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
        okind = str(ev.get("overlap_kind") or "").lower()
        short_title = _truncate_clean(str(c.get("title") or ""), 28)
        psig = str(ev.get("price_signal") or "").strip()
        if psig and psig.lower() != "unknown":
            prices.append(_truncate_clean(psig, 20))
        tag_str = f"{short_title} ({_truncate_clean(psig, 16)})" if psig and psig.lower() != "unknown" else short_title
        if "direct" in okind:
            direct_items.append(tag_str)
        elif "partial" in okind or "workaround" in okind:
            workaround_items.append(tag_str)

    total = len(product_cards)
    if vtag in ("high_bloat", "severe_bloat", "already_solved") or len(direct_items) >= 3:
        tone = "bad"
        label = f"High · {len(direct_items) or total} direct rivals"
    elif vtag == "clear_gap" and len(direct_items) == 0:
        tone = "good"
        label = f"Low · Open gap ({total} refs)"
    elif len(direct_items) > 0 or vtag == "mixed_gap":
        tone = "warn"
        label = f"Moderate · {len(direct_items)} direct, {len(workaround_items)} partial"
    else:
        tone = "neutral"
        label = f"{total} verified products"

    samples = (direct_items + workaround_items)[:2]
    detail = (
        f"Verdict: {vtag.replace('_', ' ') or 'checked'}; {len(direct_items)} direct overlap, {len(workaround_items)} workarounds"
        + (f" — e.g. {', '.join(samples)}" if samples else "")
    )
    return {
        "label": _truncate_clean(label, 44),
        "tone": tone,
        "verdict_tag": vtag,
        "direct_count": len(direct_items),
        "workaround_count": len(workaround_items),
        "total_count": total,
        "price_signals": prices[:3],
        "detail": detail,
    }


def build_invention_dossier(conn: sqlite3.Connection, invention_id: str) -> dict[str, Any] | None:
    """Build a deterministic zero-LLM-token dossier capsule from confirmed SQLite records."""
    inv_row = conn.execute("SELECT * FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv_row:
        return None
    inv = dict(inv_row)

    # Strictly confirmed spec entries only — never proposed or private chat turns
    spec_rows = conn.execute(
        """
        SELECT block, text, reason
        FROM spec_entries
        WHERE invention_id = ? AND status = 'confirmed'
        ORDER BY created_at ASC
        """,
        (invention_id,),
    ).fetchall()
    spec_by_block: dict[str, list[str]] = {
        "concept_mechanism": [],
        "how_it_differs": [],
        "key_constraints": [],
        "rejected_paths": [],
    }
    for r in spec_rows:
        txt = str(r["text"] or "").strip()
        if txt:
            spec_by_block.setdefault(r["block"], []).append(txt)

    rep_rows = conn.execute(
        "SELECT section, status, summary_text, payload_json FROM verdict_reports WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    reports: dict[str, dict[str, Any]] = {}
    for r in rep_rows:
        d = dict(r)
        try:
            d["payload"] = json.loads(d.pop("payload_json", "{}") or "{}")
        except json.JSONDecodeError:
            d["payload"] = {}
        reports[d["section"]] = d

    card_rows = conn.execute(
        """
        SELECT kind, external_id_or_url, title, shared_function, how_invention_differs, evidence_json
        FROM comparison_cards
        WHERE invention_id = ? AND archived = 0
        ORDER BY created_at DESC
        """,
        (invention_id,),
    ).fetchall()
    patent_cards: list[dict[str, Any]] = []
    product_cards: list[dict[str, Any]] = []
    for r in card_rows:
        c = dict(r)
        try:
            c["evidence"] = json.loads(c.pop("evidence_json", "{}") or "{}")
        except json.JSONDecodeError:
            c["evidence"] = {}
        if c["kind"] == "patent":
            patent_cards.append(c)
        elif c["kind"] == "product":
            product_cards.append(c)

    ass_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()
    assessment: dict[str, Any] | None = None
    if ass_row:
        assessment = dict(ass_row)
        assessment["is_preliminary"] = bool(assessment["is_preliminary"])
        try:
            assessment["criteria"] = json.loads(assessment.pop("criteria_json", "{}") or "{}")
        except json.JSONDecodeError:
            assessment["criteria"] = {}

    rank_row = conn.execute(
        "SELECT * FROM portfolio_rankings WHERE invention_id = ?",
        (invention_id,),
    ).fetchone()
    ranking: dict[str, Any] | None = None
    if rank_row:
        ranking = dict(rank_row)
        try:
            ranking["compared_against"] = json.loads(ranking.pop("compared_against_json", "[]") or "[]")
        except json.JSONDecodeError:
            ranking["compared_against"] = []

    pat_summary = _derive_patent_summary(reports.get("patents"), patent_cards)
    build_summary = _derive_build_summary(reports.get("ease_and_troubles"))
    mkt_summary = _derive_market_summary(reports.get("market_bloat"), product_cards)

    concept_line = _truncate_clean(
        " ".join(spec_by_block["concept_mechanism"][:2]) or inv["starter_sentence"],
        130,
    )
    constraints_line = _truncate_clean(
        "; ".join((spec_by_block["key_constraints"][:1] + spec_by_block["how_it_differs"][:1])),
        105,
    )

    has_score = bool(assessment and assessment.get("potential_score") is not None)
    score_val = float(assessment["potential_score"]) if has_score else None
    conf_pct = round(float(assessment["confidence"]) * 100) if assessment else 0
    is_prelim = bool(assessment["is_preliminary"]) if assessment else True

    strongest = _truncate_clean(assessment["strongest_attribute"], 105) if assessment else ""
    biggest_risk = _truncate_clean(assessment["biggest_risk"], 120) if assessment else ""

    crit_compact: list[str] = []
    if assessment and isinstance(assessment.get("criteria"), dict):
        for ckey, short_lbl in (
            ("patentability", "Pat"),
            ("differentiation", "Diff"),
            ("feasibility", "Feas"),
            ("economic_viability", "Econ"),
            ("market_potential", "Mkt"),
        ):
            cobj = assessment["criteria"].get(ckey)
            if isinstance(cobj, dict) and cobj.get("rating") is not None:
                crit_compact.append(f"{short_lbl}:{cobj['rating']}/10")

    # Format compact ~150-200 token YAML-style capsule
    header_score = (
        f"Score: {score_val:.1f}/100 ({conf_pct}% conf{', prelim' if is_prelim else ''})"
        if score_val is not None
        else "Score: UNSCORED"
    )
    lines = [
        f"Invention [{inv['id']}]: {inv['name']} ({header_score})",
        f"- Mechanism: {concept_line}",
    ]
    if constraints_line:
        lines.append(f"- Guardrails: {constraints_line}")
    lines.append(f"- Patents: {_truncate_clean(pat_summary['detail'], 85)}")
    lines.append(f"- Competitors: {_truncate_clean(mkt_summary['detail'], 105)}")
    lines.append(f"- Build: {_truncate_clean(build_summary['detail'], 105)}")
    if crit_compact:
        lines.append(f"- Criteria: {', '.join(crit_compact)}")
    if strongest:
        lines.append(f"- Edge: {strongest}")
    if biggest_risk:
        lines.append(f"- Risk: {biggest_risk}")

    capsule_text = "\n".join(lines)
    est_tokens = max(1, (len(capsule_text) + 3) // 4)

    # Check if underlying assessment score shifted since last calibration
    is_stale_calibration = False
    if ranking and score_val is not None and ranking.get("assessed_score_snapshot") is not None:
        if abs(score_val - float(ranking["assessed_score_snapshot"])) >= 0.05:
            is_stale_calibration = True

    return {
        "id": inv["id"],
        "name": inv["name"],
        "starter_sentence": inv["starter_sentence"],
        "spec_version": inv["spec_version"],
        "updated_at": inv["updated_at"],
        "has_score": has_score,
        "potential_score": score_val,
        "confidence": float(assessment["confidence"]) if assessment else 0.0,
        "is_preliminary": is_prelim,
        "verdict_label": assessment.get("verdict_label", "") if assessment else "",
        "strongest_attribute": assessment.get("strongest_attribute", "") if assessment else "",
        "biggest_risk": assessment.get("biggest_risk", "") if assessment else "",
        "next_action": assessment.get("next_action", "") if assessment else "",
        "patent_summary": pat_summary,
        "build_summary": build_summary,
        "market_summary": mkt_summary,
        "calibration": ranking,
        "calibration_stale": is_stale_calibration,
        "capsule_text": capsule_text,
        "estimated_tokens": est_tokens,
    }


def get_portfolio_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    """Assemble full portfolio stack-rank state and macro advisor chat history."""
    inv_rows = conn.execute("SELECT id FROM inventions ORDER BY updated_at DESC").fetchall()
    dossiers = [
        d
        for r in inv_rows
        for d in [build_invention_dossier(conn, r["id"])]
        if d is not None
    ]

    scored = [d for d in dossiers if d["has_score"]]
    unscored = [d for d in dossiers if not d["has_score"]]

    # Baseline order: strictly isolated potential_score DESC (high-confidence before preliminary)
    baseline_sorted = sorted(
        scored,
        key=lambda x: (
            1 if x["is_preliminary"] else 0,
            -float(x["potential_score"] or 0.0),
            x["updated_at"],
        ),
    )
    baseline_rank_map = {item["id"]: idx + 1 for idx, item in enumerate(baseline_sorted)}

    # Effective order: incorporates priority_adjustment from Ember calibration when present & non-stale
    def _effective_priority(item: dict[str, Any]) -> float:
        base = float(item["potential_score"] or 0.0)
        cal = item.get("calibration")
        if cal and not item.get("calibration_stale"):
            adj = float(cal.get("priority_adjustment") or 0.0)
            return max(0.0, min(100.0, base + adj))
        return base

    effective_sorted = sorted(
        scored,
        key=lambda x: (
            1 if x["is_preliminary"] else 0,
            -_effective_priority(x),
            (x["calibration"]["effective_rank"] if x.get("calibration") else 999999),
            -float(x["potential_score"] or 0.0),
            x["updated_at"],
        ),
    )

    latest_cal_meta: dict[str, Any] | None = None
    ranked_items: list[dict[str, Any]] = []
    for idx, item in enumerate(effective_sorted):
        eff_rank = idx + 1
        base_rank = baseline_rank_map[item["id"]]
        cal = item.get("calibration")
        adj = float(cal["priority_adjustment"]) if (cal and not item["calibration_stale"]) else 0.0
        eff_score = round(_effective_priority(item), 1)
        rank_delta = base_rank - eff_rank  # positive = moved UP in rank (e.g. #2 -> #1 is +1)

        enriched = {
            **item,
            "effective_rank": eff_rank,
            "baseline_rank": base_rank,
            "rank_delta": rank_delta,
            "priority_adjustment": round(adj, 1),
            "effective_priority_score": eff_score,
            "patent_display": (
                cal["patent_freedom_label"]
                if cal and cal.get("patent_freedom_label")
                else item["patent_summary"]["label"]
            ),
            "build_display": (
                cal["build_complexity_label"]
                if cal and cal.get("build_complexity_label")
                else item["build_summary"]["label"]
            ),
            "market_display": (
                cal["market_crowding_label"]
                if cal and cal.get("market_crowding_label")
                else item["market_summary"]["label"]
            ),
            "calibration_rationale": cal.get("calibration_rationale", "") if cal else "",
        }
        ranked_items.append(enriched)

        if cal and (latest_cal_meta is None or cal["updated_at"] > latest_cal_meta["updated_at"]):
            latest_cal_meta = {
                "cohort_mode": cal.get("cohort_mode", "neighborhood"),
                "cohort_takeaway": cal.get("cohort_takeaway", ""),
                "compared_against": cal.get("compared_against", []),
                "updated_at": cal["updated_at"],
            }

    msg_rows = conn.execute(
        "SELECT * FROM portfolio_messages ORDER BY created_at ASC, rowid ASC LIMIT 60"
    ).fetchall()
    messages: list[dict[str, Any]] = []
    for mr in msg_rows:
        m = dict(mr)
        try:
            m["cohort_ids"] = json.loads(m.pop("cohort_ids_json", "[]") or "[]")
        except json.JSONDecodeError:
            m["cohort_ids"] = []
        try:
            m["metadata"] = json.loads(m.pop("metadata_json", "{}") or "{}")
        except json.JSONDecodeError:
            m["metadata"] = {}
        messages.append(m)

    total_dossier_tokens = sum(x["estimated_tokens"] for x in ranked_items[:MAX_CHAT_DOSSIERS])
    if not ranked_items and unscored:
        total_dossier_tokens = sum(x["estimated_tokens"] for x in unscored[:MAX_CHAT_DOSSIERS])

    return {
        "scored": ranked_items,
        "unscored": unscored,
        "messages": messages,
        "last_calibration": latest_cal_meta,
        "estimated_advisor_dossier_tokens": total_dossier_tokens,
    }


def select_calibration_cohort(
    scored_dossiers: list[dict[str, Any]],
    *,
    mode: str = "neighborhood",
    focus_invention_id: str | None = None,
    selected_ids: list[str] | None = None,
    band_points: float = DEFAULT_BAND_POINTS,
) -> list[dict[str, Any]]:
    """Select 2..8 scored dossiers for relative calibration without blowing up prompt size."""
    if len(scored_dossiers) < 2:
        raise ValueError(
            "At least 2 scored inventions are required for relative ranking calibration. "
            "Run Viability Verdict (or Preliminary Spec Check) on at least two inventions first."
        )

    by_id = {d["id"]: d for d in scored_dossiers}
    clean_mode = (mode or "neighborhood").strip().lower()

    if clean_mode == "selected":
        chosen = [by_id[iid] for iid in (selected_ids or []) if iid in by_id]
        if len(chosen) < 2:
            raise ValueError("Select at least 2 scored inventions to run a Selected Cohort comparison.")
        return chosen[:MAX_COHORT_SIZE]

    if clean_mode == "top_contenders":
        ordered = sorted(
            scored_dossiers,
            key=lambda d: (
                1 if d["is_preliminary"] else 0,
                -float(d["potential_score"] or 0.0),
                d["updated_at"],
            ),
        )
        return ordered[:MAX_COHORT_SIZE]

    # Default: "neighborhood" (The Bubble Bracket, ±band_points)
    band = max(1.0, min(35.0, float(band_points or DEFAULT_BAND_POINTS)))
    if focus_invention_id and focus_invention_id in by_id:
        anchor = by_id[focus_invention_id]
        anchor_score = float(anchor["potential_score"] or 0.0)
        in_band = [
            d
            for d in scored_dossiers
            if d["id"] != anchor["id"]
            and abs(float(d["potential_score"] or 0.0) - anchor_score) <= band
        ]
        in_band.sort(key=lambda d: abs(float(d["potential_score"] or 0.0) - anchor_score))
        if not in_band:
            # Nearest neighbors fallback so inventor always gets a calibrated comparison
            nearest = [d for d in scored_dossiers if d["id"] != anchor["id"]]
            nearest.sort(key=lambda d: abs(float(d["potential_score"] or 0.0) - anchor_score))
            in_band = nearest[:3]
        return [anchor] + in_band[: MAX_COHORT_SIZE - 1]

    # No single focus invention: if <= MAX_COHORT_SIZE scored overall, calibrate all together
    if len(scored_dossiers) <= MAX_COHORT_SIZE:
        return sorted(
            scored_dossiers,
            key=lambda d: (-float(d["potential_score"] or 0.0), d["updated_at"]),
        )

    # For large portfolios (>8 scored): find the tightest competitive cluster within ±band
    ordered = sorted(scored_dossiers, key=lambda d: -float(d["potential_score"] or 0.0))
    best_window: list[dict[str, Any]] = ordered[:MAX_COHORT_SIZE]
    best_density = -1
    for i, anchor in enumerate(ordered):
        ascore = float(anchor["potential_score"] or 0.0)
        cluster = [
            d
            for d in ordered
            if abs(float(d["potential_score"] or 0.0) - ascore) <= band
        ][:MAX_COHORT_SIZE]
        if len(cluster) > best_density and len(cluster) >= 2:
            best_density = len(cluster)
            best_window = cluster
    return best_window


def run_portfolio_calibration(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    mode: str = "neighborhood",
    focus_invention_id: str | None = None,
    invention_ids: list[str] | None = None,
    band_points: float = DEFAULT_BAND_POINTS,
    reasoning_effort: str = "medium",
    transport_fn: TransportFn | None = None,
) -> dict[str, Any]:
    """Run Muse Ember relative rank calibration across a cohort of 2..8 scored dossiers."""
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Portfolio rank calibration requires live muse-ember-1.0."
        )

    inv_rows = conn.execute("SELECT id FROM inventions ORDER BY updated_at DESC").fetchall()
    all_dossiers = [
        d
        for r in inv_rows
        for d in [build_invention_dossier(conn, r["id"])]
        if d is not None and d["has_score"]
    ]
    cohort = select_calibration_cohort(
        all_dossiers,
        mode=mode,
        focus_invention_id=focus_invention_id,
        selected_ids=invention_ids,
        band_points=band_points,
    )
    cohort_by_id = {d["id"]: d for d in cohort}

    dossier_block = (
        "<invention_dossiers>\n"
        + "\n\n".join(d["capsule_text"] for d in cohort)
        + "\n</invention_dossiers>"
    )
    user_prompt = (
        f"{dossier_block}\n\n"
        f"Compare these {len(cohort)} vetted inventions head-to-head (mode: {mode}). "
        "Weigh incumbent moats, regulatory/certification gates, patent separation, and realistic path to first revenue. "
        "Return your calibrated ranking and priority_adjustment for every invention in <invention_dossiers>."
    )

    effort = reasoning_effort if reasoning_effort in VALID_REASONING_EFFORTS else "medium"
    body: dict[str, Any] = {
        "model": settings.model_id,
        "instructions": PORTFOLIO_CALIBRATE_INSTRUCTIONS,
        "input": [{"role": "user", "content": user_prompt}],
        "reasoning": {"effort": effort},
        "max_output_tokens": 3072,
        "prompt_cache_key": "inventit-portfolio-calibrate",
        "text": {
            "format": {
                "type": "json_schema",
                "name": "portfolio_calibration_result",
                "strict": True,
                "schema": PORTFOLIO_CALIBRATE_SCHEMA,
            }
        },
    }

    send_fn: TransportFn = (
        transport_fn
        if transport_fn is not None
        else lambda b: post_meta_json(settings, "/responses", b, timeout=90.0)
    )
    try:
        payload = send_fn(body)
    except EmberCallError:
        record_usage_event(
            conn,
            invention_id=None,
            step_kind="portfolio_calibrate",
            model=settings.model_id,
            failed=True,
        )
        raise

    counts = extract_usage_counts(payload)
    logged_usage = record_usage_event(
        conn,
        invention_id=None,
        step_kind="portfolio_calibrate",
        model=counts["model"],
        response_id=counts["response_id"],
        input_tokens=counts["input_tokens"],
        cached_tokens=counts["cached_tokens"],
        output_tokens=counts["output_tokens"],
        reasoning_tokens=counts["reasoning_tokens"],
        failed=False,
    )

    raw_text = extract_output_text(payload)
    structured = _parse_json_object(raw_text) or {}
    takeaway = str(structured.get("cohort_takeaway") or "").strip()
    raw_cals = structured.get("calibrations") if isinstance(structured.get("calibrations"), list) else []

    parsed_by_id: dict[str, dict[str, Any]] = {}
    for item in raw_cals:
        if not isinstance(item, dict):
            continue
        iid = str(item.get("invention_id") or "").strip()
        if iid not in cohort_by_id or iid in parsed_by_id:
            continue
        adj = float(item.get("priority_adjustment") or 0.0)
        adj = max(-15.0, min(15.0, adj))
        parsed_by_id[iid] = {
            "invention_id": iid,
            "cohort_rank": int(item.get("cohort_rank") or len(cohort)),
            "priority_adjustment": adj,
            "patent_freedom_label": _truncate_clean(str(item.get("patent_freedom_label") or ""), 48),
            "build_complexity_label": _truncate_clean(str(item.get("build_complexity_label") or ""), 48),
            "market_crowding_label": _truncate_clean(str(item.get("market_crowding_label") or ""), 48),
            "rationale": _truncate_clean(str(item.get("rationale") or ""), 380),
        }

    # Ensure every cohort member has an entry and monotonic priority scores matching cohort_rank
    ordered_cohort_ids = sorted(
        cohort_by_id.keys(),
        key=lambda iid: (
            parsed_by_id[iid]["cohort_rank"] if iid in parsed_by_id else 999,
            -float(cohort_by_id[iid]["potential_score"] or 0.0),
        ),
    )

    # Enforce monotonic effective score across ordered_cohort_ids so #1 always sorts above #2
    prev_eff: float | None = None
    for rank_idx, iid in enumerate(ordered_cohort_ids):
        d = cohort_by_id[iid]
        iso_score = float(d["potential_score"] or 0.0)
        entry = parsed_by_id.setdefault(
            iid,
            {
                "invention_id": iid,
                "cohort_rank": rank_idx + 1,
                "priority_adjustment": 0.0,
                "patent_freedom_label": d["patent_summary"]["label"],
                "build_complexity_label": d["build_summary"]["label"],
                "market_crowding_label": d["market_summary"]["label"],
                "rationale": "Evaluated in portfolio cohort.",
            },
        )
        eff = max(0.0, min(100.0, iso_score + float(entry["priority_adjustment"])))
        if prev_eff is not None and eff >= prev_eff:
            desired_eff = max(0.0, round(prev_eff - 0.5, 1))
            entry["priority_adjustment"] = round(max(-15.0, min(15.0, desired_eff - iso_score)), 1)
            eff = max(0.0, min(100.0, iso_score + float(entry["priority_adjustment"])))
        prev_eff = eff
        entry["effective_priority_score"] = round(eff, 1)
        entry["cohort_rank"] = rank_idx + 1

    # Compute baseline ranks across all scored inventions
    baseline_sorted = sorted(
        all_dossiers,
        key=lambda x: (
            1 if x["is_preliminary"] else 0,
            -float(x["potential_score"] or 0.0),
            x["updated_at"],
        ),
    )
    baseline_map = {d["id"]: idx + 1 for idx, d in enumerate(baseline_sorted)}

    now = utc_now_iso()
    peer_summary = [{"id": cohort_by_id[i]["id"], "name": cohort_by_id[i]["name"]} for i in ordered_cohort_ids]

    for iid in ordered_cohort_ids:
        c = parsed_by_id[iid]
        d = cohort_by_id[iid]
        peers = [p for p in peer_summary if p["id"] != iid]
        base_r = baseline_map.get(iid, c["cohort_rank"])
        conn.execute(
            """
            INSERT INTO portfolio_rankings (
                invention_id, effective_rank, baseline_rank, rank_delta,
                priority_adjustment, effective_priority_score,
                patent_freedom_label, build_complexity_label, market_crowding_label,
                calibration_rationale, cohort_mode, cohort_takeaway,
                compared_against_json, assessed_score_snapshot, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(invention_id) DO UPDATE SET
                effective_rank = excluded.effective_rank,
                baseline_rank = excluded.baseline_rank,
                rank_delta = excluded.rank_delta,
                priority_adjustment = excluded.priority_adjustment,
                effective_priority_score = excluded.effective_priority_score,
                patent_freedom_label = excluded.patent_freedom_label,
                build_complexity_label = excluded.build_complexity_label,
                market_crowding_label = excluded.market_crowding_label,
                calibration_rationale = excluded.calibration_rationale,
                cohort_mode = excluded.cohort_mode,
                cohort_takeaway = excluded.cohort_takeaway,
                compared_against_json = excluded.compared_against_json,
                assessed_score_snapshot = excluded.assessed_score_snapshot,
                updated_at = excluded.updated_at
            """,
            (
                iid,
                c["cohort_rank"],
                base_r,
                base_r - c["cohort_rank"],
                c["priority_adjustment"],
                c["effective_priority_score"],
                c["patent_freedom_label"] or d["patent_summary"]["label"],
                c["build_complexity_label"] or d["build_summary"]["label"],
                c["market_crowding_label"] or d["market_summary"]["label"],
                c["rationale"],
                (mode or "neighborhood").strip().lower(),
                takeaway,
                json.dumps(peers),
                d["potential_score"],
                now,
            ),
        )
    conn.commit()

    # Sync global effective_rank & rank_delta across all portfolio_rankings rows
    overview = get_portfolio_overview(conn)
    for item in overview["scored"]:
        if item.get("calibration"):
            conn.execute(
                """
                UPDATE portfolio_rankings
                SET effective_rank = ?, baseline_rank = ?, rank_delta = ?
                WHERE invention_id = ?
                """,
                (item["effective_rank"], item["baseline_rank"], item["rank_delta"], item["id"]),
            )
    conn.commit()

    final_overview = get_portfolio_overview(conn)
    return {
        "calibration": {
            "cohort_mode": (mode or "neighborhood").strip().lower(),
            "cohort_size": len(ordered_cohort_ids),
            "cohort_ids": ordered_cohort_ids,
            "cohort_takeaway": takeaway,
            "turn_usage": logged_usage,
        },
        "portfolio": final_overview,
        "usage": usage_summary(conn, settings, limit=50),
    }


def _select_advisor_dossiers(
    overview: dict[str, Any],
    *,
    message: str,
    selected_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    all_items = list(overview["scored"]) + list(overview["unscored"])
    if not all_items:
        return []
    by_id = {x["id"]: x for x in all_items}

    if selected_ids:
        picked = [by_id[iid] for iid in selected_ids if iid in by_id]
        if picked:
            return picked[:MAX_CHAT_DOSSIERS]

    msg_lower = message.lower()
    mentioned: list[dict[str, Any]] = []
    rest: list[dict[str, Any]] = []
    for item in all_items:
        name_words = [w for w in re.findall(r"[a-z0-9]{3,}", item["name"].lower()) if len(w) >= 3]
        if item["name"].lower() in msg_lower or (name_words and sum(1 for w in name_words if w in msg_lower) >= 1):
            mentioned.append(item)
        else:
            rest.append(item)

    # Prefer scored contenders first after explicitly mentioned items
    combined = mentioned + rest
    chosen: list[dict[str, Any]] = []
    budget_chars = 0
    for item in combined:
        if len(chosen) >= MAX_CHAT_DOSSIERS:
            break
        cap_len = len(item["capsule_text"])
        if chosen and (budget_chars + cap_len) > 2900:
            break
        chosen.append(item)
        budget_chars += cap_len
    return chosen


def run_portfolio_chat_turn(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    message: str,
    invention_ids: list[str] | None = None,
    reasoning_effort: str = "low",
    transport_fn: TransportFn | None = None,
) -> dict[str, Any]:
    """Run a macro Portfolio Strategy Advisor turn under strict <1.5K input token discipline."""
    clean_msg = _truncate_clean(message, 1200)
    if not clean_msg:
        raise ValueError("Ask a portfolio strategy or comparison question.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Portfolio Strategy Advisor requires live muse-ember-1.0."
        )

    overview_pre = get_portfolio_overview(conn)
    dossiers = _select_advisor_dossiers(overview_pre, message=clean_msg, selected_ids=invention_ids)
    if not dossiers:
        raise ValueError("Create at least one invention before consulting the Portfolio Strategy Advisor.")

    cohort_ids = [d["id"] for d in dossiers]
    valid_id_set = set(cohort_ids)

    dossier_xml = (
        "<portfolio_dossiers>\n"
        + "\n\n".join(
            (
                f"[Current Stack Rank #{d['effective_rank']} | Calibrated Adj: {d['priority_adjustment']:+.1f}]\n{d['capsule_text']}"
                if d.get("effective_rank")
                else d["capsule_text"]
            )
            for d in dossiers
        )
        + "\n</portfolio_dossiers>"
    )

    # Keep max 2 recent exchange pairs, tightly bounded so total prompt stays < 1,500 tokens
    prior_msgs = overview_pre.get("messages") or []
    tail = prior_msgs[-4:]
    input_items: list[dict[str, Any]] = [
        {
            "role": "developer",
            "content": dossier_xml,
        }
    ]
    used_chars = len(dossier_xml) + len(clean_msg)
    for pm in tail:
        if used_chars > MAX_PORTFOLIO_CHAT_INPUT_CHARS - 500:
            break
        role = "user" if pm["role"] == "inventor" else "assistant"
        snippet = _truncate_clean(pm["content"], 380)
        input_items.append({"role": role, "content": snippet})
        used_chars += len(snippet)

    input_items.append({"role": "user", "content": clean_msg})

    effort = reasoning_effort if reasoning_effort in VALID_REASONING_EFFORTS else "low"
    body: dict[str, Any] = {
        "model": settings.model_id,
        "instructions": PORTFOLIO_CHAT_INSTRUCTIONS,
        "input": input_items,
        "reasoning": {"effort": effort},
        "max_output_tokens": 2048,
        "prompt_cache_key": "inventit-portfolio-advisor",
        "text": {
            "format": {
                "type": "json_schema",
                "name": "portfolio_strategy_reply",
                "strict": True,
                "schema": PORTFOLIO_CHAT_SCHEMA,
            }
        },
    }

    send_fn: TransportFn = (
        transport_fn
        if transport_fn is not None
        else lambda b: post_meta_json(settings, "/responses", b, timeout=90.0)
    )
    try:
        payload = send_fn(body)
    except EmberCallError:
        record_usage_event(
            conn,
            invention_id=None,
            step_kind="portfolio_chat",
            model=settings.model_id,
            failed=True,
        )
        raise

    counts = extract_usage_counts(payload)
    logged_usage = record_usage_event(
        conn,
        invention_id=None,
        step_kind="portfolio_chat",
        model=counts["model"],
        response_id=counts["response_id"],
        input_tokens=counts["input_tokens"],
        cached_tokens=counts["cached_tokens"],
        output_tokens=counts["output_tokens"],
        reasoning_tokens=counts["reasoning_tokens"],
        failed=False,
    )

    raw_text = extract_output_text(payload)
    structured = _parse_json_object(raw_text) or {}
    reply_text = str(structured.get("reply") or raw_text or "").strip()
    rec_id = structured.get("recommended_first_id")
    if not isinstance(rec_id, str) or rec_id not in valid_id_set:
        rec_id = None

    name_by_id = {d["id"]: d["name"] for d in dossiers}
    clean_highlights: list[dict[str, str]] = []
    for h in (structured.get("highlights") if isinstance(structured.get("highlights"), list) else [])[:4]:
        if not isinstance(h, dict):
            continue
        hid = str(h.get("invention_id") or "").strip()
        if hid not in valid_id_set:
            continue
        clean_highlights.append(
            {
                "invention_id": hid,
                "invention_name": name_by_id.get(hid, hid),
                "tag": _truncate_clean(str(h.get("tag") or "Contender"), 32),
                "summary": _truncate_clean(str(h.get("summary") or ""), 200),
            }
        )

    user_msg_id = new_id("pmsg")
    ember_msg_id = new_id("pmsg")
    now_user = utc_now_iso()
    conn.execute(
        """
        INSERT INTO portfolio_messages (id, role, content, cohort_ids_json, metadata_json, created_at)
        VALUES (?, 'inventor', ?, ?, '{}', ?)
        """,
        (user_msg_id, clean_msg, json.dumps(cohort_ids), now_user),
    )

    now_ember = utc_now_iso()
    ember_meta = {
        "recommended_first_id": rec_id,
        "recommended_first_name": name_by_id.get(rec_id) if rec_id else None,
        "highlights": clean_highlights,
        "dossiers_included": [{"id": d["id"], "name": d["name"]} for d in dossiers],
        "usage": logged_usage,
    }
    conn.execute(
        """
        INSERT INTO portfolio_messages (id, role, content, cohort_ids_json, metadata_json, created_at)
        VALUES (?, 'ember', ?, ?, ?, ?)
        """,
        (ember_msg_id, reply_text, json.dumps(cohort_ids), json.dumps(ember_meta), now_ember),
    )
    conn.commit()

    return {
        "turn": {
            "id": ember_msg_id,
            "reply": reply_text,
            "recommended_first_id": rec_id,
            "highlights": clean_highlights,
            "usage": logged_usage,
        },
        "portfolio": get_portfolio_overview(conn),
        "usage": usage_summary(conn, settings, limit=50),
    }


def clear_portfolio_chat(conn: sqlite3.Connection) -> dict[str, Any]:
    """Clear macro Portfolio Strategy Advisor chat messages without affecting any invention."""
    conn.execute("DELETE FROM portfolio_messages")
    conn.commit()
    return get_portfolio_overview(conn)
