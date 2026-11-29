"""Local InventIt FastAPI server: API routes and two-view workbench shell."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from inventit import __version__
from inventit.adapters.embeddings import embeddings_status
from inventit.adapters.ember import ember_status
from inventit.adapters.video import video_status
from inventit.config import load_settings
from inventit.migrate import applied_versions, connect
from inventit.store import (
    accept_spec_proposal,
    add_spec_entry,
    create_invention,
    delete_invention,
    delete_spec_entry,
    get_invention_detail,
    list_inventions,
    reject_spec_proposal,
    update_spec_entry,
    usage_summary,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = load_settings()
    app.state.settings = cfg
    connection = connect(cfg.db_path)
    app.state.db = connection
    try:
        yield
    finally:
        connection.close()


app = FastAPI(title="InventIt", version=__version__, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _get_ctx(request: Request):
    cfg = getattr(request.app.state, "settings", None) or load_settings()
    db = request.app.state.db
    return cfg, db


def _runtime_snapshot(cfg, db) -> dict[str, Any]:
    return {
        "app": "inventit",
        "version": __version__,
        "status": "ok",
        "database": {
            "path": str(cfg.db_path),
            "migrations": applied_versions(db),
        },
        "ember": ember_status(cfg),
        "video": video_status(cfg),
        "embeddings": embeddings_status(cfg),
        "uspto": {
            "api_key_configured": cfg.uspto_key_configured,
            "blocker": None
            if cfg.uspto_key_configured
            else "USPTO_API_KEY is not set in .env. Patent closeness search stays disabled until configured.",
        },
        "spend_warning": {
            "threshold_usd": cfg.spend_warn_usd,
        },
    }


# --- Request payloads ---


class CreateInventionPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=140)
    starter_sentence: str = Field(..., min_length=1, max_length=1000)


class AddSpecEntryPayload(BaseModel):
    block: str
    text: str = Field(..., min_length=1, max_length=2000)
    reason: str = Field(default="", max_length=1000)


class UpdateSpecEntryPayload(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    reason: str | None = Field(default=None, max_length=1000)


class RejectProposalPayload(BaseModel):
    reason: str = Field(default="", max_length=1000)


# --- Routes ---


@app.get("/health")
def health(request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    snap = _runtime_snapshot(cfg, db)
    snap["usage"] = usage_summary(db, cfg, limit=10)
    return snap


@app.get("/api/bootstrap")
def api_bootstrap(request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    return {
        "runtime": _runtime_snapshot(cfg, db),
        "usage": usage_summary(db, cfg, limit=50),
        "inventions": list_inventions(db),
    }


@app.get("/api/inventions")
def api_list_inventions(request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    return {"inventions": list_inventions(db)}


@app.post("/api/inventions", status_code=201)
def api_create_invention(payload: CreateInventionPayload, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        detail = create_invention(db, payload.name, payload.starter_sentence)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return detail


@app.get("/api/inventions/{invention_id}")
def api_get_invention(invention_id: str, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    detail = get_invention_detail(db, invention_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Invention not found.")
    return detail


@app.delete("/api/inventions/{invention_id}")
def api_delete_invention(invention_id: str, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    removed = delete_invention(db, invention_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Invention not found.")
    return {"deleted": True, "id": invention_id}


@app.post("/api/inventions/{invention_id}/spec", status_code=201)
def api_add_spec_entry(
    invention_id: str,
    payload: AddSpecEntryPayload,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return add_spec_entry(
            db,
            invention_id,
            block=payload.block,
            text=payload.text,
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/inventions/{invention_id}/spec/{entry_id}")
def api_update_spec_entry(
    invention_id: str,
    entry_id: str,
    payload: UpdateSpecEntryPayload,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return update_spec_entry(
            db,
            invention_id,
            entry_id,
            text=payload.text,
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/inventions/{invention_id}/spec/{entry_id}")
def api_delete_spec_entry(invention_id: str, entry_id: str, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return delete_spec_entry(db, invention_id, entry_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/spec/{entry_id}/accept")
def api_accept_spec_proposal(invention_id: str, entry_id: str, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return accept_spec_proposal(db, invention_id, entry_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/spec/{entry_id}/reject")
def api_reject_spec_proposal(
    invention_id: str,
    entry_id: str,
    payload: RejectProposalPayload,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return reject_spec_proposal(db, invention_id, entry_id, reason=payload.reason)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/", response_model=None)
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        return JSONResponse({"error": "Frontend assets missing."}, status_code=500)
    return FileResponse(index_file)
