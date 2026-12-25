# Product Requirements Document: Image-to-Puzzle Generator

**Version:** 1.0 (Draft) | **Owner:** Ibrahim | **Date:** October 15, 2026 | **Source:** BRD v1.0 (Image-to-Puzzle Generator)

## 1. Product Overview

**Vision:** turn any image, however small or low quality, into a sharp 4K puzzle that can be played on screen or printed.

**How it works:** the user uploads an image, the system analyses it, crops or extends it to the 4K frame, upscales it with AI super-resolution, then cuts it into a **500, 1,000, or 10,000** piece jigsaw. The result can be played in the built-in player or exported.

**Differentiator:** other puzzle tools reject or stretch low-resolution images. This product repairs and upscales first, so any image works.

### 1.1 Goals

- G1: every valid image produces a 4K master and a valid puzzle.
- G2: upscaled output is clearly better than plain resizing.
- G3: puzzle geometry is exact (no gaps, correct borders, count within ±2% of tier).
- G4: the player stays smooth even at 10,000 pieces.
- G5: the user needs no technical knowledge.

### 1.2 Non-Goals (v1)

Batch jobs, multiplayer, video puzzles, physical manufacturing, and output above 4K (kept as a v1.1 option for the 10,000 tier).

### 1.3 Assumptions carried from the BRD

- 500 / 1,000 / 10,000 are the three piece tiers.
- 4K means 3840×2160 (landscape) or 2160×3840 (portrait); square and odd ratios use the closest 4K-area frame.
- Super-resolution reconstructs plausible detail; it cannot recover detail that was never captured.

## 2. Users and Key Stories

| Persona | Need |
| --- | --- |
| Casual player | Turn a phone photo into a puzzle quickly |
| Gift maker | Print a family photo as a puzzle |
| Expert solver | A 10,000-piece puzzle from a favourite image |

| ID | Story | Priority |
| --- | --- | --- |
| US-1 | As a user, I upload any image and see it validated instantly | Must |
| US-2 | As a user, I see a warning if my image is too small and what to expect | Should |
| US-3 | As a user, I choose how the image fits the 4K frame (crop, pad, extend) | Must |
| US-4 | As a user, I compare original vs upscaled before continuing | Should |
| US-5 | As a user, I pick 500, 1,000, or 10,000 pieces and see a preview of the cut | Must |
| US-6 | As a user, I play the puzzle with drag, snap, zoom, and a reference image | Must |
| US-7 | As a user, I save and resume my progress | Should |
| US-8 | As a user, I export the 4K image, cut lines, pieces, or a print PDF | Must / Should |
| US-9 | As a user, I switch tiers without re-running the upscale | Must |

## 3. Release Plan

| Release | Contents |
| --- | --- |
| **MVP (R1)** | Upload, validation, aspect handling (crop and pad), 4K upscale with one default model, 3 tiers with classic cut, basic player, 4K PNG export |
| **v1.0 (R2)** | Quality tiers (fast / balanced / best), before/after compare, face-aware processing, straight-grid cut, save/resume, SVG/PDF cut template, print PDF, 10,000-piece performance mode |
| **v1.1 (R3)** | Smart extend (outpainting), piece-aware cuts, difficulty rating, optional higher-resolution master for 10,000 tier, piece PNG export |

## 4. Functional Requirements

Each requirement links to a BRD item. Acceptance criteria (AC) are testable.

### 4.1 Ingestion (BR-01 to BR-05)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-01 | Accept JPG, PNG, WebP, HEIC, BMP, TIFF up to a configurable file size (default 50 MB) | Each format uploads and decodes; oversize file shows a clear message |
| FR-02 | Verify the file by decoding, not by extension | A renamed non-image file is rejected |
| FR-03 | Apply EXIF orientation, then strip metadata | Rotated phone photos appear upright; GPS data is not stored |
| FR-04 | Convert to a working colour space (sRGB, 8-bit, 3 channels); flatten alpha onto a chosen background | CMYK, 16-bit, and PNG-alpha inputs all process |
| FR-05 | Warn when the shortest side is below 512 px or the needed scale exceeds 8× | Warning shows expected scale and quality note |

