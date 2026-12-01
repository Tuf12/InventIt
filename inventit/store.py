"""Scoped persistence for inventions, live specs, deterministic memory sync, chat, verdicts, and usage."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from inventit.config import Settings
from inventit.memory import (
    EmbedFn,
    index_conversation_turn,
    supersede_memory_for_spec_entry,
    write_memory_item,
)

SPEC_BLOCKS = (
    "concept_mechanism",
    "how_it_differs",
    "key_constraints",
    "rejected_paths",
)

VERDICT_SECTIONS = (
    "patents",
    "market_bloat",
    "ease_and_troubles",
    "who_needs_it",
)

# Exact 8 weighted criteria summing to 100 (docs/rating.md)
CRITERIA_SPECS: tuple[tuple[str, str, int], ...] = (
    ("problem_need", "Problem / need", 15),
    ("differentiation", "Differentiation", 15),
    ("patentability", "Patentability", 10),
    ("feasibility", "Feasibility", 15),
    ("market_potential", "Market potential", 15),
    ("economic_viability", "Economic viability", 10),
    ("practical_advantage", "Practical advantage", 10),
    ("development_readiness", "Spec & engineering clarity", 10),
)
CRITERIA_BY_KEY: dict[str, tuple[str, int]] = {k: (lbl, w) for k, lbl, w in CRITERIA_SPECS}

SKETCH_VIEW_KEYS = (
    "perspective",
    "front",
    "side",
    "top",
    "how_it_moves",
)
SKETCH_SHEET_SENTINEL = "__sketch_sheet__"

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
    if input_tokens is None or cached_tokens is None or output_tokens is None:
        return None
    uncached = max(0, input_tokens - cached_tokens)
    return (
        (uncached * UNCACHED_INPUT_RATE_PER_M / 1_000_000.0)
        + (cached_tokens * CACHED_INPUT_RATE_PER_M / 1_000_000.0)
        + (output_tokens * OUTPUT_RATE_PER_M / 1_000_000.0)
    )


def usage_summary(conn: sqlite3.Connection, settings: Settings, *, limit: int = 50) -> dict[str, Any]:
    totals_row = conn.execute(
        """
        SELECT
            COUNT(*) AS call_count,
            COALESCE(SUM(CASE WHEN cost_usd IS NOT NULL THEN cost_usd ELSE 0.0 END), 0.0) AS total_usd,
            COALESCE(
                SUM(
                    CASE
                        WHEN cost_usd IS NULL
                          OR input_tokens IS NULL
                          OR cached_tokens IS NULL
                          OR output_tokens IS NULL
                          OR reasoning_tokens IS NULL
                        THEN 1
                        ELSE 0
                    END
                ),
                0
            ) AS unknown_count,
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
        ORDER BY u.created_at DESC, u.rowid DESC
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
    elif cost_usd is None or reasoning_tokens is None:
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
        "model": model,
        "response_id": response_id,
        "input_tokens": input_tokens,
        "cached_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cost_usd": cost_usd,
        "status": status,
        "created_at": now,
    }


def _latest_assessment_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT *
        FROM assessments
        ORDER BY created_at ASC, rowid ASC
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


def _portfolio_rankings_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute("SELECT * FROM portfolio_rankings").fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        try:
            item["compared_against"] = json.loads(item.pop("compared_against_json", "[]") or "[]")
        except json.JSONDecodeError:
            item["compared_against"] = []
        out[item["invention_id"]] = item
    return out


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
    rankings = _portfolio_rankings_map(conn)

    items: list[dict[str, Any]] = []
    for row in rows:
        inv = dict(row)
        ass = assessments.get(inv["id"])
        pr = rankings.get(inv["id"])
        if pr and ass and ass.get("potential_score") is not None and pr.get("assessed_score_snapshot") is not None:
            pr = {
                **pr,
                "stale": abs(float(ass["potential_score"]) - float(pr["assessed_score_snapshot"])) >= 0.05,
            }
        inv["latest_assessment"] = ass
        inv["portfolio_ranking"] = pr
        items.append(inv)

    # Sort rule (docs/screens.md, docs/rating.md & docs/portfolio-ranking.md):
    # High-confidence (>= 0.75) with a score sort first by calibrated priority (or isolated score DESC);
    # preliminary or unrated items stay visible below, ordered by updated_at DESC.
    def _effective_sort_score(item: dict[str, Any]) -> float:
        ass = item["latest_assessment"]
        base = float(ass["potential_score"])
        pr = item.get("portfolio_ranking")
        if pr and not pr.get("stale"):
            adj = float(pr.get("priority_adjustment") or 0.0)
            return max(0.0, min(100.0, base + adj))
        return base

    high_conf = [
        x
        for x in items
        if x.get("latest_assessment")
        and not x["latest_assessment"]["is_preliminary"]
        and x["latest_assessment"].get("potential_score") is not None
    ]
    high_conf.sort(
        key=lambda x: (
            -_effective_sort_score(x),
            (
                int(x["portfolio_ranking"]["effective_rank"])
                if x.get("portfolio_ranking") and not x["portfolio_ranking"].get("stale")
                else 999999
            ),
            -float(x["latest_assessment"]["potential_score"]),
            x["updated_at"],
        )
    )
    prelim_or_unrated = [
        x
        for x in items
        if not (
            x.get("latest_assessment")
            and not x["latest_assessment"]["is_preliminary"]
            and x["latest_assessment"].get("potential_score") is not None
        )
    ]
    return high_conf + prelim_or_unrated


def create_invention(conn: sqlite3.Connection, name: str, starter_sentence: str) -> dict[str, Any]:
    clean_name = name.strip()
    clean_sentence = starter_sentence.strip()
    if not clean_name:
        raise ValueError("Invention name is required.")
    if not clean_sentence:
        raise ValueError("A concept description is required.")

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


def delete_invention(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    videos_root: Path | None = None,
) -> bool:
    # Clean up virtual tables explicitly since SQLite virtual tables don't participate in FK CASCADE
    conn.execute("DELETE FROM vec_memory_items WHERE invention_id = ?", (invention_id,))
    conn.execute("DELETE FROM fts_memory_items WHERE invention_id = ?", (invention_id,))
    conn.execute("DELETE FROM vec_conversation_turns WHERE invention_id = ?", (invention_id,))
    cur = conn.execute("DELETE FROM inventions WHERE id = ?", (invention_id,))
    conn.commit()
    if cur.rowcount > 0 and videos_root is not None:
        inv_media_dir = videos_root / invention_id
        if inv_media_dir.exists() and inv_media_dir.is_dir():
            shutil.rmtree(inv_media_dir, ignore_errors=True)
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


