"""Gestión de conexiones WebSocket para dashboards y hasta 6 cámaras móviles simultáneas."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

from app.config.settings import DASHBOARD_SEND_TIMEOUT, MAX_CONCURRENT_PHONES


@dataclass
class PhoneSession:
    device_id: str
    name: str
    websocket: WebSocket
    connected_at: float
    captures: int = 0
    mode: str = "manual"


class ConnectionManager:
    def __init__(self, max_phones: int = MAX_CONCURRENT_PHONES) -> None:
        self.max_phones = max_phones
        self._dashboards: set[WebSocket] = set()
        self._phones: dict[str, PhoneSession] = {}
        self._phone_counter: int = 0

    async def connect_dashboard(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._dashboards.add(websocket)

    def disconnect_dashboard(self, websocket: WebSocket) -> None:
        self._dashboards.discard(websocket)

    def active_phone_count(self) -> int:
        return len(self._phones)

    def can_accept_phone(self, device_id: str) -> bool:
        return device_id in self._phones or len(self._phones) < self.max_phones

    def recommended_interval_ms(self) -> int:
        """Ajusta dinámicamente el ritmo de envío por teléfono según la carga simultánea (1..6)."""
        count = max(1, len(self._phones))
        if count <= 2:
            return 85
        if count <= 4:
            return 135
        return 180

    async def connect_phone(
        self,
        device_id: str,
        websocket: WebSocket,
        custom_name: str | None = None,
    ) -> PhoneSession | None:
        if not self.can_accept_phone(device_id):
            return None

        await websocket.accept()
        existing = self._phones.get(device_id)
        if existing is not None:
            name = (custom_name or "").strip() or existing.name
            captures = existing.captures
            mode = existing.mode
        else:
            self._phone_counter += 1
            name = (custom_name or "").strip() or f"Cámara #{self._phone_counter}"
            captures = 0
            mode = "manual"

        session = PhoneSession(
            device_id=device_id,
            name=name,
            websocket=websocket,
            connected_at=time.time(),
            captures=captures,
            mode=mode,
        )
        self._phones[device_id] = session
        return session

    def disconnect_phone(self, device_id: str, websocket: WebSocket | None = None) -> None:
        existing = self._phones.get(device_id)
        if existing is None:
            return
        if websocket is not None and existing.websocket is not websocket:
            return
        self._phones.pop(device_id, None)

    def get_phone(self, device_id: str) -> PhoneSession | None:
        return self._phones.get(device_id)

    def increment_phone_captures(self, device_id: str) -> None:
        phone = self._phones.get(device_id)
        if phone:
            phone.captures += 1

    def update_phone_mode(self, device_id: str, mode: str) -> None:
        phone = self._phones.get(device_id)
        if phone and mode in ("auto", "manual"):
            phone.mode = mode

    def list_phones(self) -> list[dict[str, Any]]:
        return [
            {
                "device_id": p.device_id,
                "name": p.name,
                "captures": p.captures,
                "mode": p.mode,
                "connected_at": p.connected_at,
            }
            for p in self._phones.values()
        ]

    async def _send_dashboard_safe(self, ws: WebSocket, message: dict[str, Any]) -> WebSocket | None:
        try:
            await asyncio.wait_for(ws.send_json(message), timeout=DASHBOARD_SEND_TIMEOUT)
            return None
        except Exception:
            return ws

    async def broadcast_dashboard(self, message: dict[str, Any]) -> None:
        """Envía en paralelo con timeout corto para que un navegador lento nunca bloquee los teléfonos."""
        targets = list(self._dashboards)
        if not targets:
            return

        results = await asyncio.gather(
            *(self._send_dashboard_safe(ws, message) for ws in targets),
            return_exceptions=False,
        )
        for dead_ws in results:
            if dead_ws is not None:
                self._dashboards.discard(dead_ws)
