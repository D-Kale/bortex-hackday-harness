from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_session, get_ws_manager
from app.api.ws.manager import ConnectionManager
from app.schemas.analytics import DataScope
from app.schemas.gamification import (
    QrClaimActionRequest,
    QrClaimActionResponse,
    QrClaimDetail,
    TeamCreate,
    TeamListResponse,
    TeamRead,
)
from app.services.gamification_service import (
    claim_token,
    create_team,
    get_claim_detail,
    list_teams,
)

router = APIRouter(prefix="/api", tags=["gamification"])


@router.get("/teams", response_model=TeamListResponse)
def get_teams(
    data_scope: DataScope = Query(default="all"),
    session: Session = Depends(get_session),
) -> TeamListResponse:
    return TeamListResponse(teams=list_teams(session, data_scope=data_scope))


@router.post("/teams", response_model=TeamRead, status_code=201)
def post_team(
    payload: TeamCreate,
    session: Session = Depends(get_session),
) -> TeamRead:
    return create_team(session, payload)


@router.get("/claim/{token}", response_model=QrClaimDetail)
def get_qr_claim(
    token: str,
    session: Session = Depends(get_session),
) -> QrClaimDetail:
    return get_claim_detail(session, token)


@router.post("/claim/{token}", response_model=QrClaimActionResponse)
async def post_qr_claim(
    token: str,
    payload: QrClaimActionRequest | None = None,
    session: Session = Depends(get_session),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> QrClaimActionResponse:
    req = payload or QrClaimActionRequest()
    result = claim_token(session, token, req)
    await ws_manager.broadcast_dashboard(
        {
            "type": "team_updated",
            "team_code": result.team_code,
            "total_points": result.team.total_points,
        }
    )
    return result
