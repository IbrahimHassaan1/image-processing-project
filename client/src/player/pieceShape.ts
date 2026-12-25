/**
 * Piece silhouette maths (real-life jigsaw look) — a faithful client mirror of the
 * server's `backend/export/geometry.py:piece_outline_segments`. It turns a piece's
 * shared interlocking edges into a closed outline in the piece's own padded-bbox
 * (texture-local) pixels, so the player can mask each sprite to the true piece shape
 * instead of a rectangle.
 *
 * Pure and dependency-free (no pixi/DOM): unit-testable, and guaranteed to describe the
 * same outline the SVG/PDF cut-lines export uses — one tab, one matching blank (I).
 */

import type { EdgeCurve, Piece, PuzzlePayload } from "../puzzleTypes";

type Pt = [number, number];
type Vec = [number, number];

/** Samples used to flatten one cubic into the mask polygon (matches CURVE_SAMPLES). */
const CURVE_SAMPLES = 16;

const ADD: Vec[] = [
  [1, 0], // N: tab bulges down (+y)
  [-1, 0], // E: tab bulges left (−x)
  [0, -1], // S: tab bulges up (−y)
  [0, 1], // W: tab bulges right (+x)
];

function mapPoint(p: Pt, start: Pt, along: Vec, perp: Vec): Pt {
  return [start[0] + p[0] * along[0] + p[1] * perp[0], start[1] + p[0] * along[1] + p[1] * perp[1]];
}

function evalCubic(p0: Pt, c1: Pt, c2: Pt, p1: Pt, t: number): Pt {
  const mt = 1 - t;
  const a = mt * mt * mt;
  const b = 3 * mt * mt * t;
  const c = 3 * mt * t * t;
  const d = t * t * t;
  return [a * p0[0] + b * c1[0] + c * c2[0] + d * p1[0], a * p0[1] + b * c1[1] + c * c2[1] + d * p1[1]];
}

/** Reflect a point about the edge line through `origin` with unit normal `normal`. */
function flipPoint(p: Pt, origin: Pt, normal: Vec): Pt {
  const dx = p[0] - origin[0];
  const dy = p[1] - origin[1];
  const proj = dx * normal[0] + dy * normal[1];
  return [p[0] - 2 * proj * normal[0], p[1] - 2 * proj * normal[1]];
}

/**
 * Walk one edge (start→end) and append flattened points to `out`. Reproduces the server's
 * `curve.segments` chain (cubic/line), honouring the mirrored owner by reflecting every
 * mapped point about the edge line — the exact outline the SVG/PDF cut-lines export draws.
 */
function walkEdge(
  out: Pt[],
  start: Pt,
  end: Pt,
  perp: Vec,
  curve: EdgeCurve | null,
  mirrored: boolean,
): void {
  const along: Vec = [end[0] - start[0], end[1] - start[1]];
  if (curve === null || !curve.segments || curve.segments.length === 0) {
    out.push(mirrored ? flipPoint(end, start, perp) : end);
    return;
  }

  // Map a normalised edge point into master pixels, reflecting for the 'b' (mirrored) owner.
  const M = (p: Pt): Pt => {
    const mapped = mapPoint(p, start, along, perp);
    return mirrored ? flipPoint(mapped, start, perp) : mapped;
  };

  for (const seg of curve.segments) {
    const p0 = M(seg.p0);
    const p1 = M(seg.p1);
    if (seg.k === "L") {
      out.push(p1);
      continue;
    }
    const c1 = M(seg.c1 as Pt);
    const c2 = M(seg.c2 as Pt);
    for (let s = 1; s <= CURVE_SAMPLES; s++) out.push(evalCubic(p0, c1, c2, p1, s / CURVE_SAMPLES));
  }
}

/** Exact float cell rectangle in master pixels (the shared-integer-partition lines). */
function cellRect(payload: PuzzlePayload, row: number, col: number): [number, number, number, number] {
  const { width: w, height: h } = payload.master;
  const { rows, cols } = payload.grid;
  return [(col * w) / cols, (row * h) / rows, ((col + 1) * w) / cols, ((row + 1) * h) / rows];
}

/**
 * Closed clockwise outline of one piece in bbox-local pixels (relative to
 * `piece.bbox.x/y`), ready to feed a Pixi `Polygon`. Flat array [x0,y0,x1,y1,…].
 */
export function pieceOutlineLocal(piece: Piece, payload: PuzzlePayload): number[] {
  const { row, col } = piece.grid;
  const [x0, y0, x1, y1] = cellRect(payload, row, col);
  const edgesById = new Map(payload.edges.map((e) => [e.edge_id, e]));
  const refs = new Map(piece.edges.map((r) => [r.side, r]));

  const masterPts: Pt[] = [[x0, y0]];

  const sideCurve = (side: "N" | "E" | "S" | "W") => {
    const ref = refs.get(side);
    if (!ref) return { curve: null, mirrored: false };
    const edge = edgesById.get(ref.edge_id);
    if (!edge) return { curve: null, mirrored: false };
    const ownerA = String(edge.between[0]) === String(piece.id);
    return { curve: edge.curve, mirrored: !ownerA };
  };

  // N: (x0,y0)→(x1,y0); E: (x1,y0)→(x1,y1); S walked (x1,y1)→(x0,y1); W (x0,y1)→(x0,y0).
  const n = sideCurve("N");
  walkEdge(masterPts, [x0, y0], [x1, y0], ADD[0], n.curve, n.mirrored);
  const e = sideCurve("E");
  walkEdge(masterPts, [x1, y0], [x1, y1], ADD[1], e.curve, e.mirrored);
  const s = sideCurve("S");
  walkEdge(masterPts, [x1, y1], [x0, y1], ADD[2], s.curve, s.mirrored);
  const w = sideCurve("W");
  walkEdge(masterPts, [x0, y1], [x0, y0], ADD[3], w.curve, w.mirrored);

  // Shift into the sprite's own texture space (its top-left is the bbox origin).
  const out: number[] = [];
  for (const [mx, my] of masterPts) {
    out.push(mx - piece.bbox.x, my - piece.bbox.y);
  }
  return out;
}
