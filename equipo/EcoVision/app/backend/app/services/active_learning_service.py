from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session, select

from app.core.errors import EcoVisionError
from app.core.rules_loader import get_category_map
from app.db.models import ActiveLearningItem, WasteEvent, utc_now
from app.schemas.active_learning import (
    ActiveLearningCorrectRequest,
    ActiveLearningExportResponse,
    ActiveLearningItemRead,
    ActiveLearningReviewPatch,
    ActiveLearningStatus,
)
from app.schemas.analytics import DataScope
from app.schemas.rules import WasteRulesConfig
from app.services.bin_service import recompute_bin_states
from app.services.gamification_service import recompute_team_aggregates
from app.vision.cropper import save_bbox_crop
from app.vision.prototype_memory import EmbeddingExtractor, PrototypeMemory
from app.vision.worker import VisionWorker

SAFE_CROP_FILENAME_RE = re.compile(r"^crop_[0-9]{8}_[0-9a-f]{8}\.jpg$")


def resolve_crop_path(images_dir: Path, crop_filename: str) -> Path:
    """Strictly validate crop filename to block path-traversal attacks (Rule 12)."""
    if not SAFE_CROP_FILENAME_RE.match(crop_filename):
        raise EcoVisionError(
            detail="Invalid crop filename format",
            error_code="INVALID_FILENAME",
            status_code=400,
        )

    base_dir = images_dir.resolve()
    candidate = (base_dir / crop_filename).resolve()
    if candidate.parent != base_dir or not candidate.exists():
        raise EcoVisionError(
            detail="Crop image not found",
            error_code="NOT_FOUND",
            status_code=404,
        )
    return candidate