def _sync_spec_entry_memory(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    spec_entry_id: str,
    block: str,
    text: str,
    reason: str,
    source_type: str,
    version: int,
    now: str,
    asset_id: str | None = None,
    video_kinematics: dict[str, Any] | None = None,
    supersedes_ids: list[str] | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Deterministically sync a Confirmed or Rejected Spec entry into Invention Memory at zero LLM token cost."""
    clean_text = text.strip()
    clean_reason = reason.strip()

    if block == "rejected_paths":
        kind = "rejection"
        summary = f"Rejected: {clean_text}" + (f" — Reason: {clean_reason}" if clean_reason else "")
        detail = {"rejected_claim": clean_text, "reason": clean_reason}
    elif block == "how_it_differs":
        kind = "distinction"
        summary = clean_text + (f" — {clean_reason}" if clean_reason else "")
        detail = {"fork": clean_text, "never_assume": clean_reason}
    else:
        kind = "rationale"
        summary = clean_text + (f" — Because: {clean_reason}" if clean_reason else "")
        detail = {"claim": clean_text, "because": clean_reason}

    written = write_memory_item(
        conn,
        mem_id=new_id("mem"),
        invention_id=invention_id,
        kind=kind,
        summary_text=summary,
        detail=detail,
        source_type=source_type,
        spec_entry_id=spec_entry_id,
        asset_id=asset_id,
        version=version,
        now=now,
        supersedes_ids=supersedes_ids,
        settings=settings,
        embed_fn=embed_fn,
    )

    # When an accepted proposal comes from a watched video take, also anchor rich video_grounding
    if asset_id and block != "rejected_paths":
        kin = video_kinematics if isinstance(video_kinematics, dict) else {}
        view_str = str(kin.get("view") or "").strip()
        parts_str = str(kin.get("moving_parts") or "").strip()
        motion_str = str(kin.get("motion_sequence") or clean_reason).strip()
        spoken_str = str(kin.get("spoken_constraint") or clean_text).strip()

        vg_parts = [f"Walkthrough anchor: {clean_text}"]
        if view_str:
            vg_parts.append(f"view={view_str}")
        if parts_str:
            vg_parts.append(f"parts={parts_str}")
        if motion_str and motion_str != clean_text:
            vg_parts.append(f"motion={motion_str}")
        vg_summary = " · ".join(vg_parts)

        vg_detail: dict[str, Any] = {
            "view": view_str or "walkthrough",
            "moving_parts": parts_str,
            "motion_sequence": motion_str,
            "spoken_constraint": spoken_str,
            "asset_id": asset_id,
        }

        write_memory_item(
            conn,
            mem_id=new_id("mem"),
            invention_id=invention_id,
            kind="video_grounding",
            summary_text=vg_summary,
            detail=vg_detail,
            source_type="video",
            spec_entry_id=spec_entry_id,
            asset_id=asset_id,
            version=version,
            now=now,
            settings=settings,
            embed_fn=embed_fn,
        )

    return written


def add_spec_entry(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    block: str,
    text: str,
    reason: str = "",
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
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
    clean_reason = reason.strip()

    conn.execute(
        """
        INSERT INTO spec_entries (
            id, invention_id, block, status, text, reason, target_entry_id, source, spec_version, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, NULL, 'inventor', ?, ?, ?)
        """,
        (entry_id, invention_id, block, status, clean_text, clean_reason, new_ver, now, now),
    )

    _sync_spec_entry_memory(
        conn,
        invention_id=invention_id,
        spec_entry_id=entry_id,
        block=block,
        text=clean_text,
        reason=clean_reason,
        source_type="inventor",
        version=new_ver,
        now=now,
        settings=settings,
        embed_fn=embed_fn,
    )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def confirm_rd_spec_entry(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    block: str,
    text: str,
    reason: str = "",
    commit: bool = True,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Confirm an inventor-selected R&D Co-Engineer option directly into the Live Spec and Invention Memory."""
    if block not in SPEC_BLOCKS:
        raise ValueError(f"Invalid spec block '{block}'.")
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Spec entry text cannot be empty.")

    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    clean_reason = reason.strip()
    norm_target = " ".join(clean_text.lower().split())

    existing_rows = conn.execute(
        "SELECT * FROM spec_entries WHERE invention_id = ? AND block = ?",
        (invention_id, block),
    ).fetchall()
    for r in existing_rows:
        r_norm = " ".join(str(r["text"] or "").lower().split())
        if r_norm == norm_target:
            if r["status"] == "proposed":
                now = utc_now_iso()
                new_ver = _bump_spec_version(conn, invention_id, now)
                next_status = "rejected" if block == "rejected_paths" else "confirmed"
                final_reason = clean_reason or str(r["reason"] or "").strip()
                conn.execute(
                    """
                    UPDATE spec_entries
                    SET status = ?, reason = ?, source = 'rd_co_engineer', spec_version = ?, updated_at = ?
                    WHERE id = ? AND invention_id = ?
                    """,
                    (next_status, final_reason, new_ver, now, r["id"], invention_id),
                )
                _sync_spec_entry_memory(
                    conn,
                    invention_id=invention_id,
                    spec_entry_id=r["id"],
                    block=block,
                    text=clean_text,
                    reason=final_reason,
                    source_type="rd_co_engineer",
                    version=new_ver,
                    now=now,
                    settings=settings,
                    embed_fn=embed_fn,
                )
                if commit:
                    conn.commit()
                return {
                    "id": r["id"],
                    "block": block,
                    "status": next_status,
                    "text": clean_text,
                    "reason": final_reason,
                    "source": "rd_co_engineer",
                    "spec_version": new_ver,
                }
            return {
                "id": r["id"],
                "block": r["block"],
                "status": r["status"],
                "text": r["text"],
                "reason": r["reason"],
                "source": r["source"],
                "spec_version": int(r["spec_version"]),
            }

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)
    status = "rejected" if block == "rejected_paths" else "confirmed"
    entry_id = new_id("spc")

    conn.execute(
        """
        INSERT INTO spec_entries (
            id, invention_id, block, status, text, reason, target_entry_id, source, spec_version, created_at, updated_at, action
        )
        VALUES (?, ?, ?, ?, ?, ?, NULL, 'rd_co_engineer', ?, ?, ?, 'add')
        """,
        (entry_id, invention_id, block, status, clean_text, clean_reason, new_ver, now, now),
    )

    _sync_spec_entry_memory(
        conn,
        invention_id=invention_id,
        spec_entry_id=entry_id,
        block=block,
        text=clean_text,
        reason=clean_reason,
        source_type="rd_co_engineer",
        version=new_ver,
        now=now,
        settings=settings,
        embed_fn=embed_fn,
    )

    if commit:
        conn.commit()

    return {
        "id": entry_id,
        "block": block,
        "status": status,
        "text": clean_text,
        "reason": clean_reason,
        "source": "rd_co_engineer",
        "spec_version": new_ver,
    }


