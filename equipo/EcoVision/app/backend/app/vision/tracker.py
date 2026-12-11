from __future__ import annotations

import math
import time
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field

from app.schemas.rules import ScanMode, WasteCategoryId, WasteRulesConfig
from app.schemas.vision import (
    DetectionState,
    NormalizedBBox,
    RawDetection,
    TrackedDetection,
)
from app.vision.roi_and_filters import is_box_in_processed_zones, smooth_bbox_ema


def compute_iou(a: NormalizedBBox, b: NormalizedBBox) -> float:
    """Compute Intersection-over-Union between two normalized bounding boxes."""
    inter_x1 = max(a.x1, b.x1)
    inter_y1 = max(a.y1, b.y1)
    inter_x2 = min(a.x2, b.x2)
    inter_y2 = min(a.y2, b.y2)

    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    union_area = a.area + b.area - inter_area
    if union_area <= 0.0:
        return 0.0
    return inter_area / union_area


def compute_centroid_distance(a: NormalizedBBox, b: NormalizedBBox) -> float:
    ax, ay = a.center
    bx, by = b.center
    return math.hypot(ax - bx, ay - by)


@dataclass
class _ActiveTrack:
    track_id: str
    category_id: WasteCategoryId
    raw_label: str
    detected_item_es: str
    confidence: float
    bbox: NormalizedBBox
    last_seen_at: float
    category_history: deque[WasteCategoryId] = field(
        default_factory=lambda: deque(maxlen=5)
    )
    item_label_history: deque[tuple[WasteCategoryId, str]] = field(
        default_factory=lambda: deque(maxlen=5)
    )
    accumulated_stable_s: float = 0.0
    stable_frames: int = 0
    last_confident_at: float | None = None
    ready_since: float | None = None
    cooldown_until: float = 0.0
    confirmed_stationary: bool = False
    visible_this_tick: bool = True
    was_visible_prev_tick: bool = True

    def dominant_category(self) -> WasteCategoryId:
        if not self.category_history:
            return self.category_id
        counts = Counter(self.category_history)
        most_common_cat, _ = counts.most_common(1)[0]
        return most_common_cat

    def dominant_item_label(self, category_id: WasteCategoryId, fallback: str) -> str:
        matching = [
            label
            for cat, label in self.item_label_history
            if cat == category_id and label.strip()
        ]
        if not matching:
            return self.detected_item_es.strip() or fallback
        counts = Counter(matching)
        best_label, _ = counts.most_common(1)[0]
        return best_label


@dataclass
class _ProcessedZone:
    bbox: NormalizedBBox
    category_id: WasteCategoryId
    last_seen_at: float


@dataclass(frozen=True)
class StabilizerStepResult:
    tracked: list[TrackedDetection]
    confirmed_batch: list[TrackedDetection]
    state: DetectionState
    multi_object_detected: bool
    distinct_categories_count: int


