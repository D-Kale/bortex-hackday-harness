from __future__ import annotations

import ast
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from app.schemas.rules import (
    PromptMappingEntry,
    ScanMode,
    VisionPrecisionSettings,
    WasteCategoryId,
    WasteRulesConfig,
)
from app.schemas.vision import NormalizedBBox, RawDetection, VisionMode
from app.vision.base import VisionDetector
from app.vision.material_classifier import (
    MaterialClassificationResult,
    Stage2MaterialClassifier,
)
from app.vision.roi_and_filters import (
    OfflineFaceGuard,
    RoiBox,
    clamp_roi_box,
    crop_frame_to_roi,
    is_bottom_torso_slab,
    is_box_in_processed_zones,
    is_skin_dominated_box,
    map_roi_bbox_to_frame,
    overlaps_any_face,
    score_primary_candidate,
)
from app.vision.tracker import compute_centroid_distance, compute_iou

logger = logging.getLogger(__name__)

# Lower internal threshold captures uncertain objects [0.30, 0.60) for UX guidance
INTERNAL_CONF_THRESHOLD = 0.30
INTERNAL_IOU_THRESHOLD = 0.45
CROSS_CLASS_NMS_IOU = 0.60


class CropMaterialClassifier(Protocol):
    def classify_crop(
        self,
        frame_bgr: np.ndarray,
        bbox: NormalizedBBox,
        *,
        now: float | None = None,
        use_cache: bool = True,
        cache_namespace: str = "default",
    ) -> MaterialClassificationResult | None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Stage1Candidate:
    category_id: WasteCategoryId
    raw_label: str
    detected_item_es: str
    confidence: float
    bbox: NormalizedBBox
    protect_contaminant: bool = False
    is_generic: bool = False
    coarse_waste_type: str | None = None  # "organic" | "recyclable" | "residual"


def configure_cpu_threads(cpu_threads: int) -> None:
    """Clamp CPU thread pools so inference leaves headroom for Next.js & UI (Rule 10)."""
    clamped = str(max(1, cpu_threads))
    os.environ["OMP_NUM_THREADS"] = clamped
    os.environ["MKL_NUM_THREADS"] = clamped
    try:
        import torch

        torch.set_num_threads(max(1, cpu_threads))
    except Exception:  # pragma: no cover - defensive when torch absent
        pass


