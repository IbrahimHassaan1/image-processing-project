/**
 * Texture-atlas piece rendering (T044, US4) — research R7, Constitution IV.
 *
 * The 10,000-piece strategy in one sentence: pieces are NOT thousands of textures —
 * they are clipped rectangles of the ONE master image (each piece's `atlas_region`
 * already arrives as normalised u0/v0/u1/v1 from the backend payload). This module is
 * the framework-free maths the renderer uses for that strategy:
 *
 *   1. `pieceFrame` converts a piece's atlas region into an integer pixel frame
 *      (exactly what a Pixi `Texture({source, frame})` clip needs).
 *   2. `TilePyramid` models the Deep-Zoom source list (backend stage G writes the
 *      `.dzi` next to the master): level 0 is the single lowest-resolution tile set,
 *      the top level is full detail. Zooming picks a level; only tiles intersecting
 *      the viewport are requested — the same clipped-region idea at texture scale.
 *
 * All pure functions/classes: unit-testable without a GPU, DOM or pixi.js, and the
 * budgets are asserted directly in client/tests/perf_10k.spec.ts.
 */

import type { AtlasRegion, Piece, PuzzlePayload } from "../puzzleTypes";

/** Integer pixel rectangle in master space (Pixi texture frame shape). */
export interface PixelFrame {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Clamp helper shared by frame maths (exported for tests). */
export function clamp(value: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, value));
}

/**
 * Convert a normalised atlas region to an integer pixel frame inside a master of
 * `mw` x `mh`. Width/height floor at 1 px so degenerate regions still render.
 */
export function regionToFrame(region: AtlasRegion, mw: number, mh: number): PixelFrame {
  const x = Math.round(region.u0 * mw);
  const y = Math.round(region.v0 * mh);
  return {
    x,
    y,
    width: Math.max(1, Math.round(region.u1 * mw) - x),
    height: Math.max(1, Math.round(region.v1 * mh) - y),
  };
}

/** The piece's clipped atlas frame — one texture for the whole puzzle (R7). */
export function pieceFrame(piece: Piece, payload: PuzzlePayload): PixelFrame {
  return regionToFrame(piece.atlas_region, payload.master.width, payload.master.height);
}

// ---------------------------------------------------------------------------
// Deep-Zoom tile pyramid
// ---------------------------------------------------------------------------
export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface TileRef {
  level: number;
  col: number;
  row: number;
  /** Tile area in master pixels, for memory budgeting (R7: bounded texture uploads). */
  masterRect: Rect;
}

const TILE_PX = 256; // standard Deep-Zoom tile size; matches the backend pyramid.

/**
 * Level/pyramid maths for the master image. `levelCount` follows the Deep-Zoom
 * convention (levels down to a 1-pixel longest side).
 */
export class TilePyramid {
  readonly tilePx: number;
  readonly levelCount: number;

  constructor(
    readonly width: number,
    readonly height: number,
    tilePx = TILE_PX,
  ) {
    this.tilePx = tilePx;
    this.levelCount = Math.ceil(Math.log2(Math.max(width, height))) + 1;
  }

  /** Pixel size of the image at `level` (0 = smallest, top = full detail). */
  levelSize(level: number): { width: number; height: number } {
    const scale = Math.pow(2, level - (this.levelCount - 1));
    return { width: Math.max(1, Math.round(this.width * scale)), height: Math.max(1, Math.round(this.height * scale)) };
  }

  /**
   * Pick the pyramid level matching a zoom factor: the highest level whose pixels
   * still map ~1:1 or better to the screen, clamped to [0, levelCount-1].
   */
  levelForZoom(zoom: number): number {
    const top = this.levelCount - 1;
    const exact = top + Math.log2(clamp(zoom, 1e-6, 64));
    return clamp(Math.ceil(exact), 0, top);
  }

  /** Tiles intersecting `view` (master-pixel rect) at `level`. Never empty. */
  visibleTiles(level: number, view: Rect): TileRef[] {
    const size = this.levelSize(level);
    const cols = Math.max(1, Math.ceil(size.width / this.tilePx));
    const rows = Math.max(1, Math.ceil(size.height / this.tilePx));
    // Map the master-space viewport into this level's tile grid.
    const sx = size.width / this.width;
    const sy = size.height / this.height;
    const c0 = clamp(Math.floor((view.x * sx) / this.tilePx), 0, cols - 1);
    const c1 = clamp(Math.ceil((view.x + view.w) * sx / this.tilePx) - 1, 0, cols - 1);
    const r0 = clamp(Math.floor((view.y * sy) / this.tilePx), 0, rows - 1);
    const r1 = clamp(Math.ceil((view.y + view.h) * sy / this.tilePx) - 1, 0, rows - 1);
    const tiles: TileRef[] = [];
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        tiles.push({
          level,
          col: c,
          row: r,
          masterRect: {
            x: Math.round((c * this.tilePx * this.width) / size.width),
            y: Math.round((r * this.tilePx * this.height) / size.height),
            w: Math.round((this.tilePx * this.width) / size.width),
            h: Math.round((this.tilePx * this.height) / size.height),
          },
        });
      }
    }
    return tiles;
  }
}

/**
 * Upper bound on distinct clip textures the renderer should hold at once. Beyond
 * this the renderer must fall back to drawing pieces directly from the shared tile
 * (no per-clip Texture objects) — the memory guard behind the 10k profile (R7).
 */
export const MAX_CLIP_TEXTURES = 2000;

/** How many pieces a viewport (master-pixel rect) actually contains, by cell size. */
export function countPiecesInRect(payload: PuzzlePayload, view: Rect): number {
  const { cell_w, cell_h } = payload.grid;
  const cols = Math.ceil(view.w / cell_w) + 1;
  const rows = Math.ceil(view.h / cell_h) + 1;
  return clamp(cols * rows, 0, payload.pieces.length);
}
