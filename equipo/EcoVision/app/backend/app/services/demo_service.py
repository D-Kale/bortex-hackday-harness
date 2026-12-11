from __future__ import annotations

import json
import random
from datetime import timedelta
from pathlib import Path

from sqlmodel import Session, select

from app.core.errors import EcoVisionError
from app.db.models import (
    ActiveLearningItem,
    BinEmptyingLog,
    BinState,
    DemoRun,
    QrClaimToken,
    WasteEvent,
    utc_now,
)
from app.schemas.demo import (
    DemoResetResponse,
    DemoSeedResponse,
    DemoSimulateRequest,
    DemoStatusResponse,
)
from app.schemas.events import BatchConfirmResponse, ContaminationReason
from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import NormalizedBBox
from app.services.bin_service import (
    ensure_utc,
    get_bins_status,
    recompute_bin_states,
)
from app.services.gamification_service import recompute_team_aggregates
from app.services.telemetry_service import BatchItemInput, record_confirmed_batch
from app.vision.cropper import save_bbox_crop
from app.vision.mock_detector import MockVisionDetector
from app.vision.prototype_memory import PrototypeMemory


def get_demo_status(session: Session) -> DemoStatusResponse:
    real_events = session.exec(
        select(WasteEvent.id).where(WasteEvent.is_demo == False)  # noqa: E712
    ).all()
    demo_events = session.exec(
        select(WasteEvent.id).where(WasteEvent.is_demo == True)  # noqa: E712
    ).all()
    active_runs = session.exec(
        select(DemoRun.id).where(DemoRun.active == True)  # noqa: E712
    ).all()
    return DemoStatusResponse(
        demo_active=len(demo_events) > 0 or len(active_runs) > 0,
        real_events_count=len(real_events),
        demo_events_count=len(demo_events),
        active_runs=len(active_runs),
    )


