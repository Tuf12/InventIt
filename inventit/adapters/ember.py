"""One live Ember call path on muse-ember-1.0."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from inventit.config import Settings

PROBE_INPUT = "Reply with the single word pong."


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


def _usage(payload: dict[str, Any]) -> dict[str, Any]:
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    details_out = usage.get("output_tokens_details") if isinstance(usage.get("output_tokens_details"), dict) else {}
    details_in = usage.get("input_tokens_details") if isinstance(usage.get("input_tokens_details"), dict) else {}

    def pick(*keys: str, source: dict[str, Any]) -> Any:
        for key in keys:
            if key in source and source[key] is not None:
                return source[key]
        return "unknown"

    return {
        "model": payload.get("model") or "unknown",
        "input_tokens": pick("input_tokens", "prompt_tokens", source=usage),
        "cached_tokens": pick("cached_tokens", source=details_in),
        "output_tokens": pick("output_tokens", "completion_tokens", source=usage),
        "reasoning_tokens": pick("reasoning_tokens", source=details_out),
    }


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
    raw = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        settings.meta_base_url.rstrip("/") + "/responses",
        data=raw,
        method="POST",
        headers={
            "Authorization": "Bearer " + os.environ.get("MODEL_API_KEY", ""),
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            code = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        return {
            "ok": False,
            "called": True,
            "status_code": exc.code,
            "error": detail,
            **status,
        }
    except urllib.error.URLError as exc:
        return {"ok": False, "called": True, "error": str(exc.reason), **status}

    text = _output_text(payload)
    return {
        "ok": True,
        "called": True,
        "status_code": code,
        "output_text": text,
        "usage": _usage(payload if isinstance(payload, dict) else {}),
        **{key: value for key, value in status.items() if key != "blocker"},
        "blocker": None,
    }


def _output_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    if isinstance(payload.get("output_text"), str):
        return payload["output_text"]
    chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                chunks.append(part["text"])
    return "".join(chunks).strip()
