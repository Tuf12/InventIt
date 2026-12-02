"""Phase 7: Invention Handoff Brief & Print-Ready PDF Export.

Assembles confirmed-only SQLite project data (Live Spec, multi-view sketches,
Google Patents cards, verified products, R&D engineering notes, and optional
Viability Verdict metrics) at $0 LLM cost, and offers grounded muse-ember-1.0
drafting for optional handoff Q&A fields without fabricating personal or legal facts.
"""

from __future__ import annotations

import json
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
from inventit.pdf_writer import render_handoff_brief_pdf
from inventit.store import (
    CRITERIA_BY_KEY,
    SKETCH_SHEET_SENTINEL,
    SKETCH_VIEW_KEYS,
    new_id,
    record_usage_event,
    usage_summary,
    utc_now_iso,
)

VALID_PRESETS = ("patent_attorney", "manufacturer", "full_dossier")

SECTION_DEFINITIONS: tuple[dict[str, str], ...] = (
    {
        "key": "sketches",
        "label": "Visual Diagrams (Multi-View Sketch Sheet)",
        "description": "All drawn patent-sheet views (Perspective, Front, Side, Top, How it moves).",
    },
    {
        "key": "confirmed_spec",
        "label": "Confirmed Invention Spec",
        "description": "Confirmed Concept & Mechanism, How It Differs, and Key Constraints.",
    },
    {
        "key": "rejected_paths",
        "label": "Rejected Paths & Ruled-Out Embodiments",
        "description": "Ruled-out materials or mechanisms paired with why they were excluded.",
    },
    {
        "key": "patents",
        "label": "Prior Art Patents (Google Patents)",
        "description": "Matched patent publications, mechanical forks, and clickable Google Patents URLs.",
    },
    {
        "key": "engineering",
        "label": "Engineering, Materials & DFM Notes",
        "description": "Build/manufacturing assessment plus adopted R&D Co-Engineer specs.",
    },
    {
        "key": "competitors",
        "label": "Verified Market & Competitor References",
        "description": "Verified-URL existing products and functional overlap notes.",
    },
    {
        "key": "viability_score",
        "label": "Internal Viability Score & Risk Critique",
        "description": "Potential Score (0-100), Confidence, Biggest Risk, Critical Unknown, and 8 criteria.",
    },
    {
        "key": "qa",
        "label": "Optional Handoff Q&A",
        "description": "Your answered follow-up questions (blank questions are omitted automatically).",
    },
)

SECTION_KEYS = tuple(s["key"] for s in SECTION_DEFINITIONS)

