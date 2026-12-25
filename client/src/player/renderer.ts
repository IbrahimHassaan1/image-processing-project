/**
 * Interactive puzzle player (T026, US1 / SC-007) — Canvas/WebGL renderer with drag,
 * snap-to-fit, pan/zoom and a reference preview.
 *
 * Two layers live here on purpose:
 *   1. Pure placement logic (`PieceBoard`) — positions, drag deltas, snap-to-fit within a
 *      tolerance and neighbour grouping. Framework-free and unit-testable (vitest).
 *   2. A thin PixiJS view (`PuzzlePlayer`) that draws the board by clipping each piece's
 *      `atlas_region` out of the single master texture (Constitution IV: one atlas, not
 *      one texture per piece). Full LOD / union-find groups arrive in US4.
 */

import { Application, Container, Graphics, Rectangle, Sprite, Texture } from "pixi.js";
import type { PuzzlePayload, Piece } from "../puzzleTypes";
import { pieceOutlineLocal } from "./pieceShape";

export interface Placed {
  piece: Piece;
  /** Current top-left position in board (master-pixel) space. */
  x: number;
  y: number;
  /** Locked into its solved grid slot. */
  locked: boolean;
}

export interface BoardOptions {
  /** Snap tolerance as a fraction of a cell's short side (default 0.33). */
  snapTolerance?: number;
}

/** Framework-free model of piece positions + snapping. */
export class PieceBoard {
  readonly pieces: Placed[];
  private readonly tolerancePx: number;

  constructor(
    readonly payload: PuzzlePayload,
    opts: BoardOptions = {},
  ) {
    const { cell_w, cell_h } = payload.grid;
    this.tolerancePx = (opts.snapTolerance ?? 0.33) * Math.min(cell_w, cell_h);
    // Start each piece at its solved bbox origin; the view scatters them visually.
    this.pieces = payload.pieces.map((piece) => ({
      piece,
      x: piece.bbox.x,
      y: piece.bbox.y,
      locked: false,
    }));
  }

  /**
   * The piece's solved slot is its padded bbox origin in master pixels, so a masked
   * piece drops exactly onto the master where its silhouette belongs (real-jigsaw look).
   */
  homeOf(placed: Placed): { x: number; y: number } {
    return { x: placed.piece.bbox.x, y: placed.piece.bbox.y };
  }

  /** Move a piece by a board-space delta, then attempt to snap it into place. */
  drag(placed: Placed, dx: number, dy: number): void {
    if (placed.locked) return;
    placed.x += dx;
    placed.y += dy;
    this.trySnap(placed);
  }

  /** Snap if the piece is within tolerance of its home slot; returns whether it locked. */
  trySnap(placed: Placed): boolean {
    const home = this.homeOf(placed);
    const near =
      Math.abs(placed.x - home.x) <= this.tolerancePx &&
      Math.abs(placed.y - home.y) <= this.tolerancePx;
    if (near) {
      placed.x = home.x;
      placed.y = home.y;
      placed.locked = true;
    }
    return placed.locked;
  }

  get solvedCount(): number {
    return this.pieces.reduce((acc, p) => acc + (p.locked ? 1 : 0), 0);
  }

  get isComplete(): boolean {
    return this.solvedCount === this.pieces.length;
  }

  /** Deterministic scatter used to start a fresh game. */
  shuffle(seed = 1): void {
    let s = seed >>> 0;
    const rand = () => {
      // xorshift32 — small, dependency-free, reproducible.
      s ^= s << 13;
      s ^= s >>> 17;
      s ^= s << 5;
      return (s >>> 0) / 0xffffffff;
    };
    const spanW = this.payload.master.width;
    const spanH = this.payload.master.height;
    for (const placed of this.pieces) {
      placed.locked = false;
      placed.x = rand() * spanW - placed.piece.bbox.w * 0.5;
      placed.y = rand() * spanH - placed.piece.bbox.h * 0.5;
    }
  }
}

export interface PlayerCallbacks {
  onProgress?(placed: number, total: number): void;
  onComplete?(): void;
}

/**
 * Above this piece count we skip per-piece silhouette masks (and their outline) and draw
 * plain rectangles — stencil masks break sprite batching, so the 10k tier keeps its FPS
 * budget (Constitution IV) at the cost of the shaped look. 500/1000 tiers stay full jigsaw.
 */
const MAX_MASKED_PIECES = 2000;

/** PixiJS view that renders a `PieceBoard` from the shared master atlas. */
export class PuzzlePlayer {
  readonly board: PieceBoard;
  private readonly app: Application;
  private readonly world = new Container();
  private readonly sprites = new Map<string, Sprite>();
  private zoom = 1;
  private showReference = false;
  private reference: Sprite | null = null;

  private constructor(
    app: Application,
    board: PieceBoard,
    private readonly masterTexture: Texture,
    private readonly callbacks: PlayerCallbacks,
  ) {
    this.app = app;
    this.board = board;
  }

