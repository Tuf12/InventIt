"""Live Muse Ember (muse-ember-1.0) client on POST /v1/responses with encrypted reasoning replay."""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from inventit.config import Settings

PROBE_INPUT = "Reply with the single word pong."
MAX_INPUT_TOKENS_CEILING = 200_000
MAX_RECALLS_PER_TURN = 3
VALID_REASONING_EFFORTS = frozenset({"minimal", "low", "medium", "high", "xhigh", "max"})

_RECALL_TAG_PAIR_RE = re.compile(
    r"<recall(?:\s+scope=[\"']([^\"']+)[\"'])?\s*>(.*?)</recall>",
    re.IGNORECASE | re.DOTALL,
)
_RECALL_TAG_STRAY_RE = re.compile(r"</?recall[^>]*>", re.IGNORECASE)


class EmberKeyMissingError(RuntimeError):
    """Raised when MODEL_API_KEY is missing. Refuses without fabricating output."""


class EmberInputTooLargeError(RuntimeError):
    """Raised when preflight input_tokens exceeds the 200K standard-tier ceiling."""


class EmberCallError(RuntimeError):
    """Raised when an upstream Meta Model API call fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


TransportFn = Callable[[dict[str, Any]], dict[str, Any]]
RecallCallbackFn = Callable[[str, str, dict[str, Any]], dict[str, Any]]
UsageCallbackFn = Callable[[dict[str, Any]], dict[str, Any]]


def ember_status(settings: Settings) -> dict[str, Any]:
    if not settings.api_key_configured:
        blocker = "MODEL_API_KEY is not configured in environment or .env. Calls stay refused."
    else:
        blocker = None
    return {
        "model": settings.model_id,
        "api_key_configured": settings.api_key_configured,
        "spend_warn_usd": settings.spend_warn_usd,
        "blocker": blocker,
    }


def extract_usage_counts(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract exact token counts from a /v1/responses payload. Missing fields stay None (never guessed)."""
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    details_out = (
        usage.get("output_tokens_details")
        if isinstance(usage.get("output_tokens_details"), dict)
        else {}
    )
    details_in = (
        usage.get("input_tokens_details")
        if isinstance(usage.get("input_tokens_details"), dict)
        else {}
    )
    if not details_in and isinstance(usage.get("prompt_tokens_details"), dict):
        details_in = usage["prompt_tokens_details"]
    if not details_out and isinstance(usage.get("completion_tokens_details"), dict):
        details_out = usage["completion_tokens_details"]

    def pick_int(*keys: str, source: dict[str, Any]) -> int | None:
        for key in keys:
            val = source.get(key)
            if isinstance(val, bool):
                continue
            if isinstance(val, int):
                return val
        return None

    return {
        "response_id": payload.get("id") if isinstance(payload.get("id"), str) else None,
        "model": str(payload.get("model") or "muse-ember-1.0"),
        "input_tokens": pick_int("input_tokens", "prompt_tokens", source=usage),
        "cached_tokens": pick_int("cached_tokens", source=details_in),
        "output_tokens": pick_int("output_tokens", "completion_tokens", source=usage),
        "reasoning_tokens": pick_int("reasoning_tokens", source=details_out),
    }


def _usage(payload: dict[str, Any]) -> dict[str, Any]:
    """Human-readable usage dictionary for python -m inventit.probe."""
    counts = extract_usage_counts(payload)
    return {
        "model": payload.get("model") or "unknown",
        "input_tokens": counts["input_tokens"] if counts["input_tokens"] is not None else "unknown",
        "cached_tokens": counts["cached_tokens"] if counts["cached_tokens"] is not None else "unknown",
        "output_tokens": counts["output_tokens"] if counts["output_tokens"] is not None else "unknown",
        "reasoning_tokens": counts["reasoning_tokens"] if counts["reasoning_tokens"] is not None else "unknown",
    }


def _require_api_key(settings: Settings) -> str:
    api_key = os.environ.get("MODEL_API_KEY", "").strip()
    if not settings.api_key_configured or not api_key:
        raise EmberKeyMissingError(
            "MODEL_API_KEY is not configured in environment or .env. "
            "Live muse-ember-1.0 calls stay refused without fabricating output."
        )
    return api_key


