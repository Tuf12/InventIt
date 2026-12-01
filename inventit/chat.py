"""Live Muse Ember invention chat turn orchestration, structured commit, and recall sync."""

from __future__ import annotations

import sqlite3
from typing import Any

from inventit.adapters.ember import (
    EmberKeyMissingError,
    TransportFn,
    run_ember_with_recall,
)
from inventit.config import Settings
from inventit.memory import (
    RECALL_INVENTION_TOOL,
    EmbedFn,
    build_dynamic_turn_context,
    build_front_instructions,
    execute_recall_invention,
    index_conversation_turn,
)
from inventit.store import (
    append_message,
    get_invention_detail,
    record_inventor_stated_guards,
    record_usage_event,
    stage_spec_proposals,
    usage_summary,
)
from inventit.topic_context import build_topic_evidence_xml

# Static step instructions kept byte-stable inside the front cacheable prefix
CHAT_STEP_INSTRUCTIONS = """TASK: DEFINE & SHOW INVENTION CHAT TURN
You are helping the inventor clarify and lock down their Live Invention Spec ("What Ember Understands").
- Ground every statement in <invention_identity> and <invention_guardrails>.
- If a detail (power source, actuator, seal material, geometry, target user, or prior rejection) is uncertain, invoke `recall_invention` BEFORE answering.
- Ask concise, concrete engineering/product questions for open unknowns rather than filling gaps from familiar products.
- When <topic_evidence> is provided in dynamic context, the inventor is discussing a specific evaluation, score, patent finding, market report, or likely trouble:
  * Answer directly, candidly, and in specific detail based on the evidence in <topic_evidence>.
  * Do NOT claim the topic is unknown or has not been evaluated when <topic_evidence> contains the evaluated data.
  * Explain what factors drove the score or challenge, and propose concrete paper-level adjustments, distinctions, BOM/DFM constraints, or target-wedge refinements to improve idea-stage viability (never demand pre-signed customer pilots or vendor RFQ quotes at the idea stage).
- Emit `spec_proposals` (0 to 4 items) to keep the Live Spec updated as the inventor clarifies, alters, or refines their idea:
  * AUDIT EXISTING ENTRIES FIRST: Review Confirmed entries in <invention_identity>. If the inventor's message clarifies, refines, updates, alters (dimensions, materials, operating steps, geometry, mechanics), or overrides something already recorded in a Confirmed entry, you MUST use `action: "replace"` with that entry's exact `spc_...` ID in `target_entry_id`. Do NOT emit `action: "add"` when modifying or refining an existing point, as that creates contradictory or duplicate notes in the Spec.
  * RETRACTIONS & REMOVALS: If the inventor states that a previously recorded constraint, assumption, mechanism, or detail is not an issue, should be dropped/left out, is irrelevant, or is retracted, emit `action: "remove"` with that entry's exact `spc_...` ID in `target_entry_id` and explain why in `reason`.
  * TRULY NEW POINTS: Use `action: "add"` with `target_entry_id: null` ONLY for genuinely new items that do not touch, update, or supersede an existing Confirmed entry.
  * RULED-OUT PATHS: Use `action: "reject_branch"` (`block: "rejected_paths"`, `target_entry_id: null`) when an alternative branch, material, or design path is explicitly ruled out.
  * Leave `spec_proposals` empty `[]` if nothing new or updated was stated for the Spec.
- Emit `inventor_stated_guards` ONLY when the inventor's own message explicitly states a hard negative, contrasts against a lookalike, or corrects a wrong assumption you made. Never invent guards the inventor did not state.
- Never write literal `<recall>` XML tags in `reply`."""

