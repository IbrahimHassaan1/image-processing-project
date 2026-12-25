/**
 * Puzzleforge app shell — the 6-step flow (upload → fit → enhance → preview 4K → cut →
 * play/export) wired to the live `/v1` backend via `PuzzleApi`. The 4K master is generated
 * and shown for approval BEFORE the image is cut into pieces. This is the designer-grade UI
 * layer described in `styles.css`; all data fetching and the pipeline job lifecycle live here.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { PuzzleApi, type FitOption, type JobStatus, type Mode, type UploadResult } from "./api/client";
import type { CutStyle, PuzzlePayload } from "./puzzleTypes";
import { FLOW_STEPS, TIERS, type FlowStep, type Tier } from "./flow/FlowWizard";
import { Stepper } from "./ui/Stepper";
import { PlayerView } from "./ui/PlayerView";
import { ExportPanel } from "./ui/ExportPanel";
import {
  Badge,
  Banner,
  Button,
  CardRadioGroup,
  Field,
  Panel,
  ProgressBar,
  Segmented,
  Spinner,
} from "./ui/primitives";

const STEP_LABEL: Record<FlowStep, string> = {
  upload: "Upload",
  fit: "Fit to frame",
  enhance: "Enhance",
  preview: "Preview 4K",
  cut: "Cut & play",
  play: "Play & export",
};

export function App() {
  const api = useMemo(() => new PuzzleApi(), []);

  const [step, setStep] = useState<FlowStep>("upload");
  const [upload, setUpload] = useState<UploadResult | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const [fitOption, setFitOption] = useState<FitOption>("crop-fill");
  const [mode, setMode] = useState<Mode>("balanced");
  const [tier, setTier] = useState<Tier>(500);
  const [seed, setSeed] = useState(0);
  const [cutStyle, setCutStyle] = useState<CutStyle>("classic");

  const [building, setBuilding] = useState(false);
  const [jobStatus, setJobStatus] = useState<JobStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [payload, setPayload] = useState<PuzzlePayload | null>(null);

  useEffect(() => {
    if (!previewUrl) return;
    return () => URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  const next = useCallback(() => {
    const i = FLOW_STEPS.indexOf(step);
    if (i < FLOW_STEPS.length - 1) setStep(FLOW_STEPS[i + 1]);
  }, [step]);

  const back = useCallback(() => {
    const i = FLOW_STEPS.indexOf(step);
    if (i > 0) setStep(FLOW_STEPS[i - 1]);
  }, [step]);

  const handleFile = useCallback(
    async (file: File) => {
      setError(null);
      setPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(file);
      });
      try {
        const result = await api.upload(file, file.name);
        setUpload(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [api],
  );

  /** Poll a running job, surfacing live stage/progress, until `stop` or failure. */
  const pollTo = useCallback(
    async (jobId: string, stop: (s: JobStatus) => boolean): Promise<JobStatus> => {
      let status = await api.status(jobId);
      setJobStatus(status);
      while (status.status === "queued" || status.status === "running") {
        if (stop(status)) return status;
        await new Promise((r) => setTimeout(r, 400));
        status = await api.status(jobId);
        setJobStatus(status);
      }
      return status;
    },
    [api],
  );

  // Phase 1 — build the 4K master (stages A–G) and stop at the approval gate.
  const generateMaster = useCallback(async () => {
    if (!upload) return;
    setBuilding(true);
    setError(null);
    try {
      const created = await api.createJob({
        upload_id: upload.upload_id,
        tier,
        mode,
        seed,
        fit_option: fitOption,
        cut_style: cutStyle,
        require_approval: true,
      });
      setJobId(created.job_id);
      setStep("preview");
      const status = await pollTo(created.job_id, (s) => s.status === "awaiting_approval");
      if (status.status === "failed") {
        throw new Error(status.error ?? "The master job failed.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBuilding(false);
    }
  }, [api, upload, tier, mode, seed, fitOption, cutStyle, pollTo]);

  // Phase 2 — approve the master and cut it (stage H only, reusing the cached master).
  const confirmAndBuild = useCallback(async () => {
    if (!jobId) return;
    setBuilding(true);
    setError(null);
    try {
      await api.confirm(jobId, { tier, cut_style: cutStyle, seed });
      const status = await pollTo(jobId, (s) => s.status === "done");
      if (status.status === "failed") {
        throw new Error(status.error ?? "The puzzle cut failed.");
      }
      const puzzle = await api.getPuzzle(jobId);
      setPayload(puzzle);
      setStep("play");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBuilding(false);
    }
  }, [api, jobId, tier, cutStyle, seed, pollTo]);

  const reset = useCallback(() => {
    setStep("upload");
    setUpload(null);
    setJobId(null);
    setPayload(null);
    setJobStatus(null);
    setError(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, []);

  return (
    <div className="app-shell">
      <SiteHeader />

      <main className="container">
        <Hero />
        <Stepper current={step} />

        {error ? (
          <div style={{ maxWidth: 760, margin: "0 auto var(--sp-4)" }}>
            <Banner tone="danger">{error}</Banner>
          </div>
        ) : null}

        {step === "upload" ? (
          <UploadStep
            upload={upload}
            previewUrl={previewUrl}
            busy={upload === null && previewUrl !== null}
            onFile={handleFile}
          />
        ) : null}

        {step === "fit" ? <FitStep value={fitOption} onChange={setFitOption} /> : null}

        {step === "enhance" ? <EnhanceStep value={mode} onChange={setMode} /> : null}

        {step === "preview" && jobId ? (
          <PreviewStep api={api} jobId={jobId} status={jobStatus} building={building} />
        ) : null}

        {step === "cut" ? (
          <CutStep
            tier={tier}
            cutStyle={cutStyle}
            seed={seed}
            building={building}
            jobStatus={jobStatus}
            onTier={setTier}
            onCutStyle={setCutStyle}
            onSeed={setSeed}
            onBuild={confirmAndBuild}
          />
        ) : null}

        {step === "play" && jobId && payload ? (
          <PlayStep api={api} jobId={jobId} payload={payload} onRestart={reset} />
        ) : null}

        {step !== "play" ? (
          <div className="btn-row" style={{ maxWidth: 760, marginInline: "auto" }}>
            <Button variant="ghost" onClick={back} disabled={step === "upload"}>
              {step === "preview" ? "← Retune" : "← Back"}
            </Button>
            {step === "upload" ? (
              <Button onClick={next} disabled={!upload}>
                Continue: Fit →
              </Button>
            ) : step === "enhance" ? (
              <Button onClick={generateMaster} disabled={building || !upload}>
                {building ? "Generating…" : "Generate 4K master ✦"}
              </Button>
            ) : step === "preview" ? (
              <Button onClick={next} disabled={jobStatus?.status !== "awaiting_approval"}>
                Looks good — choose puzzle →
              </Button>
            ) : step === "cut" ? (
              <Button onClick={confirmAndBuild} disabled={building}>
                {building ? "Cutting…" : "Cut the puzzle ✦"}
              </Button>
            ) : (
              <Button onClick={next}>
                Continue: {STEP_LABEL[FLOW_STEPS[FLOW_STEPS.indexOf(step) + 1]]} →
              </Button>
            )}
          </div>
        ) : null}

        <SiteFooter />
      </main>
    </div>
  );
}

/* ---------- Header / hero / footer -------------------------------------- */

function SiteHeader() {
  return (
    <header className="site-header">
      <div className="container">
        <span className="brand">
          <span className="brand__mark" aria-hidden="true">
            🧩
          </span>
          <span className="brand__name">
            Puzzle<b>forge</b>
          </span>
        </span>
        <span className="site-header__meta">
          <Badge tone="badge--pill-private">🔒 Private &amp; on-device</Badge>
        </span>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section className="hero">
      <span className="eyebrow">Image → Jigsaw · 4K</span>
      <h1 className="hero__title">
        Turn any image into a <em>playable</em> puzzle
      </h1>
      <p className="hero__sub">
        Upload a photo, upscale it to a crisp 4K master, and cut it into 500, 1,000 or 10,000
        interlocking pieces — playable in the browser and exportable for print.
      </p>
    </section>
  );
}

function SiteFooter() {
  return (
    <footer className="site-footer">
      <p>
        Puzzleforge · gap-free geometry, truthful upscaling, private ingestion. Your images are
        processed and deleted on your terms.
      </p>
    </footer>
  );
}

/* ---------- Step 1: Upload ---------------------------------------------- */

function UploadStep({
  upload,
  previewUrl,
  onFile,
}: {
  upload: UploadResult | null;
  previewUrl: string | null;
  busy: boolean;
  onFile: (file: File) => void;
}) {
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <Panel title="Upload an image" desc="Any size or format. We normalise orientation and strip EXIF on arrival.">
      {!upload ? (
        <div
          className="dropzone"
          data-drag={drag}
          role="button"
          tabIndex={0}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            const file = e.dataTransfer.files?.[0];
            if (file) onFile(file);
          }}
        >
          <div className="dropzone__icon" aria-hidden="true">
            🖼️
          </div>
          <strong>Drop an image here, or click to browse</strong>
          <span className="dropzone__hint">JPG, PNG, WEBP · your file never leaves this server</span>
          <input
            ref={inputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onFile(file);
            }}
          />
        </div>
      ) : (
        <div className="preview">
          <div className="preview__frame">
            {previewUrl ? <img src={previewUrl} alt="Uploaded preview" /> : null}
          </div>
          <dl className="spec-list">
            <div>
              <dt>Dimensions</dt>
              <dd>
                {upload.width} × {upload.height}
              </dd>
            </div>
            <div>
              <dt>Format</dt>
              <dd>{upload.format.toUpperCase()}</dd>
            </div>
            <div>
              <dt>Metadata</dt>
              <dd>{upload.metadata_stripped ? "Stripped ✓" : "Kept"}</dd>
            </div>
          </dl>
        </div>
      )}

      {upload?.warnings?.length ? (
        <div style={{ marginTop: "var(--sp-4)" }}>
          {upload.warnings.map((w, i) => (
            <Banner key={i} tone="warn">
              {w}
            </Banner>
          ))}
        </div>
      ) : null}
    </Panel>
  );
}

