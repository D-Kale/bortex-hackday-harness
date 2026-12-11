from __future__ import annotations

import logging
import math
from pathlib import Path

import cv2
import numpy as np

from app.schemas.vision import NormalizedBBox

logger = logging.getLogger(__name__)

RoiBox = tuple[float, float, float, float]
DEFAULT_ROI_BOX: RoiBox = (0.16, 0.12, 0.84, 0.88)


def clamp_roi_box(roi_box: RoiBox) -> RoiBox:
    x1, y1, x2, y2 = roi_box
    x1 = min(max(float(x1), 0.0), 0.90)
    y1 = min(max(float(y1), 0.0), 0.90)
    x2 = min(max(float(x2), x1 + 0.10), 1.0)
    y2 = min(max(float(y2), y1 + 0.10), 1.0)
    return (x1, y1, x2, y2)


def crop_frame_to_roi(
    frame_bgr: np.ndarray, roi_box: RoiBox
) -> tuple[np.ndarray, RoiBox]:
    """
    Slice the active conveyor/inspection scan zone (ROI) in RAM without
    mutating the source frame. Returns (cropped_bgr, effective_normalized_roi).
    """
    frame_h, frame_w = frame_bgr.shape[:2]
    x1_n, y1_n, x2_n, y2_n = clamp_roi_box(roi_box)

    px1 = max(0, min(frame_w - 2, int(round(x1_n * frame_w))))
    py1 = max(0, min(frame_h - 2, int(round(y1_n * frame_h))))
    px2 = max(px1 + 2, min(frame_w, int(round(x2_n * frame_w))))
    py2 = max(py1 + 2, min(frame_h, int(round(y2_n * frame_h))))

    effective: RoiBox = (
        px1 / float(frame_w),
        py1 / float(frame_h),
        px2 / float(frame_w),
        py2 / float(frame_h),
    )
    return frame_bgr[py1:py2, px1:px2], effective


def map_roi_bbox_to_frame(
    roi_bbox: NormalizedBBox, roi_box: RoiBox
) -> NormalizedBBox:
    """Project a bounding box normalized to the ROI back into full-frame coords."""
    rx1, ry1, rx2, ry2 = roi_box
    rw = max(1e-6, rx2 - rx1)
    rh = max(1e-6, ry2 - ry1)

    fx1 = min(max(rx1 + roi_bbox.x1 * rw, 0.0), 1.0)
    fy1 = min(max(ry1 + roi_bbox.y1 * rh, 0.0), 1.0)
    fx2 = min(max(rx1 + roi_bbox.x2 * rw, 0.0), 1.0)
    fy2 = min(max(ry1 + roi_bbox.y2 * rh, 0.0), 1.0)

    if fx2 <= fx1:
        fx2 = min(1.0, fx1 + 1e-4)
    if fy2 <= fy1:
        fy2 = min(1.0, fy1 + 1e-4)
    return NormalizedBBox(x1=fx1, y1=fy1, x2=fx2, y2=fy2)


def is_bottom_torso_slab(
    roi_bbox: NormalizedBBox,
    *,
    width_threshold: float = 0.80,
    bottom_edge_threshold: float = 0.94,
    min_height_ratio: float = 0.35,
) -> bool:
    """
    Detect wide torso/shirt/desk slabs anchored to the bottom border of the
    scan zone so a user sitting behind the webcam does not trigger false waste
    detections alongside the handheld item.
    """
    return (
        roi_bbox.y2 >= bottom_edge_threshold
        and roi_bbox.width >= width_threshold
        and roi_bbox.height >= min_height_ratio
    )


