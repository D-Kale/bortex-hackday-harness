from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import EcoVisionError
from app.services.active_learning_service import resolve_crop_path


def test_active_learning_crop_review_security_and_yolo_export(
    client: TestClient,
) -> None:
    """QA-06: BBox crop creation, path-traversal block, review PATCH, and YOLO export."""
    # Set mock scenario so worker RAM frame has realistic synthetic object
    client.post("/api/vision/mock/scenario", json={"scenario": "paper_box"})

    ev_res = client.post(
        "/api/events/manual",
        json={"category_id": "plastic_pet", "confidence": 0.57, "team_code": "ING"},
    )
    assert ev_res.status_code == 201
    event_id = ev_res.json()["event_ids"][0]

    corr_res = client.post(
        "/api/active-learning/correct",
        json={
            "event_id": event_id,
            "track_id": "trk_1",
            "original_category_id": "plastic_pet",
            "original_confidence": 0.57,
            "corrected_category_id": "paper_cardboard",
            "bbox": {"x1": 0.24, "y1": 0.20, "x2": 0.76, "y2": 0.80},
            "notes": "Caja mal clasificada",
        },
    )
    assert corr_res.status_code == 201
    item = corr_res.json()
    crop_filename = item["crop_filename"]
    assert crop_filename.startswith("crop_") and crop_filename.endswith(".jpg")
    assert item["status"] == "pending"

    # Valid crop image is served as JPEG
    img_res = client.get(f"/api/active-learning/images/{crop_filename}")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/jpeg"
    assert img_res.content[:2] == b"\xff\xd8"

    # Path-traversal attempts MUST be rejected at both service and HTTP layers
    images_dir = client.app.state.settings.resolved_active_learning_images_dir  # type: ignore[attr-defined]
    for raw_bad in ("../waste_rules.json", "..\\secret.jpg", "sub/crop_20261209_a1b2c3d4.jpg"):
        with pytest.raises(EcoVisionError) as exc_info:
            resolve_crop_path(images_dir, raw_bad)
        assert exc_info.value.status_code == 400
        assert exc_info.value.error_code == "INVALID_FILENAME"

    for bad_url_name in ("..%2F..%2Fetc%2Fpasswd", "not_a_crop.png", "sub/crop_20261209_a1b2c3d4.jpg"):
        bad_res = client.get(f"/api/active-learning/images/{bad_url_name}")
        assert bad_res.status_code == 400
        assert bad_res.json()["error_code"] == "INVALID_FILENAME"

    normalized_res = client.get("/api/active-learning/images/../waste_rules.json")
    assert normalized_res.status_code in (400, 404, 405)

    # Queue listing shows the pending item
    queue_res = client.get("/api/active-learning/queue?status=pending")
    assert queue_res.status_code == 200
    assert queue_res.json()["total"] == 1

    # Approve sample -> verified
    patch_res = client.patch(
        f"/api/active-learning/{item['id']}",
        json={"status": "verified", "notes": "Confirmado por operador"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "verified"
    assert patch_res.json()["reviewed_at"] is not None

    # Export verified samples to YOLO format
    exp_res = client.post("/api/active-learning/export")
    assert exp_res.status_code == 200
    exp_body = exp_res.json()
    assert exp_body["exported_count"] == 1
    assert exp_body["class_counts"] == {"paper_cardboard": 1}

    export_dir = Path(exp_body["export_dir"])
    assert (export_dir / "data.yaml").exists()
    assert (export_dir / "images" / crop_filename).exists()
    label_path = export_dir / "labels" / f"{Path(crop_filename).stem}.txt"
    assert label_path.exists()
    label_text = label_path.read_text(encoding="utf-8").strip()
    # paper_cardboard has yolo_class_id == 2
    assert label_text.startswith("2 ")

    # Item is now marked exported
    exported_q = client.get("/api/active-learning/queue?status=exported").json()
    assert exported_q["total"] == 1
