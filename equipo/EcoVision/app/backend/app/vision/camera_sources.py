from __future__ import annotations

import ctypes
import ipaddress
import logging
import sys
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

import cv2
import numpy as np

from app.schemas.vision import CaptureBackend, MockScenarioName
from app.vision.base import FrameCapture
from app.vision.mock_detector import MockVisionDetector

logger = logging.getLogger(__name__)

CameraConnectionState = Literal[
    "connecting",
    "connected",
    "disconnected",
    "error",
    "mock",
]

ALLOWED_STREAM_SCHEMES = frozenset({"http", "https", "rtsp"})
IP_STREAM_TIMEOUT_MS = 3000
VIRTUAL_CAMERA_KEYWORDS = (
    "iriun",
    "virtual",
    "obs",
    "droidcam",
    "epoccam",
    "camo",
    "snap",
    "bytecast",
    "manycam",
)


@dataclass(frozen=True)
class DiscoveredUsbInfo:
    index: int
    label: str
    in_use: bool
    resolution: str | None = None
    backend: CaptureBackend = "auto"
    is_virtual: bool = False


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid(cls, raw: str) -> _GUID:
        u = uuid.UUID(raw)
        b = u.bytes_le
        g = cls()
        ctypes.memmove(ctypes.byref(g), b, 16)
        return g


def _is_virtual_camera_name(name: str) -> bool:
    low = name.lower()
    return any(kw in low for kw in VIRTUAL_CAMERA_KEYWORDS)


def enumerate_windows_mf_cameras() -> list[tuple[int, str]]:
    """
    Fast (<20 ms) native Windows Media Foundation video capture device enumerator
    via MFEnumDeviceSources (ctypes). Matches OpenCV CAP_MSMF index ordering 1:1
    and avoids probing broken DirectShow virtual filters (e.g. ByteCast).
    """
    if sys.platform != "win32":
        return []

    ole32 = ctypes.windll.ole32
    mfplat = ctypes.windll.mfplat
    mf = ctypes.windll.mf

    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None

    mfplat.MFStartup.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    mfplat.MFStartup.restype = ctypes.c_long
    mfplat.MFShutdown.argtypes = []
    mfplat.MFShutdown.restype = ctypes.c_long
    mfplat.MFCreateAttributes.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_uint32,
    ]
    mfplat.MFCreateAttributes.restype = ctypes.c_long

    mf.MFEnumDeviceSources.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_uint32),
    ]
    mf.MFEnumDeviceSources.restype = ctypes.c_long

    MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE = _GUID.from_uuid(
        "c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3"
    )
    MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID = _GUID.from_uuid(
        "8ac3587a-4ae7-42d8-99e0-0a6013eef90f"
    )
    MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME = _GUID.from_uuid(
        "60d0e559-52f8-4fa2-bbce-acdb34a8ec01"
    )

    co_init = ole32.CoInitializeEx(None, 0x0)  # COINIT_MULTITHREADED
    mf_started = False
    attrs = ctypes.c_void_p()
    devices_ptr = ctypes.c_void_p()
    count = ctypes.c_uint32(0)
    results: list[tuple[int, str]] = []

    def _com_release(ptr_val: int) -> None:
        if not ptr_val:
            return
        vtable = ctypes.cast(
            ptr_val, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))
        ).contents
        release_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
        release_fn(ctypes.c_void_p(ptr_val))

    try:
        hr = mfplat.MFStartup(0x00020070, 0)
        if hr != 0:
            return []
        mf_started = True

        hr = mfplat.MFCreateAttributes(ctypes.byref(attrs), 1)
        if hr != 0 or not attrs.value:
            return []

        attrs_vt = ctypes.cast(
            attrs.value, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))
        ).contents
        set_guid_fn = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.POINTER(_GUID),
            ctypes.POINTER(_GUID),
        )(attrs_vt[24])
        hr = set_guid_fn(
            ctypes.c_void_p(attrs.value),
            ctypes.byref(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE),
            ctypes.byref(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID),
        )
        if hr != 0:
            return []

        hr = mf.MFEnumDeviceSources(
            ctypes.c_void_p(attrs.value),
            ctypes.byref(devices_ptr),
            ctypes.byref(count),
        )
        if hr != 0 or not devices_ptr.value or count.value == 0:
            return []

        arr = ctypes.cast(devices_ptr.value, ctypes.POINTER(ctypes.c_void_p))
        for idx in range(int(count.value)):
            act_ptr = arr[idx]
            if not act_ptr:
                continue
            try:
                act_vt = ctypes.cast(
                    act_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))
                ).contents
                get_alloc_str = ctypes.WINFUNCTYPE(
                    ctypes.c_long,
                    ctypes.c_void_p,
                    ctypes.POINTER(_GUID),
                    ctypes.POINTER(ctypes.c_wchar_p),
                    ctypes.POINTER(ctypes.c_uint32),
                )(act_vt[13])
                name_ptr = ctypes.c_wchar_p()
                name_len = ctypes.c_uint32(0)
                if (
                    get_alloc_str(
                        ctypes.c_void_p(act_ptr),
                        ctypes.byref(MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME),
                        ctypes.byref(name_ptr),
                        ctypes.byref(name_len),
                    )
                    == 0
                    and name_ptr.value
                ):
                    results.append((idx, str(name_ptr.value).strip()))
                    ole32.CoTaskMemFree(name_ptr)
                else:
                    results.append((idx, f"Cámara Windows #{idx}"))
            finally:
                _com_release(act_ptr)
    except Exception as exc:
        logger.debug("Windows Media Foundation enumeration failed: %s", exc)
        return []
    finally:
        if devices_ptr.value:
            ole32.CoTaskMemFree(ctypes.c_void_p(devices_ptr.value))
        if attrs.value:
            _com_release(attrs.value)
        if mf_started:
            mfplat.MFShutdown()
        if co_init in (0, 1):
            ole32.CoUninitialize()

    return results


