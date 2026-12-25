"""Export cut-line geometry (US5) — the single source of truth behind SVG/PDF/PNG exports.

Turns a puzzle payload (``contracts/puzzle-schema.md``) into drawable outlines:

* every cell boundary is the exact integer partition ``floor(i * master / count)`` —
  the same line is shared by both neighbours, so cut lines are gap-free with no
  rounding drift (Constitution I);
* each interior edge is expressed as the chain of cubic/line segments stored once in the
  payload (``curve.segments`` in normalised edge space); the owner piece draws it with the
  curve's own sign, the mirrored neighbour draws the identical geometry flipped — one
  tab, one matching blank, never two approximations;
* consumers get either exact cubic segments (SVG ``C`` commands, PDF Bézier ops) or a
  flattened polyline (raster piece masks), so the vector template and the rasterised
  piece PNGs describe the same outline (PRD FR-34 "align at 100 %").
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

#: Samples used when flattening a cubic for raster polygons (piece masks / IoU checks).
CURVE_SAMPLES = 16

Point = tuple[float, float]
#: A boundary segment: cubic ``(kind, p0, c1, c2, p1)`` or line ``(kind, p0, p1)``.
Segment = tuple[Any, ...]


def cell_rect(payload: Mapping[str, Any], row: int, col: int) -> tuple[float, float, float, float]:
    """Exact cell rectangle ``(x0, y0, x1, y1)`` in master pixels (integer partition).

    Shared borders are computed once per line from the master size, so neighbours
    always agree on the same boundary (no ±1 px seam drift).
    """
    master = payload["master"]
    grid = payload["grid"]
    w, h = int(master["width"]), int(master["height"])
    rows, cols = int(grid["rows"]), int(grid["cols"])
    return (
        (col * w) / cols,
        (row * h) / rows,
        ((col + 1) * w) / cols,
        ((row + 1) * h) / rows,
    )


def _pt(x: float, y: float) -> Point:
    return (round(x, 6), round(y, 6))


def _expand_curve(
    start: Point, end: Point, perp: Point, curve: Mapping[str, Any] | None
) -> list[Segment]:
    """Expand one normalised edge curve into absolute master-pixel segments start->end.

    ``curve`` is a chain of normalised segments (cubic ``C`` / line ``L``) authored in edge
    space (``u`` along 0..1, ``v`` along the bulge). The owner 'a' piece draws the chain
    directly; the mirrored 'b' owner reflects the identical segments about the edge line
    (see :func:`_invert`) — one shared curve, one tab, one matching blank (Constitution I).
    A closing line is appended only if the chain does not already land on ``end``.
    """
    if not curve:
        return [("line", start, end)]
    along = (end[0] - start[0], end[1] - start[1])

    def mp(p: Sequence[float]) -> Point:
        u, v = p[0], p[1]
        return _pt(
            start[0] + u * along[0] + v * perp[0],
            start[1] + u * along[1] + v * perp[1],
        )

    segs: list[Segment] = []
    for s in curve.get("segments", []):
        if s["k"] == "L":
            segs.append(("line", mp(s["p0"]), mp(s["p1"])))
        else:
            segs.append(("cubic", mp(s["p0"]), mp(s["c1"]), mp(s["c2"]), mp(s["p1"])))
    if not segs:
        return [("line", start, end)]
    last_end = segs[-1][-1]
    if (round(last_end[0], 3), round(last_end[1], 3)) != (round(end[0], 3), round(end[1], 3)):
        segs.append(("line", last_end, end))
    return segs


def _invert(segments: list[Segment], line_origin: Point, normal: Point) -> list[Segment]:
    """Mirror segments about the edge line (plain owner 'a' geometry -> mirrored owner 'b').

    The reflection is over the infinite line through ``line_origin`` with unit
    ``normal``, so points already ON the line (straight-chain endpoints) stay put.
    """

    def flip(p: Point) -> Point:
        dx, dy = p[0] - line_origin[0], p[1] - line_origin[1]
        proj = dx * normal[0] + dy * normal[1]
        return _pt(p[0] - 2 * proj * normal[0], p[1] - 2 * proj * normal[1])

    out: list[Segment] = []
    for seg in segments:
        if seg[0] == "line":
            out.append(("line", flip(seg[1]), flip(seg[2])))
        else:
            out.append(("cubic", seg[1], flip(seg[2]), flip(seg[3]), flip(seg[4])))
    return out


def _reverse(segments: list[Segment]) -> list[Segment]:
    """Reverse segment order (path walked end→start) with each cubic's handles swapped."""
    out: list[Segment] = []
    for seg in reversed(segments):
        if seg[0] == "line":
            out.append(("line", seg[2], seg[1]))
        else:
            out.append(("cubic", seg[4], seg[3], seg[2], seg[1]))
    return out


