# Infrastructure & Deployment

Deployment topology for the queue-backed pipeline. Packaging for the API, GPU worker and
client shipped in the Polish phase (T066); see `specs/001-image-to-puzzle-generator/tasks.md`.

## Components

- **API** — FastAPI service (`backend/api`) handling uploads, jobs, status, downloads.
- **GPU workers** — Celery/RQ workers (`backend/jobs`) running the heavy stages A–H.
  Need CUDA + FP16; auto-reduce tile size on OOM (research R5).
- **Redis** — broker/backend for the job queue and progress (`PUZZLE_REDIS_URL`).
- **Storage** — local disk for MVP (`PUZZLE_STORAGE_ROOT`); S3-compatible later. Holds
  originals, masters, tile pyramids, and exports (private-by-default, retention-deleted).

## Environment variables (see `backend/config.py`)

| Var | Default | Meaning |
| --- | --- | --- |
| PUZZLE_MAX_FILE_BYTES | 52428800 (50 MB) | Upload size limit |
| PUZZLE_MAX_IMAGE_DIMENSION | 20000 | Decoded dimension guard |
| PUZZLE_TILE_SIZE / PUZZLE_TILE_OVERLAP | 512 / 32 | Tiled inference |
| PUZZLE_FP16 | 1 | FP16 GPU inference |
| PUZZLE_DEFAULT_MODE | balanced | Fast/Balanced/Best |
| PUZZLE_MAX_UPSCALE_S_GPU / _CPU | 30 / 180 | Per-job time limits |
| PUZZLE_RETENTION_DAYS | 30 | Private data retention |
| PUZZLE_STORAGE_ROOT / PUZZLE_MODELS_DIR | ./.storage / ./models | Paths |
| PUZZLE_REDIS_URL | redis://localhost:6379/0 | Queue broker |

## Containerised deployment (T066)

Images build from the **repository root** (the client/worker need sibling context):

```bash
# CPU single-process MVP: redis + api (in-process queue) + static client
# add `--profile gpu` to also start the CUDA worker tier
docker compose -f infra/docker-compose.yml up --build
```

| Artifact | Purpose |
| --- | --- |
| `Dockerfile.api` | FastAPI under uvicorn (CPU torch; in-process queue) — port 8000 |
| `Dockerfile.worker` | Celery GPU worker (CUDA torch, FP16) — opt-in `gpu` profile |
| `Dockerfile.client` | Multi-stage Vite build served by nginx, `/v1` proxied to `api` |
| `nginx.conf` | SPA fallback + single-origin API proxy (no client CORS) |
| `docker-compose.yml` | redis + api + client (+ gpu worker) with shared storage volume |

**GPU runtime**: the worker image installs the CUDA build of torch; run it under the
NVIDIA Container Toolkit (the compose `gpu` profile reserves all GPUs). Adjust the
`cuXXX` index URL in `Dockerfile.worker` to match the host driver.

**Scaling caveat (honest)**: job/upload state currently lives in-process
(`backend/api/app.py` → `Services`). The `api` container therefore runs its own workers
end-to-end. The distributed `worker` container is the packaged GPU tier but only picks up
work enqueued by `api` once the Redis-backed job store replaces the in-memory `JobStore` —
the documented follow-up for multi-host scale-out.

> Model weight provenance and licences are tracked in `models/LICENSES.md` — never commit
> weight binaries. Weights are mounted read-only at `/app/models`, never baked into an image.