def validate_local_stream_url(raw_url: str) -> str:
    """
    Validate that an IP camera / phone stream URL uses an allowed protocol
    (http, https, rtsp) and targets a local/private network host (Rule 8 & 13).
    Blocks file://, unspecified/link-local metadata IPs, public hosts, and malformed URLs.
    """
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("Stream URL cannot be empty")
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError("Stream URL contains invalid whitespace or control characters")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ALLOWED_STREAM_SCHEMES:
        raise ValueError(
            f"Unsupported stream protocol '{scheme}'. Allowed: http, https, rtsp"
        )

    # Validates numeric port range (raises ValueError on e.g. :badport)
    _ = parsed.port

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("Stream URL must include a valid host")

    if hostname == "localhost":
        return cleaned
    if hostname.endswith(".local"):
        if len(hostname) <= 6 or hostname.startswith(".") or ".." in hostname:
            raise ValueError(f"Malformed .local host '{hostname}'")
        return cleaned

    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError as exc:
        raise ValueError(
            f"Stream host '{hostname}' must be a local/private IP, localhost, or .local host"
        ) from exc

    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    if addr.is_unspecified or addr.is_multicast or addr.is_link_local:
        raise ValueError(
            f"Stream host '{hostname}' is unspecified, multicast, or link-local"
        )

    if not (addr.is_private or addr.is_loopback):
        raise ValueError(
            f"Stream host '{hostname}' is not on a private/local network"
        )

    return cleaned


def _default_probe_usb_index(index: int) -> FrameCapture | None:
    backends = (
        [cv2.CAP_DSHOW, cv2.CAP_ANY]
        if sys.platform == "win32"
        else [cv2.CAP_ANY]
    )
    for backend in backends:
        cap = cv2.VideoCapture(index, backend)
        if cap is not None and cap.isOpened():
            return cap
        if cap is not None:
            cap.release()
    return None