### 4.2 Fit to Frame (BR-12 to BR-14)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-06 | Pick orientation (landscape or portrait) automatically from the input, user can override | Default matches input |
| FR-07 | Crop-to-fill with a draggable, zoomable crop box locked to the frame ratio | Crop box cannot leave the image |
| FR-08 | Smart crop suggestion that keeps detected faces and main subjects inside the box | Suggested crop contains all detected faces in 95% of test images |
| FR-09 | Fit-with-padding using a solid colour or a blurred copy of the image | Padding appears on the short axis only |
| FR-10 | Smart extend (R3): fill the extra area with an inpainting model | Seam is not visible at 100% zoom in review set |

### 4.3 4K Upscaling (BR-06 to BR-11)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-11 | Crop first, then upscale, so compute is not spent on discarded pixels | Pipeline order verified in logs |
| FR-12 | Use the multi-pass rule in Section 7.2 and finish with Lanczos to the exact 4K size | Output is exactly 3840×2160 (or 2160×3840) |
| FR-13 | Inputs larger than 4K are downscaled with high-quality resampling, no AI used | No AI model is called when input is at least 4K after crop |
| FR-14 | Quality modes: Fast, Balanced, Best (Section 8) | Each mode selectable; time and quality differ as targeted |
| FR-15 | Tiled inference with overlap blending so any image fits in GPU memory | No seam artifacts in tile stress test; no out-of-memory on 6 GB GPU |
| FR-16 | Optional pre-clean: denoise and JPEG artifact removal when the analyser flags it | Flagged images show reduced blocking in before/after |
| FR-17 | Face enhancement toggle with a strength slider | Strength 0 returns the base upscale unchanged |
| FR-18 | Before/after slider with synced zoom | Works at 100% to 400% zoom |
| FR-19 | Fallback to Lanczos/bicubic if the model or GPU is unavailable | Job completes and labels itself as fallback |

### 4.4 Puzzle Engine (BR-15 to BR-21)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-20 | Choose the grid so pieces are close to square and total is within ±2% of 500, 1,000, or 10,000 | Verified on 20 aspect ratios |
| FR-21 | Generate interlocking edges with seeded randomness; same seed gives the same puzzle | Two runs with one seed are byte-identical |
| FR-22 | Straight-grid cut style | Pieces are exact rectangles |
| FR-23 | Border pieces are flat on the outside; 4 corner pieces exist | Counts match the grid |
| FR-24 | Neighbouring edges match exactly (tab on one side, blank on the other) | Zero gaps or overlaps in full-image reassembly test |
| FR-25 | Changing the tier reuses the 4K master | No upscale re-run after a tier change |
| FR-26 | R3: avoid cuts through detected faces where possible | Face area intersects fewer than 10% of edges vs random baseline |

### 4.5 Player (BR-22 to BR-24)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-27 | Drag, snap-to-fit, pinch/scroll zoom, pan, and reference preview | Snap triggers within a set tolerance of the correct neighbour |
| FR-28 | Group snapped pieces and move them as one | Groups merge correctly across many joins |
| FR-29 | Edge-only filter, tray/box, shuffle, and rotate (optional setting) | Filters toggle in one tap |
| FR-30 | Level-of-detail and culling: only visible pieces are fully drawn | 10,000 pieces hold at least 30 FPS on mid-range hardware |
| FR-31 | Save/resume (piece positions, groups, timer) | Resume restores exact state |
| FR-32 | Timer, progress bar, and completion screen | Completion triggers at 100% joined |

### 4.6 Export (BR-25 to BR-28)

| ID | Requirement | Acceptance Criteria |
| --- | --- | --- |
| FR-33 | Export the 4K master as PNG or high-quality JPG | File dimensions match the master |
| FR-34 | Export cut lines as SVG and PDF at a chosen physical size | Lines align with the image at 100% |
| FR-35 | Print PDF with image and cut guides, with bleed option | Prints at selected size and DPI |
| FR-36 | Export all pieces as transparent PNGs (R3), zipped | Piece count equals the tier count |

## 5. User Flow and Screens

1. **Upload:** drag and drop, file picker, or paste. Shows size and quality note.
2. **Fit to Frame:** choose crop, pad, or extend. Live frame overlay.
3. **Enhance:** choose quality mode. Progress bar with stage names (Analysing, Cleaning, Upscaling, Finishing). Before/after compare.
4. **Cut:** choose tier and cut style. Preview grid drawn over the image. Piece size shown.
5. **Play or Export:** open the player, or export files.