def submit_correction(
    session: Session,
    rules: WasteRulesConfig,
    worker: VisionWorker,
    images_dir: Path,
    payload: ActiveLearningCorrectRequest,
) -> ActiveLearningItemRead:
    """
    Save strictly the bounding-box crop from the latest RAM frame and enqueue
    a Human-in-the-Loop Active Learning sample (Rule 12).
    """
    cat_map = get_category_map(rules)
    corrected_rule = cat_map.get(payload.corrected_category_id)
    if corrected_rule is None:
        raise EcoVisionError(
            detail=f"Invalid corrected category: {payload.corrected_category_id}",
            error_code="INVALID_CATEGORY",
            status_code=400,
        )

    try:
        frame_bgr = worker.get_latest_frame_bgr(camera_id=payload.camera_id)
    except KeyError as exc:
        raise EcoVisionError(
            detail=f"Referenced camera_id '{payload.camera_id}' not found",
            error_code="NOT_FOUND",
            status_code=404,
        ) from exc
    frame_h, frame_w = frame_bgr.shape[:2]
    try:
        crop_filename, _ = save_bbox_crop(frame_bgr, payload.bbox, images_dir)
    except ValueError as exc:
        raise EcoVisionError(
            detail=str(exc),
            error_code="VALIDATION_ERROR",
            status_code=422,
        ) from exc

    is_demo_sample = False
    if payload.event_id is not None:
        event = session.get(WasteEvent, payload.event_id)
        if event is None:
            raise EcoVisionError(
                detail=f"Referenced event_id {payload.event_id} not found",
                error_code="NOT_FOUND",
                status_code=404,
            )
        was_recyclable = event.is_recyclable
        is_demo_sample = event.is_demo

        event.category_id = corrected_rule.id
        event.estimated_weight_g = corrected_rule.metrics.estimated_weight_g
        event.estimated_volume_ml = corrected_rule.metrics.estimated_volume_ml
        event.co2_saved_g = corrected_rule.metrics.co2_saved_g
        event.eco_points_awarded = corrected_rule.metrics.eco_points
        event.is_recyclable = corrected_rule.is_recyclable
        event.is_corrected = True
        if was_recyclable and not corrected_rule.is_recyclable:
            event.is_contamination_prevented = True
            event.contamination_reason = "manual_correction_prevented"
        elif corrected_rule.id == "non_recyclable" and not event.is_contamination_prevented:
            event.is_contamination_prevented = True
            event.contamination_reason = "manual_correction_prevented"
        session.add(event)
        recompute_bin_states(session, rules)
        recompute_team_aggregates(session)

    item = ActiveLearningItem(
        event_id=payload.event_id,
        crop_filename=crop_filename,
        original_category_id=payload.original_category_id,
        original_confidence=round(payload.original_confidence, 4),
        corrected_category_id=payload.corrected_category_id,
        bbox_normalized_json=json.dumps(payload.bbox.model_dump()),
        frame_resolution=f"{frame_w}x{frame_h}",
        status="pending",
        notes=payload.notes.strip() if payload.notes else None,
        is_demo=is_demo_sample,
        created_at=utc_now(),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return ActiveLearningItemRead.model_validate(item)


def list_queue(
    session: Session,
    *,
    status: ActiveLearningStatus | None = None,
    data_scope: DataScope = "all",
) -> tuple[int, list[ActiveLearningItemRead]]:
    stmt = select(ActiveLearningItem)
    if status is not None:
        stmt = stmt.where(ActiveLearningItem.status == status)
    if data_scope == "real_only":
        stmt = stmt.where(ActiveLearningItem.is_demo == False)  # noqa: E712
    elif data_scope == "demo_only":
        stmt = stmt.where(ActiveLearningItem.is_demo == True)  # noqa: E712

    items = list(
        session.exec(
            stmt.order_by(ActiveLearningItem.created_at.desc(), ActiveLearningItem.id.desc())  # type: ignore[union-attr]
        ).all()
    )
    return len(items), [ActiveLearningItemRead.model_validate(i) for i in items]


def review_item(
    session: Session,
    rules: WasteRulesConfig,
    item_id: int,
    patch: ActiveLearningReviewPatch,
    *,
    images_dir: Path | None = None,
    prototypes_path: Path | None = None,
    embedding_extractor: EmbeddingExtractor | None = None,
) -> ActiveLearningItemRead:
    item = session.get(ActiveLearningItem, item_id)
    if item is None:
        raise EcoVisionError(
            detail=f"Active Learning item {item_id} not found",
            error_code="NOT_FOUND",
            status_code=404,
        )

    cat_map = get_category_map(rules)
    if patch.corrected_category_id is not None:
        if patch.corrected_category_id not in cat_map:
            raise EcoVisionError(
                detail=f"Unknown category: {patch.corrected_category_id}",
                error_code="INVALID_CATEGORY",
                status_code=400,
            )
        item.corrected_category_id = patch.corrected_category_id

    item.status = patch.status
    if patch.notes is not None:
        item.notes = patch.notes.strip() or None
    item.reviewed_at = utc_now()
    session.add(item)
    session.commit()
    session.refresh(item)

    if prototypes_path is not None and item.id is not None:
        memory = PrototypeMemory(prototypes_path)
        if item.status == "verified" and images_dir is not None:
            rule = cat_map.get(item.corrected_category_id)  # type: ignore[arg-type]
            label_es = rule.display_name if rule is not None else item.corrected_category_id
            memory.upsert_from_image(
                item_id=item.id,
                image_path=images_dir / item.crop_filename,
                category_id=item.corrected_category_id,  # type: ignore[arg-type]
                item_label_es=label_es,
                is_demo=item.is_demo,
                embedding_extractor=embedding_extractor,
            )
        elif item.status == "discarded":
            memory.remove_by_item_id(item.id)

    return ActiveLearningItemRead.model_validate(item)


def export_verified_yolo(
    session: Session,
    rules: WasteRulesConfig,
    images_dir: Path,
    exports_dir: Path,
    *,
    include_demo: bool = False,
) -> ActiveLearningExportResponse:
    """Export verified Active Learning crops into a ready-to-train YOLO folder."""
    stmt = select(ActiveLearningItem).where(ActiveLearningItem.status == "verified")
    if not include_demo:
        stmt = stmt.where(ActiveLearningItem.is_demo == False)  # noqa: E712

    verified_items = list(session.exec(stmt).all())
    cat_map = get_category_map(rules)

    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_dir = (exports_dir / f"yolo_export_{ts_slug}").resolve()
    out_images = batch_dir / "images"
    out_labels = batch_dir / "labels"
    out_images.mkdir(parents=True, exist_ok=True)
    out_labels.mkdir(parents=True, exist_ok=True)

    class_counts: Counter[str] = Counter()
    exported_count = 0

    for item in verified_items:
        rule = cat_map.get(item.corrected_category_id)  # type: ignore[arg-type]
        if rule is None:
            continue
        src_img = images_dir / item.crop_filename
        if not src_img.exists():
            continue

        shutil.copy2(src_img, out_images / src_img.name)
        # Saved crop is already bounded tightly to the waste object (+ <=5% pad)
        label_line = f"{rule.yolo_class_id} 0.500000 0.500000 0.950000 0.950000\n"
        (out_labels / f"{src_img.stem}.txt").write_text(
            label_line, encoding="utf-8"
        )

        item.status = "exported"
        item.reviewed_at = utc_now()
        session.add(item)
        class_counts[rule.id] += 1
        exported_count += 1

    names_lines = "\n".join(
        f"  {cat.yolo_class_id}: {cat.id}"
        for cat in sorted(rules.categories, key=lambda c: c.yolo_class_id)
    )
    data_yaml = (
        f"path: {batch_dir.as_posix()}\n"
        "train: images\n"
        "val: images\n"
        "names:\n"
        f"{names_lines}\n"
    )
    (batch_dir / "data.yaml").write_text(data_yaml, encoding="utf-8")
    session.commit()

    return ActiveLearningExportResponse(
        export_dir=batch_dir.as_posix(),
        exported_count=exported_count,
        class_counts=dict(class_counts),
    )
