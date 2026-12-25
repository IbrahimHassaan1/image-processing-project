/**
 * Seed-driven cut preview + variation picker (T042, US3) — FR-015.
 *
 * Backs the "cut" step of the flow wizard: before committing, the user browses a few
 * seeded cut-shape variations (tab placement/size differ per seed) rendered from the
 * SAME edge parametrisation the backend publishes, then applies the chosen seed (and
 * tier/style) through `/regenerate`, which reuses the cached master (FR-016).
 *
 * Deterministic by construction: every variation is keyed only by (seed, edgeId) via
 * an FNV-1a hash -> mulberry32 stream, so re-picking the same seed always previews —
 * and later produces — the same shapes. The server's exact RNG stream is Python-side
 * (documented approximation), so previews are representative silhouettes; the applied
 * seed is authoritative once the job's geometry payload arrives.
 */

import type { CutStyle, EdgeCurve, EdgeParams, PuzzleEdge } from "../puzzleTypes";
import { PuzzleApi, type RegenerateRequest } from "../api/client";

/** One previewable cut variation: a seed plus sample edge shapes derived from it. */
export interface SeedVariation {
  seed: number;
  /** Up to `sampleCount` interior edges rendered as normalised curves (p0..p2 form). */
  sampleEdges: EdgeCurve[];
  /** Aggregate knob size across the sample — lets the UI sort "calm <-> wild" cuts. */
  averageTabSize: number;
}

export interface CutPreviewDeps {
  api?: PuzzleApi;
  /** Grid of the pending cut (rows/cols from the wizard's tier choice). */
  rows?: number;
  cols?: number;
  style?: CutStyle;
  /** Interior edges to sample per variation (keeps previews cheap on 10k grids). */
  sampleCount?: number;
}

/* ------------------------------------------------------------- determinism */

/** FNV-1a over the (seed|edgeId) key — stable across runs and platforms. */
function hashKey(seed: number, edgeId: string): number {
  let h = 0x811c9dc5;
  const s = `${seed}|${edgeId}`;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/** mulberry32: tiny deterministic PRNG seeded from the edge key. */
function rngFrom(seed: number, edgeId: string): () => number {
  let a = hashKey(seed, edgeId);
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Sample ranges mirror backend/puzzle/edges.py:build_edges (pos/size/neck/bulge). */
function edgeParams(rng: () => number): EdgeParams {
  const between = (lo: number, hi: number) => Number((lo + rng() * (hi - lo)).toFixed(4));
  return {
    pos: between(0.42, 0.58),
    size: between(0.2, 0.28),
    neck: between(0.14, 0.22),
    bulge: between(0.0, 0.08),
  };
}

/** Normalised classic-knob silhouette for one previewed edge (tab drawn upward, -v).
 * Mirrors `backend/puzzle/edges.py:_knob` so the preview reads like the applied cut. */
function previewCurve(params: EdgeParams): EdgeCurve {
  const { pos, neck, size } = params;
  const h = -size;
  return {
    segments: [
      { k: "C", p0: [0, 0], c1: [pos - neck, 0], c2: [pos - neck, h], p1: [pos, h] },
      { k: "C", p0: [pos, h], c1: [pos + neck, h], c2: [pos + neck, 0], p1: [1, 0] },
    ],
  };
}

/** Peak tab height of a preview curve = the largest perpendicular excursion in the chain. */
function tabSize(curve: EdgeCurve): number {
  let peak = 0;
  for (const seg of curve.segments) {
    for (const p of [seg.p0, seg.p1, seg.c1, seg.c2]) {
      if (p) peak = Math.max(peak, Math.abs(p[1]));
    }
  }
  return peak;
}

/** Deterministic interior-edge ids for a grid — mirrors the server's h/v naming. */
function interiorEdgeIds(rows: number, cols: number): string[] {
  const ids: string[] = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      if (r + 1 < rows) ids.push(`h${r}_${c}`);
      if (c + 1 < cols) ids.push(`v${r}_${c}`);
    }
  }
  return ids;
}

/* ------------------------------------------------------------- controller */

export class CutPreview {
  private readonly api: PuzzleApi;
  private rows: number;
  private cols: number;
  private style: CutStyle;
  private readonly sampleCount: number;
  private seed = 0;
  private variations: SeedVariation[] = [];
  private listeners: Array<(view: CutPreview) => void> = [];