Global: back navigation keeps earlier choices; a failed step offers retry or fallback; all long steps run in the background with a visible progress state.

## 6. Pipeline Architecture

1. **Client** uploads the file and sends job settings.
2. **API service** validates, stores the file, creates a job, and returns a job ID.
3. **Worker queue** runs the stages below and reports progress.
4. **Stage A: Decode and normalise** (orientation, colour space, alpha).
5. **Stage B: Analyse** (resolution, blur, noise, JPEG blockiness, faces, content type).
6. **Stage C: Fit to frame** (crop, pad, or extend).
7. **Stage D: Clean** (optional denoise and artifact removal).
8. **Stage E: Upscale** (multi-pass, tiled) then Lanczos to exact 4K.
9. **Stage F: Face and detail pass** (optional).
10. **Stage G: Store the 4K master and tile pyramid** for fast viewing.
11. **Stage H: Puzzle geometry** (grid, edge curves, piece masks) from the master.
12. **Client** downloads the master and geometry, then renders the player or exports.

### 6.1 Recommended Stack

| Layer | Recommendation | Why |
| --- | --- | --- |
| Model runtime | Python, PyTorch (FP16), ONNX Runtime for the lightweight models | Most SR models ship PyTorch weights |
| API | FastAPI | Async, simple, typed |
| Jobs | Celery or RQ with Redis (or a simple in-process queue for MVP) | Long-running GPU tasks |
| Image I/O | Pillow, OpenCV, pyvips (libvips) | libvips handles very large images with low memory |
| Storage | Local disk for MVP; S3-compatible storage later | Simple first |
| Client A | Flutter (CustomPainter or Flame) | Good for a canvas-heavy app on mobile and desktop |
| Client B | Web with React and PixiJS (WebGL) | Strongest option for 10,000-piece rendering |
| Viewing large images | Tile pyramid (Deep Zoom) via libvips dzsave, shown with OpenSeadragon or custom tiles | Smooth zoom on a 4K image |

> **Decision needed:** choose one client for MVP (Flutter or web). The model and puzzle engine are the same either way.

### 6.2 Upscale Compute Rules

- Tile size 256 to 512 px with 16 to 32 px overlap and feathered blending.
- FP16 inference on GPU; automatic reduction of tile size on out-of-memory.
- Cache results by hash of (image, crop, mode) so a tier change or re-export is instant.
- Hard time limits per job and a CPU fallback path.

## 7. Upscale Logic

### 7.1 Scale Needed

After cropping, `scale = max(3840 / width, 2160 / height)` for landscape (swap for portrait).

### 7.2 Multi-Pass Rule

| Scale needed | Action |
| --- | --- |
| 1.0 or lower | Downscale with Lanczos or area resampling; no AI |
| Over 1.0 up to 4 | One 4× AI pass, then Lanczos down to the exact size |
| Over 4 up to 16 | Two 4× passes (or 2× then 4×), then Lanczos to size |
| Over 16 | Three passes at most, then Lanczos; show a strong quality warning |

Example: a 1000×750 photo needs about 3.84×, so one 4× pass then a 4% downscale. A 200×150 image needs about 19×, so two 4× passes plus a third small step, with a warning.

## 8. Model Strategy

The project mixes several model families. Each does a different job, so they are not interchangeable. The recommendations below are starting points and must be benchmarked on our own test set (Section 12).

### 8.1 Super-Resolution Families

| Family | Examples | Strengths | Weaknesses | Role in this product |
| --- | --- | --- | --- | --- |
| **CNN (plain)** | SRCNN, EDSR | Simple, fast, faithful, stable | Smooth, lacks fine texture | Fast mode baseline and teaching reference |
| **CNN + GAN** | ESRGAN, **Real-ESRGAN** (x4plus, compact variants, anime variant) | Sharp textures; trained with a degradation pipeline for real-world blur, noise, and JPEG | Can hallucinate or give plastic-looking skin | **Default model** for Balanced mode |
| **Transformer** | **SwinIR**, Swin2SR, **HAT** | More faithful structure; HAT reports the best results across its real-world benchmarks | Heavier and slower than CNN | **Best mode** for quality on a GPU |
| **Diffusion** | SUPIR, StableSR, DiffBIR, Stable Diffusion upscaler | Most realistic restoration of very poor images | Very slow and memory heavy (one small test measured about 70 s vs about 10 s for Real-ESRGAN); can invent content | Optional **Ultra** mode, server GPU only, off by default |
| **Face restoration** | GFPGAN, CodeFormer | Repairs faces after upscaling | Can change identity if strength is high | Optional pass with a strength slider |

