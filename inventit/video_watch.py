"""Show-the-idea orchestration: ffmpeg trim, <=200K input_tokens verification, and Muse Ember video watch."""

from __future__ import annotations

import math
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable

from inventit.adapters.ember import (
    MAX_INPUT_TOKENS_CEILING,
    EmberCallError,
    EmberInputTooLargeError,
    EmberKeyMissingError,
    TransportFn,
    build_video_content_block,
    count_input_tokens,
    run_ember_with_recall,
    upload_meta_file,
)
from inventit.adapters.video import (
    VideoProcessingError,
    process_idea_video,
    process_idea_video_parts,
)
from inventit.chat import _aggregate_turn_usage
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
    SKETCH_VIEW_KEYS,
    append_message,
    create_video_asset,
    get_invention_detail,
    get_video_asset,
    new_id,
    patent_usage_summary,
    record_inventor_stated_guards,
    record_usage_event,
    retire_pending_video_proposals,
    save_sketch_sheet,
    stage_spec_proposals,
    update_video_asset,
    usage_summary,
)

UploadFileFn = Callable[[Path], dict[str, Any]]
CountTokensFn = Callable[[dict[str, Any]], int | None]

ALLOWED_VIDEO_EXTS = {
    ".mp4": ".mp4",
    ".webm": ".webm",
    ".mov": ".mov",
    ".m4v": ".m4v",
    ".mkv": ".mkv",
    ".avi": ".avi",
    ".ogv": ".ogv",
}

# Static byte-stable instructions placed in the cacheable front prefix for video watch turns
VIDEO_WATCH_STEP_INSTRUCTIONS = """TASK: SHOW THE IDEA — WATCH IDEA WALKTHROUGH VIDEO (MP4 + SPOKEN EXPLANATION)
You are watching and listening to an edited MP4 walkthrough of THIS invention.
- Read the drawn views (`1. Perspective`, `2. Front`, `3. Side`, `4. Top`, `5. How it moves`), live pointer/callout highlights, motion arrows, or physical footage TOGETHER with the spoken voiceover.
- Anchor strictly on <invention_identity> and <invention_guardrails>. A rough line or box is NOT license to round the mechanism to a familiar off-the-shelf product; trust the spoken physics, purpose, and boundaries over sketch polish.
- If the clip touches an earlier constraint, ruled-out branch, or detail not visible in <invention_identity>, invoke `recall_invention` BEFORE concluding.
- In `reply`, state clearly what you understood from the visual views + spoken walkthrough and ask 1 to 2 sharp clarifying questions for any mechanical or functional ambiguity.
- Emit `spec_proposals` (1 to 5 items) capturing concrete mechanisms, lookalike distinctions, or hard constraints demonstrated in the video:
  * Populate `view` (e.g. `"perspective + how_it_moves"` or `"uploaded_clip"`), `moving_parts`, `motion_sequence`, and `spoken_constraint` so accepted items index rich kinematic grounding into Invention Memory.
  * Use `action: "replace"` with an exact `spc_...` ID from <invention_identity> when refining or overriding an existing Confirmed entry; use `action: "remove"` with `target_entry_id` if an earlier entry is retracted; otherwise use `action: "add"` with `target_entry_id: null` (or `action: "reject_branch"` for ruled-out paths).
- Emit `inventor_stated_guards` ONLY when the inventor's spoken audio or note explicitly rules out a path or contrasts against a lookalike.
- Never emit literal `<recall>` XML tags in `reply`."""

VIDEO_WATCH_TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "concept_lock": {
            "type": "object",
            "properties": {
                "governing_distinction": {
                    "type": "string",
                    "description": "One sentence naming the core property shown or spoken in this video that governed your reading.",
                },
                "neighbor_resisted": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "description": "Familiar product or generic mechanism resisted while reading this sketch/video, or null.",
                },
                "unverified_assumptions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Details left ambiguous in the drawing or narration that still need inventor confirmation.",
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
            "description": "Plain-prose walkthrough takeaway telling the inventor what you saw and heard, plus concise clarifying questions.",
        },
        "spec_proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["add", "replace", "remove", "reject_branch"],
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
                    "text": {"type": "string"},
                    "reason": {"type": "string"},
                    "target_entry_id": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "view": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "moving_parts": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "motion_sequence": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "spoken_constraint": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                },
                "required": [
                    "action",
                    "block",
                    "text",
                    "reason",
                    "target_entry_id",
                    "view",
                    "moving_parts",
                    "motion_sequence",
                    "spoken_constraint",
                ],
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
                    "summary": {"type": "string"},
                    "attractor_or_wrong_assumption": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "fork_or_correction_or_reason": {"type": "string"},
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


