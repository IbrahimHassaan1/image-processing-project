"""Save/resume progress state (T048, US4) — FR-019, data-model ProgressState.

Persists a player's exact state for a job: per-piece position/group/rotation/solved
plus the elapsed timer, so closing and reopening restores the puzzle precisely
(SC-006). Pure stdlib module like ``jobs.models``; the MVP store is in-memory and
thread-safe (matching ``JobStore``), with a DB/durable store slot-in-ready behind the
same interface for a later phase.

Validation rules (data-model.md §ProgressState):
* ``job_id`` required; piece ids must be unique;
* ``elapsed`` is a non-negative number of seconds;
* every recorded position is finite (no NaN/inf sneaking into a restore).
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def _now() -> datetime:
    return datetime.now(UTC)


class ProgressValidationError(ValueError):
    """Saved state is malformed and must not poison a resume."""


@dataclass(frozen=True)
class PiecePlacement:
    """Live state of one piece: board position, group id, rotation, solved flag."""

    piece_id: str
    x: float
    y: float
    group_id: str | None = None
    rotation: int = 0  # quarter turns; 0 when rotate mode is off (FR-017)
    solved: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "piece_id": self.piece_id,
            "x": self.x,
            "y": self.y,
            "group_id": self.group_id,
            "rotation": self.rotation,
            "solved": self.solved,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PiecePlacement:
        try:
            pid = str(raw["piece_id"])
            x = float(raw["x"])
            y = float(raw["y"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ProgressValidationError(f"piece placement needs piece_id/x/y: {raw!r}") from exc
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ProgressValidationError(f"placement for {pid} has non-finite position")
        group = raw.get("group_id")
        rotation = int(raw.get("rotation", 0))
        return cls(
            piece_id=pid,
            x=x,
            y=y,
            group_id=None if group is None else str(group),
            rotation=rotation % 4,
            solved=bool(raw.get("solved", False)),
        )


@dataclass
class ProgressState:
    """Saved play state for one job (data-model.md §ProgressState)."""

    job_id: str
    placements: list[PiecePlacement] = field(default_factory=list)
    elapsed: float = 0.0  # seconds of play time, restored on resume (FR-019)
    updated_at: datetime = field(default_factory=_now)

    def __post_init__(self) -> None:
        if not self.job_id:
            raise ProgressValidationError("job_id is required")
        if self.elapsed < 0 or not math.isfinite(self.elapsed):
            raise ProgressValidationError("elapsed must be a non-negative finite number")

    # --- serialisation --------------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "pieces": [p.as_dict() for p in self.placements],
            "elapsed": self.elapsed,
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ProgressState:
        try:
            job_id = str(raw["job_id"])
            pieces = [PiecePlacement.from_dict(p) for p in raw.get("pieces", [])]
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ProgressValidationError):
                raise
            raise ProgressValidationError(f"malformed progress payload: {raw!r}") from exc
        ids = [p.piece_id for p in pieces]
        if len(ids) != len(set(ids)):
            raise ProgressValidationError("duplicate piece_id in saved progress")
        return cls(job_id=job_id, placements=pieces, elapsed=float(raw.get("elapsed", 0.0)))

    # --- queries ---------------------------------------------------------------
    @property
    def solved_count(self) -> int:
        return sum(1 for p in self.placements if p.solved)

    def progress_fraction(self) -> float:
        """0..1 completion for the HUD progress bar (FR-019/FR-032)."""
        if not self.placements:
            return 0.0
        return self.solved_count / len(self.placements)


class ProgressStore:
    """Thread-safe in-memory save/resume store keyed by job (MVP; DB-ready interface)."""

    def __init__(self) -> None:
        self._states: dict[str, ProgressState] = {}
        self._lock = threading.RLock()

    def save(self, state: ProgressState) -> ProgressState:
        with self._lock:
            state.updated_at = _now()
            self._states[state.job_id] = state
        return state

    def load(self, job_id: str) -> ProgressState | None:
        with self._lock:
            return self._states.get(job_id)

    def delete(self, job_id: str) -> bool:
        """Explicit clear (also used by retention sweep for deleted jobs, FR-024)."""
        with self._lock:
            return self._states.pop(job_id, None) is not None

    def jobs(self) -> list[str]:
        with self._lock:
            return list(self._states)
