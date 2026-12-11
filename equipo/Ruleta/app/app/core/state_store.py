"""Estado central en memoria para métricas de sostenibilidad, llenado e historial."""

from __future__ import annotations

import time
import uuid
from datetime import datetime
from typing import Any

from app.config.settings import (
    MAX_BIN_CAPACITY,
    MAX_CONCURRENT_PHONES,
    MAX_HISTORY_ITEMS,
    PHONE_CHARGE_KWH,
)
from app.config.waste_catalog import BINS, BIN_ORDER, PromptMapping, export_catalog_schema


class StateStore:
    def __init__(self) -> None:
        self.public_url: str | None = None
        self.local_url: str = "http://localhost:8000"
        self.tunnel_status: str = "starting"
        self.detector_info: dict[str, Any] = {
            "status": "loading",
            "model": "YOLO-World",
            "device": "Inicializando...",
            "cuda": False,
            "last_inference_ms": 0.0,
        }
        self.reset_session()

    def reset_session(self) -> None:
        self.started_at = time.time()
        self.total_items: int = 0
        self.recyclable_items: int = 0
        self.co2_kg: float = 0.0
        self.water_l: float = 0.0
        self.energy_kwh: float = 0.0
        self.weight_kg: float = 0.0
        self.bin_counts: dict[str, int] = {bin_id: 0 for bin_id in BIN_ORDER}
        self.bin_totals: dict[str, int] = {bin_id: 0 for bin_id in BIN_ORDER}
        self.history: list[dict[str, Any]] = []
        self.latest_capture: dict[str, Any] | None = None

    def set_detector_info(self, **kwargs: Any) -> None:
        self.detector_info.update(kwargs)

    def set_public_url(self, url: str | None, status: str) -> None:
        self.public_url = url
        self.tunnel_status = status

    def empty_bin(self, bin_id: str) -> bool:
        if bin_id not in self.bin_counts:
            return False
        self.bin_counts[bin_id] = 0
        return True

    def empty_all_bins(self) -> None:
        for bin_id in BIN_ORDER:
            self.bin_counts[bin_id] = 0

    def record_classification(
        self,
        *,
        mapping: PromptMapping,
        confidence: float,
        device_name: str,
        inference_ms: float,
        image_b64: str | None,
        source: str = "camera",
    ) -> dict[str, Any]:
        bin_spec = BINS[mapping.category]

        self.total_items += 1
        if mapping.recyclable:
            self.recyclable_items += 1

        self.co2_kg += mapping.co2_kg
        self.water_l += mapping.water_l
        self.energy_kwh += mapping.energy_kwh
        self.weight_kg += mapping.weight_kg

        self.bin_totals[mapping.category] += 1
        self.bin_counts[mapping.category] = min(
            MAX_BIN_CAPACITY,
            self.bin_counts[mapping.category] + 1,
        )

        event = {
            "id": uuid.uuid4().hex[:8],
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "category": mapping.category,
            "bin_index": bin_spec.index,
            "bin_name": bin_spec.name,
            "bin_short": bin_spec.short_name,
            "color": bin_spec.color,
            "accent_color": bin_spec.accent_color,
            "label": mapping.label_es,
            "raw_label": mapping.prompt,
            "shape_3d": mapping.shape_3d,
            "recyclable": mapping.recyclable,
            "confidence": round(float(confidence), 3),
            "device_name": device_name,
            "inference_ms": round(float(inference_ms), 1),
            "image_b64": image_b64,
            "tip": bin_spec.tip,
            "source": source,
            "impact": {
                "co2_kg": mapping.co2_kg,
                "water_l": mapping.water_l,
                "energy_kwh": mapping.energy_kwh,
                "weight_kg": mapping.weight_kg,
            },
        }

        self.latest_capture = event
        self.history.insert(0, event)
        if len(self.history) > MAX_HISTORY_ITEMS:
            self.history = self.history[:MAX_HISTORY_ITEMS]

        return event

    def get_metrics(self) -> dict[str, Any]:
        recovery_rate = (
            round((self.recyclable_items / self.total_items) * 100.0, 1)
            if self.total_items > 0
            else 100.0
        )
        phone_charges = round(self.energy_kwh / PHONE_CHARGE_KWH, 1)

        bins_status = {}
        for bin_id in BIN_ORDER:
            count = self.bin_counts[bin_id]
            fill_pct = round((count / MAX_BIN_CAPACITY) * 100.0, 1)
            bins_status[bin_id] = {
                "current": count,
                "capacity": MAX_BIN_CAPACITY,
                "fill_pct": fill_pct,
                "total": self.bin_totals[bin_id],
                "alert": fill_pct >= 80.0,
                "full": count >= MAX_BIN_CAPACITY,
            }

        return {
            "total_items": self.total_items,
            "recyclable_items": self.recyclable_items,
            "recovery_rate": recovery_rate,
            "co2_kg": round(self.co2_kg, 3),
            "water_l": round(self.water_l, 1),
            "energy_kwh": round(self.energy_kwh, 3),
            "phone_charges": phone_charges,
            "weight_kg": round(self.weight_kg, 2),
            "bins": bins_status,
        }

    def snapshot(self, phones: list[dict[str, Any]]) -> dict[str, Any]:
        scanner_url = f"{self.public_url}/cam" if self.public_url else f"{self.local_url}/cam"
        return {
            "schema": export_catalog_schema(),
            "metrics": self.get_metrics(),
            "detector": self.detector_info,
            "phones": phones,
            "max_phones": MAX_CONCURRENT_PHONES,
            "latest_capture": self.latest_capture,
            "history": self.history[:12],
            "network": {
                "public_url": self.public_url,
                "local_url": self.local_url,
                "scanner_url": scanner_url,
                "tunnel_status": self.tunnel_status,
            },
        }
