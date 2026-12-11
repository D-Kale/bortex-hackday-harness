from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from app.core.errors import EcoVisionError
from app.core.rules_loader import get_category_map
from app.db.models import BinEmptyingLog, BinState, WasteEvent, utc_now
from app.schemas.analytics import BinHealthStatus, BinStatusRead, DataScope
from app.schemas.rules import WasteCategoryId, WasteRulesConfig


def ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes into timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_eta_label(
    fill_percentage: float,
    eta_minutes: int | None,
) -> str:
    if fill_percentage >= 100.0:
        return "Lleno — vaciar ahora"
    if eta_minutes is None:
        return "Sin ritmo reciente"
    if eta_minutes <= 0:
        return "Lleno — vaciar ahora"
    if eta_minutes > 48 * 60:
        return "> 48h"
    if eta_minutes < 60:
        return f"~{eta_minutes} min"
    hours, minutes = divmod(eta_minutes, 60)
    if minutes == 0:
        return f"~{hours}h"
    return f"~{hours}h {minutes}m"


def _compute_fill_percentage(
    items_count: int,
    volume_ml: float,
    max_items: int,
    max_volume_ml: float,
) -> float:
    items_pct = (items_count / max(1, max_items)) * 100.0
    volume_pct = (volume_ml / max(1.0, max_volume_ml)) * 100.0
    return round(min(100.0, max(items_pct, volume_pct)), 1)


def _resolve_bin_status(
    fill_percentage: float, alert_threshold_pct: float
) -> tuple[bool, BinHealthStatus]:
    alert_active = fill_percentage >= alert_threshold_pct
    if fill_percentage >= 90.0:
        return alert_active, "critical"
    if alert_active:
        return alert_active, "warning"
    return False, "normal"


def _scope_matches(is_demo: bool, data_scope: DataScope) -> bool:
    if data_scope == "all":
        return True
    if data_scope == "real_only":
        return not is_demo
    return is_demo


def recompute_bin_states(
    session: Session,
    rules: WasteRulesConfig,
) -> list[BinState]:
    """
    Deterministically recompute materialized bin_states rows from WasteEvents
    occurring strictly after each bin's last_emptied_at timestamp.
    """
    now = utc_now()
    threshold = rules.station_defaults.bin_alert_threshold_pct
    all_events = session.exec(select(WasteEvent)).all()
    events_by_cat: dict[str, list[WasteEvent]] = {}
    for ev in all_events:
        events_by_cat.setdefault(ev.category_id, []).append(ev)

    updated_bins: list[BinState] = []
    for cat in rules.categories:
        bin_state = session.get(BinState, cat.id)
        if bin_state is None:
            bin_state = BinState(
                category_id=cat.id,
                max_capacity_items=cat.metrics.bin_max_items,
                max_capacity_volume_ml=cat.metrics.bin_max_volume_ml,
                last_emptied_at=now - timedelta(hours=48),
                updated_at=now,
            )

        last_emptied = ensure_utc(bin_state.last_emptied_at)
        active_events = [
            ev
            for ev in events_by_cat.get(cat.id, [])
            if ensure_utc(ev.created_at) > last_emptied
        ]

        items_count = len(active_events)
        weight_g = round(sum(ev.estimated_weight_g for ev in active_events), 2)
        volume_ml = round(sum(ev.estimated_volume_ml for ev in active_events), 2)
        fill_pct = _compute_fill_percentage(
            items_count,
            volume_ml,
            cat.metrics.bin_max_items,
            cat.metrics.bin_max_volume_ml,
        )
        alert_active, _ = _resolve_bin_status(fill_pct, threshold)

        bin_state.current_items_count = items_count
        bin_state.current_weight_g = weight_g
        bin_state.current_volume_ml = volume_ml
        bin_state.max_capacity_items = cat.metrics.bin_max_items
        bin_state.max_capacity_volume_ml = cat.metrics.bin_max_volume_ml
        bin_state.fill_percentage = fill_pct
        bin_state.alert_active = alert_active
        bin_state.updated_at = now
        session.add(bin_state)
        updated_bins.append(bin_state)

    session.flush()
    return updated_bins