### 8.2 Recommended Mode Mapping

| Mode | Model | Target time (4K, GPU) | Use |
| --- | --- | --- | --- |
| Fast | Real-ESRGAN compact (small CNN) | Under 10 s | Previews, mobile, CPU fallback |
| Balanced (default) | Real-ESRGAN x4plus | Under 30 s | Most photos |
| Best | HAT or SwinIR (real-world weights) | Under 90 s | Quality focus |
| Ultra (later) | SUPIR or DiffBIR | Minutes | Severely damaged images |
| Illustration | Real-ESRGAN anime variant or waifu2x | Under 30 s | Drawings, anime, flat art |

A content classifier (Section 8.3) picks the starting mode: photo, illustration, or text-heavy.

### 8.3 Supporting Models (CNN and R-CNN families)

Super-resolution is only one part. Detection and segmentation models improve cropping, face handling, and puzzle cutting.

| Task | Model options | Use in product |
| --- | --- | --- |
| Content classification (photo, illustration, screenshot) | MobileNetV3 or EfficientNet CNN, or CLIP zero-shot | Choose SR model and warnings |
| Quality and degradation analysis | Laplacian variance (blur), NIQE, BRISQUE, MUSIQ, CLIP-IQA, small CNN for JPEG blockiness | Warning messages and auto-denoise decision |
| Face detection | RetinaFace, YuNet, or MTCNN | Smart crop, face-safe cuts, face pass |
| Object detection | **Faster R-CNN** or **Mask R-CNN** (Detectron2), or YOLO (faster) | Find main subjects for smart crop |
| Instance segmentation | **Mask R-CNN**, or **Segment Anything (SAM)** | Subject masks so cuts and crops avoid main subjects |
| Saliency | U²-Net | Cheap alternative to detection for smart crop |
| Denoise and JPEG repair | SCUNet, FBCNN, SwinIR (denoise/JPEG weights) | Optional pre-clean stage |
| Inpainting and outpainting | LaMa (fast), Stable Diffusion inpainting (high quality) | Smart extend for odd aspect ratios |

**R-CNN note:** the R-CNN family (R-CNN, Fast, Faster, Mask) is for detection and segmentation, not resolution increase. It belongs in the smart crop and piece-aware cutting features, not in the upscaler. For speed, YOLO or saliency models can replace it.

### 8.4 Puzzle Intelligence (v1.1)

- **Difficulty rating:** estimate from colour variance, edge density, repeated texture (sky, water), and piece size. A small regression on these features is enough; no deep model is needed at first.
- **Piece-aware cuts:** add a cost to edges that cross detected faces or subject masks.
- **Ambiguity check (optional):** compute edge-feature similarity between pieces with a small CNN embedding to find near-identical pieces (large flat areas) and warn that the puzzle will be hard.

### 8.5 Training and Fine-Tuning (Optional)

Start with pretrained weights. Fine-tuning is only worthwhile if benchmarks show a gap.

- Data: DIV2K and Flickr2K for clean pairs; RealSR and DRealSR for real-world pairs.
- Degradation: use the Real-ESRGAN style synthetic pipeline (blur, noise, resize, JPEG) to create low-resolution inputs resembling phone and web images.
- Losses: L1 + perceptual + GAN loss for GAN models; keep the GAN weight low to limit hallucination.
- Licence check: confirm every model licence before commercial use (some restore-model licences restrict commercial use).

## 9. Puzzle Engine Design

### 9.1 Grid Selection

For a master of W×H and target N: `cols = round(sqrt(N * W / H))`, `rows = round(N / cols)`. Then test nearby (cols, rows) pairs and pick the one minimising `|cols*rows - N| / N` plus the cell aspect-ratio error. Reject candidates beyond ±2%.

### 9.2 Edge Geometry

- Each interior edge is a smooth curve (cubic Bezier) with a tab or blank, shaped by random parameters (tab position, size, neck width, bulge).
- A seeded random generator makes the puzzle repeatable.
- Each edge is stored once; the neighbour uses the mirrored version, which guarantees a perfect fit.
- Output: SVG paths (export) and polygon or mask data (player).

