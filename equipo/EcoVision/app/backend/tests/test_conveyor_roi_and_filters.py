from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR
from app.core.rules_loader import load_waste_rules
from app.schemas.vision import NormalizedBBox, RawDetection
from app.vision.material_classifier import MaterialClassificationResult
from app.vision.roi_and_filters import (
    crop_frame_to_roi,
    is_bottom_torso_slab,
    is_box_in_processed_zones,
    is_skin_dominated_box,
    map_roi_bbox_to_frame,
    overlaps_any_face,
    score_primary_candidate,
    smooth_bbox_ema,
)
from app.vision.tracker import MultiObjectStabilizer


def _rules():
    return load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")


def test_roi_crop_and_back_projection_accuracy() -> None:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    roi = (0.20, 0.10, 0.80, 0.90)
    cropped, eff = crop_frame_to_roi(frame, roi)
    assert cropped.shape[1] == 384
    assert cropped.shape[0] == 384

    center_roi_box = NormalizedBBox(x1=0.25, y1=0.25, x2=0.75, y2=0.75)
    mapped = map_roi_bbox_to_frame(center_roi_box, eff)
    assert mapped.x1 == pytest.approx(0.35, abs=0.01)
    assert mapped.x2 == pytest.approx(0.65, abs=0.01)
    assert mapped.y1 == pytest.approx(0.30, abs=0.01)
    assert mapped.y2 == pytest.approx(0.70, abs=0.01)


def test_bottom_torso_slab_and_face_overlap_rejection() -> None:
    shirt_slab = NormalizedBBox(x1=0.04, y1=0.45, x2=0.95, y2=0.99)
    notebook_box = NormalizedBBox(x1=0.25, y1=0.22, x2=0.72, y2=0.78)
    assert is_bottom_torso_slab(shirt_slab, width_threshold=0.80) is True
    assert is_bottom_torso_slab(notebook_box, width_threshold=0.80) is False

    face = NormalizedBBox(x1=0.40, y1=0.08, x2=0.60, y2=0.34)
    face_like_det = NormalizedBBox(x1=0.38, y1=0.06, x2=0.62, y2=0.36)
    handheld_below_face = NormalizedBBox(x1=0.35, y1=0.42, x2=0.65, y2=0.82)
    assert overlaps_any_face(face_like_det, [face]) is True
    assert overlaps_any_face(handheld_below_face, [face]) is False


def test_primary_candidate_scoring_prefers_centered_discrete_item() -> None:
    roi = (0.16, 0.12, 0.84, 0.88)
    centered_notebook = NormalizedBBox(x1=0.36, y1=0.32, x2=0.64, y2=0.68)
    edge_background_slab = NormalizedBBox(x1=0.17, y1=0.15, x2=0.82, y2=0.86)

    score_notebook = score_primary_candidate(centered_notebook, 0.78, roi)
    score_bg = score_primary_candidate(edge_background_slab, 0.82, roi)
    assert score_notebook > score_bg


def test_single_scan_mode_tracks_only_one_item_and_fast_releases_on_removal() -> None:
    stabilizer = MultiObjectStabilizer(_rules(), scan_mode="single")
    notebook = RawDetection(
        category_id="paper_cardboard",
        raw_label="recyclable>paper",
        detected_item_es="Papel reciclable",
        confidence=0.92,
        bbox=NormalizedBBox(x1=0.32, y1=0.25, x2=0.68, y2=0.75),
    )
    secondary = RawDetection(
        category_id="plastic_pet",
        raw_label="recyclable>plastic",
        detected_item_es="Botella PET",
        confidence=0.81,
        bbox=NormalizedBBox(x1=0.65, y1=0.25, x2=0.90, y2=0.75),
    )

    # Single mode keeps strictly 1 active track and confirms cleanly at ~0.65s
    confirmed_1 = []
    for i in range(10):
        t = i * 0.08
        step = stabilizer.update([notebook, secondary], now=t)
        assert len(step.tracked) == 1
        assert step.multi_object_detected is False
        confirmed_1.extend(step.confirmed_batch)
    assert len(confirmed_1) == 1
    assert confirmed_1[0].category_id == "paper_cardboard"

    # Toggling scan_mode while item is in hold/cooldown must NOT double-count it
    stabilizer.set_scan_mode("multi")
    after_toggle = stabilizer.update([notebook], now=0.85)
    assert after_toggle.confirmed_batch == []
    assert after_toggle.state == "cooldown"
    stabilizer.set_scan_mode("single")

    # Remove item and wait past post-confirm hold (1.8s) + processed zone clear (0.7s)
    stabilizer.update([], now=1.60)
    cleared = stabilizer.update([], now=2.65)
    assert cleared.tracked == []
    assert cleared.state == "idle"

    # Second product passes in the same spot and confirms cleanly at ~0.65s
    bottle = RawDetection(
        category_id="plastic_pet",
        raw_label="recyclable>plastic",
        detected_item_es="Botella o envase plástico",
        confidence=0.93,
        bbox=NormalizedBBox(x1=0.34, y1=0.22, x2=0.66, y2=0.78),
    )
    confirmed_2 = []
    for i in range(10):
        t = 2.75 + i * 0.08
        step = stabilizer.update([bottle], now=t)
        confirmed_2.extend(step.confirmed_batch)
    assert len(confirmed_2) == 1
    assert confirmed_2[0].category_id == "plastic_pet"


