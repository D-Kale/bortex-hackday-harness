from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.schemas.rules import WasteCategoryId, WasteRulesConfig
from app.schemas.vision import NormalizedBBox
from app.vision.ecovision_5c_head import ECOVISION_5C_ORDER, EcoVision5CHead
from app.vision.prototype_memory import PrototypeMemory
from app.vision.tracker import compute_iou

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MaterialClassificationResult:
    category_id: WasteCategoryId
    raw_label: str
    item_label_es: str
    confidence: float
    category_probs: dict[WasteCategoryId, float]
    ignored_non_waste: bool = False
    ignored_reason: str | None = None


@dataclass
class _CacheEntry:
    bbox: NormalizedBBox
    timestamp: float
    result: MaterialClassificationResult
    namespace: str = "default"


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits.astype(np.float32) - float(np.max(logits))
    exp = np.exp(shifted)
    denom = float(np.sum(exp))
    if denom <= 0.0:
        return np.full_like(exp, 1.0 / max(1, exp.size), dtype=np.float32)
    return exp / denom


class Stage2MaterialClassifier:
    """
    100% offline Stage-2 waste material specialist running purely on ONNX
    Runtime CPU (zero transformers or network dependency at runtime — Rules 8 & 10).

    Supports:
      - Dual-Output SigLIP2 FP32 ONNX (10-class waste logits + 768-D semantic
        embedding at 0.0 ms extra encoder cost, ADR-009)
      - Deep Few-Shot 768-D Active Learning calibration (PrototypeMemory v2,
        with automatic 48-D HSV fallback for legacy/mock prototypes)
      - Optional specialized 5-class EcoVision MLP Head (ecovision_5c_head.npz,
        < 0.15 ms pure NumPy) fused with 10-class marginalized probabilities
        while preserving operator-clothing (clothes/shoes) rejection.
    """

    def __init__(
        self,
        model_path: Path,
        rules: WasteRulesConfig,
        *,
        meta_path: Path | None = None,
        cpu_threads: int = 4,
        cache_ttl_ms: int | None = None,
        stale_max_ms: int = 2200,
        async_refresh: bool = True,
        non_blocking_cold_miss: bool = True,
        crop_padding_ratio: float = 0.08,
        prototype_memory_path: Path | None = None,
        ecovision_head_path: Path | None = None,
        ecovision_head_enabled: bool = True,
        ecovision_head_override: EcoVision5CHead | None = None,
    ) -> None:
        import onnxruntime as ort

        self._model_path = model_path
        self._meta_path = meta_path or model_path.with_name(
            "ecovision_material_cls.meta.json"
        )
        if not self._meta_path.exists():
            alt_meta = model_path.with_suffix(".meta.json")
            if alt_meta.exists():
                self._meta_path = alt_meta
            else:
                raise FileNotFoundError(
                    f"Stage 2 metadata JSON not found next to {model_path}"
                )

        meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
        self._id2label: dict[int, str] = {
            int(k): str(v) for k, v in meta["id2label"].items()
        }
        self._image_size: int = int(meta.get("image_size", 224))
        self._mean = np.array(
            meta.get("image_mean", [0.5, 0.5, 0.5]), dtype=np.float32
        ).reshape(1, 1, 3)
        self._std = np.array(
            meta.get("image_std", [0.5, 0.5, 0.5]), dtype=np.float32
        ).reshape(1, 1, 3)
        self._model_id: str = str(meta.get("model_id", "stage2_waste_classifier"))

        self._class_map = {
            key.strip().lower(): val
            for key, val in rules.model_class_mappings.stage2_material_classifier.items()
        }
        self._ignore_classes: set[str] = {
            c.strip().lower() for c in rules.vision_precision.stage2_ignore_classes
        }
        self._ignore_prob_threshold: float = float(
            rules.vision_precision.stage2_ignore_prob_threshold
        )
        self._category_display_names: dict[WasteCategoryId, str] = {
            cat.id: cat.display_name for cat in rules.categories
        }

        ttl_ms = (
            max(int(rules.vision_precision.stage2_cache_ttl_ms), 650)
            if cache_ttl_ms is None
            else cache_ttl_ms
        )
        self._cache_ttl_s = max(0.0, float(ttl_ms) / 1000.0)
        self._stale_max_s = max(self._cache_ttl_s, float(stale_max_ms) / 1000.0)
        self._async_refresh = async_refresh and self._cache_ttl_s > 0.0
        self._non_blocking_cold_miss = bool(non_blocking_cold_miss) and self._async_refresh
        self._crop_padding_ratio = max(0.0, min(0.25, crop_padding_ratio))

        self._lock = threading.Lock()
        self._cache: list[_CacheEntry] = []
        self._refresh_inflight_ns: set[str] = set()
        self._prototypes: PrototypeMemory | None = (
            PrototypeMemory(prototype_memory_path)
            if prototype_memory_path is not None
            else None
        )
        self._last_proto_version: int = (
            self._prototypes.version_token if self._prototypes is not None else 0
        )
        self._executor: ThreadPoolExecutor | None = (
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="ecovision-s2")
            if self._async_refresh
            else None
        )

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = max(1, cpu_threads)
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_name = self._session.get_inputs()[0].name
        output_names = [o.name for o in self._session.get_outputs()]
        self._logits_output_name = output_names[0]
        self._embedding_output_name: str | None = (
            "embedding"
            if "embedding" in output_names
            else (output_names[1] if len(output_names) > 1 else None)
        )
        self._run_output_names = (
            [self._logits_output_name, self._embedding_output_name]
            if self._embedding_output_name is not None
            else [self._logits_output_name]
        )

        self._head_5c: EcoVision5CHead | None = None
        if ecovision_head_override is not None:
            self._head_5c = ecovision_head_override
        elif (
            ecovision_head_enabled
            and self._embedding_output_name is not None
            and ecovision_head_path is not None
            and ecovision_head_path.exists()
        ):
            try:
                loaded_head = EcoVision5CHead(ecovision_head_path)
                if loaded_head.active_by_default:
                    self._head_5c = loaded_head
                else:
                    logger.info(
                        "EcoVision 5C head at %s has active_by_default=False; keeping SigLIP2-10c",
                        ecovision_head_path,
                    )
            except Exception as exc:
                logger.warning(
                    "Could not load EcoVision 5C head at %s (continuing with SigLIP2-10c): %s",
                    ecovision_head_path,
                    exc,
                )

        logger.info(
            "Loaded Stage-2 waste material classifier (%s) from %s (size=%d, dual_emb=%s, head_5c=%s, threads=%d, cache_ttl_ms=%d)",
            self._model_id,
            model_path,
            self._image_size,
            self._embedding_output_name is not None,
            self._head_5c is not None,
            cpu_threads,
            int(self._cache_ttl_s * 1000),
        )

    @property
    def model_path(self) -> Path:
        return self._model_path

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def supports_embeddings(self) -> bool:
        return self._embedding_output_name is not None

    @property
    def ecovision_head_active(self) -> bool:
        return self._head_5c is not None

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def close(self) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    def _run_encoder(
        self, crop_bgr: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray | None]:
        tensor = self._preprocess(crop_bgr)
        outputs = self._session.run(
            self._run_output_names, {self._input_name: tensor}
        )
        logits = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
        embedding: np.ndarray | None = None
        if len(outputs) > 1 and outputs[1] is not None:
            embedding = np.asarray(outputs[1], dtype=np.float32).reshape(-1)
        return logits, embedding

    def extract_embedding_bgr(self, crop_bgr: np.ndarray) -> np.ndarray | None:
        """Extract L2-normalized 768-D semantic embedding for Deep Few-Shot Active Learning."""
        if (
            self._embedding_output_name is None
            or crop_bgr is None
            or crop_bgr.size == 0
        ):
            return None
        h, w = crop_bgr.shape[:2]
        if h < 8 or w < 8:
            return None
        _, emb = self._run_encoder(crop_bgr)
        return emb

    def classify_crop(
        self,
        frame_bgr: np.ndarray,
        bbox: NormalizedBBox,
        *,
        now: float | None = None,
        use_cache: bool = True,
        cache_namespace: str = "default",
    ) -> MaterialClassificationResult | None:
        if frame_bgr is None or frame_bgr.size == 0:
            return None

        if self._prototypes is not None:
            current_proto_ver = self._prototypes.version_token
            needs_clear = False
            with self._lock:
                if current_proto_ver != self._last_proto_version:
                    self._last_proto_version = current_proto_ver
                    needs_clear = True
            if needs_clear:
                self.clear_cache()

        ts = time.monotonic() if now is None else now
        if use_cache and self._cache_ttl_s > 0.0:
            fresh, stale = self._lookup_cache(bbox, ts, cache_namespace)
            if fresh is not None:
                return fresh
            if stale is not None and self._async_refresh:
                crop_copy = self._extract_crop_in_ram(frame_bgr, bbox)
                if crop_copy is not None:
                    self._schedule_async_refresh(
                        crop_copy.copy(), bbox, cache_namespace
                    )
                return stale
            if (
                self._async_refresh
                and getattr(self, "_non_blocking_cold_miss", False)
                and self._executor is not None
            ):
                crop_copy = self._extract_crop_in_ram(frame_bgr, bbox)
                if crop_copy is not None:
                    self._schedule_async_refresh(
                        crop_copy.copy(), bbox, cache_namespace
                    )
                return None

        crop = self._extract_crop_in_ram(frame_bgr, bbox)
        if crop is None:
            return None

        result = self.classify_image_bgr(crop)
        if result is not None and use_cache and self._cache_ttl_s > 0.0:
            self._store_cache(bbox, ts, result, cache_namespace)
        return result

    def classify_image_bgr(
        self, crop_bgr: np.ndarray
    ) -> MaterialClassificationResult | None:
        if crop_bgr is None or crop_bgr.size == 0:
            return None
        h, w = crop_bgr.shape[:2]
        if h < 8 or w < 8:
            return None

        # Single ONNX pass yields both 10-class logits and 768-D semantic embedding
        logits, embedding_768 = self._run_encoder(crop_bgr)
        probs = _softmax(logits)

        category_probs_10c: dict[WasteCategoryId, float] = {
            cat: 0.0 for cat in ECOVISION_5C_ORDER
        }
        best_raw_per_cat: dict[WasteCategoryId, tuple[float, str, str]] = {}
        ignored_prob_sum = 0.0
        top_raw_label = ""
        top_raw_prob = -1.0

        for idx, prob_raw in enumerate(probs.tolist()):
            prob = float(prob_raw)
            raw_label = self._id2label.get(idx, str(idx))
            norm_label = raw_label.strip().lower()
            if prob > top_raw_prob:
                top_raw_prob = prob
                top_raw_label = norm_label
            if norm_label in self._ignore_classes:
                ignored_prob_sum += prob
                continue
            entry = self._class_map.get(norm_label)
            if entry is None:
                continue
            cat_id = entry.category_id
            category_probs_10c[cat_id] += prob
            prev = best_raw_per_cat.get(cat_id)
            if prev is None or prob > prev[0]:
                best_raw_per_cat[cat_id] = (prob, raw_label, entry.item_label_es)

        # Operator clothing / shoes gate ALWAYS runs first so shirts never trigger waste or HITL
        if self._ignore_classes and (
            top_raw_label in self._ignore_classes
            or ignored_prob_sum >= self._ignore_prob_threshold
        ):
            return MaterialClassificationResult(
                category_id="non_recyclable",
                raw_label=top_raw_label or "ignored_non_waste",
                item_label_es="Persona / Ropa ignorada",
                confidence=round(min(max(ignored_prob_sum, 0.0), 1.0), 4),
                category_probs={
                    k: round(float(v), 4) for k, v in category_probs_10c.items()
                },
                ignored_non_waste=True,
                ignored_reason=f"stage2_ignore:{top_raw_label or 'clothing'}",
            )

        # Mejora 1: Deep Few-Shot 768-D semantic prototype calibration (fallback to 48-D HSV)
        if self._prototypes is not None:
            proto_match = (
                self._prototypes.match_embedding(embedding_768)
                if embedding_768 is not None
                else None
            )
            if proto_match is None:
                proto_match = self._prototypes.match(crop_bgr)
            if proto_match is not None:
                proto_conf = round(min(0.98, max(0.89, proto_match.similarity)), 4)
                remainder = round((1.0 - proto_conf) / 4.0, 4)
                proto_probs: dict[WasteCategoryId, float] = {
                    cat: remainder for cat in ECOVISION_5C_ORDER
                }
                proto_probs[proto_match.category_id] = proto_conf
                tag = (
                    "Calibrado Deep 768-D"
                    if proto_match.match_mode == "deep_768d"
                    else "Calibrado HITL"
                )
                return MaterialClassificationResult(
                    category_id=proto_match.category_id,
                    raw_label=f"hitl_proto:{proto_match.item_id}",
                    item_label_es=f"{proto_match.item_label_es} ({tag})",
                    confidence=proto_conf,
                    category_probs=proto_probs,
                )

        # Normalize 10c marginalized probabilities over non-ignored waste classes
        sum_10c = sum(category_probs_10c.values())
        if sum_10c > 1e-6:
            probs_10c_norm: dict[WasteCategoryId, float] = {
                cat: category_probs_10c[cat] / sum_10c for cat in ECOVISION_5C_ORDER
            }
        else:
            probs_10c_norm = dict(category_probs_10c)

        # Mejora 2: Fuse specialized EcoVision 5C MLP head (< 0.15 ms pure NumPy)
        final_probs: dict[WasteCategoryId, float] = probs_10c_norm
        used_head_5c = False
        if self._head_5c is not None and embedding_768 is not None:
            head_probs = self._head_5c.predict_probs(embedding_768)
            if head_probs is not None:
                alpha = self._head_5c.fusion_alpha
                final_probs = {
                    cat: alpha * head_probs[cat] + (1.0 - alpha) * probs_10c_norm[cat]
                    for cat in ECOVISION_5C_ORDER
                }
                used_head_5c = True

        winning_cat: WasteCategoryId = max(
            final_probs, key=lambda c: final_probs[c]
        )
        winning_prob = float(min(max(final_probs[winning_cat], 0.0), 1.0))

        # Preserve specific Spanish sub-label from SigLIP2 when coherent with winner
        best_sub = best_raw_per_cat.get(winning_cat)
        if best_sub is not None and best_sub[0] >= 0.15:
            _, best_raw_label, best_item_es = best_sub
        else:
            best_raw_label = f"ecovision5c:{winning_cat}" if used_head_5c else winning_cat
            best_item_es = self._category_display_names.get(winning_cat, winning_cat)

        return MaterialClassificationResult(
            category_id=winning_cat,
            raw_label=best_raw_label,
            item_label_es=best_item_es,
            confidence=winning_prob,
            category_probs={
                k: round(float(v), 4) for k, v in final_probs.items()
            },
        )

    def _schedule_async_refresh(
        self,
        crop_bgr: np.ndarray,
        bbox: NormalizedBBox,
        namespace: str = "default",
    ) -> None:
        if self._executor is None:
            return
        with self._lock:
            if namespace in self._refresh_inflight_ns:
                return
            self._refresh_inflight_ns.add(namespace)

        def _worker() -> None:
            try:
                res = self.classify_image_bgr(crop_bgr)
                if res is not None:
                    self._store_cache(bbox, time.monotonic(), res, namespace)
            except Exception as exc:  # pragma: no cover
                logger.debug("Stage-2 async refresh error: %s", exc)
            finally:
                with self._lock:
                    self._refresh_inflight_ns.discard(namespace)

        try:
            self._executor.submit(_worker)
        except RuntimeError:
            with self._lock:
                self._refresh_inflight_ns.discard(namespace)

    def _store_cache(
        self,
        bbox: NormalizedBBox,
        ts: float,
        result: MaterialClassificationResult,
        namespace: str = "default",
    ) -> None:
        with self._lock:
            updated = False
            for idx, entry in enumerate(self._cache):
                if entry.namespace == namespace and compute_iou(entry.bbox, bbox) >= 0.55:
                    self._cache[idx] = _CacheEntry(
                        bbox=bbox, timestamp=ts, result=result, namespace=namespace
                    )
                    updated = True
                    break
            if not updated:
                self._cache.append(
                    _CacheEntry(
                        bbox=bbox, timestamp=ts, result=result, namespace=namespace
                    )
                )
            if len(self._cache) > 24:
                self._cache = self._cache[-24:]

    def _lookup_cache(
        self, bbox: NormalizedBBox, now: float, namespace: str = "default"
    ) -> tuple[MaterialClassificationResult | None, MaterialClassificationResult | None]:
        with self._lock:
            self._cache = [
                entry
                for entry in self._cache
                if (now - entry.timestamp) <= self._stale_max_s
            ]
            best_fresh_iou = 0.0
            best_fresh: MaterialClassificationResult | None = None
            best_stale_iou = 0.0
            best_stale: MaterialClassificationResult | None = None
            for entry in self._cache:
                if entry.namespace != namespace:
                    continue
                age = now - entry.timestamp
                iou = compute_iou(entry.bbox, bbox)
                if iou < 0.55:
                    continue
                if age <= self._cache_ttl_s and iou > best_fresh_iou:
                    best_fresh_iou = iou
                    best_fresh = entry.result
                elif age <= self._stale_max_s and iou > best_stale_iou:
                    best_stale_iou = iou
                    best_stale = entry.result
            return best_fresh, best_stale

    def _preprocess(self, crop_bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(
            rgb,
            (self._image_size, self._image_size),
            interpolation=cv2.INTER_LINEAR,
        )
        normalized = (resized.astype(np.float32) / 255.0 - self._mean) / self._std
        chw = np.transpose(normalized, (2, 0, 1))
        return np.expand_dims(chw, axis=0).astype(np.float32, copy=False)

    def _extract_crop_in_ram(
        self, frame_bgr: np.ndarray, bbox: NormalizedBBox
    ) -> np.ndarray | None:
        frame_h, frame_w = frame_bgr.shape[:2]
        pad_x = bbox.width * self._crop_padding_ratio
        pad_y = bbox.height * self._crop_padding_ratio
        x1 = max(0, int(round((bbox.x1 - pad_x) * frame_w)))
        y1 = max(0, int(round((bbox.y1 - pad_y) * frame_h)))
        x2 = min(frame_w, int(round((bbox.x2 + pad_x) * frame_w)))
        y2 = min(frame_h, int(round((bbox.y2 + pad_y) * frame_h)))
        if (x2 - x1) < 12 or (y2 - y1) < 12:
            return None
        return frame_bgr[y1:y2, x1:x2]
