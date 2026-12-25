"""Grid-selection unit tests (T016) — FR-012, research R6.

Across many aspect ratios and all three tiers, the chosen grid must keep the piece count
within +/-2% of the requested tier and the cells near-square.
"""

from __future__ import annotations

import pytest

from backend.config import PIECE_TIERS, TIER_TOLERANCE
from backend.puzzle.grid import GridError, select_grid, within_tolerance

# 20 distinct master aspect ratios (landscape, portrait and near-square).
ASPECT_RATIOS: list[tuple[int, int]] = [
    (3840, 2160),
    (2160, 3840),
    (4000, 3000),
    (3000, 4000),
    (3840, 2880),
    (2880, 3840),
    (5000, 2000),
    (2000, 5000),
    (3840, 1000),
    (1000, 3840),
    (1920, 1080),
    (1080, 1920),
    (2560, 1440),
    (1440, 2560),
    (4096, 2160),
    (2048, 2048),
    (6000, 1500),
    (1500, 6000),
    (3840, 1600),
    (1200, 1200),
]


@pytest.mark.parametrize("width,height", ASPECT_RATIOS)
@pytest.mark.parametrize("tier", PIECE_TIERS)
def test_count_within_tolerance_and_cells_near_square(width: int, height: int, tier: int) -> None:
    grid = select_grid(tier, width, height)

    assert within_tolerance(grid.piece_count, tier), (tier, width, height, grid.piece_count)
    assert abs(grid.piece_count - tier) / tier <= TIER_TOLERANCE

    # Near-square: cell aspect ratio within 40% of 1.0.
    assert 0.6 <= grid.cell_aspect <= 1.4, (tier, width, height, grid.cell_aspect)

    # Grid product equals reported piece count and cells tile the frame.
    assert grid.rows * grid.cols == grid.piece_count
    assert pytest.approx(grid.cell_w * grid.cols, abs=1e-6) == width
    assert pytest.approx(grid.cell_h * grid.rows, abs=1e-6) == height


def test_grid_is_deterministic() -> None:
    a = select_grid(1000, 3840, 2160)
    b = select_grid(1000, 3840, 2160)
    assert a == b


def test_invalid_inputs_raise() -> None:
    with pytest.raises(GridError):
        select_grid(0, 3840, 2160)
    with pytest.raises(GridError):
        select_grid(500, 0, 2160)
