"""Punto de entrada principal de NAVAN.

Ejecutar con:
    python main.py
"""

from __future__ import annotations

import threading
import time
import webbrowser

import uvicorn

from app.config.settings import APP_NAME, HOST, PORT


def _open_browser_later(url: str) -> None:
    time.sleep(1.8)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main() -> None:
    dashboard_url = f"http://localhost:{PORT}"
    print("=" * 62)
    print(f"  {APP_NAME} — Escanea, clasifica y transforma (Banda 3D + IA)")
    print(f"  Panel Laptop 3D : {dashboard_url}")
    print(f"  Escáner Móvil   : Se abrirá vía Cloudflare Tunnel (QR en pantalla)")
    print("=" * 62)

    threading.Thread(target=_open_browser_later, args=(dashboard_url,), daemon=True).start()
    uvicorn.run("app.server:app", host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
