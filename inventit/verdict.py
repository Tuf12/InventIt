"""Guided 5-step Viability Verdict pipeline and two-pass Challenged Potential Score (Phase 4)."""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from inventit.adapters.ember import (
    EmberKeyMissingError,
    TransportFn,
    run_ember_with_recall,
)
from inventit.adapters.patent import (
    PatentKeyMissingError,
    PatentLimitReachedError,
    PatentSearchError,
    _check_search_budget,
    execute_adaptive_patent_sweep,
    execute_guarded_patent_search,
)
from inventit.chat import _aggregate_turn_usage
from inventit.config import Settings
from inventit.memory import (
    RECALL_INVENTION_TOOL,
    EmbedFn,
    build_dynamic_turn_context,
    build_front_instructions,
    execute_recall_invention,
)
from inventit.store import (
    CRITERIA_SPECS,
    calculate_viability_score,
    get_cached_patent_cards,
    get_dismissed_product_urls,
    get_invention_detail,
    normalize_comparable_url,
    patent_usage_summary,
    record_usage_event,
    record_verdict_distinction_guards,
    save_assessment,
    save_verified_product_cards,
    update_patent_comparison_analyses,
    upsert_verdict_report,
    usage_summary,
)

PIPELINE_STEPS = (
    "patents",
    "market_bloat",
    "ease_and_troubles",
    "who_needs_it",
    "score",
)

PatentSearchFn = Callable[..., dict[str, Any]]
UrlProbeFn = Callable[[str], bool]

_QUERY_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_QUERY_FILLER_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "without",
        "when",
        "where",
        "which",
        "while",
        "whose",
        "using",
        "uses",
        "used",
        "make",
        "makes",
        "made",
        "allow",
        "allows",
        "allowing",
        "prevent",
        "prevents",
        "preventing",
        "keep",
        "keeps",
        "solve",
        "solves",
        "solving",
        "problem",
        "idea",
        "invention",
        "novel",
        "new",
        "better",
        "faster",
        "easier",
        "cheaper",
        "instead",
        "rather",
        "than",
        "unlike",
        "not",
        "only",
        "solely",
        "automatically",
        "manual",
        "manually",
        "user",
        "users",
        "person",
        "people",
        "their",
        "they",
        "them",
        "have",
        "has",
        "had",
        "can",
        "will",
        "would",
        "could",
        "should",
        "must",
        "need",
        "needs",
        "during",
        "after",
        "before",
        "over",
        "under",
        "between",
        "through",
        "across",
        "about",
        "more",
        "less",
        "most",
        "very",
        "just",
        "such",
        "each",
        "every",
        "other",
        "another",
        "are",
        "was",
        "were",
        "been",
        "being",
        "fits",
        "fit",
        "grips",
        "back",
        "butt",
        "small",
        "large",
        "ideal",
        "concept",
        "sites",
        "site",
        "holds",
        "hold",
    }
)


# --- Shared Schema Fragment ---

_CONCEPT_LOCK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "governing_distinction": {
            "type": "string",
            "description": "One sentence naming the confirmed property of THIS invention that governed this step.",
        },
        "neighbor_resisted": {
            "anyOf": [{"type": "string"}, {"type": "null"}],
            "description": "Familiar product or patent archetype resisted on this step, or null.",
        },
        "unverified_assumptions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Open engineering, cost, or user assumptions touched on this step that are NOT yet Confirmed in the Spec.",
        },
    },
    "required": [
        "governing_distinction",
        "neighbor_resisted",
        "unverified_assumptions",
    ],
    "additionalProperties": False,
}

_DISTINCTION_GUARD_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "attractor": {
            "type": "string",
            "description": "Specific prior-art patent or neighbor product archetype.",
        },
        "fork": {
            "type": "string",
            "description": "Exact mechanical or functional fork where THIS invention diverges.",
        },
        "never_assume": {
            "type": "string",
            "description": "Parts, power sources, or buyer properties of the attractor that do NOT apply here.",
        },
    },
    "required": ["attractor", "fork", "never_assume"],
    "additionalProperties": False,
}


# --- Step 1: Patent Closeness ---

PATENT_QUERY_PLAN_INSTRUCTIONS = """TASK: GOOGLE PATENTS MULTI-ANGLE PRIOR-ART QUERY PLANNER
Generate 4 distinct, concise Google Patents keyword queries ordered from specific to broad so we do NOT miss a blocking patent hidden behind formal patent-examiner vocabulary.
- Read <invention_identity> and <invention_guardrails>.
- Plain space-separated technical keywords ONLY (3 to 6 words per query; 2 to 4 words for `broad_fallback_query`).
- NO boolean operators (`OR`, `AND`, `NOT`), NO parentheses, NO conversational filler ("small", "ideal", "butt", "back", "concept", "allows").
- Make the 4 angles genuinely distinct:
  1. `specific_mechanism_query`: Direct everyday + engineering mechanism and target object (e.g. "pencil end cap scraper attachment").
  2. `patent_terminology_query`: Formal patent-examiner / CPC synonyms replacing colloquial words (e.g. "writing implement ferrule blade tool" or "HVAC floor register temporary debris cover").
  3. `functional_assembly_query`: Structural coupling + mechanical action solving the core job (e.g. "slip-on elastomer sleeve scraping tool").
  4. `broad_fallback_query`: Short 2-4 word broad prior-art anchor guaranteed to return hits if narrower queries return zero (e.g. "writing utensil scraper" or "floor register cover").
- Also list 6 to 10 lowercase single-word `core_relevance_terms` (stems/nouns across both everyday and patent-ese phrasing) used to rank candidate patent abstracts."""

PATENT_QUERY_PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "specific_mechanism_query": {"type": "string"},
        "patent_terminology_query": {"type": "string"},
        "functional_assembly_query": {"type": "string"},
        "broad_fallback_query": {"type": "string"},
        "core_relevance_terms": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "specific_mechanism_query",
        "patent_terminology_query",
        "functional_assembly_query",
        "broad_fallback_query",
        "core_relevance_terms",
    ],
    "additionalProperties": False,
}

PATENT_STEP_INSTRUCTIONS = """TASK: VIABILITY VERDICT STEP 1 — PATENT CLOSENESS (GOOGLE PATENTS)
Compare the supplied published patent records in <patent_records> against THIS invention's Confirmed Spec (<invention_identity>) and <invention_guardrails>.
- Use ONLY the supplied Google Patents records. Never invent patent numbers from memory.
- For every patent record:
  * Cite its exact `publication_number`.
  * Rate `closeness` (`"close"`, `"neighbor"`, `"distant"`, or `"unknown"` if the snippet/abstract lacks usable technical detail).
  * State `shared_function` (what job both address) and `mechanical_fork` (the exact physical, kinematic, or structural fork where THIS invention parts from that patent—or state clearly if the abstract has insufficient detail).
- Never rename a patent's familiar mechanism into this invention. If uncertain about a mechanism detail of this invention, call `recall_invention` before concluding.
- Distill 1 to 3 `distinction_guards` capturing the sharpest mechanical forks against the closest patents."""

PATENT_CLOSENESS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "overall_closeness": {
            "type": "string",
            "enum": ["clear_separation", "moderate_overlap", "high_overlap", "unknown"],
        },
        "summary_prose": {
            "type": "string",
            "description": "Clear, candid 1-2 paragraph engineering readout naming exact publication numbers, how close prior art gets, and what mechanical fork separates this invention.",
        },
        "patent_comparisons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "publication_number": {"type": "string"},
                    "closeness": {
                        "type": "string",
                        "enum": ["close", "neighbor", "distant", "unknown"],
                    },
                    "shared_function": {"type": "string"},
                    "mechanical_fork": {"type": "string"},
                },
                "required": [
                    "publication_number",
                    "closeness",
                    "shared_function",
                    "mechanical_fork",
                ],
                "additionalProperties": False,
            },
        },
        "distinction_guards": {
            "type": "array",
            "items": _DISTINCTION_GUARD_ITEM_SCHEMA,
        },
    },
    "required": [
        "concept_lock",
        "overall_closeness",
        "summary_prose",
        "patent_comparisons",
        "distinction_guards",
    ],
    "additionalProperties": False,
}


# --- Step 2: Real Need vs. Market Bloat ---

MARKET_BLOAT_STEP_INSTRUCTIONS = """TASK: VIABILITY VERDICT STEP 2 — REAL NEED VS. MARKET BLOAT (EXISTING PRODUCTS)
Answer the inventor's blunt commercial question: Are we solving a meaningful problem in a better way, or adding market bloat where a cheap existing product already does 95% of the job?
- MUST RUN `web_search` to find real existing products, tools, or workarounds solving the same functional job (plus evaluate any <inventor_supplied_urls>).
- STRICT VERIFIED URL RULE: Every entry in `candidates` MUST carry the exact `https://...` URL returned by `web_search` or supplied in <inventor_supplied_urls>. Never guess or reconstruct a URL from memory—unsourced candidates are discarded by the server. If search results are thin or lack pricing/review numbers, mark `price_signal` or `review_signal` as `"unknown"` rather than guessing.
- Separate:
  1. `functional_overlap_analysis`: Which existing products genuinely solve the same job vs. superficial lookalikes, and where THIS confirmed mechanism differs.
  2. `bloat_vs_need_verdict`: Candid commercial verdict weighing functional overlap against real asking prices and review/feedback signals—plainly call out market-bloat risk when a low-cost product already solves almost the whole pain point, or name the meaningful gap this mechanism fixes."""

