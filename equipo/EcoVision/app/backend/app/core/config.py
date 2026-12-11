from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Centralized backend configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(REPO_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ecovision_env: str = Field(default="development", alias="ECOVISION_ENV")
    database_url: str = Field(
        default="sqlite:///./data/ecovision.db",
        alias="DATABASE_URL",
    )
    waste_rules_path: str = Field(
        default="./config/waste_rules.json",
        alias="WASTE_RULES_PATH",
    )
    active_learning_dir: str = Field(
        default="./data/active_learning",
        alias="ACTIVE_LEARNING_DIR",
    )
    cors_origins_raw: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )
    allow_lan_cors: bool = Field(default=True, alias="ALLOW_LAN_CORS")
    https_mobile_enabled: bool = Field(default=True, alias="HTTPS_MOBILE_ENABLED")
    https_mobile_port: int = Field(
        default=8443, ge=1024, le=65535, alias="HTTPS_MOBILE_PORT"
    )
    https_cert_dir: str = Field(default="./data/certs", alias="HTTPS_CERT_DIR")

    # Vision Edge AI settings (Phase 2 + Phase 6 Multi-Camera)
    vision_autostart: bool = Field(default=True, alias="VISION_AUTOSTART")
    vision_mock_mode: bool = Field(default=False, alias="VISION_MOCK_MODE")
    camera_index: int = Field(default=0, alias="CAMERA_INDEX")
    additional_camera_indices_raw: str = Field(
        default="",
        alias="ADDITIONAL_CAMERA_INDICES",
    )
    max_active_cameras: int = Field(default=4, ge=1, le=8, alias="MAX_ACTIVE_CAMERAS")
    mobile_frame_max_bytes: int = Field(
        default=524_288,
        ge=16_384,
        le=4_194_304,
        alias="MOBILE_FRAME_MAX_BYTES",
    )
    frame_width: int = Field(default=640, alias="FRAME_WIDTH")
    frame_height: int = Field(default=480, alias="FRAME_HEIGHT")
    target_fps: int = Field(default=12, alias="TARGET_FPS")
    stream_fps: int = Field(default=24, ge=10, le=30, alias="STREAM_FPS")
    yolo_waste_det_model_path: str = Field(
        default="./weights/ecovision_waste_det_256.onnx",
        alias="YOLO_WASTE_DET_MODEL_PATH",
    )
    yolo_waste_det_imgsz: int = Field(
        default=256,
        alias="YOLO_WASTE_DET_IMGSZ",
    )
    yolo_open_vocab_model_path: str = Field(
        default="./weights/ecovision_open_vocab.onnx",
        alias="YOLO_OPEN_VOCAB_MODEL_PATH",
    )
    stage2_classifier_path: str = Field(
        default="./weights/ecovision_material_cls_fp32.onnx",
        alias="STAGE2_CLASSIFIER_PATH",
    )
    stage2_ecovision_head_path: str = Field(
        default="./weights/ecovision_5c_head.npz",
        alias="STAGE2_ECOVISION_HEAD_PATH",
    )
    stage2_ecovision_head_enabled: bool = Field(
        default=True,
        alias="STAGE2_ECOVISION_HEAD_ENABLED",
    )
    vision_stage2_enabled: bool = Field(
        default=True,
        alias="VISION_STAGE2_ENABLED",
    )
    yolo_model_path: str = Field(
        default="./weights/ecovision_5c.onnx",
        alias="YOLO_MODEL_PATH",
    )
    yolo_fallback_model: str = Field(
        default="yolov8n.pt",
        alias="YOLO_FALLBACK_MODEL",
    )
    yolo_model_profile: str = Field(
        default="ecovision_custom_5c",
        alias="YOLO_MODEL_PROFILE",
    )
    yolo_imgsz: int = Field(default=416, alias="YOLO_IMGSZ")
    cpu_threads: int = Field(default=4, alias="CPU_THREADS")

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins_raw.split(",")
            if origin.strip()
        ]

    @property
    def additional_camera_indices(self) -> list[int]:
        indices: list[int] = []
        for token in self.additional_camera_indices_raw.split(","):
            raw = token.strip()
            if not raw or not raw.isdigit():
                continue
            val = int(raw)
            if val != self.camera_index and val not in indices:
                indices.append(val)
        return indices

    @property
    def resolved_waste_rules_path(self) -> Path:
        raw_path = Path(self.waste_rules_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_weights_dir(self) -> Path:
        weights_dir = (BACKEND_DIR / "weights").resolve()
        weights_dir.mkdir(parents=True, exist_ok=True)
        return weights_dir

    @property
    def resolved_yolo_model_path(self) -> Path:
        raw_path = Path(self.yolo_model_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_waste_det_model_path(self) -> Path:
        raw_path = Path(self.yolo_waste_det_model_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_open_vocab_model_path(self) -> Path:
        raw_path = Path(self.yolo_open_vocab_model_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_stage2_classifier_path(self) -> Path:
        raw_path = Path(self.stage2_classifier_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_stage2_ecovision_head_path(self) -> Path:
        raw_path = Path(self.stage2_ecovision_head_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def resolved_active_learning_dir(self) -> Path:
        raw_path = Path(self.active_learning_dir)
        if not raw_path.is_absolute():
            raw_path = (BACKEND_DIR / raw_path).resolve()
        raw_path.mkdir(parents=True, exist_ok=True)
        return raw_path

    @property
    def resolved_active_learning_images_dir(self) -> Path:
        images_dir = self.resolved_active_learning_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        return images_dir

    @property
    def resolved_active_learning_exports_dir(self) -> Path:
        exports_dir = self.resolved_active_learning_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        return exports_dir

    @property
    def resolved_active_learning_prototypes_path(self) -> Path:
        return self.resolved_active_learning_dir / "prototypes.json"

    @property
    def resolved_https_cert_dir(self) -> Path:
        raw_path = Path(self.https_cert_dir)
        if not raw_path.is_absolute():
            raw_path = (BACKEND_DIR / raw_path).resolve()
        return raw_path

    @property
    def resolved_database_url(self) -> str:
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return self.database_url
        db_part = self.database_url[len(prefix) :]
        if db_part == ":memory:":
            return self.database_url
        raw_path = Path(db_part)
        if not raw_path.is_absolute():
            raw_path = (BACKEND_DIR / raw_path).resolve()
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{raw_path.as_posix()}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
