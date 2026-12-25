# Image-to-Puzzle Generator

Turn any image — however small or low quality — into a sharp 4K master and a playable
and/or printable 500 / 1,000 / 10,000-piece jigsaw puzzle.

This repository is scaffolded by [GitHub Spec Kit](https://github.com/github/spec-kit)
following the spec-driven workflow.

## Artifacts

- Feature spec, plan, research, data model, contracts, quickstart, and tasks live under
  [`specs/001-image-to-puzzle-generator/`](specs/001-image-to-puzzle-generator/).
- Project principles: [`.specify/memory/constitution.md`](.specify/memory/constitution.md).

## Layout (Phase 1 skeleton)

```text
backend/            Python processing service (FastAPI + queue workers)
  api/              HTTP endpoints (uploads, jobs, master, puzzle, regenerate, export)
  ingest/           decode, normalise, analyse, classify
  fit/              crop-to-fill, padding, smart/subject crop, extend
  upscale/          model loader, multi-pass, tiled inference, modes, fallback, face pass
  puzzle/           grid selection, seeded edges, styles, border, slicing, intelligence
  export/           master image, cut-line SVG/PDF, print PDF, piece zip
  jobs/             job model, queue worker, cache, tile pyramid, retention, progress
  config.py         environment configuration
  tests/            unit + integration + benchmark-gated tests
client/             MVP interactive client (web React + PixiJS by default; see decision D1)
models/           model weights + licence review (binaries not committed)
infra/              GPU worker, Redis, storage configuration
tests/data/         shared 60-image benchmark test set (manifest + licence notes)
```

## Status

- **Phase 1 (Setup)**: scaffold, dependency pins, lint/type-check config, CI, env config,
  benchmark manifest, and model-licence review record.
- Later phases are defined in `specs/001-image-to-puzzle-generator/tasks.md`.

## Quickstart (for developers)

See [`specs/001-image-to-puzzle-generator/quickstart.md`](specs/001-image-to-puzzle-generator/quickstart.md)
for setup commands and the five end-to-end validation scenarios.
