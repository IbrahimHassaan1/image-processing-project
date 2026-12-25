"""Unit tests for the staged, resumable job runner and queue (T010) — FR-023, Const III/IV."""

from __future__ import annotations

import pytest

from backend.jobs.models import Job, JobSettings, JobStage, JobStatus
from backend.jobs.worker import (
    JobContext,
    JobQueue,
    JobStore,
    PipelineRunner,
    StageRegistry,
    UnknownJobError,
)


def _all_stages(except_: set[JobStage] | None = None) -> StageRegistry:
    reg = StageRegistry()
    for stage in JobStage.ordered():
        if except_ and stage in except_:
            continue
        reg.register(stage, lambda job, ctx: None)
    return reg


def test_job_store_add_get_and_unknown() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    assert store.get(job.id) is job
    assert job in store.all()
    with pytest.raises(UnknownJobError):
        store.get("nope")


def test_stage_registry_register_and_lookup() -> None:
    reg = StageRegistry()
    assert reg.is_registered(JobStage.DECODE) is False
    reg.register(JobStage.DECODE, lambda job, ctx: None)
    assert reg.is_registered(JobStage.DECODE) is True
    assert reg.get(JobStage.UPSCALE) is None


def test_runner_completes_all_stages() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    runner = PipelineRunner(store, _all_stages())
    done = runner.run(job.id)
    assert done.status is JobStatus.DONE
    assert done.progress == 1.0
    assert [s.value for s in done.completed_stages] == ["A", "B", "C", "D", "E", "F", "G", "H"]


def test_runner_treats_optional_stages_as_noop() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    # CLEAN (D) and DETAIL (F) are optional; missing handlers must not fail the job.
    runner = PipelineRunner(store, _all_stages(except_={JobStage.CLEAN, JobStage.DETAIL}))
    done = runner.run(job.id)
    assert done.status is JobStatus.DONE
    assert JobStage.CLEAN in done.completed_stages


def test_runner_fails_on_missing_required_stage() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    runner = PipelineRunner(store, _all_stages(except_={JobStage.DECODE}))
    failed = runner.run(job.id)
    assert failed.status is JobStatus.FAILED
    assert "DECODE" in failed.error.upper() or "A" in failed.error


def test_runner_records_error_and_keeps_completed_stages() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)

    def boom(job_, ctx_) -> None:
        raise RuntimeError("engine exploded")

    reg = _all_stages()
    reg.register(JobStage.UPSCALE, boom)
    failed = PipelineRunner(store, reg).run(job.id)
    assert failed.status is JobStatus.FAILED
    assert failed.error == "engine exploded"
    # Constitution III: earlier completed stages are preserved for resume.
    assert JobStage.DECODE in failed.completed_stages


def test_runner_resumes_without_re_running_completed_stages() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    # Pretend A and B already completed (e.g. after a prior partial run).
    job.mark_running(JobStage.DECODE)
    job.complete_stage(JobStage.DECODE)
    job.complete_stage(JobStage.ANALYSE)
    store.add(job)

    visited: list[JobStage] = []
    reg = StageRegistry()
    for stage in JobStage.ordered():
        reg.register(stage, lambda job_, ctx_, s=stage: visited.append(s))

    done = PipelineRunner(store, reg).run(job.id)
    assert done.status is JobStatus.DONE
    # The two already-done stages must not run again.
    assert JobStage.DECODE not in visited
    assert JobStage.ANALYSE not in visited
    assert JobStage.UPSCALE in visited


def test_runner_retries_a_failed_job_without_illegal_transition() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    # Empty registry: every required stage is undelivered, so the first run fails.
    runner = PipelineRunner(store, StageRegistry())
    first = runner.run(job.id)
    assert first.status is JobStatus.FAILED
    # Re-running a FAILED job (FR-023 retry) must move FAILED -> RUNNING, not raise.
    second = runner.run(job.id)
    assert second.status is JobStatus.FAILED
    assert "not implemented" in second.error


def test_job_queue_processes_submitted_jobs() -> None:
    store = JobStore()
    job = Job.new(JobSettings(upload_id="u1"))
    store.add(job)
    registry = _all_stages()
    context = JobContext()

    queue = JobQueue(lambda: PipelineRunner(store, registry, context), workers=1)
    queue.start()
    try:
        queue.submit(job.id)
        queue.join()
    finally:
        queue.stop()
    assert store.get(job.id).status is JobStatus.DONE
