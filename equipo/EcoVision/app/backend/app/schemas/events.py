from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rules import WasteCategoryId
from app.schemas.vision import NormalizedBBox

DetectionSource = Literal[
    "live_yolo",
    "mock_vision",
    "manual_kiosk",
    "demo_seed",
]

ContaminationReason = Literal[
    "non_recyclable_intercepted",
    "low_confidence_redirected",
    "manual_correction_prevented",
]


class WasteEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_batch_id: str
    track_id: str | None = None
    category_id: WasteCategoryId
    confidence: float
    detection_source: DetectionSource
    estimated_weight_g: float
    estimated_volume_ml: float
    co2_saved_g: float
    eco_points_awarded: int
    team_code: str | None = None
    is_recyclable: bool
    is_contamination_prevented: bool
    contamination_reason: ContaminationReason | None = None
    is_corrected: bool
    is_demo: bool
    created_at: datetime


class EventListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[WasteEventRead]


class ManualEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: WasteCategoryId
    detected_item_es: str | None = Field(default=None, max_length=96)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    team_code: str | None = Field(default=None, max_length=24)
    is_contamination_prevented: bool = False
    contamination_reason: ContaminationReason | None = None


class ConfirmedBatchItem(BaseModel):
    event_id: int
    track_id: str | None = None
    category_id: WasteCategoryId
    detected_item_es: str | None = None
    confidence: float
    co2_saved_g: float
    eco_points_awarded: int
    bbox: NormalizedBBox | None = None


class BinAlertSummary(BaseModel):
    category_id: WasteCategoryId
    fill_percentage: float
    eta_label: str


class BatchConfirmResponse(BaseModel):
    type: Literal["batch_confirmed"] = "batch_confirmed"
    timestamp: str
    session_batch_id: str
    camera_id: str | None = None
    camera_label: str | None = None
    event_ids: list[int]
    items: list[ConfirmedBatchItem]
    total_points_awarded: int
    total_co2_saved_g: float
    team_code: str
    team_streak: int
    qr_token: str
    qr_claim_path: str
    bin_alerts: list[BinAlertSummary]