### 9.3 Piece Rendering

- Cut each piece from the master with a padded bounding box and its mask.
- For 10,000 pieces, avoid thousands of separate textures: use a texture atlas or tile pyramid and render pieces as clipped regions of the master.
- Use level-of-detail: tiny low-resolution pieces when zoomed out, full detail only for pieces on screen.
- Group snapping with union-find so merged groups move as one object.
- Spatial hashing for fast snap checks against nearby pieces only.

### 9.4 Player Performance Targets

| Tier | Pieces | FPS target |
| --- | --- | --- |
| 500 | about 510 | 60 |
| 1,000 | about 1,008 | 60 |
| 10,000 | about 9,975 | 30 or more |

## 10. API Outline

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /v1/uploads | Upload an image; returns upload ID and analysis |
| POST | /v1/jobs | Create a job (upload ID, crop, mode, tier, style, seed) |
| GET | /v1/jobs/{id} | Status, stage, progress, warnings |
| GET | /v1/jobs/{id}/master | Download the 4K master |
| GET | /v1/jobs/{id}/puzzle | Geometry and metadata for the player |
| POST | /v1/jobs/{id}/regenerate | New tier or seed without re-upscaling |
| POST | /v1/jobs/{id}/export | Create an export (png, svg, pdf, pieces) |
| DELETE | /v1/uploads/{id} | Delete user data |

## 11. Non-Functional Requirements

| Area | Requirement |
| --- | --- |
| Performance | Targets in 8.2 and 9.4; puzzle generation under 10 s (500, 1,000) and under 60 s (10,000) |
| Quality | Beats bicubic on LPIPS and a no-reference metric on the benchmark set; no visible tile seams |
| Reliability | Jobs are retryable and resumable; one failed stage does not lose earlier results |
| Privacy | Images private by default and deleted after a retention period; metadata stripped |
| Security | Safe decoding, size and dimension limits (decompression-bomb guard), rate limiting |
| Compatibility | Modern desktop and mobile browsers, or Flutter targets chosen for MVP |
| Accessibility | Keyboard controls, high-contrast edges, adjustable snap tolerance |

## 12. Testing and Evaluation Plan

**Test set (build in sprint 1):** 60 images across portrait and landscape, faces, landscapes, text, illustration, screenshots, tiny (under 300 px), huge (over 8K), noisy, and heavily compressed images.

**Metrics:**

- With a reference (downscale a good image, upscale, compare): PSNR, SSIM, **LPIPS**.
- No reference: NIQE, MUSIQ, CLIP-IQA.
- Human check: blind A/B against bicubic and between modes. PSNR alone favours smooth results, so human review is required for GAN output.
- Puzzle: automated reassembly (all pieces placed gives an image identical to the master), piece-count accuracy, edge-match test.
- Player: FPS and memory on one low-end and one mid-range device.

## 13. Task Breakdown

Estimates are solo person-days and include basic testing. Total is about 95 days for R1 + R2, plus about 25 days for R3.

