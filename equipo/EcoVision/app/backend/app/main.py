from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

# INC-004: Allow large localhost browser Cookie headers (> 8 KiB) during
# WebSocket handshakes without rejecting with HTTP 431 Request Header Fields Too Large.
os.environ.setdefault("WEBSOCKETS_MAX_LINE_LENGTH", "65536")
os.environ.setdefault("WEBSOCKETS_MAX_NUM_HEADERS", "256")
try:
    import websockets.http11 as _ws_http11

    _ws_http11.MAX_LINE_LENGTH = max(int(_ws_http11.MAX_LINE_LENGTH), 65536)
    _ws_http11.MAX_NUM_HEADERS = max(int(_ws_http11.MAX_NUM_HEADERS), 256)
except Exception:  # pragma: no cover - defensive when websockets absent
    pass

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlmodel import Session

from app.api.routes.active_learning import router as active_learning_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.config import router as config_router
from app.api.routes.demo import router as demo_router
from app.api.routes.events import router as events_router
from app.api.routes.gamification import router as gamification_router
from app.api.routes.health import router as health_router
from app.api.routes.reports import router as reports_router
from app.api.routes.vision import (
    router as vision_router,
    set_https_mobile_server_active,
)
from app.api.ws.manager import ConnectionManager
from app.core.config import Settings, get_settings
from app.core.errors import EcoVisionError
from app.core.logging_config import setup_logging
from app.core.rules_loader import load_waste_rules
from app.db.init_db import init_db
from app.db.session import build_engine
from app.schemas.events import DetectionSource
from app.schemas.vision import TrackedDetection, utc_iso_now
from app.services.telemetry_service import BatchItemInput, record_confirmed_batch
from app.vision.worker import VisionWorker

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    setup_logging()
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        rules = load_waste_rules(cfg.resolved_waste_rules_path)
        db_engine = engine or build_engine(cfg.resolved_database_url)
        init_db(db_engine, rules)

        ws_manager = ConnectionManager()
        ws_manager.bind_loop(asyncio.get_running_loop())

        vision_worker = VisionWorker(
            settings=cfg,
            rules=rules,
            on_telemetry=lambda msg: ws_manager.schedule_kiosk_broadcast(
                msg.model_dump()
            ),
        )

        def _handle_camera_confirmed_batch(
            camera_id: str,
            camera_label: str,
            detections: list[TrackedDetection],
            team_code: str,
            _frame_bgr: np.ndarray,
        ) -> None:
            source: DetectionSource = (
                "mock_vision" if vision_worker.is_slot_mock(camera_id) else "live_yolo"
            )
            batch_inputs = [
                BatchItemInput(
                    category_id=det.category_id,
                    confidence=det.confidence,
                    detected_item_es=det.detected_item_es or None,
                    track_id=det.track_id,
                    bbox=det.bbox,
                )
                for det in detections
            ]
            with Session(db_engine) as session:
                result = record_confirmed_batch(
                    session,
                    rules,
                    batch_inputs,
                    team_code=team_code,
                    detection_source=source,
                    is_demo=False,
                )

            enriched = result.model_copy(
                update={"camera_id": camera_id, "camera_label": camera_label}
            )
            ws_manager.schedule_kiosk_broadcast(enriched.model_dump())
            ws_manager.schedule_dashboard_broadcast(
                {
                    "type": "event_recorded",
                    "session_batch_id": enriched.session_batch_id,
                    "camera_id": camera_id,
                    "categories": [item.category_id for item in enriched.items],
                    "is_demo": False,
                    "timestamp": utc_iso_now(),
                }
            )
            for alert in enriched.bin_alerts:
                ws_manager.schedule_dashboard_broadcast(
                    {
                        "type": "bin_alert",
                        "category_id": alert.category_id,
                        "fill_percentage": alert.fill_percentage,
                        "eta_label": alert.eta_label,
                    }
                )

        vision_worker.set_on_camera_batch_confirmed(_handle_camera_confirmed_batch)
        vision_worker.set_on_cameras_changed(
            lambda cams, primary_id: ws_manager.schedule_kiosk_broadcast(
                {
                    "type": "cameras_updated",
                    "cameras": [cam.model_dump() for cam in cams],
                    "primary_camera_id": primary_id,
                    "timestamp": utc_iso_now(),
                }
            )
        )

        app.state.settings = cfg
        app.state.rules = rules
        app.state.engine = db_engine
        app.state.ws_manager = ws_manager
        app.state.vision_worker = vision_worker

        if cfg.vision_autostart:
            vision_worker.start()

        https_server = None
        https_task: asyncio.Task[None] | None = None
        cert_path = cfg.resolved_https_cert_dir / "local_cam.crt"
        key_path = cfg.resolved_https_cert_dir / "local_cam.key"
        if (
            cfg.https_mobile_enabled
            and cfg.ecovision_env != "test"
            and cert_path.exists()
            and key_path.exists()
        ):
            try:
                import uvicorn

                tls_config = uvicorn.Config(
                    app,
                    host="0.0.0.0",
                    port=cfg.https_mobile_port,
                    ssl_certfile=str(cert_path),
                    ssl_keyfile=str(key_path),
                    lifespan="off",
                    log_level="warning",
                )
                https_server = uvicorn.Server(tls_config)
                https_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
                https_task = asyncio.create_task(https_server.serve())
                # Give bind a tiny moment to verify port opened cleanly
                await asyncio.sleep(0.15)
                if not https_task.done():
                    set_https_mobile_server_active(True)
                    logger.info(
                        "Local HTTPS single-origin mobile camera server listening on https://0.0.0.0:%d",
                        cfg.https_mobile_port,
                    )
                else:
                    set_https_mobile_server_active(False)
                    exc = https_task.exception()
                    logger.warning(
                        "HTTPS mobile companion server exited early on port %d: %s",
                        cfg.https_mobile_port,
                        exc,
                    )
                    https_server = None
                    https_task = None
            except Exception as exc:
                set_https_mobile_server_active(False)
                logger.warning(
                    "Could not start optional local HTTPS mobile server on port %d: %s",
                    cfg.https_mobile_port,
                    exc,
                )
                https_server = None
                https_task = None
        else:
            set_https_mobile_server_active(False)

        logger.info(
            "EcoVision API startup complete (env=%s, vision_mode=%s)",
            cfg.ecovision_env,
            vision_worker.vision_mode,
        )
        try:
            yield
        finally:
            set_https_mobile_server_active(False)
            if https_server is not None and https_task is not None:
                https_server.should_exit = True
                try:
                    await asyncio.wait_for(https_task, timeout=3.0)
                except Exception:
                    https_task.cancel()
            vision_worker.stop()
            if engine is None:
                db_engine.dispose()
            logger.info("EcoVision API shutdown complete")

    app = FastAPI(
        title="EcoVision (SortData) API",
        version="0.3.0",
        description="Edge AI waste classification & DATA sustainability analytics backend.",
        lifespan=lifespan,
    )

    lan_cors_regex = (
        r"^https?://(localhost|127\.0\.0\.1|"
        r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}|"
        r"192\.168\.\d{1,3}\.\d{1,3})(:\d+)?$"
        if cfg.allow_lan_cors
        else None
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_origin_regex=lan_cors_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(EcoVisionError)
    async def handle_ecovision_error(
        _: Request, exc: EcoVisionError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(
        _: Request, exc: HTTPException
    ) -> JSONResponse:
        error_code = "HTTP_ERROR"
        if exc.status_code == 404:
            error_code = "NOT_FOUND"
        elif exc.status_code == 409:
            error_code = "CONFLICT"
        elif exc.status_code == 410:
            error_code = "TOKEN_EXPIRED"
        elif exc.status_code == 422:
            error_code = "VALIDATION_ERROR"
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": str(exc.detail), "error_code": error_code},
        )

    app.include_router(health_router)
    app.include_router(config_router)
    app.include_router(vision_router)
    app.include_router(events_router)
    app.include_router(analytics_router)
    app.include_router(active_learning_router)
    app.include_router(reports_router)
    app.include_router(gamification_router)
    app.include_router(demo_router)
    return app


app = create_app()