def score_primary_candidate(
    frame_bbox: NormalizedBBox,
    confidence: float,
    roi_box: RoiBox = (0.0, 0.0, 1.0, 1.0),
) -> float:
    """
    Rank candidates in Single-Object Conveyor Focus mode:
      - 45%: proximity of object center to active Scan Zone center
      - 35%: detector confidence
      - 20%: discrete foreground object size preference (penalizes giant background slabs)
    """
    rx1, ry1, rx2, ry2 = roi_box
    rw = max(1e-6, rx2 - rx1)
    rh = max(1e-6, ry2 - ry1)
    roi_cx = (rx1 + rx2) / 2.0
    roi_cy = (ry1 + ry2) / 2.0

    bx, by = frame_bbox.center
    norm_dx = (bx - roi_cx) / (rw / 2.0)
    norm_dy = (by - roi_cy) / (rh / 2.0)
    radial_dist = min(1.5, math.hypot(norm_dx, norm_dy))
    center_score = max(0.0, 1.0 - radial_dist / 1.4142)

    conf_score = min(max(float(confidence), 0.0), 1.0)

    rel_area = frame_bbox.area / max(1e-6, rw * rh)
    if 0.04 <= rel_area <= 0.45:
        size_score = 1.0
    elif rel_area < 0.04:
        size_score = max(0.25, rel_area / 0.04)
    else:
        size_score = max(0.10, 1.0 - (rel_area - 0.45) / 0.50)

    return 0.45 * center_score + 0.35 * conf_score + 0.20 * size_score


def overlaps_any_face(
    bbox: NormalizedBBox,
    face_boxes: list[NormalizedBBox],
    *,
    min_overlap_of_face: float = 0.30,
    min_overlap_of_box: float = 0.25,
) -> bool:
    """Return True if candidate box meaningfully overlaps a detected human face."""
    if not face_boxes:
        return False
    box_area = max(1e-6, bbox.area)
    for face in face_boxes:
        ix1 = max(bbox.x1, face.x1)
        iy1 = max(bbox.y1, face.y1)
        ix2 = min(bbox.x2, face.x2)
        iy2 = min(bbox.y2, face.y2)
        iw = max(0.0, ix2 - ix1)
        ih = max(0.0, iy2 - iy1)
        inter = iw * ih
        if inter <= 0.0:
            continue
        face_area = max(1e-6, face.area)
        if (inter / face_area) >= min_overlap_of_face or (
            inter / box_area
        ) >= min_overlap_of_box:
            return True
    return False


def smooth_bbox_ema(
    prev_bbox: NormalizedBBox,
    new_bbox: NormalizedBBox,
    alpha: float = 0.45,
) -> NormalizedBBox:
    """
    Exponential Moving Average smoothing for normalized bounding boxes to
    eliminate visual jitter on live webcam feeds while staying responsive.
    """
    a = min(max(float(alpha), 0.05), 1.0)
    inv = 1.0 - a
    x1 = min(max(inv * prev_bbox.x1 + a * new_bbox.x1, 0.0), 1.0)
    y1 = min(max(inv * prev_bbox.y1 + a * new_bbox.y1, 0.0), 1.0)
    x2 = min(max(inv * prev_bbox.x2 + a * new_bbox.x2, 0.0), 1.0)
    y2 = min(max(inv * prev_bbox.y2 + a * new_bbox.y2, 0.0), 1.0)
    if x2 <= x1:
        x2 = min(1.0, x1 + 1e-4)
    if y2 <= y1:
        y2 = min(1.0, y1 + 1e-4)
    return NormalizedBBox(x1=x1, y1=y1, x2=x2, y2=y2)


def _box_iou_and_center_dist(
    a: NormalizedBBox, b: NormalizedBBox
) -> tuple[float, float]:
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = a.area + b.area - inter
    iou = (inter / union) if union > 0.0 else 0.0
    ax, ay = a.center
    bx, by = b.center
    dist = math.hypot(ax - bx, ay - by)
    return iou, dist


def is_box_in_processed_zones(
    bbox: NormalizedBBox,
    zones: list[NormalizedBBox],
    *,
    iou_threshold: float = 0.35,
    center_dist_threshold: float = 0.16,
) -> bool:
    """Return True if bbox matches any recently processed stationary zone."""
    for zone in zones:
        iou, dist = _box_iou_and_center_dist(bbox, zone)
        if iou >= iou_threshold or dist <= center_dist_threshold:
            return True
    return False


