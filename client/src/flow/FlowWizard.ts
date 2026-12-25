/**
 * 5-step flow wizard (T025, US1 entry) — upload -> fit -> enhance -> cut -> play/export.
 *
 * A small framework-agnostic state machine: the React layer (or tests) drives it via
 * `next()`/`back()`/`setStep()`. Back-navigation never discards earlier choices — the
 * accumulated `choices` object is the single source of truth handed to the API when the
 * job is created (spec US1 "keeps earlier choices on back-nav").
 */

import type { CutStyle } from "../puzzleTypes";
import {
  PuzzleApi,
  type CreateJobRequest,
  type FitOption,
  type JobStatus,
  type Mode,
  type UploadResult,
} from "../api/client";

export type FlowStep = "upload" | "fit" | "enhance" | "preview" | "cut" | "play";

/** Ordered steps of the wizard. */
export const FLOW_STEPS: readonly FlowStep[] = [
  "upload",
  "fit",
  "enhance",
  "preview",
  "cut",
  "play",
] as const;

/** Valid piece-count tiers offered by the product (FR-012). */
export const TIERS = [500, 1000, 10000] as const;
export type Tier = (typeof TIERS)[number];

/** User-accumulated selections across the wizard. Survives back/forward navigation. */
export interface FlowChoices {
  fitOption: FitOption;
  mode: Mode;
  tier: Tier;
  seed: number;
  cutStyle: CutStyle;
}

export const DEFAULT_CHOICES: FlowChoices = {
  fitOption: "crop-fill",
  mode: "balanced",
  tier: 500,
  seed: 0,
  cutStyle: "classic",
};

/** A pipeline run is ready to play once these are populated. */
export interface FlowResult {
  jobId: string;
  upload: UploadResult;
  status: JobStatus;
}

export interface FlowWizardDeps {
  api?: PuzzleApi;
  choices?: Partial<FlowChoices>;
}

export class FlowWizard {
  private readonly api: PuzzleApi;
  private readonly choices: FlowChoices;
  private index = 0;
  private upload: UploadResult | null = null;
  private job: { jobId: string; status: JobStatus } | null = null;

  constructor(deps: FlowWizardDeps = {}) {
    this.api = deps.api ?? new PuzzleApi();
    this.choices = { ...DEFAULT_CHOICES, ...deps.choices };
  }

  get step(): FlowStep {
    return FLOW_STEPS[this.index];
  }

  get atFirst(): boolean {
    return this.index === 0;
  }

  get atLast(): boolean {
    return this.index === FLOW_STEPS.length - 1;
  }

  /** Snapshot of the current choices (do not mutate the returned copy). */
  get currentChoices(): FlowChoices {
    return { ...this.choices };
  }

  get uploaded(): UploadResult | null {
    return this.upload;
  }

  get result(): FlowResult | null {
    if (!this.upload || !this.job) return null;
    return { jobId: this.job.jobId, upload: this.upload, status: this.job.status };
  }

  /** Update a single choice; allowed at any time so back-nav edits persist. */
  set<K extends keyof FlowChoices>(key: K, value: FlowChoices[K]): void {
    this.choices[key] = value;
  }

  goBack(): FlowStep {
    if (this.index > 0) this.index -= 1;
    return this.step;
  }

  /** Advance one step; the final cut->play transition kicks off the job. */
  async next(): Promise<FlowStep> {
    if (this.step === "cut") {
      await this.runJob();
    }
    if (!this.atLast) this.index += 1;
    return this.step;
  }

  goTo(target: FlowStep): void {
    const found = FLOW_STEPS.indexOf(target);
    if (found === -1) throw new Error(`unknown step ${target}`);
    // Jumping forward to "play" requires a finished job; guard it.
    if (target === "play" && !this.job) {
      throw new Error("cannot reach play step before a job has run");
    }
    this.index = found;
  }

  /** Step 1 — upload the raw image and remember normalised metadata + warnings. */
  async uploadImage(file: File | Blob, filename?: string): Promise<UploadResult> {
    this.upload = await this.api.upload(file, filename);
    return this.upload;
  }

  buildRequest(): CreateJobRequest {
    if (!this.upload) throw new Error("no image uploaded yet");
    return {
      upload_id: this.upload.upload_id,
      tier: this.choices.tier,
      mode: this.choices.mode,
      seed: this.choices.seed,
      fit_option: this.choices.fitOption,
      cut_style: this.choices.cutStyle,
      // Generate the 4K master first and hold for approval before cutting.
      require_approval: true,
    };
  }

  /** Enqueue + await the async pipeline. Called on the cut -> play transition. */
  private async runJob(): Promise<JobStatus> {
    if (!this.upload) throw new Error("no image uploaded yet");
    const created = await this.api.createJob(this.buildRequest());
    // Run to the master-approval gate, then approve it and finish the cut.
    let status = await this.api.waitForJob(created.job_id, { stopAtApproval: true });
    if (status.status === "awaiting_approval") {
      await this.api.confirm(created.job_id, {
        tier: this.choices.tier,
        cut_style: this.choices.cutStyle,
        seed: this.choices.seed,
      });
      status = await this.api.waitForJob(created.job_id);
    }
    if (status.status === "failed") {
      throw new Error(`job ${created.job_id} failed: ${status.error ?? "unknown error"}`);
    }
    this.job = { jobId: created.job_id, status };
    return status;
  }
}
