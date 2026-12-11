from __future__ import annotations

from fastapi.testclient import TestClient


def test_demo_seed_and_reversible_reset_preserves_real_events(
    client: TestClient,
) -> None:
    """QA-11: 2 real events + 140 demo seed + reset(demo_only) keeps strictly the 2 real events."""
    # 1. Record 2 real live events
    r1 = client.post(
        "/api/events/manual",
        json={"category_id": "plastic_pet", "confidence": 0.93, "team_code": "ING"},
    )
    r2 = client.post(
        "/api/events/manual",
        json={"category_id": "metal_cans", "confidence": 0.90, "team_code": "DIS"},
    )
    assert r1.status_code == 201 and r2.status_code == 201

    # 2. Seed realistic 24h demo scenario
    seed_res = client.post(
        "/api/demo/seed",
        json={"preset": "hackday_full", "events_count": 140},
    )
    assert seed_res.status_code == 201
    seed_body = seed_res.json()
    assert seed_body["events_inserted"] == 140
    assert seed_body["active_learning_seeded"] == 3
    assert "plastic_pet" in seed_body["bins_in_alert"]

    status_seeded = client.get("/api/demo/status").json()
    assert status_seeded["demo_active"] is True
    assert status_seeded["real_events_count"] == 2
    assert status_seeded["demo_events_count"] == 140

    # 3. Simulate live multi-object demo event (+2 demo events)
    sim_res = client.post(
        "/api/demo/simulate-event",
        json={"categories": ["metal_cans", "non_recyclable"], "team_code": "OPS"},
    )
    assert sim_res.status_code == 201
    assert len(sim_res.json()["batch"]["items"]) == 2

    # 4. Reversible reset (demo_only) MUST preserve exactly the 2 real events
    reset_res = client.post(
        "/api/demo/reset",
        json={"scope": "demo_only", "confirm": True},
    )
    assert reset_res.status_code == 200
    reset_body = reset_res.json()
    assert reset_body["events_deleted"] == 142
    assert reset_body["active_learning_deleted"] == 3
    assert reset_body["remaining_real_events"] == 2

    status_after = client.get("/api/demo/status").json()
    assert status_after["demo_active"] is False
    assert status_after["real_events_count"] == 2
    assert status_after["demo_events_count"] == 0

    # Verify bin_states and teams reflect strictly the 2 real events
    bins = {b["category_id"]: b for b in client.get("/api/analytics/bins").json()["bins"]}
    assert bins["plastic_pet"]["current_items_count"] == 1
    assert bins["metal_cans"]["current_items_count"] == 1
    assert bins["paper_cardboard"]["current_items_count"] == 0
    assert bins["plastic_pet"]["alert_active"] is False

    teams = {t["team_code"]: t for t in client.get("/api/teams").json()["teams"]}
    assert teams["ING"]["total_points"] == 15
    assert teams["DIS"]["total_points"] == 20
    assert teams["OPS"]["total_points"] == 0

    # 5. Full reset (scope=all) wipes everything cleanly to 0
    wipe_res = client.post(
        "/api/demo/reset",
        json={"scope": "all", "confirm": True},
    )
    assert wipe_res.status_code == 200
    assert wipe_res.json()["remaining_real_events"] == 0
    assert client.get("/api/analytics/summary").json()["total_items"] == 0
