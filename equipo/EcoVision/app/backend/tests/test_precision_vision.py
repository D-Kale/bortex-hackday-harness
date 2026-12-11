from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR
from app.core.rules_loader import load_waste_rules
from app.schemas.vision import NormalizedBBox, RawDetection
from app.vision.material_classifier import MaterialClassificationResult
from app.vision.tracker import MultiObjectStabilizer
from app.vision.yolo_detector import (
    Stage1Candidate,
    fuse_stage1_and_stage2,
    fuse_waste_detector_and_stage2,
    suppress_overlapping_candidates,
)


def _rules():
    return load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")


def test_open_vocab_and_stage2_rules_ssot_integrity() -> None:
    rules = _rules()
    assert rules.schema_version == "1.3.1"
    ov = rules.model_class_mappings.open_vocab_waste
    assert ov is not None
    assert len(ov.prompts) >= 40
    assert "human hand" in ov.ignore_classes
    assert "person" in ov.ignore_classes
    assert "smartphone" in ov.ignore_classes

    stage2_map = rules.model_class_mappings.stage2_material_classifier
    assert set(stage2_map.keys()) == {
        "battery",
        "biological",
        "cardboard",
        "clothes",
        "glass",
        "metal",
        "paper",
        "plastic",
        "shoes",
        "trash",
    }


def test_cross_class_nms_deduplicates_synonym_boxes() -> None:
    box_a = NormalizedBBox(x1=0.20, y1=0.20, x2=0.55, y2=0.80)
    box_a_syn = NormalizedBBox(x1=0.21, y1=0.21, x2=0.54, y2=0.79)
    box_b = NormalizedBBox(x1=0.62, y1=0.25, x2=0.92, y2=0.78)

    candidates = [
        Stage1Candidate(
            category_id="plastic_pet",
            raw_label="water bottle",
            detected_item_es="Botella de agua PET",
            confidence=0.61,
            bbox=box_a_syn,
        ),
        Stage1Candidate(
            category_id="plastic_pet",
            raw_label="plastic bottle",
            detected_item_es="Botella de plástico PET",
            confidence=0.74,
            bbox=box_a,
        ),
        Stage1Candidate(
            category_id="metal_cans",
            raw_label="aluminum soda can",
            detected_item_es="Lata de aluminio",
            confidence=0.69,
            bbox=box_b,
        ),
    ]

    kept = suppress_overlapping_candidates(candidates)
    assert len(kept) == 2
    assert kept[0].raw_label == "plastic bottle"
    assert kept[1].raw_label == "aluminum soda can"


def test_hybrid_fusion_agreement_preserves_specific_spanish_name() -> None:
    rules = _rules()
    cand = Stage1Candidate(
        category_id="metal_cans",
        raw_label="aluminum soda can",
        detected_item_es="Lata de aluminio",
        confidence=0.54,
        bbox=NormalizedBBox(x1=0.2, y1=0.2, x2=0.6, y2=0.8),
    )
    stage2 = MaterialClassificationResult(
        category_id="metal_cans",
        raw_label="Metal",
        item_label_es="Lata o metal reciclable",
        confidence=0.96,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.96,
            "paper_cardboard": 0.01,
            "organic": 0.01,
            "non_recyclable": 0.01,
        },
    )

    fused = fuse_stage1_and_stage2(cand, stage2, rules.vision_precision)
    assert fused.category_id == "metal_cans"
    assert fused.detected_item_es == "Lata de aluminio"
    assert fused.confidence >= 0.85


def test_hybrid_fusion_rescues_generic_or_weak_stage1() -> None:
    rules = _rules()
    generic_cand = Stage1Candidate(
        category_id="non_recyclable",
        raw_label="trash",
        detected_item_es="Residuo no reciclable",
        confidence=0.38,
        bbox=NormalizedBBox(x1=0.2, y1=0.2, x2=0.6, y2=0.8),
        is_generic=True,
    )
    stage2 = MaterialClassificationResult(
        category_id="paper_cardboard",
        raw_label="Cardboard",
        item_label_es="Cartón",
        confidence=0.94,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.01,
            "paper_cardboard": 0.94,
            "organic": 0.01,
            "non_recyclable": 0.03,
        },
    )

    fused = fuse_stage1_and_stage2(generic_cand, stage2, rules.vision_precision)
    assert fused.category_id == "paper_cardboard"
    assert fused.detected_item_es == "Cartón"
    assert fused.confidence >= 0.75


