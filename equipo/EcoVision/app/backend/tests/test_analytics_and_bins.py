from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db.models import utc_now
from app.services.telemetry_service import BatchItemInput, record_confirmed_batch


def test_bin_fill_eta_alert_and_empty_cycle(client: TestClient) -> None:
    """QA-07: 48/60 plastic_pet items over 4h -> 80.0%, alert=True, ETA=60m; empty resets to 0%."""
    engine = client.app.state.engine  # type: ignore[attr-defined]
    rules = client.app.state.rules  # type: ignore[attr-defined]
    now = utc_now()

    with Session(engine) as session:
        for idx in range(48):
            # Spread uniformly across last 3.9 hours -> 48 / 4.0h = 12.0 items/h
            ts = now - timedelta(minutes=int((idx + 1) * 4.8))
            record_confirmed_batch(
                session,
                rules,
                [BatchItemInput(category_id="plastic_pet", confidence=0.92)],
                team_code="ING",
                detection_source="mock_vision",
                is_demo=False,
                created_at=ts,
                commit=False,
            )
        session.commit()

    bins_res = client.get("/api/analytics/bins")
    assert bins_res.status_code == 200
    pet_bin = next(
        b for b in bins_res.json()["bins"] if b["category_id"] == "plastic_pet"
    )
    assert pet_bin["current_items_count"] == 48
    assert pet_bin["fill_percentage"] == 80.0
    assert pet_bin["alert_active"] is True
    assert pet_bin["status"] == "warning"
    assert pet_bin["items_per_hour_rate"] == 12.0
    assert pet_bin["eta_minutes_to_full"] == 60

    empty_res = client.post(
        "/api/analytics/bins/plastic_pet/empty",
        json={"operator_note": "Vaciado de prueba QA-07"},
    )
    assert empty_res.status_code == 200
    emptied = empty_res.json()
    assert emptied["fill_percentage"] == 0.0
    assert emptied["current_items_count"] == 0
    assert emptied["alert_active"] is False
    assert emptied["status"] == "normal"


def test_contamination_prevented_index_breakdown(client: TestClient) -> None:
    """QA-08: 3 non_recyclable + 2 low_confidence redirects + 1 manual correction -> 6 total."""
    # 3 standard non_recyclable interceptions
    for _ in range(3):
        r = client.post(
            "/api/events/manual",
            json={"category_id": "non_recyclable", "confidence": 0.88, "team_code": "OPS"},
        )
        assert r.status_code == 201

    # 2 low-confidence preventive redirects
    for _ in range(2):
        r = client.post(
            "/api/events/manual",
            json={
                "category_id": "non_recyclable",
                "confidence": 0.48,
                "team_code": "OPS",
                "is_contamination_prevented": True,
                "contamination_reason": "low_confidence_redirected",
            },
        )
        assert r.status_code == 201

    # 1 initially recyclable event corrected manually to non_recyclable via Active Learning
    rec_res = client.post(
        "/api/events/manual",
        json={"category_id": "plastic_pet", "confidence": 0.65, "team_code": "ING"},
    )
    assert rec_res.status_code == 201
    event_id = rec_res.json()["event_ids"][0]

    corr_res = client.post(
        "/api/active-learning/correct",
        json={
            "event_id": event_id,
            "original_category_id": "plastic_pet",
            "original_confidence": 0.65,
            "corrected_category_id": "non_recyclable",
            "bbox": {"x1": 0.2, "y1": 0.2, "x2": 0.6, "y2": 0.7},
            "notes": "Envase con aceite",
        },
    )
    assert corr_res.status_code == 201

    contam_res = client.get("/api/analytics/contamination")
    assert contam_res.status_code == 200
    body = contam_res.json()
    assert body["total_prevented"] == 6
    assert body["by_reason"]["non_recyclable_intercepted"] == 3
    assert body["by_reason"]["low_confidence_redirected"] == 2
    assert body["by_reason"]["manual_correction_prevented"] == 1
    assert body["estimated_protected_batches"] == 2

    summary = client.get("/api/analytics/summary").json()
    assert summary["contamination_prevented_count"] == 6

    ts_res = client.get("/api/analytics/timeseries?hours=24")
    assert ts_res.status_code == 200
    ts_body = ts_res.json()
    assert len(ts_body["buckets"]) == 24
    assert ts_body["peak_count"] >= 6


def test_dashboard_websocket_receives_live_events(client: TestClient) -> None:
    """Verify /ws/dashboard broadcasts event_recorded, bin_emptied and demo_state_changed."""
    with client.websocket_connect("/ws/dashboard") as ws:
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"

        ev_res = client.post(
            "/api/events/manual",
            json={"category_id": "metal_cans", "confidence": 0.93, "team_code": "DIS"},
        )
        assert ev_res.status_code == 201
        ev_msg = ws.receive_json()
        assert ev_msg["type"] == "event_recorded"
        assert ev_msg["categories"] == ["metal_cans"]
        assert ev_msg["is_demo"] is False

        empty_res = client.post("/api/analytics/bins/metal_cans/empty")
        assert empty_res.status_code == 200
        empty_msg = ws.receive_json()
        assert empty_msg["type"] == "bin_emptied"
        assert empty_msg["category_id"] == "metal_cans"

        demo_res = client.post("/api/demo/reset", json={"scope": "demo_only", "confirm": True})
        assert demo_res.status_code == 200
        demo_msg = ws.receive_json()
        assert demo_msg["type"] == "demo_state_changed"
        assert demo_msg["action"] == "reset"