def is_skin_dominated_box(
    frame_bgr: np.ndarray,
    bbox: NormalizedBBox,
    *,
    max_skin_ratio: float = 0.62,
) -> bool:
    """
    Ultra-fast (< 0.5 ms CPU) hybrid YCrCb + RGB skin-ratio estimator on the
    inner 80% core of a candidate box to reject empty human hands/forearms
    crossing the scan zone without affecting handheld objects.
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return False
    frame_h, frame_w = frame_bgr.shape[:2]
    if frame_h < 16 or frame_w < 16:
        return False

    px1 = max(0, min(frame_w - 2, int(round(bbox.x1 * frame_w))))
    py1 = max(0, min(frame_h - 2, int(round(bbox.y1 * frame_h))))
    px2 = max(px1 + 2, min(frame_w, int(round(bbox.x2 * frame_w))))
    py2 = max(py1 + 2, min(frame_h, int(round(bbox.y2 * frame_h))))

    cw = px2 - px1
    ch = py2 - py1
    if cw < 8 or ch < 8:
        return False

    # Focus on inner 80% so fingertips gripping an item's border do not dominate
    mx = int(round(cw * 0.10))
    my = int(round(ch * 0.10))
    ix1, iy1 = px1 + mx, py1 + my
    ix2, iy2 = max(ix1 + 4, px2 - mx), max(iy1 + 4, py2 - my)

    crop = frame_bgr[iy1:iy2, ix1:ix2]
    if crop.size == 0:
        return False

    small = cv2.resize(crop, (64, 64), interpolation=cv2.INTER_AREA)
    ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
    y_ch = ycrcb[:, :, 0]
    cr_ch = ycrcb[:, :, 1]
    cb_ch = ycrcb[:, :, 2]

    b_ch = small[:, :, 0].astype(np.int16)
    g_ch = small[:, :, 1].astype(np.int16)
    r_ch = small[:, :, 2].astype(np.int16)

    skin_mask = (
        (y_ch > 60)
        & (cr_ch >= 133)
        & (cr_ch <= 173)
        & (cb_ch >= 77)
        & (cb_ch <= 127)
        & (r_ch > 95)
        & (g_ch > 40)
        & (b_ch > 20)
        & (r_ch > g_ch)
        & (r_ch > b_ch)
        & ((r_ch - g_ch) > 15)
    )
    skin_ratio = float(np.mean(skin_mask))
    return skin_ratio >= max_skin_ratio


class OfflineFaceGuard:
    """
    Ultra-lightweight (~2-3 ms on CPU at 160x120) 100% offline face detector
    using OpenCV's bundled Haar cascade to prevent human faces from ever being
    misclassified as waste or captured in Active Learning crops (Rule 12).
    """

    def __init__(self) -> None:
        self._cascade: cv2.CascadeClassifier | None = None
        try:
            cascade_dir = getattr(cv2.data, "haarcascades", "")
            cascade_path = Path(cascade_dir) / "haarcascade_frontalface_default.xml"
            if cascade_path.exists():
                clf = cv2.CascadeClassifier(str(cascade_path))
                if not clf.empty():
                    self._cascade = clf
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("OfflineFaceGuard unavailable: %s", exc)
            self._cascade = None

    @property
    def available(self) -> bool:
        return self._cascade is not None

    def detect_faces(self, frame_bgr: np.ndarray) -> list[NormalizedBBox]:
        if self._cascade is None or frame_bgr is None or frame_bgr.size == 0:
            return []
        h, w = frame_bgr.shape[:2]
        if h < 24 or w < 24:
            return []

        small_w = 160
        small_h = max(24, int(round(h * (small_w / float(w)))))
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (small_w, small_h), interpolation=cv2.INTER_AREA)

        raw_faces = self._cascade.detectMultiScale(
            small,
            scaleFactor=1.15,
            minNeighbors=4,
            minSize=(18, 18),
        )
        if raw_faces is None or len(raw_faces) == 0:
            return []

        results: list[NormalizedBBox] = []
        for fx, fy, fw, fh in raw_faces:
            # Slightly expand box around chin/forehead for safer exclusion
            pad_x = fw * 0.12
            pad_y = fh * 0.16
            x1 = min(max((fx - pad_x) / float(small_w), 0.0), 1.0)
            y1 = min(max((fy - pad_y) / float(small_h), 0.0), 1.0)
            x2 = min(max((fx + fw + pad_x) / float(small_w), 0.0), 1.0)
            y2 = min(max((fy + fh + pad_y) / float(small_h), 0.0), 1.0)
            if x2 > x1 and y2 > y1:
                results.append(NormalizedBBox(x1=x1, y1=y1, x2=x2, y2=y2))
        return results