MARKET_BLOAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "verdict_tag": {
            "type": "string",
            "enum": ["meaningful_need", "mixed_gap", "bloat_risk", "unknown_thin_data"],
        },
        "headline_takeaway": {
            "type": "string",
            "description": "One blunt sentence stating whether this fills a real gap or risks market bloat.",
        },
        "functional_overlap_analysis": {
            "type": "string",
            "description": "Readable prose separating genuine functional competitors from superficial lookalikes.",
        },
        "bloat_vs_need_verdict": {
            "type": "string",
            "description": "Candid prose weighing overlap against asking prices and review signals.",
        },
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "url": {"type": "string"},
                    "overlap_kind": {
                        "type": "string",
                        "enum": [
                            "direct_functional_overlap",
                            "partial_workaround",
                            "superficial_lookalike",
                        ],
                    },
                    "price_signal": {
                        "type": "string",
                        "description": "Observed price or range from search snippet (e.g. '$24-$35'), or 'unknown'.",
                    },
                    "review_signal": {
                        "type": "string",
                        "description": "Observed review/feedback signal from search snippet, or 'unknown'.",
                    },
                    "shared_function": {"type": "string"},
                    "how_invention_differs": {"type": "string"},
                },
                "required": [
                    "title",
                    "url",
                    "overlap_kind",
                    "price_signal",
                    "review_signal",
                    "shared_function",
                    "how_invention_differs",
                ],
                "additionalProperties": False,
            },
        },
        "distinction_guards": {
            "type": "array",
            "items": _DISTINCTION_GUARD_ITEM_SCHEMA,
        },
    },
    "required": [
        "concept_lock",
        "verdict_tag",
        "headline_takeaway",
        "functional_overlap_analysis",
        "bloat_vs_need_verdict",
        "candidates",
        "distinction_guards",
    ],
    "additionalProperties": False,
}


# --- Idea-Stage Calibration Contract (Shared across Verdict & Scoring Steps) ---

IDEA_STAGE_CALIBRATION_CONTRACT = """IDEA-STAGE VIABILITY CALIBRATION CONTRACT:
InventIt evaluates EARLY-STAGE INVENTION IDEAS to answer one core question: "Is this product concept inherently worth bringing to market if executed?"
At this stage, the inventor has an idea (plus any mechanism, DFM, BOM, or target-wedge details locked into <invention_identity>, such as options adopted from the R&D Co-Engineer).
1. NEVER PENALIZE MISSING DOWNSTREAM EXECUTION TRACTION:
   - Nobody at the idea stage has buyers lined up, named pilot customers, signed LOIs, formal vendor/factory RFQ quotes, or completed physical lab/wear/shrinkage test reports.
   - NEVER lower any criterion score—and NEVER set `biggest_risk`—merely because buyers/pilots are not yet signed, vendor quotes are not yet obtained, or a physical prototype has not yet been built and tested.
2. GRADE INTRINSIC PRODUCT, PHYSICS & MARKET PLAUSIBILITY ON PAPER:
   - `problem_need` & `market_potential`: Grade how real, painful, and frequent the problem is for its natural target demographic and whether real money is spent in this category—even if the inventor has not yet locked a named customer or pilot. Credit a sharp beachhead buyer wedge when confirmed in <invention_identity>.
   - `economic_viability`: Grade BOM/manufacturing cost plausibility vs. competitor retail price anchors (can a product of this part count, material, and DFM process plausibly be made and sold with healthy margin?). Credit grounded DFM/BOM/price math in <invention_identity> without demanding a third-party factory quote.
   - `feasibility`: Grade whether established physics, materials, and standard manufacturing processes can reliably produce this mechanism without fatal traps. Normal shop-floor dial-in tasks (mold shrinkage compensation, final seal durometer tuning, cycle-life bench testing) are routine R&D steps, NOT heavy feasibility penalties.
   - `patentability`: Grade strictly from the supplied Google Patents sample (`0` to `10`). When all checked Google Patents records are distant with a clear mechanical fork, score `patentability` high (`7.5`–`9.0`) on the sampled evidence—NEVER null or slash `patentability` just because a sampled Google Patents sweep is not an exhaustive legal FTO search. Leave `patentability` `null` ONLY when zero patent records were evaluated.
   - `development_readiness` (Spec & engineering clarity): Grade (`0` to `10`) strictly on how clearly the mechanism, materials, dimensions, DFM path, and target wedge are defined ON PAPER in <invention_identity> and walkthroughs to start building a prototype—NEVER require an already-built physical prototype or physical test data to score `7`–`10`.
3. KEEP GENUINE CONCEPT DEALBREAKERS STRICT:
   - Still score strictly low when the idea itself has an intrinsic flaw: e.g., a cheap existing product already solves 90%+ of the exact pain (`differentiation`, `practical_advantage`), a published patent closely anticipates the mechanism (`patentability`), physics/safety/regulatory walls make the design unworkable (`feasibility`), or intrinsic BOM complexity fundamentally exceeds what buyers pay for the job (`economic_viability`)."""


# --- Step 3: Ease of Bringing to Market & Likely Troubles ---

EASE_TROUBLES_STEP_INSTRUCTIONS = f"""TASK: VIABILITY VERDICT STEP 3 — EASE OF BRINGING TO MARKET & LIKELY TROUBLES
Evaluate the ACTUAL mechanism confirmed in <invention_identity> and <walkthrough_and_memory_anchors>—never substitute a neighbor product's simple shell.
- Invoke `recall_invention` if any part geometry, seal, actuator, material constraint, or rejected branch needs verification.
- Cover three concrete areas from an IDEA-STAGE perspective:
  1. `build_and_manufacturing`: How easy or hard THIS specific mechanism is to prototype and manufacture (part count, standard resins/alloys, custom tooling vs. off-the-shelf components, sealing, assembly). Credit concrete materials, tolerances, and DFM choices confirmed in <invention_identity>.
  2. `realistic_paths_to_market`: Which commercialization routes fit the concept best (e.g. low-cavity MUD injection batch, small CNC/3D-printed direct batch, B2B trade pack, kit, shop partner, or licensing to an existing brand) and why.
  3. `likely_troubles`: Concrete physics/wear bottlenecks, intrinsic BOM-vs-price squeezes, regulatory/safety gates, and open paper-design questions from <open_assumptions> that can be dialed in with the R&D Co-Engineer or tested on a cheap first bench build. Do NOT frame "lack of existing factory quotes or signed buyers" as a flaw of the invention.

{IDEA_STAGE_CALIBRATION_CONTRACT}"""

EASE_AND_TROUBLES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "difficulty_level": {
            "type": "string",
            "enum": ["low", "moderate", "high", "extreme", "unknown"],
        },
        "build_and_manufacturing": {
            "type": "string",
            "description": "Candid engineering assessment of prototyping and manufacturing THIS confirmed mechanism.",
        },
        "realistic_paths_to_market": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "route": {"type": "string"},
                    "fit_verdict": {
                        "type": "string",
                        "enum": ["strong_fit", "viable_with_caveats", "poor_fit"],
                    },
                    "rationale": {"type": "string"},
                },
                "required": ["route", "fit_verdict", "rationale"],
                "additionalProperties": False,
            },
        },
        "likely_troubles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": [
                            "mechanics_physics",
                            "manufacturing_cost",
                            "adoption_workflow",
                            "regulatory_safety",
                            "open_unknown",
                        ],
                    },
                    "title": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "required": ["category", "title", "detail"],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "concept_lock",
        "difficulty_level",
        "build_and_manufacturing",
        "realistic_paths_to_market",
        "likely_troubles",
    ],
    "additionalProperties": False,
}


# --- Step 4: Who Actually Needs It & Demand Reality ---

WHO_NEEDS_IT_STEP_INSTRUCTIONS = f"""TASK: VIABILITY VERDICT STEP 4 — WHO ACTUALLY NEEDS IT & DEMAND REALITY
Identify who truly needs THIS invention without swapping in the mass-market buyer of a superficial lookalike gadget when the mechanism does not fit them.
- Honor all user, environment, and workflow constraints in <invention_identity> and <invention_guardrails>. If the inventor has not yet specified a narrow buyer persona in the Spec, identify the strongest natural beachhead demographic/trade that suffers this exact pain rather than penalizing the idea for lacking a pre-locked buyer or signed pilot.
- Cover:
  1. `target_buyer_reality`: Who experiences this exact pain acutely, what beachhead segment is most compelling, and how the realistic path-to-market (direct small batch, B2B trade pack, shop partner, or licensing) shapes that first buyer.
  2. `adoption_friction`: Concrete workflow or habit reasons that buyer might hesitate to switch from their current workaround (and what product traits overcome that friction). Never treat "inventor hasn't signed a pilot customer yet" as market weakness.
  3. `directional_demand_signal`: Read verified competitor prices and review activity strictly as a directional signal that people spend money solving this problem—NEVER present review counts as a headcount census, and label thin product evidence honestly as a thin signal.

{IDEA_STAGE_CALIBRATION_CONTRACT}"""

WHO_NEEDS_IT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "demand_signal_strength": {
            "type": "string",
            "enum": ["strong_directional", "moderate_directional", "thin_or_unknown"],
        },
        "target_buyer_reality": {"type": "string"},
        "adoption_friction": {"type": "string"},
        "directional_demand_signal": {"type": "string"},
    },
    "required": [
        "concept_lock",
        "demand_signal_strength",
        "target_buyer_reality",
        "adoption_friction",
        "directional_demand_signal",
    ],
    "additionalProperties": False,
}


# --- Step 5: Two-Pass Challenged Viability Score ---

_CRITERION_RUBRIC_HINTS: dict[str, str] = {
    "problem_need": "0-10: How real, acute, frequent, and costly the underlying problem is for its natural user segment (never dock because no buyer/pilot is signed yet).",
    "differentiation": "0-10: How meaningfully distinct the mechanism/solution is vs. verified existing products and workarounds (low if cheap existing products already do 90%+ of the job).",
    "patentability": "0-10 or null: Mechanistic separation across the evaluated Google Patents sample (7.5-9.0 if all checked records are distant with clear mechanical forks; null ONLY if zero patent records were evaluated—never null or dock merely because a sampled Google Patents sweep is not a full legal FTO search).",
    "feasibility": "0-10: Whether physics, materials, and standard manufacturing processes can reliably build this mechanism without fatal traps (routine mold-shrinkage or bench tuning is normal, not a heavy penalty).",
    "market_potential": "0-10 or null: Directional demand, addressable user base, and willingness-to-pay in this problem space (credit a clear beachhead wedge; never dock for lacking signed buyers/LOIs).",
    "economic_viability": "0-10 or null: Plausibility of BOM + manufacturing unit cost vs. realistic selling price and competitor price anchors (credit grounded DFM/cost specs in <invention_identity>; never demand formal vendor RFQ quotes).",
    "practical_advantage": "0-10 or null: Whether this gives users a clear workflow, cost, safety, durability, or speed advantage over what they use today.",
    "development_readiness": "0-10 (Spec & engineering clarity): How clearly the mechanism, materials, key dimensions, DFM path, and target wedge are locked in ON PAPER to start prototyping (solvable via Live Spec / R&D Co-Engineer; NEVER require an already-built physical prototype or lab test data).",
}


