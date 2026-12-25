"""Cut-style geometry rules (T039, US3) — FR-013.

Single source of truth for how a style turns grid cells into piece rectangles:

* ``classic`` — interlocking tabs/blanks; each piece keeps a padded bbox that covers
  the knob overhang (``tab_pad_fraction`` of a cell on every side);
* ``straight-grid`` — exact rectangles: zero padding, and the shared border between
  two neighbours is one integer line computed as ``floor((i+1) * cell)`` so both
  sides always agree (no rounding gap, no rounding overlap — Constitution I).

The slicer, the reassembly test (T037) and the determinism test (T038) all derive
cell boundaries from ``cell_bounds`` so they cannot drift apart.
"""

from __future__ import annotations

CLASSIC = "classic"
STRAIGHT_GRID = "straight-grid"
DOUBLE_KNOB = "double-knob"
INWARD_CURVE = "inward-curve"
TAB_SLOT = "tab-slot"
CUT_STYLES: frozenset[str] = frozenset(
    {CLASSIC, STRAIGHT_GRID, DOUBLE_KNOB, INWARD_CURVE, TAB_SLOT}
)

#: Interlocking bbox padding per side, as a fraction of the cell size. Covers the largest
#: possible knob/tab (classic max size 0.28 + bulge; tab-slot depth capped at 0.3), so a
#: padded cell always contains its overhang. ``straight-grid`` uses none of this.
TAB_PAD_FRACTION = 0.3

IntRect = tuple[int, int, int, int]


def is_valid_style(style: str) -> bool:
    return style in CUT_STYLES


def tab_pad(cell_w: float, cell_h: float, style: str) -> tuple[float, float]:
    """Per-side padding in master pixels for one cell of the style."""
    if style == STRAIGHT_GRID:
        return (0.0, 0.0)
    return (cell_w * TAB_PAD_FRACTION, cell_h * TAB_PAD_FRACTION)


def cell_bounds(
    row: int,
    col: int,
    rows: int,
    cols: int,
    master_w: int,
    master_h: int,
    *,
    style: str,
    cell_w: float,
    cell_h: float,
) -> IntRect:
    """Integer (x, y, x_end, y_end) of a piece's cut region, clamped to the master.

    ``straight-grid`` uses an exact integer partition — every border line is computed
    once as ``floor(i * master / count)``, so two neighbours always share the identical
    line: zero gaps, zero overlaps (the shared integer division is the guarantee).
    ``classic`` keeps the slicer's padded cell box (cell extent + tab padding, clamped);
    its interlocking border is defined by the edge curves, not the bbox seams.
    """
    if style == STRAIGHT_GRID:
        return (
            (col * master_w) // cols,
            (row * master_h) // rows,
            min(((col + 1) * master_w) // cols, master_w),
            min(((row + 1) * master_h) // rows, master_h),
        )
    pad_x, pad_y = tab_pad(cell_w, cell_h, style)
    x0 = max(0, int(round(col * cell_w - pad_x)))
    y0 = max(0, int(round(row * cell_h - pad_y)))
    x1 = min(master_w, int(round((col + 1) * cell_w + pad_x)))
    y1 = min(master_h, int(round((row + 1) * cell_h + pad_y)))
    return (x0, y0, x1, y1)
