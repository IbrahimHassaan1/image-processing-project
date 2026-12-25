"""Automated reassembly test (T037, US3) — FR-014, Constitution I merge gate.

Proves the geometry the backend publishes really reassembles:

* every piece count lands within +/-2% of its tier (FR-012) with exactly four corners;
* every interior edge is referenced by both neighbours with opposite mirror roles, so a
  tab always pairs with a matching blank (``validate_edge_matching``);
* the cell rectangles tile the master with zero gaps/overlaps (floor/ceil partition);
* pasting each piece's clipped ``atlas_region`` back at its integer home bbox reproduces
  the master pixel-identically.

Runs as pure geometry (10,000 tier) and as a raster reassembly (500 tier).
"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from backend.config import MASTER_LANDSCAPE, TIER_TOLERANCE
from backend.puzzle.edges import validate_edge_matching
from backend.puzzle.slice import build_puzzle_payload

pytestmark = [pytest.mark.reassembly]


def _pattern_master(size: tuple[int, int]) -> Image.Image:
    """Deterministic structured image — any misalignment is visible to the pixel."""
    w, h = size
    xs = np.arange(w, dtype=np.int32)
    ys = np.arange(h, dtype=np.int32)
    r = ((xs[None, :] // 7) * 3 + ys[:, None] * 5) % 256
    g = (xs[None, :] * ys[:, None] // 13) % 256
    b = ((ys[:, None] // 11) + (xs[None, :] % 17)) % 256
    arr = np.stack(
        [np.broadcast_to(r, (h, w)), np.broadcast_to(g, (h, w)), np.broadcast_to(b, (h, w))],
        axis=-1,
    ).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _cell_rect(grid: dict, master_w: int, master_h: int, row: int, col: int):
    """Independent exact integer partition of the master by the cell grid.

    Mirrors ``grid_style.cell_bounds`` for straight cuts: every border line is
    ``i * master // count`` — one shared value, so no gap and no overlap is possible.
    """
    rows, cols = grid["rows"], grid["cols"]
    return (
        (col * master_w) // cols,
        (row * master_h) // rows,
        min(((col + 1) * master_w) // cols, master_w),
        min(((row + 1) * master_h) // rows, master_h),
    )


def _assert_common_invariants(payload: dict, tier: int) -> None:
    master_w = payload["master"]["width"]
    master_h = payload["master"]["height"]
    pieces = payload["pieces"]

    # FR-012: count within +/-2% of the tier.
    assert abs(payload["piece_count"] - tier) / tier <= TIER_TOLERANCE
    assert payload["piece_count"] == len(pieces)

    # Constitution I: exactly four corner pieces.
    assert sum(1 for p in pieces if p["is_corner"]) == 4

    # FR-014: neighbour references the same edge mirrored (tab/blank pairing).
    validate_edge_matching(pieces, payload["edges"])

    # Each padded bbox must fully contain its cell rect (clipped to master bounds).
    grid = payload["grid"]
    for p in pieces:
        x0, y0, x1, y1 = _cell_rect(grid, master_w, master_h, **p["grid"])
        bbox = p["bbox"]
        assert bbox["x"] <= x0 and bbox["y"] <= y0
        assert bbox["x"] + bbox["w"] >= x1 and bbox["y"] + bbox["h"] >= y1


def test_reassembly_invariants_all_tiers() -> None:
    """Geometry holds across every tier — including the 10,000-piece extreme."""
    for tier in (500, 1000, 10000):
        payload = build_puzzle_payload(
            f"job_{tier}", *MASTER_LANDSCAPE, tier=tier, seed=tier, style="classic"
        )
        _assert_common_invariants(payload, tier)


def test_raster_reassembly_pixel_identical() -> None:
    """Pasting every piece back at its home position reproduces the master exactly."""
    size = (960, 540)
    master = _pattern_master(size)
    payload = build_puzzle_payload("raster", size[0], size[1], tier=500, seed=3, style="classic")
    grid = payload["grid"]

    canvas = Image.new("RGB", size)
    pasted: list[tuple[int, int, int, int]] = []
    for p in payload["pieces"]:
        bbox = p["bbox"]
        region = p["atlas_region"]
        # The atlas region maps back to exactly the bbox in master pixels.
        clip = (
            int(round(region["u0"] * size[0])),
            int(round(region["v0"] * size[1])),
            int(round(region["u1"] * size[0])),
            int(round(region["v1"] * size[1])),
        )
        assert clip == (bbox["x"], bbox["y"], bbox["x"] + bbox["w"], bbox["y"] + bbox["h"])
        canvas.paste(master.crop(clip), (bbox["x"], bbox["y"]))
        x0, y0, x1, y1 = _cell_rect(grid, size[0], size[1], **p["grid"])
        pasted.append((x0, y0, x1 - x0, y1 - y0))

    # Zero gaps / zero overlaps: the cell rects partition the master exactly.
    covered = np.zeros(size[::-1], dtype=np.int32)
    for x, y, w, h in pasted:
        covered[y : y + h, x : x + w] += 1
    assert int(covered.min()) == 1, "gap: some master pixels are covered by no piece"
    assert int(covered.max()) == 1, "overlap: some master pixels are covered twice"

    assert np.array_equal(np.asarray(canvas), np.asarray(master)), "reassembled master differs"


def test_straight_grid_reassembles_with_exact_cells() -> None:
    """The straight-grid style keeps every invariant and cuts exact cell rectangles."""
    size = (600, 400)
    master = _pattern_master(size)
    payload = build_puzzle_payload(
        "grid", size[0], size[1], tier=500, seed=11, style="straight-grid"
    )
    _assert_common_invariants(payload, 500)
    grid = payload["grid"]

    canvas = Image.new("RGB", size)
    for p in payload["pieces"]:
        x0, y0, x1, y1 = _cell_rect(grid, size[0], size[1], **p["grid"])
        bbox = p["bbox"]
        # No tab padding: the bbox is exactly the cell rect.
        assert (bbox["x"], bbox["y"], bbox["x"] + bbox["w"], bbox["y"] + bbox["h"]) == (
            x0,
            y0,
            x1,
            y1,
        )
        canvas.paste(master.crop((x0, y0, x1, y1)), (x0, y0))

    assert np.array_equal(np.asarray(canvas), np.asarray(master))
