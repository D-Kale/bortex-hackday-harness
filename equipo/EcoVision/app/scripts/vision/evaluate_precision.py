"""
Empirical precision & CPU hardware benchmark for EcoVision (SortData) (Rule 16).

Evaluates 4 configurations on 300 real labeled public waste images (60 per each of
the 5 EcoVision categories, all CC-BY-4.0, stored in gitignored datasets/eval_benchmark/):
  1. coco_fallback       (BEFORE baseline: yolov8n.pt)
  2. open_vocab_onnx     (Stage 1 alone: ecovision_open_vocab.onnx)
  3. stage2_int8_only    (Stage 2 alone: ecovision_material_cls_int8.onnx)
  4. hybrid_onnx         (Full Stage 1 + Stage 2 fused pipeline)

Outputs overall accuracy, confident-only (>=0.60) precision, per-category
Precision/Recall/F1, 5x5 confusion matrices, and Intel i5-1135G7 CPU latency/FPS/RAM.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import cv2
import numpy as np
import polars as pl
import psutil
from huggingface_hub import hf_hub_download

from app.core.rules_loader import load_waste_rules
from app.schemas.rules import WasteCategoryId
from app.schemas.vision import NormalizedBBox
from app.vision.material_classifier import Stage2MaterialClassifier
from app.vision.yolo_detector import YOLODetector

CATEGORIES: tuple[WasteCategoryId, ...] = (
    "plastic_pet",
    "metal_cans",
    "paper_cardboard",
    "organic",
    "non_recyclable",
)


@dataclass
class EvalSample:
    sample_id: str
    true_category: WasteCategoryId
    source_label: str
    dataset_source: str
    image_bgr: np.ndarray


def _decode_image_bytes(raw: bytes) -> np.ndarray | None:
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        return None
    # Resize large images proportionally to max 640px wide to emulate webcam input
    h, w = img.shape[:2]
    if max(h, w) > 640:
        scale = 640.0 / float(max(h, w))
        img = cv2.resize(
            img,
            (max(32, int(round(w * scale))), max(32, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return img


def load_stratified_eval_dataset(
    eval_dir: Path, per_class: int = 60, seed: int = 42
) -> list[EvalSample]:
    rng = random.Random(seed)
    eval_dir.mkdir(parents=True, exist_ok=True)

    dmedhi_pq = Path(
        hf_hub_download(
            "dmedhi/garbage-image-classification-detection",
            "data/validation-00000-of-00001.parquet",
            repo_type="dataset",
            local_dir=str(eval_dir / "dmedhi"),
        )
    )
    banana_pq = Path(
        hf_hub_download(
            "Project-AgML/BananaImageBD_ripeness_classification",
            "raw/train-00000-of-00001.parquet",
            repo_type="dataset",
            local_dir=str(eval_dir / "banana_ripeness"),
        )
    )
    food_pq = Path(
        hf_hub_download(
            "AI-ServicesBB/food-waste-dataset",
            "data/train-00000-of-00001.parquet",
            repo_type="dataset",
            local_dir=str(eval_dir / "food_waste"),
        )
    )

    samples: list[EvalSample] = []

    # 1. dmedhi (CC-BY-4.0): plastic_pet, metal_cans, paper_cardboard, non_recyclable
    df_dm = pl.read_parquet(dmedhi_pq)
    by_dm_class: dict[str, list[dict]] = {}
    for row in df_dm.iter_rows(named=True):
        cname = str(row["class_name"])
        by_dm_class.setdefault(cname, []).append(row)

    for rows in by_dm_class.values():
        rng.shuffle(rows)

    def _add_dm(cname: str, cat: WasteCategoryId, limit: int) -> int:
        added = 0
        for idx, row in enumerate(by_dm_class.get(cname, [])):
            if added >= limit:
                break
            img = _decode_image_bytes(row["image"]["bytes"])
            if img is None:
                continue
            samples.append(
                EvalSample(
                    sample_id=f"dm_{cname}_{idx}",
                    true_category=cat,
                    source_label=cname,
                    dataset_source="dmedhi/garbage-image-classification-detection (CC-BY-4.0)",
                    image_bgr=img,
                )
            )
            added += 1
        return added

    _add_dm("Plastic", "plastic_pet", per_class)
    _add_dm("Metal", "metal_cans", per_class)
    half = per_class // 2
    p_added = _add_dm("Paper", "paper_cardboard", half)
    _add_dm("Cardboard", "paper_cardboard", per_class - p_added)

    # Non-recyclable: prioritize real Trash + Garbage first, fill remainder with Glass
    t_added = _add_dm("Trash", "non_recyclable", 22)
    g_added = _add_dm("Garbage", "non_recyclable", 9)
    _add_dm("Glass", "non_recyclable", max(0, per_class - t_added - g_added))

    # 2. Organic (CC-BY-4.0): 50% banana/fruit + 50% real food leftovers
    df_ban = pl.read_parquet(banana_pq)
    ban_rows = list(df_ban.iter_rows(named=True))
    rng.shuffle(ban_rows)
    ban_added = 0
    for idx, row in enumerate(ban_rows):
        if ban_added >= half:
            break
        img_col = row.get("image")
        if not isinstance(img_col, dict) or not img_col.get("bytes"):
            continue
        img = _decode_image_bytes(img_col["bytes"])
        if img is None:
            continue
        samples.append(
            EvalSample(
                sample_id=f"ban_{idx}",
                true_category="organic",
                source_label="banana_fruit",
                dataset_source="Project-AgML/BananaImageBD_ripeness_classification (CC-BY-4.0)",
                image_bgr=img,
            )
        )
        ban_added += 1

    df_food = pl.read_parquet(food_pq)
    food_rows = [
        r for r in df_food.iter_rows(named=True) if (r.get("Gewicht_nachher") or 0) >= 60
    ]
    if len(food_rows) < (per_class - ban_added):
        food_rows = list(df_food.iter_rows(named=True))
    rng.shuffle(food_rows)
    food_added = 0
    for idx, row in enumerate(food_rows):
        if food_added >= (per_class - ban_added):
            break
        img_col = row.get("image")
        if not isinstance(img_col, dict) or not img_col.get("bytes"):
            continue
        img = _decode_image_bytes(img_col["bytes"])
        if img is None:
            continue
        samples.append(
            EvalSample(
                sample_id=f"food_{idx}",
                true_category="organic",
                source_label="food_waste",
                dataset_source="AI-ServicesBB/food-waste-dataset (CC-BY-4.0)",
                image_bgr=img,
            )
        )
        food_added += 1

    return samples


def compute_metrics(
    name: str,
    records: list[tuple[WasteCategoryId, WasteCategoryId | None, float]],
    conf_min: float = 0.60,
) -> dict:
    total = len(records)
    detected = [r for r in records if r[1] is not None]
    confident = [r for r in records if r[1] is not None and r[2] >= conf_min]
    uncertain = [r for r in records if r[1] is not None and r[2] < conf_min]

    overall_correct = sum(1 for y_true, y_pred, _ in records if y_pred == y_true)
    detected_correct = sum(1 for y_true, y_pred, _ in detected if y_pred == y_true)
    confident_correct = sum(1 for y_true, y_pred, _ in confident if y_pred == y_true)

    confusion: dict[str, dict[str, int]] = {
        c: {p: 0 for p in (*CATEGORIES, "no_det")} for c in CATEGORIES
    }
    for y_true, y_pred, _ in records:
        confusion[y_true][y_pred or "no_det"] += 1

    per_class: dict[str, dict[str, float]] = {}
    f1_list: list[float] = []
    prec_list: list[float] = []
    rec_list: list[float] = []
    for cat in CATEGORIES:
        tp = confusion[cat][cat]
        fn = sum(v for k, v in confusion[cat].items() if k != cat)
        fp = sum(confusion[other][cat] for other in CATEGORIES if other != cat)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        per_class[cat] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": tp + fn,
            "tp": tp,
        }
        prec_list.append(prec)
        rec_list.append(rec)
        f1_list.append(f1)

    return {
        "name": name,
        "total_samples": total,
        "detection_rate_pct": round(100.0 * len(detected) / max(1, total), 2),
        "overall_accuracy_pct": round(100.0 * overall_correct / max(1, total), 2),
        "detected_accuracy_pct": round(
            100.0 * detected_correct / max(1, len(detected)), 2
        ),
        "confident_count": len(confident),
        "confident_precision_pct": round(
            100.0 * confident_correct / max(1, len(confident)), 2
        ),
        "uncertain_routed_count": len(uncertain),
        "macro_precision": round(sum(prec_list) / len(CATEGORIES), 4),
        "macro_recall": round(sum(rec_list) / len(CATEGORIES), 4),
        "macro_f1": round(sum(f1_list) / len(CATEGORIES), 4),
        "per_class": per_class,
        "confusion_matrix": confusion,
    }


def benchmark_latency(
    name: str, fn, warmup: int = 4, runs: int = 25
) -> dict[str, float]:
    proc = psutil.Process(os.getpid())
    for _ in range(warmup):
        fn()
    proc.cpu_percent(interval=None)
    latencies_ms: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    cpu_norm = proc.cpu_percent(interval=None) / max(1, psutil.cpu_count(logical=True) or 1)
    ram_mb = proc.memory_info().rss / (1024 * 1024)
    latencies_ms.sort()
    p50 = statistics.median(latencies_ms)
    p95 = latencies_ms[min(len(latencies_ms) - 1, int(round(0.95 * (len(latencies_ms) - 1))))]
    mean_ms = statistics.mean(latencies_ms)
    return {
        "name": name,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "mean_ms": round(mean_ms, 2),
        "effective_fps": round(1000.0 / max(mean_ms, 1e-3), 2),
        "cpu_norm_pct": round(cpu_norm, 1),
        "ram_mb": round(ram_mb, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Empirical EcoVision precision evaluation")
    parser.add_argument("--per-class", type=int, default=60)
    parser.add_argument("--imgsz", type=int, default=320)
    args = parser.parse_args()

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    weights_dir = BACKEND_DIR / "weights"
    eval_dir = REPO_ROOT / "datasets" / "eval_benchmark"

    print(f"Loading stratified CC-BY-4.0 evaluation dataset ({args.per_class} images/class)...")
    samples = load_stratified_eval_dataset(eval_dir, per_class=args.per_class)
    counts = Counter(s.true_category for s in samples)
    print(f"Loaded {len(samples)} real images: {dict(counts)}")

    # Instantiate evaluated systems
    coco_det = YOLODetector(
        rules,
        custom_model_path=weights_dir / "__nonexistent__.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=None,
        open_vocab_model_path=None,
        stage2_enabled=False,
        imgsz=416,
        cpu_threads=4,
    )
    ov_det = YOLODetector(
        rules,
        custom_model_path=weights_dir / "__nonexistent__.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=None,
        open_vocab_model_path=weights_dir / "ecovision_open_vocab.onnx",
        stage2_enabled=False,
        imgsz=416,
        cpu_threads=4,
    )
    stage2_cls = Stage2MaterialClassifier(
        weights_dir / "ecovision_material_cls_fp32.onnx",
        rules,
        cpu_threads=4,
        cache_ttl_ms=0,
        async_refresh=False,
    )
    hybrid_det = YOLODetector(
        rules,
        custom_model_path=weights_dir / "__nonexistent__.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=weights_dir / f"ecovision_waste_det_{args.imgsz}.onnx",
        waste_det_imgsz=args.imgsz,
        open_vocab_model_path=None,
        stage2_enabled=True,
        stage2_classifier_override=stage2_cls,
        cpu_threads=4,
    )

    def _eval_detector(det: YOLODetector, label: str) -> dict:
        recs: list[tuple[WasteCategoryId, WasteCategoryId | None, float]] = []
        t0 = time.perf_counter()
        for s in samples:
            preds = det.detect(s.image_bgr)
            if not preds:
                recs.append((s.true_category, None, 0.0))
            else:
                top = max(preds, key=lambda d: d.confidence)
                recs.append((s.true_category, top.category_id, top.confidence))
        elapsed = time.perf_counter() - t0
        m = compute_metrics(label, recs, conf_min=rules.station_defaults.confidence_min)
        m["eval_seconds"] = round(elapsed, 2)
        return m

    print("\nRunning evaluation across all 4 engines...")
    res_coco = _eval_detector(coco_det, "coco_fallback (yolov8n.pt)")
    res_ov = _eval_detector(ov_det, "stage1_open_vocab_onnx")

    # Stage 2 standalone on full image
    t0 = time.perf_counter()
    s2_recs: list[tuple[WasteCategoryId, WasteCategoryId | None, float]] = []
    for s in samples:
        pred = stage2_cls.classify_image_bgr(s.image_bgr)
        if pred is None:
            s2_recs.append((s.true_category, None, 0.0))
        else:
            s2_recs.append((s.true_category, pred.category_id, pred.confidence))
    res_s2 = compute_metrics("stage2_siglip2_fp32_only", s2_recs)
    res_s2["eval_seconds"] = round(time.perf_counter() - t0, 2)

    res_hybrid = _eval_detector(hybrid_det, "hybrid_onnx (YOLO11-320 + SigLIP2-FP32)")

    # CPU Hardware Latency Benchmarks on realistic 640x480 frame containing a waste item
    sample_bottle = next(
        (s.image_bgr for s in samples if s.true_category == "plastic_pet"),
        samples[0].image_bgr,
    )
    frame_640 = cv2.resize(sample_bottle, (640, 480), interpolation=cv2.INTER_AREA)
    blank_640 = np.full((480, 640, 3), 180, dtype=np.uint8)
    full_box = NormalizedBBox(x1=0.15, y1=0.15, x2=0.85, y2=0.85)

    # Enable production 450ms async-refresh cache for live-simulation benchmark
    cached_s2 = Stage2MaterialClassifier(
        weights_dir / "ecovision_material_cls_fp32.onnx",
        rules,
        cpu_threads=4,
        cache_ttl_ms=rules.vision_precision.stage2_cache_ttl_ms,
        async_refresh=True,
    )
    hybrid_live = YOLODetector(
        rules,
        custom_model_path=weights_dir / "__nonexistent__.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=weights_dir / f"ecovision_waste_det_{args.imgsz}.onnx",
        waste_det_imgsz=args.imgsz,
        open_vocab_model_path=None,
        stage2_enabled=True,
        stage2_classifier_override=cached_s2,
        cpu_threads=4,
    )

    hw_benchmarks = [
        benchmark_latency("stage2_siglip2_fp32 (224 crop uncached)", lambda: stage2_cls.classify_crop(frame_640, full_box, use_cache=False)),
        benchmark_latency("hybrid_onnx (idle blank frame)", lambda: hybrid_live.detect(blank_640)),
        benchmark_latency("hybrid_onnx (object frame, uncached)", lambda: hybrid_det.detect(frame_640)),
        benchmark_latency("hybrid_onnx (object frame, live 450ms async cache)", lambda: hybrid_live.detect(frame_640)),
    ]
    hybrid_live.close()

    report = {
        "samples_count": len(samples),
        "samples_per_category": dict(counts),
        "results": [res_coco, res_ov, res_s2, res_hybrid],
        "hardware_benchmarks": hw_benchmarks,
    }

    report_path = eval_dir / "evaluation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n================ ACCURACY & PRECISION SUMMARY ================")
    for r in report["results"]:
        print(
            f"- {r['name']:32s} | DetRate={r['detection_rate_pct']:5.1f}% "
            f"| OverallAcc={r['overall_accuracy_pct']:5.1f}% "
            f"| DetAcc={r['detected_accuracy_pct']:5.1f}% "
            f"| Conf>=60% Prec={r['confident_precision_pct']:5.1f}% ({r['confident_count']}) "
            f"| MacroF1={r['macro_f1']:.3f}"
        )
    print("\n================ HYBRID PER-CLASS METRICS ====================")
    for cat, stats in res_hybrid["per_class"].items():
        print(
            f"  {cat:16s} | P={stats['precision']:.3f} R={stats['recall']:.3f} "
            f"F1={stats['f1']:.3f} (TP={stats['tp']}/{stats['support']})"
        )
    print("\n================ STAGE-2 ALONE PER-CLASS METRICS =============")
    for cat, stats in res_s2["per_class"].items():
        print(
            f"  {cat:16s} | P={stats['precision']:.3f} R={stats['recall']:.3f} "
            f"F1={stats['f1']:.3f} (TP={stats['tp']}/{stats['support']})"
        )
    print("\n================ CPU HARDWARE BENCHMARKS =====================")
    for b in hw_benchmarks:
        print(
            f"- {b['name']:42s} | p50={b['p50_ms']:6.1f}ms p95={b['p95_ms']:6.1f}ms "
            f"| FPS={b['effective_fps']:5.1f} | CPU={b['cpu_norm_pct']:4.1f}% | RAM={b['ram_mb']:5.1f}MB"
        )
    print(f"\nFull report written to: {report_path}")


if __name__ == "__main__":
    main()
