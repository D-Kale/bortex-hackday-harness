from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import cv2
import numpy as np

from app.core.config import Settings
from app.schemas.rules import ScanMode, WasteRulesConfig
from app.schemas.vision import (
    CameraConnectionState,
    CameraCreateRequest,
    CameraPatchRequest,
    CameraSourceType,
    CameraSummaryRead,
    CaptureBackend,
    DetectionState,
    DiscoveredUsbCamera,
    FrameTelemetryMessage,
    MockScenarioName,
    NormalizedBBox,
    TrackedDetection,
    VisionMode,
    VisionStatusRead,
    utc_iso_now,
)
from app.vision.base import FrameCapture, VisionDetector
from app.vision.camera_sources import (
    BaseCameraGrabber,
    MockCameraGrabber,
    MobilePushGrabber,
    OpenCVCameraGrabber,
    discover_usb_cameras,
    validate_local_stream_url,
)
from app.vision.mock_detector import MockVisionDetector
from app.vision.tracker import MultiObjectStabilizer
from app.vision.yolo_detector import YOLODetector

logger = logging.getLogger(__name__)

TelemetryCallback = Callable[[FrameTelemetryMessage], None]
BatchConfirmedCallback = Callable[
    [list[TrackedDetection], str, np.ndarray], None
]
CameraBatchConfirmedCallback = Callable[
    [str, str, list[TrackedDetection], str, np.ndarray], None
]
CamerasChangedCallback = Callable[[list[CameraSummaryRead], str], None]


