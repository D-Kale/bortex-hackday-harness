from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timedelta

from sqlmodel import Session, select

from app.core.rules_loader import get_category_map
from app.db.models import ActiveLearningItem, WasteEvent, utc_now
from app.schemas.analytics import (
    AnalyticsInsightsResponse,
    AnalyticsSummary,
    CategoryBreakdown,
    ContaminationMetrics,
    DataQualityMetrics,
    DataScope,
    EnvironmentalEquivalences,
    OperationalRecommendation,
    TimeseriesBucket,
    TimeseriesResponse,
)
from app.schemas.events import ContaminationReason
from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.services.bin_service import ensure_utc, get_bins_status


def _query_scoped_events(
    session: Session,
    *,
    data_scope: DataScope,
    hours: int | None = None,
    now: datetime | None = None,
) -> list[WasteEvent]:
    stmt = select(WasteEvent)
    if data_scope == "real_only":
        stmt = stmt.where(WasteEvent.is_demo == False)  # noqa: E712
    elif data_scope == "demo_only":
        stmt = stmt.where(WasteEvent.is_demo == True)  # noqa: E712

    events = list(session.exec(stmt).all())
    if hours is None:
        return events

    current_time = ensure_utc(now) if now is not None else utc_now()
    cutoff = current_time - timedelta(hours=hours)
    return [ev for ev in events if ensure_utc(ev.created_at) >= cutoff]


def get_summary(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    hours: int = 24,
    now: datetime | None = None,
) -> AnalyticsSummary:
    current_time = ensure_utc(now) if now is not None else utc_now()
    events = _query_scoped_events(
        session, data_scope=data_scope, hours=hours, now=current_time
    )

    has_demo_row = session.exec(
        select(WasteEvent.id).where(WasteEvent.is_demo == True).limit(1)  # noqa: E712
    ).first()
    has_demo_data = has_demo_row is not None

    total_items = len(events)
    recycled_items = sum(1 for ev in events if ev.is_recyclable)
    non_recyclable_items = total_items - recycled_items
    recycling_rate_pct = (
        round((recycled_items / total_items) * 100.0, 2)
        if total_items > 0
        else 0.0
    )

    total_weight_g = sum(ev.estimated_weight_g for ev in events)
    total_co2_g = sum(ev.co2_saved_g for ev in events)
    contamination_prevented = sum(
        1 for ev in events if ev.is_contamination_prevented
    )
    contamination_rate_pct = (
        round((contamination_prevented / total_items) * 100.0, 2)
        if total_items > 0
        else 0.0
    )

    bins = get_bins_status(
        session, rules, data_scope=data_scope, now=current_time
    )
    active_alerts = sum(1 for b in bins if b.alert_active)

    by_category: list[CategoryBreakdown] = []
    for cat in rules.categories:
        cat_events = [ev for ev in events if ev.category_id == cat.id]
        count = len(cat_events)
        pct = round((count / total_items) * 100.0, 2) if total_items > 0 else 0.0
        by_category.append(
            CategoryBreakdown(
                category_id=cat.id,
                count=count,
                percentage=pct,
                estimated_weight_g=round(
                    sum(ev.estimated_weight_g for ev in cat_events), 2
                ),
                co2_saved_g=round(sum(ev.co2_saved_g for ev in cat_events), 2),
            )
        )

    return AnalyticsSummary(
        data_scope=data_scope,
        has_demo_data=has_demo_data,
        total_items=total_items,
        recycled_items=recycled_items,
        non_recyclable_items=non_recyclable_items,
        recycling_rate_pct=recycling_rate_pct,
        estimated_weight_kg=round(total_weight_g / 1000.0, 3),
        estimated_co2_saved_kg=round(total_co2_g / 1000.0, 3),
        contamination_prevented_count=contamination_prevented,
        contamination_prevented_rate_pct=contamination_rate_pct,
        active_alerts_count=active_alerts,
        by_category=by_category,
        methodology_disclaimer=rules.methodology_notes.disclaimer_es,
    )