def _build_criteria_schema(*, include_challenge_note: bool) -> dict[str, Any]:
    props: dict[str, Any] = {}
    req: list[str] = []

    for key, label, _weight in CRITERIA_SPECS:
        rubric_desc = _CRITERION_RUBRIC_HINTS.get(
            key,
            "Score from 0 to 10 based strictly on gathered evidence, or null if unsupported/unknown.",
        )
        item_props: dict[str, Any] = {
            "score": {
                "anyOf": [{"type": "number"}, {"type": "null"}],
                "description": f"{label} — {rubric_desc}",
            },
            "rationale": {
                "type": "string",
                "description": "Concise evidence-cited reason for this score (or why it remains unscored).",
            },
        }
        item_req = ["score", "rationale"]
        if include_challenge_note:
            item_props["challenge_note"] = {
                "type": "string",
                "description": "What the Challenge Pass verified, lowered, raised (e.g. removing unfair late-stage traction penalties), or cleared on this criterion.",
            }
            item_req.append("challenge_note")

        props[key] = {
            "type": "object",
            "properties": item_props,
            "required": item_req,
            "additionalProperties": False,
        }
        req.append(key)

    return {
        "type": "object",
        "properties": props,
        "required": req,
        "additionalProperties": False,
    }


SCORE_PASS1_INSTRUCTIONS = f"""TASK: VIABILITY VERDICT STEP 5 (PASS 1) — EVIDENCE-WEIGHTED IDEA-STAGE CRITERION SCORING
Score each of the 8 viability criteria from `0` to `10` strictly from <invention_identity>, <invention_guardrails>, and <gathered_verdict_evidence>.
- DO NOT invent a total score—Python calculates the weighted total and confidence.
- UNSUPPORTED CRITERIA MUST STAY `null`: Never put a middling `5` to fill a missing pipeline step. If Google Patents records were not evaluated (`0` records), `patentability.score` MUST be `null`. If market/product checks have not run, external market criteria MUST be `null`.
- Weight commercial reality honestly: if a cheap existing product already solves 90%+ of the pain, `differentiation` and `practical_advantage` must be low even if `feasibility` is high. Conversely, when a concept solves a real gap with simple physics, clean patent separation, and plausible BOM economics, reward it with strong scores (`7`–`9`)!
- Honor every active `drift_correction` (including inventor criterion disputes) and `rejection` guardrail.

{IDEA_STAGE_CALIBRATION_CONTRACT}"""

SCORE_PASS1_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "draft_verdict_label": {
            "type": "string",
            "enum": ["Worth pursuing", "Proceed with caution", "Needs a rethink"],
        },
        "draft_strongest_attribute": {"type": "string"},
        "draft_biggest_risk": {"type": "string"},
        "draft_critical_unknown": {"type": "string"},
        "draft_next_action": {"type": "string"},
        "criteria": _build_criteria_schema(include_challenge_note=False),
    },
    "required": [
        "concept_lock",
        "draft_verdict_label",
        "draft_strongest_attribute",
        "draft_biggest_risk",
        "draft_critical_unknown",
        "draft_next_action",
        "criteria",
    ],
    "additionalProperties": False,
}

SCORE_CHALLENGE_INSTRUCTIONS = f"""TASK: VIABILITY VERDICT STEP 5 (PASS 2) — CALIBRATED SKEPTICAL CHALLENGE PASS
You are auditing Pass 1's criterion scores against <challenge_audit_packet> (`drift_correction` records, inventor criterion disputes, `rejection` boundaries, and `unverified_assumptions`).
Check every criterion for five failure modes (both over-optimism AND unfair late-stage gatekeeping):
1. Optimism bias on real dealbreakers: Did Pass 1 give generous Differentiation, Practical Advantage, or Economic Viability despite a cheap existing product solving 90%+ of the pain, severe physics/regulatory walls, or upside-down BOM unit economics?
2. Neighbor substitution: Did Pass 1 grade a familiar lookalike's simple shell or mismatched buyer instead of THIS invention's confirmed mechanism and workflow?
3. Ignored disputes or guardrails: Did Pass 1 overlook an inventor `drift_correction` / `rating_dispute` or re-assume a `rejection` branch?
4. Guessed missing pipeline steps: Did Pass 1 invent a numeric score where a pipeline step never ran (e.g., `patentability` with 0 patent records)? Note: If Google Patents DID evaluate records, keep `patentability` numeric—NEVER null or slash it merely because a sampled Google Patents sweep is not a full legal FTO search!
5. Unfair late-stage traction penalties (RAISE WHEN FOUND): Did Pass 1 dock `market_potential`, `problem_need`, `economic_viability`, `feasibility`, or `development_readiness` (Spec & engineering clarity) because the inventor lacks signed buyers/pilots, formal vendor RFQ quotes, or a physical prototype/test report? If so, RAISE those scores to reflect intrinsic idea-stage viability and paper-spec clarity!

Adjust or confirm each criterion (`0` to `10` or `null`), explain what you challenged or corrected in `challenge_note`, and state the candid `verdict_label` (`"Worth pursuing"`, `"Proceed with caution"`, or `"Needs a rethink"`), `pursuit_summary`, `strongest_attribute`, `biggest_risk` (must be an intrinsic product/market/physics/patent risk, NEVER "no signed buyer or vendor quote yet"), `critical_unknown`, and one concrete `next_action` (e.g. dialing in a specific gap in R&D Co-Engineer or running a cheap $50 validation check—never generic "do more research").

{IDEA_STAGE_CALIBRATION_CONTRACT}"""

SCORE_CHALLENGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": _CONCEPT_LOCK_SCHEMA,
        "audit_summary": {
            "type": "string",
            "description": "1-2 sentences stating what this Challenge Pass adjusted or confirmed in Pass 1.",
        },
        "verdict_label": {
            "type": "string",
            "enum": ["Worth pursuing", "Proceed with caution", "Needs a rethink"],
        },
        "pursuit_summary": {
            "type": "string",
            "description": "2-3 sentences of candid overall pursuit guidance grounded in the challenged findings.",
        },
        "strongest_attribute": {"type": "string"},
        "biggest_risk": {"type": "string"},
        "critical_unknown": {"type": "string"},
        "next_action": {"type": "string"},
        "criteria": _build_criteria_schema(include_challenge_note=True),
    },
    "required": [
        "concept_lock",
        "audit_summary",
        "verdict_label",
        "pursuit_summary",
        "strongest_attribute",
        "biggest_risk",
        "critical_unknown",
        "next_action",
        "criteria",
    ],
    "additionalProperties": False,
}


# --- Helpers ---


def _normalize_concept_lock(raw_lock: Any) -> dict[str, Any]:
    if not isinstance(raw_lock, dict):
        return {
            "governing_distinction": "",
            "neighbor_resisted": None,
            "unverified_assumptions": [],
        }
    return {
        "governing_distinction": str(raw_lock.get("governing_distinction") or "").strip(),
        "neighbor_resisted": (
            str(raw_lock["neighbor_resisted"]).strip()
            if isinstance(raw_lock.get("neighbor_resisted"), str)
            and raw_lock["neighbor_resisted"].strip()
            else None
        ),
        "unverified_assumptions": [
            str(a).strip()
            for a in (raw_lock.get("unverified_assumptions") or [])
            if str(a).strip()
        ],
    }


def _make_ember_callbacks(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    embed_fn: EmbedFn | None,
) -> tuple[list[dict[str, Any]], Callable[[str, str, dict[str, Any]], dict[str, Any]], Callable[[dict[str, Any]], dict[str, Any]]]:
    captured_recalls: list[dict[str, Any]] = []

    def _on_recall(query: str, scope: str, meta: dict[str, Any]) -> dict[str, Any]:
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

    def _on_usage(u: dict[str, Any]) -> dict[str, Any]:
        return record_usage_event(
            conn,
            invention_id=u.get("invention_id"),
            step_kind=u["step_kind"],
            model=u["model"],
            response_id=u.get("response_id"),
            input_tokens=u.get("input_tokens"),
            cached_tokens=u.get("cached_tokens"),
            output_tokens=u.get("output_tokens"),
            reasoning_tokens=u.get("reasoning_tokens"),
            failed=bool(u.get("failed", False)),
        )

    return captured_recalls, _on_recall, _on_usage


def build_patent_search_query(conn: sqlite3.Connection, invention_id: str) -> str:
    """Build a focused technical Google Patents query from Confirmed Spec + active distinctions."""
    inv = conn.execute("SELECT name, starter_sentence FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    spec_rows = conn.execute(
        """
        SELECT block, text
        FROM spec_entries
        WHERE invention_id = ?
          AND status = 'confirmed'
          AND block IN ('concept_mechanism', 'how_it_differs', 'key_constraints')
        ORDER BY CASE block WHEN 'concept_mechanism' THEN 0 WHEN 'how_it_differs' THEN 1 ELSE 2 END, created_at ASC
        """,
        (invention_id,),
    ).fetchall()

    source_chunks = [str(inv["name"] or "")]
    for r in spec_rows[:4]:
        source_chunks.append(str(r["text"] or ""))
    if len(source_chunks) == 1:
        source_chunks.append(str(inv["starter_sentence"] or ""))

    keywords: list[str] = []
    seen: set[str] = set()
    for chunk in source_chunks:
        for m in _QUERY_WORD_RE.finditer(chunk):
            raw_tok = m.group(0)
            low = raw_tok.lower().strip("-_")
            if len(low) < 3 or low.isdigit() or low in _QUERY_FILLER_WORDS:
                continue
            if low not in seen:
                seen.add(low)
                keywords.append(low)
            if len(keywords) >= 8:
                break
        if len(keywords) >= 8:
            break

    if not keywords:
        return str(inv["name"] or inv["starter_sentence"] or "mechanical apparatus").strip()[:120]
    return " ".join(keywords[:6])


