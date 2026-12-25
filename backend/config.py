"""Centralised runtime configuration for the Image-to-Puzzle Generator backend.

All tunables come from environment variables with safe defaults that match the
constraints recorded in ``specs/001-image-to-puzzle-generator/research.md``
(R4/R5) and the constitution performance/quality gates. Nothing here performs
heavy work; import this module to read typed settings.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _str(name: str, default: str) -> str:
    return os.getenv(name, default)


# ---- Piece tiers (Constitution I / BR-15/16, Assumption A1) ----------------
PIECE_TIERS: tuple[int, ...] = (500, 1000, 10000)
# Acceptable piece-count deviation from the requested tier (±2%).
TIER_TOLERANCE: float = 0.02

# ---- 4K master frame (Assumption A2) --------------------------------------
MASTER_LANDSCAPE: tuple[int, int] = (3840, 2160)
MASTER_PORTRAIT: tuple[int, int] = (2160, 3840)


@dataclass(frozen=True)
class IngestConfig:
    """Upload validation limits (Constitution V / FR-001/002/005)."""

    # Default max upload size 50 MB, configurable (FR-001).
    max_file_bytes: int = _int("PUZZLE_MAX_FILE_BYTES", 50 * 1024 * 1024)
    # Decompression-bomb guard on decoded pixel dimensions.
    max_image_dimension: int = _int("PUZZLE_MAX_IMAGE_DIMENSION", 20000)
    max_image_pixels: int = _int("PUZZLE_MAX_IMAGE_PIXELS", 200_000_000)
    supported_formats: tuple[str, ...] = (
        "jpg",
        "jpeg",
        "png",
        "webp",
        "heic",
        "bmp",
        "tiff",
    )
    # Warning thresholds (FR-005): shortest side below this, or scale above this.
    warn_short_side_px: int = _int("PUZZLE_WARN_SHORT_SIDE", 512)
    warn_max_scale: float = _float("PUZZLE_WARN_MAX_SCALE", 8.0)


@dataclass(frozen=True)
class UpscaleConfig:
    """Multi-pass + tiled inference rules (research R4/R5)."""

    # Tiled inference (FR-019): tile edge length and overlap in pixels.
    tile_size: int = _int("PUZZLE_TILE_SIZE", 512)
    tile_overlap: int = _int("PUZZLE_TILE_OVERLAP", 32)
    use_fp16: bool = _str("PUZZLE_FP16", "1") == "1"
    # Multi-pass scaling thresholds (research R4).
    pass_max_scale_single: float = 4.0
    pass_max_scale_double: float = 16.0
    pass_max_count: int = 3
    # Hard per-job wall-clock limits (Constitution IV).
    max_upscale_seconds_gpu: int = _int("PUZZLE_MAX_UPSCALE_S_GPU", 30)
    max_upscale_seconds_cpu: int = _int("PUZZLE_MAX_UPSCALE_S_CPU", 180)


@dataclass(frozen=True)
class ModeConfig:
    """Quality-mode to model mapping (research R3 / PRD 8.2)."""

    modes: dict[str, str] = field(
        default_factory=lambda: {
            "fast": "realesrgan_compact",
            "balanced": "realesrgan_x4plus",  # default
            "best": "realesrgan_x4plus",  # top model that ships working; swap to "hat" once HAT is provisioned
            "illustration": "realesrgan_anime",
            "cnn": "cnn_sr",  # our own trained faithful conv net (runs on CPU, no GAN)
            "transformer": "hat",  # external HAT family (provision-gated: needs hat + weights)
            "hybrid": "hybrid(cnn_sr+lanczos)",  # faithful CNN + classical base (runs anywhere)
            "hybrid-ai": "hybrid(cnn_sr+realesrgan_x4plus)",  # cross-family faithful+perceptual (GPU)
            "ultra": "supir",  # server-only, R3 (optional; needs its own weights + loader)
            "fallback": "lanczos",
        }
    )
    default_mode: str = _str("PUZZLE_DEFAULT_MODE", "balanced")


@dataclass(frozen=True)
class RetentionConfig:
    """Privacy/retention defaults (Constitution V / FR-024)."""

    # Delete uploaded images + derivatives after this many days.
    retention_days: int = _int("PUZZLE_RETENTION_DAYS", 30)
    private_by_default: bool = True


@dataclass(frozen=True)
class StorageConfig:
    """Local-disk-first storage for MVP (PRD 6.1); S3-compatible later."""

    root: str = _str("PUZZLE_STORAGE_ROOT", os.path.join(".", ".storage"))
    models_dir: str = _str("PUZZLE_MODELS_DIR", os.path.join(".", "models"))
    redis_url: str = _str("PUZZLE_REDIS_URL", "redis://localhost:6379/0")


@dataclass(frozen=True)
class Settings:
    ingest: IngestConfig = field(default_factory=IngestConfig)
    upscale: UpscaleConfig = field(default_factory=UpscaleConfig)
    mode: ModeConfig = field(default_factory=ModeConfig)
    retention: RetentionConfig = field(default_factory=RetentionConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)


settings = Settings()
