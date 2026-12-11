"""
Export a YOLO PyTorch model (.pt) to CPU-optimized ONNX (.onnx) for EcoVision.

Usage:
    backend\\.venv\\Scripts\\python.exe scripts\\vision\\export_onnx.py ^
        --weights backend\\weights\\yolov8n.pt --imgsz 416
"""

from __future__ import annotations

import argparse
from pathlib import Path


def export_model_to_onnx(
    weights_path: Path, imgsz: int = 416, opset: int = 12
) -> Path:
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    from ultralytics import YOLO

    model = YOLO(str(weights_path))
    exported = model.export(
        format="onnx",
        imgsz=imgsz,
        opset=opset,
        simplify=False,
        dynamic=False,
        device="cpu",
    )
    onnx_path = Path(str(exported)).resolve()
    if not onnx_path.exists():
        raise FileNotFoundError(f"Expected ONNX export not found: {onnx_path}")
    return onnx_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export YOLO .pt weights to CPU ONNX format."
    )
    parser.add_argument(
        "--weights",
        type=Path,
        default=Path("backend/weights/yolov8n.pt"),
        help="Path to input .pt model (Ultralytics downloads yolov8n.pt if absent).",
    )
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--opset", type=int, default=12)
    args = parser.parse_args()

    out_path = export_model_to_onnx(
        args.weights, imgsz=args.imgsz, opset=args.opset
    )
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"ONNX_EXPORT_OK: {out_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