def build_fallback_patent_angles(
    conn: sqlite3.Connection,
    invention_id: str,
) -> tuple[list[dict[str, str]], list[str]]:
    """Deterministic multi-angle fallback queries from Confirmed Spec if LLM planner is skipped."""
    inv = conn.execute("SELECT name, starter_sentence FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")

    spec_rows = conn.execute(
        """
        SELECT block, text
        FROM spec_entries
        WHERE invention_id = ?
          AND status = 'confirmed'
          AND block IN ('concept_mechanism', 'how_it_differs', 'key_constraints')
        ORDER BY CASE block WHEN 'concept_mechanism' THEN 0 WHEN 'how_it_differs' THEN 1 ELSE 2 END, created_at ASC
        """,
        (invention_id,),
    ).fetchall()

    def _extract_words(text: str, cap: int = 12) -> list[str]:
        out: list[str] = []
        seen_local: set[str] = set()
        for m in _QUERY_WORD_RE.finditer(text or ""):
            low = m.group(0).lower().strip("-_")
            if len(low) < 3 or low.isdigit() or low in _QUERY_FILLER_WORDS:
                continue
            if low not in seen_local:
                seen_local.add(low)
                out.append(low)
            if len(out) >= cap:
                break
        return out

    name_words = _extract_words(str(inv["name"] or ""), cap=6)
    mech_words = _extract_words(
        " ".join(str(r["text"] or "") for r in spec_rows if r["block"] == "concept_mechanism")
        or str(inv["starter_sentence"] or ""),
        cap=10,
    )
    diff_words = _extract_words(
        " ".join(str(r["text"] or "") for r in spec_rows if r["block"] != "concept_mechanism"),
        cap=8,
    )

    all_terms: list[str] = []
    for w in name_words + mech_words + diff_words:
        if w not in all_terms:
            all_terms.append(w)

    primary = build_patent_search_query(conn, invention_id)
    angles: list[dict[str, str]] = [{"angle": "specific_mechanism", "query": primary}]

    if len(all_terms) >= 4:
        alt_mech = " ".join((name_words[:2] + [w for w in mech_words if w not in name_words[:2]])[:5])
        if alt_mech and alt_mech != primary:
            angles.append({"angle": "functional_assembly", "query": alt_mech})
    if diff_words:
        diff_q = " ".join((name_words[:2] + [w for w in diff_words if w not in name_words[:2]])[:5])
        if diff_q:
            angles.append({"angle": "patent_terminology", "query": diff_q})
    if len(all_terms) >= 2:
        broad_q = " ".join(all_terms[:3])
        if broad_q:
            angles.append({"angle": "broad_fallback", "query": broad_q})

    return angles, all_terms[:10]


def _clean_planned_patent_query(raw: Any) -> str:
    txt = str(raw or "").strip()
    # Strip boolean operators or stray punctuation that over-constrain Google Patents
    txt = re.sub(r"\b(AND|OR|NOT)\b", " ", txt)
    txt = re.sub(r"[()\"';]+", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    words = txt.split(" ")
    return " ".join(words[:7]).strip()


def plan_patent_search_angles(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    on_recall: Any,
    on_usage: Any,
    embed_fn: EmbedFn | None = None,
    transport_fn: TransportFn | None = None,
) -> tuple[list[dict[str, str]], list[str], list[dict[str, Any]]]:
    """Use Muse Ember to generate 4 distinct patent-search angles (colloquial + formal patent-ese + broad)."""
    fallback_angles, fallback_terms = build_fallback_patent_angles(conn, invention_id)
    front = build_front_instructions(conn, invention_id, step_instructions=PATENT_QUERY_PLAN_INSTRUCTIONS)
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=(
            "Generate 4 distinct Google Patents search queries (specific mechanism, formal patent-examiner "
            "terminology/synonyms, functional assembly, and broad fallback) plus core_relevance_terms."
        ),
        step_type="patent_query_plan",
        settings=settings,
        embed_fn=embed_fn,
    )
    try:
        plan_res = run_ember_with_recall(
            settings,
            invention_id=invention_id,
            step_kind="verdict_patent_query_plan",
            instructions=front["instructions"],
            input_items=dynamic["input_items"],
            recall_tool=RECALL_INVENTION_TOOL,
            on_recall=on_recall,
            on_usage=on_usage,
            json_schema_name="verdict_patent_query_plan",
            json_schema=PATENT_QUERY_PLAN_SCHEMA,
            reasoning_effort="low",
            max_output_tokens=600,
            max_recalls=0,
            transport_fn=transport_fn,
        )
    except Exception:
        return fallback_angles, fallback_terms, []

    usage_rounds = list(plan_res.get("usage_rounds") or [])
    st = plan_res.get("structured") if isinstance(plan_res.get("structured"), dict) else {}
    if not st:
        return fallback_angles, fallback_terms, usage_rounds

    planned: list[dict[str, str]] = []
    for angle_key, field_key in (
        ("specific_mechanism", "specific_mechanism_query"),
        ("patent_terminology", "patent_terminology_query"),
        ("functional_assembly", "functional_assembly_query"),
        ("broad_fallback", "broad_fallback_query"),
    ):
        cleaned = _clean_planned_patent_query(st.get(field_key))
        if cleaned:
            planned.append({"angle": angle_key, "query": cleaned})

    if not planned:
        return fallback_angles, fallback_terms, usage_rounds

    terms: list[str] = []
    raw_terms = st.get("core_relevance_terms") if isinstance(st.get("core_relevance_terms"), list) else []
    for t in raw_terms:
        clean_t = str(t or "").strip().lower()
        if len(clean_t) >= 3 and clean_t not in terms:
            terms.append(clean_t)
    for ft in fallback_terms:
        if ft not in terms:
            terms.append(ft)

    return planned, terms[:12], usage_rounds


def _default_probe_url_live(url: str) -> bool:
    """Lightweight non-scraping HTTP status check (0 HTML parsing) used only as fallback when web_search ran."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(
            url,
            method=method,
            headers={
                "User-Agent": "inventit/0.1.0 (+https://localhost)",
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                code = getattr(resp, "status", None) or resp.getcode()
                if isinstance(code, int) and 200 <= code < 400:
                    return True
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405):
                continue
            return False
        except Exception:
            return False
    return False


def verify_product_candidates(
    raw_candidates: list[dict[str, Any]],
    *,
    grounded_sources: list[dict[str, str]],
    inventor_urls: set[str],
    dismissed_urls: set[str],
    web_search_calls: int,
    probe_url_fn: UrlProbeFn | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Enforce the strict Verified-URL invariant: discard any unsourced or invalid URL."""
    grounded_by_norm: dict[str, dict[str, str]] = {}
    grounded_host_paths: dict[tuple[str, str], dict[str, str]] = {}
    for src in grounded_sources:
        norm = normalize_comparable_url(src.get("url") or "")
        if not norm:
            continue
        grounded_by_norm[norm] = src
        sp = urllib.parse.urlsplit(norm)
        grounded_host_paths[(sp.netloc.lower(), sp.path.rstrip("/"))] = src

    prober = probe_url_fn or _default_probe_url_live
    verified: list[dict[str, Any]] = []
    seen_norms: set[str] = set()
    discarded = 0

    for cand in raw_candidates:
        if not isinstance(cand, dict):
            continue
        raw_url = str(cand.get("url") or "").strip()
        norm = normalize_comparable_url(raw_url)
        if not norm:
            discarded += 1
            continue
        parsed = urllib.parse.urlsplit(norm)
        if (parsed.hostname or "").lower().endswith("patents.google.com"):
            discarded += 1
            continue
        if norm in dismissed_urls and norm not in inventor_urls:
            discarded += 1
            continue
        if norm in seen_norms:
            continue

        matched_source = "web_search"
        verification_method = ""
        snippet = ""

        if norm in inventor_urls:
            matched_source = "inventor"
            verification_method = "inventor_supplied"
        elif norm in grounded_by_norm:
            g = grounded_by_norm[norm]
            verification_method = g.get("grounding_kind") or "web_search_result"
            snippet = g.get("snippet") or ""
        else:
            hp_key = (parsed.netloc.lower(), parsed.path.rstrip("/"))
            if hp_key in grounded_host_paths and parsed.path not in ("", "/"):
                g = grounded_host_paths[hp_key]
                norm = normalize_comparable_url(g["url"]) or norm
                verification_method = g.get("grounding_kind") or "web_search_result"
                snippet = g.get("snippet") or ""
            elif web_search_calls > 0 and prober(norm):
                verification_method = "web_search_http_verified"
            else:
                discarded += 1
                continue

        seen_norms.add(norm)
        verified.append(
            {
                "title": str(cand.get("title") or norm).strip(),
                "url": norm,
                "source": matched_source,
                "verification_method": verification_method,
                "overlap_kind": str(cand.get("overlap_kind") or "partial_workaround").strip(),
                "price_signal": str(cand.get("price_signal") or "unknown").strip() or "unknown",
                "review_signal": str(cand.get("review_signal") or "unknown").strip() or "unknown",
                "shared_function": str(cand.get("shared_function") or "").strip(),
                "how_invention_differs": str(cand.get("how_invention_differs") or "").strip(),
                "snippet": snippet,
            }
        )

    return verified, discarded


def _collect_open_assumptions(conn: sqlite3.Connection, invention_id: str) -> list[str]:
    """Gather recent unverified_assumptions surfaced by Ember across chat, video, and earlier verdict steps."""
    found: list[str] = []
    seen: set[str] = set()

    def _add(items: Any) -> None:
        if not isinstance(items, list):
            return
        for raw in items:
            txt = str(raw or "").strip()
            key = txt.lower()
            if txt and key not in seen:
                seen.add(key)
                found.append(txt)

    verdict_rows = conn.execute(
        "SELECT payload_json FROM verdict_reports WHERE invention_id = ? ORDER BY updated_at DESC",
        (invention_id,),
    ).fetchall()
    for vr in verdict_rows:
        try:
            pl = json.loads(vr["payload_json"] or "{}")
            if isinstance(pl, dict) and isinstance(pl.get("concept_lock"), dict):
                _add(pl["concept_lock"].get("unverified_assumptions"))
        except json.JSONDecodeError:
            pass

    msg_rows = conn.execute(
        "SELECT metadata_json FROM messages WHERE invention_id = ? AND role = 'ember' ORDER BY created_at DESC LIMIT 6",
        (invention_id,),
    ).fetchall()
    for mr in msg_rows:
        try:
            meta = json.loads(mr["metadata_json"] or "{}")
            if isinstance(meta, dict) and isinstance(meta.get("concept_lock"), dict):
                _add(meta["concept_lock"].get("unverified_assumptions"))
        except json.JSONDecodeError:
            pass

    return found[:10]


