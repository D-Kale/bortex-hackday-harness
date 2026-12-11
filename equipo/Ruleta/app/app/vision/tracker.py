"""Estabilización temporal por cámara para evitar falsos positivos y duplicados."""

from __future__ import annotations

import time
from dataclasses import dataclass

from app.config.settings import (
    AUTO_CONFIRM_CONFIDENCE,
    AUTO_COOLDOWN_SECONDS,
    AUTO_STABLE_FRAMES,
)


@dataclass
class _DeviceTrack:
    category: str | None = None
    streak: int = 0
    last_trigger_ts: float = 0.0
    last_seen_ts: float = 0.0


class StabilityTracker:
    """Exige lecturas estables consecutivas antes de disparar en modo automático."""

    def __init__(self) -> None:
        self._tracks: dict[str, _DeviceTrack] = {}

    def _get(self, device_id: str) -> _DeviceTrack:
        track = self._tracks.get(device_id)
        if track is None:
            track = _DeviceTrack()
            self._tracks[device_id] = track
        return track

    def remove_device(self, device_id: str) -> None:
        self._tracks.pop(device_id, None)

    def mark_triggered(self, device_id: str) -> None:
        track = self._get(device_id)
        track.streak = 0
        track.category = None
        track.last_trigger_ts = time.monotonic()

    def update(self, device_id: str, category: str | None, confidence: float) -> tuple[bool, float, float]:
        """Actualiza el estado de estabilidad.

        Retorna: (should_trigger, progress_0_to_1, cooldown_remaining_s)
        """
        now = time.monotonic()
        track = self._get(device_id)
        track.last_seen_ts = now

        cooldown_remaining = max(0.0, AUTO_COOLDOWN_SECONDS - (now - track.last_trigger_ts))
        if cooldown_remaining > 0.0:
            track.streak = 0
            return False, 0.0, round(cooldown_remaining, 2)

        if not category or confidence < AUTO_CONFIRM_CONFIDENCE:
            track.streak = max(0, track.streak - 1)
            if track.streak == 0:
                track.category = None
            return False, round(track.streak / AUTO_STABLE_FRAMES, 2), 0.0

        if track.category == category:
            track.streak += 1
        else:
            track.category = category
            track.streak = 1

        progress = min(1.0, track.streak / AUTO_STABLE_FRAMES)
        if track.streak >= AUTO_STABLE_FRAMES:
            track.streak = 0
            track.category = None
            track.last_trigger_ts = now
            return True, 1.0, 0.0

        return False, round(progress, 2), 0.0
