"""4K master export (T027) — FR-020.

Writes the master image to disk at its exact dimensions as either lossless PNG or a
high-quality JPG. No resizing or re-cropping happens here — the export MUST match the
master frame the puzzle was cut from (the export test in US5 asserts identical dimensions).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

PNG = "png"
JPG = "jpg"

_FORMAT = {PNG: "PNG", JPG: "JPEG"}


def export_master(
    master: Image.Image | str | Path,
    dest: str | Path,
    *,
    fmt: str = PNG,
    jpeg_quality: int = 95,
) -> Path:
    """Export ``master`` (a PIL image or a path to one) to ``dest``; returns the written path."""
    if fmt not in _FORMAT:
        raise ValueError(f"unsupported master export format: {fmt!r} (use 'png' or 'jpg')")

    image = Image.open(master) if isinstance(master, str | Path) else master
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    save_kwargs: dict[str, object] = {}
    if fmt == JPG:
        image = image.convert("RGB")
        save_kwargs["quality"] = jpeg_quality
    image.save(dest_path, format=_FORMAT[fmt], **save_kwargs)
    return dest_path
