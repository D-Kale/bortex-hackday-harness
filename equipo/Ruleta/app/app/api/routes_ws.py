"""Endpoints WebSocket para sincronización en tiempo real (dashboards + hasta 6 teléfonos simultáneos)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/dashboard")
async def ws_dashboard(websocket: WebSocket) -> None:
    state = websocket.app.state.navan_state
    connections = websocket.app.state.navan_connections

    await connections.connect_dashboard(websocket)
    try:
        await websocket.send_json(
            {
                "type": "init",
                "data": state.snapshot(connections.list_phones()),
            }
        )
        while True:
            msg = await websocket.receive_json()
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        connections.disconnect_dashboard(websocket)


@router.websocket("/ws/phone/{device_id}")
async def ws_phone(websocket: WebSocket, device_id: str) -> None:
    state = websocket.app.state.navan_state
    connections = websocket.app.state.navan_connections
    classifier = websocket.app.state.navan_classifier
    tracker = websocket.app.state.navan_tracker
    detector = websocket.app.state.navan_detector

    custom_name = websocket.query_params.get("name", "")
    session = await connections.connect_phone(device_id, websocket, custom_name=custom_name)

    if session is None:
        await websocket.accept()
        await websocket.send_json(
            {
                "type": "rejected",
                "reason": f"Capacidad máxima alcanzada ({connections.max_phones}/{connections.max_phones} dispositivos activos).",
                "max_phones": connections.max_phones,
            }
        )
        await websocket.close(code=4008)
        return

    asyncio.create_task(
        connections.broadcast_dashboard(
            {
                "type": "phones_update",
                "phones": connections.list_phones(),
                "max_phones": connections.max_phones,
            }
        )
    )

    try:
        await websocket.send_json(
            {
                "type": "connected",
                "device_id": session.device_id,
                "device_name": session.name,
                "detector": state.detector_info,
                "active_phones": connections.active_phone_count(),
                "max_phones": connections.max_phones,
                "next_interval_ms": connections.recommended_interval_ms(),
            }
        )

        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if msg_type == "mode":
                mode = str(msg.get("mode", "manual"))
                connections.update_phone_mode(device_id, mode)
                asyncio.create_task(
                    connections.broadcast_dashboard(
                        {
                            "type": "phones_update",
                            "phones": connections.list_phones(),
                            "max_phones": connections.max_phones,
                        }
                    )
                )
                continue

            if msg_type == "frame":
                mode = str(msg.get("mode", session.mode))
                force_capture = bool(msg.get("capture", False))
                image_b64 = str(msg.get("image", ""))

                response = await classifier.process_phone_frame(
                    device_id=device_id,
                    device_name=session.name,
                    image_b64=image_b64,
                    mode=mode,
                    force_capture=force_capture,
                )
                await websocket.send_json(response)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        connections.disconnect_phone(device_id, websocket=websocket)
        tracker.remove_device(device_id)
        detector.clear_device_cache(device_id)
        asyncio.create_task(
            connections.broadcast_dashboard(
                {
                    "type": "phones_update",
                    "phones": connections.list_phones(),
                    "max_phones": connections.max_phones,
                }
            )
        )