def test_hybrid_fusion_protects_contaminants_and_triggers_uncertainty_on_conflict() -> None:
    rules = _rules()
    napkin = Stage1Candidate(
        category_id="non_recyclable",
        raw_label="used napkin",
        detected_item_es="Servilleta usada",
        confidence=0.48,
        bbox=NormalizedBBox(x1=0.2, y1=0.2, x2=0.6, y2=0.8),
        protect_contaminant=True,
    )
    stage2_paper = MaterialClassificationResult(
        category_id="paper_cardboard",
        raw_label="Paper",
        item_label_es="Papel reciclable",
        confidence=0.92,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.01,
            "paper_cardboard": 0.92,
            "organic": 0.01,
            "non_recyclable": 0.05,
        },
    )

    # Never auto-reclassifies protected contaminant into recyclable paper!
    fused_guard = fuse_stage1_and_stage2(napkin, stage2_paper, rules.vision_precision)
    assert fused_guard.category_id == "non_recyclable"
    assert fused_guard.confidence < 0.60

    # Genuine disagreement between two recyclable materials -> UncertaintyCard (< 0.60)
    conflict_cand = Stage1Candidate(
        category_id="metal_cans",
        raw_label="metal can",
        detected_item_es="Lata metálica",
        confidence=0.55,
        bbox=NormalizedBBox(x1=0.2, y1=0.2, x2=0.6, y2=0.8),
    )
    stage2_plastic = MaterialClassificationResult(
        category_id="plastic_pet",
        raw_label="Plastic",
        item_label_es="Envase o residuo plástico",
        confidence=0.72,
        category_probs={
            "plastic_pet": 0.72,
            "metal_cans": 0.10,
            "paper_cardboard": 0.06,
            "organic": 0.02,
            "non_recyclable": 0.10,
        },
    )
    fused_conflict = fuse_stage1_and_stage2(
        conflict_cand, stage2_plastic, rules.vision_precision
    )
    assert fused_conflict.confidence < 0.60


