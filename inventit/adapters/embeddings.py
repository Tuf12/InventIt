"""Local embeddings adapter using Ollama nomic-embed-text."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from inventit.config import Settings


def embeddings_status(settings: Settings, *, timeout: float = 1.5) -> dict[str, Any]:
    """Check whether local Ollama is running and has the embedding model pulled."""
    tags_url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    target_model = settings.embedding_model
    try:
        req = urllib.request.Request(tags_url, headers={"User-Agent": "inventit/0.1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            models = [item.get("name", "") for item in payload.get("models", []) if isinstance(item, dict)]
            target_base = target_model.split(":")[0]
            model_ready = any(m == target_model or m.startswith(f"{target_base}:") for m in models)
            return {
                "available": True,
                "provider": "ollama",
                "base_url": settings.ollama_base_url,
                "model": target_model,
                "model_ready": model_ready,
                "available_models_count": len(models),
                "blocker": None if model_ready else f"Model '{target_model}' not found in Ollama. Run: ollama pull {target_model}",
            }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", str(exc))
        return {
            "available": False,
            "provider": "ollama",
            "base_url": settings.ollama_base_url,
            "model": target_model,
            "model_ready": False,
            "available_models_count": 0,
            "blocker": f"Ollama not reachable at {settings.ollama_base_url} ({reason}). Semantic vector search will degrade to FTS5 lexical recall.",
        }
