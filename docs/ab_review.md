# Human A/B Review Protocol — Upscale Quality

**Task** T064 (Polish) | **Governed by** Constitution II (quality-first, truthful
labelling) | **Derived from** PRD §12 (Testing & Evaluation Plan)

Automatic metrics are necessary but **not sufficient**. PSNR/SSIM reward smooth,
over-blurred reconstructions and penalise the sharp-but-hallucinated detail that
GAN/SR models produce, so a mode cannot be declared "better than bicubic" on numbers
alone. This protocol is the human gate that authorises quality claims.

---

## 1. Why this exists (Constitution II)

> Quality-first upscale with a guaranteed fallback and **TRUTHFUL labelling** — never
> claim a pass that did not run.

A model mode (`fast` / `balanced` / `best`) may only be advertised as beating the
classical baseline when it passes **both**:

1. the objective benchmark (LPIPS + a no-reference metric: NIQE/MUSIQ/CLIP-IQA), run by
   `python -m backend.bench.run` on the 60-image set; **and**
2. this blind human A/B against the bicubic baseline, with statistically significant
   preference.

If either fails, the mode stays available but its marketing/README claim must not state
superiority, and the honest `produced_by` label is retained.

## 2. Test set

The same 60-image benchmark set as the objective harness (PRD §12): portrait and
landscape; faces, landscapes, text, illustration, screenshots; tiny (<300 px), huge
(>8K), noisy, and heavily compressed. Every image is rendered to the exact 4K master so
raters compare like-for-like frames.

## 3. Stimuli and comparisons

Two comparison families, both fully blinded:

| Family | Purpose | Pairs |
| --- | --- | --- |
| **vs baseline** | Does a mode beat classical resampling? | bicubic vs fast, bicubic vs balanced, bicubic vs best |
| **between modes** | Which mode to default to, per content? | fast vs balanced, balanced vs best |

Each stimulus is a **side-by-side** pair of 4K master crops (a full-view thumbnail plus
two 512 px detail crops: one face/text region, one texture region), A/B labels
randomised and counterbalanced so each source image appears as A and as B equally often.

## 4. Protocol

1. **Raters**: ≥15 naive raters (not on the project) + 2 expert raters. Raters are
   unaware of which engine produced which panel.
2. **Task**: 2AFC — "Which panel looks better as a printed puzzle?" with an explicit
   *About the same* option to avoid forced false preference.
3. **Coverage**: every image × every pair is rated by ≥5 distinct raters.
4. **Session**: ≤30 min, self-paced; monitor calibration noted; no zoom beyond the
   provided detail crops (keeps the viewing condition comparable across raters).
5. **Recording**: raw responses appended to `docs/ab_reviews/<release>-ratings.csv`
   with columns `rater_id, image_id, category, pair, choice (A|B|same), presentation_seed, ts`.

## 5. Analysis and decision rule

* **Win rate** = (mode wins − baseline wins) / decided (non-tie) responses, per pair and
  per content category.
* **Preference score** via Bradley–Terry / Thurstone (Case V) scaling on the pairwise
  outcomes; report the mode's score with a 95% bootstrap CI over raters.
* **Inter-rater agreement**: Krippendorff's α (or Fleiss κ for the categorical view); an
  α < 0.4 on a category means that category's verdict is unreliable and must be re-run.

**A mode passes the human gate for a category when** its win rate vs bicubic is > 0
and its preference-score CI excludes the bicubic score (i.e. the advantage is not
explainable by chance). Report per-category, not just the pooled average, so a mode that
wins on faces but loses on text is labelled accordingly.

## 6. Outputs and linkage

* A one-page verdict per release: for each (mode, category) → pass / fail / inconclusive
  against bicubic, plus the between-mode ranking.
* Feeds the quality claims in `docs/USER_GUIDE.md` and the Fast/Balanced/Best default in
  `backend/config.py` (`PUZZLE_DEFAULT_MODE`).
* Findings are summarised in `docs/validation-report.md` under the "Quality gates" section.
  **Numbers are transcribed from the actual runs — an unrun comparison is recorded as
  "not yet run", never as a pass** (Constitution II).

## 7. Cadence and ownership

Re-run before each release train (R1 → R2 → R3) whenever an SR model, mode plan, or the
final resample changes. Owner: the quality/eval lead; a reviewer independent of the model
choice signs off the verdict so the person who added a model is not the sole judge of it.
