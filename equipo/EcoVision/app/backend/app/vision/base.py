from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol

import numpy as np

from app.schemas.vision import RawDetection, VisionMode


class VisionDetector(ABC):
    """Abstract local Edge AI detector interface (YOLO CPU, ONNX CPU, or Mock)."""

    @property
    @abstractmethod
    def mode_name(self) -> VisionMode:
        """Return the active inference mode for health and telemetry reporting."""

    @abstractmethod
    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        """Run detection on a BGR OpenCV frame and return mapped EcoVision detections."""

    def close(self) -> None:
        """Release any detector resources cleanly on shutdown."""


class FrameCapture(Protocol):
    """Minimal protocol compatible with cv2.VideoCapture for clean testing and DI."""

    def isOpened(self) -> bool: ...

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def release(self) -> None: ...