def _format_patent_cards_xml(cards: list[dict[str, Any]]) -> str:
    if not cards:
        return ""
    lines = ["<patent_records>"]
    for c in cards:
        ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
        pub = str(ev.get("external_id") or c.get("external_id_or_url") or "unknown").strip()
        url = str(ev.get("url") or "").strip()
        abstract = str(ev.get("abstract") or "").strip()
        pub_date = str(ev.get("publication_date") or "unknown")
        filing_date = str(ev.get("filing_date") or "unknown")
        closeness = str(ev.get("closeness") or "").strip()
        lines.append(
            f'<external_comparison kind="patent" source="{pub}" url="{url}">\n'
            f"  Title: {c.get('title') or pub}\n"
            f"  Dates: published={pub_date}, filed={filing_date}\n"
            + (f"  Closeness: {closeness}\n" if closeness else "")
            + (f"  Shared job: {c['shared_function']}\n" if c.get("shared_function") else "")
            + (f"  Why THIS invention differs: {c['how_invention_differs']}\n" if c.get("how_invention_differs") else "")
            + f"  Abstract/Snippet: {abstract if abstract else '(No usable abstract text in record — treat details as unknown)'}\n"
            f"</external_comparison>"
        )
    lines.append("</patent_records>")
    return "\n".join(lines)


def _format_product_cards_xml(cards: list[dict[str, Any]]) -> str:
    if not cards:
        return ""
    lines = ["<verified_product_comparisons>"]
    for c in cards:
        ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
        url = str(ev.get("url") or c.get("external_id_or_url") or "").strip()
        price = str(ev.get("price_signal") or "unknown")
        reviews = str(ev.get("review_signal") or "unknown")
        overlap = str(ev.get("overlap_kind") or "neighbor")
        src = str(ev.get("source") or "web_search")
        lines.append(
            f'<external_comparison kind="product" source="{url}" origin="{src}" overlap="{overlap}">\n'
            f"  Product: {c.get('title') or url}\n"
            f"  Price signal: {price} | Review/activity signal: {reviews}\n"
            f"  Shared job: {c.get('shared_function') or '(not analyzed yet)'}\n"
            f"  Why THIS invention differs: {c.get('how_invention_differs') or '(not analyzed yet)'}\n"
            f"</external_comparison>"
        )
    lines.append("</verified_product_comparisons>")
    return "\n".join(lines)


# --- Step Runners ---


def run_patent_check_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    custom_query: str = "",
    force_refresh: bool = False,
    reasoning_effort: str = "low",
    patent_search_fn: PatentSearchFn | None = None,
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Step 1: Run adaptive multi-angle Google Patents sweep via SerpApi and Ember mechanical-fork analysis."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Viability Verdict refuses to fabricate patent analyses."
        )

    spec_version = int(inv["spec_version"])
    clean_custom = custom_query.strip()
    fallback_query = clean_custom or build_patent_search_query(conn, invention_id)

    recalls, on_recall, on_usage = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    plan_usage_rounds: list[dict[str, Any]] = []

    try:
        if clean_custom or patent_search_fn is not None:
            search_runner = patent_search_fn or execute_guarded_patent_search
            search_res = search_runner(
                conn,
                settings,
                invention_id=invention_id,
                spec_version=spec_version,
                query=fallback_query,
                force_refresh=force_refresh,
            )
            primary_query = fallback_query
        else:
            # Fast-path spec-version cache or budget/key check BEFORE invoking LLM query planner
            cached_spec_cards = (
                get_cached_patent_cards(conn, invention_id, spec_version=spec_version)
                if not force_refresh
                else []
            )
            if cached_spec_cards:
                search_res = execute_adaptive_patent_sweep(
                    conn,
                    settings,
                    invention_id=invention_id,
                    spec_version=spec_version,
                    query_angles=[{"angle": "cached", "query": fallback_query}],
                    force_refresh=False,
                )
                primary_query = fallback_query
            else:
                if not settings.serpapi_key_configured:
                    raise PatentKeyMissingError("SERPAPI_API_KEY is not configured.")
                can_search, _ = _check_search_budget(conn, settings, invention_id=invention_id)
                if can_search and transport_fn is None:
                    planned_angles, planned_terms, plan_usage_rounds = plan_patent_search_angles(
                        conn,
                        settings,
                        invention_id=invention_id,
                        on_recall=on_recall,
                        on_usage=on_usage,
                        embed_fn=embed_fn,
                    )
                else:
                    planned_angles, planned_terms = build_fallback_patent_angles(conn, invention_id)

                primary_query = planned_angles[0]["query"] if planned_angles else fallback_query
                search_res = execute_adaptive_patent_sweep(
                    conn,
                    settings,
                    invention_id=invention_id,
                    spec_version=spec_version,
                    query_angles=planned_angles,
                    core_terms=planned_terms,
                    force_refresh=force_refresh,
                )
    except PatentKeyMissingError as exc:
        msg = (
            "SERPAPI_API_KEY is not configured in .env. Patent Closeness uses published Google Patents records "
            "via SerpApi rather than ungrounded model memory, so patent closeness remains unknown until configured."
        )
        rep = upsert_verdict_report(
            conn,
            invention_id=invention_id,
            section="patents",
            status="failed",
            summary_text=msg,
            payload={
                "query": fallback_query,
                "overall_closeness": "unknown",
                "missing_serpapi_key": True,
                "blocker": str(exc),
                "patent_count": 0,
            },
            spec_version=spec_version,
        )
        return {"report": rep, "skipped_ember": True}
    except (PatentLimitReachedError, PatentSearchError) as exc:
        msg = f"Google Patents search unavailable: {exc}. Patentability stays marked unknown rather than guessed."
        rep = upsert_verdict_report(
            conn,
            invention_id=invention_id,
            section="patents",
            status="failed",
            summary_text=msg,
            payload={
                "query": fallback_query,
                "overall_closeness": "unknown",
                "error": str(exc),
                "patent_count": 0,
            },
            spec_version=spec_version,
        )
        return {"report": rep, "skipped_ember": True}

    queries_executed = search_res.get("queries_executed") or []
    executed_q_strings = [
        str(q.get("query") or "").strip()
        for q in queries_executed
        if isinstance(q, dict) and str(q.get("query") or "").strip()
    ]
    query_summary = primary_query
    if len(executed_q_strings) > 1:
        query_summary = " | ".join(executed_q_strings)

    cards = search_res.get("cards") or []
    if not cards:
        angles_desc = (
            f'{len(executed_q_strings)} search angles ({query_summary})'
            if len(executed_q_strings) > 1
            else f'query "{primary_query}"'
        )
        msg = (
            f"Google Patents {angles_desc} returned 0 published records. "
            "Zero hits across keyword searches does not prove legal clearance—treat patent closeness as unknown or try a Custom Query with alternate mechanism terms."
        )
        rep = upsert_verdict_report(
            conn,
            invention_id=invention_id,
            section="patents",
            status="succeeded",
            summary_text=msg,
            payload={
                "query": primary_query,
                "queries_executed": queries_executed,
                "overall_closeness": "unknown",
                "cached_search": bool(search_res.get("cached")),
                "warning": search_res.get("warning"),
                "patent_count": 0,
                "patent_comparisons": [],
                "usage": _aggregate_turn_usage(plan_usage_rounds) if plan_usage_rounds else None,
            },
            spec_version=spec_version,
        )
        return {"report": rep, "skipped_ember": True}

    front = build_front_instructions(conn, invention_id, step_instructions=PATENT_STEP_INSTRUCTIONS)
    evidence_xml = _format_patent_cards_xml(cards)
    sweep_header = (
        f"Google Patents adaptive sweep executed across {len(executed_q_strings)} angles ({query_summary}) "
        f"yielding {len(cards)} deduplicated published records."
        if len(executed_q_strings) > 1
        else f'Google Patents query executed: "{primary_query}" ({len(cards)} published records).'
    )
    ask = (
        f"{sweep_header}\n"
        "Compare every record in <patent_records> against THIS invention's Confirmed Spec, name exact publication numbers "
        "and mechanical forks, and distill distinction guardrails."
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask,
        step_type="patent_closeness",
        extra_evidence_xml=evidence_xml,
        settings=settings,
        embed_fn=embed_fn,
    )

    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_patents",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall,
        on_usage=on_usage,
        json_schema_name="verdict_patent_closeness",
        json_schema=PATENT_CLOSENESS_SCHEMA,
        reasoning_effort=reasoning_effort or "low",
        max_output_tokens=6144,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured") if isinstance(ember_res.get("structured"), dict) else {}
    concept_lock = _normalize_concept_lock(structured.get("concept_lock"))
    overall_closeness = str(structured.get("overall_closeness") or "unknown").strip()
    summary_prose = str(structured.get("summary_prose") or ember_res.get("output_text") or "").strip()
    raw_comps = structured.get("patent_comparisons") if isinstance(structured.get("patent_comparisons"), list) else []
    raw_guards = structured.get("distinction_guards") if isinstance(structured.get("distinction_guards"), list) else []

    updated_cards = update_patent_comparison_analyses(
        conn,
        invention_id=invention_id,
        patent_comparisons=raw_comps,
        commit=False,
    )
    written_guards = record_verdict_distinction_guards(
        conn,
        invention_id=invention_id,
        guards=raw_guards,
        source_type="patent_diff",
        settings=settings,
        embed_fn=embed_fn,
        commit=False,
    )
    all_usage_rounds = plan_usage_rounds + list(ember_res.get("usage_rounds") or [])
    step_usage = _aggregate_turn_usage(all_usage_rounds)

    rep = upsert_verdict_report(
        conn,
        invention_id=invention_id,
        section="patents",
        status="succeeded",
        summary_text=summary_prose,
        payload={
            "query": primary_query,
            "queries_executed": queries_executed,
            "raw_unique_count": search_res.get("raw_unique_count"),
            "overall_closeness": overall_closeness,
            "cached_search": bool(search_res.get("cached")),
            "search_source": search_res.get("source"),
            "warning": search_res.get("warning"),
            "patent_count": len(updated_cards),
            "patent_comparisons": raw_comps,
            "guards_recorded": [g["id"] for g in written_guards],
            "concept_lock": concept_lock,
            "recalls": [
                {
                    "query": r["query"],
                    "scope": r["scope"],
                    "hit_count": r["hit_count"],
                    "is_miss": r["is_miss"],
                }
                for r in recalls
            ],
            "usage": step_usage,
        },
        spec_version=spec_version,
        commit=True,
    )
    return {"report": rep, "usage": step_usage}


