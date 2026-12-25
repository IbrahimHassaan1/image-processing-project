# Business Requirements Document: Image-to-Puzzle Generator

**Version:** 1.0 (Draft) | **Author:** Ibrahim | **Date:** October 15, 2026 | **Status:** For review

## 1. Executive Summary

The Image-to-Puzzle Generator takes any user-supplied image, of any size or resolution, upscales it to 4K quality, and converts it into a playable and/or printable jigsaw puzzle. Users choose from three piece-count tiers: **500**, **1,000**, and **10,000** pieces.

The core value is that a low-resolution phone photo, an old scan, or a small web image can become a sharp, high-quality puzzle, something existing puzzle tools cannot do well because they simply stretch or reject small images.

> **Assumption A1:** The "10000:1000:500" limitation is interpreted as the three supported piece-count tiers. See Section 12 (Open Questions) to confirm.

## 2. Business Problem and Opportunity

- Most puzzle makers reject or degrade images below a minimum resolution, so users cannot turn personal photos into good puzzles.
- Custom printed puzzles require high-resolution input; typical user photos are not high enough in quality.
- AI super-resolution is now mature enough to bridge this gap automatically.
- Opportunity: a single pipeline that covers *any input image → 4K → puzzle* removes every technical barrier for the user.

## 3. Business Objectives

| ID | Objective | Measure |
| --- | --- | --- |
| BO-1 | Accept any image and always produce a 4K master image | 100% of valid inputs produce a 4K output |
| BO-2 | Produce visibly better quality than plain resizing | Higher perceptual-quality score than bicubic in benchmark tests |
| BO-3 | Generate valid puzzles at 500, 1,000, and 10,000 pieces | Piece count within ±2% of the chosen tier |
| BO-4 | Deliver results quickly enough for interactive use | See Section 9 performance targets |
| BO-5 | Support both digital play and print-ready export | Both output modes available at launch |

## 4. Scope

### 4.1 In Scope

- Image upload (single image) in common formats: JPG, PNG, WebP, HEIC, BMP, TIFF.
- Automatic analysis of the input (size, aspect ratio, quality, noise, compression artifacts).
- AI-based upscaling to 4K (3840×2160 landscape, 2160×3840 portrait, or the nearest equivalent for other ratios).
- Aspect-ratio handling options: crop-to-fill, fit with padding, or smart extend.
- Puzzle generation at 500, 1,000, and 10,000 pieces.
- Piece-cut styles: classic interlocking, and straight grid.
- Digital interactive puzzle player (drag, snap, rotate, preview, timer).
- Export: 4K master image, puzzle cut-lines overlay (SVG/PDF), individual piece set (PNG with transparency), and print-ready PDF.
- Progress feedback, preview, and the ability to change the tier without re-upscaling.

### 4.2 Out of Scope (v1)

- Batch processing of many images at once.
- Physical manufacturing and shipping of puzzles.
- Multiplayer or social features.
- Video or animated puzzles.
- Output above 4K (for example 8K), noted as a future option.

## 5. Stakeholders and Users

| Stakeholder | Interest |
| --- | --- |
| Casual users | Turn personal photos into puzzles to play on screen |
| Gift and hobby users | Print a puzzle from a family photo |
| Puzzle enthusiasts | Very high piece counts (10,000) with good detail |
| Product owner (Ibrahim) | Polished, complete product with a reusable image pipeline |
| Future print partners | Reliable print-ready output |

## 6. Piece Tier Specification

Based on a 3840×2160 master (16:9). Grids and piece sizes are approximate and adjust to the actual aspect ratio.

| Tier | Approx. grid | Actual pieces | Approx. piece size at 4K | Intended use |
| --- | --- | --- | --- | --- |
| Small | 30 × 17 | 510 | \~128 px | Quick play, mobile, kids |
| Medium | 42 × 24 | 1,008 | \~91 px | Standard puzzle experience |
| Large | 133 × 75 | 9,975 | \~29 px | Expert, large-screen or print |

**Rule:** the grid generator must pick the row and column count whose product is closest to the target tier while keeping pieces as close to square as possible for the image's aspect ratio.

