"""Parámetros globales de configuración para NAVAN."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "REBORN"
APP_SUBTITLE = "Escanea, clasifica y transforma — Banda Clasificadora 3D con IA"
APP_VERSION = "2.0.0"

# Rutas del proyecto
BASE_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = BASE_DIR / "models"
WEB_DIR = BASE_DIR / "web"
PAGES_DIR = WEB_DIR / "pages"
STATIC_DIR = WEB_DIR / "static"

# Servidor HTTP / WebSocket
HOST = os.getenv("NAVAN_HOST", "0.0.0.0")
PORT = int(os.getenv("NAVAN_PORT", "8000"))

# Visión Artificial (YOLO-World en CUDA RTX 3050 Ti)
YOLO_MODEL_NAME = os.getenv("NAVAN_MODEL", "yolov8s-worldv2.pt")
YOLO_IMG_SIZE = int(os.getenv("NAVAN_IMGSZ", "480"))
YOLO_CONFIDENCE = float(os.getenv("NAVAN_CONF", "0.24"))
YOLO_IOU = float(os.getenv("NAVAN_IOU", "0.45"))
CLIP_MAX_CROPS = int(os.getenv("NAVAN_CLIP_MAX_CROPS", "2"))
CLIP_CACHE_TTL_SECONDS = float(os.getenv("NAVAN_CLIP_CACHE_TTL", "0.55"))

# Concurrencia multi-dispositivo (hasta 6 teléfonos simultáneos)
MAX_CONCURRENT_PHONES = int(os.getenv("NAVAN_MAX_PHONES", "6"))
DASHBOARD_SEND_TIMEOUT = float(os.getenv("NAVAN_DASHBOARD_TIMEOUT", "1.8"))

# Estabilización automática (evita parpadeos y duplicados)
AUTO_CONFIRM_CONFIDENCE = float(os.getenv("NAVAN_AUTO_CONF", "0.32"))
AUTO_STABLE_FRAMES = int(os.getenv("NAVAN_STABLE_FRAMES", "4"))
AUTO_COOLDOWN_SECONDS = float(os.getenv("NAVAN_COOLDOWN", "3.5"))

# Simulación y sostenibilidad
MAX_BIN_CAPACITY = int(os.getenv("NAVAN_BIN_CAPACITY", "10"))
MAX_HISTORY_ITEMS = 30
PHONE_CHARGE_KWH = 0.015  # ~15 Wh por carga completa de smartphone

# Cloudflare Tunnel
ENABLE_TUNNEL = os.getenv("NAVAN_NO_TUNNEL", "0") != "1"
PUBLIC_URL_OVERRIDE = os.getenv("NAVAN_PUBLIC_URL", "").strip()
