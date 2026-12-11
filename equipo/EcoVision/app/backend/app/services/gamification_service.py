from __future__ import annotations

import json
from collections import defaultdict

from sqlmodel import Session, select

from app.core.errors import EcoVisionError
from app.db.models import QrClaimToken, Team, WasteEvent, utc_now
from app.schemas.analytics import DataScope
from app.schemas.gamification import (
    CategorySummaryCount,
    QrClaimActionRequest,
    QrClaimActionResponse,
    QrClaimDetail,
    TeamCreate,
    TeamRead,
)
from app.services.bin_service import ensure_utc


def _scope_matches(is_demo: bool, data_scope: DataScope) -> bool:
    if data_scope == "all":
        return True
    if data_scope == "real_only":
        return not is_demo
    return is_demo


def recompute_team_aggregates(session: Session) -> list[Team]:
    """Deterministically recompute team points, items, CO2 and streaks from WasteEvents."""
    teams = list(session.exec(select(Team)).all())
    events = list(
        session.exec(select(WasteEvent).order_by(WasteEvent.created_at)).all()
    )

    points_by_team: dict[str, int] = defaultdict(int)
    items_by_team: dict[str, int] = defaultdict(int)
    co2_by_team: dict[str, float] = defaultdict(float)
    batches_by_team: dict[str, set[str]] = defaultdict(set)

    for ev in events:
        if not ev.team_code:
            continue
        points_by_team[ev.team_code] += ev.eco_points_awarded
        items_by_team[ev.team_code] += 1
        co2_by_team[ev.team_code] += ev.co2_saved_g
        batches_by_team[ev.team_code].add(ev.session_batch_id)

    for team in teams:
        code = team.team_code
        streak = len(batches_by_team[code])
        team.total_points = points_by_team[code]
        team.total_items = items_by_team[code]
        team.total_co2_saved_g = round(co2_by_team[code], 2)
        team.current_streak = streak
        team.best_streak = max(team.best_streak, streak) if streak > 0 else 0
        session.add(team)

    session.flush()
    return teams


def list_teams(
    session: Session,
    *,
    data_scope: DataScope = "all",
) -> list[TeamRead]:
    """Return teams leaderboard sorted by descending total_points for the active scope."""
    teams = list(session.exec(select(Team)).all())
    events = [
        ev
        for ev in session.exec(select(WasteEvent)).all()
        if _scope_matches(ev.is_demo, data_scope)
    ]

    points_by_team: dict[str, int] = defaultdict(int)
    items_by_team: dict[str, int] = defaultdict(int)
    co2_by_team: dict[str, float] = defaultdict(float)
    batches_by_team: dict[str, set[str]] = defaultdict(set)

    for ev in events:
        if not ev.team_code:
            continue
        points_by_team[ev.team_code] += ev.eco_points_awarded
        items_by_team[ev.team_code] += 1
        co2_by_team[ev.team_code] += ev.co2_saved_g
        batches_by_team[ev.team_code].add(ev.session_batch_id)

    reads: list[TeamRead] = []
    for team in teams:
        code = team.team_code
        streak = len(batches_by_team[code])
        best = max(team.best_streak, streak) if data_scope == "all" else streak
        reads.append(
            TeamRead(
                id=team.id or 0,
                team_code=code,
                name=team.name,
                department=team.department,
                total_points=points_by_team[code],
                total_items=items_by_team[code],
                total_co2_saved_g=round(co2_by_team[code], 2),
                current_streak=streak,
                best_streak=best,
                is_default=team.is_default,
            )
        )

    reads.sort(key=lambda t: (-t.total_points, -t.total_items, t.name))
    return reads


def create_team(session: Session, payload: TeamCreate) -> TeamRead:
    existing = session.exec(
        select(Team).where(Team.team_code == payload.team_code)
    ).first()
    if existing is not None:
        raise EcoVisionError(
            detail=f"Team code '{payload.team_code}' already exists",
            error_code="TEAM_ALREADY_EXISTS",
            status_code=409,
        )

    team = Team(
        team_code=payload.team_code,
        name=payload.name.strip(),
        department=payload.department.strip(),
        is_default=False,
        created_at=utc_now(),
    )
    session.add(team)
    session.commit()
    session.refresh(team)
    return TeamRead.model_validate(team)


def get_claim_detail(session: Session, token_str: str) -> QrClaimDetail:
    token = session.get(QrClaimToken, token_str)
    if token is None:
        raise EcoVisionError(
            detail="QR claim token not found",
            error_code="NOT_FOUND",
            status_code=404,
        )

    now = utc_now()
    if ensure_utc(token.expires_at) < now:
        raise EcoVisionError(
            detail="QR claim token has expired",
            error_code="TOKEN_EXPIRED",
            status_code=410,
        )

    raw_summary = json.loads(token.categories_summary_json or "[]")
    categories_summary = [
        CategorySummaryCount.model_validate(entry) for entry in raw_summary
    ]
    teams = list_teams(session, data_scope="all")

    return QrClaimDetail(
        token=token.token,
        points=token.points,
        co2_saved_g=round(token.co2_saved_g, 2),
        items_count=token.items_count,
        categories_summary=categories_summary,
        team_code=token.team_code,
        claimed=token.claimed,
        claimed_by_label=token.claimed_by_label,
        claimed_at=token.claimed_at,
        expired=False,
        teams_available=teams,
    )


def claim_token(
    session: Session,
    token_str: str,
    payload: QrClaimActionRequest,
) -> QrClaimActionResponse:
    token = session.get(QrClaimToken, token_str)
    if token is None:
        raise EcoVisionError(
            detail="QR claim token not found",
            error_code="NOT_FOUND",
            status_code=404,
        )

    now = utc_now()
    if ensure_utc(token.expires_at) < now:
        raise EcoVisionError(
            detail="QR claim token has expired",
            error_code="TOKEN_EXPIRED",
            status_code=410,
        )

    if token.claimed:
        raise EcoVisionError(
            detail="QR claim token has already been claimed",
            error_code="TOKEN_ALREADY_CLAIMED",
            status_code=409,
        )

    target_code = (
        payload.team_code.strip().upper()
        if payload.team_code and payload.team_code.strip()
        else (token.team_code or "VIS")
    )
    target_team = session.exec(
        select(Team).where(Team.team_code == target_code)
    ).first()
    if target_team is None:
        raise EcoVisionError(
            detail=f"Team code '{target_code}' not found",
            error_code="TEAM_NOT_FOUND",
            status_code=404,
        )

    # If user claims points for a different team than the kiosk default,
    # transfer ownership cleanly on the batch events without double-counting.
    if token.team_code != target_code:
        batch_events = session.exec(
            select(WasteEvent).where(
                WasteEvent.session_batch_id == token.session_batch_id
            )
        ).all()
        for ev in batch_events:
            ev.team_code = target_code
            session.add(ev)
        token.team_code = target_code

    token.claimed = True
    token.claimed_by_label = (
        payload.claimed_by_label.strip()
        if payload.claimed_by_label and payload.claimed_by_label.strip()
        else None
    )
    token.claimed_at = now
    session.add(token)

    recompute_team_aggregates(session)
    session.commit()
    session.refresh(target_team)

    return QrClaimActionResponse(
        token=token.token,
        team_code=target_team.team_code,
        points=token.points,
        co2_saved_g=round(token.co2_saved_g, 2),
        claimed_by_label=token.claimed_by_label,
        claimed_at=now,
        team=TeamRead.model_validate(target_team),
    )
