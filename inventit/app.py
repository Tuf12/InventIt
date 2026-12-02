"""Local InventIt FastAPI server: API routes and two-view workbench shell."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from inventit import __version__
from inventit.adapters.embeddings import embeddings_status
from inventit.adapters.ember import (
    EmberCallError,
    EmberInputTooLargeError,
    EmberKeyMissingError,
    ember_status,
)
from inventit.adapters.patent import patent_status
from inventit.adapters.video import VideoProcessingError, video_status
from inventit.chat import run_chat_turn
from inventit.config import load_settings
from inventit.engineer import (
    adopt_rd_option_to_spec,
    clear_rd_messages,
    dismiss_rd_message_options,
    get_invention_rd_triage,
    list_rd_messages,
    run_rd_chat_turn,
)
from inventit.export import (
    build_handoff_brief,
    draft_handoff_answers_with_ember,
    export_handoff_pdf_bytes,
    save_handoff_answers,
)
from inventit.memory import build_identity_frame, list_invention_memories
from inventit.migrate import applied_versions, connect
from inventit.portfolio import (
    clear_portfolio_chat,
    get_portfolio_overview,
    run_portfolio_calibration,
    run_portfolio_chat_turn,
)
from inventit.store import (
    accept_spec_proposal,
    add_inventor_product_url,
    add_spec_entry,
    create_invention,
    delete_invention,
    delete_spec_entry,
    get_invention_detail,
    get_video_asset,
    list_inventions,
    patent_usage_summary,
    record_criterion_dispute,
    reject_spec_proposal,
    remove_product_comparison_card,
    save_sketch_sheet,
    update_spec_entry,
    usage_summary,
)
from inventit.verdict import (
    run_full_viability_investigation,
    run_verdict_step,
)
from inventit.video_watch import prepare_idea_video, videos_root, watch_idea_video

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


@app.middleware("http")
async def dev_disable_frontend_cache(request: Request, call_next):
    response = await call_next(request)
    settings = getattr(request.app.state, "settings", None)
    if settings is None or not settings.dev_reload:
        return response
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _get_ctx(request: Request):
    cfg = getattr(request.app.state, "settings", None)
    if cfg is None or not cfg.api_key_configured or not cfg.serpapi_key_configured:
        cfg = load_settings()
        request.app.state.settings = cfg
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
        "patent": patent_status(cfg, conn=db),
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


class ChatTurnPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    reasoning_effort: str = Field(default="medium", max_length=16)
    topic_context: dict[str, Any] | None = None


class SketchSheetPayload(BaseModel):
    views: dict[str, Any] = Field(default_factory=dict)


class VideoWatchPayload(BaseModel):
    note: str = Field(default="", max_length=2000)
    reasoning_effort: str = Field(default="low", max_length=16)


class RunVerdictPayload(BaseModel):
    force_patent_refresh: bool = False
    custom_patent_query: str = Field(default="", max_length=300)


class RunVerdictStepPayload(BaseModel):
    force_patent_refresh: bool = False
    custom_patent_query: str = Field(default="", max_length=300)
    preliminary_only: bool = False
    reasoning_effort: str = Field(default="", max_length=16)


class AddCompetitorUrlPayload(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    title: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=500)


class DisputeCriterionPayload(BaseModel):
    criterion_key: str = Field(..., min_length=2, max_length=64)
    note: str = Field(..., min_length=2, max_length=2000)
    wrong_assumption: str = Field(default="", max_length=1000)


class PortfolioCalibratePayload(BaseModel):
    mode: str = Field(default="neighborhood", max_length=32)
    focus_invention_id: str | None = Field(default=None, max_length=64)
    invention_ids: list[str] = Field(default_factory=list, max_length=16)
    band_points: float = Field(default=7.0, ge=1.0, le=35.0)
    reasoning_effort: str = Field(default="medium", max_length=16)


class PortfolioChatPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    invention_ids: list[str] = Field(default_factory=list, max_length=12)
    reasoning_effort: str = Field(default="low", max_length=16)


class RDChatPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    gap_context: dict[str, Any] | None = None
    reasoning_effort: str = Field(default="medium", max_length=16)


class RDAdoptPayload(BaseModel):
    option_id: str = Field(..., min_length=1, max_length=64)
    message_id: str | None = Field(default=None, max_length=64)
    custom_text: str | None = Field(default=None, max_length=2000)
    custom_reason: str | None = Field(default=None, max_length=1000)
    target_block: str | None = Field(default=None, max_length=64)


class ExportAnswersPayload(BaseModel):
    preset: str = Field(default="patent_attorney", max_length=32)
    sections: dict[str, bool] = Field(default_factory=dict)
    answers: dict[str, str] = Field(default_factory=dict)


class ExportDraftPayload(BaseModel):
    preset: str = Field(default="patent_attorney", max_length=32)
    question_keys: list[str] = Field(default_factory=list, max_length=12)
    existing_answers: dict[str, str] = Field(default_factory=dict)
    sections: dict[str, bool] | None = None
    reasoning_effort: str = Field(default="low", max_length=16)


class ExportPdfPayload(BaseModel):
    preset: str = Field(default="patent_attorney", max_length=32)
    sections: dict[str, bool] | None = None
    answers: dict[str, str] | None = None
    sketch_images: dict[str, str] = Field(default_factory=dict)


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
        "portfolio": get_portfolio_overview(db),
    }


@app.get("/api/portfolio")
def api_get_portfolio(request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    return {
        "portfolio": get_portfolio_overview(db),
        "usage": usage_summary(db, cfg, limit=50),
    }


@app.post("/api/portfolio/calibrate")
def api_calibrate_portfolio(
    payload: PortfolioCalibratePayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        res = run_portfolio_calibration(
            db,
            cfg,
            mode=payload.mode,
            focus_invention_id=payload.focus_invention_id,
            invention_ids=payload.invention_ids,
            band_points=payload.band_points,
            reasoning_effort=payload.reasoning_effort,
        )
        res["inventions"] = list_inventions(db)
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/portfolio/chat")
def api_portfolio_chat(
    payload: PortfolioChatPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        return run_portfolio_chat_turn(
            db,
            cfg,
            message=payload.message,
            invention_ids=payload.invention_ids,
            reasoning_effort=payload.reasoning_effort,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.delete("/api/portfolio/chat")
def api_clear_portfolio_chat(request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    return {"portfolio": clear_portfolio_chat(db)}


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
    cfg, db = _get_ctx(request)
    detail = get_invention_detail(db, invention_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Invention not found.")
    detail["patent_usage"] = patent_usage_summary(db, cfg, invention_id=invention_id)
    return detail


@app.delete("/api/inventions/{invention_id}")
def api_delete_invention(invention_id: str, request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    removed = delete_invention(db, invention_id, videos_root=videos_root(cfg))
    if not removed:
        raise HTTPException(status_code=404, detail="Invention not found.")
    return {"deleted": True, "id": invention_id}


@app.get("/api/inventions/{invention_id}/memory")
def api_get_invention_memory(invention_id: str, request: Request) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        identity = build_identity_frame(db, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    items = list_invention_memories(db, invention_id)
    return {
        "invention_id": invention_id,
        "spec_version": identity["spec_version"],
        "identity_xml": identity["identity_xml"],
        "items": items,
    }


@app.post("/api/inventions/{invention_id}/chat")
def api_invention_chat(
    invention_id: str,
    payload: ChatTurnPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        res = run_chat_turn(
            db,
            cfg,
            invention_id=invention_id,
            message=payload.message,
            reasoning_effort=payload.reasoning_effort,
            topic_context=payload.topic_context,
        )
        res["detail"]["patent_usage"] = patent_usage_summary(db, cfg, invention_id=invention_id)
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --- Brain 3: R&D Co-Engineer Workshop Endpoints ---


@app.get("/api/inventions/{invention_id}/rd/triage")
def api_get_rd_triage(
    invention_id: str,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return get_invention_rd_triage(db, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/inventions/{invention_id}/rd/messages")
def api_get_rd_messages(
    invention_id: str,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    return {
        "invention_id": invention_id,
        "messages": list_rd_messages(db, invention_id),
    }


@app.delete("/api/inventions/{invention_id}/rd/messages")
def api_clear_rd_messages(
    invention_id: str,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    clear_rd_messages(db, invention_id)
    return {"status": "cleared", "invention_id": invention_id}


@app.post("/api/inventions/{invention_id}/rd/chat")
def api_invention_rd_chat(
    invention_id: str,
    payload: RDChatPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        res = run_rd_chat_turn(
            db,
            invention_id=invention_id,
            message=payload.message,
            gap_context=payload.gap_context,
            reasoning_effort=payload.reasoning_effort,
            settings=cfg,
        )
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/rd/adopt")
def api_invention_rd_adopt(
    invention_id: str,
    payload: RDAdoptPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        res = adopt_rd_option_to_spec(
            db,
            invention_id=invention_id,
            option_id=payload.option_id,
            message_id=payload.message_id,
            custom_text=payload.custom_text,
            custom_reason=payload.custom_reason,
            target_block=payload.target_block,
            settings=cfg,
        )
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/rd/messages/{message_id}/dismiss-options")
def api_invention_rd_dismiss_options(
    invention_id: str,
    message_id: str,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return dismiss_rd_message_options(
            db,
            invention_id=invention_id,
            message_id=message_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/inventions/{invention_id}/sketch-sheet")
def api_save_sketch_sheet(
    invention_id: str,
    payload: SketchSheetPayload,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        saved = save_sketch_sheet(db, invention_id, payload.views)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"invention_id": invention_id, "sketch_sheet": saved}


@app.post("/api/inventions/{invention_id}/video/prepare")
async def api_prepare_idea_video(
    invention_id: str,
    request: Request,
    file: UploadFile = File(...),
    source_kind: str = Form(default="walkthrough"),
    views_json: str = Form(default="{}"),
    note: str = Form(default=""),
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    raw_bytes = await file.read()
    if len(raw_bytes) > 150 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Video exceeds 150 MB upload limit.")

    sketch_views: dict[str, Any] | None = None
    if views_json and views_json.strip():
        try:
            parsed_views = json.loads(views_json)
            if isinstance(parsed_views, dict):
                sketch_views = parsed_views
        except json.JSONDecodeError:
            sketch_views = None

    try:
        return prepare_idea_video(
            db,
            cfg,
            invention_id=invention_id,
            raw_bytes=raw_bytes,
            filename=file.filename,
            content_type=file.content_type,
            source_kind=source_kind,
            sketch_views=sketch_views,
            note=note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except VideoProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/inventions/{invention_id}/video/{asset_id}/stream")
def api_stream_idea_video(
    invention_id: str,
    asset_id: str,
    request: Request,
    part: int = 1,
):
    cfg, db = _get_ctx(request)
    asset = get_video_asset(db, invention_id, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Video asset not found for this invention.")

    views_meta = asset.get("views") if isinstance(asset.get("views"), dict) else {}
    parts = views_meta.get("parts") if isinstance(views_meta.get("parts"), list) else []

    target_path = None
    if parts:
        for p in parts:
            if isinstance(p, dict) and int(p.get("part_index") or 1) == part:
                target_path = p.get("edited_path") or p.get("path")
                break
    if not target_path:
        target_path = asset.get("edited_path")

    if not target_path:
        raise HTTPException(status_code=404, detail="Edited MP4 not found for this invention.")

    cut_file = Path(str(target_path)).resolve()
    allowed_root = (videos_root(cfg) / invention_id).resolve()
    if not str(cut_file).startswith(str(allowed_root)) or not cut_file.is_file():
        raise HTTPException(status_code=404, detail="Edited MP4 file is unavailable on disk.")

    return FileResponse(cut_file, media_type="video/mp4", filename=f"{asset_id}_part{part}.mp4")


@app.post("/api/inventions/{invention_id}/video/{asset_id}/watch")
def api_watch_idea_video(
    invention_id: str,
    asset_id: str,
    payload: VideoWatchPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        return watch_idea_video(
            db,
            cfg,
            invention_id=invention_id,
            asset_id=asset_id,
            note=payload.note,
            reasoning_effort=payload.reasoning_effort,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, EmberInputTooLargeError, VideoProcessingError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _with_patent_usage(db, cfg, detail: dict[str, Any], invention_id: str) -> dict[str, Any]:
    detail["patent_usage"] = patent_usage_summary(db, cfg, invention_id=invention_id)
    return detail


@app.post("/api/inventions/{invention_id}/spec", status_code=201)
def api_add_spec_entry(
    invention_id: str,
    payload: AddSpecEntryPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = add_spec_entry(
            db,
            invention_id,
            block=payload.block,
            text=payload.text,
            reason=payload.reason,
            settings=cfg,
        )
        return _with_patent_usage(db, cfg, detail, invention_id)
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
    cfg, db = _get_ctx(request)
    try:
        detail = update_spec_entry(
            db,
            invention_id,
            entry_id,
            text=payload.text,
            reason=payload.reason,
            settings=cfg,
        )
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/inventions/{invention_id}/spec/{entry_id}")
def api_delete_spec_entry(invention_id: str, entry_id: str, request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = delete_spec_entry(db, invention_id, entry_id)
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/spec/{entry_id}/accept")
def api_accept_spec_proposal(invention_id: str, entry_id: str, request: Request) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = accept_spec_proposal(db, invention_id, entry_id, settings=cfg)
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/spec/{entry_id}/reject")
def api_reject_spec_proposal(
    invention_id: str,
    entry_id: str,
    payload: RejectProposalPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = reject_spec_proposal(
            db,
            invention_id,
            entry_id,
            reason=payload.reason,
            settings=cfg,
        )
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/verdict/run")
def api_run_viability_investigation(
    invention_id: str,
    payload: RunVerdictPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        return run_full_viability_investigation(
            db,
            cfg,
            invention_id=invention_id,
            force_patent_refresh=payload.force_patent_refresh,
            custom_patent_query=payload.custom_patent_query,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/verdict/step/{step_name}")
def api_run_verdict_step(
    invention_id: str,
    step_name: str,
    payload: RunVerdictStepPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        return run_verdict_step(
            db,
            cfg,
            invention_id=invention_id,
            step=step_name,
            force_patent_refresh=payload.force_patent_refresh,
            custom_patent_query=payload.custom_patent_query,
            preliminary_only=payload.preliminary_only,
            reasoning_effort=payload.reasoning_effort,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/verdict/competitors", status_code=201)
def api_add_competitor_url(
    invention_id: str,
    payload: AddCompetitorUrlPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = add_inventor_product_url(
            db,
            invention_id,
            url=payload.url,
            title=payload.title,
            note=payload.note,
        )
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/inventions/{invention_id}/verdict/competitors/{card_id}")
def api_remove_competitor_url(
    invention_id: str,
    card_id: str,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        detail = remove_product_comparison_card(db, invention_id, card_id)
        return _with_patent_usage(db, cfg, detail, invention_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/verdict/dispute")
def api_dispute_criterion(
    invention_id: str,
    payload: DisputeCriterionPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        res = record_criterion_dispute(
            db,
            invention_id,
            criterion_key=payload.criterion_key,
            note=payload.note,
            wrong_assumption=payload.wrong_assumption,
            settings=cfg,
        )
        res["detail"] = _with_patent_usage(db, cfg, res["detail"], invention_id)
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/inventions/{invention_id}/export/brief")
def api_get_handoff_brief(
    invention_id: str,
    request: Request,
    preset: str = "patent_attorney",
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        return {"brief": build_handoff_brief(db, invention_id, preset=preset)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/inventions/{invention_id}/export/answers")
def api_save_handoff_answers(
    invention_id: str,
    payload: ExportAnswersPayload,
    request: Request,
) -> dict[str, Any]:
    _, db = _get_ctx(request)
    try:
        brief = save_handoff_answers(
            db,
            invention_id,
            preset=payload.preset,
            sections=payload.sections,
            answers=payload.answers,
        )
        return {"brief": brief}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/export/draft")
def api_draft_handoff_answers(
    invention_id: str,
    payload: ExportDraftPayload,
    request: Request,
) -> dict[str, Any]:
    cfg, db = _get_ctx(request)
    try:
        return draft_handoff_answers_with_ember(
            db,
            cfg,
            invention_id=invention_id,
            preset=payload.preset,
            question_keys=payload.question_keys,
            existing_answers=payload.existing_answers,
            sections=payload.sections,
            reasoning_effort=payload.reasoning_effort,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmberKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmberCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/inventions/{invention_id}/export/pdf")
def api_export_handoff_pdf(
    invention_id: str,
    payload: ExportPdfPayload,
    request: Request,
) -> Response:
    _, db = _get_ctx(request)
    try:
        pdf_bytes, filename = export_handoff_pdf_bytes(
            db,
            invention_id,
            preset=payload.preset,
            sections=payload.sections,
            answers=payload.answers,
            sketch_images=payload.sketch_images,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/", response_model=None)
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        return JSONResponse({"error": "Frontend assets missing."}, status_code=500)
    return FileResponse(index_file)
