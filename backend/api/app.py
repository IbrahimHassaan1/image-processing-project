"""FastAPI application wiring the /v1 endpoint contract (T013) — contracts/api.md.

Endpoints for uploads, jobs, status, master, puzzle, regenerate, export and deletion are
defined here and delegate to the foundational services (ingest, job store/queue, retention).
Features delivered by later story phases return **501 Not Implemented** through the same
routes, so the client contract is stable and testable now. `create_app()` accepts injected
services for unit/integration tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from backend.api.export import create_export_router
from backend.api.progress import create_progress_router
from backend.api.puzzle import create_puzzle_router
from backend.api.regenerate import create_regenerate_router
from backend.api.security import RateLimits, install_security
from backend.config import PIECE_TIERS, settings
from backend.ingest.decode import DecodeResult, IngestError, decode_validate
from backend.ingest.normalise import normalise
from backend.jobs.cache import InMemoryCache
from backend.jobs.models import Job, JobSettings, JobStatus, Upload
from backend.jobs.pipeline import build_stage_registry
from backend.jobs.progress import ProgressStore
from backend.jobs.retention import RetentionPolicy, delete_upload
from backend.jobs.worker import (
    JobContext,
    JobQueue,
    JobStore,
    PipelineRunner,
    StageRegistry,
    UnknownJobError,
)
from backend.puzzle.grid_style import CUT_STYLES

if TYPE_CHECKING:  # exported record type lives in the export router module
    from backend.api.export import ExportRecord


# --------------------------------------------------------------------------
# Service container (dependency-injectable)
# --------------------------------------------------------------------------
@dataclass
class Services:
    store: JobStore = field(default_factory=JobStore)
    registry: StageRegistry = field(default_factory=build_stage_registry)
    uploads: dict[str, Upload] = field(default_factory=dict)
    raw_bytes: dict[str, bytes] = field(default_factory=dict)
    working: dict[str, dict] = field(default_factory=dict)
    puzzles: dict[str, dict] = field(default_factory=dict)
    cache: InMemoryCache = field(default_factory=InMemoryCache)
    retention: RetentionPolicy = field(default_factory=RetentionPolicy)
    progress: ProgressStore = field(default_factory=ProgressStore)
    exports: dict[str, dict[str, ExportRecord]] = field(
        default_factory=dict
    )  # job_id -> export_id -> record
    storage_root: Path = field(default_factory=lambda: Path(settings.storage.root) / "uploads")

    def make_runner(self) -> PipelineRunner:
        context = JobContext(
            uploads=self.uploads,
            cache=self.cache,
            extras={
                "raw": self.raw_bytes,
                "working": self.working,
                "puzzles": self.puzzles,
                "storage_root": self.storage_root,
            },
        )
        return PipelineRunner(self.store, self.registry, context)

    def make_queue(self, *, workers: int = 2) -> JobQueue:
        return JobQueue(self.make_runner, workers=workers)


# --------------------------------------------------------------------------
# Request models
# --------------------------------------------------------------------------
class JobRequest(BaseModel):
    upload_id: str
    fit_option: str = Field("crop-fill", pattern="^(crop-fill|pad|extend)$")
    mode: str = "balanced"
    face_strength: float = Field(0.0, ge=0.0, le=1.0)
    tier: int = Field(500, gt=0)
    cut_style: str = "classic"
    seed: int = 0
    require_approval: bool = False


class ConfirmRequest(BaseModel):
    """Approve the previewed master and choose the cut (applied only to stage H)."""

    tier: int | None = Field(None, gt=0)
    cut_style: str | None = None
    seed: int | None = None


def _validate_cut_style(cut_style: str) -> None:
    if cut_style not in CUT_STYLES:
        raise HTTPException(
            422, {"code": "bad_style", "message": f"cut_style must be one of {sorted(CUT_STYLES)}"}
        )


def _validate_tier(tier: int) -> None:
    if tier not in PIECE_TIERS:
        raise HTTPException(
            422, {"code": "bad_tier", "message": f"tier must be one of {PIECE_TIERS}"}
        )


# --------------------------------------------------------------------------
# App factory
# --------------------------------------------------------------------------
def create_app(
    services: Services | None = None,
    *,
    rate_limits: RateLimits | None = None,
) -> FastAPI:
    svc = services or Services()
    queue = svc.make_queue()
    queue.start()

    app = FastAPI(title="Image-to-Puzzle Generator", version="0.1.0")
    app.state.services = svc

    # Security (Polish, T063): hardening headers on every response + per-IP rate
    # limiting on the mutating /v1 edge (Constitution V / PRD §11).
    install_security(app, rate_limits or RateLimits())

    @app.on_event("shutdown")
    def _shutdown() -> None:
        queue.stop()

    # ---- Ingestion -------------------------------------------------------
    @app.post("/v1/uploads")
    async def create_upload(file: UploadFile) -> JSONResponse:
        raw = await file.read()
        try:
            decoded: DecodeResult = decode_validate(raw)
        except IngestError as exc:
            raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc

        clean = normalise(decoded.image)
        warnings = _ingest_warnings(decoded)
        upload = Upload.create(
            path=str(svc.storage_root / decoded.fmt),
            fmt=decoded.fmt,
            width=clean.width,
            height=clean.height,
            orientation_applied=True,
            metadata_stripped=True,
            warnings=warnings,
        )
        svc.uploads[upload.id] = upload
        svc.raw_bytes[upload.id] = raw
        return JSONResponse(
            {
                "upload_id": upload.id,
                "format": upload.fmt,
                "width": upload.width,
                "height": upload.height,
                "orientation_applied": True,
                "metadata_stripped": True,
                "warnings": warnings,
            },
            status_code=201,
        )

    @app.delete("/v1/uploads/{upload_id}", status_code=204)
    def delete_upload_ep(upload_id: str) -> Response:
        if upload_id not in svc.uploads:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown upload."})
        delete_upload(svc.storage_root, upload_id)
        svc.uploads.pop(upload_id, None)
        svc.raw_bytes.pop(upload_id, None)
        return Response(status_code=204)

    # ---- Jobs ------------------------------------------------------------
    @app.post("/v1/jobs", status_code=202)
    def create_job(req: JobRequest) -> dict[str, object]:
        if req.upload_id not in svc.uploads:
            raise HTTPException(404, {"code": "unknown_upload", "message": "Upload not found."})
        _validate_tier(req.tier)
        _validate_cut_style(req.cut_style)
        job = Job.new(JobSettings(**req.model_dump()))
        svc.store.add(job)
        queue.submit(job.id)
        return {"job_id": job.id, "status": job.status.value}

    @app.get("/v1/jobs/{job_id}")
    def job_status(job_id: str) -> dict[str, object]:
        job = _get_job(svc, job_id)
        return {
            "job_id": job.id,
            "status": job.status.value,
            "stage": job.stage.value if job.stage else None,
            "progress": round(job.progress, 3),
            "warnings": job.warnings,
            "error": job.error,
        }

    @app.get("/v1/jobs/{job_id}/master")
    def job_master(job_id: str) -> FileResponse:
        job = _get_job(svc, job_id)
        if job.master_ref and Path(job.master_ref).exists():
            return FileResponse(job.master_ref, media_type="image/png")
        raise HTTPException(
            501, {"code": "not_ready", "message": "Master produced in the upscale phase (US1)."}
        )

    @app.post("/v1/jobs/{job_id}/confirm", status_code=202)
    def confirm_job(job_id: str, req: ConfirmRequest) -> dict[str, object]:
        """Approve a previewed 4K master and cut it: apply the chosen tier/style/seed and
        resume the pipeline at the GEOMETRY stage only (the master is reused, never redone)."""
        job = _get_job(svc, job_id)
        if job.status is not JobStatus.AWAITING_APPROVAL:
            raise HTTPException(
                409,
                {
                    "code": "not_awaiting_approval",
                    "message": "Job is not awaiting master approval.",
                },
            )
        if req.tier is not None:
            _validate_tier(req.tier)
            job.settings.tier = req.tier
        if req.cut_style is not None:
            _validate_cut_style(req.cut_style)
            job.settings.cut_style = req.cut_style
        if req.seed is not None:
            job.settings.seed = req.seed
        job.approve()
        queue.submit(job.id)
        return {"job_id": job.id, "status": job.status.value, "reused_master": True}

    # Puzzle geometry is served by the dedicated router in backend/api/puzzle.py (T024).
    app.include_router(create_puzzle_router(svc))

    # Regeneration (US3, T041) lives in backend/api/regenerate.py — reuses the cached
    # master and re-runs only the cheap GEOMETRY stage (FR-016).
    app.include_router(create_regenerate_router(svc, queue, _validate_tier))

    # Save/resume (US4, T048) lives in backend/api/progress.py — exact-state restores (FR-019).
    app.include_router(create_progress_router(svc))

    # Export surface (US5, T056) lives in backend/api/export.py — master/cutlines/print/pieces,
    # private artifact refs under the job sandbox with retention expiry (FR-020–FR-024).
    app.include_router(create_export_router(svc))

    return app


def _get_job(svc: Services, job_id: str) -> Job:
    try:
        return svc.store.get(job_id)
    except UnknownJobError as exc:
        raise HTTPException(404, {"code": "not_found", "message": "Unknown job."}) from exc


def _ingest_warnings(decoded: DecodeResult) -> list[str]:
    """FR-005: warn when the shortest side is below the threshold or scale is large."""
    warnings: list[str] = []
    ingest = settings.ingest
    if decoded.width < ingest.warn_short_side_px or decoded.height < ingest.warn_short_side_px:
        warnings.append(
            "This image is small; the result will be reconstructed detail, not recovered detail."
        )
    return warnings


# Default ASGI app for `uvicorn backend.api.app:app`.
app = create_app()
