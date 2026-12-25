/**
 * Player HUD (T050, US4) — FR-019 / PRD FR-32: timer, progress bar and the
 * completion screen that triggers at 100 % joined.
 *
 * Framework-free clock + percentages the React layer renders. The ticker takes an
 * injectable `now` so tests (and the save/resume restore path) drive time without
 * waiting; the timer is the same value `saves.ts` persists, so a resume continues
 * the clock exactly (SC-006).
 */

export type HudState = "idle" | "running" | "paused" | "complete";

export interface HudSnapshot {
  elapsedSec: number;
  /** 0..1 — solved pieces / total. */
  fraction: number;
  solved: number;
  total: number;
  state: HudState;
  /** mm:ss for the timer chip. */
  timeLabel: string;
  /** rounded whole percent for the progress bar aria label. */
  percentLabel: string;
}

export class PuzzleHud {
  private state: HudState = "idle";
  private elapsed = 0; // seconds of RUN time (pauses excluded, resumes exact)
  private since: number | null = null; // start stamp of the current running span
  private solved = 0;
  private total = 0;
  private readonly onComplete: (() => void) | undefined;
  private readonly now: () => number;
  private timer: ReturnType<typeof setInterval> | null = null;
  private onChange: ((snap: HudSnapshot) => void) | null = null;
  private readonly tickMs: number;

  constructor(opts: { now?: () => number; onComplete?(): void; tickMs?: number } = {}) {
    this.now = opts.now ?? (() => Date.now());
    this.onComplete = opts.onComplete;
    this.tickMs = opts.tickMs ?? 500;
  }

  /** Subscribe to HUD changes (React binds this to state); returns an unsubscribe. */
  subscribe(listener: (snap: HudSnapshot) => void): () => void {
    this.onChange = listener;
    this.emit();
    return () => {
      if (this.onChange === listener) this.onChange = null;
    };
  }

  // --- lifecycle -------------------------------------------------------------
  /** Begin a fresh game (or reopen one with no save). */
  start(totalPieces: number, solvedPieces = 0, elapsedSec = 0): void {
    this.total = totalPieces;
    this.solved = solvedPieces;
    this.elapsed = elapsedSec;
    this.state = "running";
    this.since = this.now();
    this.startTicker();
    this.emit();
  }

  /** Resume with the timer/progress a save recorded (FR-019 exact restore). */
  resume(totalPieces: number, solvedPieces: number, elapsedSec: number): void {
    this.start(totalPieces, solvedPieces, elapsedSec);
  }

  pause(): number {
    this.clockIntoElapsed();
    this.since = null;
    if (this.state === "running") this.state = "paused";
    this.stopTicker();
    this.emit();
    return this.elapsed;
  }

  unpause(): void {
    if (this.state !== "paused") return;
    this.state = "running";
    this.since = this.now();
    this.startTicker();
    this.emit();
  }

  /** Stop the clock entirely (game over / component unmount). */
  stop(): void {
    this.clockIntoElapsed();
    this.since = null;
    this.stopTicker();
  }

  // --- progress ---------------------------------------------------------------
  /** Called by the player whenever pieces lock (drag/snap/group merge). */
  reportProgress(solved: number, total: number): void {
    const wasComplete = this.state === "complete";
    this.solved = solved;
    this.total = total;
    if (total > 0 && solved >= total) {
      if (this.state !== "complete") {
        this.state = "complete"; // completion triggers at exactly 100 % joined
        this.clockIntoElapsed();
        this.since = null;
        this.stopTicker();
        if (!wasComplete) this.onComplete?.();
      }
    } else if (this.state === "complete") {
      // Pieces came UNDONE below 100 % (e.g. a restore put a loose piece back):
      this.state = "running";
      this.since = this.now();
      this.startTicker();
    }
    this.emit();
  }

  // --- readouts ----------------------------------------------------------------
  get fraction(): number {
    return this.total > 0 ? this.solved / this.total : 0;
  }

  snapshot(): HudSnapshot {
    const elapsed = this.elapsed + (this.since !== null ? (this.now() - this.since) / 1000 : 0);
    return {
      elapsedSec: elapsed,
      fraction: this.fraction,
      solved: this.solved,
      total: this.total,
      state: this.state,
      timeLabel: formatClock(elapsed),
      percentLabel: `${Math.round(this.fraction * 100)}%`,
    };
  }

  private emit(): void {
    this.onChange?.(this.snapshot());
  }

  private clockIntoElapsed(): void {
    if (this.since !== null) {
      this.elapsed += (this.now() - this.since) / 1000;
      this.since = null;
    }
  }

  private startTicker(): void {
    if (this.timer !== null) return;
    this.timer = setInterval(() => this.emit(), this.tickMs);
  }

  private stopTicker(): void {
    if (this.timer !== null) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }
}

/** mm:ss (h:mm:ss past an hour) for the timer chip. */
export function formatClock(totalSec: number): string {
  const s = Math.max(0, Math.floor(totalSec));
  const hh = Math.floor(s / 3600);
  const mm = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return hh > 0 ? `${hh}:${pad(mm)}:${pad(ss)}` : `${pad(mm)}:${pad(ss)}`;
}