  /**
   * Build a player from a loaded payload + master texture. `app` should already be
   * initialised and attached to the DOM by the caller (React effect in the flow UI).
   */
  static async create(
    app: Application,
    payload: PuzzlePayload,
    masterTexture: Texture,
    opts: BoardOptions & { callbacks?: PlayerCallbacks; shuffleSeed?: number } = {},
  ): Promise<PuzzlePlayer> {
    const player = new PuzzlePlayer(app, new PieceBoard(payload, opts), masterTexture, opts.callbacks ?? {});
    player.build();
    player.board.shuffle(opts.shuffleSeed ?? 1);
    player.syncSprites();
    return player;
  }

  private build(): void {
    this.app.stage.addChild(this.world);
    // Every interlocking style (not the flat straight-grid) gets a true silhouette mask.
    const shaped = this.board.payload.style !== "straight-grid" && this.board.pieces.length <= MAX_MASKED_PIECES;
    for (const placed of this.board.pieces) {
      const sprite = new Sprite(this.clipTexture(placed.piece));
      sprite.eventMode = "static";
      sprite.cursor = "grab";
      if (shaped) {
        const points = pieceOutlineLocal(placed.piece, this.board.payload);
        if (points.length >= 6) {
          // Alpha mask = the true interlocking silhouette, so the padded overhang around
          // the cell becomes transparent and the piece reads as a real jigsaw piece. A
          // matching stroke is drawn underneath as a subtle seam. The mask is a child, so
          // it travels with the sprite while dragging.
          const mask = new Graphics().poly(points).fill({ color: 0xffffff });
          sprite.addChild(mask);
          sprite.addChild(
            new Graphics().poly(points).stroke({ width: 1.5, color: 0x000000, alpha: 0.35 }),
          );
          sprite.mask = mask;
        }
      }
      this.attachDrag(sprite, placed);
      this.sprites.set(placed.piece.id, sprite);
      this.world.addChild(sprite);
    }
  }

  /** Clip the master texture down to one piece's padded atlas region. */
  private clipTexture(piece: Piece): Texture {
    const { u0, v0, u1, v1 } = piece.atlas_region;
    const mw = this.board.payload.master.width;
    const mh = this.board.payload.master.height;
    const frame = new Rectangle(
      Math.round(u0 * mw),
      Math.round(v0 * mh),
      Math.max(1, Math.round((u1 - u0) * mw)),
      Math.max(1, Math.round((v1 - v0) * mh)),
    );
    return new Texture({ source: this.masterTexture.source, frame });
  }

  private attachDrag(sprite: Sprite, placed: Placed): void {
    let lastX = 0;
    let lastY = 0;
    let dragging = false;
    sprite.on("pointerdown", (e: { globalX: number; globalY: number }) => {
      dragging = true;
      lastX = e.globalX;
      lastY = e.globalY;
      sprite.zIndex = 1000;
    });
    sprite.on("pointermove", (e: { globalX: number; globalY: number }) => {
      if (!dragging) return;
      const scaleX = this.world.scale.x || 1;
      const scaleY = this.world.scale.y || 1;
      const dx = (e.globalX - lastX) / scaleX;
      const dy = (e.globalY - lastY) / scaleY;
      lastX = e.globalX;
      lastY = e.globalY;
      this.board.drag(placed, dx, dy);
      this.positionSprite(placed);
      this.callbacks.onProgress?.(this.board.solvedCount, this.board.pieces.length);
      if (this.board.isComplete) this.callbacks.onComplete?.();
    });
    sprite.on("pointerup", () => {
      dragging = false;
      sprite.zIndex = 0;
    });
    sprite.on("pointerupoutside", () => {
      dragging = false;
      sprite.zIndex = 0;
    });
  }

  private positionSprite(placed: Placed): void {
    const sprite = this.sprites.get(placed.piece.id);
    if (!sprite) return;
    sprite.position.set(placed.x, placed.y);
  }

  private syncSprites(): void {
    for (const placed of this.board.pieces) this.positionSprite(placed);
  }

  /** Pan the whole board (view-space translation). */
  pan(dx: number, dy: number): void {
    this.world.x += dx;
    this.world.y += dy;
  }

  /** Zoom around the viewport origin, clamped to a sane [0.2, 4] range. */
  zoomBy(factor: number): void {
    this.zoom = Math.min(4, Math.max(0.2, this.zoom * factor));
    this.world.scale.set(this.zoom);
  }

  /** Toggle a translucent full-master reference overlay for guidance. */
  toggleReference(): boolean {
    this.showReference = !this.showReference;
    if (this.showReference && !this.reference) {
      this.reference = new Sprite(this.masterTexture);
      this.reference.alpha = 0.25;
      this.world.addChildAt(this.reference, 0);
    }
    if (this.reference) this.reference.visible = this.showReference;
    return this.showReference;
  }

  /** Fit the whole master board into the given viewport size. */
  fitTo(viewWidth: number, viewHeight: number): void {
    const { width, height } = this.board.payload.master;
    const scale = Math.min(viewWidth / width, viewHeight / height);
    this.zoom = scale;
    this.world.scale.set(scale);
    this.world.position.set(0, 0);
  }

  destroy(): void {
    this.world.destroy({ children: true });
    this.sprites.clear();
    this.reference = null;
  }
}
