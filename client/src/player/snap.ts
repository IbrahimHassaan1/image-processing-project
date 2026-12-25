/**
 * Spatial-hash snap checks (T047, US4) — Constitution IV, research R7.
 *
 * A drag frame must never scan 10,000 pieces for snapping. Pieces insert themselves
 * into a uniform spatial hash (cell = ~2 grid cells); a snap check queries the few
 * buckets overlapping the dragged piece's padded position and tests only those
 * neighbours (PRD §9.3: "spatial hashing for fast snap checks against nearby pieces
 * only"). Group moves (FR-017) go through `groups.ts` once a snap succeeds.
 *
 * Pure maths — unit-testable and profiled without a renderer.
 */

import type { PuzzlePayload } from "../puzzleTypes";
import { pieceHomePixels } from "../puzzleTypes";

interface Bucket {
  key: string;
  indices: number[];
}

/** Uniform grid over live piece positions; rebuilt lazily when positions change. */
export class SpatialHash {
  private readonly cell: number;
  private buckets = new Map<string, Bucket>();

  /**
   * @param cellSize world units per bucket; default = 2x the larger grid cell, so a
   * query around a piece touches at most a handful of buckets.
   */
  constructor(cellSize: number) {
    this.cell = Math.max(cellSize, 1);
  }

  static forPayload(payload: PuzzlePayload): SpatialHash {
    return new SpatialHash(2 * Math.max(payload.grid.cell_w, payload.grid.cell_h));
  }

  private key(cx: number, cy: number): string {
    return `${cx},${cy}`;
  }

  private bucketCoords(x: number, y: number): [number, number] {
    return [Math.floor(x / this.cell), Math.floor(y / this.cell)];
  }

  clear(): void {
    this.buckets.clear();
  }

  /** (Re-)insert a piece at its current centre. */
  insert(index: number, x: number, y: number): void {
    const [cx, cy] = this.bucketCoords(x, y);
    const key = this.key(cx, cy);
    let bucket = this.buckets.get(key);
    if (!bucket) {
      bucket = { key, indices: [] };
      this.buckets.set(key, bucket);
    }
    if (!bucket.indices.includes(index)) bucket.indices.push(index);
  }

  remove(index: number, x: number, y: number): void {
    const [cx, cy] = this.bucketCoords(x, y);
    const bucket = this.buckets.get(this.key(cx, cy));
    if (!bucket) return;
    bucket.indices = bucket.indices.filter((i) => i !== index);
    if (bucket.indices.length === 0) this.buckets.delete(bucket.key);
  }

  /** Rebuild from live positions (centre points) — O(n), used after a restore/shuffle. */
  rebuild(positions: Iterable<[index: number, x: number, y: number]>): void {
    this.clear();
    for (const [i, x, y] of positions) this.insert(i, x, y);
  }

  /** Indices in buckets overlapping the query rect (no false-negative margin needed:
   * the cell is >= 2 grid cells, so true neighbours always share a bucket). */
  query(x: number, y: number, w: number, h: number): number[] {
    const [cx0, cy0] = this.bucketCoords(x, y);
    const [cx1, cy1] = this.bucketCoords(x + w, y + h);
    const out: number[] = [];
    const seen = new Set<number>();
    for (let cy = cy0; cy <= cy1; cy++) {
      for (let cx = cx0; cx <= cx1; cx++) {
        const bucket = this.buckets.get(this.key(cx, cy));
        if (!bucket) continue;
        for (const i of bucket.indices) {
          if (!seen.has(i)) {
            seen.add(i);
            out.push(i);
          }
        }
      }
    }
    return out;
  }

  get bucketCount(): number {
    return this.buckets.size;
  }
}

export interface SnapCandidate {
  /** Index of the candidate neighbour piece. */
  index: number;
  /** Board-space offset that would place the dragged piece against the neighbour. */
  dx: number;
  dy: number;
  /** True when the neighbour itself is already locked/solved at its home slot. */
  anchorLocked: boolean;
}

export interface SnapResult {
  candidate: SnapCandidate | null;
  /** How many candidates were actually distance-tested (telemetry; must be << n). */
  tested: number;
}

/** Live board state the snap engine needs; `PieceBoard` (renderer.ts) satisfies it. */
export interface SnapBoard {
  payload: PuzzlePayload;
  pieceIndex: Map<string, number>;
  positions(i: number): { x: number; y: number };
  isLocked(i: number): boolean;
}

/**
 * Neighbour-relative snap: for the dragged piece, find grid-neighbour pieces NEARBY
 * IN SPACE (spatial hash), and snap if the dragged piece's centre is within tolerance
 * of where it must sit relative to that neighbour — the classic jigsaw feel, at
 * O(buckets) instead of O(pieces).
 */
export function findSnapCandidate(
  board: SnapBoard,
  hash: SpatialHash,
  dragged: number,
  opts: { tolerancePx?: number } = {},
): SnapResult {
  const { payload } = board;
  const piece = payload.pieces[dragged];
  const cellShort = Math.min(payload.grid.cell_w, payload.grid.cell_h);
  const tolerance = opts.tolerancePx ?? 0.33 * cellShort;

  const pos = board.positions(dragged);
  const near = hash.query(pos.x, pos.y, piece.bbox.w, piece.bbox.h);

  let tested = 0;
  let best: SnapCandidate | null = null;
  let bestDist = tolerance;
  for (const j of near) {
    if (j === dragged || !board.isLocked(j)) continue; // snap onto locked anchors only
    const other = payload.pieces[j];
    const dRow = other.grid.row - piece.grid.row;
    const dCol = other.grid.col - piece.grid.col;
    if (Math.abs(dRow) + Math.abs(dCol) !== 1) continue; // true grid neighbours only
    tested++;
    const opos = board.positions(j);
    // Where the dragged piece SHOULD sit, relative to the neighbour's live position:
    // same home-offset delta the neighbour keeps (exact for uniform grids).
    const homeP = pieceHomePixels(piece, payload.grid);
    const homeO = pieceHomePixels(other, payload.grid);
    const wantX = opos.x + (homeP.x - homeO.x);
    const wantY = opos.y + (homeP.y - homeO.y);
    const dist = Math.max(Math.abs(pos.x - wantX), Math.abs(pos.y - wantY));
    if (dist <= bestDist) {
      bestDist = dist;
      best = { index: j, dx: wantX - pos.x, dy: wantY - pos.y, anchorLocked: true };
    }
  }
  return { candidate: best, tested };
}
