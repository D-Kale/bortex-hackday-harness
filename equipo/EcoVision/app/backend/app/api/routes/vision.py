from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
from collections.abc import AsyncIterator
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import ValidationError

from app.api.deps import get_app_settings, get_vision_worker, get_ws_manager
from app.api.routes.mobile_cam_html import render_mobile_cam_live_html
from app.api.ws.manager import ConnectionManager
from app.core.config import Settings
from app.schemas.vision import (
    CameraCreateRequest,
    CameraDeleteResponse,
    CameraDiscoverResponse,
    CameraListResponse,
    CameraPatchRequest,
    CameraSummaryRead,
    FrameTelemetryMessage,
    MobileFrameIngestResponse,
    MockScenarioRequest,
    MockScenarioResponse,
    NetworkInfoResponse,
    NetworkOriginOption,
    ScanModeRequest,
    ScanModeResponse,
    VisionStatusRead,
    utc_iso_now,
)
from app.vision.worker import VisionWorker

logger = logging.getLogger(__name__)

router = APIRouter(tags=["vision"])

_HTTPS_MOBILE_ACTIVE = False


def set_https_mobile_server_active(active: bool) -> None:
    global _HTTPS_MOBILE_ACTIVE
    _HTTPS_MOBILE_ACTIVE = bool(active)


def _is_https_mobile_server_active() -> bool:
    return _HTTPS_MOBILE_ACTIVE


def _classify_lan_ip(ip_str: str) -> tuple[str, bool]:
    """Return (friendly_interface_label, is_hotspot)."""
    if ip_str.startswith("192.168.137."):
        return ("Hotspot móvil Windows", True)
    if ip_str.startswith("172.20.10.") or ip_str.startswith("192.168.43."):
        return ("Hotspot celular", True)
    if ip_str.startswith("10."):
        return ("Wi-Fi / Red institucional", False)
    return ("Red local Wi-Fi / LAN", False)


def _detect_lan_interfaces() -> list[tuple[str, str, bool]]:
    ips = _detect_lan_ipv4_addresses()
    result: list[tuple[str, str, bool]] = []
    for ip_str in ips:
        label, is_hotspot = _classify_lan_ip(ip_str)
        result.append((ip_str, label, is_hotspot))
    return result


def _detect_lan_ipv4_addresses() -> list[str]:
    primary_ip: str | None = None
    # Primary default-route local interface (no actual packets sent)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            local_ip = sock.getsockname()[0]
            if local_ip:
                primary_ip = local_ip
    except OSError:
        pass

    others: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr_raw = str(info[4][0])
            if addr_raw:
                others.add(addr_raw)
    except OSError:
        pass

    def _is_usable_private(raw: str) -> bool:
        try:
            ip_obj = ipaddress.ip_address(raw)
        except ValueError:
            return False
        return (
            ip_obj.is_private
            and not ip_obj.is_loopback
            and not ip_obj.is_link_local
            and not ip_obj.is_unspecified
        )

    ordered: list[str] = []
    if primary_ip and _is_usable_private(primary_ip):
        ordered.append(primary_ip)
    for raw in sorted(others):
        if raw not in ordered and _is_usable_private(raw):
            ordered.append(raw)
    return ordered


@router.get("/api/vision/status", response_model=VisionStatusRead)
def get_vision_status(
    worker: VisionWorker = Depends(get_vision_worker),
) -> VisionStatusRead:
    return worker.get_status()


