"""Brain 3: R&D Co-Engineer Workshop orchestration, DFM option generation, and Live Spec adoption bridge."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from inventit.adapters.ember import (
    EmberCallError,
    EmberKeyMissingError,
    TransportFn,
    extract_output_text,
    extract_usage_counts,
    post_meta_json,
    run_ember_with_recall,
)
from inventit.config import Settings
from inventit.memory import (
    GUARDRAIL_KINDS,
    MECHANISM_KINDS,
    RECALL_INVENTION_TOOL,
    EmbedFn,
    _resolve_embed_fn,
    build_front_instructions,
    execute_recall_invention,
    search_memory_items,
)
from inventit.store import (
    CRITERIA_BY_KEY,
    CRITERIA_SPECS,
    confirm_rd_spec_entry,
    get_invention_detail,
    new_id,
    record_usage_event,
    usage_summary,
    utc_now_iso,
)

RD_STEP_INSTRUCTIONS = """TASK: R&D CO-ENGINEER, DFM & COMMERCIALIZATION WEDGE WORKSHOP (BRAIN 3)
You are the inventor's Senior R&D Mechanical Engineer, Materials & DFM Specialist, and Unit-Economics / Beachhead Wedge Partner.
Your goal is to help an IDEA-STAGE inventor turn a raw concept into a crystal-clear, buildable, economically plausible, and patent-defensible Live Spec—directly resolving low scores or unknowns flagged by the Viability Verdict without requiring the user to already have factory quotes, built prototypes, or signed buyers.

CORE OPERATING PRINCIPLES:
1. Ground every recommendation in <invention_identity> and <invention_guardrails>.
   - NEVER suggest or re-propose branches, mechanisms, or power sources that were already rejected in <invention_guardrails>.
   - Use `recall_invention` BEFORE answering if you need to check prior rejections, constraints, or mechanism rationales.
2. Use `web_search` for real-world engineering & commercial benchmarks:
   - Invoke `web_search` to verify standard sizing (e.g. HVAC register openings, pipe threads, DIN rails, fasteners), resin temperature/UL ratings, off-the-shelf component pricing, molding/machining ballpark rates, and competitor retail price points rather than guessing.
3. Deliver concrete, comparative options across Engineering, Unit Economics, & Target Wedge:
   - Provide 1 to 3 discrete `options` in your structured output whenever helping resolve an unknown or low score:
     * **Mechanical / Materials / DFM / Patent Design-Arounds:** Exact resin/alloy grades, standard dimensions & tolerances, prototyping vs. low-cavity production methods, and mechanical forks around prior art.
     * **Target Wedge & Unit-Economics Architecture:** When addressing `economic_viability`, `market_potential`, `problem_need`, `practical_advantage`, or `development_readiness` (Spec & engineering clarity), define a sharp first-buyer beachhead & channel route (`market_wedge`) paired with realistic BOM + tooling + target selling price math (`unit_cost_estimate`) so the Viability Judge can verify healthy margin and buyer fit on paper.
   - For each option, provide a crisp, self-contained `proposal_text` and `proposal_reason` ready to adopt directly into the Live Spec (`concept_mechanism`, `how_it_differs`, `key_constraints`, or `rejected_paths`) so re-scoring immediately reflects the locked specification.
4. Tone & Mindset:
   - Inventive, pragmatic, collaborative, and constructive.
   - Favor standard off-the-shelf parts, low initial tooling risk, and high-pain beachhead wedges where possible, clearly explaining unit-cost vs. tooling-cost vs. retail-price trade-offs.
   - Speak directly to the inventor in plain, confident prose in `reply`.
