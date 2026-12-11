#!/usr/bin/env python3
"""List camera indexes (if OpenCV is installed) and active USB/COM serial ports.

Stdlib for serial discovery. OpenCV is optional.

  python3 cli-tools/cam-check.py
"""

from __future__ import annotations

import glob
import os
import sys
from pathlib import Path


def list_serial_ports() -> list[str]:
    if os.name == "nt":
        try:
            from serial.tools.list_ports import comports  # type: ignore
        except Exception:
            return ["(pyserial not installed; cannot enumerate COM ports)"]
        return sorted(p.device for p in comports())

    patterns = [
        "/dev/ttyUSB*",
        "/dev/ttyACM*",
        "/dev/ttyAMA*",
        "/dev/cu.usbserial*",
        "/dev/cu.usbmodem*",
        "/dev/cu.SLAB_USBtoUART*",
    ]
    found: set[str] = set()
    for pattern in patterns:
        for path in glob.glob(pattern):
            found.add(path)
    return sorted(found)


def list_cameras(max_index: int = 8) -> tuple[list[int], str]:
    try:
        import cv2  # type: ignore
    except Exception:
        return [], "OpenCV not installed — skip camera probe (optional)."

    available: list[int] = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx)
        try:
            if cap is not None and cap.isOpened():
                ok, _ = cap.read()
                if ok or cap.get(cv2.CAP_PROP_FRAME_WIDTH) > 0:
                    available.append(idx)
        finally:
            if cap is not None:
                cap.release()
    return available, "opencv"


def main() -> int:
    print("BorTex cam-check")
    print("----------------")
    cameras, cam_note = list_cameras()
    if cam_note != "opencv":
        print(f"cameras: {cam_note}")
    elif cameras:
        print("cameras: " + ", ".join(str(i) for i in cameras))
    else:
        print("cameras: none opened on indexes 0-7")

    ports = list_serial_ports()
    if not ports:
        print("serial: none matched (/dev/ttyUSB*, /dev/ttyACM*, cu.usb*)")
    else:
        print("serial:")
        for port in ports:
            extra = ""
            path = Path(port)
            if path.exists():
                extra = " (exists)"
            print(f"  - {port}{extra}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        sys.exit(130)
