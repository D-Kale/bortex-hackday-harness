from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.events import BatchConfirmResponse
from app.schemas.rules import WasteCategoryId


class DemoStatusResponse(BaseModel):
    demo_active: bool
    real_events_count: int = Field(ge=0)
    demo_events_count: int = Field(ge=0)
    active_runs: int = Field(ge=0)


class DemoSeedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset: Literal["hackday_full"] = "hackday_full"
    events_count: int = Field(default=140, ge=20, le=500)


class DemoSeedResponse(BaseModel):
    status: Literal["ok"] = "ok"
    scenario_name: str
    events_inserted: int
    active_learning_seeded: int
    bins_in_alert: list[WasteCategoryId]


class DemoSimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: list[WasteCategoryId] = Field(min_length=1, max_length=4)
    team_code: str | None = Field(default="ING", max_length=24)
    confidence: float = Field(default=0.91, ge=0.0, le=1.0)


class DemoSimulateResponse(BaseModel):
    status: Literal["ok"] = "ok"
    batch: BatchConfirmResponse


class DemoResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Literal["demo_only", "all"] = "demo_only"
    confirm: bool = True


class DemoResetResponse(BaseModel):
    status: Literal["ok"] = "ok"
    scope: Literal["demo_only", "all"]
    events_deleted: int
    active_learning_deleted: int
    remaining_real_events: int