def get_timeseries(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    hours: int = 24,
    now: datetime | None = None,
) -> TimeseriesResponse:
    current_time = ensure_utc(now) if now is not None else utc_now()
    end_hour = current_time.replace(minute=0, second=0, microsecond=0)
    start_hour = end_hour - timedelta(hours=max(1, hours) - 1)

    events = _query_scoped_events(
        session, data_scope=data_scope, hours=hours + 1, now=current_time
    )

    cat_ids: list[WasteCategoryId] = [cat.id for cat in rules.categories]
    bucket_map: dict[datetime, list[WasteEvent]] = {}
    for offset in range(max(1, hours)):
        h = start_hour + timedelta(hours=offset)
        bucket_map[h] = []

    for ev in events:
        ev_hour = ensure_utc(ev.created_at).replace(
            minute=0, second=0, microsecond=0
        )
        if ev_hour in bucket_map:
            bucket_map[ev_hour].append(ev)

    buckets: list[TimeseriesBucket] = []
    peak_hour: str | None = None
    peak_count = 0

    for h in sorted(bucket_map.keys()):
        h_events = bucket_map[h]
        total = len(h_events)
        recyclable = sum(1 for ev in h_events if ev.is_recyclable)
        non_recyclable = total - recyclable
        counts_by_cat: dict[WasteCategoryId, int] = {cid: 0 for cid in cat_ids}
        for ev in h_events:
            cid = ev.category_id
            if cid in counts_by_cat:
                counts_by_cat[cid] += 1  # type: ignore[index]

        hour_label = h.strftime("%H:00")
        if total > peak_count:
            peak_count = total
            peak_hour = hour_label

        buckets.append(
            TimeseriesBucket(
                hour_iso=h.isoformat().replace("+00:00", "Z"),
                hour_label=hour_label,
                total=total,
                recyclable=recyclable,
                non_recyclable=non_recyclable,
                by_category=counts_by_cat,
            )
        )

    return TimeseriesResponse(
        buckets=buckets,
        peak_hour=peak_hour,
        peak_count=peak_count,
    )


def get_contamination_metrics(
    session: Session,
    *,
    data_scope: DataScope = "all",
    hours: int | None = None,
) -> ContaminationMetrics:
    events = _query_scoped_events(session, data_scope=data_scope, hours=hours)
    prevented_events = [ev for ev in events if ev.is_contamination_prevented]

    counts: Counter[str] = Counter()
    for ev in prevented_events:
        reason = ev.contamination_reason or "non_recyclable_intercepted"
        counts[reason] += 1

    by_reason: dict[ContaminationReason, int] = {
        "non_recyclable_intercepted": counts["non_recyclable_intercepted"],
        "low_confidence_redirected": counts["low_confidence_redirected"],
        "manual_correction_prevented": counts["manual_correction_prevented"],
    }
    total_prevented = sum(by_reason.values())
    protected_batches = (
        math.ceil(total_prevented / 5) if total_prevented > 0 else 0
    )

    return ContaminationMetrics(
        total_prevented=total_prevented,
        by_reason=by_reason,
        estimated_protected_batches=protected_batches,
        methodology_note=(
            "Contabiliza residuos no reciclables interceptados, detecciones dudosas (<60%) "
            "redirigidas preventivamente y correcciones manuales hacia No Reciclable. "
            "Los lotes protegidos se estiman a razón de 1 lote limpio por cada 5 contaminantes evitados."
        ),
    )


