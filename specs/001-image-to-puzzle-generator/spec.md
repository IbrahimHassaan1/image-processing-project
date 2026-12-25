# Feature Specification: Image-to-Puzzle Generator

**Feature Branch**: `001-image-to-puzzle-generator`

**Created**: 2026-10-15

**Status**: Draft

**Input**: User description: "Image-to-Puzzle Generator: take any user image (any size/format), upscale to a 4K master with AI super-resolution, and generate a 500/1000/10000-piece jigsaw that is playable digitally and exportable for print. Full requirements are in BRD v1.0 and PRD v1.0 in this repo."

## Overview

Turn any image a user provides — however small, old, or low quality — into a sharp
high-resolution "master" picture and then into a complete jigsaw puzzle the user can
either play interactively or export for printing. The user picks a puzzle size tier
(about 500, 1,000, or 10,000 pieces). The distinguishing value is that low-quality
inputs are repaired and enlarged to a high-resolution master before being cut, so
personal photos that other puzzle tools reject or merely stretch become usable.

This specification describes **what** the product must do and **why** it matters to
users. It intentionally avoids **how** it is built.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Photo to playable puzzle, end to end (Priority: P1)

A casual user uploads a normal phone photo, sees it validated, chooses how it should
fit the puzzle frame, lets the system produce a sharper high-resolution version, picks
the 500-piece tier, and immediately starts playing the resulting jigsaw on screen with
drag, snap, zoom, and a reference preview.

**Why this priority**: This is the core promise of the product. If a single common
photo can become a playable puzzle, the product already delivers standalone value.

**Independent Test**: Provide one ordinary landscape photo, complete the five steps, and
confirm a solvable 500-piece puzzle appears and can be played to completion. Delivers a
fully playable puzzle on its own.

**Acceptance Scenarios**:

1. **Given** a valid JPG photo, **When** the user uploads it, **Then** the system confirms the image was accepted and shows its size and a quality note.
2. **Given** an accepted photo, **When** the user chooses a fit option and approves the enhanced result, **Then** a high-resolution master image is produced for cutting.
3. **Given** a master image, **When** the user selects the 500-piece tier, **Then** a preview of the cut appears over the image showing roughly 500 near-square pieces.
4. **Given** a generated puzzle, **When** the user plays it, **Then** pieces snap together when placed near a correct neighbour and the puzzle can be completed.

---

### User Story 2 - Any quality input becomes a sharp master (Priority: P1)

A user uploads a tiny, noisy, or heavily compressed image. The system warns the user
about what to expect, enlarges and cleans the image into a high-resolution master that
is visibly better than simply stretching it, and lets the user compare the original
against the result before continuing.

**Why this priority**: Repair-and-upscale-first is the differentiator; without it the
product behaves like every other puzzle maker.

**Independent Test**: Provide a very small (for example ~200 px) image, confirm a clear
expectation-setting warning appears, and confirm the produced master is shown side by
side with the original and looks sharper than a plain resize.

**Acceptance Scenarios**:

1. **Given** an image whose shortest side is very small or whose needed enlargement is large, **When** it is analysed, **Then** the user is warned and told what quality to expect.
2. **Given** an accepted image, **When** enhancement completes, **Then** the master is a high-resolution image and a before/after comparison is available.
3. **Given** a source image already larger than the master resolution, **When** the master is produced, **Then** it is reduced with high-quality resampling rather than artificially enlarged.
4. **Given** enhancement cannot run at full quality, **When** the job proceeds, **Then** it still completes using a basic high-quality resize and is labelled as the fallback result.

---

### User Story 3 - Choose tier and cut style, then regenerate cheaply (Priority: P2)

A puzzle enthusiast picks the 10,000-piece tier and a classic interlocking cut, previews
it, and later switches to 1,000 pieces without waiting for the enhancement step to run
again.

**Why this priority**: Tier and style choice with instant regeneration is central to
satisfaction and to handling the largest tier efficiently.

**Independent Test**: Generate a 10,000-piece puzzle, then switch to 1,000 pieces, and
confirm the change applies quickly without re-running the enhancement and the piece count
lands near the target.

**Acceptance Scenarios**:

