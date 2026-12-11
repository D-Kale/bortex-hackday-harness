from __future__ import annotations

from datetime import timedelta
import logging

from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, select

from app.db.models import (
    ActiveLearningItem,
    BinEmptyingLog,
    BinState,
    DemoRun,
    QrClaimToken,
    Team,
    WasteEvent,
    utc_now,
)
from app.schemas.rules import WasteRulesConfig

logger = logging.getLogger(__name__)

# Explicitly reference all table models so metadata registers every table.
_REGISTERED_MODELS = (
    Team,
    BinState,
    BinEmptyingLog,
    WasteEvent,
    ActiveLearningItem,
    QrClaimToken,
    DemoRun,
)

DEFAULT_TEAMS: tuple[tuple[str, str, str, bool], ...] = (
    ("ING", "Ingeniería", "Tecnología", False),
    ("DIS", "Diseño", "Producto y UX", False),
    ("OPS", "Operaciones", "Logística y Sostenibilidad", False),
    ("VIS", "Visitantes", "General", True),
)


def init_db(engine: Engine, rules: WasteRulesConfig) -> None:
    """Create schema and idempotently seed base BinStates and default Teams."""
    SQLModel.metadata.create_all(engine)

    now = utc_now()
    initial_emptied_at = now - timedelta(hours=48)
    with Session(engine) as session:
        # 1. Sync BinState rows exclusively from waste_rules.json (SSOT)
        for category in rules.categories:
            existing_bin = session.get(BinState, category.id)
            if existing_bin is None:
                session.add(
                    BinState(
                        category_id=category.id,
                        current_items_count=0,
                        current_weight_g=0.0,
                        current_volume_ml=0.0,
                        max_capacity_items=category.metrics.bin_max_items,
                        max_capacity_volume_ml=category.metrics.bin_max_volume_ml,
                        fill_percentage=0.0,
                        alert_active=False,
                        last_emptied_at=initial_emptied_at,
                        updated_at=now,
                    )
                )
            else:
                existing_bin.max_capacity_items = category.metrics.bin_max_items
                existing_bin.max_capacity_volume_ml = category.metrics.bin_max_volume_ml
                existing_bin.updated_at = now
                session.add(existing_bin)

        # 2. Ensure base institutional teams exist without overwriting stats
        for team_code, name, department, is_default in DEFAULT_TEAMS:
            stmt = select(Team).where(Team.team_code == team_code)
            existing_team = session.exec(stmt).first()
            if existing_team is None:
                session.add(
                    Team(
                        team_code=team_code,
                        name=name,
                        department=department,
                        is_default=is_default,
                        created_at=now,
                    )
                )

        session.commit()

    logger.info(
        "Database initialized idempotently (%d bins, %d default teams verified)",
        len(rules.categories),
        len(DEFAULT_TEAMS),
    )
