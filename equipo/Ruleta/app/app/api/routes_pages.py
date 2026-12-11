"""Rutas HTML y endpoints REST de control y QR para NAVAN."""

from __future__ import annotations

import io
from typing import Any

import qrcode
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse

from app.config.settings import PAGES_DIR
from app.config.waste_catalog import BIN_ORDER

router = APIRouter()


@router.get("/", include_in_schema=False)
async def dashboard_page() -> FileResponse:
    return FileResponse(PAGES_DIR / "dashboard.html")


@router.get("/cam", include_in_schema=False)
async def scanner_page() -> FileResponse:
    return FileResponse(PAGES_DIR / "scanner.html")


@router.get("/api/state")
async def get_state(request: Request) -> dict[str, Any]:
    state = request.app.state.navan_state
    connections = request.app.state.navan_connections
    return state.snapshot(connections.list_phones())


@router.get("/api/qr")
async def get_qr(request: Request) -> Response:
    state = request.app.state.navan_state
    target_url = f"{state.public_url}/cam" if state.public_url else f"{state.local_url}/cam"

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1B472B", back_color="#F7F8F3")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(
        content=buf.getvalue(),
        media_type="image/png",
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@router.post("/api/simulate/{category}")
async def simulate_waste(category: str, request: Request) -> dict[str, Any]:
    if category not in BIN_ORDER:
        raise HTTPException(status_code=400, detail=f"Categoría no válida: {category}")
    service = request.app.state.navan_classifier
    event = await service.simulate(category)
    return {"ok": True, "event": event}


@router.post("/api/bins/{bin_id}/empty")
async def empty_bin(bin_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state.navan_state
    connections = request.app.state.navan_connections

    if bin_id == "all":
        state.empty_all_bins()
    elif not state.empty_bin(bin_id):
        raise HTTPException(status_code=400, detail=f"Contenedor no válido: {bin_id}")

    await connections.broadcast_dashboard(
        {
            "type": "state_sync",
            "data": state.snapshot(connections.list_phones()),
        }
    )
    return {"ok": True, "metrics": state.get_metrics()}


@router.post("/api/reset")
async def reset_session(request: Request) -> dict[str, Any]:
    state = request.app.state.navan_state
    connections = request.app.state.navan_connections
    state.reset_session()

    await connections.broadcast_dashboard(
        {
            "type": "state_sync",
            "data": state.snapshot(connections.list_phones()),
        }
    )
    return {"ok": True}