def update_spec_entry(
    conn: sqlite3.Connection,
    invention_id: str,
    entry_id: str,
    *,
    text: str,
    reason: str | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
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
    next_reason = reason.strip() if reason is not None else (existing["reason"] or "")

    # If editing a pending replacement proposal directly, apply the edited wording onto its target entry cleanly
    target_id = existing["target_entry_id"] if existing["status"] == "proposed" else None
    target_row = (
        conn.execute(
            "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
            (target_id, invention_id),
        ).fetchone()
        if target_id
        else None
    )

    if target_row is not None:
        final_id = target_row["id"]
        final_block = target_row["block"]
        next_status = "rejected" if final_block == "rejected_paths" else "confirmed"
        retired_ids = supersede_memory_for_spec_entry(conn, final_id, new_ver)
        conn.execute(
            """
            UPDATE spec_entries
            SET text = ?, reason = ?, status = ?, target_entry_id = NULL, source = 'inventor', spec_version = ?, updated_at = ?
            WHERE id = ? AND invention_id = ?
            """,
            (clean_text, next_reason, next_status, new_ver, now, final_id, invention_id),
        )
        conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (entry_id, invention_id))
    else:
        final_id = entry_id
        final_block = existing["block"]
        next_status = "rejected" if final_block == "rejected_paths" else "confirmed"
        retired_ids = supersede_memory_for_spec_entry(conn, entry_id, new_ver)
        conn.execute(
            """
            UPDATE spec_entries
            SET text = ?, reason = ?, status = ?, target_entry_id = NULL, source = 'inventor', spec_version = ?, updated_at = ?
            WHERE id = ? AND invention_id = ?
            """,
            (clean_text, next_reason, next_status, new_ver, now, entry_id, invention_id),
        )

    _sync_spec_entry_memory(
        conn,
        invention_id=invention_id,
        spec_entry_id=final_id,
        block=final_block,
        text=clean_text,
        reason=next_reason,
        source_type="inventor",
        version=new_ver,
        now=now,
        supersedes_ids=retired_ids,
        settings=settings,
        embed_fn=embed_fn,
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
    supersede_memory_for_spec_entry(conn, entry_id, new_ver)
    conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (entry_id, invention_id))
    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def accept_spec_proposal(
    conn: sqlite3.Connection,
    invention_id: str,
    proposal_id: str,
    *,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    proposal = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ? AND status = 'proposed'",
        (proposal_id, invention_id),
    ).fetchone()
    if not proposal:
        raise KeyError("Pending proposal not found.")

    now = utc_now_iso()
    new_ver = _bump_spec_version(conn, invention_id, now)

    target_id = proposal["target_entry_id"]
    prop_action = proposal["action"] if "action" in proposal.keys() else ("replace" if target_id else "add")

    # If the proposal is to remove an existing confirmed entry
    if prop_action == "remove" and target_id:
        target = conn.execute(
            "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
            (target_id, invention_id),
        ).fetchone()
        if target:
            supersede_memory_for_spec_entry(conn, target_id, new_ver)
            conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (target_id, invention_id))
        conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (proposal_id, invention_id))
        conn.commit()
        detail = get_invention_detail(conn, invention_id)
        assert detail is not None
        return detail

    final_entry_id = proposal_id
    final_block = proposal["block"]
    retired_ids: list[str] = []

    if target_id:
        target = conn.execute(
            "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ?",
            (target_id, invention_id),
        ).fetchone()
        if target:
            retired_ids = supersede_memory_for_spec_entry(conn, target_id, new_ver)
            final_block = target["block"]
            next_status = "rejected" if final_block == "rejected_paths" else "confirmed"
            conn.execute(
                """
                UPDATE spec_entries
                SET text = ?, reason = ?, status = ?, target_entry_id = NULL, source = ?, spec_version = ?, updated_at = ?, action = 'replace'
                WHERE id = ? AND invention_id = ?
                """,
                (
                    proposal["text"],
                    proposal["reason"],
                    next_status,
                    proposal["source"],
                    new_ver,
                    now,
                    target_id,
                    invention_id,
                ),
            )
            conn.execute("DELETE FROM spec_entries WHERE id = ?", (proposal_id,))
            final_entry_id = target_id
        else:
            next_status = "rejected" if final_block == "rejected_paths" else "confirmed"
            conn.execute(
                """
                UPDATE spec_entries
                SET status = ?, target_entry_id = NULL, spec_version = ?, updated_at = ?
                WHERE id = ?
                """,
                (next_status, new_ver, now, proposal_id),
            )
    else:
        next_status = "rejected" if final_block == "rejected_paths" else "confirmed"
        conn.execute(
            """
            UPDATE spec_entries
            SET status = ?, spec_version = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_status, new_ver, now, proposal_id),
        )

    src = str(proposal["source"] or "")
    asset_id: str | None = None
    if src.startswith("video:") and ":" in src:
        remainder = src.split(":", 1)[1]
        asset_id = remainder.split(":", 1)[0] if ":" in remainder else remainder
    video_kinematics: dict[str, Any] | None = None
    if asset_id:
        asset_row = conn.execute(
            "SELECT views_json FROM video_assets WHERE id = ? AND invention_id = ?",
            (asset_id, invention_id),
        ).fetchone()
        if asset_row and asset_row["views_json"]:
            try:
                views_meta = json.loads(asset_row["views_json"])
                if isinstance(views_meta, dict):
                    kin_map = views_meta.get("proposal_kinematics")
                    if isinstance(kin_map, dict) and isinstance(kin_map.get(proposal_id), dict):
                        video_kinematics = kin_map[proposal_id]
            except json.JSONDecodeError:
                video_kinematics = None

    _sync_spec_entry_memory(
        conn,
        invention_id=invention_id,
        spec_entry_id=final_entry_id,
        block=final_block,
        text=proposal["text"],
        reason=proposal["reason"] or "",
        source_type="accepted_proposal",
        version=new_ver,
        now=now,
        asset_id=asset_id,
        video_kinematics=video_kinematics,
        supersedes_ids=retired_ids,
        settings=settings,
        embed_fn=embed_fn,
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
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    proposal = conn.execute(
        "SELECT * FROM spec_entries WHERE id = ? AND invention_id = ? AND status = 'proposed'",
        (proposal_id, invention_id),
    ).fetchone()
    if not proposal:
        raise KeyError("Pending proposal not found.")

    prop_action = proposal["action"] if "action" in proposal.keys() else "add"

    # If the proposal was to REMOVE an existing entry, and the inventor rejects it:
    # Keep the existing entry intact; dismiss the removal proposal without adding to rejected_paths.
    if prop_action == "remove":
        conn.execute("DELETE FROM spec_entries WHERE id = ? AND invention_id = ?", (proposal_id, invention_id))
        conn.commit()
        detail = get_invention_detail(conn, invention_id)
        assert detail is not None
        return detail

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

    _sync_spec_entry_memory(
        conn,
        invention_id=invention_id,
        spec_entry_id=proposal_id,
        block="rejected_paths",
        text=proposal["text"],
        reason=rej_reason,
        source_type="rejected_proposal",
        version=new_ver,
        now=now,
        settings=settings,
        embed_fn=embed_fn,
    )

    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def append_message(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    msg_id = new_id("msg")
    now = utc_now_iso()
    meta_dict = metadata or {}
    conn.execute(
        """
        INSERT INTO messages (id, invention_id, role, content, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (msg_id, invention_id, role, content, json.dumps(meta_dict), now),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    if commit:
        conn.commit()
    return {
        "id": msg_id,
        "invention_id": invention_id,
        "role": role,
        "content": content,
        "metadata": meta_dict,
        "created_at": now,
    }


def stage_spec_proposals(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    proposals: list[dict[str, Any]],
    source: str = "ember",
    commit: bool = False,
) -> list[dict[str, Any]]:
    """Insert Ember's structured spec_proposals strictly as status='proposed' (never Confirmed, never indexed in memory)."""
    if not proposals:
        return []

    inv = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    current_ver = int(inv["spec_version"])

    existing_rows = conn.execute(
        "SELECT id, block, status, text, target_entry_id, action FROM spec_entries WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    confirmed_by_id = {r["id"]: dict(r) for r in existing_rows if r["status"] == "confirmed"}
    pending_removals = {
        r["target_entry_id"]
        for r in existing_rows
        if r["status"] == "proposed" and r["action"] == "remove" and r["target_entry_id"]
    }
    existing_norm = {
        (r["block"], " ".join(str(r["text"]).lower().split()))
        for r in existing_rows
        if r["status"] in ("confirmed", "proposed", "rejected")
    }

    now = utc_now_iso()
    staged: list[dict[str, Any]] = []
    for raw in proposals[:6]:
        if not isinstance(raw, dict):
            continue
        action = str(raw.get("action") or "add").strip().lower()
        block = str(raw.get("block") or "concept_mechanism").strip()
        text = str(raw.get("text") or "").strip()
        reason = str(raw.get("reason") or "").strip()
        raw_target = raw.get("target_entry_id")
        target_id = str(raw_target).strip() if isinstance(raw_target, str) and raw_target.strip() else None

        if action not in ("add", "replace", "remove", "reject_branch"):
            action = "add"

        if action == "reject_branch":
            block = "rejected_paths"
            target_id = None
        if block not in SPEC_BLOCKS:
            continue

        if action == "remove":
            if not target_id or target_id not in confirmed_by_id:
                # Remove proposal without a valid confirmed target cannot be staged
                continue
            if target_id in pending_removals:
                continue
            target_entry = confirmed_by_id[target_id]
            block = target_entry["block"]
            if not text:
                text = target_entry["text"]
            pending_removals.add(target_id)
        elif action == "replace":
            if target_id and target_id in confirmed_by_id:
                target_entry = confirmed_by_id[target_id]
                block = target_entry["block"]
            else:
                target_id = None
                action = "add"
        else:
            target_id = None

        if not text:
            continue

        if action != "remove":
            norm_key = (block, " ".join(text.lower().split()))
            if norm_key in existing_norm:
                continue
            existing_norm.add(norm_key)

        prop_id = new_id("spc")
        conn.execute(
            """
            INSERT INTO spec_entries (
                id, invention_id, block, status, text, reason, target_entry_id, source, spec_version, created_at, updated_at, action
            )
            VALUES (?, ?, ?, 'proposed', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (prop_id, invention_id, block, text, reason, target_id, source, current_ver, now, now, action),
        )
        staged_item: dict[str, Any] = {
            "id": prop_id,
            "action": action,
            "block": block,
            "status": "proposed",
            "text": text,
            "reason": reason,
            "target_entry_id": target_id,
            "source": source,
        }
        if any(raw.get(k) for k in ("view", "moving_parts", "motion_sequence", "spoken_constraint")):
            staged_item["kinematics"] = {
                "view": str(raw.get("view") or "").strip(),
                "moving_parts": str(raw.get("moving_parts") or "").strip(),
                "motion_sequence": str(raw.get("motion_sequence") or "").strip(),
                "spoken_constraint": str(raw.get("spoken_constraint") or "").strip(),
            }
        staged.append(staged_item)

    if commit and staged:
        conn.commit()
    return staged


def retire_pending_video_proposals(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    commit: bool = False,
) -> int:
    """Retire still-pending proposals from previous video takes without touching Confirmed or Rejected entries."""
    cur = conn.execute(
        """
        DELETE FROM spec_entries
        WHERE invention_id = ? AND status = 'proposed' AND source LIKE 'video:%'
        """,
        (invention_id,),
    )
    if commit:
        conn.commit()
    return int(cur.rowcount or 0)


def save_sketch_sheet(
    conn: sqlite3.Connection,
    invention_id: str,
    views: dict[str, Any],
) -> dict[str, Any]:
    """Persist per-invention multi-view sketch strokes without touching video takes."""
    inv = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    sanitized: dict[str, list[dict[str, Any]]] = {}
    for key in SKETCH_VIEW_KEYS:
        raw_strokes = views.get(key) if isinstance(views, dict) else None
        if isinstance(raw_strokes, list):
            sanitized[key] = [s for s in raw_strokes[:1500] if isinstance(s, dict)]
        else:
            sanitized[key] = []

    sheet_id = f"skt_{invention_id}"
    now = utc_now_iso()
    payload_str = json.dumps(sanitized)
    conn.execute(
        """
        INSERT INTO video_assets (
            id, invention_id, source_kind, raw_path, edited_path,
            duration_sec, estimated_input_tokens, views_json, status, error_detail, created_at, updated_at
        )
        VALUES (?, ?, 'walkthrough', ?, NULL, NULL, NULL, ?, 'draft', NULL, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            views_json = excluded.views_json,
            updated_at = excluded.updated_at
        """,
        (sheet_id, invention_id, SKETCH_SHEET_SENTINEL, payload_str, now, now),
    )
    conn.commit()
    return sanitized


def _deserialize_video_asset(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    a = dict(row)
    try:
        a["views"] = json.loads(a.pop("views_json", "{}") or "{}")
    except json.JSONDecodeError:
        a["views"] = {}
    # Do not leak internal filesystem paths directly as primary UI URLs, keep boolean flags handy
    a["has_edited_mp4"] = bool(a.get("edited_path") and Path(str(a["edited_path"])).exists())
    return a


def create_video_asset(
    conn: sqlite3.Connection,
    *,
    asset_id: str | None = None,
    invention_id: str,
    source_kind: str,
    raw_path: str,
    edited_path: str | None = None,
    duration_sec: float | None = None,
    estimated_input_tokens: int | None = None,
    views_meta: dict[str, Any] | None = None,
    status: str = "ready",
    error_detail: str | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    vid = asset_id or new_id("vid")
    now = utc_now_iso()
    views_str = json.dumps(views_meta or {})
    conn.execute(
        """
        INSERT INTO video_assets (
            id, invention_id, source_kind, raw_path, edited_path,
            duration_sec, estimated_input_tokens, views_json, status, error_detail, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            vid,
            invention_id,
            source_kind,
            raw_path,
            edited_path,
            duration_sec,
            estimated_input_tokens,
            views_str,
            status,
            error_detail,
            now,
            now,
        ),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    if commit:
        conn.commit()
    row = conn.execute("SELECT * FROM video_assets WHERE id = ? AND invention_id = ?", (vid, invention_id)).fetchone()
    assert row is not None
    return _deserialize_video_asset(row)


def update_video_asset(
    conn: sqlite3.Connection,
    *,
    asset_id: str,
    invention_id: str,
    edited_path: str | None = None,
    duration_sec: float | None = None,
    estimated_input_tokens: int | None = None,
    views_meta: dict[str, Any] | None = None,
    status: str | None = None,
    error_detail: str | None = None,
    clear_error: bool = False,
    commit: bool = True,
) -> dict[str, Any]:
    existing = conn.execute(
        "SELECT * FROM video_assets WHERE id = ? AND invention_id = ?",
        (asset_id, invention_id),
    ).fetchone()
    if not existing:
        raise KeyError("Video asset not found.")

    now = utc_now_iso()
    next_edited = edited_path if edited_path is not None else existing["edited_path"]
    next_dur = duration_sec if duration_sec is not None else existing["duration_sec"]
    next_tok = estimated_input_tokens if estimated_input_tokens is not None else existing["estimated_input_tokens"]
    next_views = json.dumps(views_meta) if views_meta is not None else existing["views_json"]
    next_status = status if status is not None else existing["status"]
    next_err = None if clear_error else (error_detail if error_detail is not None else existing["error_detail"])

    conn.execute(
        """
        UPDATE video_assets
        SET edited_path = ?,
            duration_sec = ?,
            estimated_input_tokens = ?,
            views_json = ?,
            status = ?,
            error_detail = ?,
            updated_at = ?
        WHERE id = ? AND invention_id = ?
        """,
        (next_edited, next_dur, next_tok, next_views, next_status, next_err, now, asset_id, invention_id),
    )
    if commit:
        conn.commit()
    updated = conn.execute(
        "SELECT * FROM video_assets WHERE id = ? AND invention_id = ?",
        (asset_id, invention_id),
    ).fetchone()
    assert updated is not None
    return _deserialize_video_asset(updated)


def get_video_asset(
    conn: sqlite3.Connection,
    invention_id: str,
    asset_id: str,
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM video_assets WHERE id = ? AND invention_id = ? AND raw_path != ?",
        (asset_id, invention_id, SKETCH_SHEET_SENTINEL),
    ).fetchone()
    if not row:
        return None
    return _deserialize_video_asset(row)


def record_inventor_stated_guards(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    guards: list[dict[str, Any]],
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
    commit: bool = False,
) -> list[dict[str, Any]]:
    """Record ONLY explicit rejection, distinction, or drift_correction stated by the inventor in chat."""
    if not guards:
        return []

    inv = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    ver = int(inv["spec_version"])
    now = utc_now_iso()

    allowed_kinds = {"rejection", "distinction", "drift_correction"}
    written_list: list[dict[str, Any]] = []

    for g in guards[:4]:
        if not isinstance(g, dict):
            continue
        kind = str(g.get("kind") or "").strip()
        if kind not in allowed_kinds:
            continue
        summary = str(g.get("summary") or "").strip()
        lhs = g.get("attractor_or_wrong_assumption")
        lhs_str = str(lhs).strip() if isinstance(lhs, str) and lhs.strip() else ""
        rhs_str = str(g.get("fork_or_correction_or_reason") or "").strip()

        if not summary and not rhs_str:
            continue
        if not summary:
            summary = f"{lhs_str} — {rhs_str}" if lhs_str else rhs_str

        if kind == "distinction":
            detail = {"attractor": lhs_str, "fork": rhs_str}
        elif kind == "drift_correction":
            detail = {"wrong_assumption": lhs_str, "correction": rhs_str}
        else:
            detail = {"rejected_claim": lhs_str or summary, "reason": rhs_str}

        res = write_memory_item(
            conn,
            mem_id=new_id("mem"),
            invention_id=invention_id,
            kind=kind,
            summary_text=summary,
            detail=detail,
            source_type="chat_correction",
            spec_entry_id=None,
            version=ver,
            now=now,
            settings=settings,
            embed_fn=embed_fn,
        )
        written_list.append(res)

    if commit and written_list:
        conn.commit()
    return written_list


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
        "SELECT * FROM messages WHERE invention_id = ? ORDER BY created_at ASC, rowid ASC",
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
    sketch_sheet: dict[str, list[dict[str, Any]]] = {k: [] for k in SKETCH_VIEW_KEYS}
    for r in asset_rows:
        if r["raw_path"] == SKETCH_SHEET_SENTINEL:
            try:
                parsed_sheet = json.loads(r["views_json"] or "{}")
                if isinstance(parsed_sheet, dict):
                    for k in SKETCH_VIEW_KEYS:
                        if isinstance(parsed_sheet.get(k), list):
                            sketch_sheet[k] = parsed_sheet[k]
            except json.JSONDecodeError:
                pass
            continue
        video_assets.append(_deserialize_video_asset(r))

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
    if comparisons.get("patent"):
        comparisons["patent"] = _sort_patent_cards_by_closeness(comparisons["patent"])

    ass_rows = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 5",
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
        "sketch_sheet": sketch_sheet,
        "video_assets": video_assets,
        "verdict_reports": verdict_reports,
        "comparisons": comparisons,
        "latest_assessment": assessments[0] if assessments else None,
        "assessment_history": assessments,
        "memory_counts": memory_counts,
    }


def record_patent_search(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    spec_version: int,
    query: str,
    result_count: int = 0,
    provider: str = "google_patents_serpapi",
    status: str = "succeeded",
    error_message: str | None = None,
) -> dict[str, Any]:
    """Record one patent search attempt (succeeded, cached, or limit_reached)."""
    search_id = new_id("psh")
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO patent_searches (
            id, invention_id, spec_version, query,
            result_count, provider, status, error_message, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            search_id,
            invention_id,
            int(spec_version),
            str(query).strip(),
            int(result_count),
            provider,
            status,
            error_message,
            now,
        ),
    )
    conn.commit()
    return {
        "id": search_id,
        "invention_id": invention_id,
        "spec_version": spec_version,
        "query": query,
        "result_count": result_count,
        "provider": provider,
        "status": status,
        "error_message": error_message,
        "created_at": now,
    }


def count_patent_searches(
    conn: sqlite3.Connection,
    *,
    invention_id: str | None = None,
    status: str = "succeeded",
) -> int:
    """Count billable patent search calls that hit SerpApi."""
    if invention_id:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM patent_searches WHERE invention_id = ? AND status = ?",
            (invention_id, status),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM patent_searches WHERE status = ?",
            (status,),
        ).fetchone()
    return int(row["cnt"]) if row and row["cnt"] is not None else 0


_PATENT_CLOSENESS_SORT_RANK = {
    "close": 0,
    "neighbor": 1,
    "unknown": 2,
    "distant": 3,
}


def _sort_patent_cards_by_closeness(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order patent cards so close/neighbor prior art surfaces first ahead of distant records."""
    def _sort_key(card: dict[str, Any]) -> tuple[int, float]:
        ev = card.get("evidence") if isinstance(card.get("evidence"), dict) else {}
        closeness = str(ev.get("closeness") or "").strip().lower()
        c_rank = _PATENT_CLOSENESS_SORT_RANK.get(closeness, 2)
        try:
            rel_score = float(ev.get("relevance_score") or 0.0)
        except (TypeError, ValueError):
            rel_score = 0.0
        return (c_rank, -rel_score)

    return sorted(cards, key=_sort_key)


def patent_usage_summary(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str | None = None,
) -> dict[str, Any]:
    """Summary of SerpApi search usage against configured limits (0 or negative = uncapped)."""
    total_searches = count_patent_searches(conn, status="succeeded")
    max_total = settings.serpapi_max_searches_total
    max_per_inv = settings.serpapi_max_searches_per_invention
    has_total_cap = max_total > 0
    has_inv_cap = max_per_inv > 0

    inv_searches = (
        count_patent_searches(conn, invention_id=invention_id, status="succeeded")
        if invention_id
        else 0
    )

    return {
        "provider": "google_patents_serpapi",
        "api_key_configured": settings.serpapi_key_configured,
        "total_searches": total_searches,
        "max_total_searches": max_total if has_total_cap else None,
        "total_remaining": max(0, max_total - total_searches) if has_total_cap else None,
        "total_limit_reached": (total_searches >= max_total) if has_total_cap else False,
        "invention_searches": inv_searches if invention_id else None,
        "max_per_invention": max_per_inv if has_inv_cap else None,
        "invention_remaining": (
            max(0, max_per_inv - inv_searches) if (invention_id and has_inv_cap) else None
        ),
        "invention_limit_reached": (
            (inv_searches >= max_per_inv) if (invention_id and has_inv_cap) else False
        ),
    }


def get_cached_patent_cards(
    conn: sqlite3.Connection,
    invention_id: str,
    spec_version: int | None = None,
) -> list[dict[str, Any]]:
    """Retrieve active cached patent comparison cards, optionally matching spec_version."""
    if spec_version is not None:
        rows = conn.execute(
            """
            SELECT * FROM comparison_cards
            WHERE invention_id = ? AND kind = 'patent' AND archived = 0 AND created_version = ?
            ORDER BY created_at DESC
            """,
            (invention_id, int(spec_version)),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM comparison_cards
            WHERE invention_id = ? AND kind = 'patent' AND archived = 0
            ORDER BY created_at DESC
            """,
            (invention_id,),
        ).fetchall()

    cards: list[dict[str, Any]] = []
    for r in rows:
        c = dict(r)
        try:
            c["evidence"] = json.loads(c.pop("evidence_json", "{}") or "{}")
        except json.JSONDecodeError:
            c["evidence"] = {}
        cards.append(c)
    return _sort_patent_cards_by_closeness(cards)


def save_patent_comparison_cards(
    conn: sqlite3.Connection,
    invention_id: str,
    spec_version: int,
    patents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Archive older patent comparison cards and insert fresh ones for this spec_version."""
    conn.execute(
        "UPDATE comparison_cards SET archived = 1 WHERE invention_id = ? AND kind = 'patent'",
        (invention_id,),
    )
    now = utc_now_iso()
    saved: list[dict[str, Any]] = []
    for p in patents:
        cid = new_id("cmp")
        ext_id = str(p.get("external_id") or "").strip()
        title = str(p.get("title") or ext_id or "Untitled Patent").strip()
        evidence_json = json.dumps(p, ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO comparison_cards (
                id, invention_id, kind, external_id_or_url, title,
                shared_function, how_invention_differs, evidence_json,
                created_version, archived, created_at
            ) VALUES (?, ?, 'patent', ?, ?, '', '', ?, ?, 0, ?)
            """,
            (
                cid,
                invention_id,
                ext_id or p.get("url", ""),
                title,
                evidence_json,
                int(spec_version),
                now,
            ),
        )
        saved.append({
            "id": cid,
            "invention_id": invention_id,
            "kind": "patent",
            "external_id_or_url": ext_id or p.get("url", ""),
            "title": title,
            "evidence": p,
            "created_version": int(spec_version),
            "created_at": now,
        })
    conn.commit()
    return saved


_TRACKING_QUERY_KEYS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "msclkid",
        "srsltid",
    }
)
_PLACEHOLDER_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "example.com",
        "www.example.com",
        "example.org",
        "example.net",
    }
)