class DirectOnnxYoloRunner:
    """
    Lightweight pure-NumPy + ONNX Runtime YOLOv8/v11 detection runner with
    strictly bounded CPU threads (Rule 10). Avoids Ultralytics' default
    unbounded ORT thread pool and per-frame PyTorch tensor conversion overhead.
    """

    def __init__(
        self,
        model_path: Path,
        *,
        imgsz: int = 256,
        cpu_threads: int = 4,
    ) -> None:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, int(cpu_threads))
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        inp = self._session.get_inputs()[0]
        out = self._session.get_outputs()[0]
        self._input_name = inp.name
        self._output_name = out.name

        inp_shape = inp.shape
        if (
            len(inp_shape) == 4
            and isinstance(inp_shape[2], int)
            and isinstance(inp_shape[3], int)
            and inp_shape[2] == inp_shape[3]
        ):
            self._imgsz = int(inp_shape[2])
        else:
            self._imgsz = int(imgsz)

        out_shape = out.shape
        if len(out_shape) != 3 or not (
            isinstance(out_shape[1], int) and out_shape[1] >= 5
        ):
            raise ValueError(f"Unsupported direct YOLO ONNX output shape: {out_shape}")

        self.names: dict[int, str] = {}
        meta = self._session.get_modelmeta().custom_metadata_map or {}
        raw_names = meta.get("names")
        if raw_names:
            try:
                parsed = ast.literal_eval(raw_names)
                if isinstance(parsed, dict):
                    self.names = {int(k): str(v) for k, v in parsed.items()}
                elif isinstance(parsed, (list, tuple)):
                    self.names = {idx: str(v) for idx, v in enumerate(parsed)}
            except Exception:
                pass

    def predict(
        self,
        img_bgr: np.ndarray,
        *,
        conf: float = 0.25,
        iou: float = 0.45,
    ) -> list[tuple[list[float], float, int]]:
        src_h, src_w = img_bgr.shape[:2]
        if src_h < 2 or src_w < 2:
            return []

        size = self._imgsz
        scale = min(size / float(src_w), size / float(src_h))
        new_w = max(1, int(round(src_w * scale)))
        new_h = max(1, int(round(src_h * scale)))
        pad_x = (size - new_w) / 2.0
        pad_y = (size - new_h) / 2.0

        resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        top = int(round(pad_y - 0.1))
        left = int(round(pad_x - 0.1))
        canvas[top : top + new_h, left : left + new_w] = resized

        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        tensor = np.transpose(rgb.astype(np.float32) * (1.0 / 255.0), (2, 0, 1))
        batch = np.expand_dims(tensor, axis=0)

        raw = self._session.run([self._output_name], {self._input_name: batch})[0]
        preds = np.asarray(raw, dtype=np.float32)
        if preds.ndim == 3:
            preds = preds[0]
        # Standard YOLOv8/v11 layout is (4 + num_classes, num_anchors) -> transpose to (N, 4+C)
        if preds.shape[0] < preds.shape[1]:
            preds = preds.T

        if preds.shape[1] < 5:
            return []

        scores_mat = preds[:, 4:]
        cls_ids = np.argmax(scores_mat, axis=1)
        confs = scores_mat[np.arange(preds.shape[0]), cls_ids]
        keep = confs >= float(conf)
        if not np.any(keep):
            return []

        kept_boxes = preds[keep, :4]
        kept_confs = confs[keep]
        kept_cls = cls_ids[keep]

        # Convert center (cx, cy, w, h) in letterbox pixels -> (x1, y1, x2, y2) in source pixels
        cx = kept_boxes[:, 0]
        cy = kept_boxes[:, 1]
        bw = kept_boxes[:, 2]
        bh = kept_boxes[:, 3]
        x1 = np.clip((cx - bw * 0.5 - left) / scale, 0.0, float(src_w))
        y1 = np.clip((cy - bh * 0.5 - top) / scale, 0.0, float(src_h))
        x2 = np.clip((cx + bw * 0.5 - left) / scale, 0.0, float(src_w))
        y2 = np.clip((cy + bh * 0.5 - top) / scale, 0.0, float(src_h))

        nms_boxes = [
            [float(bx1), float(by1), float(bx2 - bx1), float(by2 - by1)]
            for bx1, by1, bx2, by2 in zip(x1, y1, x2, y2)
        ]
        indices = cv2.dnn.NMSBoxes(
            nms_boxes,
            [float(c) for c in kept_confs],
            score_threshold=float(conf),
            nms_threshold=float(iou),
        )
        if indices is None or len(indices) == 0:
            return []

        flat_idx = np.asarray(indices).reshape(-1).tolist()
        detections: list[tuple[list[float], float, int]] = []
        for i in flat_idx:
            detections.append(
                (
                    [float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])],
                    float(kept_confs[i]),
                    int(kept_cls[i]),
                )
            )
        return detections


def suppress_overlapping_candidates(
    candidates: list[Stage1Candidate], iou_threshold: float = CROSS_CLASS_NMS_IOU
) -> list[Stage1Candidate]:
    """
    Class-agnostic NMS to prevent overlapping multi-label boxes on the exact
    same physical item from spawning duplicate tracks.
    """
    ordered = sorted(candidates, key=lambda c: c.confidence, reverse=True)
    kept: list[Stage1Candidate] = []
    for cand in ordered:
        if any(compute_iou(cand.bbox, prev.bbox) >= iou_threshold for prev in kept):
            continue
        kept.append(cand)
    return kept


