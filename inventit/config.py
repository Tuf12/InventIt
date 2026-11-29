"""Environment configuration. Secrets stay in the process environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MODEL_ID = "muse-ember-1.0"
META_BASE_URL = "https://api.meta.ai/v1"
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
EMBEDDING_MODEL = "nomic-embed-text:latest"


def load_env_file(path: Path | None = None) -> None:
    """Load KEY=VALUE lines into the environment without overriding existing vars."""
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
            os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    db_path: Path
    model_id: str
    meta_base_url: str
    api_key_configured: bool
    spend_warn_usd: float
    uspto_key_configured: bool
    ollama_base_url: str
    embedding_model: str


def load_settings() -> Settings:
    load_env_file()
    db_value = os.environ.get("INVENTIT_DB_PATH", "data/inventit.db").strip()
    db_path = Path(db_value)
    if not db_path.is_absolute():
        db_path = REPO_ROOT / db_path
    try:
        spend_warn = float(os.environ.get("INVENTIT_SPEND_WARN_USD", "8.0") or "8.0")
    except ValueError:
        spend_warn = 8.0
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
        uspto_key_configured=bool(os.environ.get("USPTO_API_KEY", "").strip()),
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", OLLAMA_BASE_URL).strip() or OLLAMA_BASE_URL,
        embedding_model=os.environ.get("INVENTIT_EMBEDDING_MODEL", EMBEDDING_MODEL).strip() or EMBEDDING_MODEL,
    )
