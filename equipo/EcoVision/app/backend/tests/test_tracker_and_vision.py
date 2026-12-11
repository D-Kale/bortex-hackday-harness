from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.core.rules_loader import load_waste_rules
from app.schemas.vision import NormalizedBBox, RawDetection, VisionMode
from app.vision.base import VisionDetector
from app.vision.cropper import save_bbox_crop
from app.vision.tracker import MultiObjectStabilizer
from app.vision.worker import VisionWorker


def _rules():
    return load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")


def _det(
    category_id: str,
    confidence: float,
    box: tuple[float, float, float, float],
    raw_label: str = "test_obj",
) -> RawDetection:
    return RawDetection(
        category_id=category_id,  # type: ignore[arg-type]
        raw_label=raw_label,
        confidence=confidence,
        bbox=NormalizedBBox(x1=box[0], y1=box[1], x2=box[2], y2=box[3]),
    )


def test_stabilizer_rejects_short_detection_under_threshold() -> None:
    """QA-01: Object held below 0.65s (or < min_stable_frames) and removed yields 0 confirmations."""
    stabilizer = MultiObjectStabilizer(_rules())
    box = (0.30, 0.20, 0.65, 0.80)
    confirmations = []

    for step_idx in range(5):  # t = 0.0 .. 0.40s (< 0.65s)
        t = step_idx * 0.1
        res = stabilizer.update([_det("plastic_pet", 0.92, box)], now=t)
        confirmations.extend(res.confirmed_batch)

    # Object disappears at t = 0.50s .. 1.30s
    for step_idx in range(5, 14):
        t = step_idx * 0.1
        res = stabilizer.update([], now=t)
        confirmations.extend(res.confirmed_batch)

    assert len(confirmations) == 0


def test_stabilizer_confirms_once_and_enforces_cooldown() -> None:
    """QA-02: Object held continuously for 2.0s confirms in <=0.75s and stays in calm hold/cooldown."""
    stabilizer = MultiObjectStabilizer(_rules())
    box = (0.30, 0.20, 0.65, 0.80)
    confirmations = []
    confirmed_at: float | None = None
    last_state = "idle"

    for step_idx in range(25):  # t = 0.0 .. 2.0s in ~0.083s steps (12 FPS)
        t = step_idx * (1.0 / 12.0)
        res = stabilizer.update([_det("plastic_pet", 0.91, box)], now=t)
        if res.confirmed_batch and confirmed_at is None:
            confirmed_at = t
        confirmations.extend(res.confirmed_batch)
        last_state = res.state

    assert len(confirmations) == 1
    assert confirmed_at is not None and 0.60 <= confirmed_at <= 0.78
    assert confirmations[0].category_id == "plastic_pet"
    assert last_state == "cooldown"


def test_stabilizer_tolerates_brief_flicker() -> None:
    """QA-03: 0.40s visible + 0.45s flicker gap (<=0.65s grace) + 0.40s visible confirms cleanly."""
    stabilizer = MultiObjectStabilizer(_rules())
    box = (0.25, 0.20, 0.60, 0.80)
    confirmations = []

    # 0.0s .. 0.40s visible (5 frames -> 0.40s accumulated)
    for step_idx in range(5):
        res = stabilizer.update([_det("metal_cans", 0.89, box)], now=step_idx * 0.1)
        confirmations.extend(res.confirmed_batch)
    assert len(confirmations) == 0

    # 0.50s .. 0.80s missing (0.45s gap <= 0.65s grace period)
    for missing_t in (0.50, 0.65, 0.80):
        res = stabilizer.update([], now=missing_t)
        confirmations.extend(res.confirmed_batch)
    assert len(confirmations) == 0

    # Reappears at t = 0.85s .. 1.35s (+0.50s visible -> reaches >= 0.65s)
    for step_idx in range(6):
        t = 0.85 + step_idx * 0.1
        res = stabilizer.update([_det("metal_cans", 0.89, box)], now=t)
        confirmations.extend(res.confirmed_batch)

    assert len(confirmations) == 1
    assert confirmations[0].category_id == "metal_cans"


def test_stabilizer_multi_object_batch() -> None:
    """QA-04: Metal can (left) + napkin (right) coalesce into 1 multi-object batch in multi mode."""
    stabilizer = MultiObjectStabilizer(_rules(), scan_mode="multi")
    can_box = (0.10, 0.25, 0.42, 0.78)
    napkin_box = (0.58, 0.28, 0.90, 0.76)

    batches = []
    saw_multi = False

    # Can enters at t=0.0, napkin enters at t=0.08s (within 0.12s coalesce window)
    for step_idx in range(18):
        t = step_idx * 0.08
        dets = [_det("metal_cans", 0.91, can_box, "can")]
        if t >= 0.08:
            dets.append(_det("non_recyclable", 0.85, napkin_box, "napkin"))
        res = stabilizer.update(dets, now=t)
        if res.multi_object_detected and res.distinct_categories_count == 2:
            saw_multi = True
        if res.confirmed_batch:
            batches.append(res.confirmed_batch)

    assert saw_multi is True
    assert len(batches) == 1
    assert len(batches[0]) == 2
    assert [item.display_index for item in batches[0]] == [1, 2]
    assert [item.category_id for item in batches[0]] == [
        "metal_cans",
        "non_recyclable",
    ]


