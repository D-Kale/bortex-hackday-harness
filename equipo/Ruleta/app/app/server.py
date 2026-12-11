"""Fábrica de aplicación FastAPI y ciclo de vida de servicios NAVAN."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes_pages import router as pages_router
from app.api.routes_ws import router as ws_router
from app.config.settings import APP_NAME, APP_VERSION, PORT, STATIC_DIR
from app.core.connection_manager import ConnectionManager
from app.core.state_store import StateStore
from app.services.classification_service import ClassificationService
from app.services.tunnel_service import CloudflareTunnelService, get_lan_ip
from app.vision.detector import WasteDetector
from app.vision.tracker import StabilityTracker


def create_app() -> FastAPI:
    state = StateStore()
    connections = ConnectionManager()
    detector = WasteDetector()
    tracker = StabilityTracker()
    classifier = ClassificationService(
        detector=detector,
        tracker=tracker,
        state=state,
        connections=connections,
    )

    async def handle_tunnel_url(url: str | None, status: str) -> None:
        state.set_public_url(url, status)
        await connections.broadcast_dashboard(
            {
                "type": "network_update",
                "network": {
                    "public_url": state.public_url,
                    "local_url": state.local_url,
                    "scanner_url": f"{state.public_url}/cam" if state.public_url else f"{state.local_url}/cam",
                    "tunnel_status": state.tunnel_status,
                },
            }
        )

    tunnel = CloudflareTunnelService(on_url_ready=handle_tunnel_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        lan_ip = get_lan_ip()
        state.local_url = f"http://{lan_ip}:{PORT}"
        loop = asyncio.get_running_loop()

        print(f"[REBORN] Iniciando motor de visión en segundo plano...")
        tunnel.start(loop)

        async def load_detector_async() -> None:
            info = await asyncio.to_thread(detector.load)
            state.set_detector_info(**info)
            print(
                f"[REBORN][Vision] Listo: {info['engine']} ({info['model']}) "
                f"en {info['device']} (CUDA={info['cuda']})"
            )
            await connections.broadcast_dashboard(
                {
                    "type": "detector_update",
                    "detector": info,
                }
            )

        loader_task = asyncio.create_task(load_detector_async())

        try:
            yield
        finally:
            if not loader_task.done():
                loader_task.cancel()
            tunnel.stop()

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
    app.state.navan_state = state
    app.state.navan_connections = connections
    app.state.navan_detector = detector
    app.state.navan_tracker = tracker
    app.state.navan_classifier = classifier
    app.state.navan_tunnel = tunnel

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(pages_router)
    app.include_router(ws_router)
    return app


app = create_app()