def discover_usb_cameras(
    active_indices: set[int] | None = None,
    *,
    active_keys: set[tuple[int, CaptureBackend]] | None = None,
    active_labels: set[str] | None = None,
    max_index: int = 6,
    probe_factory: Callable[[int], FrameCapture | None] | None = None,
    mf_enumerator: Callable[[], list[tuple[int, str]]] | None = None,
) -> list[DiscoveredUsbInfo]:
    """
    Discover available local USB and virtual webcams (e.g. Iriun, OBS) without
    interrupting active grabbers or hanging on broken DirectShow filters (Rule 10).
    On Windows, uses Media Foundation (MFEnumDeviceSources) for instant friendly names
    and CAP_MSMF compatibility unless a custom probe_factory is injected.
    """
    active = set(active_indices or set())
    keys = set(active_keys or set())
    labels_lower = {lbl.strip().lower() for lbl in (active_labels or set()) if lbl.strip()}

    # Fast Windows Media Foundation path (instant <20ms, avoids DSHOW black frames & ByteCast hangs)
    use_mf = mf_enumerator is not None or (
        probe_factory is None and sys.platform == "win32"
    )
    if use_mf:
        enum_fn = mf_enumerator or enumerate_windows_mf_cameras
        mf_devices = enum_fn()
        if mf_devices:
            results: list[DiscoveredUsbInfo] = []
            for idx, friendly_name in mf_devices:
                if keys:
                    is_active = (
                        (idx, "msmf") in keys
                        or friendly_name.strip().lower() in labels_lower
                    )
                else:
                    is_active = idx in active or friendly_name.strip().lower() in labels_lower
                results.append(
                    DiscoveredUsbInfo(
                        index=idx,
                        label=friendly_name or f"Cámara #{idx}",
                        in_use=is_active,
                        resolution=None,
                        backend="msmf",
                        is_virtual=_is_virtual_camera_name(friendly_name),
                    )
                )
            results.sort(key=lambda item: (item.is_virtual, "#" in item.label, item.index))
            return results

    probe = probe_factory or _default_probe_usb_index
    results = []

    for idx in sorted(active):
        results.append(
            DiscoveredUsbInfo(
                index=idx,
                label=f"Cámara USB #{idx}",
                in_use=True,
                resolution=None,
                backend="dshow" if sys.platform == "win32" else "auto",
            )
        )

    for idx in range(0, max_index + 1):
        if idx in active:
            continue
        cap: FrameCapture | None = None
        try:
            cap = probe(idx)
            if cap is not None and cap.isOpened():
                w = int(getattr(cap, "get", lambda _: 0.0)(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(getattr(cap, "get", lambda _: 0.0)(cv2.CAP_PROP_FRAME_HEIGHT))
                res = f"{w}x{h}" if w > 0 and h > 0 else None
                results.append(
                    DiscoveredUsbInfo(
                        index=idx,
                        label=f"Cámara USB #{idx}",
                        in_use=False,
                        resolution=res,
                        backend="dshow" if sys.platform == "win32" else "auto",
                    )
                )
        except Exception as exc:
            logger.debug("USB camera probe failed on index=%d: %s", idx, exc)
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    results.sort(key=lambda item: item.index)
    return results


def _resize_frame(frame: np.ndarray, width: int, height: int) -> np.ndarray:
    """
    Aspect-preserving center-crop + resize to (width, height) so 16:9 (e.g. Iriun 2560x1440)
    or vertical 9:16 phone feeds are never stretched before YOLO / SigLIP2 inference.
    """
    src_h, src_w = frame.shape[:2]
    if src_w == width and src_h == height:
        return frame
    if src_w <= 0 or src_h <= 0:
        return cv2.resize(frame, (width, height), interpolation=cv2.INTER_LINEAR)

    src_ratio = src_w / float(src_h)
    dst_ratio = width / float(height)
    cropped = frame
    if abs(src_ratio - dst_ratio) > 0.02:
        if src_ratio > dst_ratio:
            crop_w = max(1, int(round(src_h * dst_ratio)))
            x0 = max(0, (src_w - crop_w) // 2)
            cropped = frame[:, x0 : x0 + crop_w]
        else:
            crop_h = max(1, int(round(src_w / dst_ratio)))
            y0 = max(0, (src_h - crop_h) // 2)
            cropped = frame[y0 : y0 + crop_h, :]

    if cropped.shape[1] == width and cropped.shape[0] == height:
        return np.ascontiguousarray(cropped)
    return cv2.resize(cropped, (width, height), interpolation=cv2.INTER_LINEAR)


class BaseCameraGrabber(ABC):
    """Unified non-blocking 1-slot camera source interface (Rule 10)."""

    @property
    @abstractmethod
    def status(self) -> CameraConnectionState: ...

    @property
    @abstractmethod
    def last_error(self) -> str | None: ...

    @property
    def capture_fps(self) -> float:
        return 0.0

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def get_latest_frame(self) -> tuple[np.ndarray | None, float]: ...

    def get_latest_frame_with_seq(self) -> tuple[np.ndarray | None, float, int]:
        frame, ts = self.get_latest_frame()
        return frame, ts, int(ts * 1000) if frame is not None else 0


class OpenCVCameraGrabber(BaseCameraGrabber):
    """
    Background reader thread for local USB webcams or local IP streams
    (MJPEG / RTSP). Uses 1-slot frame dropping, bounded IP timeouts, per-run
    stop events, and thread-safe single-owner OpenCV handle release (Rule 10).
    """

    def __init__(
        self,
        source: int | str,
        *,
        width: int = 640,
        height: int = 480,
        capture_backend: CaptureBackend = "auto",
        capture_factory: Callable[[], FrameCapture | None] | None = None,
        retry_interval_s: float = 2.0,
        read_sleep_s: float = 0.005,
        max_capture_fps: float = 30.0,
        black_frame_reopen_threshold: int = 25,
    ) -> None:
        self._source: int | str = (
            int(source) if isinstance(source, str) and source.isdigit() else source
        )
        self._width = width
        self._height = height
        self._capture_backend: CaptureBackend = capture_backend
        self._prefer_mjpg_fallback = False
        self._black_frame_reopen_threshold = max(0, int(black_frame_reopen_threshold))
        self._capture_factory = capture_factory or self._default_open_capture
        self._retry_interval_s = max(0.05, retry_interval_s)
        self._read_sleep_s = max(0.002, read_sleep_s)
        self._min_frame_interval_s = 1.0 / max(1.0, float(max_capture_fps))

        self._lock = threading.Lock()
        self._stop_event: threading.Event | None = None
        self._thread: threading.Thread | None = None

        self._latest_frame: np.ndarray | None = None
        self._latest_ts: float = 0.0
        self._frame_seq: int = 0
        self._capture_fps_ema: float = 0.0
        self._status: CameraConnectionState = "connecting"
        self._last_error: str | None = None

    @property
    def status(self) -> CameraConnectionState:
        with self._lock:
            return self._status

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    @property
    def capture_fps(self) -> float:
        with self._lock:
            if self._status != "connected":
                return 0.0
            return self._capture_fps_ema

    def start(self) -> None:
        with self._lock:
            if (
                self._stop_event is not None
                and not self._stop_event.is_set()
                and self._thread is not None
                and self._thread.is_alive()
            ):
                return
            run_stop = threading.Event()
            self._stop_event = run_stop
            self._status = "connecting"
            self._last_error = None
            thread = threading.Thread(
                target=self._reader_loop,
                args=(run_stop,),
                name=f"ecovision-cam-{str(self._source)[:20]}",
                daemon=True,
            )
            self._thread = thread
        thread.start()

    def stop(self, *, join_timeout_s: float = 1.5) -> None:
        with self._lock:
            run_stop = self._stop_event
            thread = self._thread
            self._latest_frame = None
            self._latest_ts = 0.0
            self._status = "disconnected"
        if run_stop is not None:
            run_stop.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=max(0.01, join_timeout_s))
        # Capture ownership stays strictly inside _reader_loop's finally block;
        # never call cap.release() from another thread while cap.read() may be blocked.

    def get_latest_frame(self) -> tuple[np.ndarray | None, float]:
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0
            return self._latest_frame.copy(), self._latest_ts

    def get_latest_frame_with_seq(self) -> tuple[np.ndarray | None, float, int]:
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0, self._frame_seq
            return self._latest_frame.copy(), self._latest_ts, self._frame_seq

    def _default_open_capture(self) -> FrameCapture | None:
        if isinstance(self._source, int):
            if sys.platform == "win32":
                if self._capture_backend == "msmf":
                    backends = [cv2.CAP_MSMF, cv2.CAP_DSHOW]
                elif self._capture_backend == "dshow":
                    backends = (
                        [cv2.CAP_DSHOW, cv2.CAP_MSMF]
                        if not self._prefer_mjpg_fallback
                        else [cv2.CAP_DSHOW, cv2.CAP_MSMF]
                    )
                else:
                    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
            else:
                backends = [cv2.CAP_ANY]

            for backend in backends:
                cap = cv2.VideoCapture(self._source, backend)
                if cap is not None and cap.isOpened():
                    if self._prefer_mjpg_fallback and backend == cv2.CAP_DSHOW:
                        cap.set(
                            cv2.CAP_PROP_FOURCC,
                            cv2.VideoWriter_fourcc(*"MJPG"),
                        )
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    logger.info(
                        "USB/virtual webcam opened on index=%d (backend=%s, requested=%s)",
                        self._source,
                        backend,
                        self._capture_backend,
                    )
                    return cap
                if cap is not None:
                    cap.release()
            return None

        # Local IP stream (MJPEG / RTSP) with bounded open/read timeouts (Rule 10)
        timeout_params: list[int] = []
        if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
            timeout_params.extend([cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, IP_STREAM_TIMEOUT_MS])
        if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
            timeout_params.extend([cv2.CAP_PROP_READ_TIMEOUT_MSEC, IP_STREAM_TIMEOUT_MS])

        cap: FrameCapture | None = None
        try:
            if timeout_params:
                cap = cv2.VideoCapture(self._source, cv2.CAP_FFMPEG, timeout_params)
            else:
                cap = cv2.VideoCapture(self._source, cv2.CAP_FFMPEG)
        except Exception:
            cap = None

        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            cap = cv2.VideoCapture(self._source)
        if cap is not None and cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            logger.info("Local IP stream opened: %s", self._source)
            return cap
        if cap is not None:
            cap.release()
        return None

    @staticmethod
    def _safe_release(cap: FrameCapture | None) -> None:
        if cap is None:
            return
        try:
            cap.release()
        except Exception as exc:
            logger.debug("Error releasing capture handle: %s", exc)

    def _reader_loop(self, stop_event: threading.Event) -> None:
        cap: FrameCapture | None = None
        consecutive_black = 0
        black_reopen_done = False
        try:
            while not stop_event.is_set():
                if cap is None:
                    consecutive_black = 0
                    try:
                        cap = self._capture_factory()
                    except Exception as exc:
                        cap = None
                        if not stop_event.is_set():
                            with self._lock:
                                if self._stop_event is stop_event:
                                    self._status = "error"
                                    self._last_error = str(exc)

                    if stop_event.is_set():
                        self._safe_release(cap)
                        cap = None
                        break

                    if cap is None or not cap.isOpened():
                        self._safe_release(cap)
                        cap = None
                        with self._lock:
                            if self._stop_event is stop_event and not stop_event.is_set():
                                self._status = "error"
                                self._last_error = f"No se pudo abrir la fuente {self._source}"
                                self._latest_frame = None
                        stop_event.wait(self._retry_interval_s)
                        continue

                frame_start = time.monotonic()
                try:
                    ok, frame = cap.read()
                except Exception as exc:
                    ok, frame = False, None
                    with self._lock:
                        if self._stop_event is stop_event and not stop_event.is_set():
                            self._last_error = str(exc)

                if stop_event.is_set():
                    break

                if not ok or frame is None:
                    self._safe_release(cap)
                    cap = None
                    with self._lock:
                        if self._stop_event is stop_event and not stop_event.is_set():
                            self._status = "error"
                            self._last_error = f"Señal perdida en fuente {self._source}"
                            self._latest_frame = None
                            self._capture_fps_ema = 0.0
                    stop_event.wait(self._retry_interval_s)
                    continue

                # Recover from DirectShow black-frame lockup on virtual cameras (e.g. Iriun 2560x1440)
                if (
                    self._black_frame_reopen_threshold > 0
                    and not black_reopen_done
                    and int(frame.max()) == 0
                ):
                    consecutive_black += 1
                    if consecutive_black >= self._black_frame_reopen_threshold:
                        logger.warning(
                            "Source %s returned %d consecutive pure-black frames; reopening with MJPG/fallback backend",
                            self._source,
                            consecutive_black,
                        )
                        black_reopen_done = True
                        self._prefer_mjpg_fallback = True
                        self._safe_release(cap)
                        cap = None
                        stop_event.wait(self._retry_interval_s)
                        continue
                else:
                    consecutive_black = 0

                resized = _resize_frame(frame, self._width, self._height)
                now_mono = time.monotonic()
                with self._lock:
                    if self._stop_event is stop_event and not stop_event.is_set():
                        if self._latest_ts > 0.0:
                            dt_cap = max(now_mono - self._latest_ts, 1e-3)
                            inst = min(1.0 / dt_cap, 60.0)
                            self._capture_fps_ema = (
                                inst
                                if self._capture_fps_ema == 0.0
                                else 0.85 * self._capture_fps_ema + 0.15 * inst
                            )
                        self._latest_frame = resized
                        self._latest_ts = now_mono
                        self._frame_seq += 1
                        self._status = "connected"
                        self._last_error = None

                elapsed = time.monotonic() - frame_start
                sleep_for = max(self._read_sleep_s, self._min_frame_interval_s - elapsed)
                stop_event.wait(sleep_for)
        finally:
            self._safe_release(cap)


class MobilePushGrabber(BaseCameraGrabber):
    """
    Thread-safe 1-slot buffer fed by a smartphone browser over LAN via
    WS /ws/camera/ingest/{camera_id} or HTTP POST /api/vision/cameras/{camera_id}/frame.
    """

    def __init__(
        self,
        *,
        width: int = 640,
        height: int = 480,
        max_bytes: int = 524_288,
        stale_timeout_s: float = 6.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._width = width
        self._height = height
        self._max_bytes = max(4096, max_bytes)
        self._stale_timeout_s = max(1.0, stale_timeout_s)
        self._clock = clock or time.monotonic

        self._lock = threading.Lock()
        self._latest_frame: np.ndarray | None = None
        self._latest_ts: float = 0.0
        self._frame_seq: int = 0
        self._capture_fps_ema: float = 0.0
        self._has_received_frame = False
        self._stopped = False
        self._last_error: str | None = None

    @property
    def status(self) -> CameraConnectionState:
        with self._lock:
            if self._stopped:
                return "disconnected"
            if not self._has_received_frame:
                return "connecting"
            if (self._clock() - self._latest_ts) > self._stale_timeout_s:
                return "disconnected"
            return "connected"

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    @property
    def capture_fps(self) -> float:
        with self._lock:
            if self._stopped or not self._has_received_frame:
                return 0.0
            if (self._clock() - self._latest_ts) > self._stale_timeout_s:
                return 0.0
            return self._capture_fps_ema

    def start(self) -> None:
        with self._lock:
            self._stopped = False

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            self._latest_frame = None
            self._latest_ts = 0.0

    def push_jpeg(self, jpeg_bytes: bytes) -> None:
        if not jpeg_bytes:
            raise ValueError("Empty JPEG payload")
        if len(jpeg_bytes) > self._max_bytes:
            raise ValueError(
                f"Frame exceeds maximum size limit ({len(jpeg_bytes)} > {self._max_bytes} bytes)"
            )

        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if decoded is None or decoded.size == 0:
            raise ValueError("Invalid or corrupt JPEG frame payload")

        resized = _resize_frame(decoded, self._width, self._height)
        now = self._clock()
        with self._lock:
            if self._latest_ts > 0.0:
                dt = max(now - self._latest_ts, 1e-3)
                inst = min(1.0 / dt, 30.0)
                self._capture_fps_ema = (
                    inst
                    if self._capture_fps_ema == 0.0
                    else 0.8 * self._capture_fps_ema + 0.2 * inst
                )
            self._latest_frame = resized
            self._latest_ts = now
            self._frame_seq += 1
            self._has_received_frame = True
            self._last_error = None

    def get_latest_frame(self) -> tuple[np.ndarray | None, float]:
        now = self._clock()
        with self._lock:
            if self._stopped or self._latest_frame is None:
                return None, 0.0
            if (now - self._latest_ts) > self._stale_timeout_s:
                return None, self._latest_ts
            return self._latest_frame.copy(), self._latest_ts

    def get_latest_frame_with_seq(self) -> tuple[np.ndarray | None, float, int]:
        now = self._clock()
        with self._lock:
            if self._stopped or self._latest_frame is None:
                return None, 0.0, self._frame_seq
            if (now - self._latest_ts) > self._stale_timeout_s:
                return None, self._latest_ts, self._frame_seq
            return self._latest_frame.copy(), self._latest_ts, self._frame_seq


class MockCameraGrabber(BaseCameraGrabber):
    """Deterministic simulated camera source for offline multi-camera testing (Rule 8)."""

    def __init__(self, detector: MockVisionDetector) -> None:
        self._detector = detector
        self._running = False
        self._frame_seq = 0

    @property
    def detector(self) -> MockVisionDetector:
        return self._detector

    @property
    def status(self) -> CameraConnectionState:
        return "mock" if self._running else "disconnected"

    @property
    def last_error(self) -> str | None:
        return None

    @property
    def capture_fps(self) -> float:
        return 24.0 if self._running else 0.0

    def set_scenario(self, scenario: MockScenarioName) -> None:
        self._detector.set_scenario(scenario)

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def get_latest_frame(self) -> tuple[np.ndarray | None, float]:
        return self._detector.generate_frame(), time.monotonic()

    def get_latest_frame_with_seq(self) -> tuple[np.ndarray | None, float, int]:
        self._frame_seq += 1
        return self._detector.generate_frame(), time.monotonic(), self._frame_seq

    def set_scenario(self, scenario: MockScenarioName) -> None:
        self._detector.set_scenario(scenario)

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def get_latest_frame(self) -> tuple[np.ndarray | None, float]:
        if not self._running:
            return None, 0.0
        return self._detector.generate_frame(), time.monotonic()
