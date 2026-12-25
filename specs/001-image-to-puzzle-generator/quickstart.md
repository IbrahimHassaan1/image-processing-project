# Quickstart & Validation Guide: Image-to-Puzzle Generator

**Phase 1** | **Plan**: [plan.md](plan.md) | **Spec**: [spec.md](spec.md)

Runnable validation scenarios that prove the feature works end to end and that each
constitution gate is enforced. Kept as a validation/run guide — implementation detail lives in
`tasks.md` and the implement phase.

## Prerequisites

- Python 3.11 environment with pinned deps (`pip install -r backend/requirements.txt`).
- A GPU for AI modes (a CPU-only run exercises the classical fallback path).
- Redis for the job queue (or in-process queue for a local MVP run).
- Model weights placed under `models/` with licence notes; run the licence check first.
- The 60-image benchmark test set under `tests/data/` (portrait/landscape, faces, tiny <300 px,
  huge >8K, noisy, compressed, illustration, screenshot, text).

## Setup

```bash
# install + pin dependencies (T0.1)
pip install -r backend/requirements.txt && pip freeze > backend/requirements.lock
# start queue worker + api (development)
redis-server &
celery -A backend.jobs.worker worker --loglevel=info &
uvicorn backend.api.app:app --reload &
```

## Scenario 1 — Golden path: photo → playable 500-piece puzzle (US-1, FR-001–017)

```bash
curl -F "file=@tests/data/landscape_photo.jpg" http://localhost:8000/v1/uploads   # -> upload_id
curl -X POST http://localhost:8000/v1/jobs -H 'content-type: application/json' \
  -d '{"upload_id":"<id>","fit_option":"crop-fill","mode":"balanced","tier":500,"cut_style":"classic","seed":42}'
curl http://localhost:8000/v1/jobs/<job_id>          # poll until status=done
curl -O http://localhost:8000/v1/jobs/<job_id>/master
curl http://localhost:8000/v1/jobs/<job_id>/puzzle     # verify piece_count within ±2% of 500
```

**Expected**: master is exactly 3840×2160 (or 2160×3840); `piece_count` ∈ [490, 510]; the client
loads the puzzle and a piece snaps to its correct neighbour. (SC-001, SC-003)

## Scenario 2 — Tiny input, quality-first upscale + fallback (US-2, FR-005/008/009/011)

```bash
curl -F "file=@tests/data/tiny_200px.png" http://localhost:8000/v1/uploads   # -> warnings (tiny input)
# Balanced mode on GPU, then repeat with the model disabled to force fallback
```

**Expected**: a tiny-input warning is returned; the master is produced and offered side-by-side
with the original; with AI unavailable the job still completes and `master.produced_by = lanczos`.
Benchmark run confirms LPIPS + no-reference score beats bicubic on the test set. (SC-002, SC-004)

## Scenario 3 — Determinism + tier reuse (US-3, FR-014/015/016)

```bash
# generate seed=42 tier=1000 twice, then regenerate tier=10000 reusing the same master
```

**Expected**: two same-seed generations are byte-identical; full reassembly reproduces the master
with zero gaps/overlaps and exactly 4 corner pieces; the `/regenerate` call returns the same
`master` reference (no re-upscale). (SC-003, Constitution I/III)

## Scenario 4 — 10,000-piece performance (US-4, FR-018)

Open the player with a 10,000-piece puzzle on a mid-range profile and pan/zoom/drag.

**Expected**: ≥30 FPS with LOD + culling active; joined groups move as one; save/resume restores
positions, groups, and timer. (SC-006, Constitution IV)

## Scenario 5 — Export & privacy (US-5, FR-020–024)

```bash
curl -X POST http://localhost:8000/v1/jobs/<job_id>/export -d '{"kind":"svg"}'
curl -X POST http://localhost:8000/v1/jobs/<job_id>/export -d '{"kind":"pdf","physical_size":"60x40cm","dpi":300}'
curl -X DELETE http://localhost:8000/v1/uploads/<id>       # removes original + derivatives
```

**Expected**: master PNG/JPG matches master dimensions; cut lines align with the image; print PDF
honours chosen size; EXIF/GPS metadata are absent from stored/exported files; deletion removes all
user data. (SC-008, Constitution V)

## Automated quality gates (run in CI)

```bash
pytest backend/tests/unit backend/tests/integration          # geometry, ingestion, jobs
pytest -k reassembly                                         # all pieces reassemble to master
python -m backend.bench.run --set tests/data --metrics psnr,ssim,lpips,niqe   # beats bicubic?
```

**Pass criteria**: piece count within ±2% on all tiers; zero-gap reassembly; benchmark beats
bicubic on LPIPS + a no-reference metric; performance budgets met on target profiles.

## Related artifacts

- Endpoints: [contracts/api.md](contracts/api.md)
- Puzzle payload: [contracts/puzzle-schema.md](contracts/puzzle-schema.md)
- Entities/validation: [data-model.md](data-model.md)
- Decisions/rationale: [research.md](research.md)