  constructor(deps: CutPreviewDeps = {}) {
    this.api = deps.api ?? new PuzzleApi();
    this.rows = deps.rows ?? 20;
    this.cols = deps.cols ?? 25;
    this.style = deps.style ?? "classic";
    this.sampleCount = deps.sampleCount ?? 6;
  }

  get currentSeed(): number {
    return this.seed;
  }

  get currentStyle(): CutStyle {
    return this.style;
  }

  get grid(): { rows: number; cols: number } {
    return { rows: this.rows, cols: this.cols };
  }

  /** The generated variations, ascending by seed (stable render order). */
  get currentVariations(): readonly SeedVariation[] {
    return this.variations;
  }

  setGrid(rows: number, cols: number): void {
    if (rows < 2 || cols < 2) throw new Error("preview grid needs at least 2x2 cells");
    this.rows = rows;
    this.cols = cols;
    this.emit();
  }

  setStyle(style: CutStyle): void {
    this.style = style;
    this.emit();
  }

  /**
   * Build `count` seed variations deterministically (no network): seeds 0..count-1,
   * each previewing a sample of interior edges. Straight-grid has no knob variation,
   * so it yields a single flat variation.
   */
  generateVariations(count = 4): SeedVariation[] {
    if (this.style === "straight-grid") {
      this.variations = [{ seed: this.seed, sampleEdges: [], averageTabSize: 0 }];
      this.emit();
      return this.variations;
    }
    const ids = interiorEdgeIds(this.rows, this.cols);
    const picks: string[] = [];
    for (let i = 0; i < this.sampleCount && i < ids.length; i++) {
      // Spread the sample across the grid instead of clustering in the top-left.
      picks.push(ids[Math.floor((i * ids.length) / this.sampleCount)]);
    }
    this.variations = Array.from({ length: count }, (_, seed) => {
      const curves = picks.map((edgeId) => {
        const params = edgeParams(rngFrom(seed, edgeId));
        return previewCurve(params);
      });
      const sizes = curves.map(tabSize);
      return {
        seed,
        sampleEdges: curves,
        averageTabSize: sizes.reduce((a, b) => a + b, 0) / Math.max(1, sizes.length),
      };
    });
    this.emit();
    return this.variations;
  }

  /** Pick a variation; the wizard applies it through `regenerateWith`. */
  selectSeed(seed: number): void {
    this.seed = seed;
    this.emit();
  }

  /**
   * Apply the current selection to a finished job via /regenerate (FR-016: reuses the
   * cached master) and wait for the fresh geometry. Returns the authoritative payload.
   */
  async regenerateWith(jobId: string, req: Omit<RegenerateRequest, "seed"> = {}): Promise<{
    status: Awaited<ReturnType<PuzzleApi["regenerate"]>>;
    puzzle: Awaited<ReturnType<PuzzleApi["getPuzzle"]>>;
  }> {
    const status = await this.api.regenerate(jobId, { seed: this.seed, ...req });
    const done = await this.api.waitForJob(jobId, { timeoutMs: 30_000 });
    if (done.status === "failed") {
      throw new Error(`regeneration failed: ${done.error ?? "unknown error"}`);
    }
    const puzzle = await this.api.getPuzzle(jobId);
    return { status, puzzle };
  }

  /** Re-derive a variation for an arbitrary seed (used by hover previews). */
  variationForSeed(seed: number): SeedVariation {
    const ids = interiorEdgeIds(this.rows, this.cols);
    const curves = ids.slice(0, this.sampleCount).map((edgeId) => {
      const params = edgeParams(rngFrom(seed, edgeId));
      return previewCurve(params);
    });
    const sizes = curves.map(tabSize);
    return {
      seed,
      sampleEdges: curves,
      averageTabSize: sizes.reduce((a, b) => a + b, 0) / Math.max(1, sizes.length),
    };
  }

  onChange(listener: (view: CutPreview) => void): () => void {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  private emit(): void {
    for (const listener of this.listeners) listener(this);
  }
}

/** Convenience: convert a published server edge into the same preview curve shape. */
export function curveFromPublishedEdge(edge: PuzzleEdge): EdgeCurve | null {
  return edge.curve;
}
