from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.rules import WasteCategoryId


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=80)
    department: str = Field(min_length=2, max_length=80)

    @field_validator("team_code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        clean = value.strip().upper()
        if not clean.replace("_", "").replace("-", "").isalnum():
            raise ValueError("team_code must be alphanumeric (may contain - or _)")
        return clean


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    team_code: str
    name: str
    department: str
    total_points: int
    total_items: int
    total_co2_saved_g: float
    current_streak: int
    best_streak: int
    is_default: bool


class TeamListResponse(BaseModel):
    teams: list[TeamRead]


class CategorySummaryCount(BaseModel):
    category_id: WasteCategoryId
    count: int = Field(ge=1)


class QrClaimDetail(BaseModel):
    token: str
    points: int
    co2_saved_g: float
    items_count: int
    categories_summary: list[CategorySummaryCount]
    team_code: str | None = None
    claimed: bool
    claimed_by_label: str | None = None
    claimed_at: datetime | None = None
    expired: bool
    teams_available: list[TeamRead]


class QrClaimActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_code: str | None = Field(default=None, max_length=24)
    claimed_by_label: str | None = Field(default=None, max_length=60)


class QrClaimActionResponse(BaseModel):
    status: str = "claimed"
    token: str
    team_code: str
    points: int
    co2_saved_g: float
    claimed_by_label: str | None = None
    claimed_at: datetime
    team: TeamRead
