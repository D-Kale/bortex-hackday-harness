#!/usr/bin/env python3
"""Punto de entrada Reto 02 (Hackday BorTex 2026) — EcoVision (SortData).

Arranca el servidor FastAPI + motor de visión Edge AI local (ONNX Runtime CPU
de 2 etapas: YOLO11-Waste + SigLIP2 Dual-Output + Cabeza 5C) respetando el
contrato de degradación segura (SAFE-STOP / fallback explícito) cuando no haya
cámara física ni pesos ONNX presentes en el entorno del evaluador.

Uso:
    python main.py                  # Modo cámara real (o fallback controlado)
    python main.py --mock           # Modo simulador determinístico sin cámara
    python main.py --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = APP_ROOT / "backend"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="EcoVision (SortData) — Estación Edge AI de Clasificación de Residuos (Reto 02)"
    )
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Activa VISION_MOCK_MODE=true para demostración offline sin webcam física",
    )
    args = parser.parse_args()

    if args.mock:
        os.environ["VISION_MOCK_MODE"] = "true"

    if not BACKEND_DIR.is_dir():
        print(f"[EcoVision SAFE-STOP] No se encontró {BACKEND_DIR}", file=sys.stderr)
        return 1

    os.chdir(BACKEND_DIR)
    sys.path.insert(0, str(BACKEND_DIR))

    try:
        import uvicorn
    except ImportError:
        print(
            "[EcoVision SAFE-STOP] uvicorn no está instalado en este intérprete.\n"
            "Instala dependencias con: pip install -r backend/requirements.txt",
            file=sys.stderr,
        )
        return 1

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        ws_max_size=16 * 1024 * 1024,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