def run_market_bloat_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    reasoning_effort: str = "medium",
    transport_fn: TransportFn | None = None,
    probe_url_fn: UrlProbeFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Step 2: Run Ember web_search + inventor URLs with strict Verified-URL enforcement for Real Need vs. Market Bloat."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Market Bloat check requires live muse-ember-1.0 web_search."
        )

    spec_version = int(inv["spec_version"])
    detail_pre = get_invention_detail(conn, invention_id)
    assert detail_pre is not None

    patent_cards = detail_pre["comparisons"].get("patent") or []
    existing_products = detail_pre["comparisons"].get("product") or []
    inventor_cards = [
        c
        for c in existing_products
        if isinstance(c.get("evidence"), dict) and c["evidence"].get("source") == "inventor"
    ]
    inventor_norm_urls = {
        norm
        for c in inventor_cards
        for norm in [normalize_comparable_url(c["external_id_or_url"])]
        if norm
    }
    dismissed_urls = get_dismissed_product_urls(conn, invention_id)

    extra_blocks: list[str] = []
    if patent_cards:
        extra_blocks.append(_format_patent_cards_xml(patent_cards[:5]))
    if inventor_cards:
        inv_lines = ["<inventor_supplied_urls>"]
        for ic in inventor_cards:
            ev = ic.get("evidence") or {}
            note = ev.get("inventor_note") or ic.get("shared_function") or ""
            inv_lines.append(
                f'  - URL: {ic["external_id_or_url"]} | Label: {ic["title"]}'
                + (f" | Inventor note: {note}" if note else "")
            )
        inv_lines.append("</inventor_supplied_urls>")
        extra_blocks.append("\n".join(inv_lines))
    if dismissed_urls:
        extra_blocks.append(
            "<dismissed_competitor_urls>\n"
            + "\n".join(f"  - {u} (Excluded by inventor — do not include)" for u in sorted(dismissed_urls))
            + "\n</dismissed_competitor_urls>"
        )

    front = build_front_instructions(conn, invention_id, step_instructions=MARKET_BLOAT_STEP_INSTRUCTIONS)
    ask = (
        "Use `web_search` to discover real existing products and workarounds in this functional neighborhood "
        "(plus inspect any <inventor_supplied_urls>). Return only verified URLs from `web_search` or <inventor_supplied_urls>, "
        "separate genuine functional overlap from superficial lookalikes, and deliver a candid Real Need vs. Market Bloat verdict."
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask,
        step_type="market_bloat_product_discovery",
        extra_evidence_xml="\n\n".join(extra_blocks) if extra_blocks else None,
        settings=settings,
        embed_fn=embed_fn,
    )

    recalls, on_recall, on_usage = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    web_search_tool = {"type": "web_search", "search_context_size": "medium"}

    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_market_bloat",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall,
        on_usage=on_usage,
        json_schema_name="verdict_market_bloat",
        json_schema=MARKET_BLOAT_SCHEMA,
        extra_tools=[web_search_tool],
        reasoning_effort=reasoning_effort or "medium",
        max_output_tokens=8192,
        timeout=120.0,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured") if isinstance(ember_res.get("structured"), dict) else {}
    concept_lock = _normalize_concept_lock(structured.get("concept_lock"))
    verdict_tag = str(structured.get("verdict_tag") or "unknown_thin_data").strip()
    headline = str(structured.get("headline_takeaway") or "").strip()
    overlap_prose = str(structured.get("functional_overlap_analysis") or "").strip()
    bloat_prose = str(structured.get("bloat_vs_need_verdict") or ember_res.get("output_text") or "").strip()
    raw_candidates = structured.get("candidates") if isinstance(structured.get("candidates"), list) else []
    raw_guards = structured.get("distinction_guards") if isinstance(structured.get("distinction_guards"), list) else []

    verified_candidates, discarded_count = verify_product_candidates(
        raw_candidates,
        grounded_sources=ember_res.get("grounded_sources") or [],
        inventor_urls=inventor_norm_urls,
        dismissed_urls=dismissed_urls,
        web_search_calls=int(ember_res.get("web_search_calls") or 0),
        probe_url_fn=probe_url_fn,
    )

    saved_products = save_verified_product_cards(
        conn,
        invention_id=invention_id,
        spec_version=spec_version,
        verified_products=verified_candidates,
        commit=False,
    )
    written_guards = record_verdict_distinction_guards(
        conn,
        invention_id=invention_id,
        guards=raw_guards,
        source_type="product_diff",
        settings=settings,
        embed_fn=embed_fn,
        commit=False,
    )

    if not saved_products and verdict_tag != "unknown_thin_data":
        verdict_tag = "unknown_thin_data"
        thin_note = (
            "Note: Zero verified competitor URLs cleared strict URL verification on this pass—treat market coverage as thin/unknown rather than empty."
        )
        bloat_prose = f"{bloat_prose}\n\n{thin_note}".strip() if bloat_prose else thin_note

    combined_summary = "\n\n".join(p for p in (headline, bloat_prose, overlap_prose) if p).strip()
    step_usage = _aggregate_turn_usage(ember_res.get("usage_rounds") or [])

    rep = upsert_verdict_report(
        conn,
        invention_id=invention_id,
        section="market_bloat",
        status="succeeded",
        summary_text=combined_summary,
        payload={
            "verdict_tag": verdict_tag,
            "headline_takeaway": headline,
            "functional_overlap_analysis": overlap_prose,
            "bloat_vs_need_verdict": bloat_prose,
            "web_search_calls": int(ember_res.get("web_search_calls") or 0),
            "grounded_url_count": len(ember_res.get("grounded_sources") or []),
            "verified_product_count": len(saved_products),
            "discarded_unverified_count": discarded_count,
            "guards_recorded": [g["id"] for g in written_guards],
            "concept_lock": concept_lock,
            "recalls": [
                {
                    "query": r["query"],
                    "scope": r["scope"],
                    "hit_count": r["hit_count"],
                    "is_miss": r["is_miss"],
                }
                for r in recalls
            ],
            "usage": step_usage,
        },
        spec_version=spec_version,
        commit=True,
    )
    return {"report": rep, "usage": step_usage}


def run_ease_and_troubles_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    reasoning_effort: str = "medium",
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Step 3: Evaluate build difficulty, realistic paths to market, and likely troubles for THIS mechanism."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Ease to Market & Troubles check requires live muse-ember-1.0."
        )

    spec_version = int(inv["spec_version"])
    detail_pre = get_invention_detail(conn, invention_id)
    assert detail_pre is not None

    mem_rows = conn.execute(
        """
        SELECT kind, summary_text
        FROM memory_items
        WHERE invention_id = ? AND status = 'active'
        ORDER BY created_version DESC, created_at DESC
        LIMIT 16
        """,
        (invention_id,),
    ).fetchall()

    open_assumptions = _collect_open_assumptions(conn, invention_id)
    extra_blocks: list[str] = []

    if mem_rows:
        m_lines = ["<walkthrough_and_memory_anchors>"]
        for mr in mem_rows:
            m_lines.append(f"  - [{mr['kind'].upper()}] {mr['summary_text']}")
        m_lines.append("</walkthrough_and_memory_anchors>")
        extra_blocks.append("\n".join(m_lines))

    if open_assumptions:
        a_lines = ["<open_assumptions>"]
        for a in open_assumptions:
            a_lines.append(f"  - {a}")
        a_lines.append("</open_assumptions>")
        extra_blocks.append("\n".join(a_lines))

    patent_cards = detail_pre["comparisons"].get("patent") or []
    product_cards = detail_pre["comparisons"].get("product") or []
    if patent_cards:
        extra_blocks.append(_format_patent_cards_xml(patent_cards[:4]))
    if product_cards:
        extra_blocks.append(_format_product_cards_xml(product_cards[:5]))

    front = build_front_instructions(conn, invention_id, step_instructions=EASE_TROUBLES_STEP_INSTRUCTIONS)
    ask = (
        "Evaluate build & manufacturing difficulty, realistic paths to market, and concrete engineering/cost/adoption "
        "troubles strictly for THIS confirmed mechanism (incorporating walkthrough kinematics, rejected paths, and open assumptions)."
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask,
        step_type="ease_to_market_and_troubles",
        extra_evidence_xml="\n\n".join(extra_blocks) if extra_blocks else None,
        settings=settings,
        embed_fn=embed_fn,
    )

    recalls, on_recall, on_usage = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_ease_troubles",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall,
        on_usage=on_usage,
        json_schema_name="verdict_ease_and_troubles",
        json_schema=EASE_AND_TROUBLES_SCHEMA,
        reasoning_effort=reasoning_effort or "medium",
        max_output_tokens=6144,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured") if isinstance(ember_res.get("structured"), dict) else {}
    concept_lock = _normalize_concept_lock(structured.get("concept_lock"))
    difficulty = str(structured.get("difficulty_level") or "unknown").strip()
    build_prose = str(structured.get("build_and_manufacturing") or ember_res.get("output_text") or "").strip()
    paths = (
        structured.get("realistic_paths_to_market")
        if isinstance(structured.get("realistic_paths_to_market"), list)
        else []
    )
    troubles = structured.get("likely_troubles") if isinstance(structured.get("likely_troubles"), list) else []

    summary_lines = [build_prose]
    if paths:
        summary_lines.append(
            "Realistic paths: "
            + "; ".join(f"{p.get('route')} ({p.get('fit_verdict')})" for p in paths[:4] if isinstance(p, dict))
        )
    if troubles:
        summary_lines.append(
            "Likely troubles: "
            + "; ".join(str(t.get("title") or "") for t in troubles[:4] if isinstance(t, dict) and t.get("title"))
        )
    step_usage = _aggregate_turn_usage(ember_res.get("usage_rounds") or [])

    rep = upsert_verdict_report(
        conn,
        invention_id=invention_id,
        section="ease_and_troubles",
        status="succeeded",
        summary_text="\n\n".join(s for s in summary_lines if s),
        payload={
            "difficulty_level": difficulty,
            "build_and_manufacturing": build_prose,
            "realistic_paths_to_market": paths,
            "likely_troubles": troubles,
            "open_assumptions_fed": open_assumptions,
            "concept_lock": concept_lock,
            "recalls": [
                {
                    "query": r["query"],
                    "scope": r["scope"],
                    "hit_count": r["hit_count"],
                    "is_miss": r["is_miss"],
                }
                for r in recalls
            ],
            "usage": step_usage,
        },
        spec_version=spec_version,
        commit=True,
    )
    return {"report": rep, "usage": step_usage}


