/**
 * 10,000-piece player profiling (T043, US4) — FR-018, PRD §9.4, Constitution IV.
 *
 * FPS targets (60 / 60 / ≥30 at 500 / 1,000 / 10,000 pieces) are browser-GLB
 * measurements taken on real devices; what THIS spec pins deterministically is the
 * CPU cost of the per-frame hot paths the renderer runs every frame — LOD planning,
 * spatial-hash queries and union-find group moves — on a synthetic 10,000-piece
 * payload, scaled by device profile. If these budgets hold, the GPU side has its
 * frame time; if they regress, no browser luck can save the FPS target.
 *
 * Device profiles multiply a shared baseline budget:
 *   low-end   2.5x  (old mobile SoC)
 *   mid-range 1.0x  (the PRD §9.4 reference hardware)
 *   high-end  0.5x
 *
 * GPU-side FPS itself is captured manually per release checklist against these
 * same profile budgets (PRD §12: "FPS and memory on one low-end and one mid-range
 * device").
 */
import { describe, expect, it } from "vitest";
import type { Piece, PuzzlePayload } from "../src/puzzleTypes";
import { planFrameAtZoom, type FramePlan } from "../src/player/lod";
import { SpatialHash, findSnapCandidate, type SnapBoard } from "../src/player/snap";
import { GroupFinder } from "../src/player/groups";
import { TilePyramid } from "../src/player/atlas";

// ---------------------------------------------------------------------------
// Synthetic payload builders
// ---------------------------------------------------------------------------
function makePayload(pieces: number, masterW = 3840, masterH = 2160): PuzzlePayload {
  const cols = Math.round(Math.sqrt(pieces * (masterW / masterH)));
  const rows = Math.round(pieces / cols);
  const cellW = masterW / cols;
  const cellH = masterH / rows;
  const list: Piece[] = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x = c * cellW;
      const y = r * cellH;
      list.push({
        id: `p${r}_${c}`,
        grid: { row: r, col: c },
        border: { top: r === 0, right: c === cols - 1, bottom: r === rows - 1, left: c === 0 },
        is_corner: false,
        edges: [],
        bbox: { x: x - cellW * 0.3, y: y - cellH * 0.3, w: cellW * 1.6, h: cellH * 1.6 },
        atlas_region: {
          u0: Math.max(0, (x - cellW * 0.3) / masterW),
          v0: Math.max(0, (y - cellH * 0.3) / masterH),
          u1: Math.min(1, (x + cellW * 1.3) / masterW),
          v1: Math.min(1, (y + cellH * 1.3) / masterH),
        },
      });
    }
  }
  return {
    job_id: "perf",
    master: { width: masterW, height: masterH, produced_by: "lanczos" },
    tier: list.length,
    piece_count: list.length,
    tolerance: 0.02,
    style: "classic",
    seed: 7,
    grid: { rows, cols, cell_w: cellW, cell_h: cellH },
    edges: [],
    pieces: list,
  };
}

/** Median of timing samples — robust against a stray GC pause. */
function median(samples: number[]): number {
  const s = [...samples].sort((a, b) => a - b);
  return s[Math.floor(s.length / 2)];
}

function timeFrames(frames: number, work: (f: number) => void): number {
  const samples: number[] = [];
  for (let f = 0; f < frames; f++) {
    const t0 = performance.now();
    work(f);
    samples.push(performance.now() - t0);
  }
  return median(samples);
}

// ---------------------------------------------------------------------------
// Device profile budgets (ms CPU per frame, mid-range baseline)
// ---------------------------------------------------------------------------
const MID_RANGE = { lodPlan: 2.0, hashRebuild: 8.0, snapQuery: 0.5, groupMove: 1.5 };
const PROFILES: Record<string, number> = { "low-end": 2.5, "mid-range": 1.0, "high-end": 0.5 };

const payload = makePayload(10_000);
const boardPieces = payload.pieces.map((p) => ({ piece: p, x: p.bbox.x, y: p.bbox.y, locked: false }));

