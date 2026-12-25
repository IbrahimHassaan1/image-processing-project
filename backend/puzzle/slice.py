"""Piece slicing / schema assembly (T023) — Constitution I, FR-014.

Produces the exact ``contracts/puzzle-schema.md`` payload for a master image at a tier,
style and seed: grid, interior edges (defined once), and one piece per cell with its flat
border flags, corner flag, edge references (with the mirror role), padded bounding box in
master pixels and the normalised ``atlas_region`` the player clips to render the piece.

This is geometry only — pixel masks are cut by the client from the master via
``atlas_region`` (Constitution IV), or rasterised for export in US5.
"""

from __future__ import annotations

from backend.config import TIER_TOLERANCE
from backend.puzzle.border import border_flags
from backend.puzzle.edges import build_edges, piece_edge_refs, validate_edge_matching
from backend.puzzle.grid import select_grid
from backend.puzzle.grid_style import cell_bounds


def _bbox_from_rect(x0: int, y0: int, x1: int, y1: int) -> dict[str, int]:
    """Integer rect (start,end) -> {x,y,w,h}; shared borders stay exact (Constitution I)."""
    return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}


def build_puzzle_payload(
    job_id: str,
    master_width: int,
    master_height: int,
    *,
    tier: int,
    seed: int = 0,
    style: str = "classic",
    produced_by: str = "lanczos",
) -> dict[str, object]:
    """Return the full puzzle-geometry payload for one master at one tier/style/seed."""
    grid = select_grid(tier, master_width, master_height)
    rows, cols = grid.rows, grid.cols

    edges = build_edges(rows, cols, seed, style=style)
    refs = piece_edge_refs(rows, cols)

    pieces: list[dict[str, object]] = []
    for r in range(rows):
        for c in range(cols):
            pid = f"p_{r}_{c}"
            flags = border_flags(rows, cols, r, c)
            # Style-owned integer bounds: classic pads for knobs, straight-grid is exact.
            bx0, by0, bx1, by1 = cell_bounds(
                r,
                c,
                rows,
                cols,
                master_width,
                master_height,
                style=style,
                cell_w=grid.cell_w,
                cell_h=grid.cell_h,
            )
            bbox = _bbox_from_rect(bx0, by0, bx1, by1)
            atlas = {
                "u0": round(bbox["x"] / master_width, 6),
                "v0": round(bbox["y"] / master_height, 6),
                "u1": round((bbox["x"] + bbox["w"]) / master_width, 6),
                "v1": round((bbox["y"] + bbox["h"]) / master_height, 6),
            }
            edge_refs = refs[pid]
            edge_list = [
                {"side": side, **ref.__dict__} for side, ref in edge_refs.items() if ref is not None
            ]
            pieces.append(
                {
                    "id": pid,
                    "grid": {"row": r, "col": c},
                    "border": flags.as_dict(),
                    "is_corner": flags.is_corner,
                    "edges": edge_list,
                    "bbox": bbox,
                    "atlas_region": atlas,
                }
            )

    piece_count = grid.piece_count
    # FR-014 / Constitution I: never publish geometry that breaks the mirror invariant.
    validate_edge_matching(pieces, edges)
    return {
        "job_id": job_id,
        "master": {"width": master_width, "height": master_height, "produced_by": produced_by},
        "tier": tier,
        "piece_count": piece_count,
        "tolerance": TIER_TOLERANCE,
        "style": style,
        "seed": seed,
        "grid": grid.as_dict(),
        "edges": edges,
        "pieces": pieces,
    }
