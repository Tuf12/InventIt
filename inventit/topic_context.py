"""Structured topic context and viability verdict evidence builder for Muse Ember chat turns.

Ensures that when an inventor asks about a specific topic (overall viability verdict,
an individual criterion score, patent closeness, market bloat, build difficulty / troubles,
or who actually needs this invention), Muse Ember receives the exact evaluated evidence,
rationales, skeptical challenge notes, and comparison cards instead of drifting or
treating evaluated findings as unknowns.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from inventit.store import CRITERIA_BY_KEY, CRITERIA_SPECS

CRITERION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "problem_need": ("problem", "need", "problem_need", "pain point", "market pain"),
    "differentiation": ("differentiation", "different", "not this", "uniqueness", "distinction"),
    "patentability": ("patentability", "patent", "patents", "defensibility", "prior art"),
    "feasibility": ("feasibility", "build feasibility", "manufacturability", "engineering feasibility"),
    "market_potential": ("market potential", "market_potential", "market size", "commercial potential"),
    "economic_viability": ("economic viability", "economic_viability", "unit economics", "margins", "cost to build"),
    "practical_advantage": ("practical advantage", "practical_advantage", "user benefit", "ergonomics"),
    "development_readiness": (
        "spec & engineering clarity",
        "spec clarity",
        "engineering clarity",
        "development readiness",
        "development_readiness",
        "readiness",
        "time to prototype",
    ),
}


def detect_topic_from_message(clean_msg: str) -> dict[str, Any] | None:
    """Analyze a user's freeform chat message to auto-detect if they are asking about verdict/evaluation."""
    msg = (clean_msg or "").lower()

    # Check for specific criterion matches first
    for key, keywords in CRITERION_KEYWORDS.items():
        if any(kw in msg for kw in keywords) and any(w in msg for w in ("score", "criterion", "evaluated", "rated", "low", "high", "why", "explain")):
            label, _ = CRITERIA_BY_KEY.get(key, (key, 10))
            return {"kind": "criterion", "key": key, "label": label, "auto_detected": True}

    # Check for patent section
    if any(kw in msg for kw in ("patent closeness", "google patents", "prior art patents", "closest patent")):
        return {"kind": "verdict_section", "section": "patents", "label": "Google Patents Closeness", "auto_detected": True}

    # Check for market bloat section
    if any(kw in msg for kw in ("market bloat", "competitor product", "competitor url", "real need vs market bloat")):
        return {"kind": "verdict_section", "section": "market_bloat", "label": "Real Need vs. Market Bloat", "auto_detected": True}

    # Check for ease & troubles section
    if any(kw in msg for kw in ("build difficulty", "manufacturing difficulty", "likely trouble", "bottlenecks", "paths to market")):
        return {"kind": "verdict_section", "section": "ease_and_troubles", "label": "Manufacturing & Likely Troubles", "auto_detected": True}

    # Check for who needs it section
    if any(kw in msg for kw in ("who needs it", "target buyer", "buyer demand", "adoption friction")):
        return {"kind": "verdict_section", "section": "who_needs_it", "label": "Who Actually Needs This Invention", "auto_detected": True}

    # Check for specific decision pillar queries
    if any(kw in msg for kw in ("strongest advantage", "strongest attribute", "core advantage", "mechanical edge")):
        return {"kind": "pillar", "key": "strongest_attribute", "label": "Decision Pillar: Strongest Advantage", "auto_detected": True}

    if any(kw in msg for kw in ("biggest risk", "dealbreaker", "biggest hurdle", "fatal flaw")):
        return {"kind": "pillar", "key": "biggest_risk", "label": "Decision Pillar: Biggest Risk", "auto_detected": True}

    if any(kw in msg for kw in ("critical unknown", "unverified assumption", "biggest unknown")):
        return {"kind": "pillar", "key": "critical_unknown", "label": "Decision Pillar: Critical Unknown", "auto_detected": True}

    if any(kw in msg for kw in ("next action", "best next action", "validation step", "validation plan")):
        return {"kind": "pillar", "key": "next_action", "label": "Decision Pillar: Best Next Action", "auto_detected": True}

    # Check for overall viability verdict
    if any(kw in msg for kw in (
        "viability verdict", "overall score", "viability score", "pass 1", "pass 2",
        "skeptical challenge", "decision pillar",
        "verdict score", "challenged score",
    )):
        return {"kind": "verdict_overall", "label": "Overall Viability Verdict Score", "auto_detected": True}

    return None


