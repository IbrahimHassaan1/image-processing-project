"""Unit tests for safe decode / ingestion validation (T008) — Constitution V, FR-001/002."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from backend.config import IngestConfig
from backend.ingest.decode import IngestError, decode_validate, friendly_reject


def _png_bytes(size: tuple[int, int] = (16, 8)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, format="PNG")
    return buf.getvalue()


def _gif_bytes() -> bytes:
    buf = io.BytesIO()
    # A GIF is decodable by PIL but intentionally NOT in our supported list.
    Image.new("P", (4, 4)).save(buf, format="GIF")
    return buf.getvalue()


def test_valid_png_decodes_with_normalised_format() -> None:
    result = decode_validate(_png_bytes())
    assert result.fmt == "png"
    assert (result.width, result.height) == (16, 8)
    assert isinstance(result.image, Image.Image)


def test_empty_bytes_rejected() -> None:
    with pytest.raises(IngestError) as exc:
        decode_validate(b"")
    assert exc.value.code == "empty"


def test_oversize_bytes_rejected_before_decode() -> None:
    cfg = IngestConfig(max_file_bytes=8)
    with pytest.raises(IngestError) as exc:
        decode_validate(b"0123456789", cfg=cfg)
    assert exc.value.code == "too_large"


def test_undecodable_bytes_rejected() -> None:
    with pytest.raises(IngestError) as exc:
        decode_validate(b"\x00\x01not an image at all")
    assert exc.value.code == "undecodable"


def test_unsupported_format_rejected() -> None:
    with pytest.raises(IngestError) as exc:
        decode_validate(_gif_bytes())
    assert exc.value.code == "unsupported_format"


def test_oversized_dimension_rejected() -> None:
    # 16x8 image but a dimension cap of 4 must trip the bomb guard.
    cfg = IngestConfig(max_image_dimension=4)
    with pytest.raises(IngestError) as exc:
        decode_validate(_png_bytes(), cfg=cfg)
    assert exc.value.code == "too_many_pixels"


def test_oversized_pixel_count_rejected() -> None:
    cfg = IngestConfig(max_image_pixels=10)  # 16*8 = 128 pixels > 10
    with pytest.raises(IngestError) as exc:
        decode_validate(_png_bytes(), cfg=cfg)
    assert exc.value.code == "too_many_pixels"


def test_every_reject_code_has_a_friendly_message() -> None:
    for code in ("empty", "too_large", "undecodable", "unsupported_format", "too_many_pixels"):
        assert friendly_reject(code)
    # Unknown codes fall back to a generic, non-empty message.
    assert friendly_reject("nope")
