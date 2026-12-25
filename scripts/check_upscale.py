"""Verify which upscale engines are actually live on this worker.

Run after scripts/setup_models.ps1 (or any time) to see exactly what the pipeline
will use per quality mode, and to smoke-test one real AI inference on a tiny image.

    python scripts/check_upscale.py
    python scripts/check_upscale.py --smoke        # also run one 64px AI upscale

The mode -> availability truth comes straight from backend.upscale.modes, so this
report can never disagree with what the job pipeline will do.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make `backend` importable when run as a script from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import settings  # noqa: E402
from backend.upscale import modes  # noqa: E402


def _device_line() -> str:
    try:
        import torch  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        return f"torch: not importable ({exc.__class__.__name__})"
    cuda = torch.cuda.is_available()
    if cuda:
        return f"torch {torch.__version__} | CUDA ON -> {torch.cuda.get_device_name(0)}"
    return f"torch {torch.__version__} | CUDA OFF (CPU) -> AI SR will be very slow or fall back"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--smoke", action="store_true", help="run one tiny real AI upscale")
    args = ap.parse_args()

    models_dir = Path(settings.storage.models_dir)
    print("=" * 64)
    print(f"Models dir : {models_dir.resolve()} ({'exists' if models_dir.exists() else 'MISSING'})")
    print(f"Device     : {_device_line()}")
    print("-" * 64)
    print(f"{'mode':<14}{'model':<24}{'available'}")
    print("-" * 64)

    table = modes.list_modes()
    live = [m for m, info in table.items() if info["available"] and info["model"] != "lanczos"]
    for mode, info in table.items():
        flag = "yes" if info["available"] else "no (falls back to lanczos)"
        star = "  *default*" if info["default"] else ""
        print(f"{mode:<14}{str(info['model']):<24}{flag}{star}")

    print("-" * 64)
    if not live:
        print("No AI engine is live yet -> every job uses the classical Lanczos fallback.")
        print("Run:  powershell -ExecutionPolicy Bypass -File scripts\\setup_models.ps1")
        return 0

    print(f"Live AI modes: {', '.join(live)}")

    if args.smoke:
        from PIL import Image  # noqa: PLC0415

        mode = "balanced" if "balanced" in live else live[0]
        resolver, produced_by = modes.resolve_mode(mode)
        src = Image.new("RGB", (64, 64), (180, 40, 40))
        print(f"\nSmoke test: mode={mode} engine={produced_by} on 64x64 -> 256x256 ...")
        out = resolver(src, (256, 256))
        print(f"OK: produced {out.size[0]}x{out.size[1]} via '{produced_by}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