| ID | Epic / Task | Depends on | Days | Release |
| --- | --- | --- | --- | --- |
| **E0** | **Setup** |  |  |  |
| T0.1 | Repo, environment, CI, lint, dependency pinning |  | 2 | R1 |
| T0.2 | Build 60-image test set and benchmark harness (PSNR, SSIM, LPIPS, NIQE) | T0.1 | 4 | R1 |
| T0.3 | Model licence and weights review |  | 1 | R1 |
| **E1** | **Ingestion** |  |  |  |
| T1.1 | Upload endpoint, format detection, size limits | T0.1 | 2 | R1 |
| T1.2 | EXIF orientation, colour space, alpha handling, metadata strip | T1.1 | 2 | R1 |
| T1.3 | Image analyser (resolution, blur, noise, JPEG blockiness, content type) | T1.2 | 4 | R1 |
| **E2** | **Fit to Frame** |  |  |  |
| T2.1 | Crop-to-fill engine and crop UI | T1.2 | 3 | R1 |
| T2.2 | Padding (solid and blurred) | T2.1 | 2 | R1 |
| T2.3 | Face detection and smart crop suggestion | T2.1 | 4 | R2 |
| T2.4 | Subject detection (Mask R-CNN or SAM) for smart crop | T2.3 | 4 | R3 |
| T2.5 | Smart extend with inpainting (LaMa or SD) | T2.1 | 5 | R3 |
| **E3** | **Super-Resolution Pipeline** |  |  |  |
| T3.1 | Model loader abstraction (one interface for all models) | T0.3 | 3 | R1 |
| T3.2 | Real-ESRGAN integration (x4plus and compact) | T3.1 | 3 | R1 |
| T3.3 | Tiled inference with overlap blending and OOM fallback | T3.2 | 4 | R1 |
| T3.4 | Multi-pass logic and exact-4K Lanczos finish | T3.3 | 2 | R1 |
| T3.5 | Classical fallback path | T3.4 | 1 | R1 |
| T3.6 | HAT or SwinIR integration (Best mode) | T3.3 | 4 | R2 |
| T3.7 | Denoise and JPEG pre-clean stage | T1.3, T3.3 | 3 | R2 |
| T3.8 | Face enhancement pass (GFPGAN or CodeFormer) with strength slider | T2.3, T3.3 | 3 | R2 |
| T3.9 | Before/after comparison tool | T3.4 | 3 | R2 |
| T3.10 | Mode benchmark and default selection | T0.2, T3.6 | 3 | R2 |
| T3.11 | Ultra mode (SUPIR or DiffBIR), server only | T3.10 | 5 | R3 |
| **E4** | **Puzzle Engine** |  |  |  |
| T4.1 | Grid selection algorithm and tests |  | 2 | R1 |
| T4.2 | Seeded Bezier edge generator | T4.1 | 4 | R1 |
| T4.3 | Border and corner logic, straight-grid style | T4.2 | 2 | R1 |
| T4.4 | Piece masks and slicing from the master | T4.3 | 3 | R1 |
| T4.5 | Reassembly and edge-match automated tests | T4.4 | 2 | R1 |
| T4.6 | Face-aware cut costs | T2.3, T4.2 | 3 | R3 |
| T4.7 | Difficulty rating | T4.4 | 3 | R3 |
| **E5** | **Player** |  |  |  |
| T5.1 | Canvas or WebGL renderer, pan and zoom | T4.4 | 5 | R1 |
| T5.2 | Drag, snap, and group merging (union-find) | T5.1 | 5 | R1 |
| T5.3 | Reference preview, edge filter, tray | T5.2 | 3 | R1 |
| T5.4 | LOD, culling, atlas rendering for 10,000 pieces | T5.2 | 6 | R2 |
| T5.5 | Save and resume, timer, completion screen | T5.2 | 3 | R2 |
| **E6** | **Export** |  |  |  |
| T6.1 | 4K master PNG and JPG export | T3.4 | 1 | R1 |
| T6.2 | Cut-line SVG and PDF | T4.3 | 3 | R2 |
| T6.3 | Print PDF with bleed and DPI options | T6.2 | 3 | R2 |
| T6.4 | Piece PNG export (zipped) | T4.4 | 2 | R3 |
| **E7** | **Backend and Jobs** |  |  |  |
| T7.1 | Job model, queue, progress reporting | T1.1 | 4 | R1 |
| T7.2 | Result caching and tile pyramid generation | T7.1 | 3 | R2 |
| T7.3 | Data retention, deletion, rate limits | T7.1 | 2 | R2 |
| **E8** | **UI** |  |  |  |
| T8.1 | Five-step flow screens (upload, fit, enhance, cut, play/export) | T7.1 | 6 | R1 |
| T8.2 | Warnings, error states, empty and loading states | T8.1 | 3 | R2 |
| **E9** | **QA and Release** |  |  |  |
| T9.1 | Full benchmark run and human A/B review | T3.10 | 3 | R2 |
| T9.2 | Performance tests on target devices | T5.4 | 2 | R2 |
| T9.3 | Security review (decoding limits, uploads) | T7.3 | 2 | R2 |
| T9.4 | Packaging, deployment, documentation | all | 3 | R2 |

### Suggested Build Order

1. **Sprint 1:** E0, E1, T4.1 (grid math can start immediately and is testable alone).
2. **Sprint 2:** E3 core (T3.1 to T3.5) and E2 crop. This proves the 4K pipeline early, which is the riskiest part.
3. **Sprint 3:** E4 puzzle engine and E7 job system.
4. **Sprint 4:** E5 player and E8 UI. End of R1 (MVP).
5. **Sprints 5 to 6:** R2 quality modes, performance mode, export, QA.
6. **Later:** R3 items.

