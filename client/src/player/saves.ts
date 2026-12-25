/**
 * Save/resume controller (T048, US4) — FR-019, SC-006: close/reopen restores EXACTLY.
 *
 * Bridges the live `PieceBoard` (renderer.ts) and the `/v1/jobs/{id}/progress`
 * endpoints (backend/api/progress.py). Two guarantees this module owns:
 *
 *   1. `capture()` serialises the FULL state — position, group id, rotation, solved
 *      flag per piece, plus the elapsed timer — so a restore is pixel-exact;
 *   2. `restore()` validates the save against the CURRENT payload (piece ids must
 *      match) and throws rather than half-restoring a mismatched puzzle — a tier or
 *      seed regeneration invalidates old saves, and silently applying them would be
 *      worse than an error.
 *
 * Autosave is throttled (default 10 s) and best-effort: a failed PUT is retried on
 * the next tick, never a user-visible interruption mid-game.
 */

import type { PiecePlacementDto, ProgressStateDto, PuzzleApi } from "../api/client";
import type { PuzzlePayload } from "../puzzleTypes";

/** Minimal view of the board this controller needs (PieceBoard satisfies it). */
export interface SaveablePiece {
  piece: { id: string };
  x: number;
  y: number;
  locked: boolean;
  rotation?: number;
}

export interface SaveableBoard {
  payload: PuzzlePayload;
  pieces: SaveablePiece[];
  /** Stable group label per piece (union-find root); index-aligned with `pieces`. */
  groupIds?(): string[];
}

export class SaveMismatchError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SaveMismatchError";
  }
}

export class SaveResume {
  private dirty = false;
  private timer: ReturnType<typeof setInterval> | null = null;
  private lastKnownElapsed = 0;

  constructor(
    private readonly api: PuzzleApi,
    private readonly board: SaveableBoard,
    private readonly opts: { autosaveMs?: number; onSaveError?(e: unknown): void } = {},
  ) {}

  /** Snapshot the current state exactly as the backend expects it. */
  capture(elapsedSec: number): { pieces: PiecePlacementDto[]; elapsed: number } {
    const groups = this.board.groupIds?.();
    const pieces: PiecePlacementDto[] = this.board.pieces.map((p, i) => ({
      piece_id: p.piece.id,
      x: p.x,
      y: p.y,
      group_id: groups ? groups[i] : null,
      rotation: p.rotation ?? 0,
      solved: p.locked,
    }));
    return { pieces, elapsed: elapsedSec };
  }

  /** Immediate save (called on pause/close). */
  async save(elapsedSec: number): Promise<ProgressStateDto> {
    this.dirty = false;
    this.lastKnownElapsed = elapsedSec;
    return this.api.saveProgress(this.board.payload.job_id, this.capture(elapsedSec));
  }

  /** Mark state changed; the throttled autosave will flush it. */
  markDirty(): void {
    this.dirty = true;
  }

  /** Start the throttled autosave loop (flushes only when dirty). */
  startAutosave(elapsedProvider: () => number): void {
    this.stopAutosave();
    const ms = this.opts.autosaveMs ?? 10_000;
    this.timer = setInterval(() => {
      if (!this.dirty) return;
      this.save(elapsedProvider()).catch((e) => {
        this.dirty = true; // retry on the next tick
        this.opts.onSaveError?.(e);
      });
    }, ms);
  }

  stopAutosave(): void {
    if (this.timer !== null) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  /**
   * Fetch + apply the saved state. Returns the elapsed timer to resume, or 0 when
   * no save exists yet (the backend's empty baseline). Throws SaveMismatchError if
   * the save belongs to different geometry (e.g. after a regeneration).
   */
  async restore(apply: (piece: SaveablePiece, saved: PiecePlacementDto) => void): Promise<number> {
    const jobId = this.board.payload.job_id;
    const state = await this.api.getProgress(jobId);
    if (state.pieces.length === 0) return state.elapsed ?? 0;

    const byId = new Map(state.pieces.map((p) => [p.piece_id, p]));
    // Every saved id must exist on the board and vice versa — exact restore or error.
    for (const p of this.board.pieces) {
      if (!byId.has(p.piece.id)) {
        throw new SaveMismatchError(`saved progress does not contain piece ${p.piece.id}`);
      }
    }
    for (const saved of state.pieces) {
      if (!this.board.pieces.some((p) => p.piece.id === saved.piece_id)) {
        throw new SaveMismatchError(`save contains unknown piece ${saved.piece_id}`);
      }
    }
    for (const p of this.board.pieces) {
      const saved = byId.get(p.piece.id)!;
      apply(p, saved);
    }
    this.lastKnownElapsed = state.elapsed;
    return state.elapsed;
  }

  /** Elapsed seconds at the last successful save (fallback clock). */
  get lastElapsed(): number {
    return this.lastKnownElapsed;
  }

  /** Clear the server-side save (e.g. after the completion screen). */
  async clear(): Promise<void> {
    this.dirty = false;
    await this.api.clearProgress(this.board.payload.job_id);
  }
}
