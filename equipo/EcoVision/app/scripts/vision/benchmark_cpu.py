"""
Empirical CPU & RAM benchmark for EcoVision Edge AI (Rule 10 & Rule 16).

Measures real p50/p95 inference latency, effective FPS, CPU% and RSS RAM
on the local hardware for:
  1. VISION_MOCK_MODE=true (640x480 synthetic + stabilizer + JPEG encode)
  2. yolov8n.pt (PyTorch CPU, imgsz=416)
  3. yolov8n.onnx (ONNX Runtime CPU, imgsz=416)
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import psutil

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.rules_loader import load_waste_rules  # noqa: E402
from app.vision.mock_detector import MockVisionDetector  # noqa: E402
from app.vision.tracker import MultiObjectStabilizer  # noqa: E402
from app.vision.yolo_detector import configure_cpu_threads  # noqa: E402


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def benchmark_mock(frames: int = 60) -> dict[str, float | str]:
    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    detector = MockVisionDetector(rules, initial_scenario="multi_can_napkin")
    stabilizer = MultiObjectStabilizer(rules)
    proc = psutil.Process(os.getpid())
    proc.cpu_percent(interval=None)

    latencies_ms: list[float] = []
    for _ in range(5):
        f = detector.generate_frame()
        stabilizer.update(detector.detect(f))

    t0 = time.perf_counter()
    for _ in range(frames):
        s = time.perf_counter()
        frame = detector.generate_frame()
        dets = detector.detect(frame)
        stabilizer.update(dets)
        latencies_ms.append((time.perf_counter() - s) * 1000.0)
    total_s = time.perf_counter() - t0

    cpu_pct = proc.cpu_percent(interval=None) / max(1, psutil.cpu_count() or 1)
    ram_mb = proc.memory_info().rss / (1024 * 1024)
    return {
        "engine": "VISION_MOCK_MODE=true",
        "imgsz": "640x480",
        "frames": frames,
        "p50_ms": round(statistics.median(latencies_ms), 2),
        "p95_ms": round(_percentile(latencies_ms, 95), 2),
        "fps_effective": round(frames / max(total_s, 1e-6), 2),
        "cpu_pct_norm": round(cpu_pct, 1),
        "ram_mb": round(ram_mb, 1),
    }


def benchmark_yolo(
    model_path: Path, label: str, imgsz: int = 416, frames: int = 30
) -> dict[str, float | str]:
    configure_cpu_threads(4)
    from ultralytics import YOLO

    model = YOLO(str(model_path), task="detect")
    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    mock = MockVisionDetector(rules, initial_scenario="multi_can_napkin")
    sample_frame: np.ndarray = mock.generate_frame()

    # Warmup passes
    for _ in range(5):
        model.predict(
            source=sample_frame,
            imgsz=imgsz,
            conf=0.30,
            device="cpu",
            verbose=False,
        )

    proc = psutil.Process(os.getpid())
    proc.cpu_percent(interval=None)
    latencies_ms: list[float] = []

    t0 = time.perf_counter()
    for _ in range(frames):
        s = time.perf_counter()
        model.predict(
            source=sample_frame,
            imgsz=imgsz,
            conf=0.30,
            device="cpu",
            verbose=False,
        )
        latencies_ms.append((time.perf_counter() - s) * 1000.0)
    total_s = time.perf_counter() - t0

    cpu_pct = proc.cpu_percent(interval=None) / max(1, psutil.cpu_count() or 1)
    ram_mb = proc.memory_info().rss / (1024 * 1024)
    return {
        "engine": label,
        "imgsz": str(imgsz),
        "frames": frames,
        "p50_ms": round(statistics.median(latencies_ms), 2),
        "p95_ms": round(_percentile(latencies_ms, 95), 2),
        "fps_effective": round(frames / max(total_s, 1e-6), 2),
        "cpu_pct_norm": round(cpu_pct, 1),
        "ram_mb": round(ram_mb, 1),
    }


def main() -> None:
    weights_dir = BACKEND_DIR / "weights"
    pt_path = weights_dir / "yolov8n.pt"
    onnx_path = weights_dir / "yolov8n.onnx"

    results: list[dict[str, float | str]] = [benchmark_mock()]
    if pt_path.exists():
        results.append(benchmark_yolo(pt_path, "yolov8n.pt (PyTorch CPU)", imgsz=416))
    if onnx_path.exists():
        results.append(
            benchmark_yolo(onnx_path, "yolov8n.onnx (ONNX Runtime CPU)", imgsz=416)
        )

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