def run_who_needs_it_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    reasoning_effort: str = "low",
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Step 4: Lock target buyer to the Confirmed Spec, surface adoption friction, and read directional demand signals."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Who Needs It check requires live muse-ember-1.0."
        )

    spec_version = int(inv["spec_version"])
    detail_pre = get_invention_detail(conn, invention_id)
    assert detail_pre is not None

    reports = detail_pre.get("verdict_reports") or {}
    product_cards = detail_pre["comparisons"].get("product") or []

    extra_blocks: list[str] = []
    if product_cards:
        extra_blocks.append(_format_product_cards_xml(product_cards[:6]))
    else:
        extra_blocks.append(
            "<verified_product_comparisons>\n"
            "  (Zero verified competitor product URLs stored — treat directional market pricing/review signal as thin/unknown.)\n"
            "</verified_product_comparisons>"
        )

    ease_rep = reports.get("ease_and_troubles")
    if isinstance(ease_rep, dict) and ease_rep.get("status") == "succeeded":
        ep = ease_rep.get("payload") or {}
        paths = ep.get("realistic_paths_to_market") or []
        if paths:
            p_lines = ["<established_market_paths>"]
            for p in paths[:4]:
                if isinstance(p, dict):
                    p_lines.append(f"  - {p.get('route')} [{p.get('fit_verdict')}]: {p.get('rationale')}")
            p_lines.append("</established_market_paths>")
            extra_blocks.append("\n".join(p_lines))

    front = build_front_instructions(conn, invention_id, step_instructions=WHO_NEEDS_IT_STEP_INSTRUCTIONS)
    ask = (
        "Identify who genuinely needs THIS invention (resisting lookalike mass-market buyer substitution), "
        "name concrete adoption friction, and interpret verified competitor pricing/review signals strictly as a directional indicator."
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask,
        step_type="who_needs_it_buyer_reality",
        extra_evidence_xml="\n\n".join(extra_blocks),
        settings=settings,
        embed_fn=embed_fn,
    )

    recalls, on_recall, on_usage = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_who_needs_it",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall,
        on_usage=on_usage,
        json_schema_name="verdict_who_needs_it",
        json_schema=WHO_NEEDS_IT_SCHEMA,
        reasoning_effort=reasoning_effort or "low",
        max_output_tokens=6144,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured") if isinstance(ember_res.get("structured"), dict) else {}
    concept_lock = _normalize_concept_lock(structured.get("concept_lock"))
    signal_strength = str(structured.get("demand_signal_strength") or "thin_or_unknown").strip()
    if not product_cards:
        signal_strength = "thin_or_unknown"

    buyer_prose = str(structured.get("target_buyer_reality") or ember_res.get("output_text") or "").strip()
    friction_prose = str(structured.get("adoption_friction") or "").strip()
    demand_prose = str(structured.get("directional_demand_signal") or "").strip()

    combined_summary = "\n\n".join(p for p in (buyer_prose, friction_prose, demand_prose) if p).strip()
    step_usage = _aggregate_turn_usage(ember_res.get("usage_rounds") or [])

    rep = upsert_verdict_report(
        conn,
        invention_id=invention_id,
        section="who_needs_it",
        status="succeeded",
        summary_text=combined_summary,
        payload={
            "demand_signal_strength": signal_strength,
            "target_buyer_reality": buyer_prose,
            "adoption_friction": friction_prose,
            "directional_demand_signal": demand_prose,
            "verified_product_count": len(product_cards),
            "concept_lock": concept_lock,
            "recalls": [
                {
                    "query": r["query"],
                    "scope": r["scope"],
                    "hit_count": r["hit_count"],
                    "is_miss": r["is_miss"],
                }
                for r in recalls
            ],
            "usage": step_usage,
        },
        spec_version=spec_version,
        commit=True,
    )
    return {"report": rep, "usage": step_usage}


def _build_gathered_evidence_xml(detail: dict[str, Any], *, preliminary_only: bool) -> tuple[str, dict[str, bool]]:
    reports = detail.get("verdict_reports") or {}
    comparisons = detail.get("comparisons") or {"patent": [], "product": []}
    patent_cards = comparisons.get("patent") or []
    product_cards = comparisons.get("product") or []

    pat_rep = reports.get("patents") if not preliminary_only else None
    mkt_rep = reports.get("market_bloat") if not preliminary_only else None
    ease_rep = reports.get("ease_and_troubles") if not preliminary_only else None
    who_rep = reports.get("who_needs_it") if not preliminary_only else None

    has_patents = bool(
        pat_rep
        and pat_rep.get("status") == "succeeded"
        and len(patent_cards) > 0
    )
    has_market = bool(mkt_rep and mkt_rep.get("status") == "succeeded")
    has_ease = bool(ease_rep and ease_rep.get("status") == "succeeded")
    has_who = bool(who_rep and who_rep.get("status") == "succeeded")

    watched_videos = [a for a in (detail.get("video_assets") or []) if a.get("status") == "watched"]

    blocks = [
        f'<gathered_verdict_evidence mode="{"preliminary_spec_only" if preliminary_only else "viability_investigation"}">',
        f"  Walkthrough videos watched by Ember: {len(watched_videos)}",
    ]

    if has_patents and pat_rep:
        blocks.append(f"  [PATENT CLOSENESS — EVALUATED ({len(patent_cards)} Google Patents records)]:\n{pat_rep.get('summary_text', '')}")
        blocks.append(_format_patent_cards_xml(patent_cards[:8]))
    else:
        blocks.append(
            "  [PATENT CLOSENESS — NOT EVALUATED / NO PATENT RECORDS]: Leave `patentability.score = null` (Unknown)."
        )

    if has_market and mkt_rep:
        blocks.append(
            f"  [REAL NEED VS. MARKET BLOAT — EVALUATED ({len(product_cards)} verified product URLs)]:\n{mkt_rep.get('summary_text', '')}"
        )
        if product_cards:
            blocks.append(_format_product_cards_xml(product_cards[:6]))
    else:
        blocks.append(
            "  [REAL NEED VS. MARKET BLOAT — NOT EVALUATED]: Leave market-comparison criteria (`differentiation`, `practical_advantage`, `economic_viability`) as `null` unless directly proven."
        )

    if has_ease and ease_rep:
        blocks.append(f"  [EASE TO MARKET & LIKELY TROUBLES — EVALUATED]:\n{ease_rep.get('summary_text', '')}")
    else:
        blocks.append("  [EASE TO MARKET & LIKELY TROUBLES — NOT EVALUATED]")

    if has_who and who_rep:
        blocks.append(f"  [WHO ACTUALLY NEEDS IT & DEMAND REALITY — EVALUATED]:\n{who_rep.get('summary_text', '')}")
    else:
        blocks.append("  [WHO ACTUALLY NEEDS IT — NOT EVALUATED]: Leave `market_potential.score = null`.")

    blocks.append("</gathered_verdict_evidence>")
    return "\n\n".join(blocks), {
        "has_patents": has_patents,
        "has_market": has_market,
        "has_ease": has_ease,
        "has_who": has_who,
    }


