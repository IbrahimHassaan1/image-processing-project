"""Seeded interlocking-edge generator (T021) — Constitution I/III, FR-013/014/015.

Each *interior* edge is defined exactly once as a cubic Bezier tab/blank produced from a
seeded RNG; the neighbouring piece references the same ``edge_id`` marked ``mirrored`` so a
tab on one side is always a matching blank on the other (gap-free reassembly). Every edge's
randomness is derived from ``hash(seed, edge_id)`` alone, so generation is deterministic
and independent of iteration order (FR-015).

``straight-grid`` produces exact rectangles (``curve = null``) per FR-013.
"""

from __future__ import annotations

import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

CLASSIC = "classic"
STRAIGHT_GRID = "straight-grid"
DOUBLE_KNOB = "double-knob"
INWARD_CURVE = "inward-curve"
TAB_SLOT = "tab-slot"


@dataclass(frozen=True)
class EdgeRef:
    edge_id: str
    mirrored: bool


def _piece_id(row: int, col: int) -> str:
    return f"p_{row}_{col}"


def _h_edge_id(row: int, col: int) -> str:
    """Horizontal edge between pieces (row, col) [a] and (row+1, col) [b]."""
    return f"h{row}_{col}"


def _v_edge_id(row: int, col: int) -> str:
    """Vertical edge between pieces (row, col) [a] and (row, col+1) [b]."""
    return f"v{row}_{col}"


def _rng_for(seed: int, edge_id: str) -> random.Random:
    # Stable, order-independent RNG keyed by (seed, edge).
    return random.Random(f"{seed}|{edge_id}")


def _r(x: float) -> float:
    return round(x, 4)


def _cubic(p0: list[float], c1: list[float], c2: list[float], p1: list[float]) -> dict[str, object]:
    return {"k": "C", "p0": p0, "c1": c1, "c2": c2, "p1": p1}


def _line(p0: list[float], p1: list[float]) -> dict[str, object]:
    return {"k": "L", "p0": p0, "p1": p1}


def _knob(x0: float, x1: float, center: float, neck: float, height: float) -> list[dict[str, object]]:
    """One bump from ``(x0,0)`` rising to ``(center,height)`` and back to ``(x1,0)``.

    Expressed as two cubics with a straight neck of half-width ``neck`` either side of the
    peak, so the tab crosses the edge line by exactly ``height`` (normalised units).
    """
    return [
        _cubic(
            [_r(x0), 0.0],
            [_r(center - neck), 0.0],
            [_r(center - neck), _r(height)],
            [_r(center), _r(height)],
        ),
        _cubic(
            [_r(center), _r(height)],
            [_r(center + neck), _r(height)],
            [_r(center + neck), 0.0],
            [_r(x1), 0.0],
        ),
    ]


def _edge_curve(style: str, tab_side: str, params: dict[str, float]) -> dict[str, object]:
    """Normalised edge shape for one cut style; the tab bulges toward the 'a' owner.

    Coordinates are ``(u along the edge 0..1, v perpendicular)``. The chain runs
    ``(0,0) -> (1,0)``; the exporter/client scale ``u`` by the edge length and apply ``v``
    along the bulge vector, reflecting the whole chain for the mirrored ('b') owner — one
    shared curve, one tab, one matching blank (Constitution I). ``straight-grid`` never
    reaches here (its curve is ``null``).
    """
    sign = -1.0 if tab_side == "a" else 1.0
    size = params["size"] * sign
    if style == DOUBLE_KNOB:
        # Two lobes bulging opposite ways: both neighbours carry a knob that interlocks.
        segs = _knob(0.0, 0.5, 0.25, 0.12, size) + _knob(0.5, 1.0, 0.75, 0.12, -size)
    elif style == INWARD_CURVE:
        # A smooth shallow S: each piece is concave on one half and convex on the other.
        amp = params["size"] * 0.75 * sign
        segs = [
            _cubic([0.0, 0.0], [0.17, _r(amp)], [0.33, _r(amp)], [0.5, 0.0]),
            _cubic([0.5, 0.0], [0.67, _r(-amp)], [0.83, _r(-amp)], [1.0, 0.0]),
        ]
    elif style == TAB_SLOT:
        # Angular rectangular tab/slot for a secure straight-sided fit.
        depth = min(0.3, params["size"] + 0.02) * sign
        w = 0.16
        segs = [
            _line([0.0, 0.0], [_r(0.5 - w), 0.0]),
            _line([_r(0.5 - w), 0.0], [_r(0.5 - w), _r(depth)]),
            _line([_r(0.5 - w), _r(depth)], [_r(0.5 + w), _r(depth)]),
            _line([_r(0.5 + w), _r(depth)], [_r(0.5 + w), 0.0]),
            _line([_r(0.5 + w), 0.0], [1.0, 0.0]),
        ]
    else:  # CLASSIC: one knob, one matching hole.
        segs = _knob(0.0, 1.0, params["pos"], params["neck"], size)
    return {"segments": segs}


