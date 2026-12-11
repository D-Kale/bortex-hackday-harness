from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db.models import QrClaimToken, utc_now


def test_qr_claim_idempotency_team_transfer_and_expiration(
    client: TestClient,
) -> None:
    """QA-10: Claim 200 transfers points cleanly, second claim 409, expired 410."""
    # Create a custom team
    team_res = client.post(
        "/api/teams",
        json={"team_code": "MKT", "name": "Marketing", "department": "Comercial"},
    )
    assert team_res.status_code == 201
    assert team_res.json()["team_code"] == "MKT"

    # Duplicate team_code rejected with 409
    dup_res = client.post(
        "/api/teams",
        json={"team_code": "mkt", "name": "Dup", "department": "Dup"},
    )
    assert dup_res.status_code == 409

    # Record event under default VIS team -> generates QR token (+20 pts for metal_cans)
    ev_res = client.post(
        "/api/events/manual",
        json={"category_id": "metal_cans", "confidence": 0.94},
    )
    assert ev_res.status_code == 201
    qr_token = ev_res.json()["qr_token"]
    assert ev_res.json()["team_code"] == "VIS"
    assert ev_res.json()["total_points_awarded"] == 20

    # Inspect token before claim
    detail_res = client.get(f"/api/claim/{qr_token}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["claimed"] is False
    assert detail["points"] == 20
    assert detail["items_count"] == 1

    # First claim reassigning from VIS -> MKT
    claim_res = client.post(
        f"/api/claim/{qr_token}",
        json={"team_code": "MKT", "claimed_by_label": "Ana"},
    )
    assert claim_res.status_code == 200
    claim_body = claim_res.json()
    assert claim_body["team_code"] == "MKT"
    assert claim_body["team"]["total_points"] == 20

    # Verify points transferred cleanly (VIS=0, MKT=20 — zero double-counting)
    teams = {t["team_code"]: t for t in client.get("/api/teams").json()["teams"]}
    assert teams["MKT"]["total_points"] == 20
    assert teams["VIS"]["total_points"] == 0

    # Second claim MUST fail with 409 TOKEN_ALREADY_CLAIMED
    second_res = client.post(
        f"/api/claim/{qr_token}",
        json={"team_code": "ING"},
    )
    assert second_res.status_code == 409
    assert second_res.json()["error_code"] == "TOKEN_ALREADY_CLAIMED"

    # Expired token MUST return 410 TOKEN_EXPIRED
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with Session(engine) as session:
        session.add(
            QrClaimToken(
                token="expired_tok_1",
                session_batch_id="batch-exp",
                team_code="VIS",
                points=15,
                co2_saved_g=45.0,
                items_count=1,
                categories_summary_json='[{"category_id":"plastic_pet","count":1}]',
                claimed=False,
                expires_at=utc_now() - timedelta(minutes=5),
                is_demo=False,
            )
        )
        session.commit()

    exp_get = client.get("/api/claim/expired_tok_1")
    assert exp_get.status_code == 410
    assert exp_get.json()["error_code"] == "TOKEN_EXPIRED"

    exp_post = client.post("/api/claim/expired_tok_1", json={"team_code": "ING"})
    assert exp_post.status_code == 410
