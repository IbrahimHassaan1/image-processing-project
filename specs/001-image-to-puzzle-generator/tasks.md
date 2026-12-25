# Tasks: Image-to-Puzzle Generator

**Input**: Design documents from `/specs/001-image-to-puzzle-generator/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ (api.md, puzzle-schema.md), quickstart.md

**Tests**: INCLUDED — the constitution mandates test-first with a benchmark harness and automated
puzzle reassembly/edge-match tests as merge gates. Write tests so they fail before implementation.

**Organization**: Tasks grouped by user story (US1–US5 from spec.md) so each story is independently
implementable and testable. Paths follow the plan structure (`backend/`, `client/`, `models/`, `infra/`).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallelizable (different files, no incomplete dependency)
- **[Story]**: US1..US5 (user-story phases only)
- Every task names an exact file path

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Repo, tooling, and the cross-cutting quality harness

- [X] T001 Create monorepo skeleton (`backend/`, `client/`, `models/`, `infra/`, `tests/`) per plan.md source layout
- [X] T002 [P] Pin Python deps and lockfile in backend/requirements.txt + backend/requirements.lock (PyTorch FP16, ONNX Runtime, FastAPI, Celery/RQ, Pillow, OpenCV, pyvips, pyiqa, lpips)
- [X] T003 [P] Configure lint/format/type-check (ruff + mypy) and CI workflow in .github/workflows/ci.yml running unit+integration+benchmark
- [X] T004 [P] Set up environment config management in backend/config.py (file-size limit default 50 MB, dimension caps, retention days, tile sizes, mode map from research.md R3/R4/R5)
- [X] T005 Build 60-image benchmark test set manifest + download/licence notes in tests/data/README.md (portrait/landscape, faces, tiny <300px, huge >8K, noisy, compressed, illustration, screenshot, text)
- [X] T006 [P] Model licence & weights review record for every chosen model in models/LICENSES.md (blocks any commercial-use-restricted model without sign-off — Constitution Constraints)

**Checkpoint**: Tooling + harness scaffolding exist; CI is red until features land.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core services every user story needs

**⚠️ CRITICAL**: No user story work begins until this phase is complete.

- [X] T007 Implement Upload + Job entities and state machine (`queued→running→done|failed`, `failed→running` retry) in backend/jobs/models.py per data-model.md
- [X] T008 [P] Implement safe decode/ingest: format-by-decode not extension, size + dimension limits (decompression-bomb guard), friendly reject in backend/ingest/decode.py (FR-001/002)
- [X] T009 [P] Apply EXIF orientation, strip all metadata incl. GPS, normalise to sRGB/8-bit/3-channel, flatten alpha in backend/ingest/normalise.py (FR-003/004)
- [X] T010 Implement queue-backed job runner with staged progress reporting (stages A–H) in backend/jobs/worker.py (FR-023; concurrent jobs must not block — Constitution IV)
- [X] T011 Implement model-loader abstraction (single interface for all SR models) in backend/upscale/loader.py (T3.1; enables mode map R3)
- [X] T012 Implement result cache keyed by hash(image, crop, mode) in backend/jobs/cache.py (Constitution III; enables tier reuse)
- [X] T013 Implement FastAPI app + endpoints contract (uploads, jobs, status, master, puzzle, regenerate, export, delete) in backend/api/app.py matching contracts/api.md
- [X] T014 [P] Implement privacy/retention: private-by-default storage + scheduled deletion after retention in backend/jobs/retention.py (FR-024; SC-008)

**Checkpoint**: Upload→job→progress→store backbone works; user stories can proceed in parallel.

---

## Phase 3: User Story 1 — Photo to playable puzzle, end to end (Priority: P1) 🎯 MVP

**Goal**: One ordinary photo becomes a playable 500-piece puzzle through the five-step flow.

**Independent Test**: Provide one landscape photo, complete upload→fit→enhance→cut→play, and confirm a solvable ~500-piece puzzle appears and can be completed. (SC-001, SC-003)

### Tests for User Story 1 (write first, must fail)

- [X] T015 [P] [US1] Golden-path integration test in backend/tests/integration/test_us1_golden_path.py (upload→job→master exact 4K→puzzle piece_count ∈ [490,510])
- [X] T016 [P] [US1] Grid-selection unit tests over 20 aspect ratios asserting ±2% and near-square cells in backend/tests/unit/test_grid.py (FR-012)

### Implementation for User Story 1

- [X] T017 [US1] Image analyser (resolution, blur via Laplacian variance, noise, JPEG blockiness, needed-scale) in backend/ingest/analyse.py (FR-005 feeds warning threshold: shortest side <512 px or scale >8×)
- [X] T018 [US1] Crop-to-fill engine locked to frame ratio + fit-with-padding (solid/blurred) in backend/fit/crop.py and backend/fit/pad.py (FR-007)
- [X] T019 [US1] Single-mode (Balanced, Real-ESRGAN x4plus) upscale to exact 3840×2160/2160×3840 with Lanczos finish in backend/upscale/pipeline.py (FR-006/008)
- [X] T020 [US1] Grid selection algorithm `cols=round(sqrt(N·W/H))`, `rows=round(N/cols)`, nearby search minimizing |cols·rows−N|/N + cell-aspect error, reject >±2% in backend/puzzle/grid.py (research R6)
- [X] T021 [US1] Seeded cubic-Bézier interlocking edge generator (edge stored once, mirrored to neighbour) in backend/puzzle/edges.py (FR-013/014/015)
- [X] T022 [US1] Border flat-edge + four-corner logic in backend/puzzle/border.py (FR-014)
- [X] T023 [US1] Piece masks + slicing from master (padded bbox + atlas_region) in backend/puzzle/slice.py producing contracts/puzzle-schema.md payload (FR-014)
- [X] T024 [US1] Puzzle geometry endpoint wiring `/v1/jobs/{id}/puzzle` in backend/api/puzzle.py returning schema (FR-012–015)
- [X] T025 [P] [US1] Client 5-step flow wizard (upload, fit, enhance, cut, play/export) in client/flow/ (US1/US5 entry; keeps earlier choices on back-nav)
- [X] T026 [US1] WebGL/Canvas player with drag, snap-to-fit (tolerance), pan/zoom, reference preview in client/player/renderer.ts (FR-017; SC-007)
- [X] T027 [US1] 4K master export as PNG / high-quality JPG matching master dimensions in backend/export/master.py (FR-020)

**Checkpoint**: US1 fully functional — a photo becomes a playable 500-piece puzzle and exports. **This is the MVP.**

---

## Phase 4: User Story 2 — Any quality input becomes a sharp master (Priority: P1)

**Goal**: Tiny/noisy/compressed images are warned, cleaned, upscaled better than resize, compared, with a guaranteed fallback.

**Independent Test**: Provide a ~200 px image; confirm warning, side-by-side compare, and that with AI disabled the job still completes as fallback; benchmark beats bicubic. (SC-002, SC-004)

### Tests for User Story 2 (write first, must fail)

- [X] T028 [P] [US2] Benchmark harness computing PSNR/SSIM/LPIPS/NIQE vs bicubic in backend/bench/run.py + CI gate "beats bicubic on LPIPS + a no-reference metric" (Constitution II)
- [X] T029 [P] [US2] Tile-seam + OOM stress test on 6 GB profile in backend/tests/integration/test_tiles_seam.py (FR-019; Risk R7)

### Implementation for User Story 2

- [X] T030 [US2] Multi-pass scaling rule (≤1.0 downscale-only/no-AI; (1,4] one 4×; (4,16] two passes; >16 three passes + strong warning) then Lanczos in backend/upscale/multipass.py (research R4; FR-006/008/009)
- [X] T031 [US2] Tiled inference 256–512 px, 16–32 px overlap, feathered blending, FP16, auto tile-size reduce on OOM in backend/upscale/tiles.py (research R5; FR-019)
- [X] T032 [P] [US2] Classical Lanczos/bicubic fallback path; job completes and labels `produced_by=lanczos` when model/GPU unavailable in backend/upscale/fallback.py (FR-019; Constitution II)
- [X] T033 [P] [US2] Fast and Best modes (Real-ESRGAN compact; HAT/SwinIR) selectable via mode map in backend/upscale/modes.py (research R3; FR-008)
- [X] T034 [US2] Optional pre-clean: denoise + JPEG artifact removal when analyser flags it in backend/upscale/preclean.py (FR-010)
- [X] T035 [US2] Content classifier (photo/illustration/screenshot) picking starting mode in backend/ingest/classify.py (research R3)
- [X] T036 [US2] Before/after comparison tool with synced zoom (100–400%) in client/flow/compare.ts + tile-pyramid serving via libvips dzsave in backend/jobs/tilepyramid.py (FR-011)

**Checkpoint**: US1 + US2 both work; low-quality inputs are repaired safely with fallback and proof of quality gain.

---

## Phase 5: User Story 3 — Tier & cut style selection, cheap regeneration (Priority: P2)

**Goal**: Choose tier/style/seed; 10,000 pieces within ±2%; switch tier without re-running upscale; deterministic.

**Independent Test**: Generate 10,000, then switch to 1,000 reusing master; confirm count near target, byte-identical same-seed output, gap-free reassembly. (SC-003; Constitution I/III)

### Tests for User Story 3 (write first, must fail)

- [X] T037 [P] [US3] Automated reassembly test: all pieces reassemble to a pixel-identical master, zero gaps/overlaps, exactly 4 corners in backend/tests/integration/test_reassembly.py (FR-014; Constitution I)
- [X] T038 [P] [US3] Determinism test: two runs with same seed byte-identical; straight-grid pieces are exact rectangles in backend/tests/integration/test_determinism.py (FR-013/015)

### Implementation for User Story 3

- [X] T039 [US3] Straight-grid cut style (exact rectangles, shared border/corner logic) in backend/puzzle/grid_style.py (FR-013)
- [X] T040 [US3] Edge-match validation: neighbour references the same edge mirrored (tab/blank pairing) in backend/puzzle/edges.py integration with T021 (FR-014)
- [X] T041 [US3] `/regenerate` (new tier/seed/style) reusing cached master, MUST NOT re-run upscale in backend/api/regenerate.py (FR-016; SC-003)
- [X] T042 [US3] Seed-driven variation across cut shapes exposed in cut-preview UI in client/flow/cut.ts (FR-015)

**Checkpoint**: Tier/style/seed control with instant regeneration and provably exact geometry.

---

## Phase 6: User Story 4 — Smooth play at the largest tier + save/resume (Priority: P2)

**Goal**: 10,000 pieces stay ≥30 FPS on mid-range hardware; joined groups move together; save/resume exact.

**Independent Test**: Open a 10,000-piece puzzle, play, close/reopen, confirm restored state and responsiveness. (SC-006; Constitution IV)

### Tests for User Story 4 (write first, must fail)

- [X] T043 [P] [US4] FPS/memory profiling on low-end + mid-range device profiles asserting 60/60/≥30 in client/tests/perf_10k.spec.ts (FR-018; PRD §9.4)

### Implementation for User Story 4

- [X] T044 [US4] Texture-atlas / tile-pyramid rendering of pieces as clipped master regions (avoid per-piece textures) in client/player/atlas.ts (research R7; FR-018)
- [X] T045 [US4] Level-of-detail + culling: only visible pieces drawn at full detail in client/player/lod.ts (FR-018)
- [X] T046 [US4] Union-find group merging so joined pieces move as one in client/player/groups.ts (FR-017)
- [X] T047 [US4] Spatial-hash snap checks against nearby pieces only in client/player/snap.ts (Constitution IV)
- [X] T048 [P] [US4] Save/resume of piece positions, groups, timer restoring exact state in backend/jobs/progress.py + client/player/saves.ts (FR-019; data-model ProgressState)
- [X] T049 [P] [US4] Edge-only filter, tray/box, shuffle, optional rotate in client/player/tools.ts (FR-017)
- [X] T050 [US4] Timer, progress bar, completion-at-100% screen in client/player/hud.ts (FR-019)
- [X] T051 [US4] Face enhancement pass (GFPGAN/CodeFormer) with strength slider where 0 returns base upscale unchanged in backend/upscale/face.py (FR-011; Constitution II)

**Checkpoint**: Largest tier is playable and persistent; identity-safe face pass available.

---

## Phase 7: User Story 5 — Export for play and print (Priority: P3)

**Goal**: Export master image, cut-line template (SVG/PDF), print-ready PDF at chosen size, optional piece PNGs.

**Independent Test**: From a completed setup export master + cut lines + print PDF; confirm dimensions/alignment and chosen physical size. (SC-008)

### Tests for User Story 5 (write first, must fail)

- [X] T052 [P] [US5] Export tests: master matches dimensions; SVG/PDF cut lines align to image at 100%; piece-zip count equals tier count in backend/tests/integration/test_exports.py (FR-020/021/022)

### Implementation for User Story 5

- [X] T053 [US5] Cut-line template export as SVG and PDF at chosen physical size in backend/export/cutlines.py (FR-021)
- [X] T054 [US5] Print-ready PDF with image + cut guides, bleed + DPI options in backend/export/print_pdf.py (FR-021)
- [X] T055 [P] [US5] Individual piece export as transparent PNGs, zipped, count == tier in backend/export/pieces.py (FR-022)
- [X] T056 [US5] Export endpoint wiring `/v1/jobs/{id}/export` returning artifact refs, private + retention-deleted in backend/api/export.py (FR-020–024)

**Checkpoint**: Full export surface for digital and print use.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Deferred intelligence, accessibility, security, and release gates

- [X] T057 [P] Face detection (RetinaFace/YuNet) + smart-crop suggestion keeping faces in frame (≥95% of test set) in backend/fit/facecrop.py (R9/R2; FR-007)
- [X] T058 [P] Subject detection (Mask R-CNN/SAM or U²-Net) feeding smart crop in backend/fit/subject.py (research R9)
- [X] T059 [P] Piece-aware cut costs avoiding detected faces/subjects in backend/puzzle/faceaware.py (research R9; FR-014)
- [X] T060 Difficulty rating from colour variance/edge density/texture in backend/puzzle/difficulty.py (PRD §8.4)
- [X] T061 [P] Smart extend / outpainting (LaMa; SD optional) for odd aspect ratios in backend/fit/extend.py (research R10; FR-007)
- [X] T062 [P] Accessibility: keyboard controls, high-contrast edges, adjustable snap tolerance in client/player/a11y.ts (PRD §11)
- [X] T063 Security review: decoding limits, upload validation, rate limiting in backend/api/security.py (PRD §11; Constitution V)
- [X] T064 [P] Human A/B review protocol vs bicubic and between modes in docs/ab_review.md (Constitution II / PRD §12)
- [X] T065 Run quickstart.md scenarios 1–5 end to end and record results in docs/validation-report.md
- [X] T066 Packaging/deployment for GPU worker + client, and user documentation in infra/ + docs/

**Checkpoint**: Product-grade polish, R2/R3 intelligence, and release validation complete.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (P1)**: none — start immediately.
- **Foundational (P2)**: depends on Setup; **blocks all user stories**.
- **User Stories (P3–P7)**: all depend on Foundational; then may proceed in parallel or by priority.
  - US1 (T017–T027) is the MVP spine and should land first.
  - US2 builds on US1's upscale step (T019) and adds multi-pass/tiles/fallback.
  - US3 builds on US1 geometry (T020–T023) and cache-driven reuse (T041).
  - US4 builds on US1 player (T026) and US3 puzzle payload (T024).
  - US5 builds on US1 master export (T027) and US3 geometry (T023).
- **Polish (P8)**: after desired stories complete.

### Within Each User Story

- Tests written first and MUST fail before implementation.
- Models → services → endpoints → integration.

### Parallel Opportunities

- All [P] tasks within a phase run in parallel (different files).
- After Foundational (T014), US1 and US2 geometry-independent slices can start in parallel by different developers.
- Export tasks (T053–T055) and player-perf tasks (T044–T047) are file-disjoint.

## Parallel Example: User Story 1

```bash
# Tests together (fail first):
Task: T015 tests/integration/test_us1_golden_path.py
Task: T016 tests/unit/test_grid.py
# Player + export wiring once geometry exists:
Task: T026 client/player/renderer.ts
Task: T027 backend/export/master.py
```

## Implementation Strategy

### MVP First (US1 only)

1. Setup (Phase 1) → 2. Foundational (Phase 2) → 3. US1 (Phase 3) →
4. **STOP & VALIDATE** T015/T016 + quickstart Scenario 1 → 5. Demo playable 500-piece puzzle.

### Incremental Delivery (maps to PRD releases)

- **R1 MVP** = Setup + Foundational + US1 (+ core US2 fallback) — playable + 4K export.
- **R2** = US2 quality modes + US3 regeneration + US4 performance/save + US5 SVG/PDF/print + benchmark/A-B gates.
- **R3** = Polish T057–T061 (smart extend, piece-aware cuts, difficulty, face/subject intelligence).

---

## Notes

- [P] = different files, no dependency; [USx] = story traceability.
- Constraint text is quoted from data-model/contracts so limits aren't left to implementation discretion.
- Constitution gates are enforced by T028 (beats bicubic), T037/T038 (geometry/determinism), T043 (FPS), T014/T056 (privacy).
- Commit after each task or logical group; stop at any checkpoint to validate a story independently.

**Total tasks**: 66 — Setup 6 · Foundational 8 · US1 13 · US2 9 · US3 6 · US4 9 · US5 5 · Polish 10.