INVENTION_CHAT_TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": {
            "type": "object",
            "properties": {
                "governing_distinction": {
                    "type": "string",
                    "description": "One sentence naming the confirmed property of THIS invention that governed this response.",
                },
                "neighbor_resisted": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "description": "Familiar product or patent archetype resisted on this turn, or null if none applied.",
                },
                "unverified_assumptions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Assumptions touched during reasoning that are NOT yet Confirmed in the Spec.",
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
            "description": "Direct, candid conversational reply to the inventor in plain prose.",
        },
        "spec_proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["add", "replace", "remove", "reject_branch"],
                        "description": "replace: override/refine an existing entry in <invention_identity>; remove: drop/retract an existing entry; add: genuinely new point; reject_branch: ruled-out path.",
                    },
                    "block": {
                        "type": "string",
                        "enum": [
                            "concept_mechanism",
                            "how_it_differs",
                            "key_constraints",
                            "rejected_paths",
                        ],
                    },
                    "text": {
                        "type": "string",
                        "description": "The new wording for the entry (for replace/add/reject_branch), or short summary of what is being removed (for remove).",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Why this proposal holds or why the entry is being updated/removed.",
                    },
                    "target_entry_id": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                        "description": "The exact spc_... ID from <invention_identity> being replaced or removed. Must be null for add and reject_branch.",
                    },
                },
                "required": ["action", "block", "text", "reason", "target_entry_id"],
                "additionalProperties": False,
            },
        },
        "inventor_stated_guards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": ["rejection", "distinction", "drift_correction"],
                    },
                    "summary": {
                        "type": "string",
                    },
                    "attractor_or_wrong_assumption": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "fork_or_correction_or_reason": {
                        "type": "string",
                    },
                },
                "required": [
                    "kind",
                    "summary",
                    "attractor_or_wrong_assumption",
                    "fork_or_correction_or_reason",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "concept_lock",
        "reply",
        "spec_proposals",
        "inventor_stated_guards",
    ],
    "additionalProperties": False,
}


def _aggregate_turn_usage(usage_rounds: list[dict[str, Any]]) -> dict[str, Any]:
    known_cost = True
    total_cost = 0.0
    in_tok = 0
    cached_tok = 0
    out_tok = 0
    reas_tok = 0
    has_unknown_tokens = False

    for r in usage_rounds:
        if r.get("cost_usd") is None:
            known_cost = False
        else:
            total_cost += float(r["cost_usd"])
        for key, attr in (
            ("input_tokens", "in"),
            ("cached_tokens", "cached"),
            ("output_tokens", "out"),
            ("reasoning_tokens", "reas"),
        ):
            val = r.get(key)
            if val is None:
                has_unknown_tokens = True
            else:
                if attr == "in":
                    in_tok += int(val)
                elif attr == "cached":
                    cached_tok += int(val)
                elif attr == "out":
                    out_tok += int(val)
                elif attr == "reas":
                    reas_tok += int(val)

    return {
        "rounds": len(usage_rounds),
        "input_tokens": in_tok,
        "cached_tokens": cached_tok,
        "output_tokens": out_tok,
        "reasoning_tokens": reas_tok,
        "cost_usd": round(total_cost, 6) if known_cost and usage_rounds else None,
        "incomplete": (not known_cost) or has_unknown_tokens,
    }


