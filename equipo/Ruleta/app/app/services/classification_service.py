"""Servicio de orquestación entre visión artificial, estado y dashboards 3D."""

from __future__ import annotations

import asyncio
import base64
from typing import Any

import cv2
import numpy as np

from app.config.waste_catalog import SIMULATION_PRESETS
from app.core.connection_manager import ConnectionManager
from app.core.state_store import StateStore
from app.vision.detector import WasteDetector
from app.vision.tracker import StabilityTracker


class ClassificationService:
    def __init__(
        self,
        *,
        detector: WasteDetector,
        tracker: StabilityTracker,
        state: StateStore,
        connections: ConnectionManager,
    ) -> None:
        self.detector = detector
        self.tracker = tracker
        self.state = state
        self.connections = connections
        self._gpu_lock = asyncio.Lock()

    @staticmethod
    def _decode_frame(image_b64: str) -> np.ndarray | None:
        if not image_b64:
            return None
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(image_b64)
            arr = np.frombuffer(raw, dtype=np.uint8)
            return cv2.imdecode(arr, cv2.IMREAD_COLOR)
        except Exception:
            return None

    async def process_phone_frame(
        self,
        *,
        device_id: str,
        device_name: str,
        image_b64: str,
        mode: str = "manual",
        force_capture: bool = False,
    ) -> dict[str, Any]:
        frame = await asyncio.to_thread(self._decode_frame, image_b64)
        if frame is None:
            return {
                "type": "inference",
                "boxes": [],
                "top": None,
                "stability": 0.0,
                "cooldown": 0.0,
                "triggered": False,
                "inference_ms": 0.0,
                "next_interval_ms": self.connections.recommended_interval_ms(),
                "active_phones": self.connections.active_phone_count(),
                "max_phones": self.connections.max_phones,
                "error": "Frame inválido",
            }

        # Turno FIFO estricto para GPU: evita que un teléfono monopolice la RTX 3050 Ti
        async with self._gpu_lock:
            detections, inference_ms = await asyncio.to_thread(
                self.detector.detect,
                frame,
                device_id=device_id,
                bypass_cache=force_capture,
            )
        self.state.set_detector_info(last_inference_ms=round(inference_ms, 1))

        top_box = detections[0] if detections else None
        boxes_payload = [d.to_dict() for d in detections[:5]]
        top_payload = top_box.to_dict() if top_box else None

        triggered = False
        stability = 0.0
        cooldown = 0.0
        triggered_event: dict[str, Any] | None = None

        if force_capture and top_box is not None:
            triggered = True
            stability = 1.0
            self.tracker.mark_triggered(device_id)
        elif mode == "auto":
            should_trigger, stability, cooldown = self.tracker.update(
                device_id,
                top_box.mapping.category if top_box else None,
                top_box.confidence if top_box else 0.0,
            )
            triggered = should_trigger and top_box is not None

        if triggered and top_box is not None:
            annotated_b64 = await asyncio.to_thread(
                self.detector.render_annotated_capture,
                frame,
                top_box,
            )
            self.connections.increment_phone_captures(device_id)
            triggered_event = self.state.record_classification(
                mapping=top_box.mapping,
                confidence=top_box.confidence,
                device_name=device_name,
                inference_ms=inference_ms,
                image_b64=annotated_b64,
                source="camera",
            )
            asyncio.create_task(
                self.connections.broadcast_dashboard(
                    {
                        "type": "classification",
                        "event": triggered_event,
                        "metrics": self.state.get_metrics(),
                        "detector": self.detector.info(),
                        "phones": self.connections.list_phones(),
                        "max_phones": self.connections.max_phones,
                    }
                )
            )

        return {
            "type": "inference",
            "boxes": boxes_payload,
            "top": top_payload,
            "stability": stability,
            "cooldown": cooldown,
            "triggered": triggered,
            "triggered_event": (
                {
                    "id": triggered_event["id"],
                    "category": triggered_event["category"],
                    "bin_name": triggered_event["bin_name"],
                    "label": triggered_event["label"],
                    "color": triggered_event["color"],
                    "tip": triggered_event["tip"],
                    "confidence": triggered_event["confidence"],
                }
                if triggered_event
                else None
            ),
            "inference_ms": round(inference_ms, 1),
            "next_interval_ms": self.connections.recommended_interval_ms(),
            "active_phones": self.connections.active_phone_count(),
            "max_phones": self.connections.max_phones,
        }

    async def simulate(self, category: str) -> dict[str, Any] | None:
        mapping = SIMULATION_PRESETS.get(category)
        if mapping is None:
            return None

        confidence = 0.94
        card_b64 = await asyncio.to_thread(
            self.detector.render_simulation_card,
            mapping,
            confidence,
        )
        event = self.state.record_classification(
            mapping=mapping,
            confidence=confidence,
            device_name="Simulador REBORN",
            inference_ms=max(12.4, self.detector.last_inference_ms),
            image_b64=card_b64,
            source="simulation",
        )
        await self.connections.broadcast_dashboard(
            {
                "type": "classification",
                "event": event,
                "metrics": self.state.get_metrics(),
                "detector": self.detector.info(),
                "phones": self.connections.list_phones(),
            }
        )
        return event
