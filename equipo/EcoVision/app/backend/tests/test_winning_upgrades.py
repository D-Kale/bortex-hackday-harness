from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.core.rules_loader import load_waste_rules
from app.schemas.vision import NormalizedBBox
from app.vision.material_classifier import MaterialClassificationResult
from app.vision.prototype_memory import (
    DESCRIPTOR_DIM,
    PrototypeMemory,
    extract_visual_descriptor,
)
from app.vision.yolo_detector import Stage1Candidate, fuse_stage1_and_stage2


def _make_synthetic_crop(color_bgr: tuple[int, int, int], stripe_bgr: tuple[int, int, int]) -> np.ndarray:
    img = np.full((120, 120, 3), color_bgr, dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (100, 100), stripe_bgr, -1)
    cv2.circle(img, (60, 60), 22, (245, 245, 245), 3)
    return img


def test_analytics_insights_empty_and_seeded_scopes(client: TestClient) -> None:
    empty_res = client.get("/api/analytics/insights?data_scope=all&hours=24")
    assert empty_res.status_code == 200
    empty_body = empty_res.json()
    assert empty_body["equivalences"]["car_km_avoided"] == 0.0
    assert empty_body["equivalences"]["estimated_circular_value_mxn"] == 0.0
    assert empty_body["data_quality"]["avg_confidence_pct"] == 0.0
    assert len(empty_body["recommendations"]) >= 1

    # Seed realistic 24h demo scenario
    seed_res = client.post("/api/demo/seed", json={"preset": "hackday_full", "events_count": 140})
    assert seed_res.status_code == 201

    # Record 1 real event to verify strict scope separation
    manual_res = client.post(
        "/api/events/manual",
        json={
            "category_id": "metal_cans",
            "confidence": 0.94,
            "team_code": "ING",
        },
    )
    assert manual_res.status_code == 201

    all_res = client.get("/api/analytics/insights?data_scope=all&hours=24")
    assert all_res.status_code == 200
    all_body = all_res.json()
    assert all_body["hours"] == 24
    assert all_body["equivalences"]["car_km_avoided"] > 0
    assert all_body["equivalences"]["phone_charges_equivalent"] > 0
    assert all_body["equivalences"]["water_liters_saved"] > 0
    assert all_body["equivalences"]["estimated_circular_value_mxn"] > 0
    assert all_body["data_quality"]["avg_confidence_pct"] >= 60.0
    assert all_body["data_quality"]["pending_active_learning_count"] == 3
    assert all_body["data_quality"]["empirical_benchmark_precision_pct"] >= 80.0
    assert 1 <= len(all_body["recommendations"]) <= 4
    # Seeded plastic_pet >= 80% should produce a critical recommendation
    assert any(r["severity"] == "critical" for r in all_body["recommendations"])

    real_res = client.get("/api/analytics/insights?data_scope=real_only&hours=24")
    assert real_res.status_code == 200
    real_body = real_res.json()
    assert real_body["data_scope"] == "real_only"
    assert real_body["data_quality"]["avg_confidence_pct"] == 94.0
    assert real_body["equivalences"]["estimated_circular_value_mxn"] > 0


