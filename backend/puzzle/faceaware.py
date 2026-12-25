"""Piece-aware cut costs (T059) — research R9 (R3), FR-014 adjacency.

Measures how much a protected region (a detected face/subject) is *cut through* by a
puzzle's piece outlines, and proposes the small grid offset that protects it best —
the "cut cost" of PRD §8.4 expressed over real geometry rather than the abstract grid.

The outlines come from ``backend.export.geometry`` (the same exact shared-edge math
the print templates use), and the candidate offsets are applied consistently to BOTH
neighbours' outlines via the integer-partition shift, so a suggestion can never
introduce a gap/overlap (Constitution I holds for every evaluated variant).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from backend.export.geometry import flatten_outline

Box = Mapping[str, float]  # {"x", "y", "w", "h"} in master pixels

#: Offsets per axis tried around the current partition, in pixels (±half a cell max).
DEFAULT_SEARCH_STEP = 8


def _point_in_polygon(px: float, py: float, poly: Sequence[tuple[float, float]]) -> bool:
    """Standard even-odd ray test."""
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _box_corners(box: Box) -> list[tuple[float, float]]:
    x, y, w, h = float(box["x"]), float(box["y"]), float(box["w"]), float(box["h"])
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def crosses(box: Box, outline: Sequence[tuple[float, float]]) -> bool:
    """True when the protected box and the piece outline mutually overlap (a cut)."""
    corners = _box_corners(box)
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    ob = (min(xs), min(ys), max(xs), max(ys))
    bb = (corners[0][0], corners[0][1], corners[2][0], corners[2][1])
    if bb[2] <= ob[0] or bb[0] >= ob[2] or bb[3] <= ob[1] or bb[1] >= ob[3]:
        return False  # AABB-disjoint: no overlap possible
    if any(_point_in_polygon(cx, cy, outline) for cx, cy in corners):
        return True
    return any(_point_in_polygon(x, y, corners) for x, y in outline[::4])


def _outline_shifted(payload: Mapping[str, Any], piece: Mapping[str, Any], offset: tuple[int, int]):
    dx, dy = offset
    return [(x + dx, y + dy) for x, y in flatten_outline(payload, piece)]


def crossing_piece_count(
    payload: Mapping[str, Any], boxes: Sequence[Box], *, offset: tuple[int, int] = (0, 0)
) -> int:
    """How many pieces cut through at least one protected region at this grid offset."""
    return _crossing_count_from(_all_outlines(payload), boxes, offset)


def _all_outlines(payload: Mapping[str, Any]) -> list[list[tuple[float, float]]]:
    """Flattened outlines for every piece — computed once per payload per scan."""
    return [flatten_outline(payload, piece) for piece in payload["pieces"]]


def _crossing_count_from(
    outlines: list[list[tuple[float, float]]],
    boxes: Sequence[Box],
    offset: tuple[int, int],
) -> int:
    dx, dy = offset
    count = 0
    for outline in outlines:
        moved = [(x + dx, y + dy) for x, y in outline]
        if any(crosses(b, moved) for b in boxes):
            count += 1
    return count


def best_cut_offset(
    payload: Mapping[str, Any],
    boxes: Sequence[Box],
    *,
    max_shift_px: int = 72,
    step_px: int = 24,
    refine_px: int = 6,
) -> tuple[int, int]:
    """Grid shift (px) minimising cut-through of the protected regions.

    Deterministic coarse-to-fine neighborhood scan (±k*step on both axes, then a
    finer pass around the winner) — same inputs, same answer, every time
    (Constitution III). (0, 0) wins ties, so an unprotected puzzle is never
    needlessly shifted.
    """
    if not boxes:
        return (0, 0)
    outlines = _all_outlines(payload)
    best = (0, 0)
    best_cost = _crossing_count_from(outlines, boxes, best)
    for center, step in (((0, 0), step_px), (best, refine_px)):
        span = range(step, max(step, max_shift_px if step == step_px else step * 2) + 1, step)
        deltas = [0, *span, *[(-s) for s in span]]
        for dx in deltas:
            for dy in deltas:
                cand = (center[0] + dx, center[1] + dy)
                if cand == best:
                    continue
                cost = _crossing_count_from(outlines, boxes, cand)
                if cost < best_cost:
                    best, best_cost = cand, cost
                    if cost == 0:
                        return best
    return best


def faceaware_score(
    payload: Mapping[str, Any], boxes: Sequence[Box], *, offset: tuple[int, int] = (0, 0)
) -> float:
    """1.0 = nothing protected is cut; 0.0 = every piece crosses a protected region."""
    total = len(payload["pieces"])
    if not total or not boxes:
        return 1.0
    crossed = crossing_piece_count(payload, boxes, offset=offset)
    return 1.0 - crossed / total
