# Contract: Puzzle Geometry Schema

**Phase 1 contract** | **Plan**: [../plan.md](../plan.md) | PRD §9

The payload `GET /v1/jobs/{id}/puzzle` returns to the player and exporters. It describes the
cut deterministically so the client can render pieces from the master and reassemble exactly.

## Top-level object

```jsonc
{
  "job_id": "…",
  "master": { "width": 3840, "height": 2160, "produced_by": "realesrgan-x4plus | lanczos" },
  "tier": 1000,
  "piece_count": 1008,           // within ±2% of tier (FR-012)
  "style": "classic",           // "classic" | "double-knob" | "inward-curve" | "tab-slot" | "straight-grid" (FR-013)
  "seed": 123456,               // deterministic (FR-015)
  "grid": { "rows": 24, "cols": 42, "cell_w": 91.4, "cell_h": 90.0 },
  "edges": [ /* one entry per interior edge, defined once (FR-014) */ ],
  "pieces": [ /* one per cell (FR-014/017) */ ]
}
```

## Edge object

Each interior edge is stored exactly once; the neighbouring piece references the same edge with
`mirrored: true`. This guarantees tab-on-one-side / blank-on-the-other and a gap-free fit.

```jsonc
{
  "edge_id": "r12c20",          // grid location of the edge
  "between": ["piece_a", "piece_b"],
  "orientation": "horizontal",  // or "vertical"
  "tab": "a",                   // which side owns the tab: "a" | "b"
  "curve": {                    // normalised edge chain (straight-grid => null)
    "segments": [               // ordered (u along 0..1, v perpendicular), runs (0,0)->(1,0)
      { "k": "C", "p0": [u, v], "c1": [u, v], "c2": [u, v], "p1": [u, v] },  // cubic
      { "k": "L", "p0": [u, v], "p1": [u, v] }                                // straight line
    ]
  },
  "params": { "pos": 0.5, "size": 0.22, "neck": 0.10, "bulge": 0.05 } // seeded RNG
}
```

The `curve.segments` chain is authored once in the owner-`a` frame and reflected by the
mirrored `b` owner, so every style stays gap-free. Per style: **classic** = one knob (2
cubics), **double-knob** = two opposite lobes (4 cubics), **inward-curve** = a smooth S (2
cubics), **tab-slot** = an angular rectangular tab (5 lines), **straight-grid** = `null`.

## Piece object

```jsonc
{
  "id": "p_r_c",
  "grid": { "row": 12, "col": 20 },
  "border": { "top": false, "right": false, "bottom": false, "left": false }, // flat outer edges
  "is_corner": false,                       // exactly four corners per puzzle (FR-014)
  "edges": ["edge_id_1", "edge_id_2", "edge_id_3", "edge_id_4"], // N/E/S/W refs
  "bbox": { "x": 1828, "y": 1080, "w": 118, "h": 118 },           // padded box in master px
  "atlas_region": { "u0": 0.0, "v0": 0.0, "u1": 0.0, "v1": 0.0 }  // master/tile uv for clipped render
}
```

## Invariants

- `piece_count = grid.rows × grid.cols` and is within ±2% of `tier` (FR-012).
- Border pieces have exactly the outer edges flat; total corner pieces = 4 (FR-014).
- Every interior edge appears once in `edges[]` and is referenced by exactly two pieces, one
  mirrored — reassembly MUST reproduce the master with zero gaps/overlaps (Constitution I).
- For `style = "straight-grid"`, `curve` is `null` and pieces are exact rectangles (FR-013).
- Every interlocking style stores one shared `curve` per edge; the `b` owner reflects it —
  one tab, one matching blank, never two approximations (Constitution I).
- `seed` fully determines all `params`; two generations with the same seed are byte-identical
  (FR-015).

## Rendering notes (client)

- Pieces are drawn as clipped regions of the master via `atlas_region` / tile pyramid rather than
  one texture per piece, enabling 10,000-piece LOD + culling for the ≥30 FPS target
  (Constitution IV, FR-018).
- Union-find over joined pieces and spatial hashing for snap checks are client-side concerns built
  on this schema (FR-017).