def _render_status_frame(
    width: int, height: int, title: str, subtitle: str
) -> np.ndarray:
    frame = np.full((height, width, 3), (24, 28, 36), dtype=np.uint8)
    cv2.rectangle(frame, (24, 24), (width - 24, height - 24), (71, 85, 105), 2)
    cv2.putText(
        frame,
        title,
        (48, height // 2 - 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.85,
        (248, 250, 252),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        subtitle,
        (48, height // 2 + 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (148, 163, 184),
        1,
        cv2.LINE_AA,
    )
    return frame


def _encode_jpeg(frame_bgr: np.ndarray, quality: int = 70) -> bytes:
    ok, buf = cv2.imencode(
        ".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality]
    )
    if not ok:
        return b""
    return buf.tobytes()


def _prefix_tracked(
    camera_id: str, detections: list[TrackedDetection]
) -> list[TrackedDetection]:
    prefix = f"{camera_id}:"
    return [
        det
        if det.track_id.startswith(prefix)
        else det.model_copy(update={"track_id": f"{prefix}{det.track_id}"})
        for det in detections
    ]


@dataclass
class _CameraSlot:
    camera_id: str
    label: str
    source_type: CameraSourceType
    source_ref: str
    enabled: bool
    grabber: BaseCameraGrabber
    stabilizer: MultiObjectStabilizer
    scan_mode: ScanMode
    latest_frame_bgr: np.ndarray
    latest_jpeg: bytes
    latest_telemetry: FrameTelemetryMessage
    usb_index: int | None = None
    capture_backend: CaptureBackend = "auto"
    ingest_token: str | None = None
    fps_ema: float = 0.0
    ai_fps_ema: float = 0.0
    last_jpeg_seq: int = -1
    last_inferred_seq: int = -1
    last_tick: float = field(default_factory=time.monotonic)
    last_state: DetectionState = "idle"
    last_idle_broadcast_at: float = 0.0
    camera_connected: bool = False


class VisionWorker:
    """
    Multi-camera Edge AI vision orchestrator (ADR-011, Rules 8 & 10).

    Shares a single CPU-bounded VisionDetector instance in RAM across up to
    MAX_ACTIVE_CAMERAS concurrent sources (USB webcams, local IP streams,
    smartphone browser push feeds, or deterministic mock feeds), while giving
    each camera an isolated non-blocking grabber and independent stabilizer.
    Preserves full backward compatibility for the primary camera (`cam-0`).
    """

    def __init__(
        self,
        settings: Settings,
        rules: WasteRulesConfig,
        *,
        detector: VisionDetector | None = None,
        capture_factory: Callable[[], FrameCapture | None] | None = None,
        on_telemetry: TelemetryCallback | None = None,
        on_batch_confirmed: BatchConfirmedCallback | None = None,
        on_camera_batch_confirmed: CameraBatchConfirmedCallback | None = None,
        on_cameras_changed: CamerasChangedCallback | None = None,
        default_team_code: str = "VIS",
    ) -> None:
        self._settings = settings
        self._rules = rules
        self._detector_override = detector
        self._capture_factory = capture_factory
        self._on_telemetry = on_telemetry
        self._on_batch_confirmed = on_batch_confirmed
        self._on_camera_batch_confirmed = on_camera_batch_confirmed
        self._on_cameras_changed = on_cameras_changed

        self._detector: VisionDetector | None = None
        self._cameras: dict[str, _CameraSlot] = {}
        self._primary_camera_id: str = "cam-0"
        self._camera_seq: int = 1

        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._running = False
        self._active_team_code = default_team_code
        self._scan_mode: ScanMode = rules.station_defaults.default_scan_mode
        self._roi_box: tuple[float, float, float, float] | None = (
            rules.vision_precision.roi_box
            if rules.vision_precision.roi_enabled
            else None
        )
        self._inference_ms_ema = 0.0

        placeholder = _render_status_frame(
            settings.frame_width,
            settings.frame_height,
            "EcoVision Edge AI",
            "Inicializando motor de vision local...",
        )
        self._placeholder_bgr = placeholder
        self._placeholder_jpeg = _encode_jpeg(placeholder, quality=70)
        self._initial_telemetry = FrameTelemetryMessage(
            camera_id="cam-0",
            camera_label="Cámara Principal",
            vision_mode="not_initialized",
            fps=0.0,
            state="idle",
            active_team_code=default_team_code,
            scan_mode=self._scan_mode,
            roi_box=self._roi_box,
            detections=[],
            multi_object_detected=False,
            distinct_categories_count=0,
        )

    @property
    def vision_mode(self) -> VisionMode:
        with self._lock:
            if self._detector is None:
                return "not_initialized"
            return self._detector.mode_name

    @property
    def is_mock_mode(self) -> bool:
        with self._lock:
            return isinstance(self._detector, MockVisionDetector)

    def is_slot_mock(self, camera_id: str | None = None) -> bool:
        with self._lock:
            target_id = camera_id or self._primary_camera_id
            slot = self._cameras.get(target_id)
            if slot is None:
                return isinstance(self._detector, MockVisionDetector)
            return slot.source_type == "mock"

    @property
    def camera_connected(self) -> bool:
        with self._lock:
            return any(slot.camera_connected for slot in self._cameras.values())

    @property
    def active_fps(self) -> float:
        with self._lock:
            primary = self._cameras.get(self._primary_camera_id)
            if primary is not None:
                return round(primary.fps_ema, 2)
            return 0.0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return

        detector = self._build_detector()
        self._detector = detector
        self._stop_event.clear()
        self._wake_event.clear()

        with self._lock:
            self._cameras.clear()
            self._primary_camera_id = "cam-0"
            self._camera_seq = 1
            self._running = True

            primary_slot = self._create_primary_slot_locked(detector)
            self._cameras[primary_slot.camera_id] = primary_slot

            if not isinstance(detector, MockVisionDetector):
                for extra_idx in self._settings.additional_camera_indices:
                    if len(self._cameras) >= self._settings.max_active_cameras:
                        break
                    slot = self._build_slot_locked(
                        camera_id=f"cam-{self._camera_seq}",
                        label=f"Cámara USB #{extra_idx}",
                        source_type="usb",
                        source_ref=str(extra_idx),
                        enabled=True,
                        usb_index=extra_idx,
                        grabber=OpenCVCameraGrabber(
                            extra_idx,
                            width=self._settings.frame_width,
                            height=self._settings.frame_height,
                        ),
                        vision_mode=detector.mode_name,
                    )
                    self._camera_seq += 1
                    self._cameras[slot.camera_id] = slot

            slots_to_start = list(self._cameras.values())

        for slot in slots_to_start:
            if slot.enabled:
                slot.grabber.start()

        self._thread = threading.Thread(
            target=self._run_loop,
            name="ecovision-vision-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "VisionWorker started (mode=%s, cameras=%d, target_fps=%d, resolution=%dx%d)",
            detector.mode_name,
            len(slots_to_start),
            self._settings.target_fps,
            self._settings.frame_width,
            self._settings.frame_height,
        )

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)

        with self._lock:
            slots = list(self._cameras.values())
            self._running = False
            for slot in slots:
                slot.camera_connected = False
                slot.fps_ema = 0.0

        for slot in slots:
            try:
                slot.grabber.stop()
            except Exception as exc:
                logger.warning(
                    "Error stopping camera grabber %s: %s", slot.camera_id, exc
                )

        if self._detector is not None:
            try:
                self._detector.close()
            except Exception as exc:
                logger.warning("Error closing vision detector: %s", exc)
        logger.info("VisionWorker stopped cleanly")

    def set_on_batch_confirmed(
        self, callback: BatchConfirmedCallback | None
    ) -> None:
        """Allow Phase 3 telemetry service to attach batch confirmation handler."""
        self._on_batch_confirmed = callback

    def set_on_camera_batch_confirmed(
        self, callback: CameraBatchConfirmedCallback | None
    ) -> None:
        """Attach camera-aware batch confirmation handler (Phase 6)."""
        self._on_camera_batch_confirmed = callback

    def set_on_cameras_changed(
        self, callback: CamerasChangedCallback | None
    ) -> None:
        """Attach camera topology update handler for /ws/kiosk broadcasts."""
        self._on_cameras_changed = callback

    def set_active_team(self, team_code: str) -> None:
        clean = team_code.strip().upper()
        if not clean:
            return
        with self._lock:
            self._active_team_code = clean[:24]
        self._wake_event.set()

    @property
    def scan_mode(self) -> ScanMode:
        with self._lock:
            return self._scan_mode

    def set_scan_mode(
        self, mode: ScanMode, camera_id: str | None = None
    ) -> ScanMode:
        with self._lock:
            if camera_id is None:
                self._scan_mode = mode
                for slot in self._cameras.values():
                    slot.scan_mode = mode
                    slot.stabilizer.set_scan_mode(mode)
                if isinstance(self._detector, YOLODetector):
                    self._detector.set_scan_mode(mode)
            else:
                slot = self._resolve_slot_locked(camera_id)
                slot.scan_mode = mode
                slot.stabilizer.set_scan_mode(mode)
                if slot.camera_id == self._primary_camera_id:
                    self._scan_mode = mode
        self._wake_event.set()
        return mode

    def extract_crop_embedding(self, crop_bgr: np.ndarray) -> np.ndarray | None:
        """Extract 768-D semantic embedding when hybrid Dual-Output Stage-2 is active."""
        with self._lock:
            detector = self._detector
        if isinstance(detector, YOLODetector):
            return detector.extract_crop_embedding(crop_bgr)
        return None

    def set_mock_scenario(
        self, scenario: MockScenarioName, camera_id: str | None = None
    ) -> MockScenarioName:
        with self._lock:
            slot = self._resolve_slot_locked(camera_id)
            if isinstance(slot.grabber, MockCameraGrabber):
                slot.grabber.set_scenario(scenario)
                if scenario == "multi_can_napkin":
                    slot.scan_mode = "multi"
                    slot.stabilizer.set_scan_mode("multi")
                    if slot.camera_id == self._primary_camera_id:
                        self._scan_mode = "multi"
                slot.stabilizer.reset()
            else:
                raise RuntimeError("MOCK_MODE_DISABLED")
        self._wake_event.set()
        return scenario

    # --- Multi-camera management API (Phase 6) ---

    def list_cameras(self) -> list[CameraSummaryRead]:
        with self._lock:
            return [
                self._slot_to_summary_locked(slot)
                for slot in self._cameras.values()
            ]

    def get_primary_camera_id(self) -> str:
        with self._lock:
            return self._primary_camera_id

    def discover_usb_cameras(self, max_index: int = 6) -> list[DiscoveredUsbCamera]:
        with self._lock:
            active_usb = {
                slot.usb_index
                for slot in self._cameras.values()
                if slot.source_type == "usb" and slot.usb_index is not None
            }
            active_keys = {
                (slot.usb_index, slot.capture_backend)
                for slot in self._cameras.values()
                if slot.source_type == "usb" and slot.usb_index is not None
            }
            active_labels = {
                slot.label
                for slot in self._cameras.values()
                if slot.source_type == "usb"
            }
        found = discover_usb_cameras(
            active_indices=active_usb,
            active_keys=active_keys,
            active_labels=active_labels,
            max_index=max_index,
        )
        return [DiscoveredUsbCamera.model_validate(item) for item in found]

    def add_camera(self, req: CameraCreateRequest) -> CameraSummaryRead:
        with self._lock:
            active_count = sum(1 for s in self._cameras.values() if s.enabled)
            if req.enabled and active_count >= self._settings.max_active_cameras:
                raise ValueError(
                    f"Maximum active cameras limit reached ({self._settings.max_active_cameras})"
                )

            capture_backend: CaptureBackend = "auto"
            if req.source_type == "usb":
                assert req.usb_index is not None
                capture_backend = req.capture_backend
                for existing in self._cameras.values():
                    if (
                        existing.source_type == "usb"
                        and existing.usb_index == req.usb_index
                        and existing.capture_backend == capture_backend
                    ):
                        raise ValueError(
                            f"USB camera index {req.usb_index} ({capture_backend}) is already registered"
                        )
                cam_id = f"cam-usb-{self._camera_seq}"
                grabber: BaseCameraGrabber = OpenCVCameraGrabber(
                    req.usb_index,
                    width=self._settings.frame_width,
                    height=self._settings.frame_height,
                    capture_backend=capture_backend,
                )
                source_ref = (
                    f"{req.usb_index}:{capture_backend}"
                    if capture_backend != "auto"
                    else str(req.usb_index)
                )
                usb_index: int | None = req.usb_index
                ingest_token: str | None = None

            elif req.source_type == "ip_stream":
                assert req.stream_url is not None
                safe_url = validate_local_stream_url(req.stream_url)
                cam_id = f"cam-ip-{self._camera_seq}"
                grabber = OpenCVCameraGrabber(
                    safe_url,
                    width=self._settings.frame_width,
                    height=self._settings.frame_height,
                )
                source_ref = safe_url
                usb_index = None
                ingest_token = None

            elif req.source_type == "mobile_push":
                cam_id = f"cam-mob-{self._camera_seq}"
                grabber = MobilePushGrabber(
                    width=self._settings.frame_width,
                    height=self._settings.frame_height,
                    max_bytes=self._settings.mobile_frame_max_bytes,
                )
                source_ref = "mobile_browser"
                usb_index = None
                ingest_token = secrets.token_urlsafe(12)

            else:  # mock
                cam_id = f"cam-mock-{self._camera_seq}"
                mock_det = MockVisionDetector(
                    self._rules,
                    width=self._settings.frame_width,
                    height=self._settings.frame_height,
                    initial_scenario=req.mock_scenario or "idle",
                )
                grabber = MockCameraGrabber(mock_det)
                source_ref = req.mock_scenario or "idle"
                usb_index = None
                ingest_token = None

            self._camera_seq += 1
            mode = (
                "mock"
                if req.source_type == "mock"
                else (
                    self._detector.mode_name
                    if self._detector is not None
                    else "not_initialized"
                )
            )
            slot = self._build_slot_locked(
                camera_id=cam_id,
                label=req.label.strip(),
                source_type=req.source_type,
                source_ref=source_ref,
                enabled=req.enabled,
                usb_index=usb_index,
                capture_backend=capture_backend,
                ingest_token=ingest_token,
                grabber=grabber,
                vision_mode=mode,
            )
            self._cameras[cam_id] = slot
            if req.set_primary:
                self._primary_camera_id = cam_id
            summary = self._slot_to_summary_locked(slot)

        if slot.enabled and self._running:
            slot.grabber.start()
        self._wake_event.set()
        self._notify_cameras_changed()
        return summary

    def update_camera(
        self, camera_id: str, patch: CameraPatchRequest
    ) -> CameraSummaryRead:
        start_grabber: BaseCameraGrabber | None = None
        stop_grabber: BaseCameraGrabber | None = None
        paused_telemetry: FrameTelemetryMessage | None = None
        paused_slot: _CameraSlot | None = None

        with self._lock:
            slot = self._resolve_slot_locked(camera_id)

            if patch.enabled is True and not slot.enabled:
                active_count = sum(1 for s in self._cameras.values() if s.enabled)
                if active_count >= self._settings.max_active_cameras:
                    raise ValueError(
                        f"Maximum active cameras limit reached ({self._settings.max_active_cameras})"
                    )
                slot.enabled = True
                start_grabber = slot.grabber
            elif patch.enabled is False and slot.enabled:
                slot.enabled = False
                slot.camera_connected = False
                slot.fps_ema = 0.0
                slot.stabilizer.reset()
                paused_frame = _render_status_frame(
                    self._settings.frame_width,
                    self._settings.frame_height,
                    f"{slot.label} (Pausada)",
                    "Activa la camara desde el panel de camaras para reanudar",
                )
                paused_jpeg = _encode_jpeg(paused_frame, quality=70)
                slot.latest_frame_bgr = paused_frame
                if paused_jpeg:
                    slot.latest_jpeg = paused_jpeg
                slot.latest_telemetry = slot.latest_telemetry.model_copy(
                    update={
                        "timestamp": utc_iso_now(),
                        "fps": 0.0,
                        "state": "camera_error",
                        "detections": [],
                        "multi_object_detected": False,
                        "distinct_categories_count": 0,
                    }
                )
                paused_telemetry = slot.latest_telemetry
                paused_slot = slot
                stop_grabber = slot.grabber

            if patch.label is not None and patch.label.strip():
                slot.label = patch.label.strip()
                slot.latest_telemetry = slot.latest_telemetry.model_copy(
                    update={"camera_label": slot.label}
                )

            if patch.scan_mode is not None:
                slot.scan_mode = patch.scan_mode
                slot.stabilizer.set_scan_mode(patch.scan_mode)

            if patch.set_primary is True:
                self._primary_camera_id = slot.camera_id
                self._scan_mode = slot.scan_mode

        if start_grabber is not None and self._running:
            start_grabber.start()
        if stop_grabber is not None:
            stop_grabber.stop()

        if paused_slot is not None and paused_telemetry is not None:
            self._emit_slot_telemetry_if_due(
                paused_slot, paused_telemetry, time.monotonic()
            )

        with self._lock:
            summary = self._slot_to_summary_locked(self._resolve_slot_locked(camera_id))

        self._wake_event.set()
        self._notify_cameras_changed()
        return summary

    def remove_camera(self, camera_id: str) -> None:
        with self._lock:
            if camera_id not in self._cameras:
                raise KeyError(f"Camera '{camera_id}' not found")
            if len(self._cameras) <= 1:
                raise ValueError("Cannot remove the last remaining camera")
            slot = self._cameras.pop(camera_id)
            if self._primary_camera_id == camera_id:
                self._primary_camera_id = next(iter(self._cameras.keys()))
                self._scan_mode = self._cameras[self._primary_camera_id].scan_mode

        try:
            slot.grabber.stop()
        except Exception as exc:
            logger.warning("Error stopping removed camera %s: %s", camera_id, exc)
        self._wake_event.set()
        self._notify_cameras_changed()

    def validate_mobile_token(self, camera_id: str, token: str) -> bool:
        with self._lock:
            slot = self._cameras.get(camera_id)
            if slot is None or slot.source_type != "mobile_push" or not slot.enabled:
                return False
            if not slot.ingest_token or not token:
                return False
            return secrets.compare_digest(slot.ingest_token, token)

    def check_mobile_ingest_allowed(self, camera_id: str, token: str) -> None:
        with self._lock:
            slot = self._cameras.get(camera_id)
            if slot is None:
                raise KeyError(f"Camera '{camera_id}' not found")
            if slot.source_type != "mobile_push" or not isinstance(
                slot.grabber, MobilePushGrabber
            ):
                raise ValueError(f"Camera '{camera_id}' is not a mobile_push source")
            if not slot.ingest_token or not token or not secrets.compare_digest(
                slot.ingest_token, token
            ):
                raise PermissionError("Invalid camera ingest token")
            if not slot.enabled:
                raise RuntimeError(f"Camera '{camera_id}' is paused")

    def ingest_mobile_frame(
        self, camera_id: str, token: str, jpeg_bytes: bytes
    ) -> FrameTelemetryMessage:
        with self._lock:
            slot = self._cameras.get(camera_id)
            if slot is None:
                raise KeyError(f"Camera '{camera_id}' not found")
            if slot.source_type != "mobile_push" or not isinstance(
                slot.grabber, MobilePushGrabber
            ):
                raise ValueError(f"Camera '{camera_id}' is not a mobile_push source")
            if not slot.ingest_token or not token or not secrets.compare_digest(
                slot.ingest_token, token
            ):
                raise PermissionError("Invalid camera ingest token")
            if not slot.enabled:
                raise RuntimeError(f"Camera '{camera_id}' is paused")
            grabber = slot.grabber

        grabber.push_jpeg(jpeg_bytes)
        frame, _ = grabber.get_latest_frame()
        if frame is not None:
            encoded = _encode_jpeg(frame, quality=70)
            with self._lock:
                live_slot = self._cameras.get(camera_id)
                if live_slot is not None and live_slot.enabled:
                    live_slot.latest_frame_bgr = frame
                    if encoded:
                        live_slot.latest_jpeg = encoded
                    live_slot.camera_connected = True
        self._wake_event.set()
        return self.get_latest_telemetry(camera_id)

    # --- Per-camera and backward-compatible getters ---

    def get_latest_jpeg_with_seq(
        self, camera_id: str | None = None
    ) -> tuple[bytes, int]:
        """
        Return the freshest camera JPEG decoupled from AI inference (20-30 FPS).
        Encodes on demand only when the grabber's frame_seq advances, sharing
        the cached JPEG across concurrent stream viewers.
        """
        with self._lock:
            if not self._cameras:
                return self._placeholder_jpeg, 0
            slot = self._resolve_slot_locked(camera_id)
            if not slot.enabled:
                return slot.latest_jpeg, slot.last_jpeg_seq
            grabber = slot.grabber
            cached_jpeg = slot.latest_jpeg
            cached_seq = slot.last_jpeg_seq

        frame, _, seq = grabber.get_latest_frame_with_seq()
        if frame is None:
            return cached_jpeg, cached_seq
        if seq == cached_seq and cached_jpeg:
            return cached_jpeg, cached_seq

        encoded = _encode_jpeg(frame, quality=68)
        if not encoded:
            return cached_jpeg, cached_seq

        with self._lock:
            live_slot = self._cameras.get(slot.camera_id)
            if live_slot is slot and live_slot.enabled:
                live_slot.latest_frame_bgr = frame
                live_slot.latest_jpeg = encoded
                live_slot.last_jpeg_seq = seq
                live_slot.camera_connected = True
                if grabber.capture_fps > 0.0:
                    live_slot.fps_ema = grabber.capture_fps
        return encoded, seq

    def get_latest_jpeg(self, camera_id: str | None = None) -> bytes:
        jpeg, _ = self.get_latest_jpeg_with_seq(camera_id=camera_id)
        return jpeg

    def get_latest_frame_bgr(self, camera_id: str | None = None) -> np.ndarray:
        with self._lock:
            if not self._cameras:
                return self._placeholder_bgr.copy()
            slot = self._resolve_slot_locked(camera_id)
            return slot.latest_frame_bgr.copy()

    def get_latest_telemetry(
        self, camera_id: str | None = None
    ) -> FrameTelemetryMessage:
        with self._lock:
            if not self._cameras:
                return self._initial_telemetry
            slot = self._resolve_slot_locked(camera_id)
            return slot.latest_telemetry

    def get_all_latest_telemetry(self) -> list[FrameTelemetryMessage]:
        with self._lock:
            if not self._cameras:
                return [self._initial_telemetry]
            return [slot.latest_telemetry for slot in self._cameras.values()]

    def get_status(self) -> VisionStatusRead:
        with self._lock:
            mode: VisionMode = (
                self._detector.mode_name
                if self._detector is not None
                else "not_initialized"
            )
            primary = self._cameras.get(self._primary_camera_id)
            mock_scenario: MockScenarioName | None = (
                primary.grabber.detector.scenario
                if primary is not None and isinstance(primary.grabber, MockCameraGrabber)
                else (
                    self._detector.scenario
                    if isinstance(self._detector, MockVisionDetector)
                    else None
                )
            )
            active_cams = sum(1 for s in self._cameras.values() if s.enabled)
            connected_cams = sum(
                1 for s in self._cameras.values() if s.camera_connected
            )
            total_tracks = sum(
                len(s.latest_telemetry.detections) for s in self._cameras.values()
            )
            return VisionStatusRead(
                running=self._running,
                mode=mode,
                camera_connected=connected_cams > 0,
                fps=round(primary.fps_ema, 2) if primary is not None else 0.0,
                ai_fps=round(primary.ai_fps_ema, 2) if primary is not None else 0.0,
                inference_ms_avg=round(self._inference_ms_ema, 2),
                resolution=f"{self._settings.frame_width}x{self._settings.frame_height}",
                active_tracks=total_tracks,
                mock_scenario=mock_scenario,
                active_team_code=self._active_team_code,
                scan_mode=primary.scan_mode if primary is not None else self._scan_mode,
                roi_box=self._roi_box,
                active_cameras=active_cams,
                connected_cameras=connected_cams,
                primary_camera_id=self._primary_camera_id,
            )

    # --- Internal helpers ---

    def _resolve_slot_locked(self, camera_id: str | None) -> _CameraSlot:
        target_id = camera_id or self._primary_camera_id
        slot = self._cameras.get(target_id)
        if slot is None:
            raise KeyError(f"Camera '{target_id}' not found")
        return slot

    def _create_primary_slot_locked(self, detector: VisionDetector) -> _CameraSlot:
        if isinstance(detector, MockVisionDetector):
            grabber: BaseCameraGrabber = MockCameraGrabber(detector)
            return self._build_slot_locked(
                camera_id="cam-0",
                label="Cámara Principal (Simulador)",
                source_type="mock",
                source_ref="idle",
                enabled=True,
                grabber=grabber,
                vision_mode=detector.mode_name,
            )

        primary_backend: CaptureBackend = "dshow" if self._capture_factory is None else "auto"
        grabber = OpenCVCameraGrabber(
            self._settings.camera_index,
            width=self._settings.frame_width,
            height=self._settings.frame_height,
            capture_backend=primary_backend,
            capture_factory=self._capture_factory,
        )
        return self._build_slot_locked(
            camera_id="cam-0",
            label=f"Cámara Principal (USB #{self._settings.camera_index})",
            source_type="usb",
            source_ref=str(self._settings.camera_index),
            enabled=True,
            usb_index=self._settings.camera_index,
            capture_backend=primary_backend,
            grabber=grabber,
            vision_mode=detector.mode_name,
        )

    def _build_slot_locked(
        self,
        *,
        camera_id: str,
        label: str,
        source_type: CameraSourceType,
        source_ref: str,
        enabled: bool,
        grabber: BaseCameraGrabber,
        vision_mode: VisionMode,
        usb_index: int | None = None,
        capture_backend: CaptureBackend = "auto",
        ingest_token: str | None = None,
    ) -> _CameraSlot:
        subtitle = (
            "Escanea el QR desde tu celular para transmitir"
            if source_type == "mobile_push"
            else "Inicializando señal de video local..."
        )
        placeholder = _render_status_frame(
            self._settings.frame_width,
            self._settings.frame_height,
            label,
            subtitle,
        )
        jpeg = _encode_jpeg(placeholder, quality=70)
        stabilizer = MultiObjectStabilizer(self._rules)
        stabilizer.set_scan_mode(self._scan_mode)
        telemetry = FrameTelemetryMessage(
            camera_id=camera_id,
            camera_label=label,
            vision_mode=vision_mode,
            fps=0.0,
            state="idle",
            active_team_code=self._active_team_code,
            scan_mode=self._scan_mode,
            roi_box=self._roi_box,
            detections=[],
            multi_object_detected=False,
            distinct_categories_count=0,
        )
        return _CameraSlot(
            camera_id=camera_id,
            label=label,
            source_type=source_type,
            source_ref=source_ref,
            enabled=enabled,
            grabber=grabber,
            stabilizer=stabilizer,
            scan_mode=self._scan_mode,
            latest_frame_bgr=placeholder,
            latest_jpeg=jpeg,
            latest_telemetry=telemetry,
            usb_index=usb_index,
            capture_backend=capture_backend,
            ingest_token=ingest_token,
        )

    def _slot_to_summary_locked(self, slot: _CameraSlot) -> CameraSummaryRead:
        status: CameraConnectionState = (
            slot.grabber.status if slot.enabled else "disconnected"
        )
        mobile_path = (
            f"/mobile-cam/{slot.camera_id}?token={slot.ingest_token}"
            if slot.source_type == "mobile_push" and slot.ingest_token
            else None
        )
        live_video_fps = (
            slot.grabber.capture_fps if slot.enabled and slot.grabber.capture_fps > 0.0 else slot.fps_ema
        )
        return CameraSummaryRead(
            camera_id=slot.camera_id,
            label=slot.label,
            source_type=slot.source_type,
            source_ref=slot.source_ref,
            enabled=slot.enabled,
            is_primary=(slot.camera_id == self._primary_camera_id),
            status=status,
            fps=round(live_video_fps, 2),
            ai_fps=round(slot.ai_fps_ema, 2),
            active_tracks=len(slot.latest_telemetry.detections),
            scan_mode=slot.scan_mode,
            last_error=slot.grabber.last_error,
            ingest_token=slot.ingest_token,
            mobile_cam_path=mobile_path,
            capture_backend=slot.capture_backend,
        )

    def _notify_cameras_changed(self) -> None:
        cb = self._on_cameras_changed
        if cb is None:
            return
        try:
            cb(self.list_cameras(), self.get_primary_camera_id())
        except Exception as exc:
            logger.debug("Cameras changed callback error: %s", exc)

    def _build_detector(self) -> VisionDetector:
        if self._detector_override is not None:
            return self._detector_override
        if self._settings.vision_mock_mode:
            return MockVisionDetector(
                self._rules,
                width=self._settings.frame_width,
                height=self._settings.frame_height,
                initial_scenario="idle",
            )
        return YOLODetector(
            self._rules,
            custom_model_path=self._settings.resolved_yolo_model_path,
            fallback_model_path=self._settings.resolved_weights_dir
            / self._settings.yolo_fallback_model,
            waste_det_model_path=self._settings.resolved_waste_det_model_path,
            waste_det_imgsz=self._settings.yolo_waste_det_imgsz,
            open_vocab_model_path=self._settings.resolved_open_vocab_model_path,
            stage2_classifier_path=self._settings.resolved_stage2_classifier_path,
            stage2_enabled=self._settings.vision_stage2_enabled,
            ecovision_head_path=self._settings.resolved_stage2_ecovision_head_path,
            ecovision_head_enabled=self._settings.stage2_ecovision_head_enabled,
            prototype_memory_path=self._settings.resolved_active_learning_prototypes_path,
            scan_mode=self._scan_mode,
            roi_enabled=self._rules.vision_precision.roi_enabled,
            imgsz=self._settings.yolo_imgsz,
            cpu_threads=self._settings.cpu_threads,
        )

    def _run_loop(self) -> None:
        base_interval = 1.0 / max(1, self._settings.target_fps)
        rr_cursor = 0

        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            with self._lock:
                active_ids = [
                    cid for cid, slot in self._cameras.items() if slot.enabled
                ]

            if not active_ids:
                self._wait_next_tick(loop_start, max(base_interval, 0.2))
                continue

            # True round-robin: process 1 active camera slot per tick so total CPU
            # stays bounded at ~TARGET_FPS inferences/s across 1..N cameras (Rule 10).
            target_id = active_ids[rr_cursor % len(active_ids)]
            rr_cursor = (rr_cursor + 1) % len(active_ids)

            with self._lock:
                slot = self._cameras.get(target_id)
                is_active = slot is not None and slot.enabled

            if is_active and slot is not None:
                self._process_slot_once(slot)

            self._wait_next_tick(loop_start, base_interval)

    def _process_slot_once(self, slot: _CameraSlot) -> None:
        with self._lock:
            if self._cameras.get(slot.camera_id) is not slot or not slot.enabled:
                return
            last_inferred_seq = slot.last_inferred_seq

        frame, _, frame_seq = slot.grabber.get_latest_frame_with_seq()
        if frame is None:
            self._handle_slot_no_frame(slot)
            return

        # Skip redundant AI inference when a low-FPS source (e.g. mobile cam) has no new frame
        if (
            frame_seq > 0
            and frame_seq == last_inferred_seq
            and not isinstance(slot.grabber, MockCameraGrabber)
        ):
            return

        # Isolate mock detectors strictly to mock slots so cam-0 mock scenarios
        # never bleed onto real USB/IP/mobile cameras (mixed mode isolation).
        slot_detector: VisionDetector | None
        if isinstance(slot.grabber, MockCameraGrabber):
            slot_detector = slot.grabber.detector
        elif isinstance(self._detector, MockVisionDetector):
            slot_detector = None
        else:
            slot_detector = self._detector

        infer_start = time.perf_counter()
        observed_boxes: list[NormalizedBBox] | None = None
        if slot_detector is None:
            raw_detections = []
            slot_vision_mode: VisionMode = "not_initialized"
        else:
            slot_vision_mode = slot_detector.mode_name
            try:
                with self._infer_lock:
                    if isinstance(slot_detector, YOLODetector):
                        with self._lock:
                            locked_bbox, processed_zones = (
                                slot.stabilizer.get_focus_hints()
                            )
                            slot_scan_mode = slot.scan_mode
                        raw_detections = slot_detector.detect(
                            frame,
                            locked_bbox=locked_bbox,
                            processed_zones=processed_zones,
                            camera_id=slot.camera_id,
                            scan_mode=slot_scan_mode,
                        )
                        observed_boxes = slot_detector.last_observed_boxes
                    else:
                        raw_detections = slot_detector.detect(frame)
            except Exception as exc:
                logger.exception(
                    "Inference error on camera %s: %s", slot.camera_id, exc
                )
                raw_detections = []
        infer_ms = (time.perf_counter() - infer_start) * 1000.0
        now = time.monotonic()
        cap_fps = slot.grabber.capture_fps

        with self._lock:
            # Re-verify slot was not removed or paused during inference
            if self._cameras.get(slot.camera_id) is not slot or not slot.enabled:
                return
            step = slot.stabilizer.update(
                raw_detections, observed_boxes=observed_boxes
            )
            active_team = self._active_team_code
            tracked_prefixed = _prefix_tracked(slot.camera_id, step.tracked)
            confirmed_prefixed = _prefix_tracked(
                slot.camera_id, step.confirmed_batch
            )

            dt = max(now - slot.last_tick, 1e-3)
            instant_ai_fps = min(1.0 / dt, float(self._settings.target_fps * 2))
            slot.last_tick = now
            slot.last_inferred_seq = frame_seq
            slot.camera_connected = True
            slot.ai_fps_ema = (
                instant_ai_fps
                if slot.ai_fps_ema == 0.0
                else 0.8 * slot.ai_fps_ema + 0.2 * instant_ai_fps
            )
            slot.fps_ema = cap_fps if cap_fps > 0.0 else slot.ai_fps_ema
            self._inference_ms_ema = (
                infer_ms
                if self._inference_ms_ema == 0.0
                else 0.8 * self._inference_ms_ema + 0.2 * infer_ms
            )
            slot.latest_frame_bgr = frame

            telemetry = FrameTelemetryMessage(
                timestamp=utc_iso_now(),
                camera_id=slot.camera_id,
                camera_label=slot.label,
                vision_mode=slot_vision_mode,
                fps=round(slot.fps_ema, 2),
                ai_fps=round(slot.ai_fps_ema, 2),
                state=step.state,
                active_team_code=active_team,
                scan_mode=slot.scan_mode,
                roi_box=self._roi_box,
                detections=tracked_prefixed,
                multi_object_detected=step.multi_object_detected,
                distinct_categories_count=step.distinct_categories_count,
            )
            slot.latest_telemetry = telemetry

        self._emit_slot_telemetry_if_due(slot, telemetry, now)

        if confirmed_prefixed:
            if self._on_camera_batch_confirmed is not None:
                try:
                    self._on_camera_batch_confirmed(
                        slot.camera_id,
                        slot.label,
                        confirmed_prefixed,
                        active_team,
                        frame.copy(),
                    )
                except Exception as exc:
                    logger.exception(
                        "Error in on_camera_batch_confirmed (%s): %s",
                        slot.camera_id,
                        exc,
                    )
            elif self._on_batch_confirmed is not None:
                try:
                    self._on_batch_confirmed(
                        confirmed_prefixed, active_team, frame.copy()
                    )
                except Exception as exc:
                    logger.exception(
                        "Error in on_batch_confirmed (%s): %s",
                        slot.camera_id,
                        exc,
                    )

    def _handle_slot_no_frame(self, slot: _CameraSlot) -> None:
        with self._lock:
            if self._cameras.get(slot.camera_id) is not slot or not slot.enabled:
                return
        if slot.source_type == "mobile_push":
            title = f"{slot.label} (Esperando celular)"
            subtitle = "Abre el enlace QR en el celular para transmitir"
            state: DetectionState = (
                "idle" if slot.grabber.status == "connecting" else "camera_error"
            )
        else:
            title = f"{slot.label}: sin senal"
            subtitle = "Conecta webcam USB, URL IP local o activa VISION_MOCK_MODE=true"
            state = "camera_error"

        error_frame = _render_status_frame(
            self._settings.frame_width,
            self._settings.frame_height,
            title,
            subtitle,
        )
        jpeg_bytes = _encode_jpeg(error_frame, quality=70)
        mode: VisionMode = (
            "not_initialized"
            if (slot.source_type != "mock" and isinstance(self._detector, MockVisionDetector))
            else self.vision_mode
        )
        now = time.monotonic()

        with self._lock:
            if self._cameras.get(slot.camera_id) is not slot or not slot.enabled:
                return
            slot.camera_connected = False
            slot.fps_ema = 0.0
            slot.latest_frame_bgr = error_frame
            if jpeg_bytes:
                slot.latest_jpeg = jpeg_bytes
            telemetry = FrameTelemetryMessage(
                timestamp=utc_iso_now(),
                camera_id=slot.camera_id,
                camera_label=slot.label,
                vision_mode=mode,
                fps=0.0,
                state=state,
                active_team_code=self._active_team_code,
                scan_mode=slot.scan_mode,
                roi_box=self._roi_box,
                detections=[],
                multi_object_detected=False,
                distinct_categories_count=0,
            )
            slot.latest_telemetry = telemetry

        self._emit_slot_telemetry_if_due(slot, telemetry, now)

    def _emit_slot_telemetry_if_due(
        self, slot: _CameraSlot, telemetry: FrameTelemetryMessage, now: float
    ) -> None:
        if self._on_telemetry is None:
            return
        state_changed = telemetry.state != slot.last_state
        is_idle = telemetry.state in ("idle", "camera_error") and not telemetry.detections
        if (
            is_idle
            and not state_changed
            and (now - slot.last_idle_broadcast_at) < 0.5
        ):
            return
        slot.last_state = telemetry.state
        if is_idle:
            slot.last_idle_broadcast_at = now
        try:
            self._on_telemetry(telemetry)
        except Exception as exc:
            logger.debug(
                "Telemetry broadcast callback error (%s): %s", slot.camera_id, exc
            )

    def _wait_next_tick(self, loop_start: float, interval: float) -> None:
        elapsed = time.monotonic() - loop_start
        remaining = max(0.005, interval - elapsed)
        self._wake_event.wait(timeout=remaining)
        self._wake_event.clear()
