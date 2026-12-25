"""Cut-style geometry tests — the four silhouette designs from the reference sheet.

Each style stores ONE shared curve per interior edge (mirrored by the neighbour), so the
gap-free reassembly invariant (Constitution I / FR-014) must hold for every style, and each
style's normalised segment chain must have the shape its design implies:

* ``classic`` (Knob & Hole) — one knob: 2 cubics;
* ``double-knob`` — two opposite lobes: 4 cubics;
* ``inward-curve`` — a smooth S: 2 cubics;
* ``tab-slot`` — an angular rectangular tab: 5 straight lines;
* ``straight-grid`` — no curve at all (exact rectangles).
"""

from __future__ import annotations

import pytest

from backend.puzzle.edges import validate_edge_matching
from backend.puzzle.grid_style import CUT_STYLES
from backend.puzzle.slice import build_puzzle_payload

pytestmark = [pytest.mark.unit]

_STYLES = ("classic", "double-knob", "inward-curve", "tab-slot", "straight-grid")


def _payload(style: str) -> dict:
    return build_puzzle_payload(f"style-{style}", 600, 400, tier=500, seed=9, style=style)


def _interior_curves(payload: dict) -> list[dict]:
    return [e["curve"] for e in payload["edges"] if e["curve"] is not None]


def test_all_reference_styles_are_registered() -> None:
    assert set(_STYLES) <= CUT_STYLES


@pytest.mark.parametrize("style", _STYLES)
def test_mirror_invariant_holds_for_every_style(style: str) -> None:
    payload = _payload(style)
    # Never raises: every interior edge is owned by exactly two pieces, one mirrored.
    validate_edge_matching(payload["pieces"], payload["edges"])
    assert payload["style"] == style


def test_straight_grid_has_no_curves() -> None:
    assert _interior_curves(_payload("straight-grid")) == []


@pytest.mark.parametrize(
    ("style", "kinds", "count"),
    [
        ("classic", {"C"}, 2),
        ("double-knob", {"C"}, 4),
        ("inward-curve", {"C"}, 2),
        ("tab-slot", {"L"}, 5),
    ],
)
def test_curve_shape_per_style(style: str, kinds: set[str], count: int) -> None:
    curves = _interior_curves(_payload(style))
    assert curves, "expected interlocking edges"
    for curve in curves:
        segs = curve["segments"]
        assert len(segs) == count
        assert {s["k"] for s in segs} == kinds
        # Chain runs corner-to-corner along the edge: (0,0) -> (1,0).
        assert segs[0]["p0"] == [0.0, 0.0]
        assert segs[-1]["p1"] == [1.0, 0.0]
        # Consecutive segments share an endpoint (a closed, gap-free boundary).
        for a, b in zip(segs, segs[1:], strict=False):
            assert a["p1"] == b["p0"]


@pytest.mark.parametrize("style", ("classic", "double-knob", "inward-curve", "tab-slot"))
def test_interlocking_styles_pad_their_cells(style: str) -> None:
    """Interior pieces extend beyond the cell so a knob/tab is never clipped."""
    payload = _payload(style)
    grid = payload["grid"]
    interior = [
        p
        for p in payload["pieces"]
        if 0 < p["grid"]["col"] < grid["cols"] - 1 and 0 < p["grid"]["row"] < grid["rows"] - 1
    ]
    assert interior
    centre = interior[len(interior) // 2]
    bbox = centre["bbox"]
    cell_x0 = centre["grid"]["col"] * grid["cell_w"]
    # Padded bbox starts before the cell's left edge (tab overhang room).
    assert bbox["x"] < cell_x0


def test_seed_still_drives_variation_for_new_styles() -> None:
    a = _payload("double-knob")
    b = build_puzzle_payload("style-double-knob", 600, 400, tier=500, seed=10, style="double-knob")
    assert a["grid"] == b["grid"]
    assert a["edges"] != b["edges"]