def test_low_confidence_never_auto_confirms() -> None:
    """QA-05: Detection at 0.52 (<0.60) for 3.0s must never auto-confirm."""
    stabilizer = MultiObjectStabilizer(_rules())
    box = (0.30, 0.22, 0.70, 0.80)
    confirmations = []
    states = set()

    for step_idx in range(31):  # 0.0 .. 3.0s
        res = stabilizer.update(
            [_det("plastic_pet", 0.52, box, "uncertain")], now=step_idx * 0.1
        )
        confirmations.extend(res.confirmed_batch)
        states.add(res.state)
        assert res.tracked[0].is_low_confidence is True
        assert res.tracked[0].stabilization_progress == 0.0

    assert len(confirmations) == 0
    assert states == {"low_confidence"}


def test_cropper_privacy_strictly_bounds_bbox(tmp_path: Path) -> None:
    """QA-06: Saved Active Learning crop must match only bbox (+<=5% padding), never full frame."""
    frame = np.full((480, 640, 3), (40, 80, 120), dtype=np.uint8)
    # 100x120px box inside 640x480 frame
    bbox = NormalizedBBox(
        x1=200 / 640,
        y1=150 / 480,
        x2=300 / 640,
        y2=270 / 480,
    )

    filename, (crop_w, crop_h) = save_bbox_crop(frame, bbox, tmp_path)
    saved_path = tmp_path / filename
    assert saved_path.exists()
    assert filename.startswith("crop_") and filename.endswith(".jpg")

    loaded = cv2.imread(str(saved_path))
    assert loaded is not None
    h, w = loaded.shape[:2]
    assert (w, h) == (crop_w, crop_h)
    assert 100 <= w <= 112
    assert 120 <= h <= 134
    assert w < 640 and h < 480

    # Degenerate tiny box must raise ValueError
    tiny_box = NormalizedBBox(x1=0.5, y1=0.5, x2=0.501, y2=0.501)
    with pytest.raises(ValueError):
        save_bbox_crop(frame, tiny_box, tmp_path)


def test_mock_vision_ws_kiosk_status_and_mjpeg_stream(
    client: TestClient,
) -> None:
    """Verify /api/vision/status, /api/vision/mock/scenario, WS /ws/kiosk, and MJPEG stream."""
    status_res = client.get("/api/vision/status")
    assert status_res.status_code == 200
    status_body = status_res.json()
    assert status_body["running"] is True
    assert status_body["mode"] == "mock"
    assert status_body["resolution"] == "640x480"

    scen_res = client.post(
        "/api/vision/mock/scenario",
        json={"scenario": "multi_can_napkin"},
    )
    assert scen_res.status_code == 200
    assert scen_res.json()["scenario"] == "multi_can_napkin"

    with client.websocket_connect("/ws/kiosk") as ws:
        # Hydrates immediately with telemetry
        initial = ws.receive_json()
        assert initial["type"] == "frame_telemetry"
        assert initial["vision_mode"] == "mock"

        ws.send_json({"type": "ping"})
        pong_seen = False
        multi_seen = False
        for _ in range(15):
            msg = ws.receive_json()
            if msg.get("type") == "pong":
                pong_seen = True
            elif (
                msg.get("type") == "frame_telemetry"
                and msg.get("multi_object_detected") is True
                and msg.get("distinct_categories_count") == 2
            ):
                multi_seen = True
            if pong_seen and multi_seen:
                break

        assert pong_seen is True
        assert multi_seen is True

        ws.send_json({"type": "set_team", "team_code": "ING"})
        time.sleep(0.05)

    updated_status = client.get("/api/vision/status").json()
    assert updated_status["active_team_code"] == "ING"

    # MJPEG stream returns multipart header and real JPEG SOI bytes (\xff\xd8)
    with client.stream("GET", "/api/vision/stream?max_frames=2") as stream_res:
        assert stream_res.status_code == 200
        assert "multipart/x-mixed-replace" in stream_res.headers["content-type"]
        payload = stream_res.read()
        assert b"--frame\r\n" in payload
        assert b"Content-Type: image/jpeg" in payload
        assert b"\xff\xd8" in payload


class _SpyCapture:
    def __init__(self) -> None:
        self.opened = True
        self.read_count = 0
        self.released = False

    def isOpened(self) -> bool:
        return self.opened

    def read(self) -> tuple[bool, np.ndarray | None]:
        self.read_count += 1
        return True, np.zeros((480, 640, 3), dtype=np.uint8)

    def release(self) -> None:
        self.opened = False
        self.released = True


class _StubDetector(VisionDetector):
    def __init__(self) -> None:
        self.closed = False

    @property
    def mode_name(self) -> VisionMode:
        return "yolo_onnx"

    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        del frame_bgr
        return []

    def close(self) -> None:
        self.closed = True


def test_camera_resource_released_on_shutdown(test_settings: Settings) -> None:
    """Verify VisionWorker always calls cap.release() and detector.close() on stop()."""
    spy_cap = _SpyCapture()
    stub_det = _StubDetector()
    cfg = test_settings.model_copy(
        update={"vision_mock_mode": False, "target_fps": 20}
    )

    worker = VisionWorker(
        settings=cfg,
        rules=_rules(),
        detector=stub_det,
        capture_factory=lambda: spy_cap,
    )
    worker.start()
    deadline = time.monotonic() + 2.0
    while spy_cap.read_count < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    worker.stop()

    assert spy_cap.read_count >= 1
    assert spy_cap.released is True
    assert stub_det.closed is True
    with pytest.raises(RuntimeError, match="MOCK_MODE_DISABLED"):
        worker.set_mock_scenario("single_pet")
