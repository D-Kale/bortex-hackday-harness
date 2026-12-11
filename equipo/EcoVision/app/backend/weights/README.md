# Pesos Locales de Visión Edge AI (`backend/weights/`)

> **Regla 13:** Todos los archivos de pesos (`*.pt`, `*.onnx`, `*.pth`, `*.engine`) están excluidos de Git en `.gitignore`. Nunca subas pesos binarios al repositorio.

## Convención de Archivos

| Archivo | Perfil en `waste_rules.json` | Modo reportado en `/api/health` | Uso |
| :--- | :--- | :--- | :--- |
| `ecovision_5c.onnx` | `ecovision_custom_5c` | `yolo_onnx` | **Objetivo recomendado de producción/demo:** Modelo fine-tuned de 5 clases exportado a ONNX Runtime CPU (`imgsz=416`). |
| `ecovision_5c.pt` | `ecovision_custom_5c` | `yolo_cpu` | Pesos PyTorch del modelo fine-tuned antes de exportar a ONNX. |
| `yolov8n.pt` | `coco_fallback` | `coco_fallback` | Baseline ligero (~6 MB) usado automáticamente cuando no existe aún `ecovision_5c.onnx`/`.pt` y para benchmark CPU. |
| `yolov8n.onnx` | `coco_fallback` | `yolo_onnx` (benchmark) | Exportación ONNX del baseline para comparar latencia PyTorch vs ONNX Runtime en CPU. |

## Exportación a ONNX CPU
```powershell
.\backend\.venv\Scripts\python.exe scripts\vision\export_onnx.py --weights backend\weights\ecovision_5c.pt --imgsz 416
```
