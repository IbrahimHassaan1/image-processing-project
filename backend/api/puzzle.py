"""Puzzle geometry endpoint (T024) — contracts/api.md + puzzle-schema.md.

Serves ``GET /v1/jobs/{id}/puzzle`` from the payload the pipeline produced at the
GEOMETRY stage. Returns 404 for unknown jobs and 501 when the job has not cut its puzzle
yet (still queued/running, or failed before stage H). Kept as an ``APIRouter`` so the
composition root (``backend/api/app.py``) owns the wiring.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from backend.jobs.worker import UnknownJobError

if TYPE_CHECKING:  # avoid import cycle at runtime
    from backend.api.app import Services


def create_puzzle_router(services: Services) -> APIRouter:
    router = APIRouter()

    @router.get("/v1/jobs/{job_id}/puzzle")
    def get_puzzle(job_id: str) -> JSONResponse:
        try:
            services.store.get(job_id)
        except UnknownJobError as exc:
            raise HTTPException(404, {"code": "not_found", "message": "Unknown job."}) from exc

        payload = services.puzzles.get(job_id)
        if payload is None:
            raise HTTPException(
                501,
                {
                    "code": "not_ready",
                    "message": "Puzzle geometry not produced yet (stage H pending).",
                },
            )
        return JSONResponse(payload)

    return router
