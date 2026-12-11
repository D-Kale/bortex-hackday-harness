from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import (
    get_app_settings,
    get_rules,
    get_session,
    get_ws_manager,
)
from app.api.ws.manager import ConnectionManager
from app.core.config import Settings
from app.schemas.demo import (
    DemoResetRequest,
    DemoResetResponse,
    DemoSeedRequest,
    DemoSeedResponse,
    DemoSimulateRequest,
    DemoSimulateResponse,
    DemoStatusResponse,
)
from app.schemas.rules import WasteRulesConfig
from app.schemas.vision import utc_iso_now
from app.services.demo_service import (
    get_demo_status,
    reset_data,
    seed_demo_data,
    simulate_live_event,
)

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/status", response_model=DemoStatusResponse)
def demo_status(
    session: Session = Depends(get_session),
) -> DemoStatusResponse:
    return get_demo_status(session)


@router.post("/seed", response_model=DemoSeedResponse, status_code=201)
async def demo_seed(
    payload: DemoSeedRequest | None = None,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> DemoSeedResponse:
    req = payload or DemoSeedRequest()
    result = seed_demo_data(
        session,
        rules,
        settings.resolved_active_learning_images_dir,
        preset=req.preset,
        events_count=req.events_count,
    )
    await ws_manager.broadcast_dashboard(
        {
            "type": "demo_state_changed",
            "action": "seed",
            "demo_active": True,
        }
    )
    return result


@router.post("/simulate-event", response_model=DemoSimulateResponse, status_code=201)
async def demo_simulate_event(
    payload: DemoSimulateRequest,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> DemoSimulateResponse:
    batch = simulate_live_event(session, rules, payload)
    await ws_manager.broadcast_kiosk(batch.model_dump())
    await ws_manager.broadcast_dashboard(
        {
            "type": "event_recorded",
            "session_batch_id": batch.session_batch_id,
            "categories": [item.category_id for item in batch.items],
            "is_demo": True,
            "timestamp": utc_iso_now(),
        }
    )
    for alert in batch.bin_alerts:
        await ws_manager.broadcast_dashboard(
            {
                "type": "bin_alert",
                "category_id": alert.category_id,
                "fill_percentage": alert.fill_percentage,
                "eta_label": alert.eta_label,
            }
        )
    await ws_manager.broadcast_dashboard(
        {
            "type": "demo_state_changed",
            "action": "simulate",
            "demo_active": True,
        }
    )
    return DemoSimulateResponse(batch=batch)


@router.post("/reset", response_model=DemoResetResponse)
async def demo_reset(
    payload: DemoResetRequest | None = None,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> DemoResetResponse:
    req = payload or DemoResetRequest()
    result = reset_data(
        session,
        rules,
        settings.resolved_active_learning_images_dir,
        scope=req.scope,
        confirm=req.confirm,
    )
    await ws_manager.broadcast_dashboard(
        {
            "type": "demo_state_changed",
            "action": "reset",
            "demo_active": False,
        }
    )
    return result
