/**
 * Before/after comparison tool (T036, US2) — FR-011.
 *
 * Framework-agnostic state controller backing the "compare the original against the
 * enhanced master" step of the flow wizard. Both panels share ONE viewport — zoom and
 * pan are synced so the same master region is shown at the same magnification on the
 * original and the enhanced image, which is what makes the quality difference honest
 * and inspectable.
 *
 * Zoom is limited to 100–400% (BRD: no pixel-peeping beyond 4×); the viewport centre
 * is clamped so both panels always show in-bounds content. The pure state machine is
 * renderable by any host (canvas, <img> + CSS transform, or a tile pyramid viewer
 * fed from `tile_pyramid_ref`) — the renderer only reads `viewportFor()`.
 */

import { PuzzleApi } from "../api/client";

/** Zoom bounds as fractions (1.0 = 100%, 4.0 = 400%). */
export const MIN_ZOOM = 1.0;
export const MAX_ZOOM = 4.0;

/** Single-step zoom increment used by UI +/- controls (50 percentage points). */
export const ZOOM_STEP = 0.5;

/** How the two images are presented; all modes share the same synced viewport. */
export type CompareMode = "slider" | "side-by-side" | "toggle";

/** Normalised rectangle (0..1 of the master) a panel should display. */
export interface Viewport {
  /** Top-left corner in normalised master coordinates. */
  x: number;
  y: number;
  /** Width/height as a fraction of the full master (<= 1 at 100%). */
  width: number;
  height: number;
  /** Zoom factor, 1.0..4.0. */
  zoom: number;
}

/** Aspect ratio of the master frame the viewport is shown through. */
export interface PanelAspect {
  aspect: number;
}

export interface CompareSources {
  /** URL of the original (pre-enhance) image — client blob URL or upload ref. */
  beforeUrl: string;
  /** Optional explicit after URL; defaults to the job master endpoint. */
  afterUrl?: string;
}

export interface CompareViewDeps {
  api?: PuzzleApi;
  sources?: CompareSources;
  aspect?: number;
  mode?: CompareMode;
}

/** Clamp `v` into the inclusive range [lo, hi]. */
function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

/**
 * Synced-viewport state machine for the compare step. Subscribe with `onChange` to
 * re-render whichever rendering technology the host app uses.
 */
export class CompareView {
  private readonly api: PuzzleApi;
  private sources: CompareSources | null;
  private aspect: number;
  private mode: CompareMode;
  private zoom = MIN_ZOOM;
  /** Viewport centre in normalised master coordinates (0..1). */
  private cx = 0.5;
  private cy = 0.5;
  private divider = 0.5;
  private listeners: Array<(view: CompareView) => void> = [];

  constructor(deps: CompareViewDeps = {}) {
    this.api = deps.api ?? new PuzzleApi();
    this.sources = deps.sources ?? null;
    this.aspect = deps.aspect ?? 3840 / 2160;
    this.mode = deps.mode ?? "slider";
  }

  /* ------------------------------------------------------------- sources */

  /** Wire the finished job: after-URL is the master endpoint (FR-011). */
  setJob(jobId: string, beforeUrl: string): void {
    this.sources = { beforeUrl, afterUrl: this.api.masterUrl(jobId) };
    this.emit();
  }

  get beforeUrl(): string | null {
    return this.sources?.beforeUrl ?? null;
  }

  get afterUrl(): string | null {
    return this.sources?.afterUrl ?? null;
  }

  /* ---------------------------------------------------------- synced zoom */

  get currentZoom(): number {
    return this.zoom;
  }

  /** Zoom to any value in [100%, 400%]; clamped, keeps the centre stable. */
  setZoom(zoom: number): void {
    this.zoom = clamp(zoom, MIN_ZOOM, MAX_ZOOM);
    this.emit();
  }

  zoomIn(): void {
    this.setZoom(this.zoom + ZOOM_STEP);
  }

  zoomOut(): void {
    this.setZoom(this.zoom - ZOOM_STEP);
  }

  /* ------------------------------------------------------------ synced pan */

  /** Pan by a drag delta expressed in viewport fractions (0..1 of the visible panel). */
  panBy(dx: number, dy: number): void {
    const w = 1 / this.zoom;
    const h = 1 / this.zoom;
    // Dragging right moves the viewport left: hence the minus signs.
    this.cx = clamp(this.cx - dx * w, w / 2, 1 - w / 2);
    this.cy = clamp(this.cy - dy * h, h / 2, 1 - h / 2);
    this.emit();
  }

  /** Jump the shared centre to a normalised master point (click-to-centre). */
  centerOn(x: number, y: number): void {
    const half = 1 / this.zoom / 2;
    this.cx = clamp(x, half, 1 - half);
    this.cy = clamp(y, half, 1 - half);
    this.emit();
  }

  /* --------------------------------------------------------------- layout */

  get currentMode(): CompareMode {
    return this.mode;
  }

  setMode(mode: CompareMode): void {
    this.mode = mode;
    this.emit();
  }

  /** Slider divider position (0..1 across the panel) for "slider" mode. */
  get sliderDivider(): number {
    return this.divider;
  }

  setSliderDivider(t: number): void {
    this.divider = clamp(t, 0, 1);
    this.emit();
  }

  setAspect(aspect: number): void {
    if (aspect <= 0) throw new Error("aspect must be positive");
    this.aspect = aspect;
    this.emit();
  }

  /* ------------------------------------------------------------ viewport */

  /**
   * The single shared viewport. Both panels MUST render through this rect so
   * magnification and position stay in sync (the point of FR-011).
   */
  get viewport(): Viewport {
    const w = 1 / this.zoom;
    const h = 1 / this.zoom;
    return {
      x: clamp(this.cx - w / 2, 0, 1 - w),
      y: clamp(this.cy - h / 2, 0, 1 - h),
      width: w,
      height: h,
      zoom: this.zoom,
    };
  }

  /** Viewport for one panel, adjusted for the mode (slider shows a split rect). */
  viewportFor(_panel: "before" | "after"): Viewport & PanelAspect {
    const vp = this.viewport;
    const base = { ...vp, aspect: this.aspect };
    if (this.mode === "slider") {
      // The clip line is in *screen* space; the visible image region is unchanged,
      // so both panels keep the identical rect and the host applies the CSS clip.
      return base;
    }
    return base;
  }

  /** Reset to 100% zoom, centred (e.g. when a new job finishes). */
  reset(): void {
    this.zoom = MIN_ZOOM;
    this.cx = 0.5;
    this.cy = 0.5;
    this.emit();
  }

  /* ------------------------------------------------------------ events */

  onChange(listener: (view: CompareView) => void): () => void {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  private emit(): void {
    for (const listener of this.listeners) listener(this);
  }
}
