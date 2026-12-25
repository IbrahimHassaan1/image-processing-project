# Contract: Job API

**Phase 1 contract** | **Plan**: [../plan.md](../plan.md) | PRD §10

REST interface the client uses to drive the pipeline. Paths are versioned under `/v1`.
This is an interface contract for planning; concrete field schemas live with implementation.

## Endpoints

| Method | Path | Purpose | Key contract points |
| --- | --- | --- | --- |
| POST | `/v1/uploads` | Upload an image | Multipart; returns `upload_id`, detected format, dimensions, orientation applied, `quality_report`, `warnings`. Rejects non-decoding files (4xx). (FR-001–005) |
| DELETE | `/v1/uploads/{id}` | Delete user data | Removes original + derivatives (FR-024) |
| POST | `/v1/jobs` | Create a job | Body: `upload_id`, `fit_option`, `mode`, `face_strength`, `tier`, `cut_style` (`classic`/`double-knob`/`inward-curve`/`tab-slot`/`straight-grid`), `seed`, `require_approval`. Returns `job_id`. With `require_approval: true` the run stops after the 4K master (stage G) in `awaiting_approval`. (FR-006–016) |
| GET | `/v1/jobs/{id}` | Status | Returns `status` (`queued`/`running`/`awaiting_approval`/`done`/`failed`), `stage`, `progress %`, `warnings`. Stages A–H named (FR-023) |
| GET | `/v1/jobs/{id}/master` | Download 4K master | Exact-frame image; `produced_by` header notes AI vs fallback; available once `awaiting_approval` (FR-006/008) |
| GET | `/v1/jobs/{id}/puzzle` | Puzzle geometry + metadata | See [puzzle-schema.md](./puzzle-schema.md) (FR-012–015) |
| POST | `/v1/jobs/{id}/confirm` | Approve the master & cut | Body (all optional): `tier`, `cut_style`, `seed`. Only valid in `awaiting_approval` (else `409`); reuses the stored master and runs ONLY the GEOMETRY stage. Returns `job_id`, `status`, `reused_master: true` |
| POST | `/v1/jobs/{id}/regenerate` | New tier/seed/style | Reuses master; MUST NOT re-run upscale (FR-016) |
| GET | `/v1/jobs/{id}/progress` | Saved play state | Returns `pieces[]` (position/group/rotation/solved) + `elapsed`; empty baseline when unsaved (FR-019) |
| PUT | `/v1/jobs/{id}/progress` | Save play state | Overwrites the save; `422 bad_progress` on malformed payloads (FR-019) |
| DELETE | `/v1/jobs/{id}/progress` | Clear save | 204; also conceptually part of data deletion (FR-024) |
| POST | `/v1/jobs/{id}/export` | Create an export | Body: `kind` (`master`/`cutlines`/`print`/`pieces`); `format` must fit the kind — master: png/jpg, cutlines: svg/pdf, print: pdf, pieces: zip (`422 bad_kind`/`bad_format`); optional `physical_size`+`physical_unit` (cutlines), `dpi`/`bleed_in` (print), `jpeg_quality` (master). Returns `export_id`, `artifact_ref` (private path under the job sandbox) and `expires_at` (FR-020–022, FR-024) |
| GET | `/v1/jobs/{id}/export/{export_id}` | Download artifact | Streams the stored file with its media type; `404` unknown export or removed artifact |
| DELETE | `/v1/jobs/{id}/export/{export_id}` | Remove one artifact | 204; immediate deletion right (FR-024); bulk removal rides the job dir retention sweep |

## Invariants (must hold for every response)

- `job.status` transitions only `queued → running → done|failed`; `failed → running` on retry
  without requiring a new upload (FR-023); `done → queued` ONLY via `/regenerate` requeue
  that drops the GEOMETRY stage (US3). The master-approval gate adds `running →
  awaiting_approval` (after stage G) and `awaiting_approval → queued` on `/confirm`, which
  then resumes at the GEOMETRY cut without re-running the upscale.
- `puzzle.piece_count` is within ±2% of the requested `tier` (FR-012).
- The same `(job settings, seed)` returns identical puzzle geometry (FR-015).
- A tier change via `/regenerate` returns the same `master` reference (no re-upscale) (FR-016).
- Export artifacts are written under `<storage_root>/jobs/<job_id>/exports/` — private to
  the job and removed with it at retention expiry (FR-024); every export response carries
  `expires_at`.
- Cut lines in SVG/PDF/print exports are generated from the same shared edge geometry as
  the puzzle payload, so template lines align with the master image at 100% (FR-021).

## Error model

- `4xx` for undecodable/oversize/unsupported uploads with a friendly message code (FR-002).
- `422` with a `warnings[]` payload for tiny/low-quality inputs that still proceed (FR-005).
- Job-level `failed` carries the failed `stage` so the client can offer retry (FR-023).

## Async model

Long-running work is queue-backed: `POST /v1/jobs` returns immediately with `job_id`; the client
polls `GET /v1/jobs/{id}` (or a later event stream) for stage progress. Concurrent jobs must not
block each other (Constitution IV / scalability).