/* ---------- Step 2: Fit ------------------------------------------------- */

function FitStep({ value, onChange }: { value: FitOption; onChange: (v: FitOption) => void }) {
  return (
    <Panel title="Fit to frame" desc="How should we make your image fill the puzzle frame?">
      <CardRadioGroup
        ariaLabel="Fit option"
        value={value}
        onChange={onChange}
        options={[
          { value: "crop-fill", label: "Crop & fill", hint: "Fill the frame, trimming the edges. Best for photos." },
          { value: "pad", label: "Pad", hint: "Keep the whole image; add a border to reach the frame." },
          { value: "extend", label: "Smart extend", hint: "Outpaint beyond the edges to fill the frame naturally." },
        ]}
      />
    </Panel>
  );
}

/* ---------- Step 3: Enhance -------------------------------------------- */

function EnhanceStep({ value, onChange }: { value: Mode; onChange: (v: Mode) => void }) {
  return (
    <Panel
      title="Enhance & upscale"
      desc="Higher modes spend more compute for finer detail. We always label the engine used."
    >
      <CardRadioGroup
        ariaLabel="Upscale mode"
        value={value}
        onChange={onChange}
        options={[
          { value: "fast", label: "Fast", hint: "Real-ESRGAN compact (small CNN) — snappy. Classical Lanczos if weights aren't installed." },
          { value: "balanced", label: "Balanced", hint: "Real-ESRGAN x4plus — recommended for photos. Quality with a reasonable wait." },
          { value: "best", label: "Best", hint: "Real-ESRGAN x4plus at full quality — the strongest engine that ships working. Swap in HAT/SUPIR for extra fidelity." },
        ]}
      />
    </Panel>
  );
}

