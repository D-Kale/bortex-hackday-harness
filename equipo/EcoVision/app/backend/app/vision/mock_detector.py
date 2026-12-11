from __future__ import annotations

import threading
from dataclasses import dataclass

import cv2
import numpy as np

from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import (
    MockScenarioName,
    NormalizedBBox,
    RawDetection,
    VisionMode,
)
from app.vision.base import VisionDetector


@dataclass(frozen=True)
class _MockObjectSpec:
    category_id: WasteCategoryId
    raw_label: str
    confidence: float
    bbox: NormalizedBBox
    label_text: str


SCENARIO_CATALOG: dict[MockScenarioName, tuple[_MockObjectSpec, ...]] = {
    "idle": (),
    "single_pet": (
        _MockObjectSpec(
            category_id="plastic_pet",
            raw_label="plastic_pet_mock",
            confidence=0.92,
            bbox=NormalizedBBox(x1=0.33, y1=0.18, x2=0.67, y2=0.84),
            label_text="BOTELLA PET",
        ),
    ),
    "multi_can_napkin": (
        _MockObjectSpec(
            category_id="metal_cans",
            raw_label="metal_can_mock",
            confidence=0.91,
            bbox=NormalizedBBox(x1=0.10, y1=0.24, x2=0.44, y2=0.78),
            label_text="LATA ALUMINIO",
        ),
        _MockObjectSpec(
            category_id="non_recyclable",
            raw_label="soiled_napkin_mock",
            confidence=0.85,
            bbox=NormalizedBBox(x1=0.56, y1=0.28, x2=0.90, y2=0.76),
            label_text="SERVILLETA USADA",
        ),
    ),
    "low_confidence": (
        _MockObjectSpec(
            category_id="plastic_pet",
            raw_label="ambiguous_cup_mock",
            confidence=0.52,
            bbox=NormalizedBBox(x1=0.30, y1=0.22, x2=0.70, y2=0.80),
            label_text="OBJETO DUDOSO (52%)",
        ),
    ),
    "organic_apple": (
        _MockObjectSpec(
            category_id="organic",
            raw_label="apple_core_mock",
            confidence=0.88,
            bbox=NormalizedBBox(x1=0.32, y1=0.25, x2=0.68, y2=0.78),
            label_text="RESTO ORGANICO",
        ),
    ),
    "paper_box": (
        _MockObjectSpec(
            category_id="paper_cardboard",
            raw_label="cardboard_box_mock",
            confidence=0.90,
            bbox=NormalizedBBox(x1=0.24, y1=0.20, x2=0.76, y2=0.80),
            label_text="CAJA DE CARTON",
        ),
    ),
}


def _hex_to_bgr(hex_color: str) -> tuple[int, int, int]:
    clean = hex_color.lstrip("#")
    r = int(clean[0:2], 16)
    g = int(clean[2:4], 16)
    b = int(clean[4:6], 16)
    return (b, g, r)


class MockVisionDetector(VisionDetector):
    """
    Deterministic Edge AI fallback simulator (VISION_MOCK_MODE=true) enabling
    full testing and live fallback without a physical webcam (Rule 8).
    """

    def __init__(
        self,
        rules: WasteRulesConfig,
        *,
        width: int = 640,
        height: int = 480,
        initial_scenario: MockScenarioName = "idle",
    ) -> None:
        self._width = width
        self._height = height
        self._scenario: MockScenarioName = initial_scenario
        self._lock = threading.Lock()
        self._category_colors: dict[WasteCategoryId, tuple[int, int, int]] = {
            cat.id: _hex_to_bgr(cat.accessibility.color_hex)
            for cat in rules.categories
        }
        self._category_display_names: dict[WasteCategoryId, str] = {
            cat.id: cat.display_name for cat in rules.categories
        }
        self._item_labels_es: dict[str, str] = {
            key.strip().lower(): val
            for key, val in rules.model_class_mappings.item_labels_es.items()
        }

    @property
    def mode_name(self) -> VisionMode:
        return "mock"

    @property
    def scenario(self) -> MockScenarioName:
        with self._lock:
            return self._scenario

    def set_scenario(self, scenario: MockScenarioName) -> None:
        with self._lock:
            self._scenario = scenario

    def generate_frame(self) -> np.ndarray:
        """Render a clean 640x480 synthetic workbench frame for the active scenario."""
        current_scenario = self.scenario
        specs = SCENARIO_CATALOG[current_scenario]

        frame = np.full((self._height, self._width, 3), (30, 34, 42), dtype=np.uint8)

        # Subtle reference grid
        for x in range(0, self._width, 64):
            cv2.line(frame, (x, 0), (x, self._height), (42, 48, 58), 1)
        for y in range(0, self._height, 64):
            cv2.line(frame, (0, y), (self._width, y), (42, 48, 58), 1)

        # Center target reticle
        cv2.rectangle(
            frame,
            (28, 28),
            (self._width - 28, self._height - 28),
            (68, 78, 92),
            1,
        )

        for spec in specs:
            x1 = int(spec.bbox.x1 * self._width)
            y1 = int(spec.bbox.y1 * self._height)
            x2 = int(spec.bbox.x2 * self._width)
            y2 = int(spec.bbox.y2 * self._height)
            bgr = self._category_colors.get(spec.category_id, (180, 180, 180))

            # Draw stylized waste item silhouette inside the bounding box
            inset_x = max(8, (x2 - x1) // 8)
            inset_y = max(8, (y2 - y1) // 8)
            cv2.rectangle(
                frame,
                (x1 + inset_x, y1 + inset_y),
                (x2 - inset_x, y2 - inset_y),
                bgr,
                -1,
            )
            cv2.rectangle(frame, (x1, y1), (x2, y2), (245, 248, 250), 2)
            cv2.putText(
                frame,
                spec.label_text,
                (x1 + 10, max(24, y1 + 30)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        badge_text = f"ECOVISION MOCK | {current_scenario.upper()}"
        cv2.rectangle(frame, (12, 10), (350, 38), (15, 23, 42), -1)
        cv2.putText(
            frame,
            badge_text,
            (20, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (110, 231, 183),
            1,
            cv2.LINE_AA,
        )
        return frame

    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        del frame_bgr  # Detections are deterministically tied to the active scenario
        current_scenario = self.scenario
        specs = SCENARIO_CATALOG[current_scenario]
        return [
            RawDetection(
                category_id=spec.category_id,
                raw_label=spec.raw_label,
                detected_item_es=self._item_labels_es.get(
                    spec.raw_label.lower(),
                    self._category_display_names.get(spec.category_id, spec.category_id),
                ),
                confidence=spec.confidence,
                bbox=spec.bbox,
            )
            for spec in specs
        ]
