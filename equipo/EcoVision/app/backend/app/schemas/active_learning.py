from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rules import WasteCategoryId
from app.schemas.vision import NormalizedBBox

ActiveLearningStatus = Literal["pending", "verified", "exported", "discarded"]


class ActiveLearningCorrectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: int | None = Field(default=None, ge=1)
    track_id: str | None = Field(default=None, max_length=64)
    camera_id: str | None = Field(default=None, max_length=32)
    original_category_id: WasteCategoryId
    original_confidence: float = Field(ge=0.0, le=1.0)
    corrected_category_id: WasteCategoryId
    bbox: NormalizedBBox
    notes: str | None = Field(default=None, max_length=240)


class ActiveLearningReviewPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "verified", "discarded"]
    corrected_category_id: WasteCategoryId | None = None
    notes: str | None = Field(default=None, max_length=240)


class ActiveLearningItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int | None = None
    crop_filename: str
    original_category_id: WasteCategoryId
    original_confidence: float
    corrected_category_id: WasteCategoryId
    bbox_normalized_json: str
    frame_resolution: str
    status: ActiveLearningStatus
    notes: str | None = None
    is_demo: bool
    created_at: datetime
    reviewed_at: datetime | None = None


class ActiveLearningListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[ActiveLearningItemRead]


class ActiveLearningExportResponse(BaseModel):
    export_dir: str
    exported_count: int = Field(ge=0)
    class_counts: dict[str, int]
