"""
Interactive local webcam calibration & live verification utility for EcoVision.

Allows testing real physical waste objects in front of the laptop webcam using
the exact 100% offline hybrid_onnx pipeline (Stage 1 + Stage 2) and optionally
saving labeled bounding-box crops into datasets/local_calibration/ (gitignored).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import cv2

from app.core.config import get_settings
from app.core.rules_loader import get_category_map, load_waste_rules
from app.vision.yolo_detector import YOLODetector


def main() -> None:
    parser = argparse.ArgumentParser(description="Live webcam calibration test for EcoVision")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index")
    parser.add_argument("--frames", type=int, default=0, help="Stop after N frames (0 = until 'q')")
    parser.add_argument("--headless", action="store_true", help="Print telemetry only, no OpenCV window")
    args = parser.parse_args()

    cfg = get_settings()
    rules = load_waste_rules(cfg.resolved_waste_rules_path)
    cat_map = get_category_map(rules)

    detector = YOLODetector(
        rules,
        custom_model_path=cfg.resolved_yolo_model_path,
        fallback_model_path=cfg.resolved_weights_dir / cfg.yolo_fallback_model,
        waste_det_model_path=cfg.resolved_waste_det_model_path,
        waste_det_imgsz=cfg.yolo_waste_det_imgsz,
        open_vocab_model_path=cfg.resolved_open_vocab_model_path,
        stage2_classifier_path=cfg.resolved_stage2_classifier_path,
        stage2_enabled=cfg.vision_stage2_enabled,
        imgsz=cfg.yolo_imgsz,
        cpu_threads=cfg.cpu_threads,
    )
    print(f"Loaded detector: mode={detector.mode_name}, stage2={detector.stage2_active}")

    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(args.camera, backend)
    if not cap.isOpened():
        raise SystemExit(f"Could not open webcam index={args.camera}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.frame_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.frame_height)

    count = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            t0 = time.perf_counter()
            dets = detector.detect(frame)
            ms = (time.perf_counter() - t0) * 1000.0
            count += 1

            summary = [
                f"{d.detected_item_es} -> {cat_map[d.category_id].bin_name} "
                f"({int(d.confidence * 100)}%, +{cat_map[d.category_id].metrics.eco_points} pts)"
                for d in dets
            ]
            print(f"[frame {count:03d} | {ms:5.1f} ms] " + (" | ".join(summary) if summary else "idle"))

            if not args.headless:
                h, w = frame.shape[:2]
                for d in dets:
                    x1, y1 = int(d.bbox.x1 * w), int(d.bbox.y1 * h)
                    x2, y2 = int(d.bbox.x2 * w), int(d.bbox.y2 * h)
                    rule = cat_map[d.category_id]
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (16, 185, 129), 2)
                    cv2.putText(
                        frame,
                        f"{d.detected_item_es} ({int(d.confidence * 100)}%) +{rule.metrics.eco_points}pts",
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (255, 255, 255),
                        2,
                    )
                cv2.imshow("EcoVision Hybrid Precision Calibration (press q to quit)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            if args.frames > 0 and count >= args.frames:
                break
    finally:
        cap.release()
        if not args.headless:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