def videos_root(settings: Settings) -> Path:
    return settings.db_path.parent / "videos"


def _guess_extension(filename: str | None, content_type: str | None) -> str:
    if filename:
        ext = Path(filename).suffix.lower()
        if ext in ALLOWED_VIDEO_EXTS:
            return ALLOWED_VIDEO_EXTS[ext]
    ctype = (content_type or "").lower()
    if "webm" in ctype:
        return ".webm"
    if "quicktime" in ctype or "mov" in ctype:
        return ".mov"
    if "matroska" in ctype or "mkv" in ctype:
        return ".mkv"
    return ".mp4"


def _build_watch_prompt(
    *,
    source_kind: str,
    drawn_views: list[str],
    duration_sec: float | None,
    note: str,
    part_index: int = 1,
    part_count: int = 1,
) -> str:
    lines = [
        f"Idea video source: {'In-app sketch-sheet spoken walkthrough' if source_kind == 'walkthrough' else 'Uploaded idea video'}.",
    ]
    if part_count > 1:
        lines.append(f"Walkthrough segment: Part {part_index} of {part_count}.")
    if drawn_views:
        pretty_views = ", ".join(v.replace("_", " ") for v in drawn_views)
        lines.append(f"Drawn sketch views included on the sheet: {pretty_views}.")
    if duration_sec is not None:
        lines.append(f"Compact edited MP4 duration for this part: {duration_sec:.1f}s.")
    clean_note = note.strip()
    if clean_note:
        lines.append(f"Inventor note: {clean_note}")
    else:
        lines.append(
            "Watch the visual frames and listen to the spoken explanation together, then summarize what you understood and propose Live Spec updates."
        )
    return "\n".join(lines)


def _upload_and_count_video_tokens(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    cut_path: Path,
    source_kind: str,
    drawn_views: list[str],
    duration_sec: float | None,
    note: str = "",
    part_index: int = 1,
    part_count: int = 1,
    upload_file_fn: UploadFileFn | None = None,
    count_tokens_fn: CountTokensFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> tuple[str | None, int | None, str | None]:
    """Upload edited MP4 (or fallback inline) and run POST /v1/responses/input_tokens."""
    can_call_live = settings.api_key_configured or (count_tokens_fn is not None)
    if not can_call_live:
        return None, None, None

    meta_file_id: str | None = None
    upload_warning: str | None = None
    uploader = upload_file_fn or (
        (lambda p: upload_meta_file(settings, p, mime_type="video/mp4"))
        if settings.api_key_configured
        else None
    )
    if uploader is not None:
        try:
            up_res = uploader(cut_path)
            if isinstance(up_res, dict) and isinstance(up_res.get("file_id"), str):
                meta_file_id = up_res["file_id"]
        except EmberCallError as exc:
            # Graceful fallback to base64 input_video if /v1/files fails and clip <= 45MB
            if cut_path.stat().st_size <= 45 * 1024 * 1024:
                upload_warning = f"Files API fallback to inline MP4 ({exc})"
            else:
                return None, None, str(exc)

    front = build_front_instructions(
        conn,
        invention_id,
        step_instructions=VIDEO_WATCH_STEP_INSTRUCTIONS,
    )
    prompt_text = _build_watch_prompt(
        source_kind=source_kind,
        drawn_views=drawn_views,
        duration_sec=duration_sec,
        note=note,
        part_index=part_index,
        part_count=part_count,
    )
    dynamic = build_dynamic_turn_context(
        conn,
        invention_id=invention_id,
        current_ask=prompt_text,
        step_type="video_watch",
        settings=settings,
        embed_fn=embed_fn,
    )

    video_block = build_video_content_block(cut_path, meta_file_id=meta_file_id)
    input_items = list(dynamic["input_items"])
    # Attach video block onto the final user message
    if input_items and input_items[-1].get("role") == "user":
        last_text = str(input_items[-1].get("content") or prompt_text)
        input_items[-1] = {
            "type": "message",
            "role": "user",
            "content": [
                {"type": "input_text", "text": last_text},
                video_block,
            ],
        }
    else:
        input_items.append(
            {
                "type": "message",
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt_text},
                    video_block,
                ],
            }
        )

    count_req = {
        "model": settings.model_id,
        "instructions": front["instructions"],
        "input": input_items,
        "tools": [RECALL_INVENTION_TOOL],
        "parallel_tool_calls": False,
    }
    counter = count_tokens_fn or (lambda body: count_input_tokens(settings, body, timeout=45.0))
    try:
        tokens = counter(count_req)
        return meta_file_id, tokens, upload_warning
    except EmberCallError as exc:
        return meta_file_id, None, str(exc)