def get_bins_status(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    now: datetime | None = None,
) -> list[BinStatusRead]:
    """Compute live fill %, alert state, hourly rate, and ETA for all 5 bins."""
    current_time = ensure_utc(now) if now is not None else utc_now()
    cutoff_4h = current_time - timedelta(hours=4)
    cutoff_24h = current_time - timedelta(hours=24)
    threshold = rules.station_defaults.bin_alert_threshold_pct

    all_events = [
        ev
        for ev in session.exec(select(WasteEvent)).all()
        if _scope_matches(ev.is_demo, data_scope)
    ]
    events_by_cat: dict[str, list[WasteEvent]] = {}
    for ev in all_events:
        events_by_cat.setdefault(ev.category_id, []).append(ev)

    results: list[BinStatusRead] = []
    for cat in rules.categories:
        bin_state = session.get(BinState, cat.id)
        last_emptied = (
            ensure_utc(bin_state.last_emptied_at)
            if bin_state is not None
            else current_time - timedelta(hours=48)
        )

        cat_events = events_by_cat.get(cat.id, [])
        active_events = [
            ev for ev in cat_events if ensure_utc(ev.created_at) > last_emptied
        ]

        items_count = len(active_events)
        weight_g = round(sum(ev.estimated_weight_g for ev in active_events), 2)
        volume_ml = round(sum(ev.estimated_volume_ml for ev in active_events), 2)
        max_items = cat.metrics.bin_max_items
        max_vol = cat.metrics.bin_max_volume_ml

        fill_pct = _compute_fill_percentage(
            items_count, volume_ml, max_items, max_vol
        )
        alert_active, health_status = _resolve_bin_status(fill_pct, threshold)

        recent_4h = [
            ev
            for ev in active_events
            if ensure_utc(ev.created_at) >= cutoff_4h
            and ensure_utc(ev.created_at) <= current_time
        ]
        if recent_4h:
            rate_per_hour = len(recent_4h) / 4.0
        else:
            recent_24h = [
                ev
                for ev in cat_events
                if ensure_utc(ev.created_at) >= cutoff_24h
                and ensure_utc(ev.created_at) <= current_time
            ]
            rate_per_hour = len(recent_24h) / 24.0 if recent_24h else 0.0

        eta_minutes: int | None
        if fill_pct >= 100.0:
            eta_minutes = 0
        elif rate_per_hour > 0.0:
            remaining_by_items = max(0.0, float(max_items - items_count))
            avg_item_vol = max(1.0, cat.metrics.estimated_volume_ml)
            remaining_by_vol = max(0.0, (max_vol - volume_ml) / avg_item_vol)
            effective_remaining = min(remaining_by_items, remaining_by_vol)
            eta_minutes = max(
                1, int(round((effective_remaining / rate_per_hour) * 60.0))
            )
        else:
            eta_minutes = None

        eta_label = format_eta_label(fill_pct, eta_minutes)

        results.append(
            BinStatusRead(
                category_id=cat.id,
                current_items_count=items_count,
                current_weight_g=weight_g,
                current_volume_ml=volume_ml,
                max_capacity_items=max_items,
                max_capacity_volume_ml=max_vol,
                fill_percentage=fill_pct,
                alert_active=alert_active,
                items_per_hour_rate=round(rate_per_hour, 2),
                eta_minutes_to_full=eta_minutes,
                eta_label=eta_label,
                status=health_status,
                last_emptied_at=last_emptied,
            )
        )

    return results


def empty_bin(
    session: Session,
    rules: WasteRulesConfig,
    category_id: WasteCategoryId,
    *,
    operator_note: str | None = None,
    is_demo: bool = False,
) -> BinStatusRead:
    """Log operational bin emptying and reset fill level to 0%."""
    cat_map = get_category_map(rules)
    if category_id not in cat_map:
        raise EcoVisionError(
            detail=f"Unknown category_id: {category_id}",
            error_code="INVALID_CATEGORY",
            status_code=404,
        )

    bin_state = session.get(BinState, category_id)
    if bin_state is None:
        raise EcoVisionError(
            detail=f"Bin state not found for category: {category_id}",
            error_code="NOT_FOUND",
            status_code=404,
        )

    recompute_bin_states(session, rules)
    now = utc_now()

    session.add(
        BinEmptyingLog(
            category_id=category_id,
            fill_percentage_before=bin_state.fill_percentage,
            items_count_before=bin_state.current_items_count,
            weight_g_before=bin_state.current_weight_g,
            operator_note=operator_note,
            is_demo=is_demo,
            emptied_at=now,
        )
    )

    bin_state.current_items_count = 0
    bin_state.current_weight_g = 0.0
    bin_state.current_volume_ml = 0.0
    bin_state.fill_percentage = 0.0
    bin_state.alert_active = False
    bin_state.last_emptied_at = now
    bin_state.updated_at = now
    session.add(bin_state)
    session.commit()

    statuses = get_bins_status(session, rules, data_scope="all", now=now)
    for item in statuses:
        if item.category_id == category_id:
            return item
    raise EcoVisionError("Bin status unavailable after emptying", "NOT_FOUND", 404)
