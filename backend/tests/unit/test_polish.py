"""Polish-phase tests (T057–T061, T063) — deferred intelligence + security.

Detection/segmentation engines (YuNet/RetinaFace, Mask R-CNN/SAM, LaMa) need model
weights that are NOT pip deps and are absent on this machine, so — exactly like the
US4 face pass — every intelligence module takes an **injectable engine** and degrades
truthfully offline:

* pure logic (crop placement, difficulty metrics, offsets) is tested deterministically;
* engine availability probes are tested to report False when weights are missing
  (Constitution II: never claim a pass that did not run);
* the rate limiter is tested with an injected clock (no sleeping in CI).

Write these BEFORE implementing backend/fit/{facecrop,subject,extend}.py,
backend/puzzle/{faceaware,difficulty}.py and backend/api/security.py (TDD red).
"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# T057 — face-aware smart crop (FR-007, R9/R2)
# ---------------------------------------------------------------------------
class TestFaceCrop:
    def test_engine_probe_reports_truthfully(self) -> None:
        from backend.fit.facecrop import detector_available

        # No YuNet weights on this machine -> must report unavailable, not crash.
        assert detector_available(model_path="Z:/definitely/not/here.onnx") is False

    def test_detect_faces_without_engine_returns_empty(self) -> None:
        from backend.fit.facecrop import detect_faces

        img = Image.new("RGB", (640, 480), "gray")
        assert detect_faces(img) == []  # offline: zero faces, no exception

    def test_detect_faces_uses_injected_engine(self) -> None:
        from backend.fit.facecrop import detect_faces

        img = Image.new("RGB", (640, 480), "gray")
        fake = [(100.0, 50.0, 60.0, 80.0, 0.9)]  # x, y, w, h, score
        faces = detect_faces(img, engine=lambda _img: fake)
        assert len(faces) == 1
        f = faces[0]
        assert (f.x, f.y, f.w, f.h) == (100, 50, 60, 80)
        assert f.score == pytest.approx(0.9)

    def test_low_score_faces_dropped(self) -> None:
        from backend.fit.facecrop import detect_faces

        img = Image.new("RGB", (640, 480), "gray")
        fake = [(1.0, 1.0, 10.0, 10.0, 0.2)]
        assert detect_faces(img, engine=lambda _img: fake) == []

    def test_smart_crop_keeps_all_faces_in_landscape_frame(self) -> None:
        """Faces top and bottom of a tall photo: the 16:9 window must contain BOTH
        (FR-007 acceptance '>=95% of test set faces in frame')."""
        from backend.fit.crop import CropBox
        from backend.fit.facecrop import Face, smart_crop_box

        faces = [Face(600, 150, 300, 200), Face(1100, 450, 300, 200)]  # two, both fit
        box = smart_crop_box(2000, 2000, faces, (3840, 2160))
        assert isinstance(box, CropBox)
        assert box.left <= 600 and box.right >= 1400  # both faces fully inside
        assert box.top <= 150 and box.bottom >= 650
        assert abs(box.width / box.height - 3840 / 2160) < 0.01

    def test_smart_crop_prefaces_over_wide_cluster(self) -> None:
        """When not all faces fit, maximise kept face area (the 95% metric)."""
        from backend.fit.facecrop import Face, kept_face_area, smart_crop_box

        faces = [Face(0, 0, 100, 100), Face(3000, 0, 100, 100), Face(1500, 0, 100, 100)]
        box = smart_crop_box(3200, 1200, faces, (16, 9))  # can hold ~one window
        kept = kept_face_area(box, faces)
        assert kept >= 100 * 100  # at least the best single face is fully kept

    def test_no_faces_falls_back_to_centre_crop(self) -> None:
        from backend.fit.crop import crop_box_for_fill
        from backend.fit.facecrop import smart_crop_box

        img_size = (2000, 1000)
        plain = smart_crop_box(*img_size, [], (3840, 2160))
        assert plain == crop_box_for_fill(Image.new("RGB", img_size), (3840, 2160))

    def test_suggest_crop_seamless_offline(self) -> None:
        from backend.fit.facecrop import suggest_crop

        img = Image.new("RGB", (1200, 900), "olive")
        res = suggest_crop(img)  # offline: no faces -> centre crop, not an error
        assert res.face_count == 0
        assert res.box.width > 0 and res.used_detector is False


# ---------------------------------------------------------------------------
# T058 — subject detection feeding smart crop (research R9)
# ---------------------------------------------------------------------------
class TestSubject:
    def test_probe_is_honest(self) -> None:
        from backend.fit.subject import subject_engine_available

        # No SAM/R-CNN/U2-Net weights installed -> False (never claim what is absent).
        assert subject_engine_available() is False

    def test_classical_saliency_finds_bright_blob(self) -> None:
        from backend.fit.subject import detect_subject

        arr = np.zeros((400, 800, 3), dtype=np.uint8)
        arr[100:300, 250:550] = 255  # one bright rectangle on black
        img = Image.fromarray(arr)
        box = detect_subject(img)
        assert box is not None
        # Loose containment: the blob (x 250..550, y 100..300) overlaps the box centre.
        cx, cy = box["left"] + box["width"] / 2, box["top"] + box["height"] / 2
        assert 200 < cx < 600 and 60 < cy < 340

    def test_subject_crop_prefers_the_subject(self) -> None:
        from backend.fit.subject import smart_crop_for_subject

        arr = np.zeros((1000, 3000, 3), dtype=np.uint8)  # very wide photo
        arr[400:600, 300:700] = 255  # subject on the FAR LEFT
        img = Image.fromarray(arr)
        box = smart_crop_for_subject(img, (16, 9), detector=lambda _i: {
            "left": 300, "top": 400, "width": 400, "height": 200
        })
        assert box.left <= 300 and box.right >= 700  # subject stays in frame


# ---------------------------------------------------------------------------
# T059 — piece-aware cut costs (avoid cutting through protected regions)
# ---------------------------------------------------------------------------
class TestFaceAwareCuts:
    @pytest.fixture(scope="class")
    def payload(self) -> dict:
        from backend.puzzle.slice import build_puzzle_payload

        return build_puzzle_payload("fa", 3000, 2000, tier=500, seed=1)

    def _box_on_grid_line(self) -> dict:
        # A protected box that straddles the first interior row boundary.
        return {"x": 100, "y": 950, "w": 300, "h": 200}  # boundary y = 2000/rows

    def test_crossing_detected_at_baseline(self, payload) -> None:
        from backend.puzzle.faceaware import crossing_piece_count

        crossed = crossing_piece_count(payload, [self._box_on_grid_line()], offset=(0, 0))
        assert crossed >= 1  # the box sits on a cut line, some piece crosses it

    def test_offset_removes_the_crossing(self, payload) -> None:
        from backend.puzzle.faceaware import best_cut_offset, crossing_piece_count

        boxes = [self._box_on_grid_line()]
        base = crossing_piece_count(payload, boxes, offset=(0, 0))
        offset = best_cut_offset(payload, boxes)
        assert crossing_piece_count(payload, boxes, offset=offset) < base

    def test_score_is_normalised(self, payload) -> None:
        from backend.puzzle.faceaware import faceaware_score

        s = faceaware_score(payload, [self._box_on_grid_line()], offset=(0, 0))
        assert 0.0 <= s <= 1.0


# ---------------------------------------------------------------------------
# T060 — difficulty rating (PRD §8.4)
# ---------------------------------------------------------------------------
class TestDifficulty:
    def test_flat_is_easiest(self) -> None:
        from backend.puzzle.difficulty import rate_difficulty

        flat = Image.new("RGB", (800, 600), "navy")
        r = rate_difficulty(flat)
        assert r.score < 5
        assert r.band == "easy"
        assert set(r.components) == {"colour_variance", "edge_density", "texture"}

    def test_noise_is_harder_than_gradient(self) -> None:
        from backend.puzzle.difficulty import rate_difficulty

        rng = np.random.default_rng(7)
        noise = Image.fromarray(rng.integers(0, 256, (600, 800, 3), dtype=np.uint8))
        grad_arr = np.tile(np.linspace(0, 255, 800, dtype=np.uint8), (600, 1))
        gradient = Image.fromarray(np.stack([grad_arr] * 3, axis=-1))
        assert rate_difficulty(noise).score > rate_difficulty(gradient).score

    def test_bands_are_monotonic(self) -> None:
        from backend.puzzle.difficulty import rate_difficulty

        flat = Image.new("RGB", (400, 300), "white")
        rng = np.random.default_rng(3)
        noise = Image.fromarray(rng.integers(0, 256, (300, 400, 3), dtype=np.uint8))
        assert rate_difficulty(flat).band == "easy"
        assert rate_difficulty(noise).band in ("medium", "hard")


# ---------------------------------------------------------------------------
# T061 — smart extend / outpainting (FR-007 'extend', research R10)
# ---------------------------------------------------------------------------
class TestExtend:
    def test_aspect_and_containment(self) -> None:
        from backend.fit.extend import extend_to_frame

        img = Image.new("RGB", (1000, 500), "teal")
        out = extend_to_frame(img, (3840, 2160))  # landscape frame
        assert abs(out.width / out.height - 3840 / 2160) < 0.01
        assert out.width >= 1000 and out.height >= 500  # nothing cropped

    def test_original_pixels_preserved_centre(self) -> None:
        from backend.fit.extend import extend_to_frame

        arr = np.zeros((500, 1000, 3), dtype=np.uint8)
        arr[200:300, 400:600] = (255, 0, 0)
        img = Image.fromarray(arr)
        out = extend_to_frame(img, (16, 9))
        # Source is already landscape-ish: whichever axis was extended, the red mark
        # must survive at its original relative position with exact colours.
        assert out.getpixel((out.width // 2, out.height // 2)) != (0, 0, 0)
        assert out.convert("RGB").getpixel((500, 250)) == (255, 0, 0)

    def test_extension_is_not_padded_black(self) -> None:
        """Outpainted border must look like the image (inpaint), not a letterbox."""
        from backend.fit.extend import extend_to_frame

        rng = np.random.default_rng(11)
        arr = rng.integers(40, 200, (400, 1600, 3), dtype=np.uint8)  # wide noisy photo
        img = Image.fromarray(arr)
        out = extend_to_frame(img, (3840, 2160))  # taller frame -> vertical extension
        border = np.asarray(out)
        top_rows = border[:10]
        assert top_rows.std() > 1.0  # extended area carries image-like variance

    def test_engine_probe_offline(self) -> None:
        from backend.fit.extend import outpaint_engine_available

        assert outpaint_engine_available() is False  # LaMa/SD not installed


# ---------------------------------------------------------------------------
# T063 — security: rate limiting + hardening headers (PRD §11, Constitution V)
# ---------------------------------------------------------------------------
class TestRateLimiterUnit:
    def test_bucket_allows_then_blocks(self) -> None:
        from backend.api.security import RateLimiter

        t = {"now": 0.0}
        rl = RateLimiter(limit=3, window_s=60.0, clock=lambda: t["now"])
        for _ in range(3):
            assert rl.allow("1.2.3.4", "uploads") is None
        retry = rl.allow("1.2.3.4", "uploads")
        assert retry is not None and retry > 0

    def test_window_expiry_restores_budget(self) -> None:
        from backend.api.security import RateLimiter

        t = {"now": 0.0}
        rl = RateLimiter(limit=2, window_s=10.0, clock=lambda: t["now"])
        rl.allow("ip", "jobs")
        rl.allow("ip", "jobs")
        assert rl.allow("ip", "jobs") is not None
        t["now"] = 11.0
        assert rl.allow("ip", "jobs") is None

    def test_keys_are_isolated(self) -> None:
        from backend.api.security import RateLimiter

        t = {"now": 0.0}
        rl = RateLimiter(limit=1, window_s=60.0, clock=lambda: t["now"])
        rl.allow("a", "uploads")
        assert rl.allow("b", "uploads") is None  # different client unaffected
        assert rl.allow("a", "jobs") is None  # different route bucket


class TestSecurityHeaders:
    def test_app_serves_hardening_headers(self) -> None:
        from fastapi.testclient import TestClient

        from backend.api.app import Services, create_app

        with TestClient(create_app(Services(storage_root="__main__"))) as c:
            res = c.get("/v1/jobs/none")
            assert res.headers["x-content-type-options"] == "nosniff"
            assert res.headers["x-frame-options"] == "DENY"
            assert "no-store" in res.headers["cache-control"]


class TestApiRateLimit:
    def test_429_after_burst(self) -> None:
        import io
        from pathlib import Path

        from fastapi.testclient import TestClient

        from backend.api.app import Services, create_app
        from backend.api.security import RateLimits

        buf = io.BytesIO()
        Image.new("RGB", (60, 40), "olive").save(buf, format="JPEG")
        # Fresh services: the limit test never reaches disk (route blocks before handler).
        services = Services(storage_root=Path("does-not-matter"))
        limits = RateLimits(uploads_per_min=2, jobs_per_min=100)
        with TestClient(create_app(services, rate_limits=limits)) as c:
            def upload():
                return c.post(
                    "/v1/uploads", files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")}
                )

            assert upload().status_code == 201
            assert upload().status_code == 201
            blocked = upload()
            assert blocked.status_code == 429
            assert blocked.json()["detail"]["code"] == "rate_limited"
            assert int(blocked.headers["retry-after"]) >= 0
