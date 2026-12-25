"""Unit tests for image normalisation (T009) — Constitution V, FR-003/004."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from backend.ingest.normalise import (
    apply_orientation,
    normalise,
    orientation_of,
    strip_metadata,
)


def _jpeg_with_orientation(size: tuple[int, int] = (20, 10), orientation: int = 6) -> bytes:
    img = Image.new("RGB", size, "red")
    exif = Image.Exif()
    exif[274] = orientation  # 274 == Orientation tag
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    buf.seek(0)
    return buf.getvalue()


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def test_orientation_of_defaults_to_normal() -> None:
    img = Image.new("RGB", (4, 4))
    assert orientation_of(img) == 1


def test_orientation_of_reads_exif_tag() -> None:
    assert orientation_of(_open(_jpeg_with_orientation(orientation=6))) == 6


def test_orientation_of_rejects_invalid_value() -> None:
    img = Image.new("RGB", (4, 4))
    exif = Image.Exif()
    exif[274] = 99  # not a valid 1..8 value
    img.info["exif"] = exif.tobytes()
    assert orientation_of(img) == 1


def test_apply_orientation_transposes_and_reports_value() -> None:
    img = _open(_jpeg_with_orientation(size=(20, 10), orientation=6))
    corrected, applied = apply_orientation(img)
    assert applied == 6
    # Orientation 6 rotates 90°, swapping the dimensions.
    assert corrected.size == (10, 20)


def test_normalise_returns_opaque_rgb_and_strips_info() -> None:
    img = Image.new("RGBA", (8, 8), (255, 0, 0, 128))
    out = normalise(img)
    assert out.mode == "RGB"
    assert out.size == (8, 8)
    assert out.info == {}  # no EXIF/metadata survives


def test_normalise_flattens_alpha_onto_background() -> None:
    # Fully transparent pixel over a white background must resolve to white.
    img = Image.new("RGBA", (2, 2), (0, 0, 0, 0))
    out = normalise(img, background=255)
    assert out.getpixel((0, 0)) == (255, 255, 255)


def test_normalise_rejects_non_rgb_target() -> None:
    with pytest.raises(ValueError):
        normalise(Image.new("RGB", (2, 2)), target_mode="L")


def test_strip_metadata_removes_orientation_exif() -> None:
    cleaned = strip_metadata(_jpeg_with_orientation())
    reopened = _open(cleaned)
    assert reopened.getexif().get(274, 1) != 6
    assert orientation_of(reopened) == 1
