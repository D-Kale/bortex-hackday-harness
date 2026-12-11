from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.events import ContaminationReason
from app.schemas.rules import WasteCategoryId

DataScope = Literal["all", "real_only", "demo_only"]
BinHealthStatus = Literal["normal", "warning", "critical"]


class CategoryBreakdown(BaseModel):
    category_id: WasteCategoryId
    count: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)
    estimated_weight_g: float = Field(ge=0.0)
    co2_saved_g: float = Field(ge=0.0)


class AnalyticsSummary(BaseModel):
    data_scope: DataScope
    has_demo_data: bool
    total_items: int = Field(ge=0)
    recycled_items: int = Field(ge=0)
    non_recyclable_items: int = Field(ge=0)
    recycling_rate_pct: float = Field(ge=0.0, le=100.0)
    estimated_weight_kg: float = Field(ge=0.0)
    estimated_co2_saved_kg: float = Field(ge=0.0)
    contamination_prevented_count: int = Field(ge=0)
    contamination_prevented_rate_pct: float = Field(ge=0.0, le=100.0)
    active_alerts_count: int = Field(ge=0)
    by_category: list[CategoryBreakdown]
    methodology_disclaimer: str


class TimeseriesBucket(BaseModel):
    hour_iso: str
    hour_label: str
    total: int = Field(ge=0)
    recyclable: int = Field(ge=0)
    non_recyclable: int = Field(ge=0)
    by_category: dict[WasteCategoryId, int]


class TimeseriesResponse(BaseModel):
    buckets: list[TimeseriesBucket]
    peak_hour: str | None = None
    peak_count: int = Field(default=0, ge=0)


class BinStatusRead(BaseModel):
    category_id: WasteCategoryId
    current_items_count: int = Field(ge=0)
    current_weight_g: float = Field(ge=0.0)
    current_volume_ml: float = Field(ge=0.0)
    max_capacity_items: int = Field(ge=1)
    max_capacity_volume_ml: float = Field(gt=0.0)
    fill_percentage: float = Field(ge=0.0, le=100.0)
    alert_active: bool
    items_per_hour_rate: float = Field(ge=0.0)
    eta_minutes_to_full: int | None = None
    eta_label: str
    status: BinHealthStatus
    last_emptied_at: datetime


class BinListResponse(BaseModel):
    bins: list[BinStatusRead]


class BinEmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator_note: str | None = Field(default=None, max_length=200)


class ContaminationMetrics(BaseModel):
    total_prevented: int = Field(ge=0)
    by_reason: dict[ContaminationReason, int]
    estimated_protected_batches: int = Field(ge=0)
    methodology_note: str


RecommendationSeverity = Literal["critical", "opportunity", "quality"]


class EnvironmentalEquivalences(BaseModel):
    car_km_avoided: float = Field(ge=0.0)
    phone_charges_equivalent: int = Field(ge=0)
    water_liters_saved: float = Field(ge=0.0)
    estimated_circular_value_mxn: float = Field(ge=0.0)
    estimated_rounds_saved_per_day: int = Field(ge=0)


class DataQualityMetrics(BaseModel):
    avg_confidence_pct: float = Field(ge=0.0, le=100.0)
    high_confidence_rate_pct: float = Field(ge=0.0, le=100.0)
    manual_correction_rate_pct: float = Field(ge=0.0, le=100.0)
    pending_active_learning_count: int = Field(ge=0)
    verified_active_learning_count: int = Field(ge=0)
    active_prototypes_count: int = Field(ge=0)
    empirical_benchmark_precision_pct: float = Field(default=84.85, ge=0.0, le=100.0)


class OperationalRecommendation(BaseModel):
    severity: RecommendationSeverity
    title: str
    detail: str
    metric_highlight: str


class AnalyticsInsightsResponse(BaseModel):
    data_scope: DataScope
    hours: int = Field(ge=1)
    equivalences: EnvironmentalEquivalences
    data_quality: DataQualityMetrics
    recommendations: list[OperationalRecommendation]
    methodology_note: str