/* ---------- Step 4: Preview the 4K master ------------------------------ */

function PreviewStep({
  api,
  jobId,
  status,
  building,
}: {
  api: PuzzleApi;
  jobId: string;
  status: JobStatus | null;
  building: boolean;
}) {
  const ready = status?.status === "awaiting_approval";
  const src = api.masterUrl(jobId);
  return (
    <Panel
      title="Your 4K master"
      desc="This is the full-resolution image that will be cut. Zoom in to check it — approve, or go back and retune the upscale."
    >
      {ready ? (
        <div className="preview">
          <div className="preview__frame">
            <img src={src} alt="4K master preview" />
          </div>
          <div
            className="btn-row"
            style={{ marginTop: "var(--sp-4)", justifyContent: "flex-start" }}
          >
            <a className="btn" href={src} download={`puzzle-${jobId}-4k.png`}>
              ⬇ Download the 4K image
            </a>
            <Badge tone="badge--pill-private">Ready for approval</Badge>
          </div>
        </div>
      ) : (
        <div className="stack">
          <div className="stage-line">
            <Spinner />
            <span>
              {building ? "Upscaling to 4K…" : labelStage(status?.stage ?? null)} ·{" "}
              {Math.round((status?.progress || 0) * 100)}%
            </span>
          </div>
          <ProgressBar fraction={status?.progress || 0} />
        </div>
      )}
    </Panel>
  );
}

/* ---------- Step 5: Cut ------------------------------------------------- */