def post_meta_json(
    settings: Settings,
    endpoint_path: str,
    body: dict[str, Any],
    *,
    timeout: float = 90.0,
) -> dict[str, Any]:
    """Execute a live POST against the Meta Model API."""
    api_key = _require_api_key(settings)
    url = settings.meta_base_url.rstrip("/") + "/" + endpoint_path.lstrip("/")
    raw = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=raw,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise EmberCallError("Meta Model API returned a non-object JSON payload.")
            return parsed
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise EmberCallError(
            f"Meta Model API HTTP {exc.code}: {detail}",
            status_code=exc.code,
        ) from exc
    except urllib.error.URLError as exc:
        raise EmberCallError(f"Meta Model API connection failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise EmberCallError("Meta Model API request timed out.") from exc
    except json.JSONDecodeError as exc:
        raise EmberCallError(f"Meta Model API returned invalid JSON: {exc}") from exc


def upload_meta_file(
    settings: Settings,
    file_path: Path,
    *,
    mime_type: str = "video/mp4",
    expire_seconds: int = 86400,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Upload a local media file via POST /v1/files (purpose=user_data) and return its file_id."""
    api_key = _require_api_key(settings)
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise EmberCallError("Cannot upload empty or missing media file to Meta Files API.")

    boundary = f"----InventItBoundary{uuid.uuid4().hex}"
    crlf = b"\r\n"
    fields = [
        ("purpose", "user_data"),
        ("expires_after[anchor]", "created_at"),
        ("expires_after[seconds]", str(max(3600, int(expire_seconds)))),
    ]
    chunks: list[bytes] = []
    for field_name, field_value in fields:
        chunks.extend(
            [
                f"--{boundary}".encode("ascii"),
                f'Content-Disposition: form-data; name="{field_name}"'.encode("utf-8"),
                b"",
                field_value.encode("utf-8"),
            ]
        )

    safe_name = re.sub(r'[^A-Za-z0-9._-]', "_", file_path.name) or "walkthrough.mp4"
    file_bytes = file_path.read_bytes()
    chunks.extend(
        [
            f"--{boundary}".encode("ascii"),
            f'Content-Disposition: form-data; name="file"; filename="{safe_name}"'.encode("utf-8"),
            f"Content-Type: {mime_type}".encode("ascii"),
            b"",
            file_bytes,
            f"--{boundary}--".encode("ascii"),
            b"",
        ]
    )
    raw_body = crlf.join(chunks)

    url = settings.meta_base_url.rstrip("/") + "/files"
    request = urllib.request.Request(
        url,
        data=raw_body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            parsed = json.loads(response.read().decode("utf-8"))
            if not isinstance(parsed, dict) or not isinstance(parsed.get("id"), str):
                raise EmberCallError("Meta Files API response did not include a valid file id.")
            return {
                "file_id": parsed["id"],
                "bytes": parsed.get("bytes") if isinstance(parsed.get("bytes"), int) else len(file_bytes),
                "filename": parsed.get("filename") or safe_name,
            }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise EmberCallError(
            f"Meta Files API HTTP {exc.code}: {detail}",
            status_code=exc.code,
        ) from exc
    except urllib.error.URLError as exc:
        raise EmberCallError(f"Meta Files API connection failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise EmberCallError("Meta Files API upload timed out.") from exc
    except json.JSONDecodeError as exc:
        raise EmberCallError(f"Meta Files API returned invalid JSON: {exc}") from exc


def build_video_content_block(
    mp4_path: Path,
    *,
    meta_file_id: str | None = None,
) -> dict[str, Any]:
    """Build the /v1/responses user content block for an MP4 walkthrough."""
    if meta_file_id:
        return {
            "type": "input_file",
            "file_id": meta_file_id,
        }
    b64 = base64.b64encode(mp4_path.read_bytes()).decode("ascii")
    return {
        "type": "input_video",
        "video_url": f"data:video/mp4;base64,{b64}",
    }


def count_input_tokens(
    settings: Settings,
    request_body: dict[str, Any],
    *,
    timeout: float = 20.0,
) -> int | None:
    """Count exact rendered input tokens via POST /v1/responses/input_tokens."""
    supported_keys = ("model", "instructions", "input", "tools", "parallel_tool_calls", "previous_response_id")
    count_body = {k: request_body[k] for k in supported_keys if k in request_body}
    count_body.setdefault("model", settings.model_id)
    payload = post_meta_json(settings, "/responses/input_tokens", count_body, timeout=timeout)
    tok = payload.get("input_tokens")
    return int(tok) if isinstance(tok, int) and not isinstance(tok, bool) else None


def probe_ember(settings: Settings, *, timeout: float = 60.0) -> dict[str, Any]:
    """Send one short live request to /v1/responses, or report why it was not sent.

    Does not guess token counts. Missing usage fields stay unknown.
    """
    status = ember_status(settings)
    if not settings.api_key_configured:
        return {"ok": False, "called": False, **status}

    body = {
        "model": settings.model_id,
        "input": PROBE_INPUT,
        "reasoning": {"effort": "minimal"},
        "max_output_tokens": 64,
    }
    try:
        payload = post_meta_json(settings, "/responses", body, timeout=timeout)
    except EmberCallError as exc:
        out: dict[str, Any] = {
            "ok": False,
            "called": True,
            "error": str(exc),
            **status,
        }
        if exc.status_code is not None:
            out["status_code"] = exc.status_code
        return out

    text = extract_output_text(payload)
    return {
        "ok": True,
        "called": True,
        "status_code": 200,
        "output_text": text,
        "usage": _usage(payload),
        **{key: value for key, value in status.items() if key != "blocker"},
        "blocker": None,
    }


def extract_output_text(payload: Any) -> str:
    """Extract concatenated assistant output_text from a /v1/responses payload."""
    if not isinstance(payload, dict):
        return ""
    if isinstance(payload.get("output_text"), str) and payload["output_text"].strip():
        return payload["output_text"].strip()
    chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") not in (None, "message"):
            continue
        for part in item.get("content") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                chunks.append(part["text"])
    return "".join(chunks).strip()


def extract_and_strip_recall_tags(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Strip any literal <recall>...</recall> XML tags from text and return (cleaned_text, [(query, scope), ...])."""
    extracted: list[tuple[str, str]] = []
    for match in _RECALL_TAG_PAIR_RE.finditer(text or ""):
        raw_scope = (match.group(1) or "all_invention").strip()
        raw_query = (match.group(2) or "").strip()
        if raw_query:
            extracted.append((raw_query, raw_scope))

    cleaned = _RECALL_TAG_PAIR_RE.sub("", text or "")
    cleaned = _RECALL_TAG_STRAY_RE.sub("", cleaned)
    # Collapse excess blank lines left behind by stripped tags
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, extracted


def _parse_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Fallback if wrapped in markdown code fence
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        try:
            obj = json.loads(fence_match.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def extract_web_search_grounding(payload: Any) -> dict[str, Any]:
    """Extract server-verified web_search_call results and url_citation annotations from /v1/responses."""
    if not isinstance(payload, dict):
        return {"search_call_count": 0, "sources": []}

    search_calls = 0
    seen_urls: dict[str, dict[str, str]] = {}

    def _record_source(url: Any, title: Any = "", snippet: Any = "", kind: str = "search_result") -> None:
        raw_url = str(url or "").strip()
        if not raw_url.startswith(("http://", "https://")):
            return
        clean_title = str(title or "").strip()
        clean_snippet = str(snippet or "").strip()
        existing = seen_urls.get(raw_url)
        if existing is None:
            seen_urls[raw_url] = {
                "url": raw_url,
                "title": clean_title,
                "snippet": clean_snippet,
                "grounding_kind": kind,
            }
        else:
            if clean_title and not existing["title"]:
                existing["title"] = clean_title
            if clean_snippet and not existing["snippet"]:
                existing["snippet"] = clean_snippet
            if kind == "url_citation":
                existing["grounding_kind"] = "url_citation"

    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "web_search_call":
            search_calls += 1
            for res in item.get("results") or []:
                if isinstance(res, dict):
                    _record_source(
                        res.get("url"),
                        res.get("title"),
                        res.get("snippet"),
                        kind="web_search_result",
                    )
        elif itype in (None, "message"):
            for part in item.get("content") or []:
                if not isinstance(part, dict):
                    continue
                for ann in part.get("annotations") or []:
                    if isinstance(ann, dict) and ann.get("type") == "url_citation":
                        _record_source(
                            ann.get("url"),
                            ann.get("title"),
                            "",
                            kind="url_citation",
                        )

    return {
        "search_call_count": search_calls,
        "sources": list(seen_urls.values()),
    }


def _build_replay_reasoning_items(output_items: list[Any]) -> tuple[list[dict[str, Any]], bool]:
    """Extract reasoning output items with encrypted_content for stateless /v1/responses replay."""
    replay_items: list[dict[str, Any]] = []
    saw_encrypted = False
    for item in output_items:
        if not isinstance(item, dict) or item.get("type") != "reasoning":
            continue
        replayed: dict[str, Any] = {
            "type": "reasoning",
            "summary": item.get("summary") if isinstance(item.get("summary"), list) else [],
        }
        if isinstance(item.get("id"), str) and item["id"]:
            replayed["id"] = item["id"]
        if isinstance(item.get("encrypted_content"), str) and item["encrypted_content"]:
            replayed["encrypted_content"] = item["encrypted_content"]
            saw_encrypted = True
        replay_items.append(replayed)
    return replay_items, saw_encrypted


def run_ember_with_recall(
    settings: Settings,
    *,
    invention_id: str,
    step_kind: str,
    instructions: str,
    input_items: list[dict[str, Any]],
    recall_tool: dict[str, Any],
    on_recall: RecallCallbackFn,
    on_usage: UsageCallbackFn,
    json_schema_name: str | None = None,
    json_schema: dict[str, Any] | None = None,
    extra_tools: list[dict[str, Any]] | None = None,
    reasoning_effort: str = "medium",
    max_output_tokens: int = 4096,
    max_recalls: int = MAX_RECALLS_PER_TURN,
    timeout: float = 90.0,
    transport_fn: TransportFn | None = None,
) -> dict[str, Any]:
    """Run muse-ember-1.0 on POST /v1/responses with encrypted reasoning replay and max-3 recall_invention loop."""
    if transport_fn is None:
        _require_api_key(settings)

    effort = reasoning_effort if reasoning_effort in VALID_REASONING_EFFORTS else "medium"
    send_fn: TransportFn = (
        transport_fn
        if transport_fn is not None
        else lambda body: post_meta_json(settings, "/responses", body, timeout=timeout)
    )

    conversation_input: list[dict[str, Any]] = list(input_items)
    recall_count = 0
    usage_records: list[dict[str, Any]] = []
    recall_events: list[dict[str, Any]] = []
    web_search_calls_total = 0
    grounded_sources_map: dict[str, dict[str, str]] = {}
    last_payload: dict[str, Any] = {}

    has_web_search = any(
        isinstance(t, dict) and t.get("type") == "web_search"
        for t in (extra_tools or [])
    )

    # Up to max_recalls tool rounds + 1 final concluding round
    for round_index in range(max_recalls + 2):
        allow_recall = recall_count < max_recalls
        active_tools: list[dict[str, Any]] = []
        if extra_tools:
            active_tools.extend(extra_tools)
        if allow_recall:
            active_tools.append(recall_tool)

        include_fields = ["reasoning.encrypted_content"]
        if has_web_search:
            include_fields.append("web_search_call.results")

        body: dict[str, Any] = {
            "model": settings.model_id,
            "instructions": instructions,
            "input": conversation_input,
            "include": include_fields,
            "reasoning": {"effort": effort},
            "max_output_tokens": max_output_tokens,
            "prompt_cache_key": f"inventit-{invention_id}",
        }
        if active_tools:
            # Meta Model API requires tool_choice="auto" when tools are provided;
            # omitting recall_tool after max_recalls enforces the hard cap cleanly without HTTP 400.
            body["tools"] = active_tools
            body["tool_choice"] = "auto"
            body["parallel_tool_calls"] = False

        if json_schema is not None and json_schema_name:
            body["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": json_schema_name,
                    "strict": True,
                    "schema": json_schema,
                }
            }

        round_step_kind = step_kind if round_index == 0 else f"{step_kind}_recall_{round_index}"
        try:
            payload = send_fn(body)
        except EmberCallError:
            on_usage(
                {
                    "invention_id": invention_id,
                    "step_kind": round_step_kind,
                    "model": settings.model_id,
                    "failed": True,
                }
            )
            raise

        last_payload = payload
        if has_web_search:
            grounding = extract_web_search_grounding(payload)
            web_search_calls_total += int(grounding["search_call_count"])
            for src in grounding["sources"]:
                u = src["url"]
                if u not in grounded_sources_map:
                    grounded_sources_map[u] = dict(src)
                else:
                    if src.get("title") and not grounded_sources_map[u].get("title"):
                        grounded_sources_map[u]["title"] = src["title"]
                    if src.get("snippet") and not grounded_sources_map[u].get("snippet"):
                        grounded_sources_map[u]["snippet"] = src["snippet"]
                    if src.get("grounding_kind") == "url_citation":
                        grounded_sources_map[u]["grounding_kind"] = "url_citation"

        counts = extract_usage_counts(payload)
        logged_usage = on_usage(
            {
                "invention_id": invention_id,
                "step_kind": round_step_kind,
                "model": counts["model"],
                "response_id": counts["response_id"],
                "input_tokens": counts["input_tokens"],
                "cached_tokens": counts["cached_tokens"],
                "output_tokens": counts["output_tokens"],
                "reasoning_tokens": counts["reasoning_tokens"],
                "failed": False,
            }
        )
        usage_records.append({**counts, **logged_usage})

        output_items = payload.get("output") if isinstance(payload.get("output"), list) else []
        function_calls = [
            item
            for item in output_items
            if isinstance(item, dict)
            and item.get("type") == "function_call"
            and item.get("name") == "recall_invention"
        ]

        if function_calls:
            reasoning_replay, encrypted_present = _build_replay_reasoning_items(output_items)
            conversation_input.extend(reasoning_replay)

            for fc in function_calls:
                call_id = str(fc.get("call_id") or f"call_{round_index}")[:64]
                raw_args = fc.get("arguments")
                if isinstance(raw_args, dict):
                    args_str = json.dumps(raw_args)
                    parsed_args = raw_args
                elif isinstance(raw_args, str):
                    args_str = raw_args
                    try:
                        parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                    except json.JSONDecodeError:
                        parsed_args = {}
                else:
                    args_str = "{}"
                    parsed_args = {}

                fc_replay: dict[str, Any] = {
                    "type": "function_call",
                    "call_id": call_id,
                    "name": "recall_invention",
                    "arguments": args_str,
                }
                if isinstance(fc.get("id"), str) and fc["id"]:
                    fc_replay["id"] = fc["id"]
                conversation_input.append(fc_replay)

                if recall_count < max_recalls:
                    recall_count += 1
                    q = str(parsed_args.get("query") or "").strip() if isinstance(parsed_args, dict) else ""
                    sc = (
                        str(parsed_args.get("scope") or "all_invention").strip()
                        if isinstance(parsed_args, dict)
                        else "all_invention"
                    )
                    recall_meta = {
                        "round": recall_count,
                        "call_id": call_id,
                        "response_id": counts["response_id"],
                        "encrypted_content_replayed": encrypted_present,
                    }
                    rec_out = on_recall(q, sc, recall_meta)
                    recall_events.append({**rec_out, **recall_meta})
                    tool_output_text = str(rec_out.get("tool_output") or "")
                else:
                    tool_output_text = (
                        "RECALL_CAP_REACHED: Maximum of 3 recall_invention calls reached for this turn. "
                        "Conclude using Confirmed Spec entries and keep unverified details explicit."
                    )

                conversation_input.append(
                    {
                        "type": "function_call_output",
                        "call_id": call_id,
                        "output": tool_output_text,
                    }
                )
            continue

        # No function_call items — inspect visible output
        raw_output_text = extract_output_text(payload)
        parsed_json = _parse_json_object(raw_output_text) if json_schema is not None else None

        # Fallback stream markup safety (docs/invention-memory.md Section 4.2 item 7):
        # If Ember emitted literal <recall>...</recall> tags instead of a function_call:
        if parsed_json is None:
            cleaned_raw, literal_recalls = extract_and_strip_recall_tags(raw_output_text)
            if literal_recalls and recall_count < max_recalls:
                reasoning_replay, encrypted_present = _build_replay_reasoning_items(output_items)
                conversation_input.extend(reasoning_replay)
                tag_outputs: list[str] = []
                for tag_q, tag_scope in literal_recalls:
                    if recall_count >= max_recalls:
                        break
                    recall_count += 1
                    recall_meta = {
                        "round": recall_count,
                        "call_id": f"literal_recall_{recall_count}",
                        "response_id": counts["response_id"],
                        "encrypted_content_replayed": encrypted_present,
                        "literal_tag_fallback": True,
                    }
                    rec_out = on_recall(tag_q, tag_scope, recall_meta)
                    recall_events.append({**rec_out, **recall_meta})
                    tag_outputs.append(str(rec_out.get("tool_output") or ""))

                if cleaned_raw:
                    conversation_input.append({"role": "assistant", "content": cleaned_raw})
                elif reasoning_replay:
                    conversation_input.append({"role": "assistant", "content": "(Recalling invention memory)"})
                conversation_input.append(
                    {
                        "role": "developer",
                        "content": (
                            "Local recall_invention result for your tag:\n"
                            + "\n\n".join(tag_outputs)
                            + "\n\nNow return the complete JSON response without any <recall> XML tags."
                        ),
                    }
                )
                continue

            return {
                "structured": None,
                "output_text": cleaned_raw,
                "recall_count": recall_count,
                "recalls": recall_events,
                "web_search_calls": web_search_calls_total,
                "grounded_sources": list(grounded_sources_map.values()),
                "usage_rounds": usage_records,
                "response_id": counts["response_id"],
            }

        # Valid JSON structured output: sanitize reply so literal <recall> tags never leak into chat
        if isinstance(parsed_json.get("reply"), str):
            clean_reply, inline_tags = extract_and_strip_recall_tags(parsed_json["reply"])
            parsed_json["reply"] = clean_reply
            if inline_tags and recall_count < max_recalls:
                _, encrypted_present = _build_replay_reasoning_items(output_items)
                for tag_q, tag_scope in inline_tags:
                    if recall_count >= max_recalls:
                        break
                    recall_count += 1
                    recall_meta = {
                        "round": recall_count,
                        "call_id": f"inline_recall_{recall_count}",
                        "response_id": counts["response_id"],
                        "encrypted_content_replayed": encrypted_present,
                        "literal_tag_fallback": True,
                    }
                    rec_out = on_recall(tag_q, tag_scope, recall_meta)
                    recall_events.append({**rec_out, **recall_meta})

        return {
            "structured": parsed_json,
            "output_text": raw_output_text,
            "recall_count": recall_count,
            "recalls": recall_events,
            "web_search_calls": web_search_calls_total,
            "grounded_sources": list(grounded_sources_map.values()),
            "usage_rounds": usage_records,
            "response_id": counts["response_id"],
        }

    # Safety return if loop hits ceiling
    fallback_text, _ = extract_and_strip_recall_tags(extract_output_text(last_payload))
    return {
        "structured": _parse_json_object(fallback_text) if json_schema is not None else None,
        "output_text": fallback_text,
        "recall_count": recall_count,
        "recalls": recall_events,
        "web_search_calls": web_search_calls_total,
        "grounded_sources": list(grounded_sources_map.values()),
        "usage_rounds": usage_records,
        "response_id": last_payload.get("id") if isinstance(last_payload, dict) else None,
    }