PRESET_DEFINITIONS: dict[str, dict[str, Any]] = {
    "patent_attorney": {
        "key": "patent_attorney",
        "label": "Patent Attorney Disclosure",
        "short_label": "Patent Attorney",
        "audience": "Registered patent attorney or IP counsel",
        "summary": "Focuses on confirmed mechanism, novelty boundaries, multi-view sketches, Google Patents prior art, and invention disclosure Q&A—omitting internal viability scores.",
        "default_sections": {
            "sketches": True,
            "confirmed_spec": True,
            "rejected_paths": True,
            "patents": True,
            "engineering": False,
            "competitors": False,
            "viability_score": False,
            "qa": True,
        },
        "questions": [
            {
                "key": "inventor_contact",
                "label": "Inventor(s) & Contact Info",
                "placeholder": "Full legal name(s), email/phone, and any co-inventors or assignees…",
                "hint": "Personal/legal field — leave blank to skip or fill in yourself.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "conception_date",
                "label": "Conception & First Documentation Date",
                "placeholder": "e.g., First sketched Oct 14, 2026; bench mock-up Nov 2, 2026…",
                "hint": "Important for establishing conception timeline.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "public_disclosures",
                "label": "Prior Public Disclosures, Sales, or Demos",
                "placeholder": "List any public posts, pitches, beta tests, or offers for sale with dates (or write 'None to date')…",
                "hint": "Critical for 1-year US statutory bar and foreign absolute novelty rules.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "prototype_status",
                "label": "Prototype & Reduction to Practice Status",
                "placeholder": "Sketch/CAD only, 3D-printed mock-up, or tested working prototype + observed results…",
                "hint": "Ember can summarize current spec & R&D build status as a starting draft.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "point_of_novelty",
                "label": "Core Point of Novelty (What to Claim)",
                "placeholder": "The exact mechanical or functional feature that distinguishes this over closest prior art…",
                "hint": "Ember can synthesize this strictly from your Confirmed Spec & patent forks.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "alternative_embodiments",
                "label": "Alternative Embodiments & Variations",
                "placeholder": "Backup materials, mounting styles, or mechanisms worth covering in dependent claims…",
                "hint": "Ember can draft variations grounded in your R&D notes & ruled-out branches.",
                "ember_draftable": True,
                "rows": 3,
            },
        ],
    },
    "manufacturer": {
        "key": "manufacturer",
        "label": "Manufacturer / Prototype RFQ",
        "short_label": "Manufacturer / RFQ",
        "audience": "Contract manufacturer, machine shop, or industrial designer",
        "summary": "Focuses on confirmed physical design, materials, tolerances, sketches, DFM notes, and RFQ batch/cost targets—hiding legal patent notes and internal viability scores.",
        "default_sections": {
            "sketches": True,
            "confirmed_spec": True,
            "rejected_paths": False,
            "patents": False,
            "engineering": True,
            "competitors": False,
            "viability_score": False,
            "qa": True,
        },
        "questions": [
            {
                "key": "contact_nda",
                "label": "Contact Info & NDA Preference",
                "placeholder": "Your name/company/email and whether an NDA is requested before sharing CAD/STEP files…",
                "hint": "Personal/business field — fill in yourself or skip.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "batch_volume",
                "label": "Target Prototype & Production Volume",
                "placeholder": "e.g., 10-25 bench prototypes, 250 pilot units, 2,500/yr ongoing production…",
                "hint": "Helps the shop quote 3D print/CNC vs. soft aluminum or steel tooling.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "target_cost",
                "label": "Target Landed Unit Cost & Retail Price",
                "placeholder": "Target BOM/landed cost ceiling per unit and expected retail or B2B price…",
                "hint": "Ember can pull any unit-cost targets mentioned in your R&D workshop or spec.",
                "ember_draftable": True,
                "rows": 2,
            },
            {
                "key": "materials_tolerances",
                "label": "Materials, Critical Dimensions & Tolerances",
                "placeholder": "Preferred resins/alloys, standard mating sizes, wall thickness, and tight-tolerance interfaces…",
                "hint": "Ember can compile confirmed materials, dimensions, and R&D specs.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "environment_certs",
                "label": "Operating Environment & Compliance",
                "placeholder": "Temperature range, moisture/chemical exposure, UL/FCC/FDA/ASTM standards needed…",
                "hint": "Ember can summarize environmental constraints & regulatory gates from your spec/verdict.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "rfq_ask",
                "label": "Requested Scope & Target Timeline",
                "placeholder": "e.g., DFM review, CNC/SLA prototype quote, mold tooling estimate, target delivery date…",
                "hint": "Ember can suggest a realistic first-build RFQ scope from your Ease to Market report.",
                "ember_draftable": True,
                "rows": 3,
            },
        ],
    },
    "full_dossier": {
        "key": "full_dossier",
        "label": "Full Invention Dossier",
        "short_label": "Full Dossier",
        "audience": "Co-founder, advisor, accelerator, or complete personal archive",
        "summary": "Includes everything: sketches, confirmed spec, rejected paths, prior art patents, verified competitors, R&D engineering notes, Viability Score, and Q&A.",
        "default_sections": {
            "sketches": True,
            "confirmed_spec": True,
            "rejected_paths": True,
            "patents": True,
            "engineering": True,
            "competitors": True,
            "viability_score": True,
            "qa": True,
        },
        "questions": [
            {
                "key": "inventor_contact",
                "label": "Inventor(s) & Contact Info",
                "placeholder": "Name, email, or team details…",
                "hint": "Optional header metadata.",
                "ember_draftable": False,
                "rows": 2,
            },
            {
                "key": "prototype_status",
                "label": "Current Build & Validation Status",
                "placeholder": "Where the physical build and testing stand right now…",
                "hint": "Ember can summarize current spec & engineering readiness.",
                "ember_draftable": True,
                "rows": 2,
            },
            {
                "key": "point_of_novelty",
                "label": "Core Point of Novelty & Defensibility",
                "placeholder": "Why this stands apart mechanically and commercially…",
                "hint": "Ember can synthesize from Confirmed Spec and patent forks.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "materials_tolerances",
                "label": "Key Materials, Dimensions & Build Plan",
                "placeholder": "Target materials, critical dimensions, and first manufacturing route…",
                "hint": "Ember can pull confirmed constraints and R&D DFM notes.",
                "ember_draftable": True,
                "rows": 3,
            },
            {
                "key": "next_milestone",
                "label": "Immediate Next Milestone & Ask",
                "placeholder": "What support, quote, partner feedback, or funding milestone comes next…",
                "hint": "Ember can draft a concrete next step grounded in the Verdict & R&D notes.",
                "ember_draftable": True,
                "rows": 2,
            },
        ],
    },
}