def test_sequential_two_objects_no_ping_pong_and_ordered_transition() -> None:
    """
    With 2 simultaneous items in single mode (A on left, B on right):
    - Locks A without ping-ponging even if B fluctuates higher in confidence
    - Confirms A exactly once at ~0.65s
    - Holds A calmly for 1.8s ("Objeto guardado") without starting B early
    - Suppresses A's stationary ProcessedZone and smoothly transitions to B
    - Confirms B exactly once and rests calmly in idle with zero duplicates
    """
    stabilizer = MultiObjectStabilizer(_rules(), scan_mode="single")
    box_a = NormalizedBBox(x1=0.18, y1=0.22, x2=0.44, y2=0.76)
    box_b = NormalizedBBox(x1=0.56, y1=0.24, x2=0.82, y2=0.76)

    confirmed_events: list[tuple[float, str]] = []

    # Phase 1: 0.00s .. 0.80s -> A starts higher at t=0, then B gets higher conf on t>0.
    # Target Lock must stay strictly on A and confirm A once!
    for i in range(11):
        t = round(i * 0.08, 3)
        det_a = RawDetection(
            category_id="plastic_pet",
            raw_label="recyclable>plastic",
            detected_item_es="Botella de plástico PET",
            confidence=0.92 if i == 0 else 0.84,
            bbox=box_a,
        )
        det_b = RawDetection(
            category_id="metal_cans",
            raw_label="recyclable>metal",
            detected_item_es="Lata de aluminio",
            confidence=0.80 if i == 0 else 0.95,
            bbox=box_b,
        )
        step = stabilizer.update(
            [det_a, det_b], now=t, observed_boxes=[box_a, box_b]
        )
        assert len(step.tracked) == 1
        assert step.tracked[0].category_id == "plastic_pet"
        for item in step.confirmed_batch:
            confirmed_events.append((t, item.category_id))

    assert len(confirmed_events) == 1
    t_confirm_a, cat_a = confirmed_events[0]
    assert cat_a == "plastic_pet"

    # Phase 2: During 1.8s post-confirm hold, station keeps showing A in cooldown
    # and never starts B or double-counts A
    for dt in (0.30, 0.80, 1.40):
        t = round(t_confirm_a + dt, 3)
        step = stabilizer.update(
            [
                RawDetection(
                    category_id="plastic_pet",
                    raw_label="recyclable>plastic",
                    detected_item_es="Botella de plástico PET",
                    confidence=0.90,
                    bbox=box_a,
                ),
                RawDetection(
                    category_id="metal_cans",
                    raw_label="recyclable>metal",
                    detected_item_es="Lata de aluminio",
                    confidence=0.95,
                    bbox=box_b,
                ),
            ],
            now=t,
            observed_boxes=[box_a, box_b],
        )
        assert step.confirmed_batch == []
        assert step.state == "cooldown"
        assert step.tracked[0].category_id == "plastic_pet"

    # Phase 3: After 1.8s hold, A's zone is suppressed while still present, so B locks and confirms once!
    t_start_b = round(t_confirm_a + 1.85, 3)
    for i in range(12):
        t = round(t_start_b + i * 0.08, 3)
        step = stabilizer.update(
            [
                RawDetection(
                    category_id="plastic_pet",
                    raw_label="recyclable>plastic",
                    detected_item_es="Botella de plástico PET",
                    confidence=0.94,
                    bbox=box_a,
                ),
                RawDetection(
                    category_id="metal_cans",
                    raw_label="recyclable>metal",
                    detected_item_es="Lata de aluminio",
                    confidence=0.90,
                    bbox=box_b,
                ),
            ],
            now=t,
            observed_boxes=[box_a, box_b],
        )
        assert len(step.tracked) == 1
        assert step.tracked[0].category_id == "metal_cans"
        for item in step.confirmed_batch:
            confirmed_events.append((t, item.category_id))

    assert len(confirmed_events) == 2
    t_confirm_b, cat_b = confirmed_events[1]
    assert cat_b == "metal_cans"

    # Phase 4: After B's 1.8s hold ends, both stationary objects remain suppressed -> calm idle, 0 duplicates
    t_after_both = round(t_confirm_b + 1.90, 3)
    for i in range(5):
        t = round(t_after_both + i * 0.15, 3)
        step = stabilizer.update(
            [
                RawDetection(
                    category_id="plastic_pet",
                    raw_label="recyclable>plastic",
                    detected_item_es="Botella de plástico PET",
                    confidence=0.94,
                    bbox=box_a,
                ),
                RawDetection(
                    category_id="metal_cans",
                    raw_label="recyclable>metal",
                    detected_item_es="Lata de aluminio",
                    confidence=0.91,
                    bbox=box_b,
                ),
            ],
            now=t,
            observed_boxes=[box_a, box_b],
        )
        assert step.confirmed_batch == []
        assert step.state == "idle"
        assert step.tracked == []

    locked, zones = stabilizer.get_focus_hints()
    assert locked is None
    assert len(zones) == 2
    assert is_box_in_processed_zones(box_a, zones) is True
    assert is_box_in_processed_zones(box_b, zones) is True


