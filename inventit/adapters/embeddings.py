"""Local embeddings adapter using Ollama nomic-embed-text (768-d)."""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from typing import Any

from inventit.config import Settings

EMBEDDING_DIM = 768
_OFFLINE_BACKOFF_SECONDS = 5.0
_last_offline_check: dict[str, float] = {}


def normalize_vector(vec: list[float]) -> list[float] | None:
    """L2-normalize a 768-d embedding vector so sqlite-vec L2 distance maps directly to cosine similarity."""
    if len(vec) != EMBEDDING_DIM:
        return None
    sq_sum = 0.0
    cleaned: list[float] = []
    for raw in vec:
        val = float(raw)
        if not math.isfinite(val):
            return None
        cleaned.append(val)
        sq_sum += val * val
    norm = math.sqrt(sq_sum)
    if norm <= 1e-12:
        return None
    return [x / norm for x in cleaned]


def cosine_similarity_from_l2(distance: float) -> float:
    """Convert sqlite-vec L2 distance between unit vectors into cosine similarity in [0.0, 1.0]."""
    d = max(0.0, float(distance))
    cos = 1.0 - 0.5 * (d * d)
    return max(0.0, min(1.0, cos))


def embeddings_status(settings: Settings, *, timeout: float = 1.5) -> dict[str, Any]:
    """Check whether local Ollama is running and has the embedding model pulled."""
    base_url = settings.ollama_base_url.rstrip("/")
    tags_url = f"{base_url}/api/tags"
    target_model = settings.embedding_model
    try:
        req = urllib.request.Request(tags_url, headers={"User-Agent": "inventit/0.1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            models = [item.get("name", "") for item in payload.get("models", []) if isinstance(item, dict)]
            target_base = target_model.split(":")[0]
            model_ready = any(m == target_model or m.startswith(f"{target_base}:") for m in models)
            _last_offline_check.pop(base_url, None)
            return {
                "available": True,
                "provider": "ollama",
                "base_url": settings.ollama_base_url,
                "model": target_model,
                "dimensions": EMBEDDING_DIM,
                "model_ready": model_ready,
                "available_models_count": len(models),
                "blocker": None
                if model_ready
                else f"Model '{target_model}' not found in Ollama. Run: ollama pull {target_model}",
            }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _last_offline_check[base_url] = time.monotonic()
        reason = getattr(exc, "reason", str(exc))
        return {
            "available": False,
            "provider": "ollama",
            "base_url": settings.ollama_base_url,
            "model": target_model,
            "dimensions": EMBEDDING_DIM,
            "model_ready": False,
            "available_models_count": 0,
            "blocker": (
                f"Ollama not reachable at {settings.ollama_base_url} ({reason}). "
                "Semantic vector search will degrade to FTS5 lexical recall."
            ),
        }


def reset_embedding_backoff() -> None:
    """Clear cached offline backoff timestamps (useful after starting Ollama or in tests)."""
    _last_offline_check.clear()


def embed_text(
    settings: Settings,
    text: str,
    *,
    timeout: float = 3.0,
) -> list[float] | None:
    """Generate a normalized 768-d embedding from local Ollama, or return None if unavailable.

    Never fabricates random/synthetic embeddings when Ollama is down.
    """
    cleaned = text.strip()
    if not cleaned:
        return None

    base_url = settings.ollama_base_url.rstrip("/")
    last_down = _last_offline_check.get(base_url)
    if last_down is not None and (time.monotonic() - last_down) < _OFFLINE_BACKOFF_SECONDS:
        return None

    embed_body = json.dumps({"model": settings.embedding_model, "input": cleaned}).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/embed",
        data=embed_body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "inventit/0.1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        _last_offline_check.pop(base_url, None)
        embeddings = payload.get("embeddings")
        if isinstance(embeddings, list) and embeddings and isinstance(embeddings[0], list):
            return normalize_vector(embeddings[0])
        if isinstance(payload.get("embedding"), list):
            return normalize_vector(payload["embedding"])
        return None
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            return None
        # Fallback for older Ollama servers using /api/embeddings
        legacy_body = json.dumps({"model": settings.embedding_model, "prompt": cleaned}).encode("utf-8")
        legacy_req = urllib.request.Request(
            f"{base_url}/api/embeddings",
            data=legacy_body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "inventit/0.1.0",
            },
        )
        try:
            with urllib.request.urlopen(legacy_req, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            _last_offline_check.pop(base_url, None)
            if isinstance(payload.get("embedding"), list):
                return normalize_vector(payload["embedding"])
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return None
        return None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        _last_offline_check[base_url] = time.monotonic()
        return None
