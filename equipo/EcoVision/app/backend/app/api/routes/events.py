from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_rules, get_session, get_ws_manager
from app.api.ws.manager import ConnectionManager
from app.schemas.analytics import DataScope
from app.schemas.events import (
    BatchConfirmResponse,
    EventListResponse,
    ManualEventCreate,
)
from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import utc_iso_now
from app.services.telemetry_service import (
    BatchItemInput,
    list_events,
    record_confirmed_batch,
)

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=EventListResponse)
def get_events(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    data_scope: DataScope = Query(default="all"),
    category_id: WasteCategoryId | None = Query(default=None),
    session: Session = Depends(get_session),
) -> EventListResponse:
    total, items = list_events(
        session,
        limit=limit,
        offset=offset,
        data_scope=data_scope,
        category_id=category_id,
    )
    return EventListResponse(total=total, items=items)


@router.post("/manual", response_model=BatchConfirmResponse, status_code=201)
async def create_manual_event(
    payload: ManualEventCreate,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> BatchConfirmResponse:
    result = record_confirmed_batch(
        session,
        rules,
        [
            BatchItemInput(
                category_id=payload.category_id,
                confidence=payload.confidence,
                detected_item_es=payload.detected_item_es,
                is_contamination_prevented=payload.is_contamination_prevented,
                contamination_reason=payload.contamination_reason,
            )
        ],
        team_code=payload.team_code,
        detection_source="manual_kiosk",
        is_demo=False,
    )

    await ws_manager.broadcast_kiosk(result.model_dump())
    await ws_manager.broadcast_dashboard(
        {
            "type": "event_recorded",
            "session_batch_id": result.session_batch_id,
            "categories": [item.category_id for item in result.items],
            "is_demo": False,
            "timestamp": utc_iso_now(),
        }
    )
    for alert in result.bin_alerts:
        await ws_manager.broadcast_dashboard(
            {
                "type": "bin_alert",
                "category_id": alert.category_id,
                "fill_percentage": alert.fill_percentage,
                "eta_label": alert.eta_label,
            }
        )
    return result
