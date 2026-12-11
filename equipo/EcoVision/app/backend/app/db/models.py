from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Team(SQLModel, table=True):
    __tablename__ = "teams"

    id: int | None = Field(default=None, primary_key=True)
    team_code: str = Field(max_length=24, unique=True, index=True)
    name: str = Field(max_length=80)
    department: str = Field(max_length=80)
    total_points: int = Field(default=0)
    total_items: int = Field(default=0)
    total_co2_saved_g: float = Field(default=0.0)
    current_streak: int = Field(default=0)
    best_streak: int = Field(default=0)
    is_default: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utc_now)


class BinState(SQLModel, table=True):
    __tablename__ = "bin_states"

    category_id: str = Field(max_length=32, primary_key=True)
    current_items_count: int = Field(default=0)
    current_weight_g: float = Field(default=0.0)
    current_volume_ml: float = Field(default=0.0)
    max_capacity_items: int = Field(ge=1)
    max_capacity_volume_ml: float = Field(gt=0.0)
    fill_percentage: float = Field(default=0.0)
    alert_active: bool = Field(default=False)
    last_emptied_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class BinEmptyingLog(SQLModel, table=True):
    __tablename__ = "bin_emptying_logs"

    id: int | None = Field(default=None, primary_key=True)
    category_id: str = Field(
        max_length=32,
        foreign_key="bin_states.category_id",
        index=True,
    )
    fill_percentage_before: float
    items_count_before: int
    weight_g_before: float
    operator_note: str | None = Field(default=None, max_length=200)
    is_demo: bool = Field(default=False, index=True)
    emptied_at: datetime = Field(default_factory=utc_now, index=True)


class WasteEvent(SQLModel, table=True):
    __tablename__ = "waste_events"
    __table_args__ = (
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="ck_waste_events_confidence_range",
        ),
        Index("ix_waste_events_demo_created", "is_demo", "created_at"),
    )

    id: int | None = Field(default=None, primary_key=True)
    session_batch_id: str = Field(max_length=36, index=True)
    track_id: str | None = Field(default=None, max_length=36)
    category_id: str = Field(
        max_length=32,
        foreign_key="bin_states.category_id",
        index=True,
    )
    confidence: float
    detection_source: str = Field(max_length=24)
    estimated_weight_g: float
    estimated_volume_ml: float
    co2_saved_g: float
    eco_points_awarded: int
    team_code: str | None = Field(
        default=None,
        max_length=24,
        foreign_key="teams.team_code",
        index=True,
    )
    is_recyclable: bool
    is_contamination_prevented: bool = Field(default=False)
    contamination_reason: str | None = Field(default=None, max_length=48)
    is_corrected: bool = Field(default=False)
    is_demo: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)


class ActiveLearningItem(SQLModel, table=True):
    __tablename__ = "active_learning_queue"

    id: int | None = Field(default=None, primary_key=True)
    event_id: int | None = Field(default=None, foreign_key="waste_events.id")
    crop_filename: str = Field(max_length=128)
    original_category_id: str = Field(max_length=32)
    original_confidence: float
    corrected_category_id: str = Field(max_length=32)
    bbox_normalized_json: str
    frame_resolution: str = Field(max_length=24)
    status: str = Field(default="pending", max_length=16, index=True)
    notes: str | None = Field(default=None, max_length=240)
    is_demo: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)
    reviewed_at: datetime | None = Field(default=None)


class QrClaimToken(SQLModel, table=True):
    __tablename__ = "qr_claim_tokens"

    token: str = Field(max_length=32, primary_key=True)
    session_batch_id: str = Field(max_length=36, index=True)
    team_code: str | None = Field(
        default=None,
        max_length=24,
        foreign_key="teams.team_code",
    )
    points: int
    co2_saved_g: float
    items_count: int
    categories_summary_json: str
    claimed: bool = Field(default=False)
    claimed_by_label: str | None = Field(default=None, max_length=60)
    claimed_at: datetime | None = Field(default=None)
    expires_at: datetime
    is_demo: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)


class DemoRun(SQLModel, table=True):
    __tablename__ = "demo_runs"

    id: int | None = Field(default=None, primary_key=True)
    scenario_name: str = Field(max_length=64)
    events_inserted: int
    active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utc_now)
    cleared_at: datetime | None = Field(default=None)