def fuse_waste_detector_and_stage2(
    cand: Stage1Candidate,
    stage2: MaterialClassificationResult | None,
    precision: VisionPrecisionSettings,
) -> RawDetection:
    """
    Empirically validated fusion for dedicated 3-stream waste localizer
    (organic / recyclable / residual — khanhromvn/waste-detection-yolo11 MIT)
    paired with Stage-2 10-class material specialist (SigLIP2 FP32 ONNX).
    """
    s1_cls = (cand.coarse_waste_type or "").strip().lower()
    s1_conf = float(min(max(cand.confidence, 0.0), 1.0))

    if stage2 is None:
        return RawDetection(
            category_id=cand.category_id,
            raw_label=cand.raw_label,
            detected_item_es=cand.detected_item_es,
            confidence=round(s1_conf, 4),
            bbox=cand.bbox,
        )

    if stage2.raw_label.startswith("hitl_proto:"):
        return RawDetection(
            category_id=stage2.category_id,
            raw_label=stage2.raw_label,
            detected_item_es=stage2.item_label_es,
            confidence=round(min(0.97, max(0.88, stage2.confidence)), 4),
            bbox=cand.bbox,
        )

    s2_cat = stage2.category_id
    s2_conf = float(min(max(stage2.confidence, 0.0), 1.0))
    s2_probs = stage2.category_probs

    if s1_cls == "organic":
        if s2_cat == "organic" or float(s2_probs.get("organic", 0.0)) >= 0.20:
            fused_conf = min(
                0.99, 0.45 * s1_conf + 0.55 * max(float(s2_probs.get("organic", 0.0)), 0.65)
            )
            return RawDetection(
                category_id="organic",
                raw_label=f"organic>{stage2.raw_label}",
                detected_item_es="Residuo orgánico / alimento",
                confidence=round(fused_conf, 4),
                bbox=cand.bbox,
            )
        if s2_conf >= precision.stage2_override_min_conf:
            return RawDetection(
                category_id=s2_cat,
                raw_label=f"organic>{stage2.raw_label}",
                detected_item_es=stage2.item_label_es,
                confidence=round(min(0.86, s2_conf * 0.85), 4),
                bbox=cand.bbox,
            )
        return RawDetection(
            category_id="organic",
            raw_label=f"organic>{stage2.raw_label}",
            detected_item_es="Residuo orgánico / alimento",
            confidence=0.54,
            bbox=cand.bbox,
        )

    if s1_cls == "residual":
        if s2_cat == "non_recyclable":
            fused_conf = min(0.99, 0.40 * s1_conf + 0.60 * s2_conf)
            return RawDetection(
                category_id="non_recyclable",
                raw_label=f"residual>{stage2.raw_label}",
                detected_item_es=stage2.item_label_es,
                confidence=round(fused_conf, 4),
                bbox=cand.bbox,
            )
        if s1_conf >= 0.60 and s2_conf < 0.88:
            # Anti-contamination rescue: high-confidence residual detector prevents bad recycling
            fused_conf = min(
                0.86,
                0.55 * s1_conf + 0.45 * max(float(s2_probs.get("non_recyclable", 0.0)), 0.45),
            )
            return RawDetection(
                category_id="non_recyclable",
                raw_label=f"residual>{stage2.raw_label}",
                detected_item_es="Residuo no reciclable / contaminado",
                confidence=round(fused_conf, 4),
                bbox=cand.bbox,
            )
        if s2_conf >= 0.88:
            return RawDetection(
                category_id=s2_cat,
                raw_label=f"residual>{stage2.raw_label}",
                detected_item_es=stage2.item_label_es,
                confidence=round(min(0.85, s2_conf * 0.82), 4),
                bbox=cand.bbox,
            )
        return RawDetection(
            category_id="non_recyclable",
            raw_label=f"residual>{stage2.raw_label}",
            detected_item_es="Residuo no reciclable",
            confidence=0.54,
            bbox=cand.bbox,
        )

    # s1_cls == "recyclable": Stage-2 specialist determines exact recyclable material bin
    fused_conf = min(0.99, 0.25 * s1_conf + 0.75 * s2_conf)
    return RawDetection(
        category_id=s2_cat,
        raw_label=f"recyclable>{stage2.raw_label}",
        detected_item_es=stage2.item_label_es,
        confidence=round(fused_conf, 4),
        bbox=cand.bbox,
    )


