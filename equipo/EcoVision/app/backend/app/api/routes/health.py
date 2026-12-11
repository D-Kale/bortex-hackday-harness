from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session, select

from app.api.deps import get_engine, get_rules, get_session
from app.db.models import WasteEvent
from app.db.session import check_db_health
from app.schemas.rules import HealthResponse, WasteRulesConfig
from app.vision.worker import VisionWorker

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    request: Request,
    engine: Engine = Depends(get_engine),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
) -> HealthResponse:
    db_ok, journal_mode = check_db_health(engine)

    demo_data_present = False
    if db_ok:
        demo_row = session.exec(
            select(WasteEvent.id).where(WasteEvent.is_demo == True).limit(1)  # noqa: E712
        ).first()
        demo_data_present = demo_row is not None

    worker: VisionWorker | None = getattr(request.app.state, "vision_worker", None)
    if worker is not None:
        vision_mode = worker.vision_mode
        camera_connected = worker.camera_connected
        active_fps = worker.active_fps
    else:
        vision_mode = getattr(request.app.state, "vision_mode", "not_initialized")
        camera_connected = bool(getattr(request.app.state, "camera_connected", False))
        active_fps = float(getattr(request.app.state, "active_fps", 0.0))

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        db_ok=db_ok,
        db_journal_mode=journal_mode,
        vision_mode=vision_mode,
        camera_connected=camera_connected,
        active_fps=active_fps,
        rules_version=rules.schema_version,
        demo_data_present=demo_data_present,
    )