def normalize_comparable_url(raw_url: str) -> str | None:
    """Validate and normalize an http(s) URL for strict product-source verification."""
    text = str(raw_url or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return None
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return None
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower().strip(".")
    if not host or "." not in host or host in _PLACEHOLDER_HOSTS or host.endswith(".invalid"):
        return None

    netloc = host
    if parsed.port and not ((scheme == "http" and parsed.port == 80) or (scheme == "https" and parsed.port == 443)):
        netloc = f"{host}:{parsed.port}"

    clean_path = parsed.path or "/"
    if clean_path != "/" and clean_path.endswith("/"):
        clean_path = clean_path.rstrip("/")

    kept_q: list[tuple[str, str]] = []
    for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False):
        if k.lower() in _TRACKING_QUERY_KEYS or k.lower().startswith("utm_"):
            continue
        kept_q.append((k, v))
    clean_query = urllib.parse.urlencode(kept_q, doseq=True)
    return urllib.parse.urlunsplit((scheme, netloc, clean_path, clean_query, ""))


def _norm_patent_key(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(raw or "").upper())


def update_patent_comparison_analyses(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    patent_comparisons: list[dict[str, Any]],
    commit: bool = True,
) -> list[dict[str, Any]]:
    """Attach Ember's closeness and mechanical-fork analysis onto active patent comparison_cards."""
    rows = conn.execute(
        """
        SELECT * FROM comparison_cards
        WHERE invention_id = ? AND kind = 'patent' AND archived = 0
        ORDER BY created_at DESC
        """,
        (invention_id,),
    ).fetchall()
    if not rows:
        return []

    by_norm: dict[str, dict[str, Any]] = {}
    for comp in patent_comparisons or []:
        if not isinstance(comp, dict):
            continue
        pub = str(comp.get("publication_number") or comp.get("external_id") or "").strip()
        nk = _norm_patent_key(pub)
        if nk:
            by_norm[nk] = comp

    updated_cards: list[dict[str, Any]] = []
    for r in rows:
        card = dict(r)
        try:
            ev = json.loads(card.get("evidence_json") or "{}")
            if not isinstance(ev, dict):
                ev = {}
        except json.JSONDecodeError:
            ev = {}

        ext_key = _norm_patent_key(card["external_id_or_url"])
        ev_id_key = _norm_patent_key(ev.get("external_id") or "")
        matched = by_norm.get(ext_key) or by_norm.get(ev_id_key)
        if matched is None:
            for nk, comp_item in by_norm.items():
                if nk and (nk in ext_key or (ext_key and ext_key in nk)):
                    matched = comp_item
                    break

        shared_fn = card["shared_function"] or ""
        fork_diff = card["how_invention_differs"] or ""
        if matched is not None:
            shared_fn = str(matched.get("shared_function") or shared_fn).strip()
            fork_diff = str(matched.get("mechanical_fork") or matched.get("how_invention_differs") or fork_diff).strip()
            closeness = str(matched.get("closeness") or "").strip()
            if closeness:
                ev["closeness"] = closeness

        # Ensure clickable public Google Patents URL is always present
        pub_id = str(ev.get("external_id") or card["external_id_or_url"] or "").strip()
        if not ev.get("url") and pub_id and not pub_id.startswith("http"):
            ev["url"] = f"https://patents.google.com/patent/{urllib.parse.quote(pub_id)}/en"

        conn.execute(
            """
            UPDATE comparison_cards
            SET shared_function = ?, how_invention_differs = ?, evidence_json = ?
            WHERE id = ? AND invention_id = ?
            """,
            (shared_fn, fork_diff, json.dumps(ev, ensure_ascii=False), card["id"], invention_id),
        )
        card.pop("evidence_json", None)
        card["shared_function"] = shared_fn
        card["how_invention_differs"] = fork_diff
        card["evidence"] = ev
        updated_cards.append(card)

    if commit:
        conn.commit()
    return _sort_patent_cards_by_closeness(updated_cards)