def fuse_stage1_and_stage2(
    cand: Stage1Candidate,
    stage2: MaterialClassificationResult | None,
    precision: VisionPrecisionSettings,
) -> RawDetection:
    """
    Deterministic, contamination-safe fusion between Stage-1 open-vocabulary
    localization and Stage-2 pretrained waste material classification.
    """
    if cand.coarse_waste_type is not None:
        return fuse_waste_detector_and_stage2(cand, stage2, precision)

    det_cat = cand.category_id
    det_conf = float(min(max(cand.confidence, 0.0), 1.0))

    if stage2 is None:
        calibrated = min(0.95, det_conf * 1.15) if det_conf >= 0.45 else det_conf
        return RawDetection(
            category_id=det_cat,
            raw_label=cand.raw_label,
            detected_item_es=cand.detected_item_es,
            confidence=round(min(max(calibrated, 0.0), 0.99), 4),
            bbox=cand.bbox,
        )

    if stage2.raw_label.startswith("hitl_proto:"):
        return RawDetection(
            category_id=stage2.category_id,
            raw_label=stage2.raw_label,
            detected_item_es=stage2.item_label_es,
            confidence=round(min(0.97, max(0.88, stage2.confidence)), 4),
            bbox=cand.bbox,
        )

    cls_cat = stage2.category_id
    cls_conf = float(min(max(stage2.confidence, 0.0), 1.0))
    stage2_prob_for_det = float(stage2.category_probs.get(det_cat, 0.0))

    if cls_cat == det_cat:
        s1_norm = min(det_conf / 0.65, 1.0)
        fused_conf = min(0.99, max(0.0, 0.35 * s1_norm + 0.65 * cls_conf))
        item_label = (
            stage2.item_label_es if cand.is_generic else cand.detected_item_es
        )
        return RawDetection(
            category_id=det_cat,
            raw_label=cand.raw_label,
            detected_item_es=item_label,
            confidence=round(fused_conf, 4),
            bbox=cand.bbox,
        )

    if cand.is_generic and not cand.protect_contaminant and cls_conf >= 0.65:
        refined_conf = min(0.92, 0.25 * min(det_conf / 0.60, 1.0) + 0.75 * cls_conf)
        return RawDetection(
            category_id=cls_cat,
            raw_label=f"{cand.raw_label}>{stage2.raw_label}",
            detected_item_es=stage2.item_label_es,
            confidence=round(refined_conf, 4),
            bbox=cand.bbox,
        )

    if cand.protect_contaminant and det_cat == "non_recyclable" and det_conf >= 0.32:
        if cls_conf >= 0.88:
            return RawDetection(
                category_id="non_recyclable",
                raw_label=cand.raw_label,
                detected_item_es=cand.detected_item_es,
                confidence=0.52,
                bbox=cand.bbox,
            )
        safe_conf = (
            min(0.84, max(0.64, det_conf * 1.25))
            if det_conf >= 0.42
            else min(0.56, det_conf * 1.15)
        )
        return RawDetection(
            category_id="non_recyclable",
            raw_label=cand.raw_label,
            detected_item_es=cand.detected_item_es,
            confidence=round(safe_conf, 4),
            bbox=cand.bbox,
        )

    if (
        cls_conf >= precision.stage2_override_min_conf
        and det_conf < precision.stage1_weak_max_conf
    ):
        rescued_conf = min(0.88, cls_conf * 0.88)
        return RawDetection(
            category_id=cls_cat,
            raw_label=f"{cand.raw_label}>{stage2.raw_label}",
            detected_item_es=stage2.item_label_es,
            confidence=round(rescued_conf, 4),
            bbox=cand.bbox,
        )

    if det_conf >= 0.58 and stage2_prob_for_det >= 0.25:
        kept_conf = min(0.76, 0.60 * det_conf + 0.40 * (stage2_prob_for_det + 0.35))
        return RawDetection(
            category_id=det_cat,
            raw_label=cand.raw_label,
            detected_item_es=cand.detected_item_es,
            confidence=round(kept_conf, 4),
            bbox=cand.bbox,
        )

    preferred_cat = cls_cat if cls_conf >= det_conf + 0.15 else det_cat
    preferred_label = (
        stage2.item_label_es if preferred_cat == cls_cat else cand.detected_item_es
    )
    uncertain_conf = min(0.54, max(0.32, max(det_conf, cls_conf) * 0.56))
    return RawDetection(
        category_id=preferred_cat,
        raw_label=cand.raw_label,
        detected_item_es=preferred_label,
        confidence=round(uncertain_conf, 4),
        bbox=cand.bbox,
    )