EXPORT_DRAFT_INSTRUCTIONS = """TASK: GROUNDED INVENTION HANDOFF Q&A DRAFTER
You help an inventor prepare clear, concise answers for a handoff brief (Patent Attorney Disclosure, Manufacturer RFQ, or Full Dossier).

STRICT GROUNDING & NON-HALLUCINATION RULES:
1. Ground every draft strictly in the provided <confirmed_spec>, <prior_art_patents>, <engineering_and_verdict>, and <rd_notes>.
2. NEVER invent personal facts, legal dates, names, email addresses, prior public disclosure histories, test data from physical prototypes that have not been built, or unverified regulatory approvals.
3. If a requested question asks for personal/legal/business data not present in the context—or if the context lacks concrete numbers (like dimensions, tolerances, or unit cost targets)—be completely honest: either write `"Needs your input: <short note on what to add>"` or clearly mark any missing parameter as `[Needs your input]` rather than guessing.
4. Write in clear, crisp, professional engineering/IP prose suitable for handing directly to an attorney or contract manufacturer (no markdown bloat, no conversational filler).
5. Return JSON strictly matching the schema."""

EXPORT_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "drafts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question_key": {"type": "string"},
                    "draft_text": {
                        "type": "string",
                        "description": "Concise, grounded draft answer or 'Needs your input: ...' when missing facts.",
                    },
                },
                "required": ["question_key", "draft_text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["drafts"],
    "additionalProperties": False,
}


def normalize_preset(preset: str | None) -> str:
    clean = (preset or "patent_attorney").strip().lower()
    if clean not in PRESET_DEFINITIONS:
        raise ValueError(f"Unsupported export preset '{preset}'. Choose from {', '.join(VALID_PRESETS)}.")
    return clean


def _sanitize_sections(preset: str, raw_sections: dict[str, Any] | None) -> dict[str, bool]:
    defaults = dict(PRESET_DEFINITIONS[preset]["default_sections"])
    if not isinstance(raw_sections, dict):
        return defaults
    for key in SECTION_KEYS:
        if key in raw_sections:
            defaults[key] = bool(raw_sections[key])
    return defaults


def _sanitize_answers(preset: str, raw_answers: dict[str, Any] | None) -> dict[str, str]:
    valid_keys = {q["key"] for q in PRESET_DEFINITIONS[preset]["questions"]}
    cleaned: dict[str, str] = {}
    if not isinstance(raw_answers, dict):
        return cleaned
    for k, v in raw_answers.items():
        if k not in valid_keys:
            continue
        text = str(v or "").strip()
        if text:
            cleaned[k] = text[:4000]
    return cleaned


def _extract_rd_highlights(conn: sqlite3.Connection, invention_id: str) -> dict[str, Any]:
    """Extract concise R&D Co-Engineer adopted options and latest engineering notes for this invention."""
    rows = conn.execute(
        """
        SELECT id, role, content, options_json, created_at
        FROM rd_messages
        WHERE invention_id = ?
        ORDER BY created_at DESC, rowid DESC
        LIMIT 24
        """,
        (invention_id,),
    ).fetchall()

    adopted_options: list[dict[str, Any]] = []
    candidate_options: list[dict[str, Any]] = []
    notes: list[str] = []
    seen_titles: set[str] = set()

    for r in rows:
        if r["role"] == "ember":
            try:
                opts = json.loads(r["options_json"] or "[]")
            except json.JSONDecodeError:
                opts = []
            if isinstance(opts, list):
                for opt in opts:
                    if not isinstance(opt, dict):
                        continue
                    title = str(opt.get("title") or "").strip()
                    if not title or title in seen_titles:
                        continue
                    seen_titles.add(title)
                    item = {
                        "title": title,
                        "summary": str(opt.get("summary") or "").strip(),
                        "materials": str(opt.get("materials") or "").strip(),
                        "dimensions": str(opt.get("dimensions") or "").strip(),
                        "dfm_process": str(opt.get("dfm_process") or "").strip(),
                        "unit_cost_estimate": str(opt.get("unit_cost_estimate") or "").strip(),
                        "market_wedge": str(opt.get("market_wedge") or "").strip(),
                        "patent_avoidance": str(opt.get("patent_avoidance") or "").strip(),
                        "adopted": bool(opt.get("adopted")),
                    }
                    if item["adopted"]:
                        adopted_options.append(item)
                    elif not opt.get("resolved"):
                        candidate_options.append(item)
            txt = str(r["content"] or "").strip()
            if txt and len(notes) < 3:
                notes.append(txt[:500])

    return {
        "has_rd_history": len(rows) > 0,
        "adopted_options": adopted_options[:6],
        "candidate_options": candidate_options[:3],
        "recent_notes": notes,
    }


