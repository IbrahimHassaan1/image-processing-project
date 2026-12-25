"""Determinism + straight-grid rectangle test (T038, US3) — FR-013/015, Constitution III.

* same seed => byte-identical geometry payload (and byte-identical edges across runs);
* different seed => varied cut shapes (same grid, different tabs/curves);
* ``straight-grid`` pieces are exact rectangles: null curves, zero tab padding, and
  neighbouring bboxes share an exact border with no overhang.
"""

from __future__ import annotations

import json

import pytest

from backend.puzzle.slice import build_puzzle_payload

pytestmark = [pytest.mark.unit]


def _payload_bytes(**kwargs) -> bytes:
    return json.dumps(build_puzzle_payload(**kwargs), sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def _kwargs(**over) -> dict:
    base = {
        "job_id": "det",
        "master_width": 960,
        "master_height": 540,
        "tier": 500,
        "seed": 42,
        "style": "classic",
    }
    base.update(over)
    return base


def test_same_seed_is_byte_identical() -> None:
    assert _payload_bytes(**_kwargs()) == _payload_bytes(**_kwargs())


def test_different_seed_changes_cut_shapes_but_not_the_grid() -> None:
    a = build_puzzle_payload(**_kwargs())
    b = build_puzzle_payload(**_kwargs(seed=43, job_id="det"))
    assert a["grid"] == b["grid"]  # tier/frame unchanged
    assert a["edges"] != b["edges"]  # seed drives the edge variation (FR-015)


def test_seed_change_propagates_through_edge_params() -> None:
    edges = {e["edge_id"]: e for e in build_puzzle_payload(**_kwargs(seed=7))["edges"]}
    same_job_other_seed = {
        e["edge_id"]: e for e in build_puzzle_payload(**_kwargs(seed=8))["edges"]
    }
    # Every interior edge exists in both and is keyed identically; params differ per seed.
    assert edges.keys() == same_job_other_seed.keys()
    assert any(edges[k]["params"] != same_job_other_seed[k]["params"] for k in edges)


def _exact_cell(
    row: int, col: int, rows: int, cols: int, master_w: int, master_h: int
) -> tuple[int, int, int, int]:
    """Exact integer partition (mirrors grid_style.cell_bounds for straight cuts)."""
    return (
        (col * master_w) // cols,
        (row * master_h) // rows,
        min(((col + 1) * master_w) // cols, master_w),
        min(((row + 1) * master_h) // rows, master_h),
    )


def test_straight_grid_pieces_are_exact_rectangles() -> None:
    payload = build_puzzle_payload(
        job_id="sg", master_width=600, master_height=400, tier=500, seed=5, style="straight-grid"
    )
    grid = payload["grid"]
    master_w, master_h = payload["master"]["width"], payload["master"]["height"]

    # No interior edge carries a curve: every cut is a straight line.
    assert all(e["curve"] is None for e in payload["edges"])

    bboxes = {}
    rows, cols = grid["rows"], grid["cols"]
    for p in payload["pieces"]:
        r, c = p["grid"]["row"], p["grid"]["col"]
        x0, y0, x1, y1 = _exact_cell(r, c, rows, cols, master_w, master_h)
        bbox = p["bbox"]
        # Exact cell rectangle — zero tab padding (FR-013).
        assert (bbox["x"], bbox["y"], bbox["x"] + bbox["w"], bbox["y"] + bbox["h"]) == (
            x0,
            y0,
            x1,
            y1,
        )
        bboxes[(r, c)] = bbox

    # Shared borders are exact: the neighbour's left edge is this piece's right edge.
    for r in range(rows):
        for c in range(cols - 1):
            assert bboxes[(r, c)]["x"] + bboxes[(r, c)]["w"] == bboxes[(r, c + 1)]["x"]
    for r in range(rows - 1):
        for c in range(cols):
            assert bboxes[(r, c)]["y"] + bboxes[(r, c)]["h"] == bboxes[(r + 1, c)]["y"]


def test_classic_pieces_keep_tab_overhang_padding() -> None:
    payload = build_puzzle_payload(
        job_id="cl", master_width=600, master_height=400, tier=500, seed=5, style="classic"
    )
    grid = payload["grid"]
    interior = [
        p
        for p in payload["pieces"]
        if 0 < p["grid"]["col"] < grid["cols"] - 1 and 0 < p["grid"]["row"] < grid["rows"] - 1
    ]
    assert interior, "grid too small to have interior pieces"
    centre = interior[len(interior) // 2]
    r, c = centre["grid"]["row"], centre["grid"]["col"]
    x0, _, x1, _ = _exact_cell(r, c, grid["rows"], grid["cols"], 600, 400)
    bbox = centre["bbox"]
    # Interior classic pieces extend beyond their cell so knobs are not clipped.
    assert bbox["x"] < x0 and bbox["x"] + bbox["w"] > x1
