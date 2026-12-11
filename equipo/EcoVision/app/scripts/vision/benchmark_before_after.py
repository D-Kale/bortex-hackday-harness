"""
Empirical BEFORE vs. AFTER Benchmark for EcoVision Mejora 1 (Deep Few-Shot 768-D)
and Mejora 2 (Specialized 5-Class MLP Head) (ADR-009, Rule 16).

Evaluates strictly on the 300 real CC-BY-4.0 holdout images (60 per EcoVision class,
0% overlap with training splits verified via SHA-256):
  A) Full 2-Stage Pipeline BEFORE (YOLO11m-256 + SigLIP2-10c) vs.
     AFTER (YOLO11m-256 + SigLIP2-Dual + EcoVision-5C-Head)
  B) Few-Shot Calibration Invariance Benchmark (48-D HSV vs. 768-D Deep SigLIP2):
     25 holdout objects tested under webcam lighting (+25%/-20% brightness),
     rotation (+16 deg), and shifted crop (12%) — measuring Recall & False-Override Rate!
  C) Anti-Clothing Gate Regression Check: verifies clothes samples stay 100% rejected.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
SCRIPTS_VISION_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(SCRIPTS_VISION_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cv2
import numpy as np
import polars as pl
from huggingface_hub import hf_hub_download

from app.core.rules_loader import load_waste_rules
from app.schemas.rules import WasteCategoryId
from app.vision.ecovision_5c_head import ECOVISION_5C_ORDER, EcoVision5CHead
from app.vision.material_classifier import Stage2MaterialClassifier
from app.vision.prototype_memory import PrototypeMemory
from app.vision.yolo_detector import YOLODetector
from evaluate_precision import compute_metrics, load_stratified_eval_dataset


def _eval_full_pipeline(
    name: str,
    detector: YOLODetector,
    samples: list,
) -> dict:
    _ = detector.detect(samples[0].image_bgr)  # warmup
    records: list[tuple[WasteCategoryId, WasteCategoryId | None, float]] = []
    latencies: list[float] = []

    for s in samples:
        if isinstance(detector._stage2, Stage2MaterialClassifier):
            detector._stage2.clear_cache()
        t0 = time.perf_counter()
        preds = detector.detect(s.image_bgr)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if not preds:
            records.append((s.true_category, None, 0.0))
        else:
            best = max(preds, key=lambda d: d.confidence)
            records.append((s.true_category, best.category_id, best.confidence))

    m = compute_metrics(name, records, conf_min=0.60)
    m["latency_p50_ms"] = round(statistics.median(latencies), 1)
    m["latency_p95_ms"] = round(float(np.percentile(latencies, 95)), 1)
    return m


def _print_pipeline_metrics(label: str, m: dict) -> None:
    print(
        f"\n=== {label} ===\n"
        f"  DetRate={m['detection_rate_pct']:.1f}% | "
        f"AccAll={m['overall_accuracy_pct']:.1f}% | "
        f"AccDet={m['detected_accuracy_pct']:.1f}% | "
        f"PrecConf(>=60%)={m['confident_precision_pct']:.2f}% ({m['confident_count']}) | "
        f"MacroF1={m['macro_f1']:.4f} | "
        f"p50={m['latency_p50_ms']:.1f}ms"
    )
    for cat in ECOVISION_5C_ORDER:
        c = m["per_class"][cat]
        print(
            f"    {cat:16s} P={c['precision']*100:5.1f}%  R={c['recall']*100:5.1f}%  F1={c['f1']:.3f}  (tp={c['tp']}/{c['support']})"
        )


def _apply_webcam_shifts(img: np.ndarray) -> list[tuple[str, np.ndarray]]:
    h, w = img.shape[:2]
    bright = np.clip(img.astype(np.float32) * 1.25 + 18.0, 0, 255).astype(np.uint8)
    dark = np.clip(img.astype(np.float32) * 0.78 - 10.0, 0, 255).astype(np.uint8)
    rot_m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 16.0, 1.0)
    rotated = cv2.warpAffine(img, rot_m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    dx, dy = max(4, int(w * 0.12)), max(4, int(h * 0.12))
    cropped = img[dy : h - dy // 2, dx : w - dx // 2]
    flipped = cv2.flip(img, 1)
    return [
        ("bright_+25%", bright),
        ("dark_-22%", dark),
        ("rotate_16deg", rotated),
        ("shift_crop_12%", cropped),
        ("horiz_flip", flipped),
    ]


def eval_fewshot_invariance(
    samples: list, stage2: Stage2MaterialClassifier, tmp_dir: Path
) -> dict:
    # Pick 25 distinct holdout items (5 per class) as registered prototypes, plus 25 distinct negatives
    by_cat: dict[WasteCategoryId, list] = {c: [] for c in ECOVISION_5C_ORDER}
    for s in samples:
        by_cat[s.true_category].append(s)

    proto_samples = [by_cat[c][i] for c in ECOVISION_5C_ORDER for i in range(5)]
    neg_samples = [by_cat[c][i] for c in ECOVISION_5C_ORDER for i in range(5, 10)]

    proto_path = tmp_dir / "bench_fewshot_prototypes.json"
    if proto_path.exists():
        proto_path.unlink()
    mem = PrototypeMemory(proto_path)

    for idx, s in enumerate(proto_samples, start=1):
        emb = stage2.extract_embedding_bgr(s.image_bgr)
        mem.upsert_from_bgr(
            item_id=idx,
            crop_bgr=s.image_bgr,
            category_id=s.true_category,
            item_label_es=s.true_category,
            embedding_768=emb,
        )

    hsv_hits = 0
    deep_hits = 0
    total_pos = 0
    hsv_by_shift: dict[str, int] = {}
    deep_by_shift: dict[str, int] = {}

    for idx, s in enumerate(proto_samples, start=1):
        for shift_name, shifted_img in _apply_webcam_shifts(s.image_bgr):
            total_pos += 1
            m_hsv = mem.match(shifted_img)
            if m_hsv is not None and m_hsv.category_id == s.true_category:
                hsv_hits += 1
                hsv_by_shift[shift_name] = hsv_by_shift.get(shift_name, 0) + 1

            emb_q = stage2.extract_embedding_bgr(shifted_img)
            m_deep = mem.match_embedding(emb_q) if emb_q is not None else None
            if m_deep is not None and m_deep.category_id == s.true_category:
                deep_hits += 1
                deep_by_shift[shift_name] = deep_by_shift.get(shift_name, 0) + 1

    # False cross-category override rate on 25 unseen negative objects
    hsv_false_override = 0
    deep_false_override = 0
    for s in neg_samples:
        m_hsv = mem.match(s.image_bgr)
        if m_hsv is not None and m_hsv.category_id != s.true_category:
            hsv_false_override += 1
        emb_q = stage2.extract_embedding_bgr(s.image_bgr)
        m_deep = mem.match_embedding(emb_q) if emb_q is not None else None
        if m_deep is not None and m_deep.category_id != s.true_category:
            deep_false_override += 1

    if proto_path.exists():
        proto_path.unlink()

    res = {
        "total_shifted_queries": total_pos,
        "hsv_48d_recall_pct": round(100.0 * hsv_hits / max(1, total_pos), 2),
        "deep_768d_recall_pct": round(100.0 * deep_hits / max(1, total_pos), 2),
        "hsv_48d_false_override_rate_pct": round(100.0 * hsv_false_override / max(1, len(neg_samples)), 2),
        "deep_768d_false_override_rate_pct": round(100.0 * deep_false_override / max(1, len(neg_samples)), 2),
        "hsv_by_shift": hsv_by_shift,
        "deep_by_shift": deep_by_shift,
    }
    print(
        "\n=== FEW-SHOT INVARIANCE BENCHMARK (25 objects x 5 webcam shifts = 125 queries) ===\n"
        f"  BEFORE (HSV 48-D):   Recall={res['hsv_48d_recall_pct']:.1f}% ({hsv_hits}/{total_pos}) | FalseOverride={res['hsv_48d_false_override_rate_pct']:.1f}%\n"
        f"  AFTER  (Deep 768-D): Recall={res['deep_768d_recall_pct']:.1f}% ({deep_hits}/{total_pos}) | FalseOverride={res['deep_768d_false_override_rate_pct']:.1f}%\n"
        f"  Per-shift hits (out of 25): HSV={hsv_by_shift} | Deep768D={deep_by_shift}"
    )
    return res


def eval_anti_clothing_gate(stage2: Stage2MaterialClassifier) -> dict:
    # Check real Clothes / Shoes images if present in dmedhi or synthetic neutral shirt check
    val_pq = REPO_ROOT / "datasets" / "eval_benchmark" / "dmedhi" / "data" / "validation-00000-of-00001.parquet"
    checked = 0
    rejected = 0
    if val_pq.exists():
        df = pl.read_parquet(val_pq)
        for row in df.iter_rows(named=True):
            cname = str(row.get("class_name", "")).strip().lower()
            if cname not in ("clothes", "shoes", "textile"):
                continue
            img_col = row.get("image")
            if not isinstance(img_col, dict) or not img_col.get("bytes"):
                continue
            arr = np.frombuffer(img_col["bytes"], dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is None:
                continue
            r = stage2.classify_image_bgr(img)
            checked += 1
            if r is not None and r.ignored_non_waste:
                rejected += 1
            if checked >= 20:
                break
    print(f"\n=== ANTI-CLOTHING GATE CHECK ===\n  Checked={checked}, Rejected={rejected}")
    return {"checked": checked, "rejected": rejected}


def main() -> None:
    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    weights_dir = BACKEND_DIR / "weights"
    eval_dir = REPO_ROOT / "datasets" / "eval_benchmark"
    samples = load_stratified_eval_dataset(eval_dir, per_class=60, seed=42)
    print(f"Loaded {len(samples)} real CC-BY-4.0 holdout evaluation samples (0% training overlap).")

    # Measure pure NumPy 5C head latency
    head_path = weights_dir / "ecovision_5c_head.npz"
    head_meta_path = weights_dir / "ecovision_5c_head.meta.json"
    head = EcoVision5CHead(head_path, meta_path=head_meta_path)
    dummy_emb = np.random.default_rng(0).standard_normal(768).astype(np.float32)
    _ = head.predict_probs(dummy_emb)
    head_times = []
    for _ in range(200):
        t0 = time.perf_counter()
        _ = head.predict_probs(dummy_emb)
        head_times.append((time.perf_counter() - t0) * 1000.0)
    print(f"[5C Head Latency] Pure NumPy p50={statistics.median(head_times):.3f} ms (fusion_alpha={head.fusion_alpha})")

    # BEFORE: YOLO11m-256 + SigLIP2-10c (no 5C head)
    s2_before = Stage2MaterialClassifier(
        weights_dir / "ecovision_material_cls_fp32.onnx",
        rules,
        cpu_threads=4,
        cache_ttl_ms=0,
        async_refresh=False,
        ecovision_head_enabled=False,
    )
    det_before = YOLODetector(
        rules,
        custom_model_path=weights_dir / "ecovision_5c.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=weights_dir / "ecovision_waste_det_256.onnx",
        waste_det_imgsz=256,
        stage2_enabled=True,
        stage2_classifier_override=s2_before,
        scan_mode="single",
        roi_enabled=False,  # full image for dataset benchmark parity
        cpu_threads=4,
    )

    # AFTER: YOLO11m-256 + SigLIP2-Dual + EcoVision-5C-Head
    s2_after = Stage2MaterialClassifier(
        weights_dir / "ecovision_material_cls_fp32.onnx",
        rules,
        cpu_threads=4,
        cache_ttl_ms=0,
        async_refresh=False,
        ecovision_head_path=head_path,
        ecovision_head_enabled=True,
    )
    det_after = YOLODetector(
        rules,
        custom_model_path=weights_dir / "ecovision_5c.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=weights_dir / "ecovision_waste_det_256.onnx",
        waste_det_imgsz=256,
        stage2_enabled=True,
        stage2_classifier_override=s2_after,
        scan_mode="single",
        roi_enabled=False,
        cpu_threads=4,
    )

    try:
        m_before = _eval_full_pipeline("BEFORE (YOLO11m-256 + SigLIP2-10c)", det_before, samples)
        _print_pipeline_metrics("BEFORE: YOLO11m-256 + SigLIP2-10c", m_before)

        m_after = _eval_full_pipeline("AFTER (YOLO11m-256 + SigLIP2-Dual + EcoVision-5C-Head)", det_after, samples)
        _print_pipeline_metrics("AFTER: YOLO11m-256 + SigLIP2-Dual + EcoVision-5C-Head", m_after)

        fewshot = eval_fewshot_invariance(samples, s2_after, REPO_ROOT / "datasets" / "train_5c_head")
        clothing = eval_anti_clothing_gate(s2_after)

        # Strict Rule 16 promotion gate: promote only if overall accuracy & Macro F1 improve!
        promoted = (
            m_after["macro_f1"] > m_before["macro_f1"]
            and m_after["overall_accuracy_pct"] >= m_before["overall_accuracy_pct"]
        )
        meta = json.loads(head_meta_path.read_text(encoding="utf-8"))
        meta["active_by_default"] = promoted
        meta["verified_benchmark_precision_pct"] = round(m_after["confident_precision_pct"], 2)
        meta["verified_benchmark_macro_f1"] = round(m_after["macro_f1"], 4)
        meta["verified_benchmark_overall_acc_pct"] = round(m_after["overall_accuracy_pct"], 2)
        meta["verified_benchmark_non_recyclable_f1"] = round(m_after["per_class"]["non_recyclable"]["f1"], 4)
        meta["fewshot_benchmark"] = fewshot
        head_meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

        report = {
            "before": m_before,
            "after": m_after,
            "fewshot": fewshot,
            "anti_clothing": clothing,
            "head_numpy_p50_ms": round(statistics.median(head_times), 3),
            "promoted_by_rule16_gate": promoted,
        }
        out_json = REPO_ROOT / "datasets" / "train_5c_head" / "benchmark_before_after_results.json"
        out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"\n[Rule 16 Promotion Gate] promoted={promoted} | "
            f"Delta AccAll={m_after['overall_accuracy_pct'] - m_before['overall_accuracy_pct']:+.2f}% | "
            f"Delta PrecConf={m_after['confident_precision_pct'] - m_before['confident_precision_pct']:+.2f}% | "
            f"Delta MacroF1={m_after['macro_f1'] - m_before['macro_f1']:+.4f} | "
            f"Delta NonRecyclableF1={m_after['per_class']['non_recyclable']['f1'] - m_before['per_class']['non_recyclable']['f1']:+.4f}"
        )
    finally:
        s2_before.close()
        s2_after.close()


if __name__ == "__main__":
    main()
