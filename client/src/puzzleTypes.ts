/**
 * Puzzle payload types (US1) — mirror of `contracts/puzzle-schema.md` as emitted by
 * `backend/puzzle/slice.py:build_puzzle_payload`. Kept deliberately structural (no
 * runtime deps) so both the 5-step flow wizard and the Canvas/WebGL player share one
 * source of truth for the geometry the backend produces.
 */

/** Supported cut styles (FR-013). "classic" is the Knob & Hole design. */
export type CutStyle = "classic" | "straight-grid" | "double-knob" | "inward-curve" | "tab-slot";

/** Cardinal side keys used by a piece's edge references. */
export type Side = "N" | "E" | "S" | "W";

/**
 * One normalised segment of an edge chain: a cubic (`k: "C"`, with `c1`/`c2`) or a line
 * (`k: "L"`). Coordinates are (u along the edge 0..1, v perpendicular toward the tab).
 */
export interface CurveSegment {
  k: "C" | "L";
  p0: [number, number];
  p1: [number, number];
  c1?: [number, number];
  c2?: [number, number];
}

/**
 * Normalised interlocking-edge shape (0..1 across the edge): an ordered chain of segments
 * running (0,0) -> (1,0). Mirrors `backend/puzzle/edges.py:_edge_curve`.
 */
export interface EdgeCurve {
  segments: CurveSegment[];
}

/** Jitter parameters that fully describe (and reproduce) an edge's tab/blank shape. */
export interface EdgeParams {
  pos: number;
  size: number;
  neck: number;
  bulge: number;
}

/**
 * One shared interior edge, defined exactly once and referenced (mirrored) by both
 * neighbouring pieces — the guarantee behind gap-free reassembly (Constitution I).
 */
export interface PuzzleEdge {
  edge_id: string;
  between: [string, string];
  orientation: "horizontal" | "vertical";
  tab: "a" | "b";
  curve: EdgeCurve | null;
  params: EdgeParams;
}

/** A piece's handle on one of its sides; `null` means a flat outer border edge. */
export interface PieceEdgeRef {
  side: Side;
  edge_id: string;
  mirrored: boolean;
}

/** Padded bounding box in master pixel space (covers the tab overhang). */
export interface BoundingBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Normalised [0..1] region of the master atlas the player clips to draw the piece. */
export interface AtlasRegion {
  u0: number;
  v0: number;
  u1: number;
  v1: number;
}

/** Flat outer-edge flags plus the corner cue (exactly four corners per puzzle). */
export interface BorderFlags {
  top: boolean;
  right: boolean;
  bottom: boolean;
  left: boolean;
  is_corner?: boolean;
}

export interface Piece {
  id: string;
  grid: { row: number; col: number };
  border: BorderFlags;
  is_corner: boolean;
  edges: PieceEdgeRef[];
  bbox: BoundingBox;
  atlas_region: AtlasRegion;
}

/** Selected grid plus cell size in master pixels. */
export interface GridLayout {
  rows: number;
  cols: number;
  cell_w: number;
  cell_h: number;
}

export interface MasterInfo {
  width: number;
  height: number;
  produced_by: string;
}

/** Full GET `/v1/jobs/{id}/puzzle` response. */
export interface PuzzlePayload {
  job_id: string;
  master: MasterInfo;
  tier: number;
  piece_count: number;
  tolerance: number;
  style: CutStyle;
  seed: number;
  grid: GridLayout;
  edges: PuzzleEdge[];
  pieces: Piece[];
}

/** Convenience lookup: edge_id -> PuzzleEdge. */
export function indexEdges(payload: PuzzlePayload): Map<string, PuzzleEdge> {
  return new Map(payload.edges.map((edge) => [edge.edge_id, edge]));
}

/** True when a piece's home position is at grid origin (used for snap-to-fit). */
export function pieceHomePixels(piece: Piece, grid: GridLayout): { x: number; y: number } {
  return {
    x: piece.grid.col * grid.cell_w,
    y: piece.grid.row * grid.cell_h,
  };
}
