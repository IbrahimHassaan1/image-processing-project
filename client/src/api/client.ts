/**
 * Thin typed wrapper over the `/v1` HTTP contract (contracts/api.md). Used by the
 * 5-step flow wizard to drive upload -> job -> status -> puzzle, and by the player to
 * fetch the finished geometry. No framework coupling: works in browser or tests.
 */

import type { CutStyle, PuzzlePayload } from "../puzzleTypes";

export type JobStatusValue = "queued" | "running" | "done" | "failed" | "awaiting_approval";
// Mirror the backend /v1 contract (backend/api/app.py JobRequest): the fit option is
// validated by pattern `crop-fill|pad|extend` and the mode by `fast|balanced|best`.
export type FitOption = "crop-fill" | "pad" | "extend";
export type Mode = "fast" | "balanced" | "best";

export interface UploadResult {
  upload_id: string;
  width: number;
  height: number;
  format: string;
  metadata_stripped: boolean;
  quality_report?: Record<string, number>;
  warnings?: string[];
}

export interface JobStatus {
  job_id: string;
  status: JobStatusValue;
  stage: string | null;
  progress: number;
  error?: string | null;
  warnings?: string[];
  master_ref?: string | null;
}

export interface CreateJobRequest {
  upload_id: string;
  tier: number;
  mode?: Mode;
  seed?: number;
  fit_option?: FitOption;
  cut_style?: CutStyle;
  /** Pause after the 4K master (stage G) so the user can approve before the cut. */
  require_approval?: boolean;
}

/** POST /jobs/{id}/confirm body — approve the master and choose the cut. */
export interface ConfirmJobRequest {
  tier?: number;
  cut_style?: CutStyle;
  seed?: number;
}

/** POST /jobs/{id}/regenerate body (US3) — every field optional, only changes what is sent. */
export interface RegenerateRequest {
  tier?: number;
  cut_style?: CutStyle;
  seed?: number;
}

/** Save/resume play state (FR-019) — mirror of `backend/jobs/progress.py`. */
export interface PiecePlacementDto {
  piece_id: string;
  x: number;
  y: number;
  group_id?: string | null;
  rotation?: number;
  solved?: boolean;
}

export interface ProgressStateDto {
  job_id: string;
  pieces: PiecePlacementDto[];
  elapsed: number;
  updated_at: string | null;
}

/** POST /jobs/{id}/export request body (contracts/api.md). */
export interface ExportRequestDto {
  kind: "master" | "cutlines" | "print" | "pieces";
  format?: "png" | "jpg" | "svg" | "pdf" | "zip";
  jpeg_quality?: number;
  dpi?: number;
  bleed_in?: number;
  /** [width, height] in `physical_unit`; honoured by cutlines. */
  physical_size?: [number, number];
  physical_unit?: "in" | "cm";
}