> **Note:** at 10,000 pieces a 4K master gives each piece only about 29 px per side. This is fine on screen but thin for large-format printing. See Risk R3 and Open Question Q3.

## 7. Business Requirements

### 7.1 Image Input

| ID | Requirement | Priority |
| --- | --- | --- |
| BR-01 | The system shall accept an image of any pixel dimension, from tiny thumbnails to very large photos | Must |
| BR-02 | The system shall support JPG, PNG, WebP, HEIC, BMP, and TIFF | Must |
| BR-03 | The system shall reject corrupt or unsupported files with a clear, friendly message | Must |
| BR-04 | The system shall respect EXIF orientation so images are never rotated incorrectly | Must |
| BR-05 | The system shall warn the user when the input is extremely small or low quality and explain what to expect | Should |

### 7.2 4K Upscaling

| ID | Requirement | Priority |
| --- | --- | --- |
| BR-06 | The system shall always output a 4K master image regardless of the input size | Must |
| BR-07 | Upscaling shall use an AI super-resolution method with a classical (Lanczos/bicubic) fallback | Must |
| BR-08 | The system shall downscale large inputs with high-quality resampling when they exceed 4K | Must |
| BR-09 | The system shall reduce noise and compression artifacts before or during upscaling | Should |
| BR-10 | The system shall let the user compare the original with the upscaled result before continuing | Should |
| BR-11 | The system shall avoid visible hallucinated detail such as altered faces or text; a strength control shall be offered | Should |

### 7.3 Aspect-Ratio Handling

| ID | Requirement | Priority |
| --- | --- | --- |
| BR-12 | The system shall offer crop-to-fill with an adjustable crop area | Must |
| BR-13 | The system shall offer fit-with-padding using a solid color or blurred background | Should |
| BR-14 | The system shall offer smart extend (AI outpainting) to fill extra area | Could |

### 7.4 Puzzle Generation

| ID | Requirement | Priority |
| --- | --- | --- |
| BR-15 | The system shall generate puzzles at 500, 1,000, and 10,000 pieces | Must |
| BR-16 | The piece count shall be within ±2% of the chosen tier | Must |
| BR-17 | Every piece shall interlock correctly with all neighbours, with no gaps or overlaps | Must |
| BR-18 | The system shall support classic interlocking and straight-grid cut styles | Must |
| BR-19 | Cut shapes shall vary across pieces to feel natural, using a seed so the same puzzle can be reproduced | Should |
| BR-20 | Edge and corner pieces shall be correctly flat on the outer border | Must |
| BR-21 | The user shall be able to change the tier and regenerate without repeating the upscale step | Must |

### 7.5 Play and Output

| ID | Requirement | Priority |
| --- | --- | --- |
| BR-22 | The system shall provide a digital player with drag, snap-to-fit, zoom, and a reference preview | Must |
| BR-23 | The player shall remain smooth at 10,000 pieces using virtualization or level-of-detail rendering | Must |
| BR-24 | The system shall save and resume puzzle progress | Should |
| BR-25 | The system shall export the 4K master image as PNG or high-quality JPG | Must |
| BR-26 | The system shall export a cut-line template as SVG and PDF | Should |
| BR-27 | The system shall export a print-ready PDF at a user-chosen physical size | Should |
| BR-28 | The system shall export individual piece images with transparent backgrounds | Could |

## 8. High-Level Process Flow

1. User uploads an image.
2. System validates the file and reads its dimensions and orientation.
3. System analyses quality and recommends settings.
4. User picks an aspect-ratio option and previews the crop.
5. System upscales or downscales to the 4K master.
6. User compares the original and the 4K result, then approves it.
7. User selects the piece tier (500, 1,000, or 10,000) and cut style.
8. System generates the puzzle geometry and slices the master.
9. User plays digitally or exports files.

## 9. Non-Functional Requirements

