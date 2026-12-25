/**
 * Accessibility layer (T062, PRD §11) — keyboard controls, high-contrast edges and an
 * adjustable snap tolerance, expressed as framework-free logic the PixiJS view binds to.
 *
 * Like the other player modules this is deliberately dependency-free and unit-testable:
 *   1. pure resolvers (key -> command, tolerance clamping, WCAG contrast maths);
 *   2. a small `AccessibilityController` that steps selection/focus over a board-like
 *      model and nudges the focused piece, so a keyboard or assistive-tech user can play
 *      without a pointer.
 *
 * The controller only reads the structural fields it needs (`grid`, `bbox`, `locked`),
 * so both the renderer's `PieceBoard` and a plain array of placed pieces satisfy it
 * without importing the (heavy, Pixi-backed) renderer module.
 */

import type { Piece, PuzzlePayload } from "../puzzleTypes";

// --- adjustable snap tolerance ------------------------------------------------

/** Fraction-of-cell bounds the tolerance setting is clamped to (loose ↔ precise). */
export const SNAP_TOLERANCE_MIN = 0.05;
export const SNAP_TOLERANCE_MAX = 0.6;
export const SNAP_TOLERANCE_DEFAULT = 0.33;

export function clampSnapTolerance(fraction: number): number {
  if (!Number.isFinite(fraction)) return SNAP_TOLERANCE_DEFAULT;
  return Math.min(SNAP_TOLERANCE_MAX, Math.max(SNAP_TOLERANCE_MIN, fraction));
}

export interface SnapToleranceController {
  fraction: number;
  step(delta: number): number;
}

/** A clamped tolerance the player can widen/narrow in fixed increments (PRD §11). */
export function createSnapToleranceController(
  start = SNAP_TOLERANCE_DEFAULT,
): SnapToleranceController {
  const controller: SnapToleranceController = {
    fraction: clampSnapTolerance(start),
    step(delta: number): number {
      controller.fraction = clampSnapTolerance(controller.fraction + delta);
      return controller.fraction;
    },
  };
  return controller;
}

// --- keyboard controls --------------------------------------------------------

export type A11yCommand =
  | "focus-next"
  | "focus-prev"
  | "move-left"
  | "move-right"
  | "move-up"
  | "move-down"
  | "rotate-cw"
  | "rotate-ccw"
  | "zoom-in"
  | "zoom-out"
  | "toggle-reference"
  | "toggle-edge-filter"
  | "increase-snap-tolerance"
  | "decrease-snap-tolerance";

/** Default bindings; callers may supply an override map (remaps / localized layouts). */
export const DEFAULT_KEYMAP: Readonly<Record<string, A11yCommand>> = {
  Tab: "focus-next",
  ArrowRight: "move-right",
  ArrowLeft: "move-left",
  ArrowUp: "move-up",
  ArrowDown: "move-down",
  "[": "rotate-ccw",
  "]": "rotate-cw",
  "+": "zoom-in",
  "=": "zoom-in",
  "-": "zoom-out",
  r: "toggle-reference",
  e: "toggle-edge-filter",
  PageUp: "increase-snap-tolerance",
  PageDown: "decrease-snap-tolerance",
};

/** Resolve a KeyboardEvent-style key to a command, honouring an override map. */
export function resolveKey(
  key: string,
  bindings: Readonly<Record<string, A11yCommand>> = DEFAULT_KEYMAP,
): A11yCommand | null {
  if (Object.prototype.hasOwnProperty.call(bindings, key)) return bindings[key];
  // Fall back to a case-insensitive ASCII match (shifted symbols stay as-is).
  const lower = key.toLowerCase();
  for (const [k, cmd] of Object.entries(bindings)) {
    if (k.toLowerCase() === lower) return cmd;
  }
  return null;
}

// --- high-contrast edges (WCAG relative-luminance contrast) -------------------

export type RGB = readonly [number, number, number];

