"""Environment configuration. Secrets stay in the process environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MODEL_ID = "muse-ember-1.0"
META_BASE_URL = "http://127.0.0.1:47321/v1"
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
EMBEDDING_MODEL = "nomic-embed-text:latest"


def load_env_file(path: Path | None = None, *, override: bool = False) -> None:
    """Load KEY=VALUE lines from .env into the process environment."""
    env_path = path or (REPO_ROOT / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            if override:
                os.environ[key] = value
            else:
                os.environ.setdefault(key, value)


def _env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    db_path: Path
    model_id: str
    meta_base_url: str
    api_key_configured: bool
    spend_warn_usd: float
    serpapi_key_configured: bool
    serpapi_max_searches_total: int
    serpapi_max_searches_per_invention: int
    ollama_base_url: str
    embedding_model: str
    dev_reload: bool
    open_browser: bool


def load_settings() -> Settings:
    # Refresh from .env on Uvicorn hot-reload while preserving monkeypatch overrides under pytest
    load_env_file(override=("PYTEST_CURRENT_TEST" not in os.environ))
    db_value = os.environ.get("INVENTIT_DB_PATH", "data/inventit.db").strip()
    db_path = Path(db_value)
    if not db_path.is_absolute():
        db_path = REPO_ROOT / db_path
    try:
        spend_warn = float(os.environ.get("INVENTIT_SPEND_WARN_USD", "8.0") or "8.0")
    except ValueError:
        spend_warn = 8.0
    try:
        # 0 (or negative) means no global cap across app usage
        serpapi_max_total = int(os.environ.get("INVENTIT_SERPAPI_MAX_SEARCHES_TOTAL", "0") or "0")
    except ValueError:
        serpapi_max_total = 0
    try:
        serpapi_max_per_inv = int(os.environ.get("INVENTIT_SERPAPI_MAX_SEARCHES_PER_INVENTION", "10") or "10")
    except ValueError:
        serpapi_max_per_inv = 10
    try:
        port = int(os.environ.get("INVENTIT_PORT", "8787") or "8787")
    except ValueError:
        port = 8787

    return Settings(
        host=os.environ.get("INVENTIT_HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=port,
        db_path=db_path,
        model_id=MODEL_ID,
        meta_base_url=os.environ.get("META_BASE_URL", META_BASE_URL).strip() or META_BASE_URL,
        api_key_configured=bool(os.environ.get("MODEL_API_KEY", "").strip()),
        spend_warn_usd=spend_warn,
        serpapi_key_configured=bool(os.environ.get("SERPAPI_API_KEY", "").strip()),
        serpapi_max_searches_total=serpapi_max_total,
        serpapi_max_searches_per_invention=serpapi_max_per_inv,
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", OLLAMA_BASE_URL).strip() or OLLAMA_BASE_URL,
        embedding_model=os.environ.get("INVENTIT_EMBEDDING_MODEL", EMBEDDING_MODEL).strip() or EMBEDDING_MODEL,
        dev_reload=_env_flag("INVENTIT_DEV_RELOAD", True),
        open_browser=_env_flag("INVENTIT_OPEN_BROWSER", True),
    )