/** Human label for the `produced_by` engine recorded on the master. */
function engineLabel(producedBy: string): string {
  const names: Record<string, string> = {
    lanczos: "Lanczos",
    bicubic: "Bicubic",
    realesrgan_compact: "Real-ESRGAN compact",
    realesrgan_x4plus: "Real-ESRGAN x4+",
    realesrgan_anime: "Real-ESRGAN anime",
    hat: "HAT",
    supir: "SUPIR",
    face: "face restore",
  };
  return producedBy
    .split("+")
    .map((part) => names[part] ?? part)
    .join(" + ");
}

function CutStep({
  tier,
  cutStyle,
  seed,
  building,
  jobStatus,
  onTier,
  onCutStyle,
  onSeed,
  onBuild,
}: {
  tier: Tier;
  cutStyle: CutStyle;
  seed: number;
  building: boolean;
  jobStatus: JobStatus | null;
  onTier: (t: Tier) => void;
  onCutStyle: (c: CutStyle) => void;
  onSeed: (s: number) => void;
  onBuild: () => void;
}) {
  return (
    <Panel title="Cut your puzzle" desc="Choose the piece count and cut style, then build.">
      <Field label="Piece count" help="More pieces means a bigger, harder master.">
        <Segmented
          ariaLabel="Piece count"
          value={tier}
          onChange={(t) => onTier(t as Tier)}
          options={TIERS.map((t) => ({ value: t, label: t.toLocaleString() }))}
        />
      </Field>

      <Field label="Cut style">
        <Segmented
          ariaLabel="Cut style"
          value={cutStyle}
          onChange={onCutStyle}
          options={[
            { value: "classic", label: "Knob & Hole" },
            { value: "double-knob", label: "Double Knob" },
            { value: "inward-curve", label: "Inward Curve" },
            { value: "tab-slot", label: "Tab & Slot" },
            { value: "straight-grid", label: "Straight Grid" },
          ]}
        />
      </Field>

      <Field label="Random seed" help="Same seed + same image reproduces the exact same cut.">
        <input
          className="num-input"
          type="number"
          min={0}
          value={seed}
          onChange={(e) => onSeed(Math.max(0, Number(e.target.value) || 0))}
        />
      </Field>

      {building && jobStatus ? (
        <div className="stack" style={{ marginTop: "var(--sp-5)" }}>
          <div className="stage-line">
            <Spinner />
            <span>
              {labelStage(jobStatus.stage)} · {Math.round((jobStatus.progress || 0) * 100)}%
            </span>
          </div>
          <ProgressBar fraction={jobStatus.progress || 0} />
        </div>
      ) : null}

      <div style={{ marginTop: "var(--sp-5)" }}>
        <Button onClick={onBuild} disabled={building}>
          {building ? "Building…" : "Build puzzle ✦"}
        </Button>
      </div>
    </Panel>
  );
}

function labelStage(stage: string | null): string {
  if (!stage) return "Queued";
  const map: Record<string, string> = {
    ingest: "Reading image",
    fit: "Fitting frame",
    enhance: "Upscaling master",
    cut: "Cutting pieces",
    slice: "Slicing atlas",
    export: "Finishing",
  };
  return map[stage] ?? stage;
}

/* ---------- Step 6: Play & Export -------------------------------------- */

function PlayStep({
  api,
  jobId,
  payload,
  onRestart,
}: {
  api: PuzzleApi;
  jobId: string;
  payload: PuzzlePayload;
  onRestart: () => void;
}) {
  return (
    <div className="stack">
      <Panel
        title="Play"
        desc={`Drag pieces to their slots — they snap home when close. ${payload.piece_count.toLocaleString()} pieces, ${payload.style} cut.`}
      >
        <div className="btn-row" style={{ margin: "0 0 var(--sp-5)", justifyContent: "flex-start" }}>
          <a className="btn btn--primary" href={api.masterUrl(jobId)} download={`puzzle-${jobId}-4k.png`}>
            ⬇ Download the 4K image
          </a>
          <Badge>{payload.master.width} × {payload.master.height}</Badge>
          <Badge>Engine: {engineLabel(payload.master.produced_by)}</Badge>
        </div>
        <PlayerView api={api} jobId={jobId} payload={payload} />
      </Panel>

      <Panel title="Export for print" desc="Generate a private artifact. Each link expires automatically.">
        <ExportPanel api={api} jobId={jobId} />
      </Panel>

      <div className="btn-row" style={{ maxWidth: 760, marginInline: "auto" }}>
        <Button variant="ghost" onClick={onRestart}>
          ↺ Start over
        </Button>
      </div>
    </div>
  );
}