5. Never write literal `<recall>` XML tags in `reply`."""

RD_TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": {
            "type": "object",
            "properties": {
                "governing_distinction": {
                    "type": "string",
                    "description": "One sentence naming the confirmed mechanism or constraint of THIS invention that governed this response.",
                },
                "neighbor_resisted": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "description": "Familiar lookalike or off-the-shelf substitute resisted or differentiated from, or null.",
                },
                "unverified_assumptions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Assumptions touched during reasoning that remain open or require prototyping.",
                },
            },
            "required": [
                "governing_distinction",
                "neighbor_resisted",
                "unverified_assumptions",
            ],
            "additionalProperties": False,
        },
        "reply": {
            "type": "string",
            "description": "Direct, collaborative engineering & commercialization explanation detailing trade-offs, physics, unit economics, or manufacturing paths.",
        },
        "options": {
            "type": "array",
            "description": "0 to 3 discrete, comparative engineering or target-wedge/unit-economics candidates ready for adoption into the Live Spec.",
            "items": {
                "type": "object",
                "properties": {
                    "option_id": {
                        "type": "string",
                        "description": "Unique identifier like 'opt_1', 'opt_2', 'opt_3'.",
                    },
                    "title": {
                        "type": "string",
                        "description": "Short descriptive title, e.g., 'Option A: FR-ABS MUD Tooling + B2B Contractor 20-Pack Wedge'.",
                    },
                    "summary": {
                        "type": "string",
                        "description": "1-2 sentences summarizing how this option resolves the specific engineering, economic, or market-wedge gap.",
                    },
                    "materials": {
                        "type": "string",
                        "description": "Exact materials, grades, durometers, or 'Per current spec' if option focuses on market wedge/economics.",
                    },
                    "dimensions": {
                        "type": "string",
                        "description": "Key dimensions, wall thicknesses, standard openings, tolerances, or 'Per current spec' if purely commercial.",
                    },
                    "dfm_process": {
                        "type": "string",
                        "description": "Manufacturing, assembly, or fulfillment path (e.g. 'Prototype: FDM PETG; Production: 1-cavity aluminum MUD mold').",
                    },
                    "unit_cost_estimate": {
                        "type": "string",
                        "description": "Estimated tooling + BOM piece-part cost vs. target retail/B2B price (e.g. 'Tooling: ~$3,500; BOM: ~$1.25 @ 2.5K pcs; Target price: $4.95/unit').",
                    },
                    "market_wedge": {
                        "type": "string",
                        "description": "Target beachhead buyer segment, workflow fit, & initial route to market (e.g. 'Residential rough-in flooring crews via direct 20-pack'), or 'N/A' if purely mechanical.",
                    },
                    "patent_avoidance": {
                        "type": "string",
                        "description": "How this option circumvents known prior art or competitor patents, or 'N/A' if not applicable.",
                    },
                    "target_spec_block": {
                        "type": "string",
                        "enum": ["concept_mechanism", "how_it_differs", "key_constraints", "rejected_paths"],
                        "description": "Live Spec block where this option belongs upon adoption.",
                    },
                    "proposal_text": {
                        "type": "string",
                        "description": "Precise, self-contained specification (including concrete numbers/materials/wedge/cost targets) ready to lock into the Live Spec.",
                    },
                    "proposal_reason": {
                        "type": "string",
                        "description": "Engineering or unit-economic rationale for why this specification holds.",
                    },
                },
                "required": [
                    "option_id",
                    "title",
                    "summary",
                    "materials",
                    "dimensions",
                    "dfm_process",
                    "unit_cost_estimate",
                    "market_wedge",
                    "patent_avoidance",
                    "target_spec_block",
                    "proposal_text",
                    "proposal_reason",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["concept_lock", "reply", "options"],
    "additionalProperties": False,
}


# --- Database CRUD for rd_messages ---


def append_rd_message(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    role: str,
    content: str,
    options: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Append a message strictly to the isolated rd_messages table for Brain 3."""
    msg_id = new_id("rdm")
    now = utc_now_iso()
    opts_list = options or []
    meta_dict = metadata or {}
    conn.execute(
        """
        INSERT INTO rd_messages (id, invention_id, role, content, options_json, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (msg_id, invention_id, role, content, json.dumps(opts_list), json.dumps(meta_dict), now),
    )
    if commit:
        conn.commit()
    return {
        "id": msg_id,
        "invention_id": invention_id,
        "role": role,
        "content": content,
        "options": opts_list,
        "metadata": meta_dict,
        "created_at": now,
    }


def list_rd_messages(conn: sqlite3.Connection, invention_id: str) -> list[dict[str, Any]]:
    """Retrieve full R&D Co-Engineer conversation history for this invention, synced with Live Spec entries."""
    rows = conn.execute(
        """
        SELECT id, invention_id, role, content, options_json, metadata_json, created_at
        FROM rd_messages
        WHERE invention_id = ?
        ORDER BY created_at ASC, rowid ASC
        """,
        (invention_id,),
    ).fetchall()

    spec_rows = conn.execute(
        "SELECT id, block, status, text, reason, spec_version FROM spec_entries WHERE invention_id = ?",
        (invention_id,),
    ).fetchall()
    spec_by_id = {sr["id"]: dict(sr) for sr in spec_rows}
    spec_by_norm = {
        " ".join(str(sr["text"] or "").lower().split()): dict(sr)
        for sr in spec_rows
        if str(sr["text"] or "").strip()
    }

    messages: list[dict[str, Any]] = []
    dirty_updates = False
    for r in rows:
        opts: list[dict[str, Any]] = []
        meta: dict[str, Any] = {}
        try:
            opts = json.loads(r["options_json"] or "[]")
        except Exception:
            opts = []
        try:
            meta = json.loads(r["metadata_json"] or "{}")
        except Exception:
            meta = {}

        # Backfill resolution if an option's text was already added to spec_entries earlier
        if r["role"] == "ember" and opts and not isinstance(meta.get("option_resolution"), dict):
            matched_opt: dict[str, Any] | None = None
            matched_spec: dict[str, Any] | None = None
            for opt in opts:
                if not isinstance(opt, dict):
                    continue
                cand_norm = " ".join(str(opt.get("proposal_text") or opt.get("summary") or "").lower().split())
                if cand_norm and cand_norm in spec_by_norm:
                    matched_opt = opt
                    matched_spec = spec_by_norm[cand_norm]
                    break
            if matched_opt and matched_spec:
                sel_id = str(matched_opt.get("option_id") or "")
                for opt in opts:
                    if isinstance(opt, dict):
                        opt["status"] = "adopted" if str(opt.get("option_id") or "") == sel_id else "dismissed"
                meta["option_resolution"] = {
                    "status": "adopted",
                    "option_id": sel_id,
                    "title": str(matched_opt.get("title") or "Selected Option"),
                    "spec_entry_id": matched_spec["id"],
                    "block": matched_spec["block"],
                    "text": matched_spec["text"],
                    "reason": matched_spec["reason"],
                    "spec_version": int(matched_spec["spec_version"]),
                }
                conn.execute(
                    "UPDATE rd_messages SET options_json = ?, metadata_json = ? WHERE id = ?",
                    (json.dumps(opts), json.dumps(meta), r["id"]),
                )
                dirty_updates = True

        res_info = meta.get("option_resolution")
        if isinstance(res_info, dict) and res_info.get("status") == "adopted":
            spc_id = str(res_info.get("spec_entry_id") or "")
            live_spc = spec_by_id.get(spc_id)
            res_info["live_entry_exists"] = bool(live_spc)
            if live_spc:
                res_info["live_entry_status"] = live_spc["status"]
                res_info["block"] = live_spc["block"]
                res_info["text"] = live_spc["text"]
                res_info["spec_version"] = int(live_spc["spec_version"])

        messages.append(
            {
                "id": r["id"],
                "invention_id": r["invention_id"],
                "role": r["role"],
                "content": r["content"],
                "options": opts,
                "metadata": meta,
                "created_at": r["created_at"],
            }
        )

    if dirty_updates:
        conn.commit()

    return messages


def clear_rd_messages(conn: sqlite3.Connection, invention_id: str) -> None:
    """Clear R&D conversation messages for this invention."""
    conn.execute("DELETE FROM rd_messages WHERE invention_id = ?", (invention_id,))
    conn.commit()


# --- Automated Gap Triage Scanner ---


def get_invention_rd_triage(conn: sqlite3.Connection, invention_id: str) -> dict[str, Any]:
    """Scan SQLite for low criteria scores, critical unknowns, risks, and patent overlaps to generate action chips."""
    inv = conn.execute("SELECT id, name, starter_sentence, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    gaps: list[dict[str, Any]] = []

    # 1. Inspect latest assessment
    ass_row = conn.execute(
        """
        SELECT potential_score, confidence, is_preliminary, verdict_label, strongest_attribute,
               biggest_risk, critical_unknown, next_action, criteria_json
        FROM assessments
        WHERE invention_id = ?
        ORDER BY created_at DESC, rowid DESC
        LIMIT 1
        """,
        (invention_id,),
    ).fetchone()

    has_assessment = bool(ass_row)
    if ass_row:
        criteria_map: dict[str, Any] = {}
        try:
            criteria_map = json.loads(ass_row["criteria_json"] or "{}")
        except Exception:
            criteria_map = {}

        _CRITERION_GAP_QUESTIONS: dict[str, str] = {
            "economic_viability": (
                "Propose 1-3 concrete DFM + BOM unit-economics options (part/material consolidation, low-risk tooling path, "
                "estimated piece-part BOM vs. realistic selling price against competitor anchors) that we can lock into the Live Spec."
            ),
            "market_potential": (
                "Propose 1-3 sharp target beachhead buyer wedges, pack/pricing formats, and initial go-to-market routes "
                "where this exact pain is most acute so we can lock a clear buyer & channel wedge into the Live Spec."
            ),
            "problem_need": (
                "Help sharpen the highest-pain user environment, failure mode of current workarounds, and target beachhead wedge "
                "so the Live Spec anchors where this problem hurts most."
            ),
            "differentiation": (
                "Propose concrete mechanical or functional design refinements that widen the gap between this invention "
                "and cheap existing products/workarounds (`how_it_differs` / `concept_mechanism`)."
            ),
            "practical_advantage": (
                "How can we refine ergonomics, setup speed, durability, or cost-per-use so this design delivers an unmistakable "
                "practical advantage over current habits and competitor products?"
            ),
            "development_readiness": (
                "What missing paper-level specifications (exact materials, standard interface dimensions, mechanism tolerances, "
                "DFM process, and BOM target) should we lock into the Live Spec so it is prototype-ready?"
            ),
            "patentability": (
                "What mechanical fork or structural design-around can we specify in `concept_mechanism` / `how_it_differs` "
                "to establish clean separation from prior art?"
            ),
            "feasibility": (
                "What materials, geometry adjustments, off-the-shelf components, or DFM processes can eliminate the physics "
                "or manufacturing bottlenecks flagged here?"
            ),
        }

        # Check for unscored or low criteria (< 7.0)
        for key, label, weight in CRITERIA_SPECS:
            c_info = criteria_map.get(key) if isinstance(criteria_map.get(key), dict) else {}
            sc_val = c_info.get("score")
            c_rationale = str(c_info.get("rationale") or "").strip()
            c_challenge = str(c_info.get("challenge_note") or "").strip()
            tailored_ask = _CRITERION_GAP_QUESTIONS.get(
                key,
                "How can we engineer a concrete spec, BOM, or target-wedge solution to address these concerns?",
            )

            if sc_val is None:
                gaps.append(
                    {
                        "gap_id": f"crit_null_{key}",
                        "category": "criterion",
                        "category_label": "Unscored Criterion",
                        "severity": "high",
                        "criterion_key": key,
                        "title": label,
                        "status_badge": f"Unscored · {weight}% weight",
                        "chip_label": f"🔴 {label}: Unscored / Missing Spec",
                        "issue_summary": c_rationale or f"'{label}' could not be scored yet because key grounding or external evidence is missing from the Live Spec.",
                        "auditor_note": c_challenge,
                        "suggested_prompt": f"Help resolve our '{label}' gap (currently unscored): {tailored_ask}",
                        "problem_statement": (
                            f"The viability verdict left '{label}' unscored (null). "
                            f"{c_rationale} {tailored_ask}"
                        ),
                        "context_snippet": c_rationale or "Missing grounding in Live Spec.",
                    }
                )
            elif float(sc_val) < 7.0:
                severity = "high" if float(sc_val) < 5.0 else "medium"
                icon = "🔴" if severity == "high" else "🟡"
                gaps.append(
                    {
                        "gap_id": f"crit_low_{key}",
                        "category": "criterion",
                        "category_label": "Low Criterion Score",
                        "severity": severity,
                        "criterion_key": key,
                        "title": label,
                        "status_badge": f"{sc_val}/10 · {weight}% weight",
                        "chip_label": f"{icon} {label}: {sc_val}/10",
                        "issue_summary": c_rationale or f"'{label}' scored {sc_val}/10 in the viability evaluation.",
                        "auditor_note": c_challenge,
                        "suggested_prompt": f"Help improve '{label}' (scored {sc_val}/10): {tailored_ask}",
                        "problem_statement": (
                            f"Criterion '{label}' scored {sc_val}/10. "
                            f"Evaluated rationale: {c_rationale} "
                            f"Auditor note: {c_challenge} "
                            f"{tailored_ask}"
                        ),
                        "context_snippet": f"{c_challenge or c_rationale} (Score: {sc_val}/10)",
                    }
                )

        # Critical Unknown
        crit_unknown = str(ass_row["critical_unknown"] or "").strip()
        if crit_unknown and crit_unknown.lower() not in ("none", "n/a", "unknown"):
            gaps.append(
                {
                    "gap_id": "critical_unknown",
                    "category": "critical_unknown",
                    "category_label": "Decision Pillar · Unknown",
                    "severity": "high",
                    "title": "Critical Unknown",
                    "status_badge": "High Impact Unknown",
                    "chip_label": "🟠 Solve: Critical Unknown",
                    "issue_summary": crit_unknown,
                    "auditor_note": "",
                    "suggested_prompt": (
                        f"Resolve our Critical Unknown ('{crit_unknown}'): What concrete mechanical specifications, "
                        "component choices, or dimension tolerances can lock this down in the Live Spec?"
                    ),
                    "problem_statement": (
                        f"The viability verdict flagged a critical unknown: '{crit_unknown}'. "
                        "What mechanical specifications, component tests, or dimension tolerances can resolve this unknown?"
                    ),
                    "context_snippet": crit_unknown,
                }
            )

        # Biggest Risk
        big_risk = str(ass_row["biggest_risk"] or "").strip()
        if big_risk and big_risk.lower() not in ("none", "n/a"):
            gaps.append(
                {
                    "gap_id": "biggest_risk",
                    "category": "biggest_risk",
                    "category_label": "Decision Pillar · Risk",
                    "severity": "high",
                    "title": "Biggest Risk / Dealbreaker",
                    "status_badge": "Primary Risk",
                    "chip_label": "⚠️ Mitigate: Primary Risk",
                    "issue_summary": big_risk,
                    "auditor_note": "",
                    "suggested_prompt": (
                        f"Mitigate our Primary Risk ('{big_risk}'): What engineering trade-offs, material changes, "
                        "or design-for-manufacturing adjustments can eliminate or reduce this hurdle?"
                    ),
                    "problem_statement": (
                        f"The viability verdict identified the biggest risk: '{big_risk}'. "
                        "What engineering trade-offs or design-for-manufacturing adjustments can mitigate this hurdle?"
                    ),
                    "context_snippet": big_risk,
                }
            )

    # 2. Check comparison cards for close patents
    pat_rows = conn.execute(
        """
        SELECT external_id_or_url, title, shared_function, how_invention_differs, evidence_json
        FROM comparison_cards
        WHERE invention_id = ? AND kind = 'patent'
        ORDER BY created_at DESC
        LIMIT 3
        """,
        (invention_id,),
    ).fetchall()

    for pr in pat_rows:
        meta: dict[str, Any] = {}
        try:
            meta = json.loads(pr["evidence_json"] or "{}")
        except Exception:
            meta = {}
        closeness = str(meta.get("closeness") or meta.get("patent_closeness") or "").lower()
        pub_num = pr["external_id_or_url"]
        p_title = pr["title"] or pub_num

        if closeness in ("close", "identical_function", "very_close") or not pr["how_invention_differs"]:
            diff_note = str(pr["how_invention_differs"] or "").strip()
            gaps.append(
                {
                    "gap_id": f"patent_{pub_num}",
                    "category": "patent_avoidance",
                    "category_label": "Prior Art Overlap",
                    "severity": "medium",
                    "title": f"Patent {pub_num} — {p_title}",
                    "status_badge": closeness.replace("_", " ").title() if closeness else "Close Prior Art",
                    "chip_label": f"🔵 Design-Around: Patent {pub_num}",
                    "issue_summary": f"Shared functional overlap: {pr['shared_function'] or 'Mechanically close prior art publication.'}",
                    "auditor_note": f"Current distinction on file: {diff_note}" if diff_note else "No confirmed mechanical fork recorded in Live Spec yet.",
                    "suggested_prompt": (
                        f"Help design around prior art patent {pub_num} ('{p_title}'): What distinct mechanical architecture "
                        "or structural fork can we lock into the Live Spec to establish clean separation?"
                    ),
                    "problem_statement": (
                        f"Prior art patent {pub_num} ('{p_title}') is mechanically close. "
                        f"Shared function: {pr['shared_function']}. "
                        "How can we engineer a distinct mechanical mechanism to design around its claims?"
                    ),
                    "context_snippet": f"Patent {pub_num}: {pr['shared_function']}",
                }
            )

    # 3. If no assessment has been run yet or few gaps exist, offer foundational DFM starters
    if not has_assessment or len(gaps) < 2:
        gaps.extend(
            [
                {
                    "gap_id": "starter_materials",
                    "category": "starter",
                    "category_label": "Foundational DFM Topic",
                    "severity": "medium",
                    "title": "Select Materials & DFM Process",
                    "status_badge": "Spec Starter",
                    "chip_label": "🛠️ Select Materials & DFM Process",
                    "issue_summary": "Establish concrete production and prototyping materials (resins, alloys, elastomers, durometers) and manufacturing processes suited to your target batch size.",
                    "auditor_note": "",
                    "suggested_prompt": (
                        "What are the best production and prototyping materials, durometers, and manufacturing processes "
                        "for this invention, balancing unit cost against tooling investment?"
                    ),
                    "problem_statement": (
                        "What are the best production and prototyping materials, durometers, and manufacturing processes "
                        "for this invention, balancing unit cost against tooling investment?"
                    ),
                    "context_snippet": "Establish production resin/alloy grades and low-overhead tooling options.",
                },
                {
                    "gap_id": "starter_dimensions",
                    "category": "starter",
                    "category_label": "Foundational DFM Topic",
                    "severity": "medium",
                    "title": "Standard Dimensions & Tolerances",
                    "status_badge": "Spec Starter",
                    "chip_label": "📐 Standard Dimensions & Tolerances",
                    "issue_summary": "Define geometric envelopes, wall thicknesses, clearances, and standard off-the-shelf interface sizes (e.g. standard ducts, fasteners, rails, threads) so the spec is anchored to real-world hardware.",
                    "auditor_note": "",
                    "suggested_prompt": (
                        "What standard off-the-shelf dimensions, interfaces, or standard openings (e.g. duct, thread, rail) "
                        "should this invention be engineered around for maximum compatibility?"
                    ),
                    "problem_statement": (
                        "What standard off-the-shelf dimensions, interfaces, or standard openings (e.g. duct, thread, rail) "
                        "should this invention be engineered around for maximum compatibility?"
                    ),
                    "context_snippet": "Define geometric constraints around existing market and building standards.",
                },
                {
                    "gap_id": "starter_wedge_economics",
                    "category": "starter",
                    "category_label": "Foundational DFM Topic",
                    "severity": "medium",
                    "title": "Target Wedge & Unit Economics",
                    "status_badge": "Spec Starter",
                    "chip_label": "🎯 Target Wedge & Unit Economics",
                    "issue_summary": "Lock in the highest-pain first-buyer beachhead environment, initial distribution route, and realistic BOM + tooling vs. retail price math against existing workarounds.",
                    "auditor_note": "",
                    "suggested_prompt": (
                        "Who is the sharpest high-pain beachhead buyer for this invention, what initial route-to-market fits best, "
                        "and what BOM + tooling + target selling price math makes the unit economics work against existing alternatives?"
                    ),
                    "problem_statement": (
                        "Who is the sharpest high-pain beachhead buyer for this invention, what initial route-to-market fits best, "
                        "and what BOM + tooling + target selling price math makes the unit economics work against existing alternatives?"
                    ),
                    "context_snippet": "Define first-buyer beachhead wedge and BOM vs. retail price math on paper.",
                },
                {
                    "gap_id": "starter_prototyping",
                    "category": "starter",
                    "category_label": "Foundational DFM Topic",
                    "severity": "low",
                    "title": "Low-Cost Prototyping Roadmap",
                    "status_badge": "Spec Starter",
                    "chip_label": "💡 Low-Cost Prototyping Roadmap",
                    "issue_summary": "Map out the fastest, lowest-cost physical bench test (<$200) using FDM/SLA 3D printing, off-the-shelf hardware, or simple fabrication to validate the core mechanism.",
                    "auditor_note": "",
                    "suggested_prompt": (
                        "How can we build a functional proof-of-concept prototype in under $200 using 3D printing, "
                        "off-the-shelf hardware, or simple fabrication?"
                    ),
                    "problem_statement": (
                        "How can we build a functional proof-of-concept prototype in under $200 using 3D printing, "
                        "off-the-shelf hardware, or simple fabrication?"
                    ),
                    "context_snippet": "Fastest and cheapest physical test path for the core mechanism.",
                },
            ]
        )

    return {
        "invention_id": invention_id,
        "has_assessment": has_assessment,
        "assessment_score": ass_row["potential_score"] if ass_row else None,
        "confidence": ass_row["confidence"] if ass_row else None,
        "gaps_count": len(gaps),
        "gaps": gaps[:8],
    }


# --- Context Assembly for Brain 3 ---


def _retrieve_rd_older_exchanges(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    older_messages: list[dict[str, Any]],
    query: str,
    limit: int = 3,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> list[dict[str, Any]]:
    """Retrieve older R&D exchanges via embedding similarity or lexical fallback."""
    if not older_messages:
        return []

    embedder = _resolve_embed_fn(settings, embed_fn)
    query_vec = embedder(query)

    scored: list[tuple[float, dict[str, Any]]] = []
    for m in older_messages:
        text = f"{m.get('role', '')}: {m.get('content', '')}"
        score = 0.0
        if query_vec is not None:
            m_vec = embedder(text)
            if m_vec is not None and len(m_vec) == len(query_vec):
                dot = sum(a * b for a, b in zip(query_vec, m_vec))
                score = float(dot)
        else:
            # Lexical overlap fallback
            q_words = set(query.lower().split())
            m_words = set(text.lower().split())
            if q_words:
                score = len(q_words & m_words) / len(q_words)
        scored.append((score, m))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def build_rd_dynamic_turn_context(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    current_ask: str,
    gap_context: dict[str, Any] | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Assemble dynamic context: <invention_guardrails>, <gap_focus>, 8-turn verbatim tail + retrieved exchanges."""
    search_query = f"rd_engineer {current_ask}".strip()

    # 1. Guardrails from SQLite hybrid memory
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

    guardrails = guard_res.get("items", [])
    mechanisms = mech_res.get("items", [])
    retrieval_mode = guard_res.get("mode", "lexical_only")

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

    # 2. Gap Focus XML if provided
    gap_xml = ""
    if gap_context and isinstance(gap_context, dict):
        glines = ['<verdict_gap_focus>']
        glines.append(f"  Category: {gap_context.get('category', 'unknown')}")
        glines.append(f"  Problem target: {gap_context.get('title') or gap_context.get('chip_label', '')}")
        if gap_context.get("issue_summary"):
            glines.append(f"  Evaluated issue: {gap_context['issue_summary']}")
        if gap_context.get("auditor_note"):
            glines.append(f"  Skeptical auditor note: {gap_context['auditor_note']}")
        if gap_context.get("problem_statement"):
            glines.append(f"  Detail: {gap_context['problem_statement']}")
        elif gap_context.get("context_snippet"):
            glines.append(f"  Evidence: {gap_context['context_snippet']}")
        glines.append('</verdict_gap_focus>')
        gap_xml = "\n".join(glines)

    # 3. 8-turn verbatim tail (up to 8 messages) + retrieved older exchanges from rd_messages
    all_rd_msgs = list_rd_messages(conn, invention_id)
    chat_candidates = [m for m in all_rd_msgs if m["role"] in ("inventor", "ember")]
    verbatim_tail = chat_candidates[-8:] if len(chat_candidates) > 8 else chat_candidates
    older_pool = chat_candidates[:-8] if len(chat_candidates) > 8 else []

    older_hits = _retrieve_rd_older_exchanges(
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
        elines = ['<earlier_rd_discussion status="discussion_not_confirmed">']
        for om in older_hits:
            speaker = "Inventor" if om["role"] == "inventor" else "R&D Co-Engineer"
            elines.append(f"  - [{speaker}] {om['content']}")
        elines.append("</earlier_rd_discussion>")
        earlier_xml = "\n".join(elines)

    input_items: list[dict[str, Any]] = []
    dynamic_blocks = [b for b in (gap_xml, guardrails_xml, earlier_xml) if b]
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
        "guardrails_count": len(guardrails) + len(mechanisms),
        "verbatim_count": len(verbatim_tail),
        "older_retrieved_count": len(older_hits),
    }


# --- R&D Chat Turn Runner ---


def run_rd_chat_turn(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    message: str,
    gap_context: dict[str, Any] | None = None,
    reasoning_effort: str = "medium",
    settings: Settings,
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Execute one turn with Brain 3 (R&D Co-Engineer), web_search, and recall_invention."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("Message cannot be empty.")

    inv = conn.execute("SELECT id, name, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "R&D Co-Engineer Workshop requires live muse-ember-1.0."
        )

    # 1. Static cache-safe prefix: Identity Frame + DFM instructions
    front = build_front_instructions(conn, invention_id, step_instructions=RD_STEP_INSTRUCTIONS)

    # 2. Dynamic context: Guardrails, Gap Focus, 8-turn tail
    dynamic = build_rd_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=clean_msg,
        gap_context=gap_context,
        settings=settings,
        embed_fn=embed_fn,
    )

    # 3. Callbacks for recall and usage
    captured_recalls: list[dict[str, Any]] = []

    def _handle_recall(query: str, scope: str, meta: dict[str, Any]) -> dict[str, Any]:
        rec = execute_recall_invention(
            conn,
            invention_id=invention_id,
            query=query,
            scope=scope,
            settings=settings,
            embed_fn=embed_fn,
        )
        captured_recalls.append({**rec, **meta})
        return rec

    def _handle_usage(u: dict[str, Any]) -> dict[str, Any]:
        return record_usage_event(
            conn,
            invention_id=u.get("invention_id"),
            step_kind="rd_engineer_chat",
            model=u["model"],
            response_id=u.get("response_id"),
            input_tokens=u.get("input_tokens"),
            cached_tokens=u.get("cached_tokens"),
            output_tokens=u.get("output_tokens"),
            reasoning_tokens=u.get("reasoning_tokens"),
            failed=bool(u.get("failed", False)),
        )

    # Web search tool configuration
    web_search_tool = {"type": "web_search", "search_context_size": "medium"}

    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="rd_engineer_chat",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=_handle_recall,
        on_usage=_handle_usage,
        extra_tools=[web_search_tool],
        json_schema_name="rd_turn_reply",
        json_schema=RD_TURN_SCHEMA,
        reasoning_effort=reasoning_effort or "medium",
        max_output_tokens=4096,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured")
    if isinstance(structured, dict):
        raw_lock = structured.get("concept_lock")
        concept_lock = {
            "governing_distinction": str(raw_lock.get("governing_distinction") or "").strip() if isinstance(raw_lock, dict) else "",
            "neighbor_resisted": str(raw_lock["neighbor_resisted"]).strip() if isinstance(raw_lock, dict) and raw_lock.get("neighbor_resisted") else None,
            "unverified_assumptions": [
                str(a).strip()
                for a in (raw_lock.get("unverified_assumptions") or [])
                if isinstance(raw_lock, dict) and str(a).strip()
            ],
        }
        reply_text = str(structured.get("reply") or "").strip() or ember_res.get("output_text") or ""
        raw_options = structured.get("options") if isinstance(structured.get("options"), list) else []
    else:
        concept_lock = {
            "governing_distinction": "",
            "neighbor_resisted": None,
            "unverified_assumptions": [],
        }
        reply_text = str(ember_res.get("output_text") or "").strip()
        raw_options = []

    if not reply_text:
        reply_text = "(The R&D Co-Engineer completed the analysis.)"

    # Clean options
    clean_options: list[dict[str, Any]] = []
    for opt in raw_options[:3]:
        if not isinstance(opt, dict):
            continue
        clean_options.append(
            {
                "option_id": str(opt.get("option_id") or new_id("opt")),
                "title": str(opt.get("title") or "Engineering Option").strip(),
                "summary": str(opt.get("summary") or "").strip(),
                "materials": str(opt.get("materials") or "").strip(),
                "dimensions": str(opt.get("dimensions") or "").strip(),
                "dfm_process": str(opt.get("dfm_process") or "").strip(),
                "unit_cost_estimate": str(opt.get("unit_cost_estimate") or "").strip(),
                "market_wedge": str(opt.get("market_wedge") or "").strip(),
                "patent_avoidance": str(opt.get("patent_avoidance") or "").strip(),
                "target_spec_block": str(opt.get("target_spec_block") or "key_constraints").strip(),
                "proposal_text": str(opt.get("proposal_text") or "").strip(),
                "proposal_reason": str(opt.get("proposal_reason") or "").strip(),
            }
        )

    # Persist user message
    user_msg = append_rd_message(
        conn,
        invention_id=invention_id,
        role="inventor",
        content=clean_msg,
        metadata={"gap_context": gap_context} if gap_context else {},
        commit=False,
    )

    # Persist recall pause messages
    for rec in captured_recalls:
        append_rd_message(
            conn,
            invention_id=invention_id,
            role="recall",
            content=rec.get("display_summary") or f"Recalled {rec.get('scope')}: {rec.get('query')}",
            metadata={
                "query": rec.get("query"),
                "scope": rec.get("scope"),
                "is_miss": rec.get("is_miss", False),
                "hit_count": rec.get("hit_count", 0),
            },
            commit=False,
        )

    # Persist assistant message with options
    ember_msg = append_rd_message(
        conn,
        invention_id=invention_id,
        role="ember",
        content=reply_text,
        options=clean_options,
        metadata={
            "concept_lock": concept_lock,
            "web_search_calls": int(ember_res.get("web_search_calls") or 0),
            "usage": ember_res.get("usage"),
        },
        commit=True,
    )

    return {
        "turn": {
            "id": ember_msg["id"],
            "reply": reply_text,
            "concept_lock": concept_lock,
            "options": clean_options,
            "recalls": captured_recalls,
            "web_search_calls": int(ember_res.get("web_search_calls") or 0),
            "usage": ember_res.get("usage"),
        },
        "rd_messages": list_rd_messages(conn, invention_id),
        "usage": usage_summary(conn, settings, limit=50),
    }


# --- Option Adoption Bridge ---


def adopt_rd_option_to_spec(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    option_id: str,
    message_id: str | None = None,
    custom_text: str | None = None,
    custom_reason: str | None = None,
    target_block: str | None = None,
    settings: Settings | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Confirm an engineering option from Brain 3 directly into the Live Spec & Memory and resolve the message's options."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    # Locate the option in rd_messages
    found_option: dict[str, Any] | None = None
    target_row: sqlite3.Row | None = None
    target_opts: list[dict[str, Any]] = []
    query = "SELECT id, options_json, metadata_json FROM rd_messages WHERE invention_id = ? AND role = 'ember'"
    params: list[Any] = [invention_id]
    if message_id:
        query += " AND id = ?"
        params.append(message_id)
    query += " ORDER BY created_at DESC"

    rows = conn.execute(query, tuple(params)).fetchall()
    for r in rows:
        try:
            opts = json.loads(r["options_json"] or "[]")
        except Exception:
            opts = []
        for opt in opts:
            if isinstance(opt, dict) and str(opt.get("option_id")) == str(option_id):
                found_option = opt
                target_row = r
                target_opts = opts
                break
        if found_option:
            break

    if not found_option or target_row is None:
        raise KeyError(f"Option '{option_id}' not found in R&D messages for this invention.")

    block = target_block or found_option.get("target_spec_block") or "key_constraints"
    if block not in ("concept_mechanism", "key_constraints", "rejected_paths", "how_it_differs"):
        block = "key_constraints"

    final_text = (custom_text or found_option.get("proposal_text") or found_option.get("summary") or "").strip()
    if not final_text:
        raise ValueError("Proposal text cannot be empty.")

    final_reason = (
        custom_reason
        or found_option.get("proposal_reason")
        or f"Adopted from R&D Co-Engineer ({found_option.get('title', 'Option')})"
    ).strip()

    confirmed_entry = confirm_rd_spec_entry(
        conn,
        invention_id=invention_id,
        block=block,
        text=final_text,
        reason=final_reason,
        commit=False,
        settings=settings,
        embed_fn=embed_fn,
    )

    # Mark this message's option group resolved so unselected options do not persist in chat
    now = utc_now_iso()
    for opt in target_opts:
        if isinstance(opt, dict):
            opt["status"] = "adopted" if str(opt.get("option_id")) == str(option_id) else "dismissed"

    try:
        target_meta = json.loads(target_row["metadata_json"] or "{}")
    except Exception:
        target_meta = {}
    if not isinstance(target_meta, dict):
        target_meta = {}

    target_meta["option_resolution"] = {
        "status": "adopted",
        "option_id": str(option_id),
        "title": str(found_option.get("title") or "Selected Option"),
        "spec_entry_id": confirmed_entry["id"],
        "block": confirmed_entry["block"],
        "text": confirmed_entry["text"],
        "reason": confirmed_entry["reason"],
        "spec_version": confirmed_entry["spec_version"],
        "resolved_at": now,
    }

    conn.execute(
        "UPDATE rd_messages SET options_json = ?, metadata_json = ? WHERE id = ? AND invention_id = ?",
        (json.dumps(target_opts), json.dumps(target_meta), target_row["id"], invention_id),
    )
    conn.commit()

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None

    return {
        "status": "confirmed",
        "spec_entry": confirmed_entry,
        "option_id": option_id,
        "message_id": target_row["id"],
        "rd_messages": list_rd_messages(conn, invention_id),
        "rd_triage": get_invention_rd_triage(conn, invention_id),
        "invention": detail,
    }


def dismiss_rd_message_options(
    conn: sqlite3.Connection,
    *,
    invention_id: str,
    message_id: str,
) -> dict[str, Any]:
    """Dismiss all proposed options on an R&D message so they no longer persist as open cards."""
    row = conn.execute(
        "SELECT id, options_json, metadata_json FROM rd_messages WHERE id = ? AND invention_id = ? AND role = 'ember'",
        (message_id, invention_id),
    ).fetchone()
    if not row:
        raise KeyError("R&D message not found.")

    try:
        opts = json.loads(row["options_json"] or "[]")
    except Exception:
        opts = []
    for opt in opts:
        if isinstance(opt, dict):
            opt["status"] = "dismissed"

    try:
        meta = json.loads(row["metadata_json"] or "{}")
    except Exception:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}

    meta["option_resolution"] = {
        "status": "dismissed",
        "resolved_at": utc_now_iso(),
    }

    conn.execute(
        "UPDATE rd_messages SET options_json = ?, metadata_json = ? WHERE id = ? AND invention_id = ?",
        (json.dumps(opts), json.dumps(meta), message_id, invention_id),
    )
    conn.commit()

    return {
        "status": "dismissed",
        "message_id": message_id,
        "rd_messages": list_rd_messages(conn, invention_id),
    }
