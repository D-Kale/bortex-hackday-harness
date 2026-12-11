"""Motor de detección de residuos con YOLO-World acelerado en GPU (CUDA)."""

from __future__ import annotations

import base64
import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image

from app.config.settings import (
    BASE_DIR,
    CLIP_CACHE_TTL_SECONDS,
    CLIP_MAX_CROPS,
    MODELS_DIR,
    YOLO_CONFIDENCE,
    YOLO_IMG_SIZE,
    YOLO_IOU,
    YOLO_MODEL_NAME,
)
from app.config.waste_catalog import (
    BINS,
    MATERIAL_PROTOTYPES,
    MATERIAL_REFINEMENT_TRIGGERS,
    PROMPT_BY_NAME,
    PromptMapping,
    YOLO_WORLD_CLASSES,
    resolve_detection,
)


@dataclass
class DetectionBox:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    raw_label: str
    mapping: PromptMapping

    def to_dict(self) -> dict[str, Any]:
        bin_spec = BINS[self.mapping.category]
        return {
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
            "x2": round(self.x2, 4),
            "y2": round(self.y2, 4),
            "confidence": round(self.confidence, 3),
            "raw_label": self.raw_label,
            "label": self.mapping.label_es,
            "category": self.mapping.category,
            "bin_name": bin_spec.name,
            "bin_short": bin_spec.short_name,
            "color": bin_spec.color,
            "shape_3d": self.mapping.shape_3d,
            "tip": bin_spec.tip,
        }


def _hex_to_bgr(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)


def _box_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(1e-6, area_a + area_b - inter)


