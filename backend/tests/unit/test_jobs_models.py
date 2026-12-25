"""Unit tests for the job state machine and entities (T007)."""

from __future__ import annotations

import pytest

from backend.jobs.models import (
    IllegalTransitionError,
    Job,
    JobSettings,
    JobStage,
    JobStatus,
    Upload,
    assert_transition,
)


def test_stages_are_eight_in_order() -> None:
    assert [s.value for s in JobStage.ordered()] == ["A", "B", "C", "D", "E", "F", "G", "H"]


def test_stage_next_chain() -> None:
    assert JobStage.DECODE.next() is JobStage.ANALYSE
    assert JobStage.GEOMETRY.next() is None


@pytest.mark.parametrize(
    "current,target",
    [
        (JobStatus.QUEUED, JobStatus.RUNNING),
        (JobStatus.RUNNING, JobStatus.DONE),
        (JobStatus.RUNNING, JobStatus.FAILED),
        (JobStatus.FAILED, JobStatus.RUNNING),
    ],
)
def test_allowed_transitions(current: JobStatus, target: JobStatus) -> None:
    assert_transition(current, target)  # does not raise


@pytest.mark.parametrize(
    "current,target",
    [
        (JobStatus.QUEUED, JobStatus.DONE),
        (JobStatus.DONE, JobStatus.RUNNING),
        (JobStatus.FAILED, JobStatus.DONE),
    ],
)
def test_illegal_transitions_raise(current: JobStatus, target: JobStatus) -> None:
    with pytest.raises(IllegalTransitionError):
        assert_transition(current, target)


def test_progress_and_resume_across_stages() -> None:
    job = Job.new(JobSettings(upload_id="u1"))
    assert job.status is JobStatus.QUEUED

    job.mark_running(JobStage.DECODE)
    assert job.status is JobStatus.RUNNING
    job.complete_stage(JobStage.DECODE)
    assert job.progress == pytest.approx(1 / 8)

    # Resume picks the first stage not yet completed.
    assert job.next_incomplete_stage() is JobStage.ANALYSE

    for stage in JobStage.ordered()[1:-1]:
        job.complete_stage(stage)
    assert job.next_incomplete_stage() is JobStage.GEOMETRY

    job.complete_stage(JobStage.GEOMETRY)
    job.finish()
    assert job.status is JobStatus.DONE
    assert job.progress == 1.0


def test_fail_then_retry_resumes_at_failed_stage() -> None:
    job = Job.new(JobSettings(upload_id="u1"))
    job.mark_running(JobStage.DECODE)
    job.complete_stage(JobStage.DECODE)
    job.fail("boom")
    assert job.status is JobStatus.FAILED
    assert job.error == "boom"
    # Earlier stage preserved; resume at the next incomplete one (Constitution III).
    assert JobStage.DECODE in job.completed_stages
    assert job.next_incomplete_stage() is JobStage.ANALYSE


def test_upload_short_side() -> None:
    up = Upload.create(path="p", fmt="jpg", width=400, height=1200)
    assert up.short_side == 400
