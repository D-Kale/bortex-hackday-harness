from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from app.schemas.vision import NormalizedBBox

MIN_CROP_PIXELS = 5
MAX_PADDING_RATIO = 0.05


def save_bbox_crop(
    frame_bgr: np.ndarray,
    bbox: NormalizedBBox,
    output_dir: Path,
    *,
    padding_ratio: float = MAX_PADDING_RATIO,
    jpeg_quality: int = 90,
) -> tuple[str, tuple[int, int]]:
    """
    Crop strictly the detected waste bounding box (+ capped 5% padding) and save
    it to `output_dir` for Active Learning. Never persists the full camera frame
    to minimize accidental capture of faces or PII (Rule 12).
    """
    if frame_bgr is None or frame_bgr.ndim != 3 or frame_bgr.shape[2] < 3:
        raise ValueError("Invalid BGR frame provided for cropping")

    frame_h, frame_w = frame_bgr.shape[:2]
    clamped_pad = min(max(0.0, padding_ratio), MAX_PADDING_RATIO)

    raw_x1 = int(round(bbox.x1 * frame_w))
    raw_y1 = int(round(bbox.y1 * frame_h))
    raw_x2 = int(round(bbox.x2 * frame_w))
    raw_y2 = int(round(bbox.y2 * frame_h))

    box_w = raw_x2 - raw_x1
    box_h = raw_y2 - raw_y1
    if box_w < MIN_CROP_PIXELS or box_h < MIN_CROP_PIXELS:
        raise ValueError(
            f"Bounding box too small to crop safely: {box_w}x{box_h}px"
        )

    pad_x = int(round(box_w * clamped_pad))
    pad_y = int(round(box_h * clamped_pad))

    x1 = max(0, raw_x1 - pad_x)
    y1 = max(0, raw_y1 - pad_y)
    x2 = min(frame_w, raw_x2 + pad_x)
    y2 = min(frame_h, raw_y2 + pad_y)

    crop = frame_bgr[y1:y2, x1:x2]
    crop_h, crop_w = crop.shape[:2]
    if crop_w < MIN_CROP_PIXELS or crop_h < MIN_CROP_PIXELS:
        raise ValueError("Resulting crop is degenerate after clamping")

    output_dir.mkdir(parents=True, exist_ok=True)
    date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
    filename = f"crop_{date_prefix}_{uuid4().hex[:8]}.jpg"
    dest_path = output_dir / filename

    ok, encoded = cv2.imencode(
        ".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
    )
    if not ok:
        raise RuntimeError("Failed to encode Active Learning crop as JPEG")

    dest_path.write_bytes(encoded.tobytes())
    return filename, (crop_w, crop_h)
