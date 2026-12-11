from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlmodel import Session

from app.api.deps import (
    get_app_settings,
    get_rules,
    get_session,
    get_vision_worker,
    get_ws_manager,
)
from app.api.ws.manager import ConnectionManager
from app.core.config import Settings
from app.schemas.active_learning import (
    ActiveLearningCorrectRequest,
    ActiveLearningExportResponse,
    ActiveLearningItemRead,
    ActiveLearningListResponse,
    ActiveLearningReviewPatch,
    ActiveLearningStatus,
)
from app.schemas.analytics import DataScope
from app.schemas.rules import WasteRulesConfig
from app.services.active_learning_service import (
    export_verified_yolo,
    list_queue,
    resolve_crop_path,
    review_item,
    submit_correction,
)
from app.vision.worker import VisionWorker

router = APIRouter(prefix="/api/active-learning", tags=["active_learning"])


@router.post("/correct", response_model=ActiveLearningItemRead, status_code=201)
async def correct_detection(
    payload: ActiveLearningCorrectRequest,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
    worker: VisionWorker = Depends(get_vision_worker),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> ActiveLearningItemRead:
    item = submit_correction(
        session,
        rules,
        worker,
        settings.resolved_active_learning_images_dir,
        payload,
    )
    await ws_manager.broadcast_dashboard(
        {
            "type": "active_learning_added",
            "item_id": item.id,
            "corrected_category_id": item.corrected_category_id,
        }
    )
    return item


@router.get("/queue", response_model=ActiveLearningListResponse)
def get_active_learning_queue(
    status: ActiveLearningStatus | None = Query(default=None),
    data_scope: DataScope = Query(default="all"),
    session: Session = Depends(get_session),
) -> ActiveLearningListResponse:
    total, items = list_queue(session, status=status, data_scope=data_scope)
    return ActiveLearningListResponse(total=total, items=items)


@router.get("/images/{crop_filename:path}")
def get_crop_image(
    crop_filename: str,
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    crop_path = resolve_crop_path(
        settings.resolved_active_learning_images_dir, crop_filename
    )
    return FileResponse(crop_path, media_type="image/jpeg")


@router.patch("/{item_id}", response_model=ActiveLearningItemRead)
async def patch_active_learning_item(
    item_id: int,
    payload: ActiveLearningReviewPatch,
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
    worker: VisionWorker = Depends(get_vision_worker),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> ActiveLearningItemRead:
    updated = review_item(
        session,
        rules,
        item_id,
        payload,
        images_dir=settings.resolved_active_learning_images_dir,
        prototypes_path=settings.resolved_active_learning_prototypes_path,
        embedding_extractor=worker.extract_crop_embedding,
    )
    await ws_manager.broadcast_dashboard(
        {
            "type": "active_learning_updated",
            "item_id": updated.id,
            "status": updated.status,
            "corrected_category_id": updated.corrected_category_id,
        }
    )
    return updated


@router.post("/export", response_model=ActiveLearningExportResponse)
def export_active_learning_yolo(
    include_demo: bool = Query(default=False),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
) -> ActiveLearningExportResponse:
    return export_verified_yolo(
        session,
        rules,
        settings.resolved_active_learning_images_dir,
        settings.resolved_active_learning_exports_dir,
        include_demo=include_demo,
    )