def test_skin_dominated_box_rejects_empty_hand_and_allows_waste() -> None:
    box = NormalizedBBox(x1=0.25, y1=0.20, x2=0.75, y2=0.80)

    # Human skin tone (BGR: 135, 165, 225 -> RGB: 225, 165, 135)
    skin_frame = np.full((240, 320, 3), (135, 165, 225), dtype=np.uint8)
    assert is_skin_dominated_box(skin_frame, box, max_skin_ratio=0.62) is True

    # Blue PET bottle (BGR: 205, 115, 45)
    blue_bottle = np.full((240, 320, 3), (205, 115, 45), dtype=np.uint8)
    assert is_skin_dominated_box(blue_bottle, box, max_skin_ratio=0.62) is False

    # White notebook / paper (BGR: 238, 240, 242)
    white_paper = np.full((240, 320, 3), (238, 240, 242), dtype=np.uint8)
    assert is_skin_dominated_box(white_paper, box, max_skin_ratio=0.62) is False

    # Yellow banana peel (BGR: 70, 200, 220)
    yellow_banana = np.full((240, 320, 3), (70, 200, 220), dtype=np.uint8)
    assert is_skin_dominated_box(yellow_banana, box, max_skin_ratio=0.62) is False


def test_smooth_bbox_ema_reduces_jitter() -> None:
    prev = NormalizedBBox(x1=0.20, y1=0.20, x2=0.60, y2=0.80)
    jitter = NormalizedBBox(x1=0.30, y1=0.24, x2=0.70, y2=0.84)
    smoothed = smooth_bbox_ema(prev, jitter, alpha=0.45)

    assert smoothed.x1 == pytest.approx(0.245, abs=1e-4)
    assert smoothed.y1 == pytest.approx(0.218, abs=1e-4)
    assert smoothed.x2 == pytest.approx(0.645, abs=1e-4)
    assert smoothed.y2 == pytest.approx(0.818, abs=1e-4)


def test_stage2_ignore_clothes_result_flag() -> None:
    ignored = MaterialClassificationResult(
        category_id="non_recyclable",
        raw_label="clothes",
        item_label_es="Persona / Ropa ignorada",
        confidence=0.94,
        category_probs={
            "plastic_pet": 0.01,
            "metal_cans": 0.01,
            "paper_cardboard": 0.02,
            "organic": 0.01,
            "non_recyclable": 0.01,
        },
        ignored_non_waste=True,
        ignored_reason="stage2_ignore:clothes",
    )
    assert ignored.ignored_non_waste is True
    assert ignored.ignored_reason == "stage2_ignore:clothes"


def test_scan_mode_api_and_ws_endpoint(client: TestClient) -> None:
    status = client.get("/api/vision/status").json()
    assert status["scan_mode"] == "single"
    assert status["roi_box"] == [0.16, 0.12, 0.84, 0.88]

    res = client.post("/api/vision/scan-mode", json={"scan_mode": "multi"})
    assert res.status_code == 200
    assert res.json()["scan_mode"] == "multi"
    assert client.get("/api/vision/status").json()["scan_mode"] == "multi"

    with client.websocket_connect("/ws/kiosk") as ws:
        initial = ws.receive_json()
        assert initial["type"] == "frame_telemetry"
        assert initial["scan_mode"] == "multi"
        ws.send_json({"type": "set_scan_mode", "scan_mode": "single"})
        ws.send_json({"type": "ping"})
        for _ in range(10):
            msg = ws.receive_json()
            if msg.get("type") == "pong":
                break

    assert client.get("/api/vision/status").json()["scan_mode"] == "single"