def _edge_by_id(payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {str(e["edge_id"]): e for e in payload.get("edges", [])}


def piece_outline_segments(payload: Mapping[str, Any], piece: Mapping[str, Any]) -> list[Segment]:
    """Closed clockwise outline (N→E→S→W) of one piece in master pixel coordinates."""
    grid = piece["grid"]
    row, col = int(grid["row"]), int(grid["col"])
    x0, y0, x1, y1 = cell_rect(payload, row, col)
    edges = _edge_by_id(payload)
    refs = {e["side"]: e for e in piece["edges"]}

    def edge_segments(side: str, start: Point, end: Point, perp: Point) -> list[Segment]:
        ref = refs.get(side)
        if ref is None:  # outer border: straight frame line
            return [("line", start, end)]
        edge = edges[str(ref["edge_id"])]
        chain = edge.get("curve")
        between = edge["between"]
        a_id = str(piece["id"]) == str(between[0])
        segs = _expand_curve(start, end, perp, chain if isinstance(chain, Mapping) else None)
        if not a_id:
            # This piece is the 'b' owner: the same edge line, bulge on the other side.
            segs = _invert(segs, start, perp)
        return segs

    along_x = (1.0, 0.0)
    along_y = (0.0, 1.0)
    neg_x = (-1.0, 0.0)
    neg_y = (0.0, -1.0)
    outline: list[Segment] = []
    outline += edge_segments("N", _pt(x0, y0), _pt(x1, y0), along_y)
    outline += edge_segments("E", _pt(x1, y0), _pt(x1, y1), neg_x)
    south = edge_segments("S", _pt(x0, y1), _pt(x1, y1), neg_y)
    outline += _reverse(south)  # clockwise: bottom edge is walked right→left
    west = edge_segments("W", _pt(x0, y0), _pt(x0, y1), along_x)
    outline += _reverse(west)  # clockwise: left edge is walked bottom→top
    return outline


def _eval_cubic(seg: Segment, t: float) -> Point:
    _, p0, c1, c2, p1 = seg
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * p1[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * p1[1]
    return (x, y)


def flatten_outline(payload: Mapping[str, Any], piece: Mapping[str, Any]) -> list[Point]:
    """Piece outline as a closed polyline — raster-safe form of the exact cubics."""
    pts: list[Point] = []
    for seg in piece_outline_segments(payload, piece):
        if seg[0] == "line":
            pts.append(seg[1])
        else:
            pts.append(seg[1])
            for i in range(1, CURVE_SAMPLES + 1):
                pts.append(_eval_cubic(seg, i / CURVE_SAMPLES))
    return pts


def piece_outline_polyline(payload: Mapping[str, Any], piece: Mapping[str, Any]) -> list[Point]:
    """Alias of :func:`flatten_outline` used by tests and the raster exporters."""
    return flatten_outline(payload, piece)


def piece_outline_in_piece_space(
    payload: Mapping[str, Any], piece: Mapping[str, Any]
) -> list[Point]:
    """Flattened outline translated so the piece bbox origin is (0, 0) — for masks."""
    bbox = piece["bbox"]
    ox, oy = float(bbox["x"]), float(bbox["y"])
    return [(x - ox, y - oy) for x, y in flatten_outline(payload, piece)]
