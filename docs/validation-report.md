# Validation Report — Quickstart Scenarios 1–5

**Task** T065 (Polish) | **Source guide** [quickstart.md](../specs/001-image-to-puzzle-generator/quickstart.md)

This records what was **actually executed** against the running `/v1` surface, with the
real observed numbers. Per Constitution II (truthful labelling) any criterion that could
not run in this environment is recorded as **NOT RUN** with the reason — never as a pass.

## Environment

| Item | Value |
| --- | --- |
| Harness | FastAPI in-process `TestClient` with the MVP in-process queue (no external Redis/uvicorn) |
| Python | 3.11 |
| Device | CPU only — no CUDA/GPU, no SR model weights installed |
| Upscale path exercised | Guaranteed classical fallback → `produced_by = "lanczos"` (the AI multi-pass branch was **not** run) |
| Inputs | Deterministic structured images generated in-process (the 60-image benchmark set under `tests/data/` is not present in this checkout) |
| Date | 2026-10-15 |

The driver exercised the full A–H pipeline through upload → job → poll → master → puzzle
→ regenerate → export → delete, exactly as the quickstart curl sequence describes.

## Scenario 1 — Golden path: photo → playable 500-piece puzzle (US1)

| Acceptance criterion | Result | Observed |
| --- | --- | --- |
| Job reaches `done` | ✅ PASS | `status=done` |
| Master is the exact 4K frame | ✅ PASS | `3840 × 2160` |
| `piece_count` within ±2% of 500 | ✅ PASS | `510` (tolerance 0.02) |
| Exactly four corner pieces | ✅ PASS | `corners=4` |
| Payload is playable (grid + shared neighbour edges) | ✅ PASS | interior edges present, `rows>1` |

## Scenario 2 — Tiny input, quality-first upscale + fallback (US2)

| Acceptance criterion | Result | Observed |
| --- | --- | --- |
| Tiny input returns an honest warning | ✅ PASS | *"This image is small; the result will be reconstructed detail, not recovered detail."* |
| Job completes with **no AI engine** (fallback) | ✅ PASS | `status=done`, master `3840 × 2160` |
| Fallback is truthfully labelled | ✅ PASS | `master.produced_by = "lanczos"` |
| Benchmark beats bicubic on LPIPS + no-reference metric | ⛔ NOT RUN | Needs the 60-image set + GPU SR models; governed by [ab_review.md](ab_review.md) and `backend/bench/run.py` |

## Scenario 3 — Determinism + tier reuse (US3)

| Acceptance criterion | Result | Observed |
| --- | --- | --- |
| Same (seed, tier) → byte-identical payload | ✅ PASS | two independent jobs, identical geometry JSON |
| `/regenerate` reuses the cached master (no re-upscale) | ✅ PASS | `reused_master=true`, same `job_id` |
| Regenerated 10k tier within ±2% | ✅ PASS | `piece_count=9975` |
| Full raster reassembly = master, zero gaps/overlaps, 4 corners | ✅ PASS | covered by the `pytest -m reassembly` CI merge gate (Constitution I) |

## Scenario 4 — 10,000-piece performance (US4)

| Acceptance criterion | Result | Observed |
| --- | --- | --- |
| 10k geometry reassembles within tolerance | ✅ PASS | `piece_count=9975`; `pytest -m reassembly` includes the 10k pure-geometry case |
| **≥30 FPS with LOD + culling** on mid-range hardware | ⛔ NOT RUN | Requires a real browser session (PixiJS/WebGL player) on a GPU profile; not measurable headless here |
| Joined groups move as one; save/resume restores positions/groups/timer | ⛔ NOT RUN | Browser-side interaction; the save/resume state contract is unit/integration tested in `backend` |

## Scenario 5 — Export & privacy (US5)

| Acceptance criterion | Result | Observed |
| --- | --- | --- |
| Export master (PNG) produced | ✅ PASS | `201` |
| Cut-lines SVG + print PDF (60×40 cm @ 300 dpi) + pieces ZIP | ✅ PASS | all `201` |
| Pieces ZIP count == tier `piece_count` (FR-36) | ✅ PASS | `9975` PNGs in the archive (fetched via `GET …/export/{id}`) |
| EXIF/GPS absent from the stored master | ✅ PASS | uploaded a JPEG carrying an EXIF `Make` tag; `exif_entries=0` in the master |
| `DELETE /v1/uploads/{id}` removes user data | ✅ PASS | `204`; a subsequent job on that upload `404`s |
| Cut lines align with the image at 100% | ✅ PASS (by construction) | SVG/PDF/print/pieces all derive from the single shared `backend/export/geometry.py` (Constitution I mirror invariant) |

## Automated quality gates (re-run for this report)

| Gate | Command | Result |
| --- | --- | --- |
| Unit + integration suite | `pytest -m "not slow"` | ✅ **250 passed**, 1 deselected |
| Reassembly merge gate | `pytest -m reassembly` | ✅ **3 passed** |
| Static analysis | `ruff check backend` | ✅ All checks passed |
| Type check | `mypy backend` | ✅ no issues in 84 source files |

## Verdict

Server-side behaviour for **all five quickstart scenarios** is verified against the live
`/v1` surface on the CPU/fallback path, with real numbers recorded above. The only
deferred items are those that **genuinely require hardware or assets absent from this
environment** — the GPU/AI benchmark comparison (S2), the browser FPS/LOD check (S4), and
the human A/B protocol ([ab_review.md](ab_review.md)). These are flagged **NOT RUN**, not
passed, in keeping with Constitution II.