@router.get("/api/vision/telemetry", response_model=FrameTelemetryMessage)
def get_vision_telemetry(
    camera_id: str | None = Query(default=None),
    worker: VisionWorker = Depends(get_vision_worker),
) -> FrameTelemetryMessage:
    try:
        return worker.get_latest_telemetry(camera_id=camera_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/vision/cameras", response_model=CameraListResponse)
def list_vision_cameras(
    worker: VisionWorker = Depends(get_vision_worker),
    settings: Settings = Depends(get_app_settings),
) -> CameraListResponse:
    return CameraListResponse(
        cameras=worker.list_cameras(),
        primary_camera_id=worker.get_primary_camera_id(),
        max_active_cameras=settings.max_active_cameras,
    )


@router.get("/api/vision/cameras/discover", response_model=CameraDiscoverResponse)
def discover_vision_cameras(
    max_index: int = Query(default=6, ge=1, le=12),
    worker: VisionWorker = Depends(get_vision_worker),
) -> CameraDiscoverResponse:
    return CameraDiscoverResponse(
        cameras=worker.discover_usb_cameras(max_index=max_index)
    )


@router.get("/api/vision/network-info", response_model=NetworkInfoResponse)
def get_vision_network_info(
    settings: Settings = Depends(get_app_settings),
) -> NetworkInfoResponse:
    interfaces = _detect_lan_interfaces()
    lan_ips = [ip for ip, _, _ in interfaces]
    frontend_port = 3000
    backend_port = 8000
    https_port = settings.https_mobile_port
    https_active = _is_https_mobile_server_active()

    has_hotspot = any(is_hs for _, _, is_hs in interfaces)
    has_campus_10 = any(ip.startswith("10.") for ip in lan_ips)

    # Sort interfaces: Windows/Mobile Hotspot first (avoids campus AP Client Isolation!)
    ordered_ifaces = sorted(interfaces, key=lambda item: (not item[2], item[0].startswith("10.")))

    origin_options: list[NetworkOriginOption] = []
    if https_active:
        for idx, (ip, iface_label, is_hs) in enumerate(ordered_ifaces):
            origin_options.append(
                NetworkOriginOption(
                    url=f"https://{ip}:{https_port}",
                    label=f"https://{ip}:{https_port} · {iface_label} (Video en vivo HTTPS)",
                    protocol="https",
                    is_hotspot=is_hs,
                    recommended=(idx == 0),
                    path_prefix="/mobile-cam-live",
                )
            )

    for idx, (ip, iface_label, is_hs) in enumerate(ordered_ifaces):
        origin_options.append(
            NetworkOriginOption(
                url=f"http://{ip}:{frontend_port}",
                label=f"http://{ip}:{frontend_port} · {iface_label} (Foto HTTP)",
                protocol="http",
                is_hotspot=is_hs,
                recommended=(not https_active and idx == 0),
                path_prefix="/mobile-cam",
            )
        )

    origin_options.append(
        NetworkOriginOption(
            url=f"http://localhost:{frontend_port}",
            label=f"http://localhost:{frontend_port} · Cable USB (adb reverse)",
            protocol="http",
            is_hotspot=False,
            recommended=(len(ordered_ifaces) == 0),
            path_prefix="/mobile-cam",
        )
    )

    suggested = [opt.url for opt in origin_options]
    campus_warning: str | None = None
    if has_campus_10:
        if has_hotspot:
            campus_warning = (
                "Se detectó una red Wi-Fi institucional (10.x.x.x) que suele bloquear "
                "la conexión directa entre celular y PC. Conecta tu celular al Hotspot "
                "móvil de Windows (192.168.137.1) para emparejar al instante."
            )
        else:
            campus_warning = (
                "Se detectó una red Wi-Fi institucional (10.x.x.x) que suele tener "
                "aislamiento de clientes (AP Isolation). Si el QR no abre en tu celular, "
                "activa Zona con cobertura inalámbrica móvil en Windows o usa cable USB (adb reverse)."
            )

    https_note = (
        "HTTPS local (:8443) activo: al escanear el QR, acepta el certificado local una "
        "sola vez ('Avanzado → Continuar') para transmitir video continuo en vivo sin apps ni cables."
        if https_active
        else (
            "Ejecuta scripts/network/setup_lan_camera.ps1 para activar video continuo por HTTPS (:8443) "
            "y abrir los puertos 3000/8000/8443 en el Firewall de Windows. En HTTP solo funciona captura por foto o USB adb reverse."
        )
    )

    return NetworkInfoResponse(
        lan_ips=lan_ips,
        frontend_port=frontend_port,
        backend_port=backend_port,
        https_port=https_port,
        https_active=https_active,
        suggested_origins=suggested,
        origin_options=origin_options,
        https_recommended_note=https_note,
        campus_wifi_warning=campus_warning,
    )


@router.get("/mobile-cam-live/{camera_id}", response_class=HTMLResponse)
def get_mobile_cam_live_page(
    camera_id: str,
    token: str = Query(default=""),
    worker: VisionWorker = Depends(get_vision_worker),
) -> HTMLResponse:
    effective_token = token.strip()
    if not effective_token or not worker.validate_mobile_token(camera_id, effective_token):
        return HTMLResponse(
            content=(
                "<!DOCTYPE html><html lang='es'><meta charset='utf-8'/>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
                "<body style='background:#050c0a;color:#f8fafc;font-family:system-ui;padding:24px;text-align:center'>"
                "<h2>Enlace QR expirado o inválido</h2>"
                "<p style='color:#94a3b8'>Vuelve al Kiosco EcoVision → Cámaras → Celular (QR) y genera un nuevo código.</p>"
                "</body></html>"
            ),
            status_code=403,
        )
    label = camera_id
    for cam in worker.list_cameras():
        if cam.camera_id == camera_id:
            label = cam.label
            break
    return HTMLResponse(
        content=render_mobile_cam_live_html(camera_id, label, effective_token),
        status_code=200,
    )


@router.post(
    "/api/vision/cameras",
    response_model=CameraSummaryRead,
    status_code=201,
)
def create_vision_camera(
    payload: CameraCreateRequest,
    worker: VisionWorker = Depends(get_vision_worker),
) -> CameraSummaryRead:
    try:
        return worker.add_camera(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch(
    "/api/vision/cameras/{camera_id}",
    response_model=CameraSummaryRead,
)
def patch_vision_camera(
    camera_id: str,
    payload: CameraPatchRequest,
    worker: VisionWorker = Depends(get_vision_worker),
) -> CameraSummaryRead:
    try:
        return worker.update_camera(camera_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete(
    "/api/vision/cameras/{camera_id}",
    response_model=CameraDeleteResponse,
)
def delete_vision_camera(
    camera_id: str,
    worker: VisionWorker = Depends(get_vision_worker),
) -> CameraDeleteResponse:
    try:
        worker.remove_camera(camera_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return CameraDeleteResponse(camera_id=camera_id)


@router.post(
    "/api/vision/cameras/{camera_id}/frame",
    response_model=MobileFrameIngestResponse,
)
async def ingest_mobile_camera_frame(
    camera_id: str,
    request: Request,
    token: str | None = Query(default=None),
    x_camera_token: str | None = Header(default=None),
    worker: VisionWorker = Depends(get_vision_worker),
    settings: Settings = Depends(get_app_settings),
) -> MobileFrameIngestResponse:
    effective_token = (token or "").strip() or (x_camera_token or "").strip()
    # Validate auth, source type, and enabled state BEFORE reading body into RAM
    try:
        worker.check_mobile_ingest_allowed(camera_id, effective_token)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    max_bytes = settings.mobile_frame_max_bytes
    content_length_raw = request.headers.get("content-length")
    if content_length_raw is not None:
        try:
            if int(content_length_raw) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Frame exceeds maximum size limit ({max_bytes} bytes)",
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total_read = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total_read += len(chunk)
        if total_read > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Frame exceeds maximum size limit ({max_bytes} bytes)",
            )
        chunks.append(chunk)
    body = b"".join(chunks)

    try:
        telemetry = await asyncio.to_thread(
            worker.ingest_mobile_frame, camera_id, effective_token, body
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return MobileFrameIngestResponse(
        camera_id=camera_id,
        fps=telemetry.fps,
        state=telemetry.state,
    )


@router.post("/api/vision/mock/scenario", response_model=MockScenarioResponse)
def set_mock_scenario(
    payload: MockScenarioRequest,
    worker: VisionWorker = Depends(get_vision_worker),
) -> MockScenarioResponse:
    try:
        active = worker.set_mock_scenario(
            payload.scenario, camera_id=payload.camera_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail="VISION_MOCK_MODE is disabled; mock scenarios require VISION_MOCK_MODE=true",
        ) from exc

    return MockScenarioResponse(
        scenario=active,
        vision_mode=worker.vision_mode,
        camera_id=payload.camera_id or worker.get_primary_camera_id(),
    )


@router.post("/api/vision/scan-mode", response_model=ScanModeResponse)
def set_vision_scan_mode(
    payload: ScanModeRequest,
    worker: VisionWorker = Depends(get_vision_worker),
) -> ScanModeResponse:
    try:
        active = worker.set_scan_mode(
            payload.scan_mode, camera_id=payload.camera_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ScanModeResponse(
        scan_mode=active,
        vision_mode=worker.vision_mode,
        camera_id=payload.camera_id or worker.get_primary_camera_id(),
    )


def _build_mjpeg_response(
    request: Request,
    worker: VisionWorker,
    *,
    camera_id: str | None,
    max_frames: int | None,
) -> StreamingResponse:
    # Fail fast with 404 when an explicit camera_id does not exist
    if camera_id is not None:
        try:
            _ = worker.get_latest_jpeg(camera_id=camera_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    stream_fps = max(10, min(30, int(request.app.state.settings.stream_fps)))
    delay = 1.0 / float(stream_fps)

    async def frame_generator() -> AsyncIterator[bytes]:
        sent = 0
        last_sent_seq = -999
        last_sent_at = 0.0
        try:
            while True:
                tick_start = asyncio.get_running_loop().time()
                if await request.is_disconnected():
                    break
                try:
                    jpeg, seq = await asyncio.to_thread(
                        worker.get_latest_jpeg_with_seq, camera_id
                    )
                except KeyError:
                    break
                now = asyncio.get_running_loop().time()
                should_send = bool(jpeg) and (
                    sent == 0
                    or seq != last_sent_seq
                    or (now - last_sent_at) >= 0.5
                )
                if should_send:
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                        + jpeg
                        + b"\r\n"
                    )
                    sent += 1
                    last_sent_seq = seq
                    last_sent_at = now
                    if max_frames is not None and sent >= max_frames:
                        break
                elapsed = asyncio.get_running_loop().time() - tick_start
                await asyncio.sleep(max(0.004, delay - elapsed))
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        },
    )


@router.get("/api/vision/stream")
async def stream_mjpeg(
    request: Request,
    camera_id: str | None = Query(default=None),
    max_frames: int | None = Query(default=None, ge=1, le=500),
    worker: VisionWorker = Depends(get_vision_worker),
) -> StreamingResponse:
    return _build_mjpeg_response(
        request, worker, camera_id=camera_id, max_frames=max_frames
    )


@router.get("/api/vision/cameras/{camera_id}/stream")
async def stream_camera_mjpeg(
    camera_id: str,
    request: Request,
    max_frames: int | None = Query(default=None, ge=1, le=500),
    worker: VisionWorker = Depends(get_vision_worker),
) -> StreamingResponse:
    return _build_mjpeg_response(
        request, worker, camera_id=camera_id, max_frames=max_frames
    )


@router.websocket("/ws/camera/ingest/{camera_id}")
async def mobile_camera_ingest_websocket(
    websocket: WebSocket,
    camera_id: str,
    token: str = Query(default=""),
    worker: VisionWorker = Depends(get_vision_worker),
    settings: Settings = Depends(get_app_settings),
) -> None:
    if not worker.validate_mobile_token(camera_id, token):
        await websocket.close(code=4403, reason="Invalid or paused camera")
        return

    await websocket.accept()
    max_bytes = settings.mobile_frame_max_bytes
    logger.info("Mobile camera WS ingest connected (camera_id=%s)", camera_id)
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            raw_bytes = message.get("bytes")
            if raw_bytes is None:
                continue
            if len(raw_bytes) > max_bytes:
                await websocket.send_json(
                    {
                        "type": "error",
                        "camera_id": camera_id,
                        "detail": f"Frame exceeds maximum size limit ({max_bytes} bytes)",
                    }
                )
                continue
            try:
                telemetry = await asyncio.to_thread(
                    worker.ingest_mobile_frame, camera_id, token, raw_bytes
                )
                await websocket.send_json(
                    {
                        "type": "ack",
                        "camera_id": camera_id,
                        "fps": telemetry.fps,
                        "state": telemetry.state,
                        "timestamp": utc_iso_now(),
                    }
                )
            except ValueError as exc:
                await websocket.send_json(
                    {
                        "type": "error",
                        "camera_id": camera_id,
                        "detail": str(exc),
                    }
                )
            except RuntimeError:
                await websocket.close(code=4409, reason="Camera paused")
                break
            except (KeyError, PermissionError):
                await websocket.close(code=4403, reason="Camera unavailable")
                break
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("Mobile camera WS ingest ended (%s): %s", camera_id, exc)


@router.websocket("/ws/kiosk")
async def kiosk_websocket(
    websocket: WebSocket,
    worker: VisionWorker = Depends(get_vision_worker),
    ws_manager: ConnectionManager = Depends(get_ws_manager),
) -> None:
    await ws_manager.connect_kiosk(websocket)
    try:
        # Hydrate primary camera telemetry first (backward compatible), then secondary cameras and roster
        primary_initial = worker.get_latest_telemetry()
        await websocket.send_json(primary_initial.model_dump())
        for initial in worker.get_all_latest_telemetry():
            if initial.camera_id != primary_initial.camera_id:
                await websocket.send_json(initial.model_dump())
        await websocket.send_json(
            {
                "type": "cameras_updated",
                "cameras": [cam.model_dump() for cam in worker.list_cameras()],
                "primary_camera_id": worker.get_primary_camera_id(),
                "timestamp": utc_iso_now(),
            }
        )

        while True:
            raw_msg: Any = await websocket.receive_json()
            if not isinstance(raw_msg, dict):
                continue
            msg_type = raw_msg.get("type")

            if msg_type == "ping":
                await websocket.send_json(
                    {"type": "pong", "timestamp": utc_iso_now()}
                )
            elif msg_type == "set_team":
                team_code = raw_msg.get("team_code")
                if isinstance(team_code, str) and team_code.strip():
                    worker.set_active_team(team_code)
            elif msg_type == "set_scan_mode":
                mode_raw = raw_msg.get("scan_mode")
                cam_id = raw_msg.get("camera_id")
                try:
                    req = ScanModeRequest(
                        scan_mode=mode_raw,
                        camera_id=cam_id if isinstance(cam_id, str) else None,
                    )
                    worker.set_scan_mode(req.scan_mode, camera_id=req.camera_id)
                except (ValidationError, KeyError) as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error_code": "INVALID_SCAN_MODE",
                            "detail": str(exc),
                        }
                    )
            elif msg_type == "set_mock_scenario":
                scenario_raw = raw_msg.get("scenario")
                cam_id = raw_msg.get("camera_id")
                try:
                    req = MockScenarioRequest(
                        scenario=scenario_raw,
                        camera_id=cam_id if isinstance(cam_id, str) else None,
                    )
                    worker.set_mock_scenario(
                        req.scenario, camera_id=req.camera_id
                    )
                except (ValidationError, RuntimeError, KeyError) as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error_code": "INVALID_MOCK_SCENARIO",
                            "detail": str(exc),
                        }
                    )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("Kiosk WS loop ended: %s", exc)
    finally:
        ws_manager.disconnect_kiosk(websocket)