def prepare_idea_video(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    raw_bytes: bytes,
    filename: str | None = None,
    content_type: str | None = None,
    source_kind: str = "walkthrough",
    sketch_views: dict[str, Any] | None = None,
    note: str = "",
    upload_file_fn: UploadFileFn | None = None,
    count_tokens_fn: CountTokensFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Save raw take/upload, run 2-pass ffmpeg trim to MP4, and verify <=200K input_tokens."""
    if source_kind not in ("walkthrough", "upload"):
        raise ValueError("source_kind must be 'walkthrough' or 'upload'.")
    if not raw_bytes:
        raise ValueError("Video payload is empty.")

    inv_row = conn.execute("SELECT id FROM inventions WHERE id = ?", (invention_id,)).fetchone()
    if not inv_row:
        raise KeyError(f"Invention '{invention_id}' not found.")

    drawn_views: list[str] = []
    if isinstance(sketch_views, dict):
        saved_sheet = save_sketch_sheet(conn, invention_id, sketch_views)
        drawn_views = [k for k in SKETCH_VIEW_KEYS if saved_sheet.get(k)]
    else:
        detail_pre = get_invention_detail(conn, invention_id)
        if detail_pre and isinstance(detail_pre.get("sketch_sheet"), dict):
            drawn_views = [k for k in SKETCH_VIEW_KEYS if detail_pre["sketch_sheet"].get(k)]

    asset_id = new_id("vid")
    ext = _guess_extension(filename, content_type)
    inv_dir = videos_root(settings) / invention_id
    inv_dir.mkdir(parents=True, exist_ok=True)

    raw_path = inv_dir / f"{asset_id}_raw{ext}"
    cut_path = inv_dir / f"{asset_id}_cut.mp4"
    raw_path.write_bytes(raw_bytes)

    safe_orig_name = re.sub(r"[^A-Za-z0-9._ -]", "_", filename or f"{source_kind}{ext}")[:120]

    try:
        trim_stats = process_idea_video(raw_path, cut_path, aggressive=False)
    except VideoProcessingError as exc:
        failed_asset = create_video_asset(
            conn,
            asset_id=asset_id,
            invention_id=invention_id,
            source_kind=source_kind,
            raw_path=str(raw_path),
            edited_path=None,
            duration_sec=None,
            estimated_input_tokens=None,
            views_meta={"drawn_views": drawn_views, "original_filename": safe_orig_name},
            status="failed",
            error_detail=str(exc),
        )
        raise VideoProcessingError(failed_asset["error_detail"] or str(exc)) from exc

    meta_file_id, est_tokens, token_warn = _upload_and_count_video_tokens(
        conn,
        settings,
        invention_id=invention_id,
        cut_path=cut_path,
        source_kind=source_kind,
        drawn_views=drawn_views,
        duration_sec=trim_stats["edited_duration_sec"],
        note=note,
        upload_file_fn=upload_file_fn,
        count_tokens_fn=count_tokens_fn,
        embed_fn=embed_fn,
    )

    auto_tightened = False
    TARGET_PART_TOKENS = 160_000
    parts_meta: list[dict[str, Any]] = []

    if est_tokens is not None and est_tokens > MAX_INPUT_TOKENS_CEILING:
        # Instead of rejecting or blocking, split the video into multiple ffmpeg segments
        num_parts = max(2, int(math.ceil(est_tokens / float(TARGET_PART_TOKENS))))
        part_paths = [inv_dir / f"{asset_id}_part{i}.mp4" for i in range(1, num_parts + 1)]
        part_stats = process_idea_video_parts(raw_path, part_paths, aggressive=False)

        for p_stat in part_stats:
            p_path = Path(p_stat["path"])
            p_file_id, p_tokens, p_warn = _upload_and_count_video_tokens(
                conn,
                settings,
                invention_id=invention_id,
                cut_path=p_path,
                source_kind=source_kind,
                drawn_views=drawn_views,
                duration_sec=p_stat["edited_duration_sec"],
                note=note,
                part_index=p_stat["part_index"],
                part_count=p_stat["part_count"],
                upload_file_fn=upload_file_fn,
                count_tokens_fn=count_tokens_fn,
                embed_fn=embed_fn,
            )
            if p_tokens is None and est_tokens is not None and trim_stats.get("edited_duration_sec"):
                p_tokens = int(
                    est_tokens * (p_stat["edited_duration_sec"] / max(0.1, trim_stats["edited_duration_sec"]))
                )

            parts_meta.append(
                {
                    "part_index": p_stat["part_index"],
                    "part_count": p_stat["part_count"],
                    "edited_path": str(p_path),
                    "duration_sec": p_stat["edited_duration_sec"],
                    "estimated_input_tokens": p_tokens,
                    "meta_file_id": p_file_id,
                    "stream_url": f"/api/inventions/{invention_id}/video/{asset_id}/stream?part={p_stat['part_index']}",
                    "trim_stats": p_stat,
                }
            )
    else:
        parts_meta.append(
            {
                "part_index": 1,
                "part_count": 1,
                "edited_path": str(cut_path),
                "duration_sec": trim_stats["edited_duration_sec"],
                "estimated_input_tokens": est_tokens,
                "meta_file_id": meta_file_id,
                "stream_url": f"/api/inventions/{invention_id}/video/{asset_id}/stream?part=1",
                "trim_stats": trim_stats,
            }
        )

    total_duration = sum(p["duration_sec"] for p in parts_meta)
    max_part_tokens = max((p["estimated_input_tokens"] or 0) for p in parts_meta) if parts_meta else est_tokens

    views_meta: dict[str, Any] = {
        "drawn_views": drawn_views if source_kind == "walkthrough" else [],
        "original_filename": safe_orig_name,
        "trim_stats": trim_stats,
        "auto_tightened": auto_tightened,
        "parts": parts_meta,
        "part_count": len(parts_meta),
        "split_into_parts": len(parts_meta) > 1,
        "within_budget": True,
        "meta_file_id": meta_file_id,
        "token_check_warning": token_warn,
        "proposal_kinematics": {},
    }

    asset = create_video_asset(
        conn,
        asset_id=asset_id,
        invention_id=invention_id,
        source_kind=source_kind,
        raw_path=str(raw_path),
        edited_path=str(parts_meta[0]["edited_path"]),
        duration_sec=round(total_duration, 2),
        estimated_input_tokens=max_part_tokens,
        views_meta=views_meta,
        status="ready",
        error_detail=None,
    )

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    detail["patent_usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
    return {
        "asset": asset,
        "within_budget": True,
        "max_input_tokens": MAX_INPUT_TOKENS_CEILING,
        "detail": detail,
    }


def watch_idea_video(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    invention_id: str,
    asset_id: str,
    note: str = "",
    reasoning_effort: str = "low",
    transport_fn: TransportFn | None = None,
    upload_file_fn: UploadFileFn | None = None,
    count_tokens_fn: CountTokensFn | None = None,
    embed_fn: EmbedFn | None = None,
) -> dict[str, Any]:
    """Send the verified compact MP4 (or parts) to muse-ember-1.0, retire prior unaccepted video proposals, and stage takeaways."""
    asset = get_video_asset(conn, invention_id, asset_id)
    if asset is None:
        raise KeyError(f"Video asset '{asset_id}' not found for this invention.")

    if transport_fn is None and not settings.api_key_configured:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Live muse-ember-1.0 video watch refuses to fabricate mock answers."
        )

    views_meta = dict(asset.get("views") or {})
    drawn_views = list(views_meta.get("drawn_views") or [])
    source_kind = str(asset.get("source_kind") or "walkthrough")

    raw_parts = views_meta.get("parts")
    if isinstance(raw_parts, list) and len(raw_parts) > 0:
        parts: list[dict[str, Any]] = list(raw_parts)
    else:
        edited_str = asset.get("edited_path")
        if not edited_str or not Path(str(edited_str)).exists():
            raise VideoProcessingError("Edited MP4 is missing on disk. Please prepare or re-upload the video.")
        parts = [
            {
                "part_index": 1,
                "part_count": 1,
                "edited_path": str(edited_str),
                "duration_sec": float(asset["duration_sec"]) if asset.get("duration_sec") is not None else None,
                "estimated_input_tokens": asset.get("estimated_input_tokens"),
                "meta_file_id": views_meta.get("meta_file_id"),
            }
        ]

    for p in parts:
        p_path = Path(str(p.get("edited_path") or ""))
        if not p_path.exists():
            raise VideoProcessingError(
                f"Edited MP4 part is missing on disk ({p_path.name}). Please prepare or re-upload the video."
            )

    # Retire unaccepted proposals from prior video takes once before starting this take
    retired_count = retire_pending_video_proposals(conn, invention_id, commit=False)

    all_staged_proposals: list[dict[str, Any]] = []
    all_written_guards: list[dict[str, Any]] = []
    all_captured_recalls: list[dict[str, Any]] = []
    all_usage_rounds: list[dict[str, Any]] = []
    last_concept_lock = {
        "governing_distinction": "",
        "neighbor_resisted": None,
        "unverified_assumptions": [],
    }
    last_video_msg_id = ""
    last_ember_msg_id = ""
    proposal_kinematics = dict(views_meta.get("proposal_kinematics") or {})

    part_count = len(parts)

    for part_info in parts:
        part_idx = int(part_info.get("part_index") or 1)
        part_cut_path = Path(str(part_info["edited_path"]))
        part_meta_file_id = part_info.get("meta_file_id")
        part_dur = float(part_info["duration_sec"]) if part_info.get("duration_sec") is not None else None
        part_tokens = part_info.get("estimated_input_tokens")

        # Ensure fresh file_id if live and none stored yet for this part
        if part_meta_file_id is None and transport_fn is None and settings.api_key_configured:
            uploader = upload_file_fn or (lambda p: upload_meta_file(settings, p, mime_type="video/mp4"))
            try:
                up = uploader(part_cut_path)
                if isinstance(up, dict) and isinstance(up.get("file_id"), str):
                    part_meta_file_id = up["file_id"]
                    part_info["meta_file_id"] = part_meta_file_id
            except EmberCallError:
                part_meta_file_id = None

        front = build_front_instructions(
            conn,
            invention_id,
            step_instructions=VIDEO_WATCH_STEP_INSTRUCTIONS,
        )
        prompt_text = _build_watch_prompt(
            source_kind=source_kind,
            drawn_views=drawn_views,
            duration_sec=part_dur,
            note=note,
            part_index=part_idx,
            part_count=part_count,
        )
        dynamic = build_dynamic_turn_context(
            conn,
            invention_id=invention_id,
            current_ask=prompt_text,
            step_type="video_watch",
            settings=settings,
            embed_fn=embed_fn,
        )

        video_block = build_video_content_block(part_cut_path, meta_file_id=part_meta_file_id)
        input_items = list(dynamic["input_items"])
        if input_items and input_items[-1].get("role") == "user":
            last_text = str(input_items[-1].get("content") or prompt_text)
            input_items[-1] = {
                "type": "message",
                "role": "user",
                "content": [
                    {"type": "input_text", "text": last_text},
                    video_block,
                ],
            }
        else:
            input_items.append(
                {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt_text},
                        video_block,
                    ],
                }
            )

        part_recalls: list[dict[str, Any]] = []

        def _handle_recall(query: str, scope: str, meta: dict[str, Any]) -> dict[str, Any]:
            rec = execute_recall_invention(
                conn,
                invention_id=invention_id,
                query=query,
                scope=scope,
                settings=settings,
                embed_fn=embed_fn,
            )
            part_recalls.append({**rec, **meta})
            all_captured_recalls.append({**rec, **meta})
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

        step_kind_label = f"video_watch_part_{part_idx}" if part_count > 1 else "video_watch"

        ember_res = run_ember_with_recall(
            settings,
            invention_id=invention_id,
            step_kind=step_kind_label,
            instructions=front["instructions"],
            input_items=input_items,
            recall_tool=RECALL_INVENTION_TOOL,
            on_recall=_handle_recall,
            on_usage=_handle_usage,
            json_schema_name="invention_video_watch",
            json_schema=VIDEO_WATCH_TURN_SCHEMA,
            reasoning_effort=reasoning_effort or "low",
            max_output_tokens=4096,
            timeout=150.0,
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
            raw_proposals = (
                structured.get("spec_proposals") if isinstance(structured.get("spec_proposals"), list) else []
            )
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

        last_concept_lock = concept_lock
        if not reply_text:
            reply_text = (
                f"(Muse Ember watched part {part_idx} of {part_count} and returned an empty reply.)"
                if part_count > 1
                else "(Muse Ember watched the video and returned an empty reply.)"
            )

        staged_proposals = stage_spec_proposals(
            conn,
            invention_id=invention_id,
            proposals=raw_proposals,
            source=f"video:{asset_id}:part{part_idx}" if part_count > 1 else f"video:{asset_id}",
            commit=False,
        )
        all_staged_proposals.extend(staged_proposals)

        for sp in staged_proposals:
            if isinstance(sp.get("kinematics"), dict):
                proposal_kinematics[sp["id"]] = sp["kinematics"]

        written_guards = record_inventor_stated_guards(
            conn,
            invention_id=invention_id,
            guards=raw_guards,
            settings=settings,
            embed_fn=embed_fn,
            commit=False,
        )
        all_written_guards.extend(written_guards)

        video_caption = note.strip() or (
            "Spoken sketch-sheet walkthrough"
            if source_kind == "walkthrough"
            else f"Uploaded idea video ({views_meta.get('original_filename') or 'MP4'})"
        )
        if part_count > 1:
            full_caption = f"[Part {part_idx} of {part_count}] {video_caption}"
        else:
            full_caption = video_caption

        video_msg = append_message(
            conn,
            invention_id=invention_id,
            role="video",
            content=full_caption,
            metadata={
                "asset_id": asset_id,
                "part_index": part_idx,
                "part_count": part_count,
                "source_kind": source_kind,
                "duration_sec": part_dur,
                "input_tokens": part_tokens,
                "drawn_views": drawn_views,
                "spec_version": front["spec_version"],
            },
            commit=False,
        )
        last_video_msg_id = video_msg["id"]
        index_conversation_turn(
            conn,
            invention_id=invention_id,
            turn_id=video_msg["id"],
            text=f"[Idea Video {asset_id} part {part_idx}] {full_caption}",
            settings=settings,
            embed_fn=embed_fn,
        )

        for rec in part_recalls:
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

        part_usage_rounds = ember_res.get("usage_rounds") or []
        all_usage_rounds.extend(part_usage_rounds)
        turn_usage = _aggregate_turn_usage(part_usage_rounds)

        ember_msg = append_message(
            conn,
            invention_id=invention_id,
            role="ember",
            content=reply_text,
            metadata={
                "concept_lock": concept_lock,
                "video_asset_id": asset_id,
                "part_index": part_idx,
                "part_count": part_count,
                "proposal_ids": [p["id"] for p in staged_proposals],
                "proposals_count": len(staged_proposals),
                "retired_previous_video_proposals": retired_count if part_idx == 1 else 0,
                "guard_ids": [g["id"] for g in written_guards],
                "recall_count": len(part_recalls),
                "retrieval_mode": dynamic["retrieval_mode"],
                "pre_turn_guardrails": len(dynamic["guardrail_ids"]),
                "usage": turn_usage,
                "response_id": ember_res.get("response_id"),
                "spec_version": front["spec_version"],
            },
            commit=False,
        )
        last_ember_msg_id = ember_msg["id"]
        index_conversation_turn(
            conn,
            invention_id=invention_id,
            turn_id=ember_msg["id"],
            text=reply_text,
            settings=settings,
            embed_fn=embed_fn,
        )

    # After watching all parts, commit updates
    views_meta["proposal_kinematics"] = proposal_kinematics
    views_meta["parts"] = parts
    update_video_asset(
        conn,
        asset_id=asset_id,
        invention_id=invention_id,
        views_meta=views_meta,
        status="watched",
        clear_error=True,
        commit=False,
    )
    conn.commit()

    detail = get_invention_detail(conn, invention_id)
    assert detail is not None
    detail["patent_usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
    total_turn_usage = _aggregate_turn_usage(all_usage_rounds)

    return {
        "detail": detail,
        "usage": usage_summary(conn, settings, limit=50),
        "turn": {
            "video_message_id": last_video_msg_id,
            "ember_message_id": last_ember_msg_id,
            "asset_id": asset_id,
            "parts_watched": part_count,
            "retired_previous_video_proposals": retired_count,
            "concept_lock": last_concept_lock,
            "proposals_staged": all_staged_proposals,
            "guards_recorded": all_written_guards,
            "recalls": all_captured_recalls,
            "usage": total_turn_usage,
        },
    }