def _format_overall_verdict_xml(
    conn: sqlite3.Connection,
    invention_id: str,
) -> tuple[str, dict[str, Any]]:
    """Assemble complete evidence bundle for overall viability verdict score and 4 decision pillars."""
    ass_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()

    if not ass_row:
        xml = (
            '<topic_evidence kind="verdict_overall" status="not_evaluated_yet" topic_label="Overall Viability Verdict Score">\n'
            "  STATUS: The Viability Investigation has NOT yet been run for this invention.\n"
            "  - No potential score, confidence, or criteria evaluations exist in SQLite yet.\n"
            "  - Direct the inventor that they can run the Preliminary Spec Check or Full Viability Investigation "
            'in the "Viability Verdict" tab to generate this evaluation.\n'
            "</topic_evidence>"
        )
        return xml, {
            "kind": "verdict_overall",
            "label": "Overall Viability Verdict Score",
            "status": "not_evaluated_yet",
        }

    ass = dict(ass_row)
    ass["is_preliminary"] = bool(ass["is_preliminary"])
    criteria_map: dict[str, Any] = {}
    if ass.get("criteria_json"):
        try:
            criteria_map = json.loads(ass["criteria_json"])
        except json.JSONDecodeError:
            criteria_map = {}

    meta = criteria_map.get("_meta") or {}
    pursuit_summary = str(meta.get("pursuit_summary") or "").strip()
    audit_summary = str(meta.get("audit_summary") or "").strip()

    score_val = f"{float(ass['potential_score']):.1f}" if ass.get("potential_score") is not None else "Unscored"
    conf_pct = round(float(ass.get("confidence") or 0.0) * 100)
    conf_label = "Preliminary (<75% Evidence)" if ass["is_preliminary"] else "High-Confidence Score"
    prev_note = f" (Previous Score: {float(ass['previous_score']):.1f})" if ass.get("previous_score") is not None else ""

    lines = [
        f'<topic_evidence kind="verdict_overall" status="evaluated" topic_label="Overall Viability Verdict Score">',
        f"  EVALUATED VIABILITY VERDICT FOR THIS INVENTION (Spec v{ass.get('spec_version', 1)}):",
        f"  - Overall Potential Score: {score_val} / 100{prev_note}",
        f"  - Confidence: {conf_pct}% — {conf_label}",
        f"  - Verdict Label: {ass.get('verdict_label', 'Evaluated')}",
        "",
        "  4 CORE DECISION PILLARS:",
        f"  - Strongest Advantage: {ass.get('strongest_attribute') or '—'}",
        f"  - Biggest Risk / Dealbreaker: {ass.get('biggest_risk') or '—'}",
        f"  - Critical Unknown: {ass.get('critical_unknown') or '—'}",
        f"  - Best Next Action: {ass.get('next_action') or '—'}",
    ]

    if pursuit_summary:
        lines.append(f"  - Overall Pursuit Summary: {pursuit_summary}")
    if audit_summary:
        lines.append(f"  - Skeptical Challenge Pass (Pass 2 Audit): {audit_summary}")

    lines.append("")
    lines.append("  8-CRITERIA SCORECARD (Pass 1 Initial vs. Pass 2 Skeptical Challenge):")
    for key, label, weight in CRITERIA_SPECS:
        cdata = criteria_map.get(key) or {}
        sc = f"{cdata.get('score')}/10" if cdata.get("score") is not None else "Unscored"
        p1 = f"{cdata.get('pass1_score')}/10" if cdata.get("pass1_score") is not None else "Unscored"
        pts = f"{round((float(cdata['score']) / 10.0) * weight, 1)}/{weight} pts" if cdata.get("score") is not None else f"0/{weight} pts"
        c_line = f"  * {label} (Weight: {weight} pts) — Final: {sc} [{pts}] (Pass 1 was: {p1})"
        if cdata.get("rationale"):
            c_line += f"\n    Rationale: {cdata['rationale']}"
        if cdata.get("challenge_note"):
            c_line += f"\n    Skeptical Challenge: {cdata['challenge_note']}"
        lines.append(c_line)

    # Add brief summary of the 4 verdict reports
    rep_rows = conn.execute(
        "SELECT section, status, summary_text, payload_json FROM verdict_reports WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    if rep_rows:
        lines.append("")
        lines.append("  SOURCED VERDICT REPORTS STATUS:")
        for r in rep_rows:
            sec = r["section"]
            st = r["status"]
            snippet = (r["summary_text"] or "").strip()
            if len(snippet) > 160:
                snippet = snippet[:157] + "…"
            lines.append(f"  - [{sec.upper()}]: {st} — {snippet or '(No summary)'}")

    lines.append("</topic_evidence>")
    xml = "\n".join(lines)
    return xml, {
        "kind": "verdict_overall",
        "label": "Overall Viability Verdict Score",
        "potential_score": ass.get("potential_score"),
        "confidence": ass.get("confidence"),
        "verdict_label": ass.get("verdict_label"),
    }


def _format_criterion_xml(
    conn: sqlite3.Connection,
    invention_id: str,
    criterion_key: str,
) -> tuple[str, dict[str, Any]]:
    """Assemble focused evidence bundle for an individual criterion score."""
    label, weight = CRITERIA_BY_KEY.get(criterion_key, (criterion_key, 10))

    ass_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()

    cdata: dict[str, Any] = {}
    if ass_row and ass_row["criteria_json"]:
        try:
            cmap = json.loads(ass_row["criteria_json"])
            if isinstance(cmap, dict) and isinstance(cmap.get(criterion_key), dict):
                cdata = cmap[criterion_key]
        except json.JSONDecodeError:
            pass

    has_num = cdata.get("score") is not None
    score_str = f"{cdata.get('score')}/10" if has_num else "Unscored"
    p1_str = f"{cdata.get('pass1_score')}/10" if cdata.get("pass1_score") is not None else "Unscored"
    pts_str = f"{round((float(cdata['score']) / 10.0) * weight, 1)}/{weight} pts" if has_num else f"0/{weight} pts"

    lines = [
        f'<topic_evidence kind="criterion" criterion_key="{criterion_key}" topic_label="{label}">',
        f"  FOCUSED CRITERION EVALUATION: {label} (Weight: {weight} points)",
        f"  - Final Challenged Score: {score_str} [{pts_str}]",
        f"  - Pass 1 Initial Score: {p1_str}",
    ]

    if cdata.get("rationale"):
        lines.append(f"  - Evaluated Rationale: {cdata['rationale']}")
    if cdata.get("challenge_note"):
        lines.append(f"  - Skeptical Challenge Note (Pass 2): {cdata['challenge_note']}")

    # Check for active dispute or drift_correction in memory
    disp_rows = conn.execute(
        """
        SELECT summary_text, created_at
        FROM memory_items
        WHERE invention_id = ?
          AND status = 'active'
          AND kind = 'drift_correction'
          AND (summary_text LIKE ? OR summary_text LIKE ? OR detail_json LIKE ? OR detail_json LIKE ?)
        ORDER BY created_at DESC LIMIT 2
        """,
        (invention_id, f"%{label}%", f"%{criterion_key}%", f"%{label}%", f"%{criterion_key}%"),
    ).fetchall()
    if disp_rows:
        lines.append("  - Active Guardrails / Disputes recorded on this criterion:")
        for dr in disp_rows:
            lines.append(f"    * [DRIFT_CORRECTION] {dr['summary_text']}")

    # Bridge relevant report evidence based on criterion family
    if criterion_key == "patentability":
        pat_rep = conn.execute(
            "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'patents'",
            (invention_id,),
        ).fetchone()
        if pat_rep and pat_rep["summary_text"]:
            lines.append(f"  - Google Patents Evaluation Summary: {pat_rep['summary_text']}")
        pat_cards = conn.execute(
            "SELECT external_id_or_url, title, shared_function, how_invention_differs FROM comparison_cards WHERE invention_id = ? AND kind = 'patent' AND archived = 0 ORDER BY created_at DESC LIMIT 3",
            (invention_id,),
        ).fetchall()
        if pat_cards:
            lines.append("  - Top Compared Patent Records:")
            for pc in pat_cards:
                lines.append(f"    * {pc['title']} ({pc['external_id_or_url']}) — Shared: {pc['shared_function']} | Differs: {pc['how_invention_differs']}")

    elif criterion_key in ("differentiation", "market_potential", "economic_viability", "problem_need"):
        mkt_rep = conn.execute(
            "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'market_bloat'",
            (invention_id,),
        ).fetchone()
        if mkt_rep and mkt_rep["summary_text"]:
            lines.append(f"  - Market Bloat Check Summary: {mkt_rep['summary_text']}")
        prod_cards = conn.execute(
            "SELECT external_id_or_url, title, shared_function, how_invention_differs FROM comparison_cards WHERE invention_id = ? AND kind = 'product' AND archived = 0 ORDER BY created_at DESC LIMIT 3",
            (invention_id,),
        ).fetchall()
        if prod_cards:
            lines.append("  - Verified Competitor Products:")
            for pr in prod_cards:
                lines.append(f"    * {pr['title']} ({pr['external_id_or_url']}) — Shared: {pr['shared_function']} | Differs: {pr['how_invention_differs']}")

    elif criterion_key in ("feasibility", "development_readiness", "practical_advantage"):
        ease_rep = conn.execute(
            "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'ease_and_troubles'",
            (invention_id,),
        ).fetchone()
        if ease_rep and ease_rep["summary_text"]:
            lines.append(f"  - Ease to Market & Build Summary: {ease_rep['summary_text']}")
            try:
                ep = json.loads(ease_rep["payload_json"] or "{}")
                if ep.get("difficulty_level"):
                    lines.append(f"    Difficulty level: {ep['difficulty_level']}")
                if ep.get("likely_troubles"):
                    lines.append("    Key identified trouble spots:")
                    for tr in ep["likely_troubles"][:3]:
                        lines.append(f"    * {tr.get('title')}: {tr.get('detail')}")
            except json.JSONDecodeError:
                pass

    lines.append("</topic_evidence>")
    xml = "\n".join(lines)
    return xml, {
        "kind": "criterion",
        "key": criterion_key,
        "label": label,
        "score": cdata.get("score"),
        "pass1_score": cdata.get("pass1_score"),
    }


def _format_verdict_section_xml(
    conn: sqlite3.Connection,
    invention_id: str,
    section: str,
) -> tuple[str, dict[str, Any]]:
    """Assemble evidence bundle for one of the 4 Viability Verdict section reports."""
    section_titles = {
        "patents": "Google Patents Closeness",
        "market_bloat": "Real Need vs. Market Bloat",
        "ease_and_troubles": "Manufacturing & Likely Troubles",
        "who_needs_it": "Who Actually Needs This Invention",
    }
    label = section_titles.get(section, section)

    rep_row = conn.execute(
        "SELECT * FROM verdict_reports WHERE invention_id = ? AND section = ?",
        (invention_id, section),
    ).fetchone()

    lines = [f'<topic_evidence kind="verdict_section" section="{section}" topic_label="{label}">']

    if not rep_row or rep_row["status"] == "idle":
        lines.append(f"  STATUS: Section '{label}' has not been evaluated yet for this invention.")
        lines.append('  - Inform the inventor they can run this step in the "Viability Verdict" tab.')
        lines.append("</topic_evidence>")
        return "\n".join(lines), {"kind": "verdict_section", "section": section, "label": label, "status": "idle"}

    rep = dict(rep_row)
    payload: dict[str, Any] = {}
    if rep.get("payload_json"):
        try:
            payload = json.loads(rep["payload_json"])
        except json.JSONDecodeError:
            payload = {}

    lines.append(f"  EVALUATION RESULT FOR '{label}' (Status: {rep['status']}):")
    if rep.get("summary_text"):
        lines.append(f"  - Summary: {rep['summary_text']}")

    if section == "patents":
        if payload.get("overall_closeness"):
            lines.append(f"  - Overall Closeness: {payload['overall_closeness']}")
        cards = conn.execute(
            "SELECT external_id_or_url, title, shared_function, how_invention_differs FROM comparison_cards WHERE invention_id = ? AND kind = 'patent' AND archived = 0 ORDER BY created_at DESC LIMIT 5",
            (invention_id,),
        ).fetchall()
        if cards:
            lines.append("  - Public Google Patents Compared:")
            for c in cards:
                lines.append(f"    * {c['title']} ({c['external_id_or_url']})\n      Shared function: {c['shared_function']}\n      Why this invention differs: {c['how_invention_differs']}")

    elif section == "market_bloat":
        if payload.get("verdict_tag"):
            lines.append(f"  - Verdict Tag: {payload['verdict_tag']}")
        if payload.get("headline_takeaway"):
            lines.append(f"  - Headline: {payload['headline_takeaway']}")
        cards = conn.execute(
            "SELECT external_id_or_url, title, shared_function, how_invention_differs FROM comparison_cards WHERE invention_id = ? AND kind = 'product' AND archived = 0 ORDER BY created_at DESC LIMIT 5",
            (invention_id,),
        ).fetchall()
        if cards:
            lines.append("  - Verified Competitor Products Compared:")
            for c in cards:
                lines.append(f"    * {c['title']} ({c['external_id_or_url']})\n      Shared function: {c['shared_function']}\n      Why this invention differs: {c['how_invention_differs']}")

    elif section == "ease_and_troubles":
        if payload.get("difficulty_level"):
            lines.append(f"  - Build Difficulty Level: {payload['difficulty_level']}")
        if payload.get("build_and_manufacturing"):
            lines.append(f"  - Manufacturing Reality: {payload['build_and_manufacturing']}")
        if payload.get("realistic_paths_to_market"):
            lines.append("  - Realistic Paths to Market:")
            for p in payload["realistic_paths_to_market"]:
                lines.append(f"    * {p.get('channel', 'Channel')}: {p.get('rationale', '')}")
        if payload.get("likely_troubles"):
            lines.append("  - Concrete Likely Troubles & Engineering Traps:")
            for tr in payload["likely_troubles"]:
                lines.append(f"    * [{tr.get('category', 'risk')}] {tr.get('title')}: {tr.get('detail')}")

    elif section == "who_needs_it":
        if payload.get("demand_signal_strength"):
            lines.append(f"  - Demand Signal Strength: {payload['demand_signal_strength']}")
        if payload.get("target_buyer_reality"):
            lines.append(f"  - Target Buyer Reality: {payload['target_buyer_reality']}")
        if payload.get("adoption_friction"):
            lines.append(f"  - Adoption Friction: {payload['adoption_friction']}")
        if payload.get("directional_demand_signal"):
            lines.append(f"  - Directional Demand Signals: {payload['directional_demand_signal']}")

    lines.append("</topic_evidence>")
    xml = "\n".join(lines)
    return xml, {"kind": "verdict_section", "section": section, "label": label, "status": rep["status"]}


def _format_trouble_xml(
    conn: sqlite3.Connection,
    invention_id: str,
    trouble_title: str,
) -> tuple[str, dict[str, Any]]:
    """Assemble focused evidence bundle for a specific identified trouble spot."""
    rep_row = conn.execute(
        "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'ease_and_troubles'",
        (invention_id,),
    ).fetchone()

    target_trouble: dict[str, Any] | None = None
    build_diff = "unknown"
    if rep_row and rep_row["payload_json"]:
        try:
            payload = json.loads(rep_row["payload_json"])
            build_diff = payload.get("difficulty_level", "unknown")
            clean_title = trouble_title.strip().lower()
            for tr in payload.get("likely_troubles", []):
                if tr.get("title", "").strip().lower() == clean_title or clean_title in tr.get("title", "").strip().lower():
                    target_trouble = tr
                    break
        except json.JSONDecodeError:
            pass

    label = f"Likely Trouble: '{trouble_title}'"
    lines = [
        f'<topic_evidence kind="trouble" trouble_title="{trouble_title}" topic_label="{label}">',
        f"  SPECIFIC IDENTIFIED TROUBLE SPOT: {trouble_title}",
    ]

    if target_trouble:
        lines.append(f"  - Category: {target_trouble.get('category', 'risk')}")
        lines.append(f"  - Detail / Trap: {target_trouble.get('detail', '')}")
    else:
        lines.append("  - Trouble Title: " + trouble_title)

    lines.append(f"  - Context (Overall Build Difficulty): {build_diff}")
    if rep_row and rep_row["summary_text"]:
        lines.append(f"  - Manufacturing Evaluation Context: {rep_row['summary_text']}")

    lines.append("  INVENTOR INTENT: The inventor wants to address, mitigate, or refine their spec around this specific trouble.")
    lines.append("  Help them explore mechanical adjustments, material substitutions, or guardrails to eliminate this risk.")
    lines.append("</topic_evidence>")

    xml = "\n".join(lines)
    return xml, {"kind": "trouble", "key": trouble_title, "label": label}


def _format_pillar_xml(
    conn: sqlite3.Connection,
    invention_id: str,
    pillar_key: str,
) -> tuple[str, dict[str, Any]]:
    """Assemble focused evidence bundle for one of the 4 Core Decision Pillars."""
    ass_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()

    if not ass_row:
        xml = (
            '<topic_evidence kind="pillar" status="not_evaluated_yet" topic_label="Decision Pillar">\n'
            "  STATUS: The Viability Investigation has NOT yet been run for this invention.\n"
            "  - No potential score or 4 decision pillars exist in SQLite yet.\n"
            '  - Direct the inventor to run the Viability Investigation in the "Viability Verdict" tab.\n'
            "</topic_evidence>"
        )
        return xml, {
            "kind": "pillar",
            "key": pillar_key,
            "label": "Decision Pillar",
            "status": "not_evaluated_yet",
        }

    ass = dict(ass_row)
    ass["is_preliminary"] = bool(ass["is_preliminary"])
    criteria_map: dict[str, Any] = {}
    if ass.get("criteria_json"):
        try:
            criteria_map = json.loads(ass["criteria_json"])
        except json.JSONDecodeError:
            criteria_map = {}

    score_val = f"{float(ass['potential_score']):.1f}" if ass.get("potential_score") is not None else "Unscored"
    verdict_label = ass.get("verdict_label", "Evaluated")

    pkey = (pillar_key or "").strip().lower()
    if pkey in ("strongest_attribute", "strongest_advantage", "advantage"):
        norm_key = "strongest_attribute"
        label = "Strongest Advantage"
        content = ass.get("strongest_attribute") or "—"
    elif pkey in ("biggest_risk", "risk", "dealbreaker"):
        norm_key = "biggest_risk"
        label = "Biggest Risk / Dealbreaker"
        content = ass.get("biggest_risk") or "—"
    elif pkey in ("critical_unknown", "unknown", "assumption"):
        norm_key = "critical_unknown"
        label = "Critical Unknown"
        content = ass.get("critical_unknown") or "—"
    elif pkey in ("next_action", "action", "best_next_action"):
        norm_key = "next_action"
        label = "Best Next Action"
        content = ass.get("next_action") or "—"
    else:
        norm_key = "strongest_attribute"
        label = "Strongest Advantage"
        content = ass.get("strongest_attribute") or "—"

    lines = [
        f'<topic_evidence kind="pillar" pillar_key="{norm_key}" topic_label="Decision Pillar: {label}">',
        f"  DECISION PILLAR: {label} (Spec v{ass.get('spec_version', 1)})",
        f"  - Overall Potential Score: {score_val} / 100 ({verdict_label})",
        f"  - Evaluated Finding: \"{content}\"",
        "",
        "  ALL 4 CORE DECISION PILLARS FOR CONTEXT:",
        f"  * Strongest Advantage: {ass.get('strongest_attribute') or '—'}",
        f"  * Biggest Risk / Dealbreaker: {ass.get('biggest_risk') or '—'}",
        f"  * Critical Unknown: {ass.get('critical_unknown') or '—'}",
        f"  * Best Next Action: {ass.get('next_action') or '—'}",
        "",
    ]

    if norm_key == "strongest_attribute":
        lines.append("  RELEVANT WEIGHTED CRITERIA:")
        for ckey in ("differentiation", "practical_advantage"):
            cdata = criteria_map.get(ckey) or {}
            c_score = f"{cdata.get('score')}/10" if cdata.get("score") is not None else "Unscored"
            lines.append(f"  - {ckey.replace('_', ' ').title()}: {c_score}")
            if cdata.get("rationale"):
                lines.append(f"    Rationale: {cdata['rationale']}")
            if cdata.get("challenge_note"):
                lines.append(f"    Skeptical Challenge: {cdata['challenge_note']}")

        mkt_rep = conn.execute(
            "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'market_bloat'",
            (invention_id,),
        ).fetchone()
        if mkt_rep and mkt_rep["summary_text"]:
            lines.append(f"  - Market & Competitor Takeaway: {mkt_rep['summary_text']}")

        pat_cards = conn.execute(
            "SELECT title, external_id_or_url, how_invention_differs FROM comparison_cards WHERE invention_id = ? AND kind = 'patent' AND archived = 0 ORDER BY created_at DESC LIMIT 2",
            (invention_id,),
        ).fetchall()
        if pat_cards:
            lines.append("  - Mechanical Forks vs Closest Prior Art:")
            for pc in pat_cards:
                lines.append(f"    * {pc['title']}: {pc['how_invention_differs']}")

        lines.append("")
        lines.append("  INVENTOR INTENT: The inventor is discussing their Strongest Advantage.")
        lines.append("  Help them validate, sharpen, and mechanically defend this advantage against lookalikes and existing competitors.")

    elif norm_key == "biggest_risk":
        lines.append("  RELEVANT WEIGHTED CRITERIA & CHALLENGES:")
        for ckey in ("feasibility", "economic_viability", "problem_need"):
            cdata = criteria_map.get(ckey) or {}
            c_score = f"{cdata.get('score')}/10" if cdata.get("score") is not None else "Unscored"
            lines.append(f"  - {ckey.replace('_', ' ').title()}: {c_score}")
            if cdata.get("challenge_note"):
                lines.append(f"    Skeptical Challenge: {cdata['challenge_note']}")

        ease_rep = conn.execute(
            "SELECT summary_text, payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'ease_and_troubles'",
            (invention_id,),
        ).fetchone()
        if ease_rep and ease_rep["payload_json"]:
            try:
                ep = json.loads(ease_rep["payload_json"])
                if ep.get("difficulty_level"):
                    lines.append(f"  - Overall Build Difficulty: {ep['difficulty_level']}")
                if ep.get("likely_troubles"):
                    lines.append("  - Key Identified Trouble Spots:")
                    for tr in ep["likely_troubles"][:3]:
                        lines.append(f"    * {tr.get('title')}: {tr.get('detail')}")
            except json.JSONDecodeError:
                pass

        lines.append("")
        lines.append("  INVENTOR INTENT: The inventor is discussing their Biggest Risk / Dealbreaker.")
        lines.append("  Help them explore engineering workarounds, mechanical redesigns, or material/process shifts to eliminate or mitigate this failure mode.")

    elif norm_key == "critical_unknown":
        lines.append("  UNSCORED OR HIGH-SKEPTICISM CRITERIA:")
        has_unscored = False
        for ckey, clabel, _ in CRITERIA_SPECS:
            cdata = criteria_map.get(ckey) or {}
            if cdata.get("score") is None or cdata.get("challenge_note"):
                has_unscored = True
                sc = f"{cdata.get('score')}/10" if cdata.get("score") is not None else "Unscored (unknown)"
                lines.append(f"  - {clabel}: {sc}")
                if cdata.get("challenge_note"):
                    lines.append(f"    Skeptical Challenge: {cdata['challenge_note']}")
        if not has_unscored:
            lines.append("  - All 8 criteria scored, but critical physical or commercial assumptions remain unverified on hardware.")

        ease_rep = conn.execute(
            "SELECT payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'ease_and_troubles'",
            (invention_id,),
        ).fetchone()
        if ease_rep and ease_rep["payload_json"]:
            try:
                ep = json.loads(ease_rep["payload_json"])
                if ep.get("likely_troubles"):
                    lines.append("  - Engineering Traps to Verify:")
                    for tr in ep["likely_troubles"][:2]:
                        lines.append(f"    * {tr.get('title')}: {tr.get('detail')}")
            except json.JSONDecodeError:
                pass

        lines.append("")
        lines.append("  INVENTOR INTENT: The inventor is discussing their Critical Unknown.")
        lines.append("  Help them design a concrete, low-cost bench test, experiment protocol, or physical prototype to verify or disprove this assumption before committing capital.")

    elif norm_key == "next_action":
        ease_rep = conn.execute(
            "SELECT payload_json FROM verdict_reports WHERE invention_id = ? AND section = 'ease_and_troubles'",
            (invention_id,),
        ).fetchone()
        if ease_rep and ease_rep["payload_json"]:
            try:
                ep = json.loads(ease_rep["payload_json"])
                if ep.get("realistic_paths_to_market"):
                    lines.append("  - Evaluated Realistic Paths to Market:")
                    for p in ep["realistic_paths_to_market"]:
                        lines.append(f"    * {p.get('channel', 'Route')}: {p.get('rationale', '')}")
            except json.JSONDecodeError:
                pass

        meta = criteria_map.get("_meta") or {}
        if meta.get("pursuit_summary"):
            lines.append(f"  - Overall Pursuit Summary: {meta['pursuit_summary']}")

        lines.append("")
        lines.append("  INVENTOR INTENT: The inventor is asking how to execute their Best Next Action.")
        lines.append("  Provide a concrete, phased roadmap or validation checklist for this next step.")

    lines.append("</topic_evidence>")
    xml = "\n".join(lines)
    return xml, {
        "kind": "pillar",
        "key": norm_key,
        "label": f"Decision Pillar: {label}",
        "value": content,
    }


def build_topic_evidence_xml(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    topic_context: dict[str, Any] | None = None,
    current_ask: str = "",
) -> tuple[str | None, dict[str, Any] | None]:
    """Resolve and build <topic_evidence> XML for an invention chat turn.

    If topic_context is explicitly provided (e.g. user clicked a discuss button),
    it formats that exact topic's data. If not, it inspects current_ask to detect
    if the user is asking about an evaluated verdict, score, or criterion.
    """
    ctx = topic_context
    if not ctx and current_ask:
        ctx = detect_topic_from_message(current_ask)

    if not ctx:
        return None, None

    kind = str(ctx.get("kind") or "").strip()

    if kind == "verdict_overall":
        return _format_overall_verdict_xml(conn, invention_id)

    if kind == "pillar":
        pkey = str(ctx.get("key") or ctx.get("pillar_key") or "").strip()
        return _format_pillar_xml(conn, invention_id, pkey)

    if kind == "criterion":
        crit_key = str(ctx.get("key") or ctx.get("criterion_key") or "").strip()
        if crit_key in CRITERIA_BY_KEY:
            return _format_criterion_xml(conn, invention_id, crit_key)
        # Try matching by label
        for k, (lbl, _) in CRITERIA_BY_KEY.items():
            if lbl.lower() in crit_key.lower():
                return _format_criterion_xml(conn, invention_id, k)
        return _format_overall_verdict_xml(conn, invention_id)

    if kind == "verdict_section":
        sec = str(ctx.get("section") or ctx.get("key") or "").strip()
        if sec in ("patents", "market_bloat", "ease_and_troubles", "who_needs_it"):
            return _format_verdict_section_xml(conn, invention_id, sec)
        return _format_overall_verdict_xml(conn, invention_id)

    if kind == "trouble":
        title = str(ctx.get("key") or ctx.get("title") or ctx.get("label") or "").strip()
        return _format_trouble_xml(conn, invention_id, title)

    # Fallback to overall verdict if kind not recognized
    return _format_overall_verdict_xml(conn, invention_id)


def get_verdict_recall_items(
    conn: sqlite3.Connection,
    invention_id: str,
    query: str,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Retrieve formatted verdict and assessment items for recall_invention tool execution."""
    clean_q = (query or "").strip().lower()
    sections: list[str] = []
    hits_meta: list[dict[str, Any]] = []

    ass_row = conn.execute(
        "SELECT * FROM assessments WHERE invention_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (invention_id,),
    ).fetchone()

    if ass_row:
        score_val = f"{float(ass_row['potential_score']):.1f}/100" if ass_row["potential_score"] is not None else "Unscored"
        conf_val = f"{round(float(ass_row['confidence']) * 100)}%"
        prelim = "Preliminary (<75% evidence)" if bool(ass_row["is_preliminary"]) else "High-Confidence"
        sec_text = (
            f"[VERDICT:ASSESSMENT] Potential Score: {score_val} (Confidence: {conf_val}, {prelim}) — "
            f"Verdict: '{ass_row['verdict_label']}'. "
            f"Strongest: '{ass_row['strongest_attribute']}'. "
            f"Biggest Risk: '{ass_row['biggest_risk']}'. "
            f"Critical Unknown: '{ass_row['critical_unknown']}'. "
            f"Next Action: '{ass_row['next_action']}'"
        )
        sections.append(sec_text)
        hits_meta.append({"layer": "verdict", "id": ass_row["id"], "kind": "assessment", "text": sec_text})

        # Check criteria
        if ass_row["criteria_json"]:
            try:
                cmap = json.loads(ass_row["criteria_json"])
                for key, label, _ in CRITERIA_SPECS:
                    if key.lower() in clean_q or label.lower() in clean_q or any(w in clean_q for w in ("criteria", "score", "verdict", "all")):
                        cdata = cmap.get(key)
                        if isinstance(cdata, dict) and cdata.get("score") is not None:
                            crit_line = (
                                f"[VERDICT:CRITERION:{key.upper()}] {label} — Score: {cdata.get('score')}/10 "
                                f"(Pass 1: {cdata.get('pass1_score')}/10). Rationale: {cdata.get('rationale', '')} "
                                f"{'Challenge: ' + cdata.get('challenge_note') if cdata.get('challenge_note') else ''}"
                            )
                            sections.append(crit_line)
                            hits_meta.append({"layer": "verdict", "id": f"crit_{key}", "kind": "criterion", "text": crit_line})
            except json.JSONDecodeError:
                pass

    rep_rows = conn.execute(
        "SELECT section, status, summary_text FROM verdict_reports WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    for r in rep_rows:
        sec = r["section"]
        if (
            sec in clean_q
            or any(w in clean_q for w in ("report", "verdict", "viability", "all"))
            or (sec == "patents" and "patent" in clean_q)
            or (sec == "market_bloat" and any(w in clean_q for w in ("market", "competitor")))
            or (sec == "ease_and_troubles" and any(w in clean_q for w in ("build", "trouble", "manufacturing")))
            or (sec == "who_needs_it" and any(w in clean_q for w in ("buyer", "need", "demand")))
        ):
            if r["summary_text"]:
                rep_line = f"[VERDICT:REPORT:{sec.upper()}:{r['status'].upper()}] {r['summary_text']}"
                sections.append(rep_line)
                hits_meta.append({"layer": "verdict", "id": f"rep_{sec}", "kind": f"report_{sec}", "text": rep_line})

    return sections, hits_meta