def iter_interior_edges(rows: int, cols: int) -> Iterator[tuple[str, str, str, str]]:
    """Yield (edge_id, orientation, piece_a, piece_b) for every shared interior edge."""
    for r in range(rows):
        for c in range(cols):
            if r + 1 < rows:
                yield _h_edge_id(r, c), "horizontal", _piece_id(r, c), _piece_id(r + 1, c)
            if c + 1 < cols:
                yield _v_edge_id(r, c), "vertical", _piece_id(r, c), _piece_id(r, c + 1)


def build_edges(
    rows: int, cols: int, seed: int, *, style: str = CLASSIC
) -> list[dict[str, object]]:
    """Produce the ``edges[]`` list for the puzzle schema (one entry per interior edge)."""
    straight = style == STRAIGHT_GRID
    edges: list[dict[str, object]] = []
    for edge_id, orientation, a, b in iter_interior_edges(rows, cols):
        rng = _rng_for(seed, edge_id)
        tab = rng.choice(("a", "b"))
        params = {
            "pos": round(rng.uniform(0.42, 0.58), 4),
            "size": round(rng.uniform(0.2, 0.28), 4),
            "neck": round(rng.uniform(0.14, 0.22), 4),
            "bulge": round(rng.uniform(0.0, 0.08), 4),
        }
        edge: dict[str, object] = {
            "edge_id": edge_id,
            "between": [a, b],
            "orientation": orientation,
            "tab": tab,
            "curve": None if straight else _edge_curve(style, tab, params),
            "params": params,
        }
        edges.append(edge)
    return edges


def piece_edge_refs(rows: int, cols: int) -> dict[str, dict[str, EdgeRef | None]]:
    """Map each piece id to its N/E/S/W edge references (``None`` on outer borders).

    A piece is the 'a' side of its bottom/right edges and the 'b' side of its top/left
    edges, so the mirrored flag flips accordingly — guaranteeing tab/blank pairing.
    """
    refs: dict[str, dict[str, EdgeRef | None]] = {}
    for r in range(rows):
        for c in range(cols):
            north = EdgeRef(_h_edge_id(r - 1, c), mirrored=True) if r > 0 else None
            south = EdgeRef(_h_edge_id(r, c), mirrored=False) if r + 1 < rows else None
            west = EdgeRef(_v_edge_id(r, c - 1), mirrored=True) if c > 0 else None
            east = EdgeRef(_v_edge_id(r, c), mirrored=False) if c + 1 < cols else None
            refs[_piece_id(r, c)] = {"N": north, "E": east, "S": south, "W": west}
    return refs


class EdgeMismatchError(RuntimeError):
    """Published geometry violates the shared-edge mirror invariant (Constitution I)."""


def validate_edge_matching(
    pieces: Sequence[dict[str, Any]], edges: Sequence[dict[str, Any]]
) -> None:
    """FR-014 gate: every interior edge is referenced by exactly its two ``between``
    owners — one plain, one mirrored — and every reference resolves to a real edge.

    Raises :class:`EdgeMismatchError` on any violation; called by the slicer so an
    inconsistent payload can never be published.
    """
    by_id = {str(e["edge_id"]): e for e in edges}
    if len(by_id) != len(edges):
        raise EdgeMismatchError("duplicate edge_id in edges[]")

    seen: dict[str, set[str]] = {}
    for piece in pieces:
        pid = str(piece["id"])
        for ref in piece["edges"]:
            edge = by_id.get(str(ref["edge_id"]))
            if edge is None:
                raise EdgeMismatchError(f"piece {pid} references unknown edge {ref['edge_id']}")
            if pid not in edge["between"]:
                raise EdgeMismatchError(f"piece {pid} is not an owner of edge {ref['edge_id']}")
            owners = seen.setdefault(str(ref["edge_id"]), set())
            role = f"{pid}:{'mirrored' if ref['mirrored'] else 'plain'}"
            if role in owners:
                raise EdgeMismatchError(f"edge {ref['edge_id']} referenced twice by {pid}")
            owners.add(role)

    for edge_id in by_id:
        owners = seen.get(edge_id, set())
        if len(owners) != 2:
            raise EdgeMismatchError(f"edge {edge_id} owned by {len(owners)} pieces, expected 2")
        roles = {"mirrored" if str(r).endswith(":mirrored") else "plain" for r in owners}
        if roles != {"plain", "mirrored"}:
            raise EdgeMismatchError(f"edge {edge_id} mirror roles do not pair: {sorted(owners)}")
