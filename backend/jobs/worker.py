"""Queue-backed job runner with staged progress (T010) — FR-023, Constitution III/IV.

Orchestrates the A–H pipeline (PRD §6) as an ordered set of pluggable stage handlers,
reporting per-stage progress. Jobs are resumable: a failure marks the job ``failed`` at a
stage while completed stages are preserved, and a retry resumes at the first incomplete
stage without re-uploading (FR-023). An in-process thread pool lets concurrent jobs proceed
independently so one long GPU job cannot block another (Constitution IV). Redis/Celery slot
into the same ``JobQueue`` interface in a later phase (PRD 6.1).
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.jobs.models import Job, JobStage, JobStatus

# Stages that may be absent without failing a job (optional clean/detail passes).
OPTIONAL_STAGES: frozenset[JobStage] = frozenset({JobStage.CLEAN, JobStage.DETAIL})

StageHandler = Callable[["Job", "JobContext"], None]


class StageNotReadyError(RuntimeError):
    """A required stage has no handler registered yet (delivered in a later story)."""


class UnknownJobError(KeyError):
    """Requested job id is not in the store."""


@dataclass
class JobContext:
    """Shared services handed to every stage handler."""

    uploads: dict[str, Any] = field(default_factory=dict)
    cache: Any | None = None
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class StageRegistry:
    _handlers: dict[JobStage, StageHandler] = field(default_factory=dict)

    def register(self, stage: JobStage, handler: StageHandler) -> None:
        self._handlers[stage] = handler

    def get(self, stage: JobStage) -> StageHandler | None:
        return self._handlers.get(stage)

    def is_registered(self, stage: JobStage) -> bool:
        return stage in self._handlers


class JobStore:
    """Thread-safe in-memory job registry (MVP; a DB-backed store can replace it)."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()

    def add(self, job: Job) -> Job:
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job:
        with self._lock:
            if job_id not in self._jobs:
                raise UnknownJobError(job_id)
            return self._jobs[job_id]

    def all(self) -> list[Job]:
        with self._lock:
            return list(self._jobs.values())


class PipelineRunner:
    def __init__(
        self,
        store: JobStore,
        registry: StageRegistry,
        context: JobContext | None = None,
        *,
        on_progress: Callable[[Job], None] | None = None,
    ) -> None:
        self.store = store
        self.registry = registry
        self.context = context or JobContext()
        self.on_progress = on_progress

    def run(self, job_id: str) -> Job:
        """Run/resume a job through its stages. Never raises for stage failures —
        the job is marked failed so the client can retry (FR-023)."""
        job = self.store.get(job_id)
        if job.status is JobStatus.DONE:
            return job
        if job.status in (JobStatus.QUEUED, JobStatus.FAILED):
            # A fresh or retried job (FR-023) enters RUNNING; completed stages are kept.
            job.transition(JobStatus.RUNNING)

        for stage in self._pending_stages(job):
            handler = self.registry.get(stage)
            if handler is None:
                if stage in OPTIONAL_STAGES:
                    job.complete_stage(stage)
                    continue
                # A required stage that a later story has not delivered yet fails cleanly,
                # preserving earlier stages so the job can be resumed.
                job.fail(f"stage {stage.value} not implemented")
                return job
            job.mark_running(stage)
            try:
                handler(job, self.context)
            except Exception as exc:  # noqa: BLE001 - record & fail, keep prior stages
                job.fail(str(exc))
                return job
            job.complete_stage(stage)
            if self.on_progress:
                self.on_progress(job)

            if stage is JobStage.STORE and job.settings.require_approval:
                # 4K master is stored (stage G); hold before the cut (stage H) so the user
                # can review the master. GEOMETRY stays incomplete and resumes on approve().
                job.pause_for_approval()
                if self.on_progress:
                    self.on_progress(job)
                return job

        job.finish()
        if self.on_progress:
            self.on_progress(job)
        return job

    @staticmethod
    def _pending_stages(job: Job) -> list[JobStage]:
        start = job.next_incomplete_stage()
        ordered = JobStage.ordered()
        if start is None:
            return []
        return ordered[ordered.index(start) :]


class JobQueue:
    """In-process worker pool draining a submission queue (concurrent, non-blocking)."""

    def __init__(self, runner_factory: Callable[[], PipelineRunner], *, workers: int = 2) -> None:
        self._runner_factory = runner_factory
        self._queue: queue.Queue[str] = queue.Queue()
        self._workers: list[threading.Thread] = []
        self._running = threading.Event()
        self._n = workers

    def start(self) -> None:
        if self._running.is_set():
            return
        self._running.set()
        for i in range(self._n):
            t = threading.Thread(target=self._loop, name=f"job-worker-{i}", daemon=True)
            t.start()
            self._workers.append(t)

    def stop(self, *, timeout: float = 1.0) -> None:
        self._running.clear()
        for _ in self._workers:
            self._queue.put("")  # wake each worker
        for t in self._workers:
            t.join(timeout=timeout)
        self._workers.clear()

    def submit(self, job_id: str) -> None:
        self._queue.put(job_id)

    def _loop(self) -> None:
        runner = self._runner_factory()
        while self._running.is_set():
            try:
                job_id = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if not job_id:
                break
            try:
                runner.run(job_id)
            finally:
                self._queue.task_done()

    def join(self) -> None:
        """Block until all currently queued jobs are processed (for tests)."""
        self._queue.join()