## 14. Sources and References

Verify licences and current versions before use.

### Super-Resolution Models

- Real-ESRGAN: https://github.com/xinntao/Real-ESRGAN (paper: arXiv 2107.10833)
- ESRGAN: arXiv 1809.00219
- SRCNN: arXiv 1501.00092 | EDSR: arXiv 1707.02921
- SwinIR: https://github.com/JingyunLiang/SwinIR (arXiv 2108.10257)
- Swin2SR: https://github.com/mv-lab/swin2sr (arXiv 2209.11345)
- HAT: https://github.com/XPixelGroup/HAT (arXiv 2309.05239)
- SUPIR: https://github.com/Fanghua-Yu/SUPIR (arXiv 2401.13627)
- StableSR: arXiv 2305.07015 | DiffBIR: arXiv 2308.15070
- GFPGAN: https://github.com/TencentARC/GFPGAN | CodeFormer: https://github.com/sczhou/CodeFormer

### Detection, Segmentation, Inpainting

- Faster R-CNN: arXiv 1506.01497 | Mask R-CNN: arXiv 1703.06870
- Detectron2: https://github.com/facebookresearch/detectron2
- Segment Anything: https://github.com/facebookresearch/segment-anything (arXiv 2304.02643)
- Ultralytics YOLO: https://github.com/ultralytics/ultralytics
- U²-Net: https://github.com/xuebinqin/U-2-Net
- LaMa inpainting: https://github.com/advimman/lama

### Datasets and Metrics

- DIV2K: https://data.vision.ee.ethz.ch/cvl/DIV2K/ | Flickr2K, RealSR, DRealSR (real-world pairs)
- Benchmark sets: Set5, Set14, BSD100, Urban100, Manga109
- LPIPS: https://github.com/richzhang/PerceptualSimilarity
- pyiqa (NIQE, MUSIQ, CLIP-IQA and more): https://github.com/chaofengc/IQA-PyTorch

### Comparison Studies Worth Reading

- HAT paper (arXiv 2309.05239): real-world SR comparison against Real-ESRGAN, BSRGAN, SwinIR.
- SPIE 2024, A comparative study of deep learning models for image super-resolution (SwinIR, EDSR, Swin2SR, Real-ESRGAN).
- Soni et al., 2024, comparison of SRCNN, SwinIR, and Real-ESRGAN across scales and domains.
- Sage Continuum project note comparing Real-ESRGAN and SUPIR on quality versus run time.

### Engineering Tools

- libvips (large image processing, Deep Zoom export), OpenCV, Pillow
- ONNX Runtime; Real-ESRGAN ncnn-vulkan for on-device inference
- chaiNNer and Upscayl for quick manual model comparison
- Jigsaw edge generation reference: https://github.com/Draradech/jigsaw
- Rendering: PixiJS (web) or Flame (Flutter); OpenSeadragon for deep-zoom viewing

## 15. Risks

| ID | Risk | Impact | Mitigation |
| --- | --- | --- | --- |
| R1 | GAN models hallucinate faces or text | High | Strength control, Best mode with a transformer, face slider, comparison view |
| R2 | Tiny inputs give poor results | High | Warnings, multi-pass cap, honest expectation text |
| R3 | 10,000 pieces at 4K are only about 29 px each | Medium | Optional larger master (R3), print warning |
| R4 | Player is slow at 10,000 pieces | High | Atlas rendering, LOD, culling, early performance prototype in Sprint 4 |
| R5 | GPU cost and latency | Medium | Fast and Balanced as defaults, caching, queue |
| R6 | Model licences restrict commercial use | Medium | Licence review in T0.3 |
| R7 | Tile seams or colour shifts | Medium | Overlap blending and a dedicated seam test |

## 16. Open Decisions

- D1: Client for MVP: Flutter or web (PixiJS)?
- D2: Upscaling on a server GPU, on-device, or both?
- D3: Is print export a core feature or a later add-on?
- D4: Is there a higher-resolution master for the 10,000 tier?
- D5: Free use only, or accounts and saved libraries later?
- D6: Confirm the interpretation that 10000:1000:500 means the three piece tiers.