def run_chat_turn(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    message: str,
    reasoning_effort: str = "medium",
    topic_context: dict[str, Any] | None = None,
    transport_fn: TransportFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Execute one live muse-ember-1.0 chat turn scoped strictly to invention_id."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("Chat message cannot be empty.")

    inv_row = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv_row:
        raise KeyError(f"Invention '{invention_id}' not found.")

    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Live muse-ember-1.0 chat refuses to fabricate mock answers."
        )

    topic_xml, resolved_topic = build_topic_evidence_xml(
        conn,
        invention_id=invention_id,
        topic_context=topic_context,
        current_ask=clean_msg,
    )

    front = build_front_instructions(
        conn,
        invention_id,
        step_instructions=CHAT_STEP_INSTRUCTIONS,
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=clean_msg,
        step_type="chat",
        extra_evidence_xml=topic_xml,
        settings=settings,
        embed_fn=embed_fn,
    )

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
            step_kind=u["step_kind"],
            model=u["model"],
            response_id=u.get("response_id"),
            input_tokens=u.get("input_tokens"),
            cached_tokens=u.get("cached_tokens"),
            output_tokens=u.get("output_tokens"),
            reasoning_tokens=u.get("reasoning_tokens"),
            failed=bool(u.get("failed", False)),
        )

    ember_res = run_ember_with_recall(
        settings,
        invention_id=invention_id,
        step_kind="chat_turn",
        instructions=front["instructions"],
        input_items=dynamic["input_items"],
        recall_tool=RECALL_INVENTION_TOOL,
        on_recall=_handle_recall,
        on_usage=_handle_usage,
        json_schema_name="invention_chat_turn",
        json_schema=INVENTION_CHAT_TURN_SCHEMA,
        reasoning_effort=reasoning_effort,
        max_output_tokens=4096,
        transport_fn=transport_fn,
    )

    structured = ember_res.get("structured")
    if isinstance(structured, dict):
        raw_lock = structured.get("concept_lock")
        concept_lock = (
            {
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
            if isinstance(raw_lock, dict)
            else {
                "governing_distinction": "",
                "neighbor_resisted": None,
                "unverified_assumptions": [],
            }
        )
        reply_text = str(structured.get("reply") or "").strip() or ember_res.get("output_text") or ""
        raw_proposals = structured.get("spec_proposals") if isinstance(structured.get("spec_proposals"), list) else []
        raw_guards = (
            structured.get("inventor_stated_guards")
            if isinstance(structured.get("inventor_stated_guards"), list)
            else []
        )
    else:
        concept_lock = {
            "governing_distinction": "",
            "neighbor_resisted": None,
            "unverified_assumptions": [],
        }
        reply_text = str(ember_res.get("output_text") or "").strip()
        raw_proposals = []
        raw_guards = []

    if not reply_text:
        reply_text = "(Muse Ember returned an empty reply.)"

    # Persist chronological conversation messages: inventor -> recall beat(s) -> ember
    inv_msg = append_message(
        conn,
        invention_id=invention_id,
        role="inventor",
        content=clean_msg,
        metadata={
            "spec_version": front["spec_version"],
            **({"topic": resolved_topic} if resolved_topic else {}),
        },
        commit=False,
    )
    index_conversation_turn(
        conn,
        invention_id=invention_id,
        turn_id=inv_msg["id"],
        text=clean_msg,
        settings=settings,
        embed_fn=embed_fn,
    )

    for rec in captured_recalls:
        append_message(
            conn,
            invention_id=invention_id,
            role="recall",
            content=rec["display_summary"],
            metadata={
                "query": rec["query"],
                "scope": rec["scope"],
                "is_miss": rec["is_miss"],
                "hit_count": rec["hit_count"],
                "retrieval_mode": rec["retrieval_mode"],
                "encrypted_content_replayed": bool(rec.get("encrypted_content_replayed")),
                "literal_tag_fallback": bool(rec.get("literal_tag_fallback")),
                "round": rec.get("round", 1),
                "response_id": rec.get("response_id"),
            },
            commit=False,
        )

    staged_proposals = stage_spec_proposals(
        conn,
        invention_id=invention_id,
        proposals=raw_proposals,
        source="ember",
        commit=False,
    )
    written_guards = record_inventor_stated_guards(
        conn,
        invention_id=invention_id,
        guards=raw_guards,
        settings=settings,
        embed_fn=embed_fn,
        commit=False,
    )

    turn_usage = _aggregate_turn_usage(ember_res.get("usage_rounds") or [])
    ember_msg = append_message(
        conn,
        invention_id=invention_id,
        role="ember",
        content=reply_text,
        metadata={
            "concept_lock": concept_lock,
            "proposal_ids": [p["id"] for p in staged_proposals],
            "proposals_count": len(staged_proposals),
            "guard_ids": [g["id"] for g in written_guards],
            "recall_count": len(captured_recalls),
            "retrieval_mode": dynamic["retrieval_mode"],
            "pre_turn_guardrails": len(dynamic["guardrail_ids"]),
            "usage": turn_usage,
            "response_id": ember_res.get("response_id"),
            "spec_version": front["spec_version"],
            **({"topic": resolved_topic} if resolved_topic else {}),
            "topic_evidence_included": bool(topic_xml),
        },
        commit=False,
    )
    index_conversation_turn(
        conn,
        invention_id=invention_id,
        turn_id=ember_msg["id"],
        text=reply_text,
        settings=settings,
        embed_fn=embed_fn,
    )
    conn.commit()

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    return {
        "detail": detail,
        "usage": usage_summary(conn, settings, limit=50),
        "turn": {
            "inventor_message_id": inv_msg["id"],
            "ember_message_id": ember_msg["id"],
            "concept_lock": concept_lock,
            "proposals_staged": staged_proposals,
            "guards_recorded": written_guards,
            "recalls": captured_recalls,
            "usage": turn_usage,
            "topic": resolved_topic,
        },
    }
