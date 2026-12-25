"""Border flat-edge and corner logic (T022) — FR-014.

Outer pieces have flat edges on the puzzle boundary and there are exactly four corner
pieces. This module is the single source of truth for those flags so the slicer, the
reassembly test (US3) and the client player all agree.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BorderFlags:
    top: bool
    right: bool
    bottom: bool
    left: bool

    @property
    def is_border(self) -> bool:
        return self.top or self.right or self.bottom or self.left

    @property
    def is_corner(self) -> bool:
        horizontals = (self.top, self.bottom)
        verticals = (self.left, self.right)
        return any(horizontals) and any(verticals)

    def as_dict(self) -> dict[str, bool]:
        return {"top": self.top, "right": self.right, "bottom": self.bottom, "left": self.left}


def border_flags(rows: int, cols: int, row: int, col: int) -> BorderFlags:
    """Flat-edge flags for the piece at (row, col): True where the edge is on the outer border."""
    return BorderFlags(
        top=row == 0,
        bottom=row == rows - 1,
        left=col == 0,
        right=col == cols - 1,
    )


def corner_count(rows: int, cols: int) -> int:
    """A rectangular grid always has exactly four corners (guard against 1xN degenerate cases)."""
    if rows < 2 or cols < 2:
        return 0
    return 4
