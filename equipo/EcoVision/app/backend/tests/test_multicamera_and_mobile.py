from __future__ import annotations

import threading
import time
from typing import Any

import cv2
import numpy as np
import pytest

from app.vision.camera_sources import (
    MobilePushGrabber,
    OpenCVCameraGrabber,
    discover_usb_cameras,
    validate_local_stream_url,
)


def _make_jpeg_bytes(width: int = 320, height: int = 240, color: tuple[int, int, int] = (40, 180, 90)) -> bytes:
    frame = np.full((height, width, 3), color, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    assert ok
    return buf.tobytes()


class _FakeCapture:
    def __init__(self, frames: list[tuple[bool, np.ndarray | None]], *, opened: bool = True) -> None:
        self._frames = list(frames)
        self._opened = opened
        self.released = False
        self.read_count = 0

    def isOpened(self) -> bool:  # noqa: N802
        return self._opened and not self.released

    def read(self) -> tuple[bool, np.ndarray | None]:
        self.read_count += 1
        if not self._frames:
            return False, None
        if len(self._frames) == 1:
            return self._frames[0]
        return self._frames.pop(0)

    def set(self, prop_id: int, value: float) -> bool:
        return True

    def get(self, prop_id: int) -> float:
        if prop_id == cv2.CAP_PROP_FRAME_WIDTH:
            return 640.0
        if prop_id == cv2.CAP_PROP_FRAME_HEIGHT:
            return 480.0
        return 0.0

    def release(self) -> None:
        self.released = True
        self._opened = False


def test_validate_local_stream_url_accepts_private_lan_and_rejects_public_or_file() -> None:
    assert validate_local_stream_url("http://192.168.1.45:8080/video") == "http://192.168.1.45:8080/video"
    assert validate_local_stream_url("https://10.0.0.12:8443/video") == "https://10.0.0.12:8443/video"
    assert validate_local_stream_url("rtsp://172.16.0.8:554/h264") == "rtsp://172.16.0.8:554/h264"
    assert validate_local_stream_url("http://localhost:8080/video") == "http://localhost:8080/video"
    assert validate_local_stream_url("http://celular.local:8080/video") == "http://celular.local:8080/video"

    for bad_url in [
        "",
        "   ",
        "file:///etc/passwd",
        "ftp://192.168.1.10/stream",
        "http://8.8.8.8:8080/video",
        "https://example.com/stream",
        "rtsp://",
    ]:
        with pytest.raises(ValueError):
            validate_local_stream_url(bad_url)


def test_mobile_push_grabber_ingests_resizes_validates_and_expires() -> None:
    now_box = [100.0]
    grabber = MobilePushGrabber(
        width=640,
        height=480,
        max_bytes=64 * 1024,
        stale_timeout_s=5.0,
        clock=lambda: now_box[0],
    )
    grabber.start()
    assert grabber.status == "connecting"
    frame, _ = grabber.get_latest_frame()
    assert frame is None

    # Rejects corrupt JPEG and oversized payloads without crashing
    with pytest.raises(ValueError, match="corrupt|invalid|JPEG"):
        grabber.push_jpeg(b"not-a-valid-jpeg")
    with pytest.raises(ValueError, match="size|limit|bytes"):
        grabber.push_jpeg(b"\xff\xd8" + b"0" * (65 * 1024))

    # Accepts valid JPEG and resizes to target 640x480
    jpeg = _make_jpeg_bytes(320, 240)
    grabber.push_jpeg(jpeg)
    assert grabber.status == "connected"
    frame, ts = grabber.get_latest_frame()
    assert frame is not None
    assert frame.shape == (480, 640, 3)
    assert ts == pytest.approx(100.0)

    # Marks disconnected after stale_timeout_s
    now_box[0] = 106.0
    frame_after, _ = grabber.get_latest_frame()
    assert frame_after is None
    assert grabber.status == "disconnected"
    grabber.stop()


def test_opencv_grabber_isolates_failure_and_releases_capture() -> None:
    sample = np.full((240, 320, 3), (12, 34, 56), dtype=np.uint8)
    created: list[_FakeCapture] = []

    def factory() -> Any:
        cap = _FakeCapture([(True, sample), (True, sample)], opened=True)
        created.append(cap)
        return cap

    grabber = OpenCVCameraGrabber(
        source="0",
        width=640,
        height=480,
        capture_factory=factory,
        retry_interval_s=0.1,
    )
    grabber.start()
    deadline = time.monotonic() + 2.0
    frame = None
    while time.monotonic() < deadline:
        frame, _ = grabber.get_latest_frame()
        if frame is not None:
            break
        time.sleep(0.02)

    assert frame is not None
    assert frame.shape == (480, 640, 3)
    assert grabber.status == "connected"
    grabber.stop()
    assert len(created) >= 1
    assert all(c.released for c in created)


def test_discover_usb_cameras_skips_active_indices_and_releases_probes() -> None:
    probed: list[int] = []
    probe_caps: list[_FakeCapture] = []

    def probe_factory(index: int) -> Any:
        probed.append(index)
        if index == 1:
            cap = _FakeCapture([(True, np.zeros((480, 640, 3), dtype=np.uint8))], opened=True)
            probe_caps.append(cap)
            return cap
        return None

    found = discover_usb_cameras(active_indices={0}, max_index=3, probe_factory=probe_factory)
    # Active index 0 must NOT be probed to avoid disrupting running capture
    assert 0 not in probed
    by_idx = {cam.index: cam for cam in found}
    assert 0 in by_idx and by_idx[0].in_use is True
    assert 1 in by_idx and by_idx[1].in_use is False
    assert by_idx[1].resolution == "640x480"
    assert all(cap.released for cap in probe_caps)


def test_worker_multicamera_independent_stabilizers_and_prefixed_track_ids(
    test_settings: Any,
) -> None:
    from app.core.config import BACKEND_DIR
    from app.core.rules_loader import load_waste_rules
    from app.schemas.vision import (
        CameraCreateRequest,
        NormalizedBBox,
        RawDetection,
        VisionMode,
    )
    from app.vision.base import VisionDetector
    from app.vision.worker import VisionWorker

    class _ColorAwareDetector(VisionDetector):
        @property
        def mode_name(self) -> VisionMode:
            return "yolo_onnx"

        def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
            mean_b, mean_g, mean_r = frame_bgr.mean(axis=(0, 1))
            box = NormalizedBBox(x1=0.25, y1=0.20, x2=0.75, y2=0.80)
            if mean_b > 150 and mean_r < 80:
                return [
                    RawDetection(
                        category_id="plastic_pet",
                        raw_label="pet_bottle",
                        detected_item_es="Botella PET",
                        confidence=0.92,
                        bbox=box,
                    )
                ]
            if mean_r > 150 and mean_g > 150:
                return [
                    RawDetection(
                        category_id="metal_cans",
                        raw_label="aluminum_can",
                        detected_item_es="Lata de aluminio",
                        confidence=0.91,
                        bbox=box,
                    )
                ]
            return []

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    rules = rules.model_copy(
        update={
            "station_defaults": rules.station_defaults.model_copy(
                update={"stabilization_seconds": 0.15}
            ),
            "vision_precision": rules.vision_precision.model_copy(
                update={"min_stable_frames": 2}
            ),
        }
    )

    blue_frame = np.full((480, 640, 3), (220, 40, 20), dtype=np.uint8)
    yellow_jpeg = _make_jpeg_bytes(640, 480, color=(20, 220, 220))

    confirmed_by_cam: dict[str, list[Any]] = {}

    def on_cam_batch(
        camera_id: str,
        camera_label: str,
        detections: list[Any],
        team_code: str,
        frame_bgr: np.ndarray,
    ) -> None:
        del camera_label, team_code, frame_bgr
        confirmed_by_cam.setdefault(camera_id, []).extend(detections)

    cfg = test_settings.model_copy(
        update={"vision_mock_mode": False, "target_fps": 30, "max_active_cameras": 4}
    )
    worker = VisionWorker(
        settings=cfg,
        rules=rules,
        detector=_ColorAwareDetector(),
        capture_factory=lambda: _FakeCapture([(True, blue_frame)], opened=True),
        on_camera_batch_confirmed=on_cam_batch,
    )
    worker.start()
    try:
        mobile_cam = worker.add_camera(
            CameraCreateRequest(
                label="Celular Lateral",
                source_type="mobile_push",
                enabled=True,
            )
        )
        assert mobile_cam.ingest_token is not None
        assert mobile_cam.mobile_cam_path is not None

        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            worker.ingest_mobile_frame(
                mobile_cam.camera_id, mobile_cam.ingest_token, yellow_jpeg
            )
            if "cam-0" in confirmed_by_cam and mobile_cam.camera_id in confirmed_by_cam:
                break
            time.sleep(0.03)

        assert "cam-0" in confirmed_by_cam
        assert mobile_cam.camera_id in confirmed_by_cam
        assert confirmed_by_cam["cam-0"][0].category_id == "plastic_pet"
        assert confirmed_by_cam[mobile_cam.camera_id][0].category_id == "metal_cans"
        assert confirmed_by_cam["cam-0"][0].track_id.startswith("cam-0:")
        assert confirmed_by_cam[mobile_cam.camera_id][0].track_id.startswith(
            f"{mobile_cam.camera_id}:"
        )

        # Distinct frames preserved per camera for Active Learning crops
        f0 = worker.get_latest_frame_bgr("cam-0")
        f1 = worker.get_latest_frame_bgr(mobile_cam.camera_id)
        assert f0.mean(axis=(0, 1))[0] > 150
        assert f1.mean(axis=(0, 1))[2] > 150

        t0 = worker.get_latest_telemetry("cam-0")
        t1 = worker.get_latest_telemetry(mobile_cam.camera_id)
        assert t0.camera_id == "cam-0"
        assert t1.camera_id == mobile_cam.camera_id
    finally:
        worker.stop()


def test_worker_enforces_max_active_cameras_auth_and_cleanup(
    test_settings: Any,
) -> None:
    from app.core.config import BACKEND_DIR
    from app.core.rules_loader import load_waste_rules
    from app.schemas.vision import CameraCreateRequest, CameraPatchRequest
    from app.vision.worker import VisionWorker

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    cfg = test_settings.model_copy(
        update={"vision_mock_mode": True, "target_fps": 20, "max_active_cameras": 2}
    )
    worker = VisionWorker(settings=cfg, rules=rules)
    worker.start()
    try:
        cams = worker.list_cameras()
        assert len(cams) == 1 and cams[0].camera_id == "cam-0" and cams[0].is_primary

        cam2 = worker.add_camera(
            CameraCreateRequest(
                label="Celular 1",
                source_type="mobile_push",
                enabled=True,
            )
        )
        assert cam2.ingest_token is not None

        # Wrong token rejected
        with pytest.raises(PermissionError):
            worker.ingest_mobile_frame(cam2.camera_id, "bad-token", _make_jpeg_bytes())

        # Exceeding max_active_cameras=2 with enabled=True rejected
        with pytest.raises(ValueError, match="maximum|límite|active"):
            worker.add_camera(
                CameraCreateRequest(
                    label="Celular Extra",
                    source_type="mobile_push",
                    enabled=True,
                )
            )

        # Disabled camera allowed even when active limit is reached
        cam3 = worker.add_camera(
            CameraCreateRequest(
                label="Mock Espera",
                source_type="mock",
                enabled=False,
            )
        )
        assert cam3.enabled is False

        # Switch primary and remove old camera cleanly
        updated = worker.update_camera(
            cam2.camera_id, CameraPatchRequest(set_primary=True, label="Celular Principal")
        )
        assert updated.is_primary is True
        assert updated.label == "Celular Principal"
        assert worker.get_status().primary_camera_id == cam2.camera_id

        worker.remove_camera(cam3.camera_id)
        worker.remove_camera("cam-0")
        assert len(worker.list_cameras()) == 1

        # Cannot remove the last remaining camera
        with pytest.raises(ValueError):
            worker.remove_camera(cam2.camera_id)
    finally:
        worker.stop()


def test_api_multicamera_crud_network_info_and_per_camera_streams(
    client: Any,
) -> None:
    list_res = client.get("/api/vision/cameras")
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["primary_camera_id"] == "cam-0"
    assert len(body["cameras"]) == 1

    net_res = client.get("/api/vision/network-info")
    assert net_res.status_code == 200
    net_body = net_res.json()
    assert isinstance(net_body["lan_ips"], list)
    assert net_body["frontend_port"] == 3000
    assert net_body["backend_port"] == 8000

    # Rejects public IP stream URL
    bad_ip = client.post(
        "/api/vision/cameras",
        json={
            "label": "IP Invalida",
            "source_type": "ip_stream",
            "stream_url": "http://8.8.8.8:8080/video",
        },
    )
    assert bad_ip.status_code in (400, 422)

    # Create mobile_push camera
    create_res = client.post(
        "/api/vision/cameras",
        json={
            "label": "Celular Kiosco",
            "source_type": "mobile_push",
            "enabled": True,
        },
    )
    assert create_res.status_code == 201
    cam = create_res.json()
    cam_id = cam["camera_id"]
    token = cam["ingest_token"]
    assert token
    assert f"/mobile-cam/{cam_id}" in cam["mobile_cam_path"]

    # Unauthorized frame push -> 403
    bad_tok = client.post(
        f"/api/vision/cameras/{cam_id}/frame?token=wrong-token",
        content=_make_jpeg_bytes(),
        headers={"Content-Type": "image/jpeg"},
    )
    assert bad_tok.status_code == 403

    # Corrupt JPEG -> 422
    corrupt = client.post(
        f"/api/vision/cameras/{cam_id}/frame?token={token}",
        content=b"corrupt-bytes",
        headers={"Content-Type": "image/jpeg"},
    )
    assert corrupt.status_code == 422

    # Valid JPEG -> 200 and MJPEG stream serves frame
    ok_push = client.post(
        f"/api/vision/cameras/{cam_id}/frame?token={token}",
        content=_make_jpeg_bytes(640, 480, color=(30, 210, 40)),
        headers={"Content-Type": "image/jpeg"},
    )
    assert ok_push.status_code == 200
    assert ok_push.json()["camera_id"] == cam_id

    with client.stream("GET", f"/api/vision/stream?camera_id={cam_id}&max_frames=1") as s1:
        assert s1.status_code == 200
        assert b"\xff\xd8" in s1.read()

    with client.stream("GET", f"/api/vision/cameras/{cam_id}/stream?max_frames=1") as s2:
        assert s2.status_code == 200
        assert b"\xff\xd8" in s2.read()

    # Patch camera metadata
    patch_res = client.patch(
        f"/api/vision/cameras/{cam_id}",
        json={"label": "Celular Cenital", "scan_mode": "multi"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["label"] == "Celular Cenital"
    assert patch_res.json()["scan_mode"] == "multi"

    # Delete camera
    del_res = client.delete(f"/api/vision/cameras/{cam_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/vision/telemetry?camera_id={cam_id}").status_code == 404


def test_api_mobile_ws_ingest_lan_cors_and_active_learning_crop_per_camera(
    client: Any,
) -> None:
    # Verify private LAN CORS preflight works for smartphone browser
    cors_res = client.options(
        "/api/vision/cameras",
        headers={
            "Origin": "http://192.168.1.42:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_res.status_code == 200
    assert cors_res.headers.get("access-control-allow-origin") == "http://192.168.1.42:3000"

    create_res = client.post(
        "/api/vision/cameras",
        json={"label": "Celular WS", "source_type": "mobile_push"},
    )
    assert create_res.status_code == 201
    cam_id = create_res.json()["camera_id"]
    token = create_res.json()["ingest_token"]

    # Binary JPEG push over WebSocket /ws/camera/ingest/{camera_id}
    green_jpeg = _make_jpeg_bytes(640, 480, color=(10, 230, 10))
    with client.websocket_connect(
        f"/ws/camera/ingest/{cam_id}?token={token}"
    ) as ws:
        ws.send_bytes(green_jpeg)
        ack = ws.receive_json()
        assert ack["type"] == "ack"
        assert ack["camera_id"] == cam_id

    # Active Learning correction explicitly targeting the mobile camera crops its green frame
    al_res = client.post(
        "/api/active-learning/correct",
        json={
            "camera_id": cam_id,
            "original_category_id": "non_recyclable",
            "original_confidence": 0.48,
            "corrected_category_id": "organic",
            "bbox": {"x1": 0.25, "y1": 0.25, "x2": 0.75, "y2": 0.75},
        },
    )
    assert al_res.status_code == 201
    crop_name = al_res.json()["crop_filename"]
    img_res = client.get(f"/api/active-learning/images/{crop_name}")
    assert img_res.status_code == 200
    decoded = cv2.imdecode(np.frombuffer(img_res.content, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    # Green channel dominates the saved crop from the mobile camera
    mean_bgr = decoded.mean(axis=(0, 1))
    assert mean_bgr[1] > 180 and mean_bgr[0] < 60


def test_opencv_grabber_stop_does_not_release_blocked_read_and_clears_stale_frame() -> None:
    sample = np.full((240, 320, 3), (10, 20, 30), dtype=np.uint8)
    in_read = threading.Event()
    unblock_read = threading.Event()
    released_while_reading = [False]
    release_count = [0]

    class _BlockingCapture:
        def __init__(self) -> None:
            self._calls = 0
            self.opened = True

        def isOpened(self) -> bool:  # noqa: N802
            return self.opened

        def read(self) -> tuple[bool, np.ndarray | None]:
            self._calls += 1
            if self._calls == 1:
                return True, sample
            in_read.set()
            unblock_read.wait(timeout=2.0)
            return True, sample

        def release(self) -> None:
            if in_read.is_set() and not unblock_read.is_set():
                released_while_reading[0] = True
            release_count[0] += 1
            self.opened = False

    grabber = OpenCVCameraGrabber(
        source="0",
        width=640,
        height=480,
        capture_factory=lambda: _BlockingCapture(),
        retry_interval_s=0.05,
        read_sleep_s=0.005,
    )
    grabber.start()
    assert in_read.wait(timeout=2.0)

    # Call stop() while read() is blocked; must NOT call cap.release() concurrently
    grabber.stop(join_timeout_s=0.05)
    assert released_while_reading[0] is False
    # Stale frame must be cleared immediately on stop()
    frame_after_stop, ts_after_stop = grabber.get_latest_frame()
    assert frame_after_stop is None and ts_after_stop == 0.0

    # Release the blocked read; reader thread's finally block must release cap cleanly
    unblock_read.set()
    deadline = time.monotonic() + 2.0
    while release_count[0] == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert release_count[0] == 1


def test_validate_local_stream_url_blocks_unspecified_metadata_malformed_local_and_bad_port() -> None:
    for bad_url in [
        "http://0.0.0.0:8080/video",
        "http://[::]:8080/video",
        "http://169.254.169.254/latest/meta-data",
        "http://.local:8080/video",
        "http://192.168.1.5:badport/video",
        "http://192.168.1.5:8080/vi deo",
        "http://192.168.1.5:8080/video\r\nX-Injected: 1",
    ]:
        with pytest.raises(ValueError):
            validate_local_stream_url(bad_url)


def test_mobile_ingest_rejects_paused_camera_and_oversized_http_and_bad_ws(
    client: Any,
) -> None:
    create_res = client.post(
        "/api/vision/cameras",
        json={"label": "Celular Guard", "source_type": "mobile_push", "enabled": True},
    )
    assert create_res.status_code == 201
    cam_id = create_res.json()["camera_id"]
    token = create_res.json()["ingest_token"]

    # Oversized HTTP payload rejected with 413 or 422
    oversized = client.post(
        f"/api/vision/cameras/{cam_id}/frame?token={token}",
        content=b"\xff\xd8" + b"0" * (600 * 1024),
        headers={"Content-Type": "image/jpeg"},
    )
    assert oversized.status_code in (413, 422)

    # Corrupt JPEG over WS returns error message without disconnecting
    with client.websocket_connect(f"/ws/camera/ingest/{cam_id}?token={token}") as ws:
        ws.send_bytes(b"not-jpeg")
        err_msg = ws.receive_json()
        assert err_msg["type"] == "error"

    # Pausing camera clears telemetry and blocks further mobile frame ingestion
    patch_res = client.patch(
        f"/api/vision/cameras/{cam_id}", json={"enabled": False}
    )
    assert patch_res.status_code == 200
    paused_tel = client.get(f"/api/vision/telemetry?camera_id={cam_id}").json()
    assert paused_tel["detections"] == []
    assert paused_tel["fps"] == 0.0
    assert paused_tel["state"] == "camera_error"

    paused_push = client.post(
        f"/api/vision/cameras/{cam_id}/frame?token={token}",
        content=_make_jpeg_bytes(),
        headers={"Content-Type": "image/jpeg"},
    )
    assert paused_push.status_code == 409


def test_mixed_mock_mode_does_not_leak_cam0_scenario_into_mobile_camera(
    client: Any,
) -> None:
    # In test fixture, VISION_MOCK_MODE=True on cam-0
    create_res = client.post(
        "/api/vision/cameras",
        json={"label": "Celular Real", "source_type": "mobile_push", "enabled": True},
    )
    assert create_res.status_code == 201
    mob_id = create_res.json()["camera_id"]
    token = create_res.json()["ingest_token"]

    # Switch cam-0 to single_pet and push a real mobile frame
    assert (
        client.post(
            "/api/vision/mock/scenario",
            json={"scenario": "single_pet", "camera_id": "cam-0"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/vision/cameras/{mob_id}/frame?token={token}",
            content=_make_jpeg_bytes(),
            headers={"Content-Type": "image/jpeg"},
        ).status_code
        == 200
    )
    time.sleep(0.25)

    mob_tel = client.get(f"/api/vision/telemetry?camera_id={mob_id}").json()
    # cam-0's synthetic mock detections MUST NOT appear on the mobile camera
    assert mob_tel["detections"] == []


def test_detect_lan_ips_prioritizes_default_route_ahead_of_virtual_adapters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket as _socket

    from app.api.routes import vision as vision_route

    class _FakeSock:
        def __enter__(self) -> "_FakeSock":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def connect(self, addr: Any) -> None:
            del addr

        def getsockname(self) -> tuple[str, int]:
            return ("192.168.1.77", 0)

    monkeypatch.setattr(vision_route.socket, "socket", lambda *a, **kw: _FakeSock())
    monkeypatch.setattr(
        vision_route.socket,
        "getaddrinfo",
        lambda *a, **kw: [
            (_socket.AF_INET, _socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0)),
            (_socket.AF_INET, _socket.SOCK_STREAM, 6, "", ("172.24.0.1", 0)),
            (_socket.AF_INET, _socket.SOCK_STREAM, 6, "", ("192.168.1.77", 0)),
        ],
    )
    ips = vision_route._detect_lan_ipv4_addresses()
    assert ips[0] == "192.168.1.77"
    assert set(ips) == {"192.168.1.77", "10.0.0.5", "172.24.0.1"}


def test_stage2_cache_namespace_isolates_overlapping_boxes_across_cameras() -> None:
    from app.schemas.vision import NormalizedBBox
    from app.vision.material_classifier import (
        MaterialClassificationResult,
        Stage2MaterialClassifier,
    )

    clf = Stage2MaterialClassifier.__new__(Stage2MaterialClassifier)
    clf._lock = threading.Lock()
    clf._cache = []
    clf._cache_ttl_s = 5.0
    clf._stale_max_s = 10.0
    clf._async_refresh = False
    clf._executor = None
    clf._crop_padding_ratio = 0.0
    clf._prototypes = None
    clf._last_proto_version = 0

    calls: list[float] = []

    def fake_classify_image(crop_bgr: np.ndarray) -> MaterialClassificationResult:
        mean_b = float(crop_bgr.mean(axis=(0, 1))[0])
        calls.append(mean_b)
        if mean_b > 150:
            return MaterialClassificationResult(
                category_id="plastic_pet",
                raw_label="plastic",
                item_label_es="Plástico PET",
                confidence=0.95,
                category_probs={"plastic_pet": 0.95},
            )
        return MaterialClassificationResult(
            category_id="metal_cans",
            raw_label="metal",
            item_label_es="Metales y Latas",
            confidence=0.94,
            category_probs={"metal_cans": 0.94},
        )

    clf.classify_image_bgr = fake_classify_image  # type: ignore[method-assign]

    blue = np.full((240, 320, 3), (220, 10, 10), dtype=np.uint8)
    red = np.full((240, 320, 3), (10, 10, 220), dtype=np.uint8)
    bbox = NormalizedBBox(x1=0.2, y1=0.2, x2=0.8, y2=0.8)

    r0 = clf.classify_crop(blue, bbox, now=10.0, cache_namespace="cam-0")
    r1 = clf.classify_crop(red, bbox, now=10.1, cache_namespace="cam-1")
    r0_cached = clf.classify_crop(blue, bbox, now=10.2, cache_namespace="cam-0")

    assert r0 is not None and r0.category_id == "plastic_pet"
    assert r1 is not None and r1.category_id == "metal_cans"
    assert r0_cached is not None and r0_cached.category_id == "plastic_pet"
    assert len(calls) == 2  # cam-0 hit cache on 2nd call, cam-1 did NOT get cam-0's cache


def test_kiosk_ws_multi_camera_hydration_order_and_cameras_updated(
    client: Any,
) -> None:
    create_res = client.post(
        "/api/vision/cameras",
        json={"label": "Mock Secundaria", "source_type": "mock", "enabled": True},
    )
    assert create_res.status_code == 201
    cam2_id = create_res.json()["camera_id"]

    with client.websocket_connect("/ws/kiosk") as ws:
        m1 = ws.receive_json()
        assert m1["type"] == "frame_telemetry"
        assert m1["camera_id"] == "cam-0"

        seen_cam2_tel = False
        seen_roster = False
        for _ in range(10):
            msg = ws.receive_json()
            if msg.get("type") == "frame_telemetry" and msg.get("camera_id") == cam2_id:
                seen_cam2_tel = True
            elif msg.get("type") == "cameras_updated":
                ids = {c["camera_id"] for c in msg["cameras"]}
                if {"cam-0", cam2_id}.issubset(ids):
                    seen_roster = True
            if seen_cam2_tel and seen_roster:
                break

        assert seen_cam2_tel is True
        assert seen_roster is True


def test_resize_frame_preserves_aspect_ratio_with_center_crop() -> None:
    from app.vision.camera_sources import _resize_frame

    # 16:9 widescreen frame (like Iriun 2560x1440 scaled 1:4 -> 640x360) with distinct left/right bars and white center square
    wide = np.zeros((360, 640, 3), dtype=np.uint8)
    wide[:, :80] = (0, 0, 255)    # Red left margin (outside 4:3 center crop)
    wide[:, -80:] = (255, 0, 0)   # Blue right margin (outside 4:3 center crop)
    wide[90:270, 230:410] = (255, 255, 255)  # Exact 180x180 square in center

    out = _resize_frame(wide, 640, 480)
    assert out.shape == (480, 640, 3)
    # Sidebars cropped away cleanly; center white box remains a true 1:1 square (240x240)
    mask = out[:, :, 1] > 200
    ys, xs = np.where(mask)
    assert ys.size > 0 and xs.size > 0
    box_h = int(ys.max() - ys.min() + 1)
    box_w = int(xs.max() - xs.min() + 1)
    assert abs(box_w - box_h) <= 4, f"Expected aspect-preserving square, got {box_w}x{box_h}"
    # Red/blue margins outside 4:3 crop must not appear
    assert int(out[:, 2, 2].max()) < 20
    assert int(out[:, -3, 0].max()) < 20


def test_discover_usb_cameras_uses_mf_enumerator_names_and_skips_broken_indices() -> None:
    mf_devices = [
        (0, "Iriun Webcam #3"),
        (2, "HP Wide Vision HD Camera"),
        (4, "Iriun Webcam"),
    ]
    probe_calls: list[int] = []

    def fail_if_probed(idx: int) -> Any:
        probe_calls.append(idx)
        return None

    found = discover_usb_cameras(
        active_indices={2},
        active_keys={(2, "msmf")},
        max_index=6,
        probe_factory=fail_if_probed,
        mf_enumerator=lambda: mf_devices,
    )
    assert probe_calls == [], "Fast MF enumeration should not probe broken DirectShow indices"
    # Physical camera sorts first, then primary virtual camera (without #N suffix), then numbered slots
    assert [c.index for c in found] == [2, 4, 0]
    by_idx = {c.index: c for c in found}
    assert by_idx[2].label == "HP Wide Vision HD Camera"
    assert by_idx[2].in_use is True
    assert by_idx[2].backend == "msmf"
    assert by_idx[2].is_virtual is False
    assert by_idx[4].label == "Iriun Webcam"
    assert by_idx[4].in_use is False
    assert by_idx[4].backend == "msmf"
    assert by_idx[4].is_virtual is True


def test_opencv_grabber_black_frame_reopens_with_fallback_backend() -> None:
    black = np.zeros((480, 640, 3), dtype=np.uint8)
    real = np.full((480, 640, 3), (40, 180, 90), dtype=np.uint8)
    attempts = [0]

    class _BlackCap:
        def __init__(self) -> None:
            self.opened = True

        def isOpened(self) -> bool:
            return self.opened

        def read(self) -> tuple[bool, np.ndarray]:
            return True, black.copy()

        def release(self) -> None:
            self.opened = False

    class _GoodCap:
        def __init__(self) -> None:
            self.opened = True

        def isOpened(self) -> bool:
            return self.opened

        def read(self) -> tuple[bool, np.ndarray]:
            return True, real.copy()

        def release(self) -> None:
            self.opened = False

    def factory() -> Any:
        attempts[0] += 1
        return _BlackCap() if attempts[0] == 1 else _GoodCap()

    grabber = OpenCVCameraGrabber(
        2,
        capture_backend="dshow",
        capture_factory=factory,
        retry_interval_s=0.02,
        read_sleep_s=0.005,
        black_frame_reopen_threshold=4,
    )
    grabber.start()
    try:
        deadline = time.monotonic() + 2.0
        recovered = False
        while time.monotonic() < deadline:
            frame, _ = grabber.get_latest_frame()
            if frame is not None and int(frame.max()) > 50:
                recovered = True
                break
            time.sleep(0.02)
        assert recovered is True, "Grabber should reopen and recover after consecutive black frames"
        assert attempts[0] >= 2
    finally:
        grabber.stop()


def test_api_capture_backend_network_options_and_mobile_cam_live_page(
    client: Any, monkeypatch: Any
) -> None:
    from app.api.routes import vision as vision_route

    monkeypatch.setattr(
        vision_route,
        "_detect_lan_interfaces",
        lambda: [
            ("10.0.33.135", "Wi-Fi", False),
            ("192.168.137.1", "Hotspot móvil Windows", True),
        ],
    )
    monkeypatch.setattr(vision_route, "_is_https_mobile_server_active", lambda: True)

    net_res = client.get("/api/vision/network-info")
    assert net_res.status_code == 200
    net_data = net_res.json()
    assert net_data["https_active"] is True
    assert net_data["https_port"] == 8443
    assert len(net_data["origin_options"]) >= 2
    # Hotspot HTTPS single-origin option must be prioritized first for campus Wi-Fi safety
    first_opt = net_data["origin_options"][0]
    assert first_opt["url"] == "https://192.168.137.1:8443"
    assert first_opt["is_hotspot"] is True
    assert first_opt["protocol"] == "https"

    # Create a mobile camera and verify same-origin /mobile-cam-live/{camera_id} HTML page
    create_res = client.post(
        "/api/vision/cameras",
        json={"label": "Celular HTTPS", "source_type": "mobile_push"},
    )
    assert create_res.status_code == 201
    cam = create_res.json()
    live_res = client.get(
        f"/mobile-cam-live/{cam['camera_id']}?token={cam['ingest_token']}"
    )
    assert live_res.status_code == 200
    assert "text/html" in live_res.headers.get("content-type", "")
    assert "/ws/camera/ingest/" in live_res.text
    assert cam["camera_id"] in live_res.text


def test_decoupled_mjpeg_jpeg_stream_delivers_high_fps_despite_slow_ai_detector() -> None:
    """Video frames must update at 20-30 FPS even if AI inference takes 400 ms."""
    from app.core.config import BACKEND_DIR, Settings
    from app.core.rules_loader import load_waste_rules
    from app.vision.base import VisionDetector
    from app.vision.worker import VisionWorker

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")

    class _SlowDetector(VisionDetector):
        @property
        def mode_name(self) -> Any:
            return "hybrid_onnx"

        def detect(self, frame_bgr: np.ndarray) -> list[Any]:
            time.sleep(0.40)
            return []

    class _FastCapture:
        def __init__(self) -> None:
            self.opened = True
            self.counter = 0

        def isOpened(self) -> bool:
            return self.opened

        def read(self) -> tuple[bool, np.ndarray]:
            self.counter += 1
            frame = np.full(
                (480, 640, 3),
                (self.counter % 250, (self.counter * 7) % 250, 90),
                dtype=np.uint8,
            )
            cv2.putText(
                frame,
                f"F{self.counter}",
                (40, 240),
                cv2.FONT_HERSHEY_SIMPLEX,
                2.0,
                (255, 255, 255),
                3,
            )
            return True, frame

        def release(self) -> None:
            self.opened = False

    settings = Settings(
        ecovision_env="test",
        vision_mock_mode=False,
        vision_autostart=False,
        target_fps=12,
        stream_fps=25,
    )
    worker = VisionWorker(
        settings=settings,
        rules=rules,
        detector=_SlowDetector(),
        capture_factory=_FastCapture,
    )
    worker.start()
    try:
        # Let grabber warm up briefly
        time.sleep(0.15)
        distinct_jpegs: set[bytes] = set()
        t_end = time.monotonic() + 0.65
        while time.monotonic() < t_end:
            jpg = worker.get_latest_jpeg("cam-0")
            if jpg:
                distinct_jpegs.add(jpg)
            time.sleep(0.03)
        # With a 400ms AI detector, coupled architecture yields only 1-2 frames;
        # decoupled video pipeline must yield >= 10 distinct frames in 0.65s!
        assert len(distinct_jpegs) >= 10, (
            f"Expected >= 10 distinct live JPEG frames in 0.65s despite 400ms AI, got {len(distinct_jpegs)}"
        )
    finally:
        worker.stop()


def test_stage2_non_blocking_cold_miss_returns_immediately_and_populates_cache() -> None:
    from concurrent.futures import ThreadPoolExecutor

    from app.schemas.vision import NormalizedBBox
    from app.vision.material_classifier import (
        MaterialClassificationResult,
        Stage2MaterialClassifier,
    )

    clf = Stage2MaterialClassifier.__new__(Stage2MaterialClassifier)
    clf._lock = threading.Lock()
    clf._cache = []
    clf._refresh_inflight_ns = set()
    clf._cache_ttl_s = 0.7
    clf._stale_max_s = 2.2
    clf._async_refresh = True
    clf._non_blocking_cold_miss = True
    clf._executor = ThreadPoolExecutor(max_workers=1)
    clf._crop_padding_ratio = 0.0
    clf._prototypes = None
    clf._last_proto_version = 0

    def slow_classify(_crop: np.ndarray) -> MaterialClassificationResult:
        time.sleep(0.12)
        return MaterialClassificationResult(
            category_id="plastic_pet",
            raw_label="plastic",
            item_label_es="Botella PET",
            confidence=0.95,
            category_probs={"plastic_pet": 0.95},
        )

    clf.classify_image_bgr = slow_classify  # type: ignore[method-assign]
    frame = np.full((240, 320, 3), (80, 120, 160), dtype=np.uint8)
    bbox = NormalizedBBox(x1=0.2, y1=0.2, x2=0.8, y2=0.8)

    try:
        t0 = time.perf_counter()
        first = clf.classify_crop(frame, bbox, cache_namespace="cam-0")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert first is None
        assert elapsed_ms < 30.0, f"Cold miss blocked for {elapsed_ms:.1f}ms instead of async!"

        # Poll briefly until background worker populates cache
        cached = None
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            cached = clf.classify_crop(frame, bbox, cache_namespace="cam-0")
            if cached is not None:
                break
            time.sleep(0.02)
        assert cached is not None
        assert cached.category_id == "plastic_pet"
    finally:
        clf.close()


def test_direct_onnx_yolo_runner_runs_fast_with_bounded_threads() -> None:
    from app.core.config import get_settings
    from app.vision.yolo_detector import DirectOnnxYoloRunner

    model_path = get_settings().resolved_waste_det_model_path
    if not model_path.exists():
        pytest.skip("ecovision_waste_det_256.onnx not built in this environment")

    runner = DirectOnnxYoloRunner(model_path, imgsz=256, cpu_threads=4)
    img = np.zeros((360, 440, 3), dtype=np.uint8)
    # Warm-up
    _ = runner.predict(img, conf=0.25, iou=0.45)
    t0 = time.perf_counter()
    boxes = runner.predict(img, conf=0.25, iou=0.45)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert isinstance(boxes, list)
    assert runner.names.get(0) == "organic"
    assert dt_ms < 200.0, f"DirectOnnxYoloRunner unexpectedly slow: {dt_ms:.1f}ms"


