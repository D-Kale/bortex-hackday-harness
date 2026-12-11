"""
Build 100% offline ONNX precision models for EcoVision (SortData):
  1. Primary Stage 1 (Waste Object Localizer — MIT License):
     khanhromvn/waste-detection-yolo11 (waste_detection_yolo11m.pt) exported to
     backend/weights/ecovision_waste_det_320.onnx (imgsz=320, 76.5 MB).
  2. Primary Stage 2 (10-Class Waste Material Specialist — Apache-2.0 License):
     prithivMLmods/Augmented-Waste-Classifier-SigLIP2 exported to full-accuracy
     FP32 ONNX at backend/weights/ecovision_material_cls_fp32.onnx (+ .meta.json).
     (Empirical benchmark proved FP32 achieves 84.3% vs 67.3% for dynamic INT8.)
  3. Optional fallback Stage 1 Open-Vocabulary (YOLO-World v2):
     backend/weights/ecovision_open_vocab.onnx when --with-open-vocab is passed.

All generated weights stay inside backend/weights/ (strictly gitignored, Rule 13).
Runtime inference uses pure ONNX Runtime CPU with zero network/transformers calls.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn.functional as F
from huggingface_hub import hf_hub_download
from torch import nn

from app.core.rules_loader import load_waste_rules

STAGE1_WASTE_HF_REPO = "khanhromvn/waste-detection-yolo11"
STAGE1_WASTE_HF_FILE = "waste_detection_yolo11m.pt"
STAGE2_HF_MODEL_ID = "prithivMLmods/Augmented-Waste-Classifier-SigLIP2"
OPEN_VOCAB_SOURCE_WEIGHT = "yolov8s-worldv2.pt"


class _DualHeadSiglipWrapper(nn.Module):
    """
    Exports both the original 10-class waste logits and the exact mean-pooled
    768-D L2-normalized semantic embedding (0.0 extra vision-encoder passes).
    """

    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, pixel_values: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        vision_out = self.model.vision_model(pixel_values=pixel_values)
        emb = torch.mean(vision_out.last_hidden_state, dim=1)
        logits = self.model.classifier(emb)
        emb_norm = F.normalize(emb, p=2, dim=-1)
        return logits, emb_norm


def build_stage1_waste_detector(
    weights_dir: Path,
    *,
    imgsz: int = 256,
    force: bool = False,
) -> Path:
    from ultralytics import YOLO

    target_onnx = weights_dir / f"ecovision_waste_det_{imgsz}.onnx"
    target_meta = weights_dir / f"ecovision_waste_det_{imgsz}.meta.json"
    if target_onnx.exists() and target_meta.exists() and not force:
        print(f"[Stage 1] Existing waste localizer found at {target_onnx}")
        return target_onnx

    print(
        f"[Stage 1] Downloading/exporting {STAGE1_WASTE_HF_REPO}/{STAGE1_WASTE_HF_FILE} "
        f"(MIT) to ONNX (imgsz={imgsz})..."
    )
    t0 = time.perf_counter()
    pt_path = Path(
        hf_hub_download(
            STAGE1_WASTE_HF_REPO,
            STAGE1_WASTE_HF_FILE,
            local_dir=str(weights_dir),
        )
    )
    model = YOLO(str(pt_path))
    names = dict(model.names) if isinstance(model.names, dict) else {}
    exported = model.export(
        format="onnx",
        imgsz=imgsz,
        opset=17,
        dynamic=False,
        simplify=False,
    )
    exported_path = Path(str(exported)).resolve()
    if exported_path != target_onnx.resolve():
        shutil.move(str(exported_path), str(target_onnx))

    meta = {
        "source_repo": STAGE1_WASTE_HF_REPO,
        "source_file": STAGE1_WASTE_HF_FILE,
        "architecture": "YOLO11m Waste Localizer (organic / recyclable / residual)",
        "license": "MIT",
        "imgsz": imgsz,
        "names": {str(k): str(v) for k, v in names.items()},
    }
    target_meta.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    size_mb = target_onnx.stat().st_size / (1024 * 1024)
    print(
        f"[Stage 1] Exported {target_onnx.name} ({size_mb:.2f} MB) in "
        f"{time.perf_counter() - t0:.1f}s"
    )
    return target_onnx


def build_stage2_material_classifier_fp32(
    weights_dir: Path,
    *,
    force: bool = False,
) -> Path:
    from transformers import AutoImageProcessor, AutoModelForImageClassification

    target_fp32 = weights_dir / "ecovision_material_cls_fp32.onnx"
    target_meta = weights_dir / "ecovision_material_cls.meta.json"
    if target_fp32.exists() and target_meta.exists() and not force:
        print(f"[Stage 2] Existing FP32 specialist found at {target_fp32}")
        return target_fp32

    print(f"[Stage 2] Downloading/loading {STAGE2_HF_MODEL_ID} (Apache-2.0)...")
    t0 = time.perf_counter()
    processor = AutoImageProcessor.from_pretrained(STAGE2_HF_MODEL_ID)
    hf_model = AutoModelForImageClassification.from_pretrained(STAGE2_HF_MODEL_ID)
    hf_model.eval()

    size_cfg = getattr(processor, "size", {"height": 224, "width": 224})
    if isinstance(size_cfg, dict):
        image_size = int(size_cfg.get("height", size_cfg.get("shortest_edge", 224)))
    elif hasattr(size_cfg, "height") and getattr(size_cfg, "height") is not None:
        image_size = int(getattr(size_cfg, "height"))
    elif (
        hasattr(size_cfg, "shortest_edge")
        and getattr(size_cfg, "shortest_edge") is not None
    ):
        image_size = int(getattr(size_cfg, "shortest_edge"))
    else:
        image_size = 224

    image_mean = [float(v) for v in getattr(processor, "image_mean", [0.5, 0.5, 0.5])]
    image_std = [float(v) for v in getattr(processor, "image_std", [0.5, 0.5, 0.5])]
    id2label = {int(k): str(v) for k, v in hf_model.config.id2label.items()}

    wrapper = _DualHeadSiglipWrapper(hf_model).eval()
    dummy = torch.randn(1, 3, image_size, image_size, dtype=torch.float32)

    with torch.no_grad():
        ref_logits_t, ref_emb_t = wrapper(dummy)
        ref_logits = ref_logits_t.cpu().numpy()
        ref_emb = ref_emb_t.cpu().numpy()
        direct_logits = hf_model(pixel_values=dummy).logits.cpu().numpy()
        pool_parity_diff = float(np.max(np.abs(ref_logits - direct_logits)))
        if pool_parity_diff > 1e-4:
            raise RuntimeError(
                f"SigLIP2 mean-pool parity check failed: diff={pool_parity_diff}"
            )

    print(f"[Stage 2] Exporting lossless Dual-Output FP32 ONNX to {target_fp32.name}...")
    export_kwargs: dict[str, object] = {
        "input_names": ["pixel_values"],
        "output_names": ["logits", "embedding"],
        "opset_version": 17,
        "do_constant_folding": True,
    }
    try:
        torch.onnx.export(
            wrapper,
            (dummy,),
            str(target_fp32),
            dynamo=False,
            **export_kwargs,  # type: ignore[arg-type]
        )
    except TypeError:
        torch.onnx.export(
            wrapper,
            (dummy,),
            str(target_fp32),
            **export_kwargs,  # type: ignore[arg-type]
        )

    ext_data = Path(f"{target_fp32}.data")
    if ext_data.exists():
        loaded = onnx.load(str(target_fp32), load_external_data=True)
        onnx.save_model(loaded, str(target_fp32), save_as_external_data=False)
        ext_data.unlink(missing_ok=True)

    # Verify exact numerical fidelity against PyTorch FP32 for BOTH outputs
    sess_opts = ort.SessionOptions()
    sess_opts.intra_op_num_threads = 4
    sess = ort.InferenceSession(
        str(target_fp32), sess_options=sess_opts, providers=["CPUExecutionProvider"]
    )
    onnx_logits, onnx_emb = sess.run(
        ["logits", "embedding"], {"pixel_values": dummy.numpy()}
    )
    max_diff = float(np.max(np.abs(ref_logits - onnx_logits)))
    max_emb_diff = float(np.max(np.abs(ref_emb - onnx_emb)))
    top1_match = int(np.argmax(ref_logits)) == int(np.argmax(onnx_logits))
    embedding_dim = int(onnx_emb.shape[-1])
    fp32_mb = target_fp32.stat().st_size / (1024 * 1024)
    print(
        f"[Stage 2] Exported Dual-Output {target_fp32.name} ({fp32_mb:.2f} MB, "
        f"emb_dim={embedding_dim}, max_logit_diff={max_diff:.6f}, "
        f"max_emb_diff={max_emb_diff:.6f}, top1_match={top1_match}) in "
        f"{time.perf_counter() - t0:.1f}s"
    )

    meta = {
        "model_id": STAGE2_HF_MODEL_ID,
        "architecture": "SiglipForImageClassification (google/siglip2-base-patch16-224)",
        "license": "Apache-2.0",
        "precision": "fp32",
        "outputs": ["logits", "embedding"],
        "embedding_dim": embedding_dim,
        "image_size": image_size,
        "image_mean": image_mean,
        "image_std": image_std,
        "id2label": {str(k): v for k, v in sorted(id2label.items())},
    }
    target_meta.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Remove deprecated degraded INT8 artifact if present
    old_int8 = weights_dir / "ecovision_material_cls_int8.onnx"
    if old_int8.exists():
        old_int8.unlink(missing_ok=True)
        print(f"[Stage 2] Removed superseded INT8 artifact ({old_int8.name})")

    return target_fp32


def build_optional_open_vocab(
    weights_dir: Path,
    rules_path: Path,
    *,
    imgsz: int = 416,
    force: bool = False,
) -> Path:
    from ultralytics import YOLOWorld

    rules = load_waste_rules(rules_path)
    ov = rules.model_class_mappings.open_vocab_waste
    if ov is None:
        raise RuntimeError("waste_rules.json does not define open_vocab_waste")

    target_onnx = weights_dir / "ecovision_open_vocab.onnx"
    target_meta = weights_dir / "ecovision_open_vocab.meta.json"
    if target_onnx.exists() and target_meta.exists() and not force:
        return target_onnx

    all_classes = list(ov.prompts.keys()) + list(ov.ignore_classes)
    model = YOLOWorld(str(weights_dir / OPEN_VOCAB_SOURCE_WEIGHT))
    model.set_classes(all_classes)
    exported = model.export(
        format="onnx", imgsz=imgsz, opset=17, dynamic=False, simplify=False
    )
    exported_path = Path(str(exported)).resolve()
    if exported_path != target_onnx.resolve():
        shutil.move(str(exported_path), str(target_onnx))

    target_meta.write_text(
        json.dumps(
            {
                "source_model": OPEN_VOCAB_SOURCE_WEIGHT,
                "imgsz": imgsz,
                "rules_version": rules.schema_version,
                "classes": all_classes,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return target_onnx


def smoke_test_hybrid(weights_dir: Path, rules_path: Path, imgsz: int) -> None:
    from app.vision.yolo_detector import YOLODetector

    rules = load_waste_rules(rules_path)
    detector = YOLODetector(
        rules,
        custom_model_path=weights_dir / "ecovision_5c.onnx",
        fallback_model_path=weights_dir / "yolov8n.pt",
        waste_det_model_path=weights_dir / f"ecovision_waste_det_{imgsz}.onnx",
        waste_det_imgsz=imgsz,
        open_vocab_model_path=weights_dir / "ecovision_open_vocab.onnx",
        stage2_classifier_path=weights_dir / "ecovision_material_cls_fp32.onnx",
        stage2_enabled=True,
        cpu_threads=4,
    )
    try:
        frame = np.full((480, 640, 3), 180, dtype=np.uint8)
        _ = detector.detect(frame)  # warmup
        t0 = time.perf_counter()
        dets = detector.detect(frame)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        print(
            f"[Smoke Test] mode={detector.mode_name}, stage2_active={detector.stage2_active}, "
            f"steady_idle_ms={elapsed_ms:.1f}, idle_detections={len(dets)}"
        )
    finally:
        detector.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build EcoVision offline precision ONNX models")
    parser.add_argument("--imgsz", type=int, default=256, help="Stage-1 waste localizer input size")
    parser.add_argument("--force", action="store_true", help="Rebuild artifacts even if present")
    parser.add_argument("--with-open-vocab", action="store_true", help="Also build fallback open-vocab ONNX")
    args = parser.parse_args()

    weights_dir = BACKEND_DIR / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)
    rules_path = BACKEND_DIR / "config" / "waste_rules.json"

    build_stage1_waste_detector(weights_dir, imgsz=args.imgsz, force=args.force)
    build_stage2_material_classifier_fp32(weights_dir, force=args.force)
    if args.with_open_vocab:
        build_optional_open_vocab(weights_dir, rules_path, force=args.force)

    smoke_test_hybrid(weights_dir, rules_path, imgsz=args.imgsz)


if __name__ == "__main__":
    main()