export const HIGH_CONTRAST_WHITE: RGB = [255, 255, 255];
export const HIGH_CONTRAST_BLACK: RGB = [0, 0, 0];
/** WCAG AA large-graphic contrast target used for the edge stroke. */
export const MIN_EDGE_CONTRAST = 3;

function relativeLuminance([r, g, b]: RGB): number {
  const channel = (value: number): number => {
    const c = value / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

/** WCAG 2.1 contrast ratio between two colours (1..21). */
export function contrastRatio(a: RGB, b: RGB): number {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  const lighter = Math.max(la, lb);
  const darker = Math.min(la, lb);
  return (lighter + 0.05) / (darker + 0.05);
}

/** Pick the candidate edge stroke with the best contrast against the board bg. */
export function pickContrastStroke(
  background: RGB,
  candidates: readonly RGB[] = [HIGH_CONTRAST_WHITE, HIGH_CONTRAST_BLACK],
): RGB {
  let best = candidates[0];
  let bestRatio = -1;
  for (const candidate of candidates) {
    const ratio = contrastRatio(candidate, background);
    if (ratio > bestRatio) {
      bestRatio = ratio;
      best = candidate;
    }
  }
  return best;
}

// --- board-agnostic focus / move controller -----------------------------------

/** Minimal live-piece shape the controller needs (renderer `Placed` satisfies it). */
export interface A11yPlaced {
  piece: Piece;
  x: number;
  y: number;
  locked: boolean;
  rotation?: number;
}

/** Minimal board shape: ordered pieces + the grid for step sizing. */
export interface A11yBoard {
  payload: PuzzlePayload;
  pieces: A11yPlaced[];
}

/**
 * Keyboard navigation over a board. Focus cycles through pieces; arrow nudges move the
 * focused (unlocked) piece by a fraction of a cell so it can be walked into place, and
 * snap-on-release is left to the board's own drag/snap logic.
 */
export class AccessibilityController {
  private _focus: number | null = null;

  constructor(readonly board: A11yBoard) {}

  get count(): number {
    return this.board.pieces.length;
  }

  get focusIndex(): number | null {
    return this._focus;
  }

  get focused(): A11yPlaced | null {
    return this._focus === null ? null : this.board.pieces[this._focus];
  }

  get visible(): boolean {
    return this._focus !== null;
  }

  focus(index: number | null): void {
    if (index === null) {
      this._focus = null;
      return;
    }
    if (this.count > 0) this._focus = ((index % this.count) + this.count) % this.count;
  }

  focusFirst(): void {
    this.focus(this.count > 0 ? 0 : null);
  }

  /** Cycle focus forward (Tab) or backward (Shift+Tab) across all pieces. */
  cycle(direction: 1 | -1 = 1): void {
    if (this.count === 0) return;
    const next = this._focus === null ? (direction === 1 ? 0 : this.count - 1) : this._focus + direction;
    this.focus(next);
  }

  /** Step the focused piece by `ux`/`uy` cells (locked pieces don't move). */
  nudge(ux: number, uy: number): void {
    const p = this.focused;
    if (!p || p.locked) return;
    const { cell_w, cell_h } = this.board.payload.grid;
    p.x += ux * cell_w * 0.25;
    p.y += uy * cell_h * 0.25;
  }

  moveLeft(): void {
    this.nudge(-1, 0);
  }
  moveRight(): void {
    this.nudge(1, 0);
  }
  moveUp(): void {
    this.nudge(0, -1);
  }
  moveDown(): void {
    this.nudge(0, 1);
  }

  /** Quarter-turn the focused piece (rotate mode / FR-017); no-op when locked. */
  rotate(turns = 1): number {
    const p = this.focused;
    if (!p || p.locked) return p?.rotation ?? 0;
    p.rotation = (((p.rotation ?? 0) + turns) % 4 + 4) % 4;
    return p.rotation;
  }
}