class WasteDetector:
    """Encapsula carga en GPU, inferencia YOLO-World y renderizado de capturas anotadas."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Any = None
        self._clip_model: Any = None
        self._clip_preprocess: Any = None
        self._clip_prototypes: dict[str, tuple[list[str], Any]] = {}
        self._clip_cache: dict[str, list[tuple[float, str, tuple[float, float, float, float], str, float]]] = {}
        self.device: str = "cpu"
        self.device_name: str = "CPU"
        self.cuda_enabled: bool = False
        self.model_name: str = YOLO_MODEL_NAME
        self.engine_mode: str = "uninitialized"
        self.last_inference_ms: float = 0.0

    def clear_device_cache(self, device_id: str) -> None:
        self._clip_cache.pop(device_id, None)

    def _load_clip_refiner(self) -> None:
        """Carga CLIP ViT-B/32 (ya cacheado en weights/clip) para distinguir plástico vs vidrio/cerámica/papel."""
        try:
            import clip
            import torch

            clip_dir = BASE_DIR / "weights" / "clip"
            clip_dir.mkdir(parents=True, exist_ok=True)
            clip_model, preprocess = clip.load(
                "ViT-B/32",
                device=self.device,
                download_root=str(clip_dir),
            )
            clip_model.eval()

            prototypes: dict[str, tuple[list[str], Any]] = {}
            with torch.no_grad():
                for group_name, classes_dict in MATERIAL_PROTOTYPES.items():
                    class_keys: list[str] = []
                    class_vecs = []
                    for prompt_key, templates in classes_dict.items():
                        tokens = clip.tokenize(templates).to(self.device)
                        emb = clip_model.encode_text(tokens)
                        emb = emb / emb.norm(dim=-1, keepdim=True)
                        mean_emb = emb.mean(dim=0)
                        mean_emb = mean_emb / mean_emb.norm()
                        class_keys.append(prompt_key)
                        class_vecs.append(mean_emb)
                    prototypes[group_name] = (class_keys, torch.stack(class_vecs, dim=0))

            self._clip_model = clip_model
            self._clip_preprocess = preprocess
            self._clip_prototypes = prototypes
            self.engine_mode = f"{self.engine_mode} + CLIP Material"
            print("[REBORN][Vision] Refinador de materiales CLIP ViT-B/32 activo en", self.device)
        except Exception as exc:
            print(f"[REBORN][Vision] Refinador CLIP no disponible ({exc}); operando solo con YOLO.")
            self._clip_model = None
            self._clip_preprocess = None
            self._clip_prototypes = {}

    def _refine_materials(
        self,
        frame_bgr: np.ndarray,
        detections: list[DetectionBox],
        *,
        device_id: str | None = None,
        bypass_cache: bool = False,
    ) -> None:
        """Refina el material (plástico vs vidrio/cerámica/papel) con CLIP + caché temporal por dispositivo."""
        if self._clip_model is None or not detections:
            return

        import torch

        now = time.monotonic()
        h, w = frame_bgr.shape[:2]
        cached_entries = (
            [e for e in self._clip_cache.get(device_id, []) if now - e[0] <= CLIP_CACHE_TTL_SECONDS]
            if (device_id and not bypass_cache)
            else []
        )

        candidates: list[tuple[DetectionBox, str, Any]] = []
        new_cache_entries: list[tuple[float, str, tuple[float, float, float, float], str, float]] = []

        # Limita el refinamiento a las detecciones principales (CLIP_MAX_CROPS) para soportar 6 teléfonos fluidos
        for det in detections[:CLIP_MAX_CROPS]:
            group = MATERIAL_REFINEMENT_TRIGGERS.get(det.raw_label.strip().lower())
            if not group or group not in self._clip_prototypes:
                continue

            cur_box = (det.x1, det.y1, det.x2, det.y2)

            # Reutiliza el resultado CLIP reciente si el mismo objeto sigue en la misma zona de ese teléfono
            matched_cache = None
            for ts, c_group, c_box, c_key, c_prob in cached_entries:
                if c_group == group and _box_iou(cur_box, c_box) >= 0.55:
                    matched_cache = (ts, c_group, cur_box, c_key, c_prob)
                    break

            if matched_cache is not None:
                _, _, _, best_key, best_prob = matched_cache
                refined = PROMPT_BY_NAME.get(best_key)
                if refined is not None and best_prob >= 0.38:
                    det.mapping = refined
                    det.raw_label = refined.prompt
                    det.confidence = float(min(0.99, max(det.confidence, 0.55 * det.confidence + 0.45 * best_prob)))
                new_cache_entries.append(matched_cache)
                continue

            bw = det.x2 - det.x1
            bh = det.y2 - det.y1
            pad_x = bw * 0.12
            pad_y = bh * 0.12
            x1 = max(0, int((det.x1 - pad_x) * w))
            y1 = max(0, int((det.y1 - pad_y) * h))
            x2 = min(w, int((det.x2 + pad_x) * w))
            y2 = min(h, int((det.y2 + pad_y) * h))
            if x2 - x1 < 16 or y2 - y1 < 16:
                continue

            crop_rgb = cv2.cvtColor(frame_bgr[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
            tensor = self._clip_preprocess(Image.fromarray(crop_rgb))
            candidates.append((det, group, tensor))

        if candidates:
            batch = torch.stack([item[2] for item in candidates], dim=0).to(self.device)
            with torch.inference_mode():
                img_feats = self._clip_model.encode_image(batch)
                img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True)

                for idx, (det, group, _) in enumerate(candidates):
                    class_keys, proto_matrix = self._clip_prototypes[group]
                    logits = 100.0 * (img_feats[idx : idx + 1] @ proto_matrix.T)
                    probs = logits.softmax(dim=-1)[0].detach().cpu().numpy()
                    best_idx = int(np.argmax(probs))
                    best_key = class_keys[best_idx]
                    best_prob = float(probs[best_idx])

                    refined = PROMPT_BY_NAME.get(best_key)
                    if refined is not None and best_prob >= 0.38:
                        det.mapping = refined
                        det.raw_label = refined.prompt
                        det.confidence = float(min(0.99, max(det.confidence, 0.55 * det.confidence + 0.45 * best_prob)))

                    new_cache_entries.append((now, group, (det.x1, det.y1, det.x2, det.y2), best_key, best_prob))

        if device_id:
            if new_cache_entries:
                self._clip_cache[device_id] = new_cache_entries
            else:
                self._clip_cache.pop(device_id, None)

    def load(self) -> dict[str, Any]:
        """Carga el modelo en GPU (CUDA) si está disponible, con warmup inicial."""
        import torch
        from ultralytics import YOLO, YOLOWorld

        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self.cuda_enabled = bool(torch.cuda.is_available())
        if self.cuda_enabled:
            self.device = "cuda:0"
            self.device_name = torch.cuda.get_device_name(0)
        else:
            self.device = "cpu"
            self.device_name = "CPU"

        model_path = MODELS_DIR / self.model_name

        # Intenta cargar YOLO-World (open-vocabulary para residuos reales)
        loaded_world = False
        if "world" in self.model_name.lower():
            try:
                model = YOLOWorld(str(model_path))
                model.set_classes(YOLO_WORLD_CLASSES)
                model.to(self.device)
                self._model = model
                self.engine_mode = "YOLO-World (Open-Vocabulary)"
                loaded_world = True
            except Exception as exc:
                print(f"[REBORN][Vision] No se pudo iniciar YOLO-World ({exc}); usando respaldo yolov8s.pt")

        if not loaded_world:
            fallback_name = "yolov8s.pt" if "world" in self.model_name.lower() else self.model_name
            fallback_path = MODELS_DIR / fallback_name
            model = YOLO(str(fallback_path))
            model.to(self.device)
            self._model = model
            self.model_name = fallback_name
            self.engine_mode = "YOLOv8 Estándar (COCO)"

        self._load_clip_refiner()

        # Warmup en GPU para que el primer frame móvil responda rápido
        dummy = np.zeros((320, 320, 3), dtype=np.uint8)
        with self._lock:
            self._model.predict(
                dummy,
                device=self.device,
                imgsz=YOLO_IMG_SIZE,
                conf=YOLO_CONFIDENCE,
                agnostic_nms=True,
                verbose=False,
            )
            if self._clip_model is not None:
                dummy_tensor = self._clip_preprocess(Image.fromarray(dummy)).unsqueeze(0).to(self.device)
                with torch.no_grad():
                    self._clip_model.encode_image(dummy_tensor)

        return self.info()

    def info(self) -> dict[str, Any]:
        return {
            "status": "ready" if self._model is not None else "loading",
            "model": self.model_name,
            "engine": self.engine_mode,
            "device": self.device_name,
            "cuda": self.cuda_enabled,
            "last_inference_ms": round(self.last_inference_ms, 1),
        }

    def detect(
        self,
        frame_bgr: np.ndarray,
        *,
        device_id: str | None = None,
        bypass_cache: bool = False,
    ) -> tuple[list[DetectionBox], float]:
        """Ejecuta inferencia YOLO + refinamiento CLIP sobre un frame BGR y devuelve detecciones normalizadas."""
        if self._model is None:
            return [], 0.0

        h, w = frame_bgr.shape[:2]
        t0 = time.perf_counter()
        with self._lock:
            results = self._model.predict(
                frame_bgr,
                device=self.device,
                imgsz=YOLO_IMG_SIZE,
                conf=YOLO_CONFIDENCE,
                iou=YOLO_IOU,
                agnostic_nms=True,
                verbose=False,
            )

            detections: list[DetectionBox] = []
            if results:
                result = results[0]
                names = result.names or {}
                if result.boxes is not None and len(result.boxes) > 0:
                    xyxy = result.boxes.xyxy.detach().cpu().numpy()
                    confs = result.boxes.conf.detach().cpu().numpy()
                    clss = result.boxes.cls.detach().cpu().numpy().astype(int)

                    for box, conf, cls_idx in zip(xyxy, confs, clss):
                        raw_label = str(names.get(int(cls_idx), ""))
                        mapping = resolve_detection(raw_label)
                        if mapping is None:
                            continue

                        x1 = float(np.clip(box[0] / max(w, 1), 0.0, 1.0))
                        y1 = float(np.clip(box[1] / max(h, 1), 0.0, 1.0))
                        x2 = float(np.clip(box[2] / max(w, 1), 0.0, 1.0))
                        y2 = float(np.clip(box[3] / max(h, 1), 0.0, 1.0))

                        # Evita cajas diminutas de ruido
                        if (x2 - x1) * (y2 - y1) < 0.008:
                            continue

                        detections.append(
                            DetectionBox(
                                x1=x1,
                                y1=y1,
                                x2=x2,
                                y2=y2,
                                confidence=float(conf),
                                raw_label=raw_label,
                                mapping=mapping,
                            )
                        )

            detections.sort(key=lambda d: d.confidence, reverse=True)
            self._refine_materials(
                frame_bgr,
                detections,
                device_id=device_id,
                bypass_cache=bypass_cache,
            )
            detections.sort(key=lambda d: d.confidence, reverse=True)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.last_inference_ms = elapsed_ms
        return detections, elapsed_ms

    @staticmethod
    def render_annotated_capture(frame_bgr: np.ndarray, top_box: DetectionBox) -> str:
        """Dibuja un marco HUD profesional sobre la captura real y la codifica en base64."""
        canvas = frame_bgr.copy()
        h, w = canvas.shape[:2]

        # Normaliza resolución para transmisión liviana al dashboard
        max_w = 520
        if w > max_w:
            scale = max_w / w
            canvas = cv2.resize(canvas, (max_w, int(h * scale)), interpolation=cv2.INTER_AREA)
            h, w = canvas.shape[:2]

        bin_spec = BINS[top_box.mapping.category]
        bgr = _hex_to_bgr(bin_spec.color)

        x1 = int(top_box.x1 * w)
        y1 = int(top_box.y1 * h)
        x2 = int(top_box.x2 * w)
        y2 = int(top_box.y2 * h)

        # Sombreado suave dentro de la caja
        overlay = canvas.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), bgr, -1)
        cv2.addWeighted(overlay, 0.14, canvas, 0.86, 0, canvas)

        # Marco fino + esquinas robóticas
        cv2.rectangle(canvas, (x1, y1), (x2, y2), bgr, 2)
        corner = max(12, min(26, (x2 - x1) // 4, (y2 - y1) // 4))
        t = 4
        # Arriba-izquierda
        cv2.line(canvas, (x1, y1), (x1 + corner, y1), bgr, t)
        cv2.line(canvas, (x1, y1), (x1, y1 + corner), bgr, t)
        # Arriba-derecha
        cv2.line(canvas, (x2, y1), (x2 - corner, y1), bgr, t)
        cv2.line(canvas, (x2, y1), (x2, y1 + corner), bgr, t)
        # Abajo-izquierda
        cv2.line(canvas, (x1, y2), (x1 + corner, y2), bgr, t)
        cv2.line(canvas, (x1, y2), (x1, y2 - corner), bgr, t)
        # Abajo-derecha
        cv2.line(canvas, (x2, y2), (x2 - corner, y2), bgr, t)
        cv2.line(canvas, (x2, y2), (x2, y2 - corner), bgr, t)

        # Etiqueta superior
        pct = int(round(top_box.confidence * 100))
        tag = f"{bin_spec.short_name} | {top_box.mapping.prompt.upper()} {pct}%"
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(tag, font, 0.5, 1)
        ty = max(th + 10, y1 - 6)
        cv2.rectangle(canvas, (x1, ty - th - 8), (min(w - 2, x1 + tw + 14), ty + 4), bgr, -1)
        cv2.putText(canvas, tag, (x1 + 7, ty - 2), font, 0.5, (15, 23, 42), 2, cv2.LINE_AA)

        ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 84])
        if not ok:
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    @staticmethod
    def render_simulation_card(mapping: PromptMapping, confidence: float) -> str:
        """Genera una tarjeta visual tipo escáner para pruebas/respaldo con teclas 1-4."""
        w, h = 480, 300
        canvas = np.full((h, w, 3), (29, 49, 18), dtype=np.uint8)  # Bosque Profundo (BGR)
        bin_spec = BINS[mapping.category]
        bgr = _hex_to_bgr(bin_spec.color)

        # Cuadrícula técnica sutil
        for x in range(0, w, 32):
            cv2.line(canvas, (x, 0), (x, h), (43, 71, 27), 1)
        for y in range(0, h, 32):
            cv2.line(canvas, (0, y), (w, y), (43, 71, 27), 1)

        # Marco de escaneo simulado
        x1, y1, x2, y2 = 95, 58, 385, 242
        overlay = canvas.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), bgr, -1)
        cv2.addWeighted(overlay, 0.16, canvas, 0.84, 0, canvas)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), bgr, 2)

        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(canvas, "REBORN VISION // MODO SIMULADO", (22, 32), font, 0.52, (211, 244, 234), 1, cv2.LINE_AA)
        cv2.putText(canvas, bin_spec.short_name, (125, 138), font, 0.88, bgr, 2, cv2.LINE_AA)
        cv2.putText(canvas, mapping.prompt.upper(), (125, 174), font, 0.62, (235, 240, 248), 1, cv2.LINE_AA)
        cv2.putText(
            canvas,
            f"CONFIANZA: {int(round(confidence * 100))}%",
            (125, 212),
            font,
            0.56,
            (200, 215, 230),
            1,
            cv2.LINE_AA,
        )

        ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
