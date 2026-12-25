/**
 * ExportPanel (FR-020–024) — one card per artifact kind. Calls `POST /export`, then hands
 * back a private, expiring download URL. Retention/expiry is surfaced honestly.
 */

import { useState } from "react";
import type { PuzzleApi, ExportDto, ExportRequestDto } from "../api/client";
import { Button, Banner } from "./primitives";

interface ExportKind {
  kind: ExportRequestDto["kind"];
  format: NonNullable<ExportRequestDto["format"]>;
  icon: string;
  title: string;
  desc: string;
}

const KINDS: readonly ExportKind[] = [
  { kind: "master", format: "png", icon: "🖼", title: "Master PNG", desc: "The upscaled 4K master, lossless." },
  { kind: "master", format: "jpg", icon: "📷", title: "Master JPEG", desc: "Smaller master for quick sharing." },
  { kind: "cutlines", format: "svg", icon: "✂", title: "Cut lines (SVG)", desc: "Vector piece outlines for laser/CNC." },
  { kind: "print", format: "pdf", icon: "📄", title: "Print sheet (PDF)", desc: "Bleed + registration for physical print." },
  { kind: "pieces", format: "zip", icon: "🧩", title: "Piece pack (ZIP)", desc: "Every piece as an individual image." },
];

export function ExportPanel({ api, jobId }: { api: PuzzleApi; jobId: string }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, ExportDto>>({});
  const [error, setError] = useState<string | null>(null);

  async function run(exp: ExportKind) {
    const key = `${exp.kind}:${exp.format}`;
    setBusy(key);
    setError(null);
    try {
      const dto = await api.createExport(jobId, { kind: exp.kind, format: exp.format });
      setResults((prev) => ({ ...prev, [key]: dto }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="stack">
      {error ? <Banner tone="danger">{error}</Banner> : null}
      <div className="export-grid">
        {KINDS.map((exp) => {
          const key = `${exp.kind}:${exp.format}`;
          const done = results[key];
          return (
            <div className="export-card" key={key}>
              <div className="export-card__icon" aria-hidden="true">
                {exp.icon}
              </div>
              <div>
                <b>{exp.title}</b>
                <div className="muted" style={{ fontSize: "var(--text-sm)" }}>
                  {exp.desc}
                </div>
              </div>
              {done ? (
                <a className="btn btn--primary" href={api.exportUrl(jobId, done.export_id)} download>
                  Download
                </a>
              ) : (
                <Button variant="ghost" onClick={() => run(exp)} disabled={busy === key}>
                  {busy === key ? "Creating…" : "Create"}
                </Button>
              )}
              {done ? (
                <p className="field__help">Expires {new Date(done.expires_at).toLocaleString()}</p>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
