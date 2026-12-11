from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from app.schemas.analytics import DataScope
from app.schemas.rules import WasteCategoryId

logger = logging.getLogger(__name__)

DESCRIPTOR_DIM = 48
EMBEDDING_DIM = 768
DEFAULT_MIN_SIMILARITY = 0.94
DEFAULT_MIN_EMBEDDING_SIMILARITY = 0.91

PrototypeMatchMode = Literal["deep_768d", "hsv_48d"]
EmbeddingExtractor = Callable[[np.ndarray], np.ndarray | None]


@dataclass(frozen=True)
class PrototypeEntry:
    item_id: int
    category_id: WasteCategoryId
    item_label_es: str
    is_demo: bool
    vector: list[float]
    created_at: str
    embedding_768: list[float] | None = None


@dataclass(frozen=True)
class PrototypeMatch:
    item_id: int
    category_id: WasteCategoryId
    item_label_es: str
    similarity: float
    is_demo: bool
    match_mode: PrototypeMatchMode = "hsv_48d"


def normalize_embedding(vec: np.ndarray | list[float] | None) -> np.ndarray | None:
    if vec is None:
        return None
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    if arr.size != EMBEDDING_DIM:
        return None
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-8 or not np.all(np.isfinite(arr)):
        return None
    return (arr / norm).astype(np.float32, copy=False)


def extract_visual_descriptor(crop_bgr: np.ndarray) -> np.ndarray | None:
    """
    Extract a compact 48-dim L2-normalized visual descriptor (< 0.3 ms on CPU,
    100% pure OpenCV + NumPy, zero external models or internet) combining:
      - 40-dim HSV marginal histograms (16 Hue + 12 Saturation + 12 Value)
      - 8-dim spatial luminance & Sobel texture statistics
    Used as an instant fallback when deep 768-D embeddings are unavailable
    (e.g., VISION_MOCK_MODE or legacy v1 prototypes).
    """
    if crop_bgr is None or crop_bgr.size == 0:
        return None
    h, w = crop_bgr.shape[:2]
    if h < 8 or w < 8:
        return None

    resized = cv2.resize(crop_bgr, (96, 96), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)

    h_hist = cv2.calcHist([hsv], [0], None, [16], [0, 180]).reshape(-1).astype(np.float32)
    s_hist = cv2.calcHist([hsv], [1], None, [12], [0, 256]).reshape(-1).astype(np.float32)
    v_hist = cv2.calcHist([hsv], [2], None, [12], [0, 256]).reshape(-1).astype(np.float32)

    h_hist = 0.25 * np.roll(h_hist, -1) + 0.50 * h_hist + 0.25 * np.roll(h_hist, 1)
    s_pad = np.pad(s_hist, (1, 1), mode="edge")
    s_hist = 0.25 * s_pad[:-2] + 0.50 * s_pad[1:-1] + 0.25 * s_pad[2:]
    v_pad = np.pad(v_hist, (1, 1), mode="edge")
    v_hist = 0.25 * v_pad[:-2] + 0.50 * v_pad[1:-1] + 0.25 * v_pad[2:]

    h_hist /= float(np.sum(h_hist)) + 1e-6
    s_hist /= float(np.sum(s_hist)) + 1e-6
    v_hist /= float(np.sum(v_hist)) + 1e-6

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    mid_y, mid_x = 48, 48
    q_tl = float(np.mean(gray[:mid_y, :mid_x]))
    q_tr = float(np.mean(gray[:mid_y, mid_x:]))
    q_bl = float(np.mean(gray[mid_y:, :mid_x]))
    q_br = float(np.mean(gray[mid_y:, mid_x:]))
    g_mean = float(np.mean(gray))
    g_std = float(np.std(gray))

    sobel_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(sobel_x * sobel_x + sobel_y * sobel_y)
    grad_mean = min(1.0, float(np.mean(grad_mag)))
    grad_std = min(1.0, float(np.std(grad_mag)))

    spatial = (
        np.array(
            [q_tl, q_tr, q_bl, q_br, g_mean, g_std, grad_mean, grad_std],
            dtype=np.float32,
        )
        * 0.35
    )

    vec = np.concatenate([h_hist, s_hist, v_hist, spatial], axis=0).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-8:
        return None
    return vec / norm