def test_prototype_memory_descriptor_matching_and_hitl_fusion(tmp_path: Path) -> None:
    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    proto_path = tmp_path / "prototypes.json"
    memory = PrototypeMemory(proto_path, min_similarity=0.94)

    can_crop = _make_synthetic_crop((30, 160, 230), (20, 80, 190))
    bottle_crop = _make_synthetic_crop((210, 120, 20), (240, 200, 90))

    vec = extract_visual_descriptor(can_crop)
    assert vec is not None
    assert vec.shape == (DESCRIPTOR_DIM,)
    assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-4

    assert memory.upsert_from_bgr(
        item_id=101,
        crop_bgr=can_crop,
        category_id="metal_cans",
        item_label_es="Latas y Metales",
        is_demo=False,
    )

    # Slight brightness shift on same object must still match >= 0.94
    slightly_shifted = np.clip(can_crop.astype(np.int16) + 4, 0, 255).astype(np.uint8)
    hit = memory.match(slightly_shifted)
    assert hit is not None
    assert hit.category_id == "metal_cans"
    assert hit.item_id == 101
    assert hit.similarity >= 0.94

    # Distinct visual object must not trigger false override
    assert memory.match(bottle_crop) is None

    # Verify HITL prototype overrides coarse Stage-1 residual detection cleanly
    cand = Stage1Candidate(
        category_id="non_recyclable",
        raw_label="residual",
        detected_item_es="Residuo no reciclable",
        confidence=0.82,
        bbox=NormalizedBBox(x1=0.2, y1=0.2, x2=0.7, y2=0.8),
        protect_contaminant=True,
        coarse_waste_type="residual",
    )
    stage2_proto = MaterialClassificationResult(
        category_id="metal_cans",
        raw_label="hitl_proto:101",
        item_label_es="Latas y Metales (Calibrado HITL)",
        confidence=0.96,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.96,
            "paper_cardboard": 0.01,
            "organic": 0.01,
            "non_recyclable": 0.01,
        },
    )
    fused = fuse_stage1_and_stage2(cand, stage2_proto, rules.vision_precision)
    assert fused.category_id == "metal_cans"
    assert "Calibrado HITL" in fused.detected_item_es
    assert fused.confidence >= 0.90


def test_live_active_learning_approval_persists_and_demo_reset_isolates(
    client: TestClient, test_settings: Settings
) -> None:
    # 1. Submit a real correction from kiosk
    real_corr = client.post(
        "/api/active-learning/correct",
        json={
            "original_category_id": "non_recyclable",
            "original_confidence": 0.51,
            "corrected_category_id": "metal_cans",
            "bbox": {"x1": 0.20, "y1": 0.20, "x2": 0.70, "y2": 0.75},
            "notes": "Lata de prueba real",
        },
    )
    assert real_corr.status_code == 201
    real_id = real_corr.json()["id"]

    # Approve real item -> should persist live prototype immediately
    approve_real = client.patch(
        f"/api/active-learning/{real_id}",
        json={"status": "verified"},
    )
    assert approve_real.status_code == 200
    assert test_settings.resolved_active_learning_prototypes_path.exists()

    # 2. Seed demo and approve one demo Active Learning item
    assert client.post("/api/demo/seed", json={"events_count": 40}).status_code == 201
    demo_queue = client.get("/api/active-learning/queue?data_scope=demo_only").json()["items"]
    assert len(demo_queue) == 3
    demo_id = demo_queue[0]["id"]
    assert (
        client.patch(
            f"/api/active-learning/{demo_id}",
            json={"status": "verified"},
        ).status_code
        == 200
    )

    insights_all = client.get("/api/analytics/insights?data_scope=all").json()
    assert insights_all["data_quality"]["active_prototypes_count"] == 2

    # 3. Reset demo_only -> removes demo prototype but keeps real prototype intact!
    reset_res = client.post("/api/demo/reset", json={"scope": "demo_only", "confirm": True})
    assert reset_res.status_code == 200

    insights_after = client.get("/api/analytics/insights?data_scope=all").json()
    assert insights_after["data_quality"]["active_prototypes_count"] == 1

    # 4. Discard real item -> removes real prototype
    discard_res = client.patch(
        f"/api/active-learning/{real_id}",
        json={"status": "discarded"},
    )
    assert discard_res.status_code == 200
    insights_final = client.get("/api/analytics/insights?data_scope=all").json()
    assert insights_final["data_quality"]["active_prototypes_count"] == 0


def test_upgraded_esg_pdf_report_with_equivalences_and_insights(client: TestClient) -> None:
    assert client.post("/api/demo/seed", json={"events_count": 60}).status_code == 201

    t0 = time.perf_counter()
    pdf_res = client.get("/api/reports/esg.pdf?data_scope=all&hours=168")
    elapsed = time.perf_counter() - t0

    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 4000
    assert elapsed < 3.0