class MultiObjectStabilizer:
    """
    Lightweight deterministic IoU tracker supporting calm sequential one-by-one
    scanning (Target Lock + EMA bbox smoothing + 0.65s stabilization + 1.8s
    ordered post-save hold + spatial ProcessedZones memory), multi-object batch
    mode, flicker grace period (0.65s), low-confidence handling (<60%), and
    anti-duplicate stationary cooldown.
    """

    def __init__(
        self,
        rules: WasteRulesConfig,
        *,
        iou_threshold: float = 0.35,
        centroid_distance_threshold: float = 0.18,
        grace_period_seconds: float = 0.65,
        coalesce_window_seconds: float = 0.12,
        scan_mode: ScanMode | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._confidence_min = rules.station_defaults.confidence_min
        self._stabilization_seconds = rules.station_defaults.stabilization_seconds
        self._cooldown_seconds = rules.station_defaults.dedup_cooldown_seconds
        self._max_objects = rules.station_defaults.max_simultaneous_objects
        self._min_stable_frames = rules.vision_precision.min_stable_frames
        self._post_confirm_hold_seconds = (
            rules.vision_precision.post_confirm_hold_seconds
        )
        self._processed_zone_clear_seconds = (
            rules.vision_precision.processed_zone_clear_seconds
        )
        self._bbox_ema_alpha = rules.vision_precision.bbox_ema_alpha
        self._scan_mode: ScanMode = scan_mode or rules.station_defaults.default_scan_mode
        self._category_display_names: dict[WasteCategoryId, str] = {
            cat.id: cat.display_name for cat in rules.categories
        }

        self._iou_threshold = iou_threshold
        self._centroid_threshold = centroid_distance_threshold
        self._grace_period = grace_period_seconds
        self._coalesce_window = coalesce_window_seconds
        self._clock = clock

        self._tracks: dict[str, _ActiveTrack] = {}
        self._processed_zones: list[_ProcessedZone] = []
        self._station_hold_until: float = 0.0
        self._next_track_seq = 1
        self._batch_ready_started_at: float | None = None

    @property
    def scan_mode(self) -> ScanMode:
        return self._scan_mode

    def set_scan_mode(self, mode: ScanMode) -> None:
        if mode != self._scan_mode:
            self._scan_mode = mode
            # Keep stationary cooldown on existing tracks so toggling scan mode
            # never double-counts an already-processed object still in frame.
            if mode == "single":
                if len(self._tracks) > 1:
                    best_id = max(
                        self._tracks,
                        key=lambda tid: self._tracks[tid].confidence,
                    )
                    self._tracks = {best_id: self._tracks[best_id]}
                for track in self._tracks.values():
                    if track.confirmed_stationary:
                        self._register_processed_zone(
                            track.bbox, track.category_id, track.last_seen_at
                        )
            else:
                self._station_hold_until = 0.0
                self._processed_zones.clear()
            self._batch_ready_started_at = None

    @property
    def effective_max_objects(self) -> int:
        return 1 if self._scan_mode == "single" else self._max_objects

    def reset(self) -> None:
        """Clear all active tracks and processed zones (scenario switch / reset)."""
        self._tracks.clear()
        self._processed_zones.clear()
        self._station_hold_until = 0.0
        self._batch_ready_started_at = None

    def get_focus_hints(
        self,
    ) -> tuple[NormalizedBBox | None, list[NormalizedBBox]]:
        """
        Return (locked_bbox, processed_zone_bboxes) so YOLODetector can maintain
        hysteresis Target Lock on the active item and skip already-saved stationary
        items in sequential single-object mode.
        """
        if self._scan_mode != "single":
            return None, []
        zones = [zone.bbox for zone in self._processed_zones]
        if self._tracks:
            active_track = next(iter(self._tracks.values()))
            return active_track.bbox, zones
        return None, zones

    def _register_processed_zone(
        self,
        bbox: NormalizedBBox,
        category_id: WasteCategoryId,
        now: float,
    ) -> None:
        for zone in self._processed_zones:
            if (
                compute_iou(zone.bbox, bbox) >= 0.35
                or compute_centroid_distance(zone.bbox, bbox) <= 0.16
            ):
                zone.bbox = bbox
                zone.category_id = category_id
                zone.last_seen_at = now
                return
        self._processed_zones.append(
            _ProcessedZone(bbox=bbox, category_id=category_id, last_seen_at=now)
        )

    def _refresh_processed_zones(
        self,
        present_boxes: list[NormalizedBBox],
        now: float,
    ) -> None:
        if not self._processed_zones:
            return
        surviving: list[_ProcessedZone] = []
        for zone in self._processed_zones:
            best_box: NormalizedBBox | None = None
            best_score = -1.0
            for box in present_boxes:
                iou = compute_iou(zone.bbox, box)
                dist = compute_centroid_distance(zone.bbox, box)
                if iou >= 0.30 or dist <= 0.16:
                    score = iou + max(0.0, 0.25 - dist)
                    if score > best_score:
                        best_score = score
                        best_box = box
            if best_box is not None:
                zone.last_seen_at = now
                zone.bbox = smooth_bbox_ema(zone.bbox, best_box, 0.35)
                surviving.append(zone)
            elif (now - zone.last_seen_at) <= self._processed_zone_clear_seconds:
                surviving.append(zone)
        self._processed_zones = surviving

    def update(
        self,
        raw_detections: list[RawDetection],
        now: float | None = None,
        *,
        observed_boxes: list[NormalizedBBox] | None = None,
    ) -> StabilizerStepResult:
        current_time = self._clock() if now is None else now
        max_cap = self.effective_max_objects

        # Refresh spatial memory of recently saved stationary items using all
        # Stage-1 observed boxes (falls back to raw_detections in mock/tests).
        if self._scan_mode == "single":
            present_boxes = (
                observed_boxes
                if observed_boxes is not None
                else [d.bbox for d in raw_detections]
            )
            self._refresh_processed_zones(present_boxes, current_time)

            # Once the ordered post-confirm hold finishes, release the saved track
            # so the station calmly transitions to idle or the next unprocessed item.
            if current_time >= self._station_hold_until:
                finished_ids = [
                    tid
                    for tid, trk in self._tracks.items()
                    if trk.confirmed_stationary
                ]
                for tid in finished_ids:
                    del self._tracks[tid]

        # Keep bounded candidates sorted by confidence, preserving enough items
        # to match locked tracks and skip processed zones cleanly in single mode.
        candidate_cap = max(max_cap, 8) if self._scan_mode == "single" else max_cap
        candidates = sorted(
            raw_detections, key=lambda d: d.confidence, reverse=True
        )[:candidate_cap]

        for track in self._tracks.values():
            track.was_visible_prev_tick = track.visible_this_tick
            track.visible_this_tick = False

        matched_track_ids: set[str] = set()
        matched_det_indices: set[int] = set()

        # Pass 1: Greedy IoU matching
        pair_scores: list[tuple[float, str, int]] = []
        for track_id, track in self._tracks.items():
            for det_idx, det in enumerate(candidates):
                iou = compute_iou(track.bbox, det.bbox)
                if iou >= self._iou_threshold:
                    pair_scores.append((iou, track_id, det_idx))

        pair_scores.sort(key=lambda item: item[0], reverse=True)
        for _, track_id, det_idx in pair_scores:
            if track_id in matched_track_ids or det_idx in matched_det_indices:
                continue
            self._update_matched_track(
                self._tracks[track_id], candidates[det_idx], current_time
            )
            matched_track_ids.add(track_id)
            matched_det_indices.add(det_idx)

        # Pass 2: Centroid distance fallback for remaining detections of same category
        centroid_pairs: list[tuple[float, str, int]] = []
        for track_id, track in self._tracks.items():
            if track_id in matched_track_ids:
                continue
            for det_idx, det in enumerate(candidates):
                if det_idx in matched_det_indices:
                    continue
                if det.category_id != track.category_id:
                    continue
                dist = compute_centroid_distance(track.bbox, det.bbox)
                if dist <= self._centroid_threshold:
                    centroid_pairs.append((dist, track_id, det_idx))

        centroid_pairs.sort(key=lambda item: item[0])
        for _, track_id, det_idx in centroid_pairs:
            if track_id in matched_track_ids or det_idx in matched_det_indices:
                continue
            self._update_matched_track(
                self._tracks[track_id], candidates[det_idx], current_time
            )
            matched_track_ids.add(track_id)
            matched_det_indices.add(det_idx)

        # Expire tracks unseen beyond grace period (keep confirmed track steady
        # during the ordered post-confirm hold so the saved card never flickers).
        expired_ids = [
            track_id
            for track_id, track in self._tracks.items()
            if not track.visible_this_tick
            and (current_time - track.last_seen_at) > self._grace_period
            and not (
                self._scan_mode == "single"
                and track.confirmed_stationary
                and current_time < self._station_hold_until
            )
        ]
        for track_id in expired_ids:
            del self._tracks[track_id]

        # Spawn tracks for unmatched new detections within max_objects cap
        in_single_hold = (
            self._scan_mode == "single" and current_time < self._station_hold_until
        )
        zone_boxes = [z.bbox for z in self._processed_zones]
        for det_idx, det in enumerate(candidates):
            if det_idx in matched_det_indices:
                continue
            if len(self._tracks) >= max_cap:
                break
            if in_single_hold:
                break
            if self._scan_mode == "single" and zone_boxes:
                if is_box_in_processed_zones(det.bbox, zone_boxes):
                    continue
            track_id = f"trk_{self._next_track_seq}"
            self._next_track_seq += 1
            is_confident = det.confidence >= self._confidence_min
            resolved_item_es = (
                det.detected_item_es.strip()
                or self._category_display_names.get(det.category_id, det.category_id)
            )
            new_track = _ActiveTrack(
                track_id=track_id,
                category_id=det.category_id,
                raw_label=det.raw_label,
                detected_item_es=resolved_item_es,
                confidence=det.confidence,
                bbox=det.bbox,
                last_seen_at=current_time,
                accumulated_stable_s=0.0,
                stable_frames=1 if is_confident else 0,
                last_confident_at=current_time if is_confident else None,
                visible_this_tick=True,
            )
            new_track.category_history.append(det.category_id)
            new_track.item_label_history.append((det.category_id, resolved_item_es))
            self._tracks[track_id] = new_track

        # Evaluate batch confirmation with calm stabilization + min_stable_frames
        ready_tracks = [
            track
            for track in self._tracks.values()
            if track.visible_this_tick
            and not track.confirmed_stationary
            and track.cooldown_until <= current_time
            and track.confidence >= self._confidence_min
            and track.stable_frames >= self._min_stable_frames
            and track.accumulated_stable_s >= self._stabilization_seconds
        ]

        confirmed_track_ids: set[str] = set()
        if ready_tracks:
            if self._batch_ready_started_at is None:
                self._batch_ready_started_at = current_time

            nearly_ready_others = [
                track
                for track in self._tracks.values()
                if track not in ready_tracks
                and track.visible_this_tick
                and not track.confirmed_stationary
                and track.cooldown_until <= current_time
                and track.confidence >= self._confidence_min
                and 0.0
                < (self._stabilization_seconds - track.accumulated_stable_s)
                <= self._coalesce_window
            ]
            coalesce_elapsed = current_time - self._batch_ready_started_at
            should_emit = (
                not nearly_ready_others
                or coalesce_elapsed >= self._coalesce_window
            )

            if should_emit:
                for track in ready_tracks:
                    track.confirmed_stationary = True
                    track.cooldown_until = current_time + self._cooldown_seconds
                    track.ready_since = None
                    confirmed_track_ids.add(track.track_id)
                    if self._scan_mode == "single":
                        self._register_processed_zone(
                            track.bbox, track.category_id, current_time
                        )
                if self._scan_mode == "single":
                    self._station_hold_until = (
                        current_time + self._post_confirm_hold_seconds
                    )
                self._batch_ready_started_at = None
        else:
            self._batch_ready_started_at = None

        # Sort active tracks left-to-right for stable display indices (#1..#4)
        ordered_tracks = sorted(
            self._tracks.values(), key=lambda t: (t.bbox.x1, t.track_id)
        )[:max_cap]

        tracked_models: list[TrackedDetection] = []
        confirmed_models: list[TrackedDetection] = []

        for idx, track in enumerate(ordered_tracks, start=1):
            is_low_conf = track.confidence < self._confidence_min
            if track.track_id in confirmed_track_ids:
                track_status: DetectionState = "confirmed"
                progress = 1.0
            elif track.confirmed_stationary or track.cooldown_until > current_time:
                track_status = "cooldown"
                progress = 1.0
            elif is_low_conf:
                track_status = "low_confidence"
                progress = 0.0
            else:
                time_ratio = (
                    track.accumulated_stable_s / self._stabilization_seconds
                    if self._stabilization_seconds > 0
                    else 1.0
                )
                frame_ratio = (
                    track.stable_frames / float(self._min_stable_frames)
                    if self._min_stable_frames > 0
                    else 1.0
                )
                progress = min(1.0, max(0.0, min(time_ratio, frame_ratio)))
                track_status = "stabilizing" if progress > 0.0 else "scanning"

            model = TrackedDetection(
                track_id=track.track_id,
                display_index=idx,
                category_id=track.category_id,
                raw_label=track.raw_label,
                detected_item_es=track.detected_item_es,
                confidence=round(track.confidence, 4),
                is_low_confidence=is_low_conf,
                bbox=track.bbox,
                stabilization_progress=round(progress, 4),
                stabilization_elapsed_s=round(track.accumulated_stable_s, 3),
                status=track_status,
            )
            tracked_models.append(model)
            if track.track_id in confirmed_track_ids:
                confirmed_models.append(model)

        distinct_categories = len({d.category_id for d in tracked_models})
        multi_object = len(tracked_models) >= 2
        overall_state = self._resolve_frame_state(tracked_models, confirmed_models)

        return StabilizerStepResult(
            tracked=tracked_models,
            confirmed_batch=confirmed_models,
            state=overall_state,
            multi_object_detected=multi_object,
            distinct_categories_count=distinct_categories,
        )

    def _update_matched_track(
        self,
        track: _ActiveTrack,
        det: RawDetection,
        now: float,
    ) -> None:
        prev_dominant = track.category_id
        was_missing_briefly = not track.was_visible_prev_tick

        track.bbox = smooth_bbox_ema(track.bbox, det.bbox, self._bbox_ema_alpha)
        track.last_seen_at = now
        track.visible_this_tick = True

        # Keep saved classification/confidence frozen during post-confirm hold so
        # motion blur while pulling the item away never mutates the saved card.
        if track.confirmed_stationary or track.cooldown_until > now:
            return

        track.raw_label = det.raw_label
        track.confidence = det.confidence
        resolved_item_es = (
            det.detected_item_es.strip()
            or self._category_display_names.get(det.category_id, det.category_id)
        )
        track.category_history.append(det.category_id)
        track.item_label_history.append((det.category_id, resolved_item_es))
        track.category_id = track.dominant_category()
        track.detected_item_es = track.dominant_item_label(
            track.category_id,
            self._category_display_names.get(track.category_id, track.category_id),
        )

        if det.confidence < self._confidence_min:
            track.accumulated_stable_s = 0.0
            track.stable_frames = 0
            track.last_confident_at = None
            track.ready_since = None
            return

        if track.category_id != prev_dominant:
            track.accumulated_stable_s = 0.0
            track.stable_frames = 1
            track.last_confident_at = now
            track.ready_since = None
            return

        if track.last_confident_at is None:
            track.stable_frames = 1
            track.last_confident_at = now
            return

        if not was_missing_briefly:
            dt = min(0.35, max(0.0, now - track.last_confident_at))
            track.accumulated_stable_s += dt
        # If returning from a brief flicker (<= grace_period), preserve accumulated_stable_s
        # without adding the absent gap and resume counting from `now`.
        track.stable_frames += 1
        track.last_confident_at = now

        if (
            track.accumulated_stable_s >= self._stabilization_seconds
            and track.stable_frames >= self._min_stable_frames
            and track.ready_since is None
        ):
            track.ready_since = now

    @staticmethod
    def _resolve_frame_state(
        tracked: list[TrackedDetection],
        confirmed: list[TrackedDetection],
    ) -> DetectionState:
        if confirmed:
            return "confirmed"
        if not tracked:
            return "idle"
        statuses = {d.status for d in tracked}
        if "stabilizing" in statuses:
            return "stabilizing"
        if "scanning" in statuses:
            return "scanning"
        if "low_confidence" in statuses:
            return "low_confidence"
        if "cooldown" in statuses:
            return "cooldown"
        return "idle"
