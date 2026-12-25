/**
 * Level-of-detail + culling (T045, US4) — FR-018/PRD FR-30, Constitution IV.
 *
 * "Only visible pieces are drawn at full detail" reduced to pure maths the renderer
 * consumes once per frame. Nothing here touches Pixi: `planFrame` takes the current
 * viewport (master-pixel rect) + zoom and returns which pieces to draw and how:
 *
 *   full   — on screen and large enough to deserve the clipped atlas texture;
 *   simple — on screen but sub-pixel-ish at this zoom: flat cell rectangle/sprite;
 *   hidden — culled entirely (never touched this frame).
 *
 * The budgets this keeps (PRD §9.4): 60 FPS at 500/1,000 pieces, >=30 FPS at 10,000.
 * `client/tests/perf_10k.spec.ts` profiles `planFrame` directly on a synthetic
 * 10,000-piece payload and asserts the per-frame planning budget.
 */

import type { Piece, PuzzlePayload } from "../puzzleTypes";
import type { Rect } from "./atlas";

export type Detail = "full" | "simple";

export interface DrawItem {
  piece: Piece;
  detail: Detail;
}

export interface FramePlan {
  /** Pieces to draw this frame, in payload order (painter-order sorting is the view's job). */
  draw: DrawItem[];
  /** How many pieces were culled — perf telemetry only. */
  culled: number;
  /** True when the frame needs the simple pass at all (zoom-out sanity flag). */
  degraded: boolean;
}

export interface LodOptions {
  /** Screen px below which a piece's cell switches from full to simple (default 24). */
  simpleBelowPx?: number;
  /** Hard cap on full-detail draws per frame (default 2500 — the 10k mid-range budget). */
  maxFull?: number;
  /** Extra margin (in viewport fractions) around the viewport before culling (default 0.1). */
  margin?: number;
}

/** Axis-aligned intersection of a piece's padded bbox with a (already padded) rect. */
function intersects(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/** The current viewport in master pixels, given a world origin offset and zoom. */
export function viewportRect(
  payload: PuzzlePayload,
  worldX: number,
  worldY: number,
  zoom: number,
  screenW: number,
  screenH: number,
): Rect {
  return {
    x: -worldX / zoom,
    y: -worldY / zoom,
    w: Math.min(screenW / zoom, payload.master.width * 2),
    h: Math.min(screenH / zoom, payload.master.height * 2),
  };
}

/**
 * Plan one render frame: cull, then assign detail by on-screen cell size, then cap
 * the full-detail count so a mid-range GPU never clips more textures than budgeted.
 * Pure and allocation-light: a single pass over the pieces, no sorting.
 */
export function planFrame(payload: PuzzlePayload, view: Rect, opts: LodOptions = {}): FramePlan {
  return planFrameAtZoom(payload, view, zoomOf(view, payload), opts);
}

/**
 * Infer the effective zoom from a viewport: a viewport narrower than the master
 * means the camera is zoomed in (used when callers hand us raw master-space views).
 */
function zoomOf(view: Rect, payload: PuzzlePayload): number {
  return view.w > 0 ? payload.master.width / Math.max(view.w, 1) : 1;
}

/** Plan with an explicit zoom (the renderer's usual call — clearer than inferring). */
export function planFrameAtZoom(
  payload: PuzzlePayload,
  view: Rect,
  zoom: number,
  opts: LodOptions = {},
): FramePlan {
  const simpleBelow = opts.simpleBelowPx ?? 24;
  const maxFull = opts.maxFull ?? 2500;
  const margin = (opts.margin ?? 0.1) * Math.max(view.w, view.h);
  const padded: Rect = { x: view.x - margin, y: view.y - margin, w: view.w + 2 * margin, h: view.h + 2 * margin };
  const cellPx = Math.min(payload.grid.cell_w, payload.grid.cell_h);
  const detail: Detail = cellPx * zoom >= simpleBelow ? "full" : "simple";

  const draw: DrawItem[] = [];
  let full = 0;
  let culled = 0;
  for (const piece of payload.pieces) {
    const box: Rect = { x: piece.bbox.x, y: piece.bbox.y, w: piece.bbox.w, h: piece.bbox.h };
    if (!intersects(box, padded)) {
      culled++;
      continue;
    }
    const d: Detail = detail === "full" && full < maxFull ? "full" : "simple";
    if (d === "full") full++;
    draw.push({ piece, detail: d });
  }
  return { draw, culled, degraded: detail === "simple" || full >= maxFull };
}
