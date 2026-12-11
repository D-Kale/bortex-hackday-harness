"""Reto 02 entrypoint.

WORK ONLY IN equipo/app/  (the pull request folder).
Bind-mounted as /app. Changing harness files is a failed PR.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MQTT_HOST = os.environ.get("MQTT_HOST", "mosquitto")
MQTT_PORT = os.environ.get("MQTT_PORT", "1883")


def main() -> None:
    print("=" * 56)
    print("  BorTex Reto 02 · workdir =", HERE)
    print("  Bind mount: equipo/app → /app")
    print("  HUD template:", HERE / "static" / "hud.html")
    print("=" * 56)
    print("Stub only. Replace after Gate 0 (three architectures).")
    print(f"Optional MQTT: {MQTT_HOST}:{MQTT_PORT}  (compose --profile mqtt)")
    print("SAFE-STOP until camera + debounce + serial timeouts exist.")
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
