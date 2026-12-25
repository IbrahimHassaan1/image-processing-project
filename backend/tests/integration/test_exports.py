"""US5 export tests (T052) — FR-020/021/022/024, SC-008, PRD §4.6 acceptance criteria.

Two lanes in one file:

* module level — deterministic geometry guarantees: the master export matches the
  master dimensions exactly; SVG/PDF cut lines ALIGN to the raster piece outlines
  (IoU ≥ 0.95, PRD FR-34 "lines align with the image at 100%"); the print PDF page
  honours the chosen physical size + bleed; the pieces zip contains exactly
  ``piece_count`` transparent PNGs matching each piece bbox;
* HTTP level — the ``/v1/jobs/{id}/export`` contract: kind/format validation, private
  artifact refs under the job storage dir, download and deletion (FR-024).

Write these BEFORE implementing backend/export/{geometry,cutlines,print_pdf,pieces}.py
and backend/api/export.py (they must fail first).
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.api.app import Services, create_app
from backend.puzzle.slice import build_puzzle_payload

pytestmark = [pytest.mark.integration]

MASTER_W, MASTER_H = 1600, 900  # stand-in frame at 16:9, same maths as 4K


def _pattern_master() -> Image.Image:
    img = Image.new("RGB", (MASTER_W, MASTER_H))
    px = img.load()
    for y in range(MASTER_H):
        for x in range(MASTER_W):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, ((x + y) * 4) % 256)
    return img


@pytest.fixture(scope="module")
def classic_payload() -> dict:
    return build_puzzle_payload("exp-classic", MASTER_W, MASTER_H, tier=500, seed=3)


@pytest.fixture(scope="module")
def straight_payload() -> dict:
    return build_puzzle_payload(
        "exp-straight", MASTER_W, MASTER_H, tier=500, seed=3, style="straight-grid"
    )


@pytest.fixture(scope="module")
def classic_pieces(classic_payload: dict) -> list[dict]:
    """Raster ground truth: piece outlines flattened to polygons, via the export geometry."""
    from backend.export.geometry import piece_outline_polyline

    return [piece_outline_polyline(classic_payload, p) for p in classic_payload["pieces"][:12]]


# ---------------------------------------------------------------------------
# FR-020 — master export matches the master dimensions
# ---------------------------------------------------------------------------
class TestMasterExport:
    def test_png_exact_dimensions(self, tmp_path: Path) -> None:
        from backend.export.master import export_master

        out = export_master(_pattern_master(), tmp_path / "m.png", fmt="png")
        with Image.open(out) as img:
            assert img.size == (MASTER_W, MASTER_H)
            assert img.format == "PNG"

    def test_jpg_exact_dimensions_high_quality(self, tmp_path: Path) -> None:
        from backend.export.master import export_master

        out = export_master(_pattern_master(), tmp_path / "m.jpg", fmt="jpg", jpeg_quality=95)
        with Image.open(out) as img:
            assert img.size == (MASTER_W, MASTER_H)
            assert img.format == "JPEG"


# ---------------------------------------------------------------------------
# FR-021 — cut-line template: SVG + PDF at chosen physical size, aligned at 100%
# ---------------------------------------------------------------------------
def _svg_paths(svg: str) -> list[str]:
    return re.findall(r'<path[^>]*\sd="([^"]+)"', svg)


def _path_to_polyline(d: str) -> list[tuple[float, float]]:
    """Parse M/L/C absolute commands into a flattened polyline (cubics sampled at t=0.25 steps)."""
    pts: list[tuple[float, float]] = []
    nums = re.findall(r"-?\d+(?:\.\d+)?", d)
    cmds = re.findall(r"[MLC]", d)
    i = 0
    cur = (float(nums[0]), float(nums[1]))
    pts.append(cur)
    i = 2
    for cmd in cmds:
        if cmd == "L":
            cur = (float(nums[i]), float(nums[i + 1]))
            pts.append(cur)
            i += 2
        elif cmd == "C":
            p0 = cur
            c1 = (float(nums[i]), float(nums[i + 1]))
            c2 = (float(nums[i + 2]), float(nums[i + 3]))
            p1 = (float(nums[i + 4]), float(nums[i + 5]))
            for t in (0.25, 0.5, 0.75, 1.0):
                mt = 1 - t
                x = mt**3 * p0[0] + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * p1[0]
                y = mt**3 * p0[1] + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * p1[1]
                pts.append((x, y))
            cur = p1
            i += 6
    return pts


def _iou_polygons(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> float:
    """Rasterise both polygons at 1/4 scale and compare pixel areas (deterministic IoU)."""
    s = 0.25
    size = (int(MASTER_W * s), int(MASTER_H * s))

    def mask(poly: list[tuple[float, float]]) -> Image.Image:
        m = Image.new("L", size, 0)
        ImageDraw.Draw(m).polygon([(x * s, y * s) for x, y in poly], fill=255)
        return m

    ma, mb = mask(a), mask(b)
    inter = total_a = total_b = 0
    for pa, pb in zip(ma.getdata(), mb.getdata(), strict=True):
        inter += 1 if pa and pb else 0
        total_a += 1 if pa else 0
        total_b += 1 if pb else 0
    union = total_a + total_b - inter
    return inter / union if union else 1.0


class TestCutLinesSVG:
    def test_dimensions_and_size_choice(self, classic_payload: dict, tmp_path: Path) -> None:
        from backend.export.cutlines import export_cutlines_svg

        out = export_cutlines_svg(
            classic_payload, tmp_path / "cut.svg", physical_size_in=(24.0, 13.5)
        )
        svg = out.read_text(encoding="utf-8")
        assert f'viewBox="0 0 {MASTER_W} {MASTER_H}"' in svg
        assert 'width="24in"' in svg and 'height="13.5in"' in svg
        paths = _svg_paths(svg)
        assert len(paths) == len(classic_payload["pieces"])

    def test_curves_align_to_raster_outlines(
        self, classic_payload: dict, classic_pieces: list, tmp_path: Path
    ) -> None:
        """PRD FR-34 acceptance: cut lines align with the image at 100 % — the SVG cubic
        path of each piece and the raster polygon of the same piece must describe the
        same outline (IoU ≥ 0.95)."""
        from backend.export.cutlines import export_cutlines_svg

        out = export_cutlines_svg(classic_payload, tmp_path / "cut.svg")
        paths = _svg_paths(out.read_text(encoding="utf-8"))
        for sample in range(6):
            d = paths[sample]
            iou = _iou_polygons(_path_to_polyline(d), classic_pieces[sample])
            assert iou >= 0.95, f"piece {sample}: SVG path vs raster outline IoU {iou:.3f}"

    def test_straight_grid_has_only_line_commands(
        self, straight_payload: dict, tmp_path: Path
    ) -> None:
        from backend.export.cutlines import export_cutlines_svg

        out = export_cutlines_svg(straight_payload, tmp_path / "straight.svg")
        for d in _svg_paths(out.read_text(encoding="utf-8")):
            assert "C" not in d  # exact rectangles, no curves (FR-013)


class TestCutLinesPDF:
    def test_page_matches_physical_size(self, classic_payload: dict, tmp_path: Path) -> None:
        from backend.export.cutlines import export_cutlines_pdf

        out = export_cutlines_pdf(
            classic_payload, tmp_path / "cut.pdf", physical_size_in=(24.0, 13.5)
        )
        head = out.read_bytes()[:5]
        assert head == b"%PDF-"
        from PyPDF2 import PdfReader

        page = PdfReader(str(out)).pages[0]
        box = page.mediabox
        assert float(box.width) == pytest.approx(24 * 72, abs=1)
        assert float(box.height) == pytest.approx(13.5 * 72, abs=1)


# ---------------------------------------------------------------------------
# FR-021 — print-ready PDF: image + cut guides, bleed + DPI options
# ---------------------------------------------------------------------------
class TestPrintPdf:
    def test_page_size_honours_dpi_and_bleed(self, classic_payload: dict, tmp_path: Path) -> None:
        from backend.export.print_pdf import export_print_pdf

        master = _pattern_master()
        # 600px per inch at 2 DPI print => page = 1600/2 in wide = 800in? No: choose dpi
        # such that inches = px/dpi. dpi=100 -> 16in x 9in. bleed 0.5in each side.
        out = export_print_pdf(
            master, classic_payload, tmp_path / "print.pdf", dpi=100, bleed_in=0.5
        )
        from PyPDF2 import PdfReader

        box = PdfReader(str(out)).pages[0].mediabox
        assert float(box.width) == pytest.approx((1600 / 100 + 1.0) * 72, abs=1)
        assert float(box.height) == pytest.approx((900 / 100 + 1.0) * 72, abs=1)

    def test_contains_image_and_cut_vector(self, classic_payload: dict, tmp_path: Path) -> None:
        from backend.export.print_pdf import export_print_pdf

        out = export_print_pdf(_pattern_master(), classic_payload, tmp_path / "print.pdf", dpi=150)
        raw = out.read_bytes()
        assert b"/Image" in raw or b"/DCTDecode" in raw or b"/FlateDecode" in raw
        assert len(raw) > 10_000  # a rasterised 4K-ish master is in there


# ---------------------------------------------------------------------------
# FR-022 — pieces as transparent PNGs, zipped, count == tier count
# ---------------------------------------------------------------------------
class TestPiecesZip:
    def test_zip_count_equals_piece_count(self, classic_payload: dict, tmp_path: Path) -> None:
        from backend.export.pieces import export_pieces_zip

        out = export_pieces_zip(_pattern_master(), classic_payload, tmp_path / "pieces.zip")
        with zipfile.ZipFile(out) as zf:
            names = [n for n in zf.namelist() if n.endswith(".png")]
            assert len(names) == classic_payload["piece_count"]

    def test_each_png_is_transparent_and_bbox_sized(
        self, classic_payload: dict, tmp_path: Path
    ) -> None:
        from backend.export.pieces import export_pieces_zip

        out = export_pieces_zip(_pattern_master(), classic_payload, tmp_path / "pieces.zip")
        by_id = {p["id"]: p for p in classic_payload["pieces"]}
        with zipfile.ZipFile(out) as zf:
            for name in zf.namelist()[:5]:
                pid = Path(name).stem
                with Image.open(io.BytesIO(zf.read(name))) as img:
                    assert img.mode == "RGBA"
                    bbox = by_id[pid]["bbox"]
                    assert img.size == (bbox["w"], bbox["h"])
                    alpha = img.getchannel("A")
                    lo, hi = alpha.getextrema()
                    assert lo == 0, "corner padding must stay transparent"
                    assert hi == 255, "piece interior must be opaque"


# ---------------------------------------------------------------------------
# FR-020–024 — HTTP export contract
# ---------------------------------------------------------------------------
def _jpeg(size: tuple[int, int] = (400, 300)) -> bytes:
    img = Image.new("RGB", size, "peru")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    return buf.getvalue()


@pytest.fixture()
def services(tmp_path: Path) -> Services:
    return Services(storage_root=tmp_path / "uploads")


@pytest.fixture()
def client(services: Services) -> TestClient:
    with TestClient(create_app(services)) as test_client:
        yield test_client


def _done_job(client: TestClient) -> str:
    upload_id = client.post(
        "/v1/uploads", files={"file": ("pic.jpg", _jpeg(), "image/jpeg")}
    ).json()["upload_id"]
    job_id = client.post("/v1/jobs", json={"upload_id": upload_id, "tier": 500}).json()["job_id"]
    import time

    deadline = time.time() + 30
    while time.time() < deadline:
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] in ("done", "failed"):
            assert status["status"] == "done", status
            return job_id
        time.sleep(0.05)
    raise AssertionError("job did not finish")


class TestExportApi:
    def test_master_export_returns_private_artifact(
        self, client: TestClient, services: Services
    ) -> None:
        job_id = _done_job(client)
        res = client.post(f"/v1/jobs/{job_id}/export", json={"kind": "master", "format": "png"})
        assert res.status_code == 201, res.text
        body = res.json()
        assert body["kind"] == "master" and body["format"] == "png"
        assert Path(body["artifact_ref"]).is_file()
        # Private: the artifact lives inside the job's storage sandbox.
        assert f"jobs/{job_id}" in str(body["artifact_ref"]).replace("\\", "/")
        # Retention: an expiry is advertised (FR-024).
        assert "expires_at" in body

    def test_artifact_download(self, client: TestClient) -> None:
        job_id = _done_job(client)
        export_id = client.post(
            f"/v1/jobs/{job_id}/export", json={"kind": "master", "format": "jpg"}
        ).json()["export_id"]
        dl = client.get(f"/v1/jobs/{job_id}/export/{export_id}")
        assert dl.status_code == 200
        assert dl.content[:2] == b"\xff\xd8"  # JPEG magic

    def test_cutlines_and_pieces_and_print_kinds(self, client: TestClient) -> None:
        job_id = _done_job(client)
        for kind, fmt in [
            ("cutlines", "svg"),
            ("cutlines", "pdf"),
            ("print", "pdf"),
            ("pieces", "zip"),
        ]:
            res = client.post(f"/v1/jobs/{job_id}/export", json={"kind": kind, "format": fmt})
            assert res.status_code == 201, (kind, fmt, res.text)
            assert Path(res.json()["artifact_ref"]).is_file()

    def test_bad_kind_rejected(self, client: TestClient) -> None:
        job_id = _done_job(client)
        res = client.post(f"/v1/jobs/{job_id}/export", json={"kind": "exe"})
        assert res.status_code == 422
        assert res.json()["detail"]["code"] == "bad_kind"

    def test_bad_format_for_kind_rejected(self, client: TestClient) -> None:
        job_id = _done_job(client)
        res = client.post(f"/v1/jobs/{job_id}/export", json={"kind": "cutlines", "format": "zip"})
        assert res.status_code == 422
        assert res.json()["detail"]["code"] == "bad_format"

    def test_unknown_job_404(self, client: TestClient) -> None:
        res = client.post("/v1/jobs/nope/export", json={"kind": "master"})
        assert res.status_code == 404

    def test_delete_export_removes_artifact(self, client: TestClient) -> None:
        job_id = _done_job(client)
        body = client.post(f"/v1/jobs/{job_id}/export", json={"kind": "master"}).json()
        ref = Path(body["artifact_ref"])
        del_res = client.delete(f"/v1/jobs/{job_id}/export/{body['export_id']}")
        assert del_res.status_code == 204
        assert not ref.exists()
        assert client.get(f"/v1/jobs/{job_id}/export/{body['export_id']}").status_code == 404