def run_challenged_score_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    preliminary_only: bool = False,
    reasoning_effort: str = "medium",
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Step 5: Run Pass 1 criterion scoring + Pass 2 Skeptical Challenge Pass + deterministic Python math."""
    inv = conn.execute("SELECT id, spec_version FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Two-pass Challenged Potential Score requires live muse-ember-1.0."
        )

    spec_version = int(inv["spec_version"])
    detail_pre = get_invention_detail(conn, invention_id)
    assert detail_pre is not None

    evidence_xml, gates = _build_gathered_evidence_xml(detail_pre, preliminary_only=preliminary_only)

    # --- Pass 1: Evidence-weighted criterion scoring ---
    front_p1 = build_front_instructions(conn, invention_id, step_instructions=SCORE_PASS1_INSTRUCTIONS)
    ask_p1 = (
        "Run Pass 1 criterion scoring (`0` to `10`, or `null` where evidence is absent) across all 8 criteria "
        "citing specific findings from <invention_identity>, <invention_guardrails>, and <gathered_verdict_evidence>."
    )
    dynamic_p1 = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask_p1,
        step_type="viability_rating_pass1",
        extra_evidence_xml=evidence_xml,
        settings=settings,
        embed_fn=embed_fn,
    )
    recalls_p1, on_recall_p1, on_usage_p1 = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    res_p1 = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_score_pass1",
        instructions=front_p1["instructions"],
        input_items=dynamic_p1["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall_p1,
        on_usage=on_usage_p1,
        json_schema_name="verdict_score_pass1",
        json_schema=SCORE_PASS1_SCHEMA,
        reasoning_effort=reasoning_effort or "medium",
        max_output_tokens=6144,
        transport_fn=transport_fn,
    )

    struct_p1 = res_p1.get("structured") if isinstance(res_p1.get("structured"), dict) else {}
    lock_p1 = _normalize_concept_lock(struct_p1.get("concept_lock"))
    pass1_criteria = struct_p1.get("criteria") if isinstance(struct_p1.get("criteria"), dict) else {}

    # --- Pass 2: Skeptical Challenge Pass armed with drift_correction, rejection, and unverified_assumptions ---
    audit_mem_rows = conn.execute(
        """
        SELECT kind, source_type, summary_text
        FROM memory_items
        WHERE invention_id = ?
          AND status = 'active'
          AND kind IN ('drift_correction', 'rejection', 'distinction')
        ORDER BY CASE kind WHEN 'drift_correction' THEN 0 WHEN 'rejection' THEN 1 ELSE 2 END, created_version DESC
        LIMIT 20
        """,
        (invention_id,),
    ).fetchall()

    combined_assumptions = list(
        dict.fromkeys([*lock_p1["unverified_assumptions"], *_collect_open_assumptions(conn, invention_id)])
    )

    audit_lines = ["<challenge_audit_packet>"]
    if audit_mem_rows:
        audit_lines.append("  Active drift_correction, rating_dispute, rejection, and distinction guardrails:")
        for mr in audit_mem_rows:
            audit_lines.append(f"    - [{mr['kind'].upper()} | {mr['source_type']}] {mr['summary_text']}")
    else:
        audit_lines.append("  (No drift_correction or rejection rows recorded yet; audit strictly against Confirmed Spec.)")

    if combined_assumptions:
        audit_lines.append(
            "  Open paper-spec questions & downstream validation items (do NOT invent unconfirmed mechanism parts; "
            "however, do NOT penalize inherent viability scores for downstream post-idea steps like vendor quotes, pilot contracts, or physical bench tests):"
        )
        for ua in combined_assumptions[:12]:
            audit_lines.append(f"    - {ua}")

    audit_lines.append("  Pass 1 draft output to audit:")
    audit_lines.append(json.dumps(struct_p1, indent=2, ensure_ascii=False))
    audit_lines.append("</challenge_audit_packet>")
    challenge_xml = evidence_xml + "\n\n" + "\n".join(audit_lines)

    front_p2 = build_front_instructions(conn, invention_id, step_instructions=SCORE_CHALLENGE_INSTRUCTIONS)
    ask_p2 = (
        "Audit Pass 1 skeptically using <challenge_audit_packet> and <gathered_verdict_evidence>. "
        "Correct any optimism bias, lookalike substitution, ignored criterion disputes, or guessed unknowns (`null`), "
        "and return the final challenged criteria and verdict."
    )
    dynamic_p2 = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=ask_p2,
        step_type="viability_rating_challenge_pass",
        extra_evidence_xml=challenge_xml,
        settings=settings,
        embed_fn=embed_fn,
    )
    recalls_p2, on_recall_p2, on_usage_p2 = _make_ember_callbacks(
        conn, settings, invention_id=invention_id, embed_fn=embed_fn
    )
    res_p2 = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="verdict_score_challenge",
        instructions=front_p2["instructions"],
        input_items=dynamic_p2["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=on_recall_p2,
        on_usage=on_usage_p2,
        json_schema_name="verdict_score_challenge",
        json_schema=SCORE_CHALLENGE_SCHEMA,
        reasoning_effort=reasoning_effort or "medium",
        max_output_tokens=6144,
        transport_fn=transport_fn,
    )

    struct_p2 = res_p2.get("structured") if isinstance(res_p2.get("structured"), dict) else {}
    lock_p2 = _normalize_concept_lock(struct_p2.get("concept_lock"))
    challenged_raw = struct_p2.get("criteria") if isinstance(struct_p2.get("criteria"), dict) else {}

    # Merge Pass 1 reference scores and enforce deterministic evidence gates in Python
    merged_criteria: dict[str, dict[str, Any]] = {}
    for key, _label, _weight in CRITERIA_SPECS:
        p1_item = pass1_criteria.get(key) if isinstance(pass1_criteria.get(key), dict) else {}
        p2_item = challenged_raw.get(key) if isinstance(challenged_raw.get(key), dict) else {}

        p1_sc = p1_item.get("score")
        final_sc = p2_item.get("score") if key in challenged_raw else p1_sc
        rationale = str(p2_item.get("rationale") or p1_item.get("rationale") or "").strip()
        challenge_note = str(p2_item.get("challenge_note") or "").strip()

        # Hard evidence gates: unsupported external criteria NEVER get fabricated scores
        if key == "patentability" and not gates["has_patents"]:
            final_sc = None
            if not rationale or "null" in rationale.lower():
                rationale = "Unscored (Unknown): No published Google Patents records evaluated yet."
            challenge_note = "Kept unscored until Google Patents records are checked."
        elif preliminary_only and key in (
            "patentability",
            "differentiation",
            "market_potential",
            "economic_viability",
            "practical_advantage",
        ):
            final_sc = None
            rationale = "Unscored in Preliminary Spec Check — run full Viability Investigation to gather external evidence."
            challenge_note = "Preliminary Spec-only gate."
        elif not gates["has_market"] and key in ("economic_viability", "practical_advantage") and final_sc is not None:
            final_sc = None
            rationale = "Unscored (Unknown): Real Need vs. Market Bloat product check has not run yet."
            challenge_note = "Cleared unsupported score lacking market evidence."
        elif not gates["has_who"] and not gates["has_market"] and key == "market_potential" and final_sc is not None:
            final_sc = None
            rationale = "Unscored (Unknown): Buyer & demand check has not run yet."
            challenge_note = "Cleared unsupported score lacking demand evidence."

        merged_criteria[key] = {
            "score": final_sc,
            "pass1_score": p1_sc,
            "rationale": rationale,
            "challenge_note": challenge_note,
        }

    # Preview calculation to ensure verdict_label aligns with preliminary state if needed
    preview_calc = calculate_viability_score(merged_criteria)
    verdict_label = str(
        struct_p2.get("verdict_label") or struct_p1.get("draft_verdict_label") or "Proceed with caution"
    ).strip()
    pursuit_summary = str(struct_p2.get("pursuit_summary") or "").strip()
    audit_summary = str(struct_p2.get("audit_summary") or "").strip()

    total_usage = _aggregate_turn_usage((res_p1.get("usage_rounds") or []) + (res_p2.get("usage_rounds") or []))
    all_recalls = recalls_p1 + recalls_p2

    saved_ass = save_assessment(
        conn,
        invention_id=invention_id,
        spec_version=spec_version,
        verdict_label=verdict_label,
        strongest_attribute=str(
            struct_p2.get("strongest_attribute") or struct_p1.get("draft_strongest_attribute") or ""
        ),
        biggest_risk=str(struct_p2.get("biggest_risk") or struct_p1.get("draft_biggest_risk") or ""),
        critical_unknown=str(struct_p2.get("critical_unknown") or struct_p1.get("draft_critical_unknown") or ""),
        next_action=str(struct_p2.get("next_action") or struct_p1.get("draft_next_action") or ""),
        criteria=merged_criteria,
        extra_meta={
            "mode": "preliminary" if preliminary_only else "full",
            "confidence_band": preview_calc["confidence_band"],
            "scored_weight": preview_calc["scored_weight"],
            "pursuit_summary": pursuit_summary,
            "audit_summary": audit_summary,
            "concept_lock": lock_p2,
            "pass1_concept_lock": lock_p1,
            "recalls": [
                {
                    "query": r["query"],
                    "scope": r["scope"],
                    "hit_count": r["hit_count"],
                    "is_miss": r["is_miss"],
                }
                for r in all_recalls
            ],
            "usage": total_usage,
        },
        commit=True,
    )
    return {"assessment": saved_ass, "usage": total_usage}


def run_verdict_step(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    step: str,
    force_patent_refresh: bool = False,
    custom_patent_query: str = "",
    preliminary_only: bool = False,
    reasoning_effort: str = "",
    patent_search_fn: PatentSearchFn | None = None,
    transport_fn: TransportFn | None = None,
    probe_url_fn: UrlProbeFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Execute one step of the Guided Viability Verdict pipeline and return fresh invention detail + usage."""
    if step not in PIPELINE_STEPS:
        raise ValueError(f"Unknown verdict step '{step}'. Expected one of {PIPELINE_STEPS}.")

    if step == "patents":
        step_res = run_patent_check_step(
            conn,
            settings,
            invention_id=invention_id,
            custom_query=custom_patent_query,
            force_refresh=force_patent_refresh,
            reasoning_effort=reasoning_effort or "low",
            patent_search_fn=patent_search_fn,
            transport_fn=transport_fn,
            embed_fn=embed_fn,
        )
    elif step == "market_bloat":
        step_res = run_market_bloat_step(
            conn,
            settings,
            invention_id=invention_id,
            reasoning_effort=reasoning_effort or "medium",
            transport_fn=transport_fn,
            probe_url_fn=probe_url_fn,
            embed_fn=embed_fn,
        )
    elif step == "ease_and_troubles":
        step_res = run_ease_and_troubles_step(
            conn,
            settings,
            invention_id=invention_id,
            reasoning_effort=reasoning_effort or "medium",
            transport_fn=transport_fn,
            embed_fn=embed_fn,
        )
    elif step == "who_needs_it":
        step_res = run_who_needs_it_step(
            conn,
            settings,
            invention_id=invention_id,
            reasoning_effort=reasoning_effort or "low",
            transport_fn=transport_fn,
            embed_fn=embed_fn,
        )
    else:
        step_res = run_challenged_score_step(
            conn,
            settings,
            invention_id=invention_id,
            preliminary_only=preliminary_only,
            reasoning_effort=reasoning_effort or "medium",
            transport_fn=transport_fn,
            embed_fn=embed_fn,
        )

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    detail["patent_usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
    return {
        "step": step,
        "step_result": step_res,
        "detail": detail,
        "usage": usage_summary(conn, settings, limit=50),
    }


def run_full_viability_investigation(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    force_patent_refresh: bool = False,
    custom_patent_query: str = "",
    patent_search_fn: PatentSearchFn | None = None,
    transport_fn: TransportFn | None = None,
    probe_url_fn: UrlProbeFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Run all 5 Guided Viability Verdict steps in disciplined order for one invention."""
    inv = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv:
        raise KeyError(f"Invention '{invention_id}' not found.")
    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Viability Investigation refuses to run without live muse-ember-1.0 access."
        )

    step_summaries: dict[str, Any] = {}
    for step_name in PIPELINE_STEPS:
        out = run_verdict_step(
            conn,
            settings,
            invention_id=invention_id,
            step=step_name,
            force_patent_refresh=(force_patent_refresh if step_name == "patents" else False),
            custom_patent_query=(custom_patent_query if step_name == "patents" else ""),
            patent_search_fn=patent_search_fn,
            transport_fn=transport_fn,
            probe_url_fn=probe_url_fn,
            embed_fn=embed_fn,
        )
        step_summaries[step_name] = out["step_result"]

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    detail["patent_usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
    return {
        "steps": step_summaries,
        "detail": detail,
        "usage": usage_summary(conn, settings, limit=50),
    }