def test_stabilizer_smooths_detected_item_es_and_propagates_to_manual_event(
    client: TestClient,
) -> None:
    rules = _rules()
    stabilizer = MultiObjectStabilizer(rules)
    box = NormalizedBBox(x1=0.25, y1=0.20, x2=0.65, y2=0.80)

    # 3 frames say "Botella de plástico PET", 1 noisy frame says "Botella de agua PET"
    labels = [
        "Botella de plástico PET",
        "Botella de plástico PET",
        "Botella de agua PET",
        "Botella de plástico PET",
    ]
    last_step = None
    for idx, label in enumerate(labels):
        last_step = stabilizer.update(
            [
                RawDetection(
                    category_id="plastic_pet",
                    raw_label="plastic bottle",
                    detected_item_es=label,
                    confidence=0.91,
                    bbox=box,
                )
            ],
            now=idx * 0.15,
        )

    assert last_step is not None
    assert last_step.tracked[0].detected_item_es == "Botella de plástico PET"

    res = client.post(
        "/api/events/manual",
        json={
            "category_id": "non_recyclable",
            "detected_item_es": "Vaso de unicel",
            "confidence": 0.52,
            "team_code": "VIS",
            "is_contamination_prevented": True,
            "contamination_reason": "low_confidence_redirected",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["items"][0]["detected_item_es"] == "Vaso de unicel"
    assert body["total_points_awarded"] == 5


def test_waste_yolo11_3c_fusion_recyclable_organic_and_residual() -> None:
    rules = _rules()
    box = NormalizedBBox(x1=0.20, y1=0.20, x2=0.70, y2=0.80)

    # 1. Recyclable stream -> Stage 2 selects exact metal_cans material
    rec_cand = Stage1Candidate(
        category_id="plastic_pet",
        raw_label="recyclable",
        detected_item_es="Residuo reciclable",
        confidence=0.86,
        bbox=box,
        coarse_waste_type="recyclable",
    )
    s2_metal = MaterialClassificationResult(
        category_id="metal_cans",
        raw_label="Metal",
        item_label_es="Lata o envase metálico",
        confidence=0.94,
        category_probs={
            "plastic_pet": 0.02,
            "metal_cans": 0.94,
            "paper_cardboard": 0.02,
            "organic": 0.01,
            "non_recyclable": 0.01,
        },
    )
    fused_metal = fuse_waste_detector_and_stage2(rec_cand, s2_metal, rules.vision_precision)
    assert fused_metal.category_id == "metal_cans"
    assert fused_metal.detected_item_es == "Lata o envase metálico"
    assert fused_metal.confidence >= 0.90

    # 2. Organic stream + Stage 2 biological agreement -> high-confidence organic
    org_cand = Stage1Candidate(
        category_id="organic",
        raw_label="organic",
        detected_item_es="Residuo orgánico / alimento",
        confidence=0.82,
        bbox=box,
        coarse_waste_type="organic",
    )
    s2_org = MaterialClassificationResult(
        category_id="organic",
        raw_label="Biological",
        item_label_es="Residuo orgánico / alimento",
        confidence=0.92,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.01,
            "paper_cardboard": 0.02,
            "organic": 0.92,
            "non_recyclable": 0.04,
        },
    )
    fused_org = fuse_waste_detector_and_stage2(org_cand, s2_org, rules.vision_precision)
    assert fused_org.category_id == "organic"
    assert fused_org.confidence >= 0.85

    # 3. Residual stream high confidence rescues ambiguous non-recyclable (anti-contamination)
    res_cand = Stage1Candidate(
        category_id="non_recyclable",
        raw_label="residual",
        detected_item_es="Residuo no reciclable",
        confidence=0.78,
        bbox=box,
        protect_contaminant=True,
        coarse_waste_type="residual",
    )
    s2_mild_paper = MaterialClassificationResult(
        category_id="paper_cardboard",
        raw_label="Paper",
        item_label_es="Papel reciclable",
        confidence=0.68,
        category_probs={
            "plastic_pet": 0.04,
            "metal_cans": 0.04,
            "paper_cardboard": 0.68,
            "organic": 0.04,
            "non_recyclable": 0.20,
        },
    )
    fused_res = fuse_waste_detector_and_stage2(res_cand, s2_mild_paper, rules.vision_precision)
    assert fused_res.category_id == "non_recyclable"
    assert fused_res.confidence >= 0.60


def test_vision_telemetry_endpoint_and_ws_large_cookie_guard_inc004(
    client: TestClient,
) -> None:
    """INC-004 regression: HTTP telemetry fallback works and websockets accepts >16 KB Cookie headers."""
    import websockets.http11 as ws_http11

    assert ws_http11.MAX_LINE_LENGTH >= 65536
    assert ws_http11.MAX_NUM_HEADERS >= 256

    # Verify websockets HTTP/1.1 parser accepts a 20 KB Cookie line without HeaderLineTooLong (431)
    huge_cookie = b"a=" + (b"x" * 20_000)
    raw_lines = iter(
        [
            b"GET /ws/kiosk HTTP/1.1\r\n",
            b"Host: localhost:8000\r\n",
            b"Upgrade: websocket\r\n",
            b"Connection: Upgrade\r\n",
            b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n",
            b"Sec-WebSocket-Version: 13\r\n",
            b"Cookie: " + huge_cookie + b"\r\n",
            b"\r\n",
        ]
    )

    def _read_line(max_len: int, exc_type: type[Exception]):
        line = next(raw_lines)
        if len(line) > max_len:
            raise exc_type("too long")
        return line
        yield  # pragma: no cover

    parser = ws_http11.Request.parse(_read_line)
    try:
        while True:
            next(parser)
    except StopIteration as stop:
        req = stop.value
    assert req.path == "/ws/kiosk"
    assert len(req.headers["Cookie"]) > 20_000

    # Verify HTTP telemetry fallback returns current scenario with Spanish item labels
    scen_res = client.post("/api/vision/mock/scenario", json={"scenario": "single_pet"})
    assert scen_res.status_code == 200

    import time

    body = None
    for _ in range(15):
        tel_res = client.get("/api/vision/telemetry")
        assert tel_res.status_code == 200
        body = tel_res.json()
        if body["detections"]:
            break
        time.sleep(0.05)

    assert body is not None
    assert body["type"] == "frame_telemetry"
    assert len(body["detections"]) == 1
    assert body["detections"][0]["detected_item_es"] == "Botella de plástico PET"