def add_inventor_product_url(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    url: str,
    title: str = "",
    note: str = "",
) -> dict[str, Any]:
    """Add or restore an inventor-supplied competitor product URL on comparison_cards."""
    inv = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    norm_url = normalize_comparable_url(url)
    if not norm_url:
        raise ValueError("Enter a valid http:// or https:// competitor product URL.")
    parsed = urllib.parse.urlsplit(norm_url)
    if (parsed.hostname or "").lower().endswith("patents.google.com"):
        raise ValueError("Google Patents links belong in Patent Closeness; add a product or vendor page URL here.")

    clean_title = title.strip() or f"{parsed.hostname}{parsed.path if parsed.path != '/' else ''}"[:140]
    clean_note = note.strip()
    now = utc_now_iso()
    spec_ver = int(inv["spec_version"])

    existing_rows = conn.execute(
        "SELECT * FROM comparison_cards WHERE invention_id = ? AND kind = 'product' ORDER BY created_at DESC",
        (invention_id,),
    ).fetchall()
    for r in existing_rows:
        if normalize_comparable_url(r["external_id_or_url"]) == norm_url:
            try:
                ev = json.loads(r["evidence_json"] or "{}")
                if not isinstance(ev, dict):
                    ev = {}
            except json.JSONDecodeError:
                ev = {}
            ev["url"] = norm_url
            ev["source"] = "inventor"
            ev["verified"] = True
            ev["verification_method"] = "inventor_supplied"
            ev.pop("dismissed_by_inventor", None)
            if clean_note:
                ev["inventor_note"] = clean_note
            next_title = title.strip() or r["title"] or clean_title
            next_shared = clean_note or r["shared_function"] or ""
            conn.execute(
                """
                UPDATE comparison_cards
                SET external_id_or_url = ?, title = ?, shared_function = ?,
                    evidence_json = ?, created_version = ?, archived = 0
                WHERE id = ? AND invention_id = ?
                """,
                (
                    norm_url,
                    next_title,
                    next_shared,
                    json.dumps(ev, ensure_ascii=False),
                    spec_ver,
                    r["id"],
                    invention_id,
                ),
            )
            conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
            conn.commit()
            detail = get_invention_detail(conn, invention_id)
            assert detail is not None
            return detail

    cid = new_id("cmp")
    ev_payload = {
        "url": norm_url,
        "source": "inventor",
        "verified": True,
        "verification_method": "inventor_supplied",
        "inventor_note": clean_note,
    }
    conn.execute(
        """
        INSERT INTO comparison_cards (
            id, invention_id, kind, external_id_or_url, title,
            shared_function, how_invention_differs, evidence_json,
            created_version, archived, created_at
        ) VALUES (?, ?, 'product', ?, ?, ?, '', ?, ?, 0, ?)
        """,
        (
            cid,
            invention_id,
            norm_url,
            clean_title,
            clean_note,
            json.dumps(ev_payload, ensure_ascii=False),
            spec_ver,
            now,
        ),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def remove_product_comparison_card(
    conn: sqlite3.Connection,
    invention_id: str,
    card_id: str,
) -> dict[str, Any]:
    """Archive a competitor product URL card and mark it dismissed by the inventor."""
    row = conn.execute(
        "SELECT * FROM comparison_cards WHERE id = ? AND invention_id = ? AND kind = 'product'",
        (card_id, invention_id),
    ).fetchone()
    if not row:
        raise KeyError("Competitor product card not found for this invention.")

    try:
        ev = json.loads(row["evidence_json"] or "{}")
        if not isinstance(ev, dict):
            ev = {}
    except json.JSONDecodeError:
        ev = {}
    ev["dismissed_by_inventor"] = True
    now = utc_now_iso()
    conn.execute(
        """
        UPDATE comparison_cards
        SET archived = 1, evidence_json = ?
        WHERE id = ? AND invention_id = ?
        """,
        (json.dumps(ev, ensure_ascii=False), card_id, invention_id),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    conn.commit()
    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return detail


def get_dismissed_product_urls(conn: sqlite3.Connection, invention_id: str) -> set[str]:
    rows = conn.execute(
        "SELECT external_id_or_url, evidence_json FROM comparison_cards WHERE invention_id = ? AND kind = 'product' AND archived = 1",
        (invention_id,),
    ).fetchall()
    dismissed: set[str] = set()
    for r in rows:
        try:
            ev = json.loads(r["evidence_json"] or "{}")
        except json.JSONDecodeError:
            ev = {}
        if isinstance(ev, dict) and ev.get("dismissed_by_inventor"):
            norm = normalize_comparable_url(r["external_id_or_url"])
            if norm:
                dismissed.add(norm)
    return dismissed


def save_verified_product_cards(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    spec_version: int,
    verified_products: list[dict[str, Any]],
    commit: bool = True,
) -> list[dict[str, Any]]:
    """Persist ONLY verified-URL product candidates while preserving active inventor-supplied URLs."""
    dismissed_urls = get_dismissed_product_urls(conn, invention_id)
    active_rows = conn.execute(
        """
        SELECT * FROM comparison_cards
        WHERE invention_id = ? AND kind = 'product' AND archived = 0
        ORDER BY created_at ASC
        """,
        (invention_id,),
    ).fetchall()

    inventor_by_url: dict[str, dict[str, Any]] = {}
    for r in active_rows:
        try:
            ev = json.loads(r["evidence_json"] or "{}")
            if not isinstance(ev, dict):
                ev = {}
        except json.JSONDecodeError:
            ev = {}
        norm = normalize_comparable_url(r["external_id_or_url"])
        if ev.get("source") == "inventor" and norm:
            inventor_by_url[norm] = {"row": dict(r), "evidence": ev}
        else:
            conn.execute(
                "UPDATE comparison_cards SET archived = 1 WHERE id = ? AND invention_id = ?",
                (r["id"], invention_id),
            )

    now = utc_now_iso()
    seen_norms: set[str] = set()
    saved_cards: list[dict[str, Any]] = []

    for item in verified_products:
        if not isinstance(item, dict):
            continue
        norm_url = normalize_comparable_url(str(item.get("url") or ""))
        if not norm_url or norm_url in seen_norms:
            continue
        if norm_url in dismissed_urls and norm_url not in inventor_by_url:
            continue
        seen_norms.add(norm_url)

        title = str(item.get("title") or norm_url).strip()[:200]
        shared_fn = str(item.get("shared_function") or "").strip()
        how_diff = str(item.get("how_invention_differs") or "").strip()

        if norm_url in inventor_by_url:
            inv_entry = inventor_by_url[norm_url]
            row_id = inv_entry["row"]["id"]
            ev = dict(inv_entry["evidence"])
            ev.update(
                {
                    "url": norm_url,
                    "source": "inventor",
                    "verified": True,
                    "price_signal": item.get("price_signal") or ev.get("price_signal") or "unknown",
                    "review_signal": item.get("review_signal") or ev.get("review_signal") or "unknown",
                    "overlap_kind": item.get("overlap_kind") or ev.get("overlap_kind") or "neighbor",
                }
            )
            final_title = title if title and title != norm_url else inv_entry["row"]["title"]
            final_shared = shared_fn or inv_entry["row"]["shared_function"] or ""
            final_diff = how_diff or inv_entry["row"]["how_invention_differs"] or ""
            conn.execute(
                """
                UPDATE comparison_cards
                SET title = ?, shared_function = ?, how_invention_differs = ?,
                    evidence_json = ?, created_version = ?, archived = 0
                WHERE id = ? AND invention_id = ?
                """,
                (
                    final_title,
                    final_shared,
                    final_diff,
                    json.dumps(ev, ensure_ascii=False),
                    int(spec_version),
                    row_id,
                    invention_id,
                ),
            )
            saved_cards.append(
                {
                    "id": row_id,
                    "invention_id": invention_id,
                    "kind": "product",
                    "external_id_or_url": norm_url,
                    "title": final_title,
                    "shared_function": final_shared,
                    "how_invention_differs": final_diff,
                    "evidence": ev,
                    "created_version": int(spec_version),
                }
            )
        else:
            cid = new_id("cmp")
            ev = {
                "url": norm_url,
                "source": str(item.get("source") or "web_search"),
                "verified": True,
                "verification_method": str(item.get("verification_method") or "web_search_grounding"),
                "price_signal": str(item.get("price_signal") or "unknown"),
                "review_signal": str(item.get("review_signal") or "unknown"),
                "overlap_kind": str(item.get("overlap_kind") or "neighbor"),
            }
            if item.get("snippet"):
                ev["snippet"] = str(item["snippet"])[:360]
            conn.execute(
                """
                INSERT INTO comparison_cards (
                    id, invention_id, kind, external_id_or_url, title,
                    shared_function, how_invention_differs, evidence_json,
                    created_version, archived, created_at
                ) VALUES (?, ?, 'product', ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    cid,
                    invention_id,
                    norm_url,
                    title,
                    shared_fn,
                    how_diff,
                    json.dumps(ev, ensure_ascii=False),
                    int(spec_version),
                    now,
                ),
            )
            saved_cards.append(
                {
                    "id": cid,
                    "invention_id": invention_id,
                    "kind": "product",
                    "external_id_or_url": norm_url,
                    "title": title,
                    "shared_function": shared_fn,
                    "how_invention_differs": how_diff,
                    "evidence": ev,
                    "created_version": int(spec_version),
                }
            )

    # Preserve any remaining inventor URLs that were not mentioned in verified_products
    for norm_url, inv_entry in inventor_by_url.items():
        if norm_url not in seen_norms:
            r = inv_entry["row"]
            saved_cards.append(
                {
                    "id": r["id"],
                    "invention_id": invention_id,
                    "kind": "product",
                    "external_id_or_url": r["external_id_or_url"],
                    "title": r["title"],
                    "shared_function": r["shared_function"],
                    "how_invention_differs": r["how_invention_differs"],
                    "evidence": inv_entry["evidence"],
                    "created_version": r["created_version"],
                }
            )

    if commit:
        conn.commit()
    return saved_cards


def upsert_verdict_report(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    section: str,
    status: str,
    summary_text: str,
    payload: dict[str, Any],
    spec_version: int,
    commit: bool = True,
) -> dict[str, Any]:
    """Insert or update a structured Viability Verdict section report for an invention."""
    if section not in VERDICT_SECTIONS:
        raise ValueError(f"Invalid verdict section '{section}'.")
    if status not in ("idle", "running", "succeeded", "failed"):
        raise ValueError(f"Invalid verdict status '{status}'.")

    now = utc_now_iso()
    rep_id = new_id("vrd")
    payload_str = json.dumps(payload or {}, ensure_ascii=False)
    conn.execute(
        """
        INSERT INTO verdict_reports (
            id, invention_id, section, status, summary_text, payload_json, spec_version, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(invention_id, section) DO UPDATE SET
            status = excluded.status,
            summary_text = excluded.summary_text,
            payload_json = excluded.payload_json,
            spec_version = excluded.spec_version,
            updated_at = excluded.updated_at
        """,
        (rep_id, invention_id, section, status, summary_text.strip(), payload_str, int(spec_version), now),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    if commit:
        conn.commit()

    row = conn.execute(
        "SELECT * FROM verdict_reports WHERE invention_id = ? AND section = ?",
        (invention_id, section),
    ).fetchone()
    assert row is not None
    out = dict(row)
    out["payload"] = payload or {}
    out.pop("payload_json", None)
    return out


def record_verdict_distinction_guards(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    guards: list[dict[str, Any]],
    source_type: str,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
    commit: bool = False,
) -> list[dict[str, Any]]:
    """Distill patent or product mechanical/functional forks into active distinction guardrails."""
    if not guards:
        return []
    inv = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    ver = int(inv["spec_version"])
    now = utc_now_iso()

    written: list[dict[str, Any]] = []
    for raw in guards[:3]:
        if not isinstance(raw, dict):
            continue
        attractor = str(raw.get("attractor") or "").strip()
        fork = str(raw.get("fork") or "").strip()
        never_assume = str(raw.get("never_assume") or "").strip()
        if not attractor or not fork:
            continue
        summary_parts = [f"Attractor: {attractor}. Fork: {fork}."]
        if never_assume:
            summary_parts.append(f"Never assume: {never_assume}.")
        summary = " ".join(summary_parts)
        res = write_memory_item(
            conn,
            mem_id=new_id("mem"),
            invention_id=invention_id,
            kind="distinction",
            summary_text=summary,
            detail={
                "attractor": attractor,
                "fork": fork,
                "never_assume": never_assume,
            },
            source_type=source_type,
            spec_entry_id=None,
            version=ver,
            now=now,
            settings=settings,
            embed_fn=embed_fn,
        )
        written.append(res)

    if commit and written:
        conn.commit()
    return written


def calculate_viability_score(criteria_input: dict[str, Any]) -> dict[str, Any]:
    """Deterministically calculate Potential Score (0-100), Evidence Confidence (0-1), and Preliminary flag (docs/rating.md)."""
    normalized_criteria: dict[str, dict[str, Any]] = {}
    scored_points = 0.0
    scored_weight = 0

    for key, label, weight in CRITERIA_SPECS:
        raw_entry = criteria_input.get(key) if isinstance(criteria_input, dict) else None
        raw_score = raw_entry.get("score") if isinstance(raw_entry, dict) else None

        clean_score: float | None = None
        if isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool):
            clamped = max(0.0, min(10.0, float(raw_score)))
            clean_score = round(clamped, 1)

        points: float | None = None
        if clean_score is not None:
            points = round((clean_score / 10.0) * float(weight), 3)
            scored_points += (clean_score / 10.0) * float(weight)
            scored_weight += weight

        rationale = str(raw_entry.get("rationale") or "").strip() if isinstance(raw_entry, dict) else ""
        challenge_note = str(raw_entry.get("challenge_note") or "").strip() if isinstance(raw_entry, dict) else ""
        pass1_score = raw_entry.get("pass1_score") if isinstance(raw_entry, dict) else None
        if isinstance(pass1_score, (int, float)) and not isinstance(pass1_score, bool):
            pass1_clean: float | None = round(max(0.0, min(10.0, float(pass1_score))), 1)
        else:
            pass1_clean = None

        entry_out: dict[str, Any] = {
            "key": key,
            "label": label,
            "weight": weight,
            "score": clean_score,
            "points": points,
            "rationale": rationale,
        }
        if challenge_note:
            entry_out["challenge_note"] = challenge_note
        if pass1_clean is not None:
            entry_out["pass1_score"] = pass1_clean
        normalized_criteria[key] = entry_out

    confidence = round(scored_weight / 100.0, 4)
    if scored_weight > 0:
        potential_score: float | None = round((scored_points / float(scored_weight)) * 100.0, 1)
    else:
        potential_score = None

    if confidence >= 0.75:
        confidence_band = "high"
    elif confidence >= 0.40:
        confidence_band = "medium"
    else:
        confidence_band = "low"

    is_preliminary = bool(confidence < 0.75 or potential_score is None)
    return {
        "potential_score": potential_score,
        "confidence": confidence,
        "confidence_band": confidence_band,
        "is_preliminary": is_preliminary,
        "scored_weight": scored_weight,
        "scored_points": round(scored_points, 2),
        "criteria": normalized_criteria,
    }


def _compute_moved_criterion(
    prev_criteria: dict[str, Any] | None,
    next_criteria: dict[str, dict[str, Any]],
) -> str | None:
    if not isinstance(prev_criteria, dict) or not prev_criteria:
        return None

    best_label: str | None = None
    best_mag = 0.0
    newly_scored_label: str | None = None
    newly_scored_weight = -1

    for key, label, weight in CRITERIA_SPECS:
        prev_item = prev_criteria.get(key) if isinstance(prev_criteria.get(key), dict) else {}
        next_item = next_criteria.get(key) or {}
        p_score = prev_item.get("score")
        n_score = next_item.get("score")

        p_num = float(p_score) if isinstance(p_score, (int, float)) and not isinstance(p_score, bool) else None
        n_num = float(n_score) if isinstance(n_score, (int, float)) and not isinstance(n_score, bool) else None

        if p_num is not None and n_num is not None:
            delta = round(n_num - p_num, 1)
            weighted_mag = abs(delta) * (weight / 10.0)
            if abs(delta) >= 0.1 and weighted_mag > best_mag:
                best_mag = weighted_mag
                sign = "+" if delta > 0 else ""
                best_label = f"{label} ({sign}{delta:g})"
        elif p_num is None and n_num is not None:
            if weight > newly_scored_weight:
                newly_scored_weight = weight
                newly_scored_label = f"{label} (scored {n_num:g}/10)"
        elif p_num is not None and n_num is None and best_label is None:
            newly_scored_label = f"{label} (cleared)"

    return best_label or newly_scored_label


def save_assessment(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    spec_version: int,
    verdict_label: str,
    strongest_attribute: str,
    biggest_risk: str,
    critical_unknown: str,
    next_action: str,
    criteria: dict[str, Any],
    extra_meta: dict[str, Any] | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Compute exact score + confidence in Python, compute delta against previous score, and persist to assessments."""
    calc = calculate_viability_score(criteria)

    prev_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()

    previous_score: float | None = None
    moved_criterion: str | None = None
    if prev_row is not None:
        if prev_row["potential_score"] is not None:
            previous_score = float(prev_row["potential_score"])
        try:
            prev_crit = json.loads(prev_row["criteria_json"] or "{}")
        except json.JSONDecodeError:
            prev_crit = {}
        moved_criterion = _compute_moved_criterion(prev_crit, calc["criteria"])

    criteria_payload = dict(calc["criteria"])
    if extra_meta:
        criteria_payload["_meta"] = extra_meta

    ass_id = new_id("ass")
    now = utc_now_iso()
    clean_label = verdict_label.strip() or ("Preliminary" if calc["is_preliminary"] else "Proceed with caution")

    conn.execute(
        """
        INSERT INTO assessments (
            id, invention_id, potential_score, confidence, is_preliminary,
            verdict_label, strongest_attribute, biggest_risk, critical_unknown,
            next_action, criteria_json, previous_score, moved_criterion,
            spec_version, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ass_id,
            invention_id,
            calc["potential_score"],
            calc["confidence"],
            1 if calc["is_preliminary"] else 0,
            clean_label,
            strongest_attribute.strip(),
            biggest_risk.strip(),
            critical_unknown.strip(),
            next_action.strip(),
            json.dumps(criteria_payload, ensure_ascii=False),
            previous_score,
            moved_criterion,
            int(spec_version),
            now,
        ),
    )
    conn.execute("UPDATE inventions SET updated_at = ? WHERE id = ?", (now, invention_id))
    if commit:
        conn.commit()

    return {
        "id": ass_id,
        "invention_id": invention_id,
        "potential_score": calc["potential_score"],
        "confidence": calc["confidence"],
        "confidence_band": calc["confidence_band"],
        "is_preliminary": calc["is_preliminary"],
        "verdict_label": clean_label,
        "strongest_attribute": strongest_attribute.strip(),
        "biggest_risk": biggest_risk.strip(),
        "critical_unknown": critical_unknown.strip(),
        "next_action": next_action.strip(),
        "criteria": criteria_payload,
        "previous_score": previous_score,
        "moved_criterion": moved_criterion,
        "spec_version": int(spec_version),
        "created_at": now,
    }


def record_criterion_dispute(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    criterion_key: str,
    note: str,
    wrong_assumption: str = "",
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Deterministically record an inventor's criterion dispute into chat + Invention Memory (zero LLM tokens)."""
    if criterion_key not in CRITERIA_BY_KEY:
        raise ValueError(f"Unknown criterion '{criterion_key}'.")
    clean_note = note.strip()
    if not clean_note:
        raise ValueError("Dispute note cannot be empty.")

    inv = conn.execute("SELECT spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    ver = int(inv["spec_version"])
    now = utc_now_iso()
    label, _weight = CRITERIA_BY_KEY[criterion_key]

    prior_assumption = wrong_assumption.strip()
    if not prior_assumption:
        latest_ass = conn.execute(
            "SELECT criteria_json FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (invention_id,),
        ).fetchone()
        if latest_ass and latest_ass["criteria_json"]:
            try:
                crit_map = json.loads(latest_ass["criteria_json"])
                c_obj = crit_map.get(criterion_key) if isinstance(crit_map, dict) else None
                if isinstance(c_obj, dict):
                    sc_txt = f"{c_obj['score']}/10" if c_obj.get("score") is not None else "Unscored"
                    rat_txt = str(c_obj.get("rationale") or "").strip()
                    prior_assumption = f"Prior {label} ({sc_txt}): {rat_txt}" if rat_txt else f"Prior {label} ({sc_txt})"
            except json.JSONDecodeError:
                prior_assumption = ""

    if not prior_assumption:
        prior_assumption = f"Prior {label} rating assumption"

    summary = f"Drift/rating dispute on {label}: {prior_assumption} — Inventor correction: {clean_note}"
    guard = write_memory_item(
        conn,
        mem_id=new_id("mem"),
        invention_id=invention_id,
        kind="drift_correction",
        summary_text=summary,
        detail={
            "criterion_key": criterion_key,
            "criterion_label": label,
            "wrong_assumption": prior_assumption,
            "correction": clean_note,
        },
        source_type="rating_dispute",
        spec_entry_id=None,
        version=ver,
        now=now,
        settings=settings,
        embed_fn=embed_fn,
    )

    msg_text = f"[Disputed '{label}' score] {clean_note}"
    inv_msg = append_message(
        conn,
        invention_id=invention_id,
        role="inventor",
        content=msg_text,
        metadata={
            "dispute_criterion": criterion_key,
            "dispute_label": label,
            "guard_id": guard["id"],
            "spec_version": ver,
        },
        commit=False,
    )
    index_conversation_turn(
        conn,
        invention_id=invention_id,
        turn_id=inv_msg["id"],
        text=msg_text,
        settings=settings,
        embed_fn=embed_fn,
    )
    append_message(
        conn,
        invention_id=invention_id,
        role="system",
        content=(
            f"Saved active drift_correction guardrail for '{label}' in Invention Memory (0 Ember tokens). "
            "Future chat turns, Viability refreshes, and the Skeptical Challenge Pass will enforce this correction."
        ),
        metadata={"guard_id": guard["id"], "criterion_key": criterion_key},
        commit=False,
    )
    conn.commit()

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return {
        "guard": guard,
        "detail": detail,
    }
