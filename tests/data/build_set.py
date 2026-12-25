"""Scaffold/validator for the 60-image benchmark test set (T005).

Creates the per-bucket directory layout described by manifest.json and, with
--check, reports whether each bucket has the required number of image files. It
intentionally performs NO automatic downloading of third-party datasets: sourcing
is a manual, licence-checked step (see README.md). Standard library only.

Usage:
    python tests/data/build_set.py --manifest tests/data/manifest.json \
        --into tests/data/images [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic"}


def load_manifest(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def scaffold(into: Path, buckets: list[dict]) -> None:
    into.mkdir(parents=True, exist_ok=True)
    for bucket in buckets:
        (into / bucket["id"]).mkdir(parents=True, exist_ok=True)
    print(f"Scaffolded {len(buckets)} bucket folders under {into}")


def check(into: Path, buckets: list[dict]) -> int:
    total_expected = 0
    problems = []
    for bucket in buckets:
        folder = into / bucket["id"]
        found = sum(1 for p in folder.glob("*") if p.suffix.lower() in IMAGE_EXTS) if folder.exists() else 0
        expected = int(bucket["count"])
        total_expected += expected
        status = "OK" if found >= expected else "MISSING"
        print(f"  [{status}] {bucket['id']:18s} {found}/{expected}")
        if found < expected:
            problems.append(bucket["id"])
    print(f"Total required images: {total_expected}")
    if problems:
        print(f"Add licence-cleared images to: {', '.join(problems)}")
        return 1
    print("Test set complete.")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--into", required=True, type=Path)
    parser.add_argument("--check", action="store_true", help="validate bucket counts")
    args = parser.parse_args(argv)

    manifest = load_manifest(args.manifest)
    buckets = manifest["buckets"]
    if args.check:
        return check(args.into, buckets)
    scaffold(args.into, buckets)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