class YOLODetector(VisionDetector):
    """
    100% local Edge AI detector supporting:
      1. hybrid_onnx (Primary): Dedicated YOLO11 Waste Localizer (MIT, 320px ONNX)
         + Stage-2 SigLIP2 FP32 Waste Material Classifier (Apache-2.0 ONNX)
      2. open_vocab_onnx / hybrid_onnx: Open-Vocabulary YOLO-World ONNX
      3. yolo_onnx / yolo_cpu: Custom 5-class closed-set model
      4. coco_fallback: Baseline YOLOv8n COCO fallback
    All mappings and Spanish item labels are loaded strictly from
    waste_rules.json (Rule 7).
    """

    def __init__(
        self,
        rules: WasteRulesConfig,
        *,
        custom_model_path: Path,
        fallback_model_path: Path,
        waste_det_model_path: Path | None = None,
        waste_det_imgsz: int = 320,
        open_vocab_model_path: Path | None = None,
        stage2_classifier_path: Path | None = None,
        stage2_enabled: bool = True,
        stage2_classifier_override: CropMaterialClassifier | None = None,
        ecovision_head_path: Path | None = None,
        ecovision_head_enabled: bool = True,
        prototype_memory_path: Path | None = None,
        scan_mode: ScanMode | None = None,
        roi_enabled: bool | None = None,
        imgsz: int = 416,
        cpu_threads: int = 4,
    ) -> None:
        configure_cpu_threads(cpu_threads)
        self._rules = rules
        self._precision = rules.vision_precision
        self._imgsz = imgsz
        self._prototype_memory_path = prototype_memory_path
        self._ecovision_head_path = ecovision_head_path
        self._ecovision_head_enabled = ecovision_head_enabled
        self._max_objects = rules.station_defaults.max_simultaneous_objects
        self._scan_mode: ScanMode = (
            scan_mode or rules.station_defaults.default_scan_mode
        )
        self._roi_enabled: bool = (
            rules.vision_precision.roi_enabled
            if roi_enabled is None
            else roi_enabled
        )
        self._roi_box: RoiBox = clamp_roi_box(rules.vision_precision.roi_box)
        self._face_guard: OfflineFaceGuard | None = (
            OfflineFaceGuard()
            if rules.vision_precision.face_rejection_enabled
            else None
        )
        self._category_display_names: dict[WasteCategoryId, str] = {
            cat.id: cat.display_name for cat in rules.categories
        }

        self._waste_yolo_map: dict[str, str] = {
            key.strip().lower(): val.strip().lower()
            for key, val in rules.model_class_mappings.waste_yolo11_3c.items()
        }
        self._custom_map: dict[str, WasteCategoryId] = (
            rules.model_class_mappings.ecovision_custom_5c
        )
        self._coco_map: dict[str, WasteCategoryId] = {
            key.strip().lower(): val
            for key, val in rules.model_class_mappings.coco_fallback.items()
        }
        self._item_labels_es: dict[str, str] = {
            key.strip().lower(): val
            for key, val in rules.model_class_mappings.item_labels_es.items()
        }
        self._open_vocab_prompts: dict[str, PromptMappingEntry] = {}
        self._ignore_classes: set[str] = set()
        if rules.model_class_mappings.open_vocab_waste is not None:
            self._open_vocab_prompts = {
                key.strip().lower(): entry
                for key, entry in rules.model_class_mappings.open_vocab_waste.prompts.items()
            }
            self._ignore_classes = {
                item.strip().lower()
                for item in rules.model_class_mappings.open_vocab_waste.ignore_classes
            }

        self._open_vocab_class_names: dict[int, str] = {}
        self._stage2: CropMaterialClassifier | None = None
        self._last_stage1_boxes: list[NormalizedBBox] = []
        self._direct_onnx_runner: DirectOnnxYoloRunner | None = None
        self._model: Any = None

        # Priority 1: Dedicated YOLO11 Waste Localizer + Stage-2 SigLIP2 FP32 Specialist
        if (
            waste_det_model_path is not None
            and waste_det_model_path.exists()
            and stage2_enabled
        ):
            self._init_stage2(
                stage2_enabled=True,
                stage2_classifier_path=stage2_classifier_path,
                stage2_override=stage2_classifier_override,
                cpu_threads=cpu_threads,
            )
            if self._stage2 is not None:
                self._model_path = waste_det_model_path
                self._profile = "waste_yolo11_3c"
                self._imgsz = waste_det_imgsz
                if waste_det_model_path.suffix.lower() == ".onnx":
                    try:
                        self._direct_onnx_runner = DirectOnnxYoloRunner(
                            waste_det_model_path,
                            imgsz=waste_det_imgsz,
                            cpu_threads=cpu_threads,
                        )
                    except Exception as exc:
                        logger.warning(
                            "DirectOnnxYoloRunner fallback to Ultralytics for %s: %s",
                            waste_det_model_path,
                            exc,
                        )
                        self._direct_onnx_runner = None
                if self._direct_onnx_runner is None:
                    from ultralytics import YOLO

                    self._model = YOLO(str(waste_det_model_path), task="detect")
                self._mode: VisionMode = "hybrid_onnx"
                logger.info(
                    "Loaded EcoVision Primary Hybrid Precision Engine (%s) from %s (imgsz=%d, direct_ort=%s, threads=%d)",
                    self._mode,
                    waste_det_model_path,
                    self._imgsz,
                    self._direct_onnx_runner is not None,
                    cpu_threads,
                )
                return

        from ultralytics import YOLO

        # Priority 2: Open-Vocabulary YOLO-World ONNX (+ optional Stage-2)
        if (
            open_vocab_model_path is not None
            and open_vocab_model_path.exists()
            and self._open_vocab_prompts
        ):
            self._model_path = open_vocab_model_path
            self._profile = "open_vocab_waste"
            self._model = YOLO(str(open_vocab_model_path), task="detect")
            self._load_open_vocab_meta(open_vocab_model_path)
            self._init_stage2(
                stage2_enabled=stage2_enabled,
                stage2_classifier_path=stage2_classifier_path,
                stage2_override=stage2_classifier_override,
                cpu_threads=cpu_threads,
            )
            self._mode = (
                "hybrid_onnx" if self._stage2 is not None else "open_vocab_onnx"
            )
            logger.info(
                "Loaded EcoVision open-vocab model (%s) from %s (stage2=%s)",
                self._mode,
                open_vocab_model_path,
                self._stage2 is not None,
            )
        # Priority 3: Custom 5-class closed-set model
        elif custom_model_path.exists():
            self._model_path = custom_model_path
            self._profile = "ecovision_custom_5c"
            self._model = YOLO(str(custom_model_path), task="detect")
            self._init_stage2(
                stage2_enabled=stage2_enabled,
                stage2_classifier_path=stage2_classifier_path,
                stage2_override=stage2_classifier_override,
                cpu_threads=cpu_threads,
            )
            if self._stage2 is not None:
                self._mode = "hybrid_onnx"
            else:
                self._mode = (
                    "yolo_onnx"
                    if custom_model_path.suffix.lower() == ".onnx"
                    else "yolo_cpu"
                )
            logger.info(
                "Loaded custom EcoVision model (%s) from %s",
                self._mode,
                custom_model_path,
            )
        # Priority 4: Transparent COCO baseline fallback
        else:
            fallback_model_path.parent.mkdir(parents=True, exist_ok=True)
            self._model_path = fallback_model_path
            self._profile = "coco_fallback"
            self._mode = "coco_fallback"
            self._model = YOLO(str(fallback_model_path), task="detect")
            logger.warning(
                "Precision/custom models not found; running transparent coco_fallback (%s)",
                fallback_model_path,
            )

    def _load_open_vocab_meta(self, model_path: Path) -> None:
        meta_path = model_path.with_suffix(".meta.json")
        if not meta_path.exists():
            return
        try:
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
            classes = payload.get("classes", [])
            if isinstance(classes, list):
                self._open_vocab_class_names = {
                    idx: str(name) for idx, name in enumerate(classes)
                }
        except Exception as exc:
            logger.warning("Failed reading open-vocab metadata %s: %s", meta_path, exc)

    def _init_stage2(
        self,
        *,
        stage2_enabled: bool,
        stage2_classifier_path: Path | None,
        stage2_override: CropMaterialClassifier | None,
        cpu_threads: int,
    ) -> None:
        if not stage2_enabled:
            return
        if stage2_override is not None:
            self._stage2 = stage2_override
            return
        if stage2_classifier_path is not None and stage2_classifier_path.exists():
            try:
                self._stage2 = Stage2MaterialClassifier(
                    stage2_classifier_path,
                    self._rules,
                    cpu_threads=cpu_threads,
                    prototype_memory_path=self._prototype_memory_path,
                    ecovision_head_path=self._ecovision_head_path,
                    ecovision_head_enabled=self._ecovision_head_enabled,
                )
            except Exception as exc:
                logger.warning(
                    "Could not load Stage-2 classifier at %s (falling back to Stage-1 only): %s",
                    stage2_classifier_path,
                    exc,
                )

    @property
    def mode_name(self) -> VisionMode:
        return self._mode

    @property
    def model_path(self) -> Path:
        return self._model_path

    @property
    def stage2_active(self) -> bool:
        return self._stage2 is not None

    def extract_crop_embedding(self, crop_bgr: np.ndarray) -> np.ndarray | None:
        if isinstance(self._stage2, Stage2MaterialClassifier):
            return self._stage2.extract_embedding_bgr(crop_bgr)
        return None

    @property
    def scan_mode(self) -> ScanMode:
        return self._scan_mode

    def set_scan_mode(self, mode: ScanMode) -> None:
        self._scan_mode = mode

    @property
    def roi_box(self) -> RoiBox | None:
        return self._roi_box if self._roi_enabled else None

    @property
    def last_observed_boxes(self) -> list[NormalizedBBox]:
        return list(self._last_stage1_boxes)

    def set_roi_enabled(self, enabled: bool) -> None:
        self._roi_enabled = enabled

    def close(self) -> None:
        if self._stage2 is not None:
            try:
                self._stage2.close()
            except Exception:
                pass

    def detect(
        self,
        frame_bgr: np.ndarray,
        *,
        locked_bbox: NormalizedBBox | None = None,
        processed_zones: list[NormalizedBBox] | None = None,
        camera_id: str = "cam-0",
        scan_mode: ScanMode | None = None,
    ) -> list[RawDetection]:
        self._last_stage1_boxes = []
        if frame_bgr is None or frame_bgr.size == 0:
            return []

        use_roi = self._roi_enabled
        if use_roi:
            infer_img, active_roi = crop_frame_to_roi(frame_bgr, self._roi_box)
        else:
            infer_img = frame_bgr
            active_roi = (0.0, 0.0, 1.0, 1.0)

        infer_h, infer_w = infer_img.shape[:2]
        if infer_h < 16 or infer_w < 16:
            return []

        use_precision_thr = self._profile in ("waste_yolo11_3c", "open_vocab_waste")
        conf_thr = (
            self._precision.stage1_internal_conf
            if use_precision_thr
            else INTERNAL_CONF_THRESHOLD
        )
        iou_thr = (
            self._precision.stage1_iou_threshold
            if use_precision_thr
            else INTERNAL_IOU_THRESHOLD
        )

        if self._direct_onnx_runner is not None:
            direct_preds = self._direct_onnx_runner.predict(
                infer_img,
                conf=conf_thr,
                iou=iou_thr,
            )
            if not direct_preds:
                return []
            names: Any = self._direct_onnx_runner.names
            xyxy_list = [item[0] for item in direct_preds]
            conf_list = [item[1] for item in direct_preds]
            cls_list = [item[2] for item in direct_preds]
        else:
            results = self._model.predict(
                source=infer_img,
                imgsz=self._imgsz,
                conf=conf_thr,
                iou=iou_thr,
                device="cpu",
                verbose=False,
            )
            if not results:
                return []

            result = results[0]
            boxes = result.boxes
            if boxes is None or len(boxes) == 0:
                return []

            names = result.names or {}
            xyxy_list = boxes.xyxy.cpu().tolist()
            conf_list = boxes.conf.cpu().tolist()
            cls_list = boxes.cls.cpu().tolist()

        face_boxes: list[NormalizedBBox] = (
            self._face_guard.detect_faces(frame_bgr)
            if self._face_guard is not None
            else []
        )

        candidates: list[Stage1Candidate] = []
        for coords, conf, cls_idx_raw in zip(xyxy_list, conf_list, cls_list):
            cls_id = int(cls_idx_raw)
            raw_label = self._resolve_raw_label(cls_id, names)
            mapped = self._map_stage1_candidate(cls_id, raw_label)
            if mapped is None:
                continue

            rx1 = min(max(coords[0] / infer_w, 0.0), 1.0)
            ry1 = min(max(coords[1] / infer_h, 0.0), 1.0)
            rx2 = min(max(coords[2] / infer_w, 0.0), 1.0)
            ry2 = min(max(coords[3] / infer_h, 0.0), 1.0)
            if rx2 <= rx1 or ry2 <= ry1:
                continue

            roi_bbox = NormalizedBBox(x1=rx1, y1=ry1, x2=rx2, y2=ry2)
            if use_precision_thr:
                if (
                    roi_bbox.area < self._precision.min_bbox_area_ratio
                    or roi_bbox.area > self._precision.max_bbox_area_ratio
                ):
                    continue
                if use_roi and is_bottom_torso_slab(
                    roi_bbox,
                    width_threshold=self._precision.reject_bottom_torso_width_ratio,
                ):
                    continue

            frame_bbox = (
                map_roi_bbox_to_frame(roi_bbox, active_roi) if use_roi else roi_bbox
            )
            if face_boxes and overlaps_any_face(frame_bbox, face_boxes):
                continue

            cat_id, item_es, protect_contaminant, is_generic, coarse_type = mapped
            candidates.append(
                Stage1Candidate(
                    category_id=cat_id,
                    raw_label=raw_label,
                    detected_item_es=item_es,
                    confidence=float(min(max(conf, 0.0), 1.0)),
                    bbox=frame_bbox,
                    protect_contaminant=protect_contaminant,
                    is_generic=is_generic,
                    coarse_waste_type=coarse_type,
                )
            )

        if not candidates:
            return []

        deduped = suppress_overlapping_candidates(candidates)
        self._last_stage1_boxes = [c.bbox for c in deduped]
        zones = processed_zones or []

        effective_scan_mode = scan_mode or self._scan_mode
        if effective_scan_mode == "single":
            locked_matches: list[Stage1Candidate] = []
            fresh_candidates: list[Stage1Candidate] = []
            for cand in deduped:
                if locked_bbox is not None and (
                    compute_iou(cand.bbox, locked_bbox) >= 0.25
                    or compute_centroid_distance(cand.bbox, locked_bbox) <= 0.22
                ):
                    locked_matches.append(cand)
                elif not zones or not is_box_in_processed_zones(cand.bbox, zones):
                    fresh_candidates.append(cand)

            if locked_matches and locked_bbox is not None:
                locked_matches.sort(
                    key=lambda c: (
                        compute_iou(c.bbox, locked_bbox),
                        -compute_centroid_distance(c.bbox, locked_bbox),
                    ),
                    reverse=True,
                )
            fresh_candidates.sort(
                key=lambda c: score_primary_candidate(
                    c.bbox, c.confidence, active_roi
                ),
                reverse=True,
            )
            ordered = (locked_matches + fresh_candidates)[
                : max(3, self._max_objects)
            ]
            target_limit = 1
        else:
            ordered = deduped[: max(self._max_objects + 2, self._max_objects)]
            target_limit = self._max_objects

        detections: list[RawDetection] = []
        for cand in ordered:
            skin_dominated = (
                use_precision_thr
                and use_roi
                and is_skin_dominated_box(
                    frame_bgr,
                    cand.bbox,
                    max_skin_ratio=self._precision.skin_rejection_max_ratio,
                )
            )
            if self._stage2 is not None:
                if isinstance(self._stage2, Stage2MaterialClassifier):
                    stage2_res = self._stage2.classify_crop(
                        frame_bgr, cand.bbox, cache_namespace=camera_id
                    )
                else:
                    stage2_res = self._stage2.classify_crop(frame_bgr, cand.bbox)
                if stage2_res is not None and stage2_res.ignored_non_waste:
                    continue
                if skin_dominated and not (
                    stage2_res is not None
                    and (
                        stage2_res.raw_label.startswith("hitl_proto:")
                        or (
                            stage2_res.category_id != "non_recyclable"
                            and stage2_res.confidence >= 0.85
                        )
                    )
                ):
                    continue
                fused = fuse_stage1_and_stage2(cand, stage2_res, self._precision)
                if stage2_res is None and cand.coarse_waste_type is not None:
                    # Provisional box while async Stage-2 refines exact material (~250ms):
                    # keep box smooth & visible without triggering premature confirmation
                    fused = fused.model_copy(
                        update={
                            "confidence": min(fused.confidence, 0.52),
                            "detected_item_es": "Analizando material...",
                        }
                    )
                detections.append(fused)
            elif use_precision_thr:
                if skin_dominated:
                    continue
                detections.append(
                    fuse_stage1_and_stage2(cand, None, self._precision)
                )
            else:
                if skin_dominated:
                    continue
                detections.append(
                    RawDetection(
                        category_id=cand.category_id,
                        raw_label=cand.raw_label,
                        detected_item_es=cand.detected_item_es,
                        confidence=cand.confidence,
                        bbox=cand.bbox,
                    )
                )
            if len(detections) >= target_limit:
                break
        return detections

    def _resolve_raw_label(self, cls_id: int, names: Any) -> str:
        if self._profile == "open_vocab_waste" and cls_id in self._open_vocab_class_names:
            return self._open_vocab_class_names[cls_id]
        if isinstance(names, dict):
            return str(names.get(cls_id, str(cls_id)))
        if isinstance(names, (list, tuple)) and 0 <= cls_id < len(names):
            return str(names[cls_id])
        return str(cls_id)

    def _map_stage1_candidate(
        self, cls_id: int, raw_label: str
    ) -> tuple[WasteCategoryId, str, bool, bool, str | None] | None:
        normalized = raw_label.strip().lower()

        if self._profile == "waste_yolo11_3c":
            coarse = self._waste_yolo_map.get(normalized, normalized)
            if coarse == "organic":
                return ("organic", "Residuo orgánico / alimento", False, False, "organic")
            if coarse == "residual":
                return ("non_recyclable", "Residuo no reciclable", True, False, "residual")
            if coarse == "recyclable":
                return ("plastic_pet", "Residuo reciclable", False, True, "recyclable")
            return None

        if self._profile == "open_vocab_waste":
            if normalized in self._ignore_classes:
                return None
            entry = self._open_vocab_prompts.get(normalized)
            if entry is None:
                return None
            return (
                entry.category_id,
                entry.item_label_es,
                entry.protect_contaminant,
                entry.is_generic,
                None,
            )

        if self._profile == "ecovision_custom_5c":
            cat_id = self._custom_map.get(str(cls_id))
            if cat_id is None:
                return None
            label_es = self._category_display_names.get(cat_id, cat_id)
            return (cat_id, label_es, cat_id == "non_recyclable", False, None)

        cat_id = self._coco_map.get(normalized)
        if cat_id is None:
            return None
        label_es = self._item_labels_es.get(
            normalized, self._category_display_names.get(cat_id, cat_id)
        )
        return (cat_id, label_es, False, False, None)
