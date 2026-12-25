"""Core job-domain entities and the state machine (T007).

Pure standard-library module (no heavy deps) so it is trivially unit-testable and
importable from every other layer. Mirrors the entities and the
``queued -> running -> done|failed`` / ``failed -> running`` transitions defined in
``specs/001-image-to-puzzle-generator/data-model.md`` and enforced by Constitution III
(resumable stages: a failed stage must not discard earlier results).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


def _now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return uuid.uuid4().hex


# --------------------------------------------------------------------------
# Pipeline stages A–H (PRD §6). Ordered; the worker iterates them in order.
# --------------------------------------------------------------------------
class JobStage(StrEnum):
    DECODE = "A"  # decode + normalise (orientation, colour, alpha)
    ANALYSE = "B"  # resolution, blur, noise, blockiness, content type
    FIT = "C"  # crop-to-fill / pad / extend to the master frame
    CLEAN = "D"  # optional denoise / artifact removal
    UPSCALE = "E"  # multi-pass tiled AI upscale -> exact 4K (or fallback)
    DETAIL = "F"  # optional face / detail pass
    STORE = "G"  # store master + tile pyramid
    GEOMETRY = "H"  # puzzle grid, edges, masks

    @classmethod
    def ordered(cls) -> list[JobStage]:
        return sorted(cls, key=lambda s: s.value)

    def next(self) -> JobStage | None:
        stages = JobStage.ordered()
        idx = stages.index(self)
        return stages[idx + 1] if idx + 1 < len(stages) else None


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"  # 4K master stored; cut paused for user OK
    DONE = "done"
    FAILED = "failed"


# Allowed state transitions (Constitution III: resumable/retryable).
_ALLOWED: dict[JobStatus, set[JobStatus]] = {
    JobStatus.QUEUED: {JobStatus.RUNNING},
    JobStatus.RUNNING: {JobStatus.DONE, JobStatus.FAILED, JobStatus.AWAITING_APPROVAL},
    JobStatus.FAILED: {JobStatus.RUNNING},  # retry without re-upload
    # The master-approval gate: a paused job resumes into the cut (GEOMETRY) stage on
    # /confirm, reusing the already-stored master (never re-upscales).
    JobStatus.AWAITING_APPROVAL: {JobStatus.QUEUED, JobStatus.RUNNING},
    # /regenerate re-runs ONLY the cheap geometry stage on a finished job,
    # reusing the cached master (FR-016); expensive stages are never repeated.
    JobStatus.DONE: {JobStatus.QUEUED},
}


class IllegalTransitionError(RuntimeError):
    """Raised when a job status change violates the state machine."""


def assert_transition(current: JobStatus, target: JobStatus) -> None:
    if target not in _ALLOWED[current]:
        raise IllegalTransitionError(f"cannot move job from {current.value} to {target.value}")


# --------------------------------------------------------------------------
# Upload entity (data-model.md §Upload)
# --------------------------------------------------------------------------
@dataclass
class Upload:
    id: str
    path: str
    fmt: str
    width: int
    height: int
    orientation_applied: bool = False
    metadata_stripped: bool = False
    warnings: list[str] = field(default_factory=list)
    quality_report: dict[str, float] = field(default_factory=dict)
    created_at: datetime = field(default_factory=_now)

    @property
    def short_side(self) -> int:
        return min(self.width, self.height)

    @classmethod
    def create(
        cls,
        *,
        path: str,
        fmt: str,
        width: int,
        height: int,
        orientation_applied: bool = False,
        metadata_stripped: bool = False,
        warnings: list[str] | None = None,
        quality_report: dict[str, float] | None = None,
    ) -> Upload:
        return cls(
            id=_new_id(),
            path=path,
            fmt=fmt,
            width=width,
            height=height,
            orientation_applied=orientation_applied,
            metadata_stripped=metadata_stripped,
            warnings=list(warnings or []),
            quality_report=dict(quality_report or {}),
        )


# --------------------------------------------------------------------------
# Job entity (data-model.md §Job)
# --------------------------------------------------------------------------
@dataclass
class JobSettings:
    """User-chosen pipeline settings. Tier/style/seed may change without re-upscale."""

    upload_id: str
    fit_option: str = "crop-fill"  # crop-fill | pad | extend
    mode: str = "balanced"  # fast | balanced | best | illustration | fallback
    face_strength: float = 0.0  # 0 => base upscale unchanged (FR-011)
    tier: int = 500  # 500 | 1000 | 10000
    cut_style: str = "classic"  # classic | straight-grid | double-knob | inward-curve | tab-slot
    seed: int = 0
    require_approval: bool = False  # pause after the 4K master (stage G) for user review


@dataclass
class Job:
    id: str
    settings: JobSettings
    status: JobStatus = JobStatus.QUEUED
    stage: JobStage | None = None
    progress: float = 0.0  # 0.0..1.0 across all stages
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    master_ref: str | None = None  # set at stage G; reused by /regenerate (FR-016)
    completed_stages: list[JobStage] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def new(cls, settings: JobSettings) -> Job:
        return cls(id=_new_id(), settings=settings)

    # --- state machine helpers ------------------------------------------------
    def transition(self, target: JobStatus) -> None:
        assert_transition(self.status, target)
        self.status = target
        self.updated_at = _now()

    def mark_running(self, stage: JobStage) -> None:
        if self.status is not JobStatus.RUNNING:
            self.transition(JobStatus.RUNNING)
        self.stage = stage

    def complete_stage(self, stage: JobStage) -> None:
        if stage not in self.completed_stages:
            self.completed_stages.append(stage)
        self.progress = len(self.completed_stages) / len(JobStage.ordered())
        self.updated_at = _now()

    def fail(self, error: str) -> None:
        self.transition(JobStatus.FAILED)
        self.error = error
        self.updated_at = _now()

    def finish(self) -> None:
        self.transition(JobStatus.DONE)
        self.progress = 1.0
        self.stage = None
        self.updated_at = _now()

    def pause_for_approval(self) -> None:
        """Master-approval gate: park a RUNNING job once the 4K master is stored (stage G)
        but before the cut (stage H). The stored master is served for preview."""
        self.transition(JobStatus.AWAITING_APPROVAL)
        self.stage = None
        self.updated_at = _now()

    def approve(self) -> None:
        """Approve the previewed master: return to ``queued`` so the runner resumes at the
        first incomplete stage (the GEOMETRY cut), reusing the cached master."""
        self.transition(JobStatus.QUEUED)
        self.stage = None
        self.error = None
        self.updated_at = _now()

    def next_incomplete_stage(self) -> JobStage | None:
        """Resume support: first stage not yet completed (failed-stage retry)."""
        for stage in JobStage.ordered():
            if stage not in self.completed_stages:
                return stage
        return None

    def requeue_from(self, *stages: JobStage) -> None:
        """Regeneration support (FR-016): drop the named completed stages and return to
        ``queued`` so the runner resumes exactly at the first dropped one. Expensive
        earlier stages (decode/fit/upscale/store) stay completed and are never re-run.
        """
        for stage in stages:
            if stage in self.completed_stages:
                self.completed_stages.remove(stage)
        if self.status is JobStatus.DONE:
            self.transition(JobStatus.QUEUED)
        self.stage = None
        self.error = None
