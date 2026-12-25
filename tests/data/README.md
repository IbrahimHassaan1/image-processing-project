# Benchmark Test Set (T005)

A **60-image** evaluation set used to enforce the two hardest constitution gates:

- **Constitution II (quality-first upscale)** — the AI master must beat bicubic/Lanczos on
  LPIPS + a no-reference metric (NIQE/MUSIQ/CLIP-IQA) and win a blind human A/B.
- **Constitution I (geometry)** — grid selection must stay within ±2% across ≥20 aspect ratios.

Composition, sizing rules, and the reference protocol are defined in
[`manifest.json`](./manifest.json). Buckets deliberately cover portrait/landscape, faces,
text, illustration, screenshots, tiny (<300 px), huge (>8K), noisy, and heavily-compressed
inputs so ingestion warnings and multi-pass/fallback logic are exercised.

## Licensing & storage policy

Most academic SR datasets (DIV2K, Flickr2K, RealSR, Set14, Urban100, …) are **research-use
and/or non-redistributable**. To keep this repo shippable:

- **Only this README and `manifest.json` are committed.**
- Actual image bytes are fetched into `tests/data/images/`, which is **gitignored**
  (see the root `.gitignore`).
- For a fully shippable set, prefer **owned or CC0** captures that match each bucket's
  constraints. Record the provenance of every file you add.

## Building the set

`build_set.py` lays out the expected directory structure and validates that the collected
files satisfy each bucket's constraints (count, orientation, resolution class). It does
**not** download third-party images automatically — sourcing stays a manual, licence-checked
step.

```bash
python tests/data/build_set.py --manifest tests/data/manifest.json --into tests/data/images
```

The benchmark harness and metric computations arrive with task **T028** (US2); the reassembly
and aspect-ratio geometry tests arrive with **T016/T037** (US1/US3).

## Reproducibility (Constitution III)

Keep filenames stable — the result cache and hashes key off `(image, crop, mode)`, so renaming
set files changes cache keys and benchmark history.