def get_insights(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    hours: int = 24,
    active_prototypes_count: int = 0,
    empirical_benchmark_precision_pct: float = 84.85,
    now: datetime | None = None,
) -> AnalyticsInsightsResponse:
    """
    Compute deterministic prescriptive operational insights, tangible EPA-based
    environmental equivalences, circular value estimates, and AI data-quality
    governance metrics strictly from SQLite events and waste_rules.json (Rule 7 & 16).
    """
    current_time = ensure_utc(now) if now is not None else utc_now()
    events = _query_scoped_events(
        session, data_scope=data_scope, hours=hours, now=current_time
    )
    bins = get_bins_status(session, rules, data_scope=data_scope, now=current_time)
    timeseries = get_timeseries(
        session, rules, data_scope=data_scope, hours=min(hours, 24), now=current_time
    )
    cat_map = get_category_map(rules)
    eq_cfg = rules.impact_equivalences

    # 1. Environmental equivalences & circular value
    total_co2_g = sum(ev.co2_saved_g for ev in events)
    car_km = round(total_co2_g / max(eq_cfg.co2_g_per_car_km, 1e-3), 2)
    phone_charges = int(round(total_co2_g / max(eq_cfg.co2_g_per_phone_charge, 1e-3)))

    water_liters = 0.0
    circular_mxn = 0.0
    for ev in events:
        if not ev.is_recyclable:
            continue
        kg = ev.estimated_weight_g / 1000.0
        cid = ev.category_id
        water_liters += kg * float(eq_cfg.water_liters_per_kg.get(cid, 0.0))  # type: ignore[arg-type]
        circular_mxn += kg * float(eq_cfg.circular_value_mxn_per_kg.get(cid, 0.0))  # type: ignore[arg-type]

    # Predictive round optimization: compare fixed rounds vs bins actually needing attention
    bins_needing_attention = sum(1 for b in bins if b.fill_percentage >= 60.0)
    estimated_needed_rounds = max(1, min(eq_cfg.baseline_fixed_rounds_per_day, bins_needing_attention + 1))
    rounds_saved = max(0, eq_cfg.baseline_fixed_rounds_per_day - estimated_needed_rounds)

    equivalences = EnvironmentalEquivalences(
        car_km_avoided=car_km,
        phone_charges_equivalent=phone_charges,
        water_liters_saved=round(water_liters, 1),
        estimated_circular_value_mxn=round(circular_mxn, 2),
        estimated_rounds_saved_per_day=rounds_saved,
    )

    # 2. Live AI Data Quality & Governance metrics
    total_events = len(events)
    if total_events > 0:
        avg_conf_pct = round(
            (sum(ev.confidence for ev in events) / total_events) * 100.0, 1
        )
        high_conf_count = sum(
            1 for ev in events if ev.confidence >= rules.station_defaults.confidence_min
        )
        high_conf_rate = round((high_conf_count / total_events) * 100.0, 1)
        corrected_count = sum(1 for ev in events if ev.is_corrected)
        correction_rate = round((corrected_count / total_events) * 100.0, 1)
    else:
        avg_conf_pct = 0.0
        high_conf_rate = 0.0
        correction_rate = 0.0

    al_stmt = select(ActiveLearningItem)
    if data_scope == "real_only":
        al_stmt = al_stmt.where(ActiveLearningItem.is_demo == False)  # noqa: E712
    elif data_scope == "demo_only":
        al_stmt = al_stmt.where(ActiveLearningItem.is_demo == True)  # noqa: E712
    al_items = list(session.exec(al_stmt).all())
    pending_al = sum(1 for i in al_items if i.status == "pending")
    verified_al = sum(1 for i in al_items if i.status in ("verified", "exported"))

    data_quality = DataQualityMetrics(
        avg_confidence_pct=avg_conf_pct,
        high_confidence_rate_pct=high_conf_rate,
        manual_correction_rate_pct=correction_rate,
        pending_active_learning_count=pending_al,
        verified_active_learning_count=verified_al,
        active_prototypes_count=max(0, active_prototypes_count),
        empirical_benchmark_precision_pct=round(float(empirical_benchmark_precision_pct), 2),
    )

    # 3. Deterministic prescriptive recommendations (max 4, prioritized)
    recommendations: list[OperationalRecommendation] = []

    alert_bins = sorted(
        [b for b in bins if b.alert_active],
        key=lambda b: b.fill_percentage,
        reverse=True,
    )
    if alert_bins:
        top_bin = alert_bins[0]
        top_rule = cat_map[top_bin.category_id]
        recommendations.append(
            OperationalRecommendation(
                severity="critical",
                title=f"Priorizar vaciado de {top_rule.display_name}",
                detail=(
                    f"Supera el umbral de {rules.station_defaults.bin_alert_threshold_pct:.0f}% "
                    f"({top_bin.fill_percentage:.0f}% lleno, {top_bin.eta_label}). "
                    f"Programar recolección dirigida ahorra ~{rounds_saved} rondas innecesarias/día."
                ),
                metric_highlight=f"{top_bin.fill_percentage:.0f}% · {top_bin.eta_label}",
            )
        )
    else:
        fullest = max(bins, key=lambda b: b.fill_percentage, default=None)
        if fullest is not None:
            fullest_rule = cat_map[fullest.category_id]
            recommendations.append(
                OperationalRecommendation(
                    severity="opportunity",
                    title="Operación de contenedores bajo control",
                    detail=(
                        f"El contenedor con mayor carga es {fullest_rule.display_name} "
                        f"({fullest.fill_percentage:.0f}%). La telemetría predictiva evita "
                        f"~{rounds_saved} rondas fijas innecesarias al día."
                    ),
                    metric_highlight=f"Máx. {fullest.fill_percentage:.0f}%",
                )
            )

    if total_events > 0 and timeseries.peak_hour is not None and timeseries.peak_count > 0:
        peak_share = round((timeseries.peak_count / total_events) * 100.0, 1)
        recommendations.append(
            OperationalRecommendation(
                severity="opportunity",
                title=f"Concentración pico detectada a las {timeseries.peak_hour}",
                detail=(
                    f"El {peak_share:.0f}% de los descartes ({timeseries.peak_count} ítems) se "
                    f"registró en la franja de las {timeseries.peak_hour}. Se recomienda "
                    "alinear la ronda preventiva de limpieza inmediatamente después de esa hora."
                ),
                metric_highlight=f"{timeseries.peak_hour} ({peak_share:.0f}%)",
            )
        )

    recyclable_counts = Counter(
        ev.category_id for ev in events if ev.is_recyclable
    )
    if recyclable_counts:
        dom_cat_id, dom_count = recyclable_counts.most_common(1)[0]
        dom_rule = cat_map[dom_cat_id]  # type: ignore[index]
        dom_share = round((dom_count / total_events) * 100.0, 1)
        recommendations.append(
            OperationalRecommendation(
                severity="opportunity",
                title=f"Material líder recuperado: {dom_rule.display_name}",
                detail=(
                    f"Representa el {dom_share:.0f}% del flujo total ({dom_count} unidades) "
                    f"y aporta valor circular estimado de ${circular_mxn:.2f} MXN en la ventana."
                ),
                metric_highlight=f"{dom_share:.0f}% · ${circular_mxn:.2f} MXN",
            )
        )

    if pending_al > 0:
        recommendations.append(
            OperationalRecommendation(
                severity="quality",
                title=f"{pending_al} muestra(s) lista(s) para calibración instantánea",
                detail=(
                    "Aprobar las correcciones pendientes en Active Learning activa la memoria "
                    "de prototipos en vivo (<1 ms) para mejorar la precisión sobre los residuos locales."
                ),
                metric_highlight=f"{pending_al} pendientes · {active_prototypes_count} activas",
            )
        )
    elif total_events > 0:
        recommendations.append(
            OperationalRecommendation(
                severity="quality",
                title="Calidad de datos IA saludable en estación",
                detail=(
                    f"Confianza media de {avg_conf_pct:.1f}% con {high_conf_rate:.1f}% de "
                    f"certeza directa (>= {int(rules.station_defaults.confidence_min * 100)}%). "
                    f"Memoria de Active Learning activa con {active_prototypes_count} prototipo(s)."
                ),
                metric_highlight=f"{avg_conf_pct:.1f}% conf. media",
            )
        )

    return AnalyticsInsightsResponse(
        data_scope=data_scope,
        hours=hours,
        equivalences=equivalences,
        data_quality=data_quality,
        recommendations=recommendations[:4],
        methodology_note=(
            f"{rules.methodology_notes.disclaimer_es} "
            f"Referencias: {rules.methodology_notes.co2_basis}"
        ),
    )
