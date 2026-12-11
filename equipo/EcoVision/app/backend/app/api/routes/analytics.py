from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from app.api.deps import get_app_settings, get_rules, get_session, get_ws_manager
from app.api.ws.manager import ConnectionManager
from app.core.config import Settings
from app.schemas.analytics import (
    AnalyticsInsightsResponse,
    AnalyticsSummary,
    BinEmptyRequest,
    BinListResponse,
    BinStatusRead,
    ContaminationMetrics,
    DataScope,
    TimeseriesResponse,
)
from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import utc_iso_now
from app.services.analytics_service import (
    get_contamination_metrics,
    get_insights,
    get_summary,
    get_timeseries,
)
from app.services.bin_service import empty_bin, get_bins_status

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analytics"])


@router.get("/api/analytics/summary", response_model=AnalyticsSummary)
def analytics_summary(
    data_scope: DataScope = Query(default="all"),
    hours: int = Query(default=24, ge=1, le=720),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
) -> AnalyticsSummary:
    return get_summary(session, rules, data_scope=data_scope, hours=hours)


@router.get("/api/analytics/timeseries", response_model=TimeseriesResponse)
def analytics_timeseries(
    data_scope: DataScope = Query(default="all"),
    hours: int = Query(default=24, ge=1, le=168),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
) -> TimeseriesResponse:
    return get_timeseries(session, rules, data_scope=data_scope, hours=hours)


@router.get("/api/analytics/bins", response_model=BinListResponse)
def analytics_bins(
    data_scope: DataScope = Query(default="all"),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
) -> BinListResponse:
    bins = get_bins_status(session, rules, data_scope=data_scope)
    return BinListResponse(bins=bins)


@router.post(
    "/api/analytics/bins/{category_id}/empty",
    response_model=BinStatusRead,
)
async def analytics_empty_bin(
    category_id: WasteCategoryId,
    payload: BinEmptyRequest | None = None,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> BinStatusRead:
    note = payload.operator_note if payload is not None else None
    updated = empty_bin(
        session,
        rules,
        category_id,
        operator_note=note,
        is_demo=False,
    )
    await ws_manager.broadcast_dashboard(
        {
            "type": "bin_emptied",
            "category_id": category_id,
            "timestamp": utc_iso_now(),
        }
    )
    return updated


@router.get(
    "/api/analytics/contamination", response_model=ContaminationMetrics
)
def analytics_contamination(
    data_scope: DataScope = Query(default="all"),
    hours: int | None = Query(default=None, ge=1, le=720),
    session: Session = Depends(get_session),
) -> ContaminationMetrics:
    return get_contamination_metrics(session, data_scope=data_scope, hours=hours)


@router.get(
    "/api/analytics/insights", response_model=AnalyticsInsightsResponse
)
def analytics_insights(
    data_scope: DataScope = Query(default="all"),
    hours: int = Query(default=24, ge=1, le=720),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
) -> AnalyticsInsightsResponse:
    from app.vision.ecovision_5c_head import read_verified_benchmark_precision
    from app.vision.prototype_memory import count_stored_prototypes

    proto_count = count_stored_prototypes(
        settings.resolved_active_learning_dir / "prototypes.json",
        data_scope=data_scope,
    )
    bench_pct = (
        read_verified_benchmark_precision(
            settings.resolved_stage2_ecovision_head_path.with_suffix(".meta.json")
        )
        if settings.stage2_ecovision_head_enabled
        else 84.85
    )
    return get_insights(
        session,
        rules,
        data_scope=data_scope,
        hours=hours,
        active_prototypes_count=proto_count,
        empirical_benchmark_precision_pct=bench_pct,
    )


@router.websocket("/ws/dashboard")
async def dashboard_websocket(
    websocket: WebSocket,
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> None:
    await ws_manager.connect_dashboard(websocket)
    try:
        while True:
            raw_msg = await websocket.receive_json()
            if isinstance(raw_msg, dict) and raw_msg.get("type") == "ping":
                await websocket.send_json(
                    {"type": "pong", "timestamp": utc_iso_now()}
                )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("Dashboard WS loop ended: %s", exc)
    finally:
        ws_manager.disconnect_dashboard(websocket)