def seed_demo_data(
    session: Session,
    rules: WasteRulesConfig,
    images_dir: Path,
    *,
    preset: str = "hackday_full",
    events_count: int = 140,
) -> DemoSeedResponse:
    """
    Populate a realistic 24h Hackday scenario strictly tagged with is_demo=True
    (Rule 16): realistic peak hours, >=1 bin in alert (>=82%) with recent rate
    for ETA, contamination prevented breakdown, 4 teams, and 3 Active Learning crops.
    """
    now = utc_now()
    rng = random.Random(2026)

    # Ensure no prior active demo duplicates pile up if user presses seed twice
    _purge_demo_records(session, rules, images_dir, recompute=False)

    # Guarantee plastic_pet reaches >= 83% fill (50/60) with recent 4h pace for ETA
    pet_target = min(50, max(10, int(round(events_count * 0.36))))
    remaining = max(0, events_count - pet_target)
    other_weights: list[tuple[WasteCategoryId, float]] = [
        ("metal_cans", 0.28),
        ("paper_cardboard", 0.24),
        ("organic", 0.22),
        ("non_recyclable", 0.26),
    ]
    categories_plan: list[WasteCategoryId] = ["plastic_pet"] * pet_target
    for _ in range(remaining):
        r = rng.random()
        acc = 0.0
        chosen: WasteCategoryId = "non_recyclable"
        for cid, weight in other_weights:
            acc += weight
            if r <= acc:
                chosen = cid
                break
        categories_plan.append(chosen)

    rng.shuffle(categories_plan)
    teams_cycle = ["ING", "DIS", "OPS", "VIS"]

    # Weighted offsets (hours ago) emphasizing midday and afternoon peaks
    peak_hour_offsets = [0.2, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0, 20.0]

    pet_recent_assigned = 0
    inserted_events = 0
    for idx, cat_id in enumerate(categories_plan):
        if cat_id == "plastic_pet" and pet_recent_assigned < 18:
            # Place 18 PET items in the last 3.8 hours -> rate ~4.5 items/h -> realistic ETA
            hours_ago = rng.uniform(0.05, 3.8)
            pet_recent_assigned += 1
        else:
            base_h = peak_hour_offsets[idx % len(peak_hour_offsets)]
            hours_ago = max(0.05, min(23.5, base_h + rng.uniform(-0.35, 0.35)))

        event_ts = now - timedelta(hours=hours_ago)
        team_code = teams_cycle[idx % len(teams_cycle)]

        is_contam = False
        contam_reason: ContaminationReason | None = None
        conf = round(rng.uniform(0.76, 0.96), 4)
        if cat_id == "non_recyclable":
            is_contam = True
            mod = idx % 7
            if mod == 0:
                contam_reason = "low_confidence_redirected"
                conf = round(rng.uniform(0.42, 0.56), 4)
            elif mod == 1:
                contam_reason = "manual_correction_prevented"
            else:
                contam_reason = "non_recyclable_intercepted"

        record_confirmed_batch(
            session,
            rules,
            [
                BatchItemInput(
                    category_id=cat_id,
                    confidence=conf,
                    is_contamination_prevented=is_contam,
                    contamination_reason=contam_reason,
                )
            ],
            team_code=team_code,
            detection_source="demo_seed",
            is_demo=True,
            created_at=event_ts,
            commit=False,
        )
        inserted_events += 1

    # Seed 3 realistic Active Learning bounding-box crops (is_demo=True)
    mock = MockVisionDetector(rules)
    al_specs: list[tuple[str, WasteCategoryId, float, WasteCategoryId, NormalizedBBox, str]] = [
        (
            "low_confidence",
            "plastic_pet",
            0.52,
            "non_recyclable",
            NormalizedBBox(x1=0.30, y1=0.22, x2=0.70, y2=0.80),
            "Vaso encerado con restos de bebida (demo)",
        ),
        (
            "paper_box",
            "paper_cardboard",
            0.64,
            "non_recyclable",
            NormalizedBBox(x1=0.24, y1=0.20, x2=0.76, y2=0.80),
            "Caja de pizza con grasa (demo)",
        ),
        (
            "multi_can_napkin",
            "non_recyclable",
            0.58,
            "metal_cans",
            NormalizedBBox(x1=0.10, y1=0.24, x2=0.44, y2=0.78),
            "Lata aplastada con reflejo (demo)",
        ),
    ]

    for scen_name, orig_cat, orig_conf, corr_cat, bbox, note in al_specs:
        mock.set_scenario(scen_name)  # type: ignore[arg-type]
        frame = mock.generate_frame()
        crop_filename, _ = save_bbox_crop(frame, bbox, images_dir)
        session.add(
            ActiveLearningItem(
                event_id=None,
                crop_filename=crop_filename,
                original_category_id=orig_cat,
                original_confidence=orig_conf,
                corrected_category_id=corr_cat,
                bbox_normalized_json=json.dumps(bbox.model_dump()),
                frame_resolution="640x480",
                status="pending",
                notes=note,
                is_demo=True,
                created_at=now - timedelta(minutes=rng.randint(5, 90)),
            )
        )

    session.add(
        DemoRun(
            scenario_name=preset,
            events_inserted=inserted_events,
            active=True,
            created_at=now,
        )
    )

    recompute_bin_states(session, rules)
    recompute_team_aggregates(session)
    session.commit()

    bins_status = get_bins_status(session, rules, data_scope="all", now=now)
    bins_in_alert = [b.category_id for b in bins_status if b.alert_active]

    return DemoSeedResponse(
        scenario_name=preset,
        events_inserted=inserted_events,
        active_learning_seeded=len(al_specs),
        bins_in_alert=bins_in_alert,
    )


DEMO_DEFAULT_ITEM_LABELS_ES: dict[WasteCategoryId, str] = {
    "plastic_pet": "Botella de plástico PET",
    "metal_cans": "Lata de aluminio",
    "paper_cardboard": "Caja de cartón",
    "organic": "Cáscara / Resto orgánico",
    "non_recyclable": "Servilleta usada / No reciclable",
}


def simulate_live_event(
    session: Session,
    rules: WasteRulesConfig,
    payload: DemoSimulateRequest,
) -> BatchConfirmResponse:
    items = [
        BatchItemInput(
            category_id=cat_id,
            confidence=payload.confidence,
            detected_item_es=DEMO_DEFAULT_ITEM_LABELS_ES.get(cat_id),
        )
        for cat_id in payload.categories
    ]
    return record_confirmed_batch(
        session,
        rules,
        items,
        team_code=payload.team_code,
        detection_source="demo_seed",
        is_demo=True,
    )


