"""Unit tests for save/resume state (T043/T048, US4) — FR-019, data-model ProgressState.

Covers the exact-restore guarantee: a serialised state round-trips without losing a
single field, and malformed saves are rejected loudly so they can never poison a
later resume.
"""

from __future__ import annotations

import math

import pytest

from backend.jobs.progress import (
    PiecePlacement,
    ProgressState,
    ProgressStore,
    ProgressValidationError,
)

pytestmark = [pytest.mark.unit]


def _sample() -> ProgressState:
    return ProgressState(
        job_id="job-1",
        placements=[
            PiecePlacement("p0", 10.5, 20.25, group_id="g1", rotation=1, solved=True),
            PiecePlacement("p1", -3.0, 7.0),
            PiecePlacement("p2", 0.0, 0.0, group_id="g1", rotation=3),
        ],
        elapsed=125.5,
    )


class TestRoundTrip:
    def test_full_round_trip_preserves_every_field(self) -> None:
        state = _sample()
        restored = ProgressState.from_dict(state.as_dict())
        assert restored.job_id == state.job_id
        assert restored.elapsed == state.elapsed
        assert [p.as_dict() for p in restored.placements] == [p.as_dict() for p in state.placements]

    def test_empty_pieces_list_is_valid(self) -> None:
        restored = ProgressState.from_dict({"job_id": "j", "pieces": [], "elapsed": 0})
        assert restored.placements == []
        assert restored.progress_fraction() == 0.0

    def test_progress_fraction_and_solved_count(self) -> None:
        state = _sample()
        assert state.solved_count == 1
        assert state.progress_fraction() == pytest.approx(1 / 3)


class TestValidation:
    def test_missing_job_id_rejected(self) -> None:
        with pytest.raises(ProgressValidationError):
            ProgressState.from_dict({"pieces": []})

    def test_duplicate_piece_ids_rejected(self) -> None:
        raw = {
            "job_id": "j",
            "pieces": [
                {"piece_id": "a", "x": 0, "y": 0},
                {"piece_id": "a", "x": 1, "y": 1},
            ],
        }
        with pytest.raises(ProgressValidationError, match="duplicate"):
            ProgressState.from_dict(raw)

    def test_nan_position_rejected(self) -> None:
        raw = {"job_id": "j", "pieces": [{"piece_id": "a", "x": math.nan, "y": 0}]}
        with pytest.raises(ProgressValidationError, match="non-finite"):
            ProgressState.from_dict(raw)

    def test_negative_elapsed_rejected(self) -> None:
        with pytest.raises(ProgressValidationError):
            ProgressState(job_id="j", elapsed=-1.0)

    def test_placement_missing_fields_rejected(self) -> None:
        with pytest.raises(ProgressValidationError):
            PiecePlacement.from_dict({"piece_id": "a"})

    def test_rotation_normalised_to_quarter_turns(self) -> None:
        p = PiecePlacement.from_dict({"piece_id": "a", "x": 0, "y": 0, "rotation": 5})
        assert p.rotation == 1


class TestStore:
    def test_save_load_delete_cycle(self) -> None:
        store = ProgressStore()
        assert store.load("job-1") is None
        store.save(_sample())
        loaded = store.load("job-1")
        assert loaded is not None and loaded.elapsed == 125.5
        assert store.jobs() == ["job-1"]
        assert store.delete("job-1") is True
        assert store.delete("job-1") is False
        assert store.load("job-1") is None

    def test_overwrite_keeps_latest_state(self) -> None:
        store = ProgressStore()
        store.save(_sample())
        newer = ProgressState(job_id="job-1", elapsed=999.0)
        store.save(newer)
        assert store.load("job-1").elapsed == 999.0  # type: ignore[union-attr]