describe.each(Object.entries(PROFILES))("device profile: %s", (_name: string, scale: number) => {
  const budget = (ms: number) => ms * scale;

  it("LOD frame planning stays inside its CPU budget at 10,000 pieces", () => {
    // Zoomed-in viewport: most pieces must be culled, few drawn at full detail.
    const view = { x: 900, y: 500, w: 960, h: 540 }; // a quarter of the master
    let plan: FramePlan | null = null;
    const ms = timeFrames(120, (f) => {
      plan = planFrameAtZoom(payload, view, 4, { maxFull: 2500 });
      void plan;
      void f;
    });
    expect(ms).toBeLessThan(budget(MID_RANGE.lodPlan));
    const finalPlan = planFrameAtZoom(payload, view, 4)!;
    expect(finalPlan.draw.length).toBeLessThan(payload.pieces.length * 0.5);
    expect(finalPlan.culled).toBeGreaterThan(payload.pieces.length * 0.5);
  });

  it("spatial-hash rebuild + snap query stay inside their budgets", () => {
    const hash = SpatialHash.forPayload(payload);
    const rebuildMs = timeFrames(30, () => {
      hash.rebuild(boardPieces.map((p, i) => [i, p.x + p.piece.bbox.w / 2, p.y + p.piece.bbox.h / 2]));
    });
    expect(rebuildMs).toBeLessThan(budget(MID_RANGE.hashRebuild));

    // Snap board with a solved anchor region so queries do real neighbour tests.
    const locked = new Set<number>([120, 121, 122]);
    const board: SnapBoard = {
      payload,
      pieceIndex: new Map(payload.pieces.map((p, i) => [p.id, i])),
      positions: (i) => boardPieces[i],
      isLocked: (i) => locked.has(i),
    };
    const queryMs = timeFrames(500, () => {
      const res = findSnapCandidate(board, hash, 173, {}); // near the locked anchor row
      expect(res.tested).toBeLessThan(50); // "nearby pieces only" — never a full scan
    });
    expect(queryMs).toBeLessThan(budget(MID_RANGE.snapQuery));
  });

  it("union-find merges 10,000 pieces and moves a large group fast", () => {
    const finder = new GroupFinder(payload.pieces.length);
    const unionMs = timeFrames(50, () => {
      const f = new GroupFinder(payload.pieces.length);
      for (let i = 1; i < payload.pieces.length; i++) f.union(i - 1, i);
      void f;
    });
    expect(unionMs).toBeLessThan(budget(MID_RANGE.hashRebuild)); // same order as a rebuild

    // One giant group: moving it touches every piece exactly once (O(n) lower bound).
    for (let i = 1; i < payload.pieces.length; i++) finder.union(i - 1, i);
    expect(finder.groupSize(0)).toBe(payload.pieces.length);
    const moveMs = timeFrames(100, () => {
      const root = finder.find(500);
      let touched = 0;
      for (let i = 0; i < finder.count; i++) {
        if (finder.find(i) === root) touched++;
      }
      expect(touched).toBe(finder.count);
    });
    expect(moveMs).toBeLessThan(budget(MID_RANGE.groupMove * 10)); // full-board member scan
  });

  it("tile pyramid keeps per-frame texture requests bounded", () => {
    const pyr = new TilePyramid(payload.master.width, payload.master.height);
    const view = { x: 0, y: 0, w: 960, h: 540 };
    for (const zoom of [0.25, 1, 4]) {
      const level = pyr.levelForZoom(zoom);
      const tiles = pyr.visibleTiles(level, view);
      // A frame must never upload an unbounded tile set (R7 memory guard).
      expect(tiles.length).toBeLessThanOrEqual(64);
    }
  });
});

describe("tier FPS-target mapping (PRD §9.4)", () => {
  it.each([
    { tier: 500, fps: 60 },
    { tier: 1000, fps: 60 },
    { tier: 10_000, fps: 30 },
  ])("$tier pieces target $fps FPS", ({ tier, fps }: { tier: number; fps: number }) => {
    const frameBudgetMs = 1000 / fps;
    const p = makePayload(tier);
    const plan = planFrameAtZoom(p, { x: 0, y: 0, w: p.master.width, h: p.master.height }, 1);
    // CPU planning slice must fit a small fraction of the frame budget, leaving the
    // rest for GPU draw + input. 10 % is the engineering budget this spec polices.
    const ms = timeFrames(200, () => planFrameAtZoom(p, { x: 0, y: 0, w: p.master.width, h: p.master.height }, 1));
    void plan;
    expect(ms).toBeLessThan(frameBudgetMs * 0.1);
  });
});
