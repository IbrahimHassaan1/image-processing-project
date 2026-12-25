/**
 * PlayerView — the React shell around the PixiJS `PuzzlePlayer` (Constitution IV: one
 * master atlas, LOD-friendly). Owns the WebGL lifecycle, streams the finished geometry +
 * master image from `/v1`, drives the framework-free `PuzzleHud`, and offers the toolbar
 * (zoom / fit / reference / pause) plus save-and-resume (FR-019).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { Application, Texture } from "pixi.js";
import type { PuzzleApi } from "../api/client";
import type { PuzzlePayload } from "../puzzleTypes";
import { PuzzlePlayer } from "../player/renderer";
import { PuzzleHud, type HudSnapshot } from "../player/hud";
import { ProgressBar, Button, Spinner } from "./primitives";

interface PlayerViewProps {
  api: PuzzleApi;
  jobId: string;
  payload: PuzzlePayload;
}

export function PlayerView({ api, jobId, payload }: PlayerViewProps) {
  const mountRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<PuzzlePlayer | null>(null);
  const hudRef = useRef<PuzzleHud | null>(null);
  const [hud, setHud] = useState<HudSnapshot | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showReference, setShowReference] = useState(false);
  const [paused, setPaused] = useState(false);
  const [savedAt, setSavedAt] = useState<string | null>(null);

  useEffect(() => {
    let disposed = false;
    let app: Application | null = null;
    const hud = new PuzzleHud();
    hudRef.current = hud;
    const unsubscribe = hud.subscribe(setHud);

    async function boot() {
      const mount = mountRef.current;
      if (!mount) return;
      try {
        // Load the master as a single shared texture (one atlas for every piece).
        const res = await fetch(api.masterUrl(jobId));
        if (!res.ok) throw new Error(`master load failed: ${res.status}`);
        const blob = await res.blob();
        const bitmap = await createImageBitmap(blob);
        const texture = Texture.from(bitmap);

        app = new Application();
        await app.init({
          resizeTo: mount,
          background: 0x070b1c,
          antialias: true,
          resolution: Math.min(window.devicePixelRatio || 1, 2),
          autoDensity: true,
        });
        if (disposed) return;
        mount.appendChild(app.canvas);

        const player = await PuzzlePlayer.create(app, payload, texture, {
          callbacks: {
            onProgress: (solved, total) => hud.reportProgress(solved, total),
            onComplete: () => hud.reportProgress(payload.piece_count, payload.piece_count),
          },
          shuffleSeed: payload.seed || 1,
        });
        playerRef.current = player;
        player.fitTo(app.renderer.width, app.renderer.height);

        // Restore a saved game if one exists; otherwise start fresh.
        const saved = await api.getProgress(jobId);
        if (saved.pieces.length > 0) hud.resume(payload.piece_count, countSolved(saved.pieces), saved.elapsed);
        else hud.start(payload.piece_count);

        setReady(true);
      } catch (err) {
        if (!disposed) setError(err instanceof Error ? err.message : String(err));
      }
    }

    void boot();
    return () => {
      disposed = true;
      unsubscribe();
      hud.stop();
      playerRef.current?.destroy();
      playerRef.current = null;
      app?.destroy(true, { children: true });
      app = null;
    };
  }, [api, jobId, payload]);

  const zoom = useCallback((factor: number) => {
    const mount = mountRef.current;
    if (playerRef.current && mount) playerRef.current.zoomBy(factor);
  }, []);

  const fit = useCallback(() => {
    const mount = mountRef.current;
    if (playerRef.current && mount) playerRef.current.fitTo(mount.clientWidth, mount.clientHeight);
  }, []);

  const toggleReference = useCallback(() => {
    if (!playerRef.current) return;
    setShowReference(playerRef.current.toggleReference());
  }, []);

  const togglePause = useCallback(() => {
    const hud = hudRef.current;
    if (!hud) return;
    if (paused) {
      hud.unpause();
      setPaused(false);
    } else {
      hud.pause();
      setPaused(true);
    }
  }, [paused]);

  const save = useCallback(async () => {
    const hud = hudRef.current;
    const player = playerRef.current;
    if (!hud || !player) return;
    const snap = hud.snapshot();
    await api.saveProgress(jobId, {
      pieces: player.board.pieces.map((p) => ({
        piece_id: p.piece.id,
        x: p.x,
        y: p.y,
        solved: p.locked,
      })),
      elapsed: snap.elapsedSec,
    });
    setSavedAt(new Date().toLocaleTimeString());
  }, [api, jobId]);

  if (error) {
    return (
      <div className="panel center">
        <p role="alert" style={{ color: "var(--danger)" }}>
          Could not start the puzzle: {error}
        </p>
      </div>
    );
  }

  return (
    <div className="player-wrap">
      <div className="hud" role="status" aria-live="polite">
        <span className="hud__chip">
          <b>⏱</b> {hud?.timeLabel ?? "00:00"}
        </span>
        <ProgressBar fraction={hud?.fraction ?? 0} />
        <span className="hud__chip">
          <b>{hud?.percentLabel ?? "0%"}</b> placed
        </span>
      </div>

      <div className="board" ref={mountRef}>
        {!ready ? (
          <div className="complete-overlay" style={{ background: "transparent", backdropFilter: "none" }}>
            <Spinner />
            <p className="muted">Preparing your puzzle…</p>
          </div>
        ) : null}

        {hud?.state === "complete" ? (
          <div className="complete-overlay">
            <h2>Puzzle complete!</h2>
            <p className="muted">
              Solved in {hud.timeLabel} · {payload.piece_count.toLocaleString()} pieces
            </p>
          </div>
        ) : null}
      </div>

      <div className="toolbar">
        <button className="tool" type="button" onClick={() => zoom(1.2)}>
          Zoom in
        </button>
        <button className="tool" type="button" onClick={() => zoom(1 / 1.2)}>
          Zoom out
        </button>
        <button className="tool" type="button" onClick={fit}>
          Fit board
        </button>
        <button className="tool" type="button" aria-pressed={showReference} onClick={toggleReference}>
          Reference
        </button>
        <button className="tool" type="button" aria-pressed={paused} onClick={togglePause} disabled={!ready}>
          {paused ? "Resume" : "Pause"}
        </button>
        <Button variant="ghost" onClick={save} disabled={!ready}>
          Save progress
        </Button>
      </div>
      {savedAt ? <p className="field__help center">Saved at {savedAt}</p> : null}
    </div>
  );
}

function countSolved(pieces: Array<{ solved?: boolean }>): number {
  return pieces.reduce((acc, p) => acc + (p.solved ? 1 : 0), 0);
}