def _purge_demo_records(
    session: Session,
    rules: WasteRulesConfig,
    images_dir: Path,
    *,
    recompute: bool = True,
) -> tuple[int, int]:
    now = utc_now()
    demo_al_items = list(
        session.exec(
            select(ActiveLearningItem).where(ActiveLearningItem.is_demo == True)  # noqa: E712
        ).all()
    )
    for item in demo_al_items:
        crop_path = images_dir / item.crop_filename
        if crop_path.exists():
            try:
                crop_path.unlink()
            except OSError:
                pass
        session.delete(item)

    demo_tokens = list(
        session.exec(
            select(QrClaimToken).where(QrClaimToken.is_demo == True)  # noqa: E712
        ).all()
    )
    for tok in demo_tokens:
        session.delete(tok)

    demo_events = list(
        session.exec(
            select(WasteEvent).where(WasteEvent.is_demo == True)  # noqa: E712
        ).all()
    )
    for ev in demo_events:
        session.delete(ev)

    demo_empty_logs = list(
        session.exec(
            select(BinEmptyingLog).where(BinEmptyingLog.is_demo == True)  # noqa: E712
        ).all()
    )
    for log in demo_empty_logs:
        session.delete(log)

    active_runs = list(
        session.exec(
            select(DemoRun).where(DemoRun.active == True)  # noqa: E712
        ).all()
    )
    for run in active_runs:
        run.active = False
        run.cleared_at = now
        session.add(run)

    session.flush()

    PrototypeMemory(images_dir.parent / "prototypes.json").purge(demo_only=True)

    if recompute:
        # Restore each bin's last_emptied_at to latest real emptying log (or now - 48h)
        real_logs = list(
            session.exec(
                select(BinEmptyingLog).where(BinEmptyingLog.is_demo == False)  # noqa: E712
            ).all()
        )
        latest_real_empty: dict[str, object] = {}
        for log in real_logs:
            ts = ensure_utc(log.emptied_at)
            prev = latest_real_empty.get(log.category_id)
            if prev is None or ts > prev:  # type: ignore[operator]
                latest_real_empty[log.category_id] = ts

        for cat in rules.categories:
            bin_state = session.get(BinState, cat.id)
            if bin_state is not None:
                restored_ts = latest_real_empty.get(cat.id)
                bin_state.last_emptied_at = (
                    restored_ts  # type: ignore[assignment]
                    if restored_ts is not None
                    else (now - timedelta(hours=48))
                )
                session.add(bin_state)

        recompute_bin_states(session, rules)
        recompute_team_aggregates(session)

    return len(demo_events), len(demo_al_items)


def reset_data(
    session: Session,
    rules: WasteRulesConfig,
    images_dir: Path,
    *,
    scope: str = "demo_only",
    confirm: bool = True,
) -> DemoResetResponse:
    if not confirm:
        raise EcoVisionError(
            detail="Reset operation requires confirm=true",
            error_code="VALIDATION_ERROR",
            status_code=400,
        )

    now = utc_now()
    if scope == "demo_only":
        events_deleted, al_deleted = _purge_demo_records(
            session, rules, images_dir, recompute=True
        )
        session.commit()
    elif scope == "all":
        all_al = list(session.exec(select(ActiveLearningItem)).all())
        for item in all_al:
            crop_path = images_dir / item.crop_filename
            if crop_path.exists():
                try:
                    crop_path.unlink()
                except OSError:
                    pass
            session.delete(item)

        for tok in session.exec(select(QrClaimToken)).all():
            session.delete(tok)

        all_events = list(session.exec(select(WasteEvent)).all())
        for ev in all_events:
            session.delete(ev)

        for log in session.exec(select(BinEmptyingLog)).all():
            session.delete(log)

        for run in session.exec(select(DemoRun).where(DemoRun.active == True)).all():  # noqa: E712
            run.active = False
            run.cleared_at = now
            session.add(run)

        for cat in rules.categories:
            bin_state = session.get(BinState, cat.id)
            if bin_state is not None:
                bin_state.last_emptied_at = now - timedelta(hours=48)
                session.add(bin_state)

        session.flush()
        PrototypeMemory(images_dir.parent / "prototypes.json").purge(demo_only=False)
        recompute_bin_states(session, rules)
        recompute_team_aggregates(session)
        session.commit()
        events_deleted = len(all_events)
        al_deleted = len(all_al)
    else:
        raise EcoVisionError(
            detail=f"Unsupported reset scope: {scope}",
            error_code="VALIDATION_ERROR",
            status_code=400,
        )

    remaining_real = len(
        session.exec(
            select(WasteEvent.id).where(WasteEvent.is_demo == False)  # noqa: E712
        ).all()
    )
    return DemoResetResponse(
        scope=scope,  # type: ignore[arg-type]
        events_deleted=events_deleted,
        active_learning_deleted=al_deleted,
        remaining_real_events=remaining_real,
    )