1. **Given** a master image, **When** the user selects 10,000 pieces, **Then** the generated piece count is within 2% of 10,000 and the master is reused.
2. **Given** an existing puzzle, **When** the user changes the tier or the cut seed, **Then** a new puzzle is produced without repeating the enhancement step.
3. **Given** a classic interlocking cut, **When** the puzzle is produced, **Then** every interior edge has a matching tab/blank so pieces fit with no gaps or overlaps, and the outer border is flat with four corner pieces.
4. **Given** a straight-grid cut is chosen instead, **When** the puzzle is produced, **Then** pieces are exact rectangles that still reassemble to the master.

---

### User Story 4 - Smooth play at the largest tier (Priority: P2)

A user plays a 10,000-piece puzzle on an ordinary device and the experience stays usable
and responsive, and can save progress and resume later.

**Why this priority**: The 10,000 tier is a headline feature; if it stutters or progress
is lost, that tier fails.

**Independent Test**: Start a 10,000-piece puzzle, play for several minutes, close and
reopen, and confirm the earlier state is restored and interaction stays responsive.

**Acceptance Scenarios**:

1. **Given** a 10,000-piece puzzle, **When** the user pans, zooms, and drags pieces, **Then** the experience remains responsive on mid-range hardware.
2. **Given** an in-progress puzzle, **When** the user saves and later resumes, **Then** piece positions, joined groups, and the timer are restored exactly.
3. **Given** joined pieces, **When** the user moves one piece of a joined group, **Then** the whole connected group moves together as one.

---

### User Story 5 - Export for play and for print (Priority: P3)

A gift maker produces a puzzle from a family photo and exports the high-resolution master
image, a cut-line template, and a print-ready layout at a chosen physical size.

**Why this priority**: Print and export broaden the audience beyond digital play and are
explicit business goals, but they follow once a puzzle exists.

**Independent Test**: From a completed setup, export the master image and a cut-line
template, and confirm the exported files match the master dimensions and the cut lines
align with the image.

**Acceptance Scenarios**:

1. **Given** a master image, **When** the user exports the image, **Then** a downloaded file matches the master resolution.
2. **Given** a generated puzzle, **When** the user exports cut lines, **Then** the template lines align to the image.
3. **Given** a chosen physical print size, **When** the user exports a print layout, **Then** it is produced at that size.

---

### Edge Cases

- Corrupt, unreadable, or disguised non-image files (renamed with an image extension) must be rejected with a friendly message.
- Very large inputs (bigger than the master resolution) and extremely large dimensions must be handled without exhausting resources.
- Odd aspect ratios (square, panorama, portrait) must map to a sensible master frame via crop, padding, or extension.
- Images with rotated-orientation metadata must display in the correct orientation.
- Images with transparency, unusual colour profiles, or high bit depth must be normalised so processing succeeds.
- Enhancement that would alter faces or text must stay conservative and be controllable by the user.
- A long processing step that fails partway must be retryable without the user re-uploading.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST accept a single image of any pixel dimension in the common formats (JPG, PNG, WebP, HEIC, BMP, TIFF) up to a configurable size limit.
- **FR-002**: The system MUST validate an upload by confirming it decodes as an image, not by trusting its file extension, and MUST reject corrupt or non-image files with a clear message.
- **FR-003**: The system MUST honour the image's orientation metadata so images are never shown rotated incorrectly, and MUST remove embedded metadata (including location data) from stored/processed images.
- **FR-004**: The system MUST normalise supported colour profiles, bit depths, and transparency into a consistent working form so downstream steps succeed.
- **FR-005**: The system MUST warn the user, and explain what to expect, when the input is extremely small or would need heavy enlargement.
- **FR-006**: The system MUST always produce a high-resolution master image (3840×2160 landscape, 2160×3840 portrait, or the closest equivalent frame for other ratios) regardless of input size.
- **FR-007**: The system MUST let the user fit the image to the master frame by cropping to fill (with an adjustable area), fitting with padding, or extending the image.
- **FR-008**: The system MUST enhance small/low-quality inputs into the master using an AI-based method that is measurably better than plain resizing, with a high-quality classical resize as a guaranteed fallback.
- **FR-009**: The system MUST reduce an input that is already larger than the master using high-quality resampling rather than enlarging it.
- **FR-010**: The system SHOULD reduce visible noise and compression artifacts during or before enhancement.
- **FR-011**: The system MUST let the user compare the original against the enhanced master before continuing, and MUST offer a control to limit invented detail (especially faces and text).
- **FR-012**: The system MUST generate puzzles at the 500, 1,000, and 10,000 tiers, with the actual piece count within 2% of the chosen tier and pieces kept as close to square as the image ratio allows.
- **FR-013**: The system MUST support a classic interlocking cut and a straight-grid cut.
- **FR-014**: Every interior edge MUST match its neighbour exactly (a tab on one side, a blank on the other), and the outer border MUST be flat with exactly four corner pieces, so pieces reassemble with no gaps or overlaps.
- **FR-015**: Cut shapes MUST vary naturally across pieces, and the same puzzle MUST be reproducible from a chosen seed.
- **FR-016**: The user MUST be able to change the tier or seed and regenerate without repeating the enhancement step.
- **FR-017**: The system MUST provide a digital player with drag, snap-to-fit, zoom, pan, a reference preview, and joined pieces that move as groups.
- **FR-018**: The player MUST remain responsive at the 10,000-piece tier on mid-range devices.
- **FR-019**: The system SHOULD save and resume puzzle progress (positions, groups, timer).
- **FR-020**: The system MUST export the high-resolution master image (PNG or high-quality JPG).
- **FR-021**: The system SHOULD export a cut-line template and a print-ready layout at a user-chosen physical size.
- **FR-022**: The system COULD export the individual pieces as separate transparent images.
- **FR-023**: Every long-running processing step MUST report visible progress, MUST be retryable on failure, and MUST not force the user to re-upload.
- **FR-024**: Uploaded images MUST be private to the user and deleted after a defined retention period.

