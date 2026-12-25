"""Save/resume endpoint (T048, US4) — /v1/jobs/{id}/progress, FR-019.

Lets the player persist exact play state (piece positions + groups + rotation +
solved flags + elapsed timer) and restore it later, so closing and reopening the
puzzle resumes precisely where the user left off (SC-006).

* ``GET``    — the saved state, or an empty baseline (``pieces: [], elapsed: 0``)
  when nothing was saved yet, so the client always has something to restore;
* ``PUT``    — overwrite the save (payload validated by ``jobs.progress``);
* ``DELETE`` — clear the save (also conceptually part of data deletion, FR-024).

Malformed payloads are rejected 422 and can never poison a later resume.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from backend.jobs.progress import ProgressState, ProgressValidationError
from backend.jobs.worker import UnknownJobError

if TYPE_CHECKING:  # avoid import cycle at runtime
    from backend.api.app import Services


class ProgressPUTRequest(BaseModel):
    """Client-side save envelope (matches ``ProgressState.as_dict``)."""

    pieces: list[dict[str, object]] = Field(default_factory=list)
    elapsed: float = Field(0.0, ge=0.0)


def create_progress_router(services: Services) -> APIRouter:
    router = APIRouter()

    def _require_job(job_id: str) -> None:
        # Unknown jobs must not accumulate orphan saves.
        try:
            services.store.get(job_id)
        except UnknownJobError as exc:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown job."}) from exc

    @router.get("/v1/jobs/{job_id}/progress")
    def get_progress(job_id: str) -> dict[str, object]:
        _require_job(job_id)
        state = services.progress.load(job_id)
        if state is None:
            return {"job_id": job_id, "pieces": [], "elapsed": 0.0, "updated_at": None}
        return state.as_dict()

    @router.put("/v1/jobs/{job_id}/progress")
    def put_progress(job_id: str, req: ProgressPUTRequest) -> dict[str, object]:
        _require_job(job_id)
        try:
            state = ProgressState.from_dict({"job_id": job_id, **req.model_dump()})
        except ProgressValidationError as exc:
            raise HTTPException(422, {"code": "bad_progress", "message": str(exc)}) from exc
        saved = services.progress.save(state)
        return saved.as_dict()

    @router.delete("/v1/jobs/{job_id}/progress")
    def delete_progress(job_id: str) -> Response:
        _require_job(job_id)
        services.progress.delete(job_id)
        return Response(status_code=204)

    return router
