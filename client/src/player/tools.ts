/**
 * Player tools (T049, US4) — FR-017 / PRD FR-29: edge-only filter, tray/box,
 * shuffle and optional rotate, as framework-free state the view binds to.
 *
 * Everything here is a pure toggle/collection over a board-like model — one-tap
 * filter changes (PRD acceptance) never mutate piece geometry, they only decide
 * which pieces the renderer shows and how rotation state advances.
 */

import type { Piece, PuzzlePayload } from "../puzzleTypes";

/** A piece with live player state (renderer.ts `Placed` satisfies this shape). */
export interface ToolPiece {
  piece: Piece;
  x: number;
  y: number;
  locked: boolean;
  rotation?: number;
}

export type FilterMode = "all" | "edges" | "tray";

/** Border pieces have at least one flat outer edge (also the four corners). */
export function isEdgePiece(piece: Piece): boolean {
  return piece.border.top || piece.border.right || piece.border.bottom || piece.border.left;
}

/** Deterministic xorshift32 — same as the renderer shuffle so seeds stay stable. */
function xorshift(seed: number): () => number {
  let s = seed >>> 0 || 1;
  return () => {
    s ^= s << 13;
    s ^= s >>> 17;
    s ^= s << 5;
    return (s >>> 0) / 0xffffffff;
  };
}

export class PlayerTools {
  filter: FilterMode = "all";
  rotateEnabled = false;
  /** Tracked by id so re-toggling a filter never loses the box contents. */
  private trayIds = new Set<string>();

  constructor(readonly payload: PuzzlePayload) {}

  // --- filters (PRD FR-29: toggle in one tap) --------------------------------
  setFilter(mode: FilterMode): FilterMode {
    this.filter = mode;
    return this.filter;
  }

  toggleEdgeFilter(): FilterMode {
    this.filter = this.filter === "edges" ? "all" : "edges";
    return this.filter;
  }

  /** Pieces the renderer should draw for the board area under the current filter. */
  visibleBoardPieces(all: ToolPiece[]): ToolPiece[] {
    switch (this.filter) {
      case "edges":
        return all.filter((p) => isEdgePiece(p.piece) && !this.trayIds.has(p.piece.id));
      case "tray":
        return all.filter((p) => this.trayIds.has(p.piece.id) && !p.locked);
      default:
        return all.filter((p) => !this.trayIds.has(p.piece.id));
    }
  }

  // --- tray / box --------------------------------------------------------------
  /** Move unsolved pieces into the box (they leave the board view, not the model). */
  tray(pieces: ToolPiece[]): number {
    let moved = 0;
    for (const p of pieces) {
      if (!p.locked && !this.trayIds.has(p.piece.id)) {
        this.trayIds.add(p.piece.id);
        moved++;
      }
    }
    return moved;
  }

  /** Bring the named pieces back onto the board (optionally at a spot). */
  untray(ids: Iterable<string>, pieces: ToolPiece[], at?: { x: number; y: number }): number {
    const wanted = new Set(ids);
    let moved = 0;
    for (const p of pieces) {
      if (!wanted.has(p.piece.id)) continue;
      if (this.trayIds.delete(p.piece.id)) {
        if (at) {
          p.x = at.x;
          p.y = at.y;
        }
        moved++;
      }
    }
    return moved;
  }

  isTrayed(id: string): boolean {
    return this.trayIds.has(id);
  }

  get trayCount(): number {
    return this.trayIds.size;
  }

  // --- shuffle -----------------------------------------------------------------
  /** Deterministic scatter into the box region below/left of the board frame.
   *  `boardW/boardH` are the master dims; pieces land in a surrounding margin band. */
  shuffle(pieces: ToolPiece[], seed = 1, margin = 1.2): { x: number; y: number }[] {
    const rand = xorshift(seed);
    const W = this.payload.master.width * margin;
    const H = this.payload.master.height * margin;
    const spots: { x: number; y: number }[] = [];
    for (const p of pieces) {
      if (p.locked) continue; // shuffle never dislodges solved work
      const spot = {
        x: rand() * W - p.piece.bbox.w * 0.5,
        y: rand() * H - p.piece.bbox.h * 0.5,
      };
      p.x = spot.x;
      p.y = spot.y;
      spots.push(spot);
    }
    return spots;
  }

  // --- rotate (optional setting, FR-017) ----------------------------------------
  enableRotate(on = true): void {
    this.rotateEnabled = on;
  }

  /** Quarter-turn a loose piece; no-op when rotate mode is off or the piece is locked. */
  rotate(item: ToolPiece, turns = 1): number {
    if (!this.rotateEnabled || item.locked) return item.rotation ?? 0;
    item.rotation = (((item.rotation ?? 0) + turns) % 4 + 4) % 4;
    return item.rotation;
  }
}