class PrototypeMemory:
    """
    Thread-safe local Deep Few-Shot prototype memory (v2.0.0) for instant
    Human-in-the-Loop Active Learning calibration without restarting or
    retraining ONNX weights (ADR-009).

    Supports BOTH:
      1. Deep semantic 768-D SigLIP2 embeddings (lighting/rotation/crop invariant,
         cosine threshold 0.86, < 0.05 ms in NumPy)
      2. Compact 48-D HSV/Sobel fallback descriptors (v1 backward compatible)
    """

    def __init__(
        self,
        storage_path: Path,
        *,
        min_similarity: float = DEFAULT_MIN_SIMILARITY,
        min_embedding_similarity: float = DEFAULT_MIN_EMBEDDING_SIMILARITY,
    ) -> None:
        self._path = storage_path
        self._min_similarity = float(min_similarity)
        self._min_embedding_similarity = float(min_embedding_similarity)
        self._lock = threading.Lock()
        self._entries: list[PrototypeEntry] = []
        self._matrix: np.ndarray | None = None
        self._emb_entries: list[PrototypeEntry] = []
        self._emb_matrix: np.ndarray | None = None
        self._mtime_ns: int = -1
        self._reload_locked(force=True)

    @property
    def storage_path(self) -> Path:
        return self._path

    @property
    def version_token(self) -> int:
        with self._lock:
            self._reload_locked(force=False)
            return self._mtime_ns

    def count(self, data_scope: DataScope = "all") -> int:
        with self._lock:
            self._reload_locked(force=False)
            if data_scope == "real_only":
                return sum(1 for e in self._entries if not e.is_demo)
            if data_scope == "demo_only":
                return sum(1 for e in self._entries if e.is_demo)
            return len(self._entries)

    def count_deep(self, data_scope: DataScope = "all") -> int:
        with self._lock:
            self._reload_locked(force=False)
            if data_scope == "real_only":
                return sum(1 for e in self._emb_entries if not e.is_demo)
            if data_scope == "demo_only":
                return sum(1 for e in self._emb_entries if e.is_demo)
            return len(self._emb_entries)

    def upsert_from_image(
        self,
        item_id: int,
        image_path: Path,
        category_id: WasteCategoryId,
        item_label_es: str,
        *,
        is_demo: bool = False,
        embedding_extractor: EmbeddingExtractor | None = None,
    ) -> bool:
        if not image_path.exists():
            logger.warning("Cannot extract prototype: crop image missing at %s", image_path)
            return False
        crop_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if crop_bgr is None:
            logger.warning("Cannot decode prototype crop image at %s", image_path)
            return False

        emb_768: np.ndarray | None = None
        if embedding_extractor is not None:
            try:
                emb_768 = embedding_extractor(crop_bgr)
            except Exception as exc:
                logger.warning("Deep embedding extraction failed for prototype item_id=%d: %s", item_id, exc)
                emb_768 = None

        return self.upsert_from_bgr(
            item_id=item_id,
            crop_bgr=crop_bgr,
            category_id=category_id,
            item_label_es=item_label_es,
            is_demo=is_demo,
            embedding_768=emb_768,
        )

    def upsert_from_bgr(
        self,
        item_id: int,
        crop_bgr: np.ndarray,
        category_id: WasteCategoryId,
        item_label_es: str,
        *,
        is_demo: bool = False,
        embedding_768: np.ndarray | list[float] | None = None,
    ) -> bool:
        vec = extract_visual_descriptor(crop_bgr)
        if vec is None:
            return False

        norm_emb = normalize_embedding(embedding_768)
        emb_list = (
            [round(float(x), 6) for x in norm_emb.tolist()]
            if norm_emb is not None
            else None
        )

        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        entry = PrototypeEntry(
            item_id=item_id,
            category_id=category_id,
            item_label_es=item_label_es,
            is_demo=is_demo,
            vector=[round(float(x), 6) for x in vec.tolist()],
            created_at=now_iso,
            embedding_768=emb_list,
        )

        with self._lock:
            self._reload_locked(force=False)
            self._entries = [e for e in self._entries if e.item_id != item_id]
            self._entries.append(entry)
            self._persist_locked()
            self._rebuild_matrices_locked()
        logger.info(
            "Saved live Active Learning prototype item_id=%d -> %s (deep_768d=%s, total=%d)",
            item_id,
            category_id,
            emb_list is not None,
            len(self._entries),
        )
        return True

    def remove_by_item_id(self, item_id: int) -> bool:
        with self._lock:
            self._reload_locked(force=False)
            before = len(self._entries)
            self._entries = [e for e in self._entries if e.item_id != item_id]
            if len(self._entries) == before:
                return False
            self._persist_locked()
            self._rebuild_matrices_locked()
            return True

    def purge(self, *, demo_only: bool = True) -> int:
        with self._lock:
            self._reload_locked(force=False)
            before = len(self._entries)
            if demo_only:
                self._entries = [e for e in self._entries if not e.is_demo]
            else:
                self._entries = []
            removed = before - len(self._entries)
            if removed > 0 or (not demo_only and self._path.exists()):
                self._persist_locked()
                self._rebuild_matrices_locked()
            return removed

    def match_embedding(
        self,
        embedding_768: np.ndarray | list[float],
        *,
        min_similarity: float | None = None,
    ) -> PrototypeMatch | None:
        norm_emb = normalize_embedding(embedding_768)
        if norm_emb is None:
            return None

        with self._lock:
            self._reload_locked(force=False)
            if not self._emb_entries or self._emb_matrix is None:
                return None
            entries_snapshot = list(self._emb_entries)
            matrix_snapshot = self._emb_matrix

        sims = matrix_snapshot @ norm_emb
        best_idx = int(np.argmax(sims))
        best_sim = float(sims[best_idx])
        threshold = (
            self._min_embedding_similarity
            if min_similarity is None
            else float(min_similarity)
        )
        if best_sim < threshold:
            return None

        matched = entries_snapshot[best_idx]
        return PrototypeMatch(
            item_id=matched.item_id,
            category_id=matched.category_id,
            item_label_es=matched.item_label_es,
            similarity=round(min(1.0, max(0.0, best_sim)), 4),
            is_demo=matched.is_demo,
            match_mode="deep_768d",
        )

    def match(
        self,
        crop_bgr: np.ndarray,
        *,
        min_similarity: float | None = None,
    ) -> PrototypeMatch | None:
        with self._lock:
            self._reload_locked(force=False)
            if not self._entries or self._matrix is None:
                return None
            entries_snapshot = list(self._entries)
            matrix_snapshot = self._matrix

        vec = extract_visual_descriptor(crop_bgr)
        if vec is None:
            return None

        sims = matrix_snapshot @ vec
        best_idx = int(np.argmax(sims))
        best_sim = float(sims[best_idx])
        threshold = (
            self._min_similarity if min_similarity is None else float(min_similarity)
        )
        if best_sim < threshold:
            return None

        matched = entries_snapshot[best_idx]
        return PrototypeMatch(
            item_id=matched.item_id,
            category_id=matched.category_id,
            item_label_es=matched.item_label_es,
            similarity=round(min(1.0, max(0.0, best_sim)), 4),
            is_demo=matched.is_demo,
            match_mode="hsv_48d",
        )

    def _reload_locked(self, *, force: bool) -> None:
        if not self._path.exists():
            if self._mtime_ns != 0 or force:
                self._entries = []
                self._matrix = None
                self._emb_entries = []
                self._emb_matrix = None
                self._mtime_ns = 0
            return

        try:
            stat = self._path.stat()
            current_mtime = stat.st_mtime_ns
        except OSError:
            return

        if not force and current_mtime == self._mtime_ns:
            return

        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            items = raw.get("prototypes", []) if isinstance(raw, dict) else []
            loaded: list[PrototypeEntry] = []
            for row in items:
                vec = row.get("vector")
                if not isinstance(vec, list) or len(vec) != DESCRIPTOR_DIM:
                    continue
                raw_emb = row.get("embedding_768")
                emb_list: list[float] | None = None
                if isinstance(raw_emb, list) and len(raw_emb) == EMBEDDING_DIM:
                    emb_list = [float(v) for v in raw_emb]
                loaded.append(
                    PrototypeEntry(
                        item_id=int(row["item_id"]),
                        category_id=row["category_id"],
                        item_label_es=str(row.get("item_label_es", row["category_id"])),
                        is_demo=bool(row.get("is_demo", False)),
                        vector=[float(v) for v in vec],
                        created_at=str(row.get("created_at", "")),
                        embedding_768=emb_list,
                    )
                )
            self._entries = loaded
            self._rebuild_matrices_locked()
            self._mtime_ns = current_mtime
        except Exception as exc:
            logger.warning("Could not parse Active Learning prototypes %s: %s", self._path, exc)

    def _rebuild_matrices_locked(self) -> None:
        if not self._entries:
            self._matrix = None
            self._emb_entries = []
            self._emb_matrix = None
            return

        mat = np.array([e.vector for e in self._entries], dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms > 1e-8, norms, 1.0)
        self._matrix = mat / norms

        emb_entries = [e for e in self._entries if e.embedding_768 is not None]
        self._emb_entries = emb_entries
        if not emb_entries:
            self._emb_matrix = None
            return
        emat = np.array([e.embedding_768 for e in emb_entries], dtype=np.float32)
        enorms = np.linalg.norm(emat, axis=1, keepdims=True)
        enorms = np.where(enorms > 1e-8, enorms, 1.0)
        self._emb_matrix = emat / enorms

    def _persist_locked(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "2.0.0",
            "descriptor_dim": DESCRIPTOR_DIM,
            "embedding_dim": EMBEDDING_DIM,
            "prototypes": [
                {
                    "item_id": e.item_id,
                    "category_id": e.category_id,
                    "item_label_es": e.item_label_es,
                    "is_demo": e.is_demo,
                    "vector": e.vector,
                    "embedding_768": e.embedding_768,
                    "created_at": e.created_at,
                }
                for e in self._entries
            ],
        }
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp_path, self._path)
        try:
            self._mtime_ns = self._path.stat().st_mtime_ns
        except OSError:
            self._mtime_ns = 0


def count_stored_prototypes(
    storage_path: Path, *, data_scope: DataScope = "all"
) -> int:
    """Fast read-only counter of active live prototypes for analytics & PDF reporting."""
    if not storage_path.exists():
        return 0
    try:
        raw = json.loads(storage_path.read_text(encoding="utf-8"))
        items = raw.get("prototypes", []) if isinstance(raw, dict) else []
        if data_scope == "real_only":
            return sum(1 for row in items if not bool(row.get("is_demo", False)))
        if data_scope == "demo_only":
            return sum(1 for row in items if bool(row.get("is_demo", False)))
        return len(items)
    except Exception:
        return 0