### Key Entities

- **Upload**: A single user-provided image plus its validation result, dimensions, orientation, quality note, and metadata-stripped working copy.
- **Master Image**: The high-resolution image produced from the upload after fit-to-frame and enhancement; the source from which the puzzle is cut and which is exported.
- **Job**: A processing request bundling an upload, chosen fit option, enhancement settings, tier, cut style, and seed, with staged progress and a resulting master and puzzle.
- **Puzzle**: A master cut into a set of pieces at a chosen tier and style, defined by grid layout, edge geometry, and per-piece shape, reproducible from its seed.
- **Piece**: A single cut element with its shape, position, solved/joined state, and membership in a joined group.
- **Progress State**: Saved play state (piece positions, joined groups, elapsed time) enabling resume.
- **Export**: A produced deliverable — master image, cut-line template, print layout, or piece set — with its format and physical size where relevant.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of valid input images produce a master image and a complete, valid puzzle.
- **SC-002**: In blind human review, at least 80% of test users rate the enhanced master as clearly better than a plain resize.
- **SC-003**: Generated puzzles land within 2% of the requested piece count in all three tiers, and a full reassembly reproduces the master with no gaps or overlaps.
- **SC-004**: Producing the master takes under 30 seconds in the normal case and under 3 minutes in the reduced-capability fallback case.
- **SC-005**: Generating a puzzle takes under 10 seconds for the 500 and 1,000 tiers and under 60 seconds for the 10,000 tier.
- **SC-006**: Playing stays smooth — 60 frames-per-second target for 500 and 1,000, and at least 30 frames-per-second for 10,000 on mid-range hardware.
- **SC-007**: At least 90% of first-time users complete the upload-to-puzzle flow on their first attempt without technical help.
- **SC-008**: 100% of stored or exported images have orientation applied and metadata removed, and none remain after the retention period.

## Assumptions

- The three tiers are 500, 1,000, and 10,000 pieces, and "4K" means 3840×2160 (or 2160×3840 portrait); other ratios map to the nearest 4K-area frame (carried from BRD/PRD).
- Both digital play and print export are in scope for the product; print layout and per-piece export are lower-priority follow-ons.
- Enhancement reconstructs plausible detail and cannot recover detail that was never captured; the product sets expectations accordingly.
- MVP builds one primary client surface; a web-based interactive surface is the default assumption for delivery order unless the product owner selects mobile/desktop first (an open decision tracked in the plan).
- A reduced-capability path (classical high-quality resize) exists whenever AI enhancement or full hardware capability is unavailable, so jobs always complete.
- The 10,000-piece tier at 4K produces small pieces (~29 px each); an optional higher-resolution master for that tier is a future consideration, not required for the baseline.
- Batch processing, multiplayer, video/animated puzzles, physical manufacturing, and output above 4K are out of scope for this feature.