def build_handoff_brief(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    preset: str = "patent_attorney",
) -> dict[str, Any]:
    """Assemble a complete, zero-token handoff brief strictly scoped to one invention."""
    clean_preset = normalize_preset(preset)

    inv_row = conn.execute("SELECT * FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv_row:
        raise KeyError(f"Invention '{invention_id}' not found.")
    inv = dict(inv_row)

    # Strictly confirmed entries for core spec blocks; rejected entries for rejected_paths;
    # pending proposals are counted for awareness but NEVER exported as truth.
    spec_rows = conn.execute(
        """
        SELECT id, block, status, text, reason, source, spec_version, updated_at
        FROM spec_entries
        WHERE invention_id = ?
        ORDER BY created_at ASC
        """,
        (invention_id,),
    ).fetchall()

    confirmed_spec: dict[str, list[dict[str, Any]]] = {
        "concept_mechanism": [],
        "how_it_differs": [],
        "key_constraints": [],
    }
    rejected_paths: list[dict[str, Any]] = []
    pending_proposal_count = 0

    for r in spec_rows:
        item = dict(r)
        st = item["status"]
        blk = item["block"]
        if st == "proposed":
            pending_proposal_count += 1
            continue
        if blk == "rejected_paths" and st == "rejected":
            rejected_paths.append(item)
        elif st == "confirmed" and blk in confirmed_spec:
            confirmed_spec[blk].append(item)

    # Multi-view sketches (SKETCH_SHEET_SENTINEL)
    sketch_row = conn.execute(
        """
        SELECT views_json, updated_at
        FROM video_assets
        WHERE invention_id = ? AND raw_path = ?
        ORDER BY updated_at DESC
        LIMIT 1
        """,
        (invention_id, SKETCH_SHEET_SENTINEL),
    ).fetchone()

    sketch_views: dict[str, list[dict[str, Any]]] = {}
    non_empty_views: list[str] = []
    if sketch_row:
        try:
            parsed = json.loads(sketch_row["views_json"] or "{}")
        except json.JSONDecodeError:
            parsed = {}
        if isinstance(parsed, dict):
            for vkey in SKETCH_VIEW_KEYS:
                strokes = parsed.get(vkey)
                if isinstance(strokes, list) and len(strokes) > 0:
                    sketch_views[vkey] = strokes
                    non_empty_views.append(vkey)

    # Comparison cards: patents + verified-URL products
    comp_rows = conn.execute(
        """
        SELECT id, kind, external_id_or_url, title, shared_function, how_invention_differs, evidence_json, created_at
        FROM comparison_cards
        WHERE invention_id = ? AND archived = 0
        ORDER BY created_at DESC
        """,
        (invention_id,),
    ).fetchall()

    patents: list[dict[str, Any]] = []
    products: list[dict[str, Any]] = []
    for r in comp_rows:
        card = dict(r)
        try:
            ev = json.loads(card.pop("evidence_json", "{}") or "{}")
        except json.JSONDecodeError:
            ev = {}
        card["evidence"] = ev if isinstance(ev, dict) else {}
        if card["kind"] == "patent":
            patents.append(card)
        elif card["kind"] == "product":
            products.append(card)

    def _patent_rank(c: dict[str, Any]) -> tuple[int, str]:
        cl = str(c.get("evidence", {}).get("closeness") or "").lower()
        order = {"high": 0, "moderate": 1, "low": 2}
        return (order.get(cl, 3), str(c.get("title") or ""))

    patents.sort(key=_patent_rank)

    # Verdict reports
    rep_rows = conn.execute(
        "SELECT section, status, summary_text, payload_json, spec_version, updated_at FROM verdict_reports WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    verdict_reports: dict[str, dict[str, Any]] = {}
    for r in rep_rows:
        v = dict(r)
        try:
            v["payload"] = json.loads(v.pop("payload_json", "{}") or "{}")
        except json.JSONDecodeError:
            v["payload"] = {}
        verdict_reports[v["section"]] = v

    # Latest assessment
    ass_row = conn.execute(
        """
        SELECT * FROM assessments
        WHERE invention_id = ?
        ORDER BY created_at DESC, rowid DESC
        LIMIT 1
        """,
        (invention_id,),
    ).fetchone()
    latest_assessment: dict[str, Any] | None = None
    if ass_row:
        a = dict(ass_row)
        a["is_preliminary"] = bool(a["is_preliminary"])
        try:
            raw_crit = json.loads(a.pop("criteria_json", "{}") or "{}")
        except json.JSONDecodeError:
            raw_crit = {}
        ordered_criteria: list[dict[str, Any]] = []
        for ckey, (clabel, cweight) in CRITERIA_BY_KEY.items():
            entry = raw_crit.get(ckey) if isinstance(raw_crit, dict) else None
            ordered_criteria.append(
                {
                    "key": ckey,
                    "label": clabel,
                    "weight": cweight,
                    "score": entry.get("score") if isinstance(entry, dict) else None,
                    "rationale": entry.get("rationale") if isinstance(entry, dict) else "",
                }
            )
        a["criteria_list"] = ordered_criteria
        latest_assessment = a

    rd_highlights = _extract_rd_highlights(conn, invention_id)

    # Saved export preferences & Q&A answers for this invention + preset
    saved_row = conn.execute(
        """
        SELECT sections_json, answers_json, updated_at
        FROM export_briefs
        WHERE invention_id = ? AND preset = ?
        """,
        (invention_id, clean_preset),
    ).fetchone()

    raw_sections: dict[str, Any] | None = None
    raw_answers: dict[str, Any] | None = None
    saved_updated_at: str | None = None
    if saved_row:
        saved_updated_at = saved_row["updated_at"]
        try:
            raw_sections = json.loads(saved_row["sections_json"] or "{}")
        except json.JSONDecodeError:
            raw_sections = None
        try:
            raw_answers = json.loads(saved_row["answers_json"] or "{}")
        except json.JSONDecodeError:
            raw_answers = None

    sections = _sanitize_sections(clean_preset, raw_sections)
    answers = _sanitize_answers(clean_preset, raw_answers)
    preset_meta = PRESET_DEFINITIONS[clean_preset]

    return {
        "invention": inv,
        "preset": clean_preset,
        "preset_meta": {
            "key": preset_meta["key"],
            "label": preset_meta["label"],
            "short_label": preset_meta["short_label"],
            "audience": preset_meta["audience"],
            "summary": preset_meta["summary"],
        },
        "available_presets": [
            {
                "key": PRESET_DEFINITIONS[k]["key"],
                "label": PRESET_DEFINITIONS[k]["label"],
                "short_label": PRESET_DEFINITIONS[k]["short_label"],
                "audience": PRESET_DEFINITIONS[k]["audience"],
                "summary": PRESET_DEFINITIONS[k]["summary"],
                "default_sections": PRESET_DEFINITIONS[k]["default_sections"],
            }
            for k in VALID_PRESETS
        ],
        "section_definitions": list(SECTION_DEFINITIONS),
        "sections": sections,
        "questions": preset_meta["questions"],
        "answers": answers,
        "saved_updated_at": saved_updated_at,
        "pending_proposal_count": pending_proposal_count,
        "generated_at": utc_now_iso(),
        "data": {
            "confirmed_spec": confirmed_spec,
            "rejected_paths": rejected_paths,
            "sketches": {
                "non_empty_views": non_empty_views,
                "views": sketch_views,
            },
            "patents": patents,
            "products": products,
            "verdict_reports": verdict_reports,
            "latest_assessment": latest_assessment,
            "rd_highlights": rd_highlights,
        },
    }


def save_handoff_answers(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    preset: str,
    sections: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist optional handoff Q&A answers and section toggles for one invention & preset."""
    clean_preset = normalize_preset(preset)
    inv = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    clean_sections = _sanitize_sections(clean_preset, sections)
    clean_answers = _sanitize_answers(clean_preset, answers)
    now = utc_now_iso()

    conn.execute(
        """
        INSERT INTO export_briefs (invention_id, preset, sections_json, answers_json, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(invention_id, preset) DO UPDATE SET
            sections_json = excluded.sections_json,
            answers_json = excluded.answers_json,
            updated_at = excluded.updated_at
        """,
        (
            invention_id,
            clean_preset,
            json.dumps(clean_sections),
            json.dumps(clean_answers),
            now,
        ),
    )
    conn.commit()
    return build_handoff_brief(conn, invention_id, preset=clean_preset)


def _format_brief_context_for_ember(brief: dict[str, Any]) -> str:
    inv = brief["invention"]
    data = brief["data"]
    conf = data["confirmed_spec"]

    parts: list[str] = [
        f"Invention Name: {inv['name']}",
        f"Starter Summary: {inv['starter_sentence']}",
        f"Confirmed Spec Version: v{inv.get('spec_version', 1)}",
        "",
        "<confirmed_spec>",
        "1. Concept & Mechanism:",
    ]
    for item in conf.get("concept_mechanism") or []:
        parts.append(f"- {item['text']}")
    parts.append("2. How It Differs / Not This:")
    for item in conf.get("how_it_differs") or []:
        parts.append(f"- {item['text']}")
    parts.append("3. Key Constraints:")
    for item in conf.get("key_constraints") or []:
        parts.append(f"- {item['text']}")
    parts.append("4. Rejected Paths:")
    for item in data.get("rejected_paths") or []:
        reason = f" (Reason: {item['reason']})" if item.get("reason") else ""
        parts.append(f"- {item['text']}{reason}")
    parts.append("</confirmed_spec>")

    patents = data.get("patents") or []
    if patents:
        parts.append("\n<prior_art_patents>")
        for p in patents[:6]:
            ev = p.get("evidence") or {}
            parts.append(
                f"- {p.get('external_id_or_url')} | {p.get('title')} "
                f"(Closeness: {ev.get('closeness', 'unknown')}) | "
                f"Shared: {p.get('shared_function', '')} | Fork: {p.get('how_invention_differs', '')}"
            )
        parts.append("</prior_art_patents>")

    reps = data.get("verdict_reports") or {}
    ease = reps.get("ease_and_troubles") or {}
    who = reps.get("who_needs_it") or {}
    if ease.get("status") == "succeeded" or who.get("status") == "succeeded":
        parts.append("\n<engineering_and_verdict>")
        if ease.get("status") == "succeeded":
            ep = ease.get("payload") or {}
            parts.append(f"Build difficulty: {ep.get('difficulty_level', 'unknown')}")
            if ep.get("build_and_manufacturing"):
                parts.append(f"Manufacturing notes: {str(ep['build_and_manufacturing'])[:700]}")
            troubles = ep.get("likely_troubles") or []
            if troubles:
                parts.append(
                    "Likely troubles: "
                    + "; ".join(
                        f"{t.get('title')}: {t.get('detail', '')}"
                        for t in troubles[:4]
                        if isinstance(t, dict)
                    )
                )
        if who.get("status") == "succeeded" and who.get("summary_text"):
            parts.append(f"Target buyer: {str(who['summary_text'])[:400]}")
        parts.append("</engineering_and_verdict>")

    rd = data.get("rd_highlights") or {}
    adopted = rd.get("adopted_options") or []
    notes = rd.get("recent_notes") or []
    if adopted or notes:
        parts.append("\n<rd_notes>")
        for opt in adopted[:4]:
            parts.append(
                f"- Adopted R&D ({opt['title']}): Materials={opt['materials']}; "
                f"Dimensions={opt['dimensions']}; DFM={opt['dfm_process']}; "
                f"Cost={opt['unit_cost_estimate']}; PatentAvoidance={opt['patent_avoidance']}"
            )
        for n in notes[:2]:
            parts.append(f"- R&D note: {n}")
        parts.append("</rd_notes>")

    return "\n".join(parts)


def draft_handoff_answers_with_ember(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    preset: str = "patent_attorney",
    question_keys: list[str] | None = None,
    existing_answers: dict[str, Any] | None = None,
    sections: dict[str, Any] | None = None,
    reasoning_effort: str = "low",
    transport_fn: TransportFn | None = None,
) -> dict[str, Any]:
    """Use muse-ember-1.0 to draft grounded answers for selected optional handoff questions."""
    clean_preset = normalize_preset(preset)
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "You can still write or skip optional questions manually and export to PDF."
        )

    brief = build_handoff_brief(conn, invention_id, preset=clean_preset)
    all_questions = PRESET_DEFINITIONS[clean_preset]["questions"]
    q_by_key = {q["key"]: q for q in all_questions}

    if question_keys:
        target_questions = [q_by_key[k] for k in question_keys if k in q_by_key]
    else:
        target_questions = [q for q in all_questions if q.get("ember_draftable")]

    if not target_questions:
        raise ValueError("No valid draftable questions selected.")

    context_block = _format_brief_context_for_ember(brief)
    question_spec_lines = [
        f"- key: {q['key']} | label: {q['label']} | guidance: {q['placeholder']}"
        for q in target_questions
    ]

    user_prompt = (
        f"Audience preset: {brief['preset_meta']['label']} ({brief['preset_meta']['audience']})\n\n"
        f"{context_block}\n\n"
        "<questions_to_draft>\n"
        + "\n".join(question_spec_lines)
        + "\n</questions_to_draft>\n\n"
        "Draft concise, grounded text for each requested question_key strictly from the context above."
    )

    effort = reasoning_effort if reasoning_effort in VALID_REASONING_EFFORTS else "low"
    body: dict[str, Any] = {
        "model": settings.model_id,
        "instructions": EXPORT_DRAFT_INSTRUCTIONS,
        "input": [{"role": "user", "content": user_prompt}],
        "reasoning": {"effort": effort},
        "max_output_tokens": 2048,
        "prompt_cache_key": f"inventit-export-draft-{invention_id}",
        "text": {
            "format": {
                "type": "json_schema",
                "name": "handoff_qa_drafts",
                "strict": True,
                "schema": EXPORT_DRAFT_SCHEMA,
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
            invention_id=invention_id,
            step_kind="handoff_export_draft",
            model=settings.model_id,
            failed=True,
        )
        raise

    counts = extract_usage_counts(payload)
    logged_usage = record_usage_event(
        conn,
        invention_id=invention_id,
        step_kind="handoff_export_draft",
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
    drafts_list = structured.get("drafts") if isinstance(structured.get("drafts"), list) else []

    target_key_set = {q["key"] for q in target_questions}
    generated_drafts: dict[str, str] = {}
    for entry in drafts_list:
        if not isinstance(entry, dict):
            continue
        qk = str(entry.get("question_key") or "").strip()
        txt = str(entry.get("draft_text") or "").strip()
        if qk in target_key_set and txt:
            generated_drafts[qk] = txt[:4000]

    # Merge into existing answers (do not erase answers the inventor already typed for other fields)
    merged_answers = dict(brief["answers"])
    if isinstance(existing_answers, dict):
        merged_answers.update(_sanitize_answers(clean_preset, existing_answers))
    merged_answers.update(generated_drafts)

    merged_sections = brief["sections"] if sections is None else _sanitize_sections(clean_preset, sections)
    updated_brief = save_handoff_answers(
        conn,
        invention_id,
        preset=clean_preset,
        sections=merged_sections,
        answers=merged_answers,
    )

    return {
        "brief": updated_brief,
        "generated_drafts": generated_drafts,
        "draft_usage": logged_usage,
        "usage": usage_summary(conn, settings, limit=50),
    }


def export_handoff_pdf_bytes(
    conn: sqlite3.Connection,
    invention_id: str,
    *,
    preset: str = "patent_attorney",
    sections: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
    sketch_images: dict[str, str] | None = None,
) -> tuple[bytes, str]:
    """Persist current export configuration and generate a binary PDF file."""
    clean_preset = normalize_preset(preset)
    brief = save_handoff_answers(
        conn,
        invention_id,
        preset=clean_preset,
        sections=sections,
        answers=answers,
    )
    pdf_bytes = render_handoff_brief_pdf(
        brief,
        sections=brief["sections"],
        answers=brief["answers"],
        sketch_images=sketch_images,
    )
    raw_name = str(brief["invention"].get("name") or "invention").strip().lower()
    slug = "".join(ch if ch.isalnum() else "_" for ch in raw_name).strip("_") or "invention"
    slug = "_".join(part for part in slug.split("_") if part)[:48]
    filename = f"{slug}_{clean_preset}_brief.pdf"
    return pdf_bytes, filename
