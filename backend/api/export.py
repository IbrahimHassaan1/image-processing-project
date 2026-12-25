"""Export endpoint (T056) — FR-020–FR-024, contracts/api.md.

``POST /v1/jobs/{job_id}/export`` produces one artifact synchronously and registers it
under the job's private storage sandbox (``<storage_root>/jobs/<job_id>/exports/``), so
retention deletion of the job dir removes every export derivative with it (FR-024).
``GET`` downloads an artifact and ``DELETE`` removes it immediately.

The response carries the data-model Export fields: ``id``, ``kind``, ``format``,
``artifact_ref`` (private path), ``created_at``/``expires_at`` (retention) and the
print parameters when they apply.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.export.cutlines import export_cutlines_pdf, export_cutlines_svg
from backend.export.master import export_master
from backend.export.pieces import export_pieces_zip
from backend.export.print_pdf import export_print_pdf
from backend.jobs.retention import RetentionPolicy
from backend.jobs.worker import UnknownJobError

if TYPE_CHECKING:  # avoid import cycle at runtime
    from backend.api.app import Services
    from backend.jobs.models import Job

# kind -> allowed formats; the artifact format is determined by its kind (data-model).
KIND_FORMATS: dict[str, tuple[str, ...]] = {
    "master": ("png", "jpg"),
    "cutlines": ("svg", "pdf"),
    "print": ("pdf",),
    "pieces": ("zip",),
}
_EXT = {"png": ".png", "jpg": ".jpg", "svg": ".svg", "pdf": ".pdf", "zip": ".zip"}
_MEDIA = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "svg": "image/svg+xml",
    "pdf": "application/pdf",
    "zip": "application/zip",
}


class ExportRequest(BaseModel):
    # kind stays an open str: unknown values must surface as the coded 422 `bad_kind`
    # error below, not pydantic's generic validation envelope.
    kind: str
    format: str | None = None
    jpeg_quality: int = Field(95, ge=1, le=100)
    dpi: float = Field(300.0, gt=0, le=2400)
    bleed_in: float = Field(0.0, ge=0.0, le=2.0)
    physical_size: list[float] | None = None  # [w, h]
    physical_unit: str = Field("in", pattern="^(in|cm)$")


class ExportRecord(BaseModel):
    """Registry entry: where the private artifact lives and when retention removes it."""

    id: str
    kind: str
    fmt: str
    path: Path
    created_at: datetime
    expires_at: datetime


def _size_kwarg(req: ExportRequest) -> dict[str, tuple[float, float] | None]:
    if req.physical_size is None:
        return {}
    if len(req.physical_size) != 2 or any(v <= 0 for v in req.physical_size):
        raise HTTPException(
            422, {"code": "bad_size", "message": "physical_size must be [width, height] > 0"}
        )
    w, h = req.physical_size
    if req.physical_unit == "cm":
        return {"physical_size_cm": (w, h)}
    return {"physical_size_in": (w, h)}


def create_export_router(services: Services) -> APIRouter:
    router = APIRouter()
    svc = services

    def _job_or_404(job_id: str) -> Job:
        try:
            return svc.store.get(job_id)
        except UnknownJobError as exc:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown job."}) from exc

    @router.post("/v1/jobs/{job_id}/export", status_code=201)
    def create_export(job_id: str, req: ExportRequest) -> dict[str, Any]:
        job = _job_or_404(job_id)

        allowed = KIND_FORMATS.get(req.kind)
        if allowed is None:
            raise HTTPException(
                422,
                {
                    "code": "bad_kind",
                    "message": f"kind must be one of {sorted(KIND_FORMATS)}",
                },
            )
        fmt = req.format if req.format is not None else allowed[0]
        if fmt not in allowed:
            raise HTTPException(
                422,
                {
                    "code": "bad_format",
                    "message": f"kind {req.kind!r} exports as {list(allowed)}, not {fmt!r}",
                },
            )

        if not job.master_ref or not Path(job.master_ref).exists():
            raise HTTPException(
                501, {"code": "not_ready", "message": "Master not produced yet (stage G pending)."}
            )
        payload = svc.puzzles.get(job_id)
        if payload is None:
            raise HTTPException(
                501, {"code": "not_ready", "message": "Puzzle geometry not produced yet (H)."}
            )

        export_dir = Path(svc.storage_root) / "jobs" / job_id / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        export_id = uuid.uuid4().hex[:12]
        dest = export_dir / f"{req.kind}-{export_id}{_EXT[fmt]}"

        if req.kind == "master":
            export_master(job.master_ref, dest, fmt=fmt, jpeg_quality=req.jpeg_quality)
        elif req.kind == "cutlines":
            gen = export_cutlines_svg if fmt == "svg" else export_cutlines_pdf
            gen(payload, dest, **_size_kwarg(req))
        elif req.kind == "print":
            export_print_pdf(job.master_ref, payload, dest, dpi=req.dpi, bleed_in=req.bleed_in)
        else:  # pieces
            export_pieces_zip(job.master_ref, payload, dest)

        policy: RetentionPolicy = svc.retention
        created = datetime.now(tz=UTC)
        record = ExportRecord(
            id=export_id,
            kind=req.kind,
            fmt=fmt,
            path=dest,
            created_at=created,
            expires_at=policy.expires_at(job.created_at),
        )
        svc.exports.setdefault(job_id, {})[export_id] = record
        return {
            "export_id": record.id,
            "job_id": job_id,
            "kind": record.kind,
            "format": record.fmt,
            "artifact_ref": str(record.path),
            "created_at": record.created_at.isoformat(),
            "expires_at": record.expires_at.isoformat(),
        }

    @router.get("/v1/jobs/{job_id}/export/{export_id}")
    def download_export(job_id: str, export_id: str) -> FileResponse:
        record = _require_export(job_id, export_id)
        if not record.path.exists():
            raise HTTPException(404, {"code": "not_found", "message": "Artifact removed."})
        return FileResponse(str(record.path), media_type=_MEDIA[record.fmt])

    @router.delete("/v1/jobs/{job_id}/export/{export_id}")
    def delete_export(job_id: str, export_id: str) -> Response:
        """Remove one artifact immediately (FR-024 right-to-delete)."""
        record = _require_export(job_id, export_id)
        record.path.unlink(missing_ok=True)
        svc.exports[job_id].pop(export_id, None)
        return Response(status_code=204)

    def _require_export(job_id: str, export_id: str) -> ExportRecord:
        _job_or_404(job_id)
        record = svc.exports.get(job_id, {}).get(export_id)
        if record is None:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown export."})
        return record

    return router
