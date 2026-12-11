from __future__ import annotations

import json
import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from sqlmodel import Session, select

from app.core.errors import EcoVisionError
from app.core.rules_loader import get_category_map
from app.db.models import QrClaimToken, Team, WasteEvent, utc_now
from app.schemas.events import (
    BatchConfirmResponse,
    BinAlertSummary,
    ConfirmedBatchItem,
    ContaminationReason,
    DetectionSource,
    WasteEventRead,
)
from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import NormalizedBBox, utc_iso_now
from app.services.bin_service import get_bins_status, recompute_bin_states
from app.services.gamification_service import recompute_team_aggregates


@dataclass(frozen=True)
class BatchItemInput:
    category_id: WasteCategoryId
    confidence: float
    detected_item_es: str | None = None
    track_id: str | None = None
    bbox: NormalizedBBox | None = None
    is_contamination_prevented: bool = False
    contamination_reason: ContaminationReason | None = None


def _resolve_team_code(session: Session, requested_code: str | None) -> str:
    if requested_code and requested_code.strip():
        clean = requested_code.strip().upper()
        found = session.exec(select(Team).where(Team.team_code == clean)).first()
        if found is not None:
            return found.team_code

    default_team = session.exec(
        select(Team).where(Team.is_default == True)  # noqa: E712
    ).first()
    if default_team is not None:
        return default_team.team_code

    any_team = session.exec(select(Team)).first()
    if any_team is not None:
        return any_team.team_code

    raise EcoVisionError(
        detail="No teams initialized in database",
        error_code="TEAM_NOT_FOUND",
        status_code=500,
    )


def record_confirmed_batch(
    session: Session,
    rules: WasteRulesConfig,
    items: list[BatchItemInput],
    *,
    team_code: str | None = None,
    detection_source: DetectionSource = "live_yolo",
    is_demo: bool = False,
    created_at: datetime | None = None,
    commit: bool = True,
) -> BatchConfirmResponse:
    """
    Persist a stabilized single- or multi-object waste disposal batch atomically,
    deriving all metrics strictly from waste_rules.json (Rule 7).
    """
    if not items:
        raise EcoVisionError(
            detail="Cannot record an empty waste batch",
            error_code="VALIDATION_ERROR",
            status_code=400,
        )

    cat_map = get_category_map(rules)
    resolved_team_code = _resolve_team_code(session, team_code)
    ts = created_at or utc_now()
    batch_id = str(uuid4())

    created_events: list[tuple[WasteEvent, NormalizedBBox | None, str]] = []
    category_counts: Counter[WasteCategoryId] = Counter()
    total_points = 0
    total_co2 = 0.0

    for item in items:
        rule = cat_map.get(item.category_id)
        if rule is None:
            raise EcoVisionError(
                detail=f"Unknown category_id: {item.category_id}",
                error_code="INVALID_CATEGORY",
                status_code=400,
            )

        is_contaminated = item.is_contamination_prevented
        contam_reason = item.contamination_reason
        if item.category_id == "non_recyclable" and not is_contaminated:
            is_contaminated = True
            contam_reason = contam_reason or "non_recyclable_intercepted"
        elif is_contaminated and contam_reason is None:
            contam_reason = "non_recyclable_intercepted"

        ev = WasteEvent(
            session_batch_id=batch_id,
            track_id=item.track_id,
            category_id=rule.id,
            confidence=round(float(item.confidence), 4),
            detection_source=detection_source,
            estimated_weight_g=rule.metrics.estimated_weight_g,
            estimated_volume_ml=rule.metrics.estimated_volume_ml,
            co2_saved_g=rule.metrics.co2_saved_g,
            eco_points_awarded=rule.metrics.eco_points,
            team_code=resolved_team_code,
            is_recyclable=rule.is_recyclable,
            is_contamination_prevented=is_contaminated,
            contamination_reason=contam_reason,
            is_corrected=False,
            is_demo=is_demo,
            created_at=ts,
        )
        session.add(ev)
        resolved_item_es = (
            item.detected_item_es.strip()
            if item.detected_item_es and item.detected_item_es.strip()
            else rule.display_name
        )
        created_events.append((ev, item.bbox, resolved_item_es))
        category_counts[rule.id] += 1
        total_points += rule.metrics.eco_points
        total_co2 += rule.metrics.co2_saved_g

    session.flush()

    summary_payload = [
        {"category_id": cat_id, "count": count}
        for cat_id, count in category_counts.items()
    ]
    qr_token = secrets.token_urlsafe(9)
    expires_at = ts + timedelta(
        minutes=rules.station_defaults.qr_token_ttl_minutes
    )
    session.add(
        QrClaimToken(
            token=qr_token,
            session_batch_id=batch_id,
            team_code=resolved_team_code,
            points=total_points,
            co2_saved_g=round(total_co2, 2),
            items_count=len(created_events),
            categories_summary_json=json.dumps(summary_payload),
            claimed=False,
            expires_at=expires_at,
            is_demo=is_demo,
            created_at=ts,
        )
    )

    recompute_bin_states(session, rules)
    recompute_team_aggregates(session)
    if commit:
        session.commit()
    else:
        session.flush()

    team = session.exec(
        select(Team).where(Team.team_code == resolved_team_code)
    ).first()
    team_streak = team.current_streak if team is not None else 1

    bins_status = get_bins_status(session, rules, data_scope="all")
    bin_alerts = [
        BinAlertSummary(
            category_id=b.category_id,
            fill_percentage=b.fill_percentage,
            eta_label=b.eta_label,
        )
        for b in bins_status
        if b.alert_active
    ]

    confirmed_items = [
        ConfirmedBatchItem(
            event_id=ev.id or 0,
            track_id=ev.track_id,
            category_id=ev.category_id,  # type: ignore[arg-type]
            detected_item_es=item_es,
            confidence=ev.confidence,
            co2_saved_g=ev.co2_saved_g,
            eco_points_awarded=ev.eco_points_awarded,
            bbox=bbox,
        )
        for ev, bbox, item_es in created_events
    ]

    return BatchConfirmResponse(
        timestamp=utc_iso_now(),
        session_batch_id=batch_id,
        event_ids=[item.event_id for item in confirmed_items],
        items=confirmed_items,
        total_points_awarded=total_points,
        total_co2_saved_g=round(total_co2, 2),
        team_code=resolved_team_code,
        team_streak=team_streak,
        qr_token=qr_token,
        qr_claim_path=f"/claim/{qr_token}",
        bin_alerts=bin_alerts,
    )


def list_events(
    session: Session,
    *,
    limit: int = 50,
    offset: int = 0,
    data_scope: str = "all",
    category_id: WasteCategoryId | None = None,
) -> tuple[int, list[WasteEventRead]]:
    stmt = select(WasteEvent)
    if data_scope == "real_only":
        stmt = stmt.where(WasteEvent.is_demo == False)  # noqa: E712
    elif data_scope == "demo_only":
        stmt = stmt.where(WasteEvent.is_demo == True)  # noqa: E712
    if category_id is not None:
        stmt = stmt.where(WasteEvent.category_id == category_id)

    all_matching = session.exec(
        stmt.order_by(WasteEvent.created_at.desc(), WasteEvent.id.desc())  # type: ignore[union-attr]
    ).all()
    total = len(all_matching)
    sliced = all_matching[offset : offset + limit]
    return total, [WasteEventRead.model_validate(ev) for ev in sliced]