| Category | Requirement |
| --- | --- |
| Performance | 4K upscale of a typical input in under 30 seconds with GPU, under 3 minutes on CPU fallback |
| Performance | Puzzle generation under 10 seconds at 500 and 1,000 pieces, and under 60 seconds at 10,000 pieces |
| Performance | Player holds 60 FPS at 500 and 1,000 pieces, and at least 30 FPS at 10,000 pieces on mid-range hardware |
| Quality | Upscaled output shall score measurably better than bicubic on agreed perceptual metrics |
| Reliability | Failed jobs shall be recoverable without the user re-uploading |
| Scalability | Processing shall be queue-based so concurrent users do not block each other |
| Privacy | Uploaded images shall be private to the user and deleted after a defined retention period |
| Security | File validation, size limits, and safe decoding to prevent malicious uploads |
| Usability | The flow shall be completable in a few clear steps with no technical knowledge |
| Compatibility | Works on modern desktop browsers and mobile devices |
| Accessibility | Keyboard support and high-contrast options in the player |

## 10. Assumptions and Constraints

- **A1:** 500 / 1,000 / 10,000 are the supported piece tiers.
- **A2:** 4K means 3840×2160 (or 2160×3840 in portrait).
- **A3:** Upscaling cannot create real detail that was never captured; results are plausible reconstruction, not recovery.
- **A4:** GPU access is available for acceptable AI upscaling speed, with a CPU fallback.
- **A5:** Memory limits on mobile devices may require tiled processing and rendering.

## 11. Success Metrics

- 100% of valid images produce a 4K master and a valid puzzle.
- Piece-count accuracy within ±2% in all tiers.
- At least 80% of test users rate upscaled quality as clearly better than simple resizing.
- Interactive player meets the frame-rate targets in Section 9.
- Task completion rate above 90% for first-time users.

## 12. Risks and Open Questions

### Risks

| ID | Risk | Impact | Mitigation |
| --- | --- | --- | --- |
| R1 | Very small inputs (for example 100 px) give poor or artificial-looking upscales | High | Quality warning, strength control, and side-by-side comparison |
| R2 | AI upscaling alters faces or text | High | Conservative default strength, user control, and a classical fallback |
| R3 | 10,000 pieces at 4K yields tiny pieces, about 29 px, that look soft when printed large | Medium | Offer an optional higher-resolution master for the 10,000 tier |
| R4 | Rendering 10,000 pieces slows the player | High | Virtualized rendering, canvas or WebGL, and level-of-detail |
| R5 | Heavy compute cost for upscaling | Medium | Queue, caching, and a CPU fallback |
| R6 | Copyright concerns with user-uploaded images | Medium | Terms of use and private-by-default storage |

### Open Questions

- **Q1:** Is "10000:1000:500" the three piece tiers, or something else, such as an input size limit or an aspect ratio?
- **Q2:** Is the product mainly digital play, print-on-demand, or both?
- **Q3:** Should the 10,000 tier use a master larger than 4K?
- **Q4:** Which platform comes first: web, Flutter mobile app, or desktop?
- **Q5:** Should upscaling run on-device or on a server?
- **Q6:** Are accounts, saved libraries, or monetization planned?

## 13. Dependencies

- An AI super-resolution model (for example Real-ESRGAN or a similar open model) and its licence.
- GPU compute, or a CPU fallback.
- A rendering layer for the interactive puzzle (Canvas or WebGL).
- Image codec libraries for HEIC, TIFF, and WebP.

## 14. Proposed Milestones

| Phase | Deliverable |
| --- | --- |
| 1 | Upload, validation, and 4K upscale pipeline with before/after comparison |
| 2 | Aspect-ratio handling and the geometry engine for 500 / 1,000 / 10,000 pieces |
| 3 | Digital puzzle player with save and resume |
| 4 | Export: master image, cut-lines, piece images, and print PDF |
| 5 | Performance tuning, testing, and release |

## 15. Glossary

- **4K:** 3840×2160 pixels.
- **Super-resolution:** Reconstructing a larger, sharper image from a smaller one.
- **Master image:** The upscaled 4K image from which the puzzle is cut.
- **Tier:** A selectable piece count (500, 1,000, or 10,000).
- **Cut style:** The shape of the piece edges, interlocking or straight grid.
