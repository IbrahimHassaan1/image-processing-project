"""Train our own small super-resolution CNN (``cnn_sr`` family) on procedural data.

This is the "let's make a model ourselves" half of the hybrid work: it trains the
:class:`backend.upscale.cnn_arch.SmallSRNet` (a faithful, PSNR-oriented conv net) from
scratch and writes a checkpoint the ``cnn_sr`` engine loads:

    python scripts/train_cnn_sr.py                     # quick CPU defaults (~seconds)
    python scripts/train_cnn_sr.py --epochs 20 --patches 400 --hr 128
    python scripts/train_cnn_sr.py --out models/cnn_sr_x4.pth

Why procedural data: the box is CPU-only and we must not download datasets, so we synthesise
structurally varied images (gradients + shapes + sinusoidal texture) as HR, derive LR by a
bicubic x4 downscale, and regress the net's x4 reconstruction back onto HR. That is exactly
the SRCNN training recipe and gives a real (if modest) faithful model that then blends with a
perceptual GAN in the ``hybrid`` mode.

The checkpoint is a plain ``{state_dict, arch, scale}`` of tensors/ints so the engine can load
it with ``torch.load(..., weights_only=True)`` (Constitution V — no pickle object hooks).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from torch.utils.data import DataLoader, Dataset, IterableDataset  # noqa: E402

from backend.config import settings  # noqa: E402
from backend.upscale.cnn_arch import SmallSRNet  # noqa: E402

SCALE = 4  # native magnification, matches multipass.PASS_FACTOR and cnn_engine.NATIVE_SCALE


def _make_hr(rng: np.random.Generator, size: int) -> Image.Image:
    """Synthesise one structurally varied RGB image: smooth base + shapes + texture."""
    yy, xx = np.mgrid[0:size, 0:size]
    base = np.empty((size, size, 3), dtype=np.float32)
    for ch in range(3):
        # low-frequency gradient plus a couple of sinusoidal components -> varied texture
        phase = rng.uniform(0.0, 6.28)
        freq = rng.uniform(0.01, 0.12)
        grad = (xx * rng.uniform(-1, 1) + yy * rng.uniform(-1, 1)) / size
        wave = np.sin((xx + yy) * freq * 6.28 + phase)
        base[:, :, ch] = 0.5 + 0.3 * grad + 0.2 * wave
    arr = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw_boxes = int(rng.integers(0, 6))
    for _ in range(draw_boxes):
        x0, y0 = rng.integers(0, size, size=2)
        x1, y1 = np.clip([x0 + rng.integers(6, size // 2), y0 + rng.integers(6, size // 2)], 0, size)
        colour = tuple(int(c) for c in rng.integers(0, 256, size=3))
        from PIL import ImageDraw  # noqa: PLC0415

        ImageDraw.Draw(img).rectangle([int(x0), int(y0), int(x1), int(y1)], fill=colour)
    return img


class _ProceduralSR(Dataset):
    """On-the-fly LR/HR pairs: HR is procedural, LR is a bicubic x4 downscale of HR."""

    def __init__(self, seed: int, hr: int, count: int) -> None:
        self.hr_size = hr
        self.count = count
        # Pre-generate the HR masters once so an epoch is deterministic and cheap.
        rng = np.random.default_rng(seed)
        self._hr = [_make_hr(rng, hr) for _ in range(count)]

    def __len__(self) -> int:
        return self.count

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        hr = self._hr[idx]
        lr = hr.resize((self.hr_size // SCALE, self.hr_size // SCALE), Image.Resampling.BICUBIC)
        hr_t = torch.from_numpy(np.asarray(hr, dtype=np.float32) / 255.0).permute(2, 0, 1)
        lr_t = torch.from_numpy(np.asarray(lr, dtype=np.float32) / 255.0).permute(2, 0, 1)
        return lr_t, hr_t


def _pick_image(row: dict) -> Image.Image:
    """Return the first value that behaves like a decoded PIL image (column-name agnostic)."""
    for val in row.values():
        if hasattr(val, "convert"):
            return val
    raise KeyError("dataset row has no image column")


class _StreamSR(IterableDataset):
    """Stream real photos from a HuggingFace dataset and emit LR/HR x4 SR pairs.

    Uses ``datasets`` streaming so nothing is bulk-downloaded up front: each row's image is
    random-cropped to ``hr`` (upscaled first if the source is smaller), then bicubic-downsampled
    by x4 to form the LR input -- the same recipe as the procedural set but over real data.
    A shuffle buffer + per-epoch seed keeps the stream varied across epochs.
    """

    def __init__(self, dataset_id: str, split: str, hr: int, max_items: int, seed: int,
                 shuffle_buffer: int) -> None:
        self.dataset_id = dataset_id
        self.split = split
        self.hr = hr
        self.max_items = max_items
        self.seed = seed
        self.shuffle_buffer = shuffle_buffer
        self._epoch = 0

    def _iter_epoch(self):
        from datasets import load_dataset  # lazy/optional: only needed for the hf source

        seed = self.seed + self._epoch
        rng = np.random.default_rng(seed)
        stream = load_dataset(self.dataset_id, split=self.split, streaming=True)
        stream = stream.shuffle(seed=seed, buffer_size=self.shuffle_buffer)
        seen = 0
        for row in stream:
            if seen >= self.max_items:
                return
            seen += 1
            img = _pick_image(row).convert("RGB")
            w, h = img.size
            if w < self.hr or h < self.hr:
                s = max(self.hr / w, self.hr / h)
                img = img.resize((max(self.hr, round(w * s)), max(self.hr, round(h * s))),
                                 Image.Resampling.BICUBIC)
                w, h = img.size
            x = int(rng.integers(0, w - self.hr + 1))
            y = int(rng.integers(0, h - self.hr + 1))
            hr_img = img.crop((x, y, x + self.hr, y + self.hr))
            lr_img = hr_img.resize((self.hr // SCALE, self.hr // SCALE), Image.Resampling.BICUBIC)
            hr_t = torch.from_numpy(np.asarray(hr_img, dtype=np.float32) / 255.0).permute(2, 0, 1)
            lr_t = torch.from_numpy(np.asarray(lr_img, dtype=np.float32) / 255.0).permute(2, 0, 1)
            yield lr_t, hr_t

    def __iter__(self):
        it = self._iter_epoch()
        self._epoch += 1
        return it


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--patches", type=int, default=120, help="number of synthetic images")
    ap.add_argument("--hr", type=int, default=96, help="HR patch edge (multiple of 4)")
    ap.add_argument("--n-feats", type=int, default=32)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--out", type=str, default="")
    ap.add_argument("--source", choices=["procedural", "hf"], default="procedural",
                    help="training data: synthetic (default) or a real HuggingFace dataset")
    ap.add_argument("--dataset-id", default="huggan/flowers-102-categories",
                    help="HF dataset id (needs an image column) when --source hf")
    ap.add_argument("--split", default="train", help="dataset split when --source hf")
    ap.add_argument("--max-images", type=int, default=250, help="images to stream per epoch")
    ap.add_argument("--shuffle-buffer", type=int, default=200)
    args = ap.parse_args()

    hr = max(8, (args.hr // SCALE) * SCALE)  # keep HR edge a clean multiple of the scale
    out_path = Path(args.out) if args.out else Path(settings.storage.models_dir) / "cnn_sr_x4.pth"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(args.seed)
    net = SmallSRNet(n_channels=3, n_feats=args.n_feats, scale=SCALE)
    opt = torch.optim.AdamW(net.parameters(), lr=args.lr)
    loss_fn = torch.nn.MSELoss()

    if args.source == "hf":
        ds: Dataset | IterableDataset = _StreamSR(
            args.dataset_id, args.split, hr, args.max_images, args.seed, args.shuffle_buffer
        )
        dl = DataLoader(ds, batch_size=args.batch)
        print(f"source=hf dataset={args.dataset_id}[{args.split}] stream<= {args.max_images} imgs/epoch")
    else:
        ds = _ProceduralSR(args.seed, hr, args.patches)
        dl = DataLoader(ds, batch_size=args.batch, shuffle=True)
        print(f"source=procedural patches={args.patches} hr={hr}")

    steps = 0
    for epoch in range(1, args.epochs + 1):
        net.train()
        running = 0.0
        nb = 0
        for lr_t, hr_t in dl:
            opt.zero_grad()
            pred = net(lr_t)
            loss = loss_fn(pred, hr_t)
            loss.backward()
            opt.step()
            running += float(loss.item())
            nb += 1
            steps += 1
        rmse = float(np.sqrt(running / max(1, nb)))
        print(f"epoch {epoch:>2}/{args.epochs}  train-RMSE {rmse:.4f}")

    torch.save({"state_dict": net.state_dict(), "arch": {"n_feats": args.n_feats}, "scale": SCALE},
               str(out_path))
    print(f"Saved checkpoint -> {out_path}  ({out_path.stat().st_size/1024:.1f} KB, {steps} steps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
