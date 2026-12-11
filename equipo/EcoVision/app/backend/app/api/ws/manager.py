from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Thread-safe async WebSocket hub for /ws/kiosk and /ws/dashboard channels."""

    def __init__(self) -> None:
        self._kiosk_clients: set[WebSocket] = set()
        self._dashboard_clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect_kiosk(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._kiosk_clients.add(websocket)
        logger.info("Kiosk WS connected (total=%d)", len(self._kiosk_clients))

    def disconnect_kiosk(self, websocket: WebSocket) -> None:
        self._kiosk_clients.discard(websocket)
        logger.info("Kiosk WS disconnected (total=%d)", len(self._kiosk_clients))

    async def connect_dashboard(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._dashboard_clients.add(websocket)
        logger.info(
            "Dashboard WS connected (total=%d)", len(self._dashboard_clients)
        )

    def disconnect_dashboard(self, websocket: WebSocket) -> None:
        self._dashboard_clients.discard(websocket)
        logger.info(
            "Dashboard WS disconnected (total=%d)", len(self._dashboard_clients)
        )

    async def broadcast_kiosk(self, payload: dict[str, Any]) -> None:
        await self._broadcast_to(self._kiosk_clients, payload)

    async def broadcast_dashboard(self, payload: dict[str, Any]) -> None:
        await self._broadcast_to(self._dashboard_clients, payload)

    def schedule_kiosk_broadcast(self, payload: dict[str, Any]) -> None:
        self._schedule_broadcast(self.broadcast_kiosk, payload)

    def schedule_dashboard_broadcast(self, payload: dict[str, Any]) -> None:
        self._schedule_broadcast(self.broadcast_dashboard, payload)

    def _schedule_broadcast(
        self,
        coro_fn: Any,
        payload: dict[str, Any],
    ) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(coro_fn(payload), loop)
        except RuntimeError:
            pass

    @staticmethod
    async def _broadcast_to(
        clients: set[WebSocket], payload: dict[str, Any]
    ) -> None:
        if not clients:
            return
        stale: list[WebSocket] = []
        for ws in list(clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            clients.discard(ws)
