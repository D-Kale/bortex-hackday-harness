from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_ecovision.db"
    al_dir = tmp_path / "active_learning"
    return Settings(
        ECOVISION_ENV="test",
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        WASTE_RULES_PATH="./config/waste_rules.json",
        ACTIVE_LEARNING_DIR=str(al_dir),
        VISION_MOCK_MODE=True,
    )


@pytest.fixture()
def client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
