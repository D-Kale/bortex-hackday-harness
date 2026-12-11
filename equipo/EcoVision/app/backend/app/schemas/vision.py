from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.rules import ScanMode, WasteCategoryId

VisionMode = Literal[
    "not_initialized",
    "hybrid_onnx",
    "open_vocab_onnx",
    "yolo_cpu",
    "yolo_onnx",
    "coco_fallback",
    "mock",
]

DetectionState = Literal[
    "idle",
    "scanning",
    "stabilizing",
    "low_confidence",
    "confirmed",
    "cooldown",
    "camera_error",
]

MockScenarioName = Literal[
    "idle",
    "single_pet",
    "multi_can_napkin",
    "low_confidence",
    "organic_apple",
    "paper_box",
]

CameraSourceType = Literal["usb", "ip_stream", "mobile_push", "mock"]
CaptureBackend = Literal["auto", "msmf", "dshow"]

CameraConnectionState = Literal[
    "connecting",
    "connected",
    "disconnected",
    "error",
    "mock",
]


def utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class NormalizedBBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> NormalizedBBox:
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError(
                f"Invalid bounding box coordinates: ({self.x1}, {self.y1}, {self.x2}, {self.y2})"
            )
        return self

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)


class RawDetection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: WasteCategoryId
    raw_label: str = Field(min_length=1, max_length=64)
    detected_item_es: str = Field(default="", max_length=96)
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: NormalizedBBox


class TrackedDetection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_id: str
    display_index: int = Field(ge=1, le=8)
    category_id: WasteCategoryId
    raw_label: str
    detected_item_es: str = Field(default="", max_length=96)
    confidence: float = Field(ge=0.0, le=1.0)
    is_low_confidence: bool
    bbox: NormalizedBBox
    stabilization_progress: float = Field(ge=0.0, le=1.0)
    stabilization_elapsed_s: float = Field(ge=0.0)
    status: DetectionState


class FrameTelemetryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["frame_telemetry"] = "frame_telemetry"
    timestamp: str = Field(default_factory=utc_iso_now)
    camera_id: str = Field(default="cam-0", min_length=1, max_length=32)
    camera_label: str = Field(
        default="Cámara Principal", min_length=1, max_length=60
    )
    vision_mode: VisionMode
    fps: float = Field(ge=0.0)
    ai_fps: float = Field(default=0.0, ge=0.0)
    state: DetectionState
    active_team_code: str = Field(min_length=1, max_length=24)
    scan_mode: ScanMode = "single"
    roi_box: tuple[float, float, float, float] | None = None
    detections: list[TrackedDetection] = Field(default_factory=list)
    multi_object_detected: bool = False
    distinct_categories_count: int = Field(default=0, ge=0)


class VisionStatusRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    running: bool
    mode: VisionMode
    camera_connected: bool
    fps: float = Field(ge=0.0)
    ai_fps: float = Field(default=0.0, ge=0.0)
    inference_ms_avg: float = Field(ge=0.0)
    resolution: str
    active_tracks: int = Field(ge=0)
    mock_scenario: MockScenarioName | None = None
    active_team_code: str
    scan_mode: ScanMode = "single"
    roi_box: tuple[float, float, float, float] | None = None
    active_cameras: int = Field(default=1, ge=0)
    connected_cameras: int = Field(default=0, ge=0)
    primary_camera_id: str = Field(default="cam-0")


class CameraSummaryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: str = Field(min_length=1, max_length=32)
    label: str = Field(min_length=1, max_length=60)
    source_type: CameraSourceType
    source_ref: str
    enabled: bool
    is_primary: bool
    status: CameraConnectionState
    fps: float = Field(default=0.0, ge=0.0)
    ai_fps: float = Field(default=0.0, ge=0.0)
    active_tracks: int = Field(default=0, ge=0)
    scan_mode: ScanMode = "single"
    last_error: str | None = None
    ingest_token: str | None = None
    mobile_cam_path: str | None = None
    capture_backend: CaptureBackend = "auto"


class CameraListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cameras: list[CameraSummaryRead]
    primary_camera_id: str
    max_active_cameras: int = Field(ge=1)


class CameraCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=60)
    source_type: CameraSourceType
    usb_index: int | None = Field(default=None, ge=0, le=16)
    capture_backend: CaptureBackend = "auto"
    stream_url: str | None = Field(default=None, max_length=512)
    mock_scenario: MockScenarioName | None = None
    enabled: bool = True
    set_primary: bool = False

    @model_validator(mode="after")
    def validate_source_fields(self) -> CameraCreateRequest:
        if self.source_type == "usb" and self.usb_index is None:
            raise ValueError("usb_index is required when source_type='usb'")
        if self.source_type == "ip_stream" and (
            self.stream_url is None or not self.stream_url.strip()
        ):
            raise ValueError("stream_url is required when source_type='ip_stream'")
        return self


class CameraPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=60)
    enabled: bool | None = None
    set_primary: bool | None = None
    scan_mode: ScanMode | None = None


class CameraDeleteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    camera_id: str


class DiscoveredUsbCamera(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    index: int = Field(ge=0)
    label: str
    in_use: bool
    resolution: str | None = None
    backend: CaptureBackend = "auto"
    is_virtual: bool = False


class CameraDiscoverResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cameras: list[DiscoveredUsbCamera]


class NetworkOriginOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    label: str
    protocol: Literal["http", "https"]
    is_hotspot: bool = False
    recommended: bool = False
    path_prefix: Literal["/mobile-cam", "/mobile-cam-live"] = "/mobile-cam"


class NetworkInfoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lan_ips: list[str]
    frontend_port: int
    backend_port: int
    https_port: int = 8443
    https_active: bool = False
    suggested_origins: list[str]
    origin_options: list[NetworkOriginOption] = Field(default_factory=list)
    https_recommended_note: str
    campus_wifi_warning: str | None = None


class MobileFrameIngestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    camera_id: str
    fps: float = Field(default=0.0, ge=0.0)
    state: DetectionState = "idle"


class MockScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: MockScenarioName
    camera_id: str | None = Field(default=None, max_length=32)


class MockScenarioResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    scenario: MockScenarioName
    vision_mode: VisionMode
    camera_id: str = "cam-0"


class ScanModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_mode: ScanMode
    camera_id: str | None = Field(default=None, max_length=32)


class ScanModeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    scan_mode: ScanMode
    vision_mode: VisionMode
    camera_id: str = "cam-0"
