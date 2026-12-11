from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.config import BACKEND_DIR, Settings
from app.core.rules_loader import WasteRulesLoadError, load_waste_rules
from app.db.init_db import DEFAULT_TEAMS, init_db
from app.db.models import BinState, Team, WasteEvent
from app.db.session import build_engine


def test_load_valid_waste_rules() -> None:
    rules_path = BACKEND_DIR / "config" / "waste_rules.json"
    rules = load_waste_rules(rules_path)

    assert rules.schema_version == "1.3.1"
    assert rules.station_defaults.confidence_min == pytest.approx(0.60)
    assert rules.impact_equivalences.co2_g_per_car_km > 0
    assert rules.impact_equivalences.circular_value_mxn_per_kg["metal_cans"] > 0
    assert rules.station_defaults.stabilization_seconds == pytest.approx(0.65)
    assert rules.station_defaults.default_scan_mode == "single"
    assert rules.vision_precision.roi_enabled is True
    assert rules.vision_precision.post_confirm_hold_seconds == pytest.approx(1.8)
    assert rules.vision_precision.processed_zone_clear_seconds == pytest.approx(0.70)
    assert rules.vision_precision.bbox_ema_alpha == pytest.approx(0.45)
    assert rules.vision_precision.skin_rejection_max_ratio == pytest.approx(0.62)
    assert "clothes" in rules.vision_precision.stage2_ignore_classes
    assert rules.station_defaults.bin_alert_threshold_pct == pytest.approx(80.0)
    assert len(rules.categories) == 5

    ids = {cat.id for cat in rules.categories}
    assert ids == {
        "plastic_pet",
        "metal_cans",
        "paper_cardboard",
        "organic",
        "non_recyclable",
    }

    shapes = {cat.accessibility.shape for cat in rules.categories}
    assert len(shapes) == 5


def test_invalid_waste_rules_missing_category_fails_fast(tmp_path: Path) -> None:
    base_data = json.loads(
        (BACKEND_DIR / "config" / "waste_rules.json").read_text(encoding="utf-8")
    )
    base_data["categories"] = base_data["categories"][:-1]

    broken_path = tmp_path / "broken_rules.json"
    broken_path.write_text(json.dumps(base_data), encoding="utf-8")

    with pytest.raises(WasteRulesLoadError):
        load_waste_rules(broken_path)


def test_invalid_waste_rules_duplicate_shape_fails_fast(tmp_path: Path) -> None:
    base_data = json.loads(
        (BACKEND_DIR / "config" / "waste_rules.json").read_text(encoding="utf-8")
    )
    base_data["categories"][1]["accessibility"]["shape"] = base_data["categories"][0][
        "accessibility"
    ]["shape"]

    broken_path = tmp_path / "dup_shape_rules.json"
    broken_path.write_text(json.dumps(base_data), encoding="utf-8")

    with pytest.raises(WasteRulesLoadError):
        load_waste_rules(broken_path)


def test_invalid_waste_rules_corrupt_json_fails_fast(tmp_path: Path) -> None:
    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{not-valid-json", encoding="utf-8")

    with pytest.raises(WasteRulesLoadError):
        load_waste_rules(corrupt_path)


def test_init_db_is_idempotent_and_creates_all_seven_tables(
    test_settings: Settings,
) -> None:
    rules = load_waste_rules(test_settings.resolved_waste_rules_path)
    engine = build_engine(test_settings.resolved_database_url)
    try:
        init_db(engine, rules)
        init_db(engine, rules)

        table_names = set(inspect(engine).get_table_names())
        assert table_names == {
            "teams",
            "bin_states",
            "bin_emptying_logs",
            "waste_events",
            "active_learning_queue",
            "qr_claim_tokens",
            "demo_runs",
        }

        with Session(engine) as session:
            bins = session.exec(select(BinState)).all()
            teams = session.exec(select(Team)).all()
            assert len(bins) == 5
            assert len(teams) == len(DEFAULT_TEAMS)
            assert any(t.team_code == "VIS" and t.is_default for t in teams)
    finally:
        engine.dispose()


def test_sqlite_wal_foreign_keys_and_constraints_enforced(
    test_settings: Settings,
) -> None:
    rules = load_waste_rules(test_settings.resolved_waste_rules_path)
    engine = build_engine(test_settings.resolved_database_url)
    try:
        init_db(engine, rules)

        with engine.connect() as conn:
            fk_row = conn.execute(text("PRAGMA foreign_keys;")).fetchone()
            journal_row = conn.execute(text("PRAGMA journal_mode;")).fetchone()
            assert fk_row is not None and fk_row[0] == 1
            assert journal_row is not None and str(journal_row[0]).lower() == "wal"

        # Invalid category_id must be rejected by foreign key constraint
        with Session(engine) as session:
            session.add(
                WasteEvent(
                    session_batch_id="batch-1",
                    category_id="nonexistent_category",
                    confidence=0.9,
                    detection_source="mock_vision",
                    estimated_weight_g=10.0,
                    estimated_volume_ml=100.0,
                    co2_saved_g=5.0,
                    eco_points_awarded=10,
                    team_code="ING",
                    is_recyclable=True,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Confidence outside [0, 1] must be rejected by check constraint
        with Session(engine) as session:
            session.add(
                WasteEvent(
                    session_batch_id="batch-2",
                    category_id="plastic_pet",
                    confidence=1.5,
                    detection_source="mock_vision",
                    estimated_weight_g=28.0,
                    estimated_volume_ml=500.0,
                    co2_saved_g=45.0,
                    eco_points_awarded=15,
                    team_code="ING",
                    is_recyclable=True,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        engine.dispose()


def test_health_and_config_endpoints(client: TestClient) -> None:
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    health_body = health_res.json()
    assert health_body["status"] == "ok"
    assert health_body["db_ok"] is True
    assert health_body["db_journal_mode"] == "wal"
    assert health_body["vision_mode"] == "mock"
    assert health_body["rules_version"] == "1.3.1"
    assert health_body["demo_data_present"] is False

    rules_res = client.get("/api/config/waste-rules")
    assert rules_res.status_code == 200
    rules_body = rules_res.json()
    assert rules_body["schema_version"] == "1.3.1"
    assert len(rules_body["categories"]) == 5
    assert rules_body["station_defaults"]["stabilization_seconds"] == pytest.approx(0.65)
