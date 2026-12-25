"""Puzzle grid selection (T020) — Constitution I, FR-012, research R6.

Chooses rows/cols so the piece count lands within +/-2% of the requested tier while
keeping cells as close to square as possible. The seed column is derived from the frame
aspect (``cols = round(sqrt(N * W / H))``); a small neighbourhood is searched to minimise
count error plus cell-aspect error. Raises if nothing satisfies the tolerance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.config import TIER_TOLERANCE


class GridError(ValueError):
    """No grid within the piece-count tolerance."""


@dataclass(frozen=True)
class Grid:
    rows: int
    cols: int
    cell_w: float
    cell_h: float

    @property
    def piece_count(self) -> int:
        return self.rows * self.cols

    @property
    def cell_aspect(self) -> float:
        return self.cell_w / self.cell_h

    def as_dict(self) -> dict[str, float | int]:
        return {
            "rows": self.rows,
            "cols": self.cols,
            "cell_w": round(self.cell_w, 3),
            "cell_h": round(self.cell_h, 3),
        }


def within_tolerance(count: int, tier: int, tolerance: float = TIER_TOLERANCE) -> bool:
    return abs(count - tier) / tier <= tolerance


def select_grid(
    tier: int,
    width: int,
    height: int,
    *,
    tolerance: float = TIER_TOLERANCE,
    aspect_weight: float = 0.3,
) -> Grid:
    """Return the best rows/cols grid for ``tier`` pieces over a ``width`` x ``height`` frame."""
    if tier <= 0 or width <= 0 or height <= 0:
        raise GridError("tier, width and height must all be positive")

    aspect = width / height
    seed_cols = max(1, round(math.sqrt(tier * aspect)))
    radius = max(4, seed_cols // 4)

    best: tuple[float, Grid] | None = None
    for delta in range(-radius, radius + 1):
        cols = seed_cols + delta
        if cols < 1:
            continue
        rows = round(tier / cols)
        if rows < 1:
            continue
        count = cols * rows
        count_err = abs(count - tier) / tier
        if count_err > tolerance:
            continue
        cell_w = width / cols
        cell_h = height / rows
        aspect_err = abs(cell_w / cell_h - 1.0)
        score = count_err + aspect_weight * aspect_err
        grid = Grid(rows=rows, cols=cols, cell_w=cell_w, cell_h=cell_h)
        if best is None or score < best[0]:
            best = (score, grid)

    if best is None:
        raise GridError(f"no grid within +/-{tolerance:.0%} of {tier} pieces")
    return best[1]