/** Export response: private artifact ref + retention expiry (FR-020–024). */
export interface ExportDto {
  export_id: string;
  job_id: string;
  kind: string;
  format: string;
  artifact_ref: string;
  created_at: string;
  expires_at: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class PuzzleApi {
  constructor(readonly baseUrl: string = "/v1") {}

  private url(path: string): string {
    return `${this.baseUrl}${path}`;
  }

  private async json<T>(res: Response): Promise<T> {
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = (await res.json()) as { detail?: unknown };
        if (body.detail) detail = JSON.stringify(body.detail);
      } catch {
        /* non-JSON error body: keep statusText */
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as T;
  }

  /** POST /uploads — multipart image upload, returns normalised metadata. */
  async upload(file: File | Blob, filename = "image"): Promise<UploadResult> {
    const form = new FormData();
    form.append("file", file, filename);
    const res = await fetch(this.url("/uploads"), { method: "POST", body: form });
    return this.json<UploadResult>(res);
  }

  /** POST /jobs — enqueue a puzzle job, returns 202 with a queued status. */
  async createJob(req: CreateJobRequest): Promise<JobStatus> {
    const res = await fetch(this.url("/jobs"), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    return this.json<JobStatus>(res);
  }

  /** GET /jobs/{id} — poll job status/progress. */
  async status(jobId: string): Promise<JobStatus> {
    const res = await fetch(this.url(`/jobs/${jobId}`));
    return this.json<JobStatus>(res);
  }

  /** Poll until the job is done/failed (or the timeout budget is spent). */
  async waitForJob(
    jobId: string,
    opts: { timeoutMs?: number; intervalMs?: number; stopAtApproval?: boolean } = {},
  ): Promise<JobStatus> {
    const timeoutMs = opts.timeoutMs ?? 120_000;
    const intervalMs = opts.intervalMs ?? 500;
    const deadline = Date.now() + timeoutMs;
    for (;;) {
      const status = await this.status(jobId);
      if (status.status === "done" || status.status === "failed") return status;
      if (status.status === "awaiting_approval" && opts.stopAtApproval) return status;
      if (Date.now() > deadline) {
        throw new ApiError(408, `job ${jobId} did not finish within ${timeoutMs}ms`);
      }
      await new Promise((resolve) => setTimeout(resolve, intervalMs));
    }
  }

  /** GET /jobs/{id}/puzzle — finished geometry payload. */
  async getPuzzle(jobId: string): Promise<PuzzlePayload> {
    const res = await fetch(this.url(`/jobs/${jobId}/puzzle`));
    return this.json<PuzzlePayload>(res);
  }

  /**
   * POST /jobs/{id}/regenerate — change tier/cut style/seed reusing the cached master
   * (FR-016: never re-runs the upscale). Returns 202; poll `status` as after creation.
   */
  async regenerate(jobId: string, req: RegenerateRequest): Promise<JobStatus> {
    const res = await fetch(this.url(`/jobs/${jobId}/regenerate`), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    return this.json<JobStatus>(res);
  }

  /**
   * POST /jobs/{id}/confirm — approve a previewed 4K master and cut it, applying the
   * chosen tier/style/seed. Runs ONLY the geometry stage on the cached master. Returns 202;
   * poll `status` until done, then `getPuzzle`.
   */
  async confirm(jobId: string, req: ConfirmJobRequest = {}): Promise<JobStatus> {
    const res = await fetch(this.url(`/jobs/${jobId}/confirm`), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    return this.json<JobStatus>(res);
  }

  /** URL for the master image download/stream (used by the player + export step). */
  masterUrl(jobId: string): string {
    return this.url(`/jobs/${jobId}/master`);
  }

  /**
   * GET /jobs/{id}/progress — saved play state, or the empty baseline
   * (`pieces: [], elapsed: 0`) when nothing has been saved yet (FR-019).
   */
  async getProgress(jobId: string): Promise<ProgressStateDto> {
    const res = await fetch(this.url(`/jobs/${jobId}/progress`));
    return this.json<ProgressStateDto>(res);
  }

  /** PUT /jobs/{id}/progress — overwrite the save; returns the stored state. */
  async saveProgress(
    jobId: string,
    save: { pieces: PiecePlacementDto[]; elapsed: number },
  ): Promise<ProgressStateDto> {
    const res = await fetch(this.url(`/jobs/${jobId}/progress`), {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(save),
    });
    return this.json<ProgressStateDto>(res);
  }

  /** DELETE /jobs/{id}/progress — clear the save (204, no body). */
  async clearProgress(jobId: string): Promise<void> {
    const res = await fetch(this.url(`/jobs/${jobId}/progress`), { method: "DELETE" });
    if (!res.ok && res.status !== 204) {
      throw new ApiError(res.status, `clearProgress failed: ${res.statusText}`);
    }
    await res.body?.cancel();
  }

  /**
   * POST /jobs/{id}/export — create one artifact (FR-020–022).
   * `format` must fit the kind: master png/jpg, cutlines svg/pdf, print pdf, pieces zip.
   */
  async createExport(jobId: string, req: ExportRequestDto): Promise<ExportDto> {
    const res = await fetch(this.url(`/jobs/${jobId}/export`), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
    return this.json<ExportDto>(res);
  }

  /** GET /jobs/{id}/export/{exportId} — the artifact download URL (no fetch: use directly). */
  exportUrl(jobId: string, exportId: string): string {
    return this.url(`/jobs/${jobId}/export/${exportId}`);
  }

  /** DELETE /jobs/{id}/export/{exportId} — remove one artifact (204, FR-024). */
  async deleteExport(jobId: string, exportId: string): Promise<void> {
    const res = await fetch(this.url(`/jobs/${jobId}/export/${exportId}`), { method: "DELETE" });
    if (!res.ok && res.status !== 204) {
      throw new ApiError(res.status, `deleteExport failed: ${res.statusText}`);
    }
    await res.body?.cancel();
  }
}
