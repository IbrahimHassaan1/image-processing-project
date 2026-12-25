"""Regeneration endpoint (T041, US3) — POST /v1/jobs/{id}/regenerate, FR-016.

Changes tier/cut_style/seed on an existing job WITHOUT re-running the expensive
upscale: the master (and the in-memory working set built from it) is reused and only
the cheap GEOMETRY stage is dropped and re-run. Semantics:

* queued/running job — settings are updated in place; the pipeline will pick them up
  when it reaches the GEOMETRY stage, so nothing is requeued (avoids racing a worker);
* done/failed job — stage H is dropped, the job returns to ``queued`` (the one allowed
  done -> queued requeue, see ``jobs.models``) and is submitted again; every earlier
  completed stage is preserved, so upscale is NEVER re-executed (hard guarantee in
  ``jobs.pipeline.stage_upscale``);
* a job with no cached master cannot regenerate (404).

Returns the same 202 envelope as job creation so the client keeps polling.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.jobs.models import JobStage, JobStatus
from backend.jobs.worker import UnknownJobError
from backend.puzzle.grid_style import CUT_STYLES

if TYPE_CHECKING:  # avoid import cycle at runtime
    from backend.api.app import Services
    from backend.jobs.worker import JobQueue


class RegenerateRequest(BaseModel):
    tier: int | None = None
    cut_style: str | None = None
    seed: int | None = None


def create_regenerate_router(services: Services, queue: JobQueue, validate_tier) -> APIRouter:
    """Build the router; ``validate_tier`` reuses the app's shared PIECE_TIERS guard."""
    router = APIRouter()

    @router.post("/v1/jobs/{job_id}/regenerate", status_code=202)
    def regenerate(job_id: str, req: RegenerateRequest) -> dict[str, object]:
        try:
            job = services.store.get(job_id)
        except UnknownJobError as exc:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown job."}) from exc

        if req.tier is not None:
            validate_tier(req.tier)
            job.settings.tier = req.tier
        if req.cut_style is not None:
            if req.cut_style not in CUT_STYLES:
                raise HTTPException(
                    422,
                    {
                        "code": "bad_style",
                        "message": f"cut_style must be one of {sorted(CUT_STYLES)}",
                    },
                )
            job.settings.cut_style = req.cut_style
        if req.seed is not None:
            job.settings.seed = req.seed

        if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
            # Settings updated in place; the pending GEOMETRY stage will use them.
            return {"job_id": job.id, "status": job.status.value, "reused_master": True}

        # done/failed: regeneration reuses the cached master — refuse without one.
        if not job.master_ref or not Path(job.master_ref).exists():
            raise HTTPException(
                404,
                {
                    "code": "no_master",
                    "message": "Regeneration needs the cached master (job not finished).",
                },
            )

        # Drop ONLY the geometry stage and requeue (FR-016).
        job.requeue_from(JobStage.GEOMETRY)
        queue.submit(job.id)
        return {"job_id": job.id, "status": job.status.value, "reused_master": True}

    return router
