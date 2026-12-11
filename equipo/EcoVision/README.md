# EcoVision (SortData) — Entrega Oficial Reto 02 · Hackday BorTex 2026

> **Categoría:** Reto 02 — Visión en el Borde, Clasificación Asistida y Analítica DATA  
> **Sede:** Auditorio Central Rubén Darío · UAM, Nicaragua · 11 de diciembre de 2026  
> **Operación:** **100% Local / Offline (Edge AI en CPU estándar, sin GPU, sin APIs en la nube)**

## Qué es EcoVision

**EcoVision (SortData)** convierte cada residuo presentado frente a una estación (o banda transportadora) en una instrucción de separación inclusiva en `< 2 s` y en un dato estructurado de sostenibilidad ESG en tiempo real:

1. **Motor Edge AI Híbrido ONNX (2 Etapas + Cabeza 5C + Deep Few-Shot 768-D):**
   - **Etapa 1 (Localizador):** `YOLO11-Waste` en ONNX Runtime directo (`ecovision_waste_det_256.onnx` / `320.onnx`, licencia MIT) + zona ROI configurable y filtro anti-persona/ropa.
   - **Etapa 2 (Especialista de Materiales):** `SigLIP2 FP32` Dual-Output (`logits` + embedding semántico `768-D`, licencia Apache-2.0) + cabeza especializada `EcoVision5CHead` (`ecovision_5c_head.npz`, `362 KB`, `0.049 ms` en NumPy puro).
   - **Precisión empírica verificada (300 imágenes CC-BY-4.0 inéditas, 0% fuga SHA-256):** **`90.56%`** de precisión en confirmaciones (`>= 60%`), **`89.1%`** accuracy sobre detectados, **`0.8010`** Macro F1 y **`0` falsos positivos** en webcam en reposo (`ADR-007`, `ADR-009`).
   - **Stream MJPEG desacoplado a 24–30 FPS** con caché asíncrona Etapa 2 (`350–450 ms`) y degradación segura encadenada (`hybrid_onnx → open_vocab_onnx → yolo_onnx → coco_fallback → mock / SAFE-STOP`).
2. **Multi-Cámara Concurrente + Celular como Webcam Local (Fase 6 — `ADR-011`):**
   - Hasta 4 cámaras simultáneas (USB/MSMF/Iriun, IP/RTSP con guardia SSRF RFC-1918, y celulares por código QR local sin instalar apps vía HTTPS/WebSocket + fallback HTTP) compartiendo una única sesión ONNX en RAM.
   - Vista Kiosco conmutable entre **1 Cámara Enfocada** y **Mosaico 2×2**.
3. **Gemelo Digital Robótico 3D Offline en Blender 5.2 + Three.js (Fase 7 — `ADR-012`):**
   - Estación clasificadora robótica 6-DOF con banda transportadora motorizada, pórtico de visión multi-cámara y 5 contenedores inteligentes SSOT generada paramétricamente en Blender 5.2 (`blender/output/ecovision_sorting_machine.blend`, `frontend/public/models/ecovision_sorting_machine.glb` de `846.9 KB` y 3 renders de estudio).
   - Visor WebGL offline (`/simulation`) sincronizado en tiempo real con `/ws/kiosk` y `/ws/dashboard`, con cinemática inversa/directa analítica verificada (`error < 1 µm`).
4. **Centro de Inteligencia DATA & ESG + Active Learning HITL (`/dashboard` + `/claim/[token]`):**
   - Equivalencias ambientales EPA, predicción de llenado (`>= 80%` con ETA), decisiones prescriptivas, simulador de escala corporativa (`1 → 25` estaciones), gamificación QR por equipos y exportación **PDF ESG (ReportLab) + CSV BOM** 100% offline.
   - *Active Learning* con privacidad estricta por recorte de *bounding box* (jamás guarda frames completos) y calibración de prototipos `768-D` en `< 0.5 ms` sin reiniciar ONNX.

---

## Estructura de esta Entrega (`equipo/EcoVision/`)

| Carpeta / Archivo | Contenido |
| :--- | :--- |
| [`CHECKLIST.md`](./CHECKLIST.md) | **Paquete del jurado**: Gate 0 (3 arquitecturas), justificación técnica, mediciones reales (`cam-check.py`, benchmark 300 imgs, `pytest`), diseño, hitos y Chaos Engineering. |
| [`diseno/`](./diseno/) | Capturas reales de la aplicación en vivo (`/`, `/kiosk`, `/dashboard`, `/simulation`) + 3 renders de estudio Blender 5.2 + guía visual WCAG. |
| [`app/main.py`](./app/main.py) | Punto de entrada estándar Reto 02 (`python main.py` / `python main.py --mock`). |
| [`app/backend/`](./app/backend/) | API FastAPI, motor de visión Edge AI multi-cámara, SQLite WAL, ReportLab PDF, SSOT `config/waste_rules.json` y suite `pytest` (`65/65` tests). |
| [`app/frontend/`](./app/frontend/) | Next.js 16 + TypeScript + Tailwind 4 + Three.js (`/`, `/kiosk`, `/dashboard`, `/simulation`, `/claim/[token]`, `/mobile-cam/[cameraId]`) y pruebas cinemáticas (`4/4` tests). |
| [`app/blender/`](./app/blender/) | Scripts paramétricos Blender 5.2, escena `.blend` editable y renders PNG. |
| [`app/Documentacion/`](./app/Documentacion/) | Plan Maestro, Arquitectura, `ADR-001` a `ADR-012`, Estrategia de Datasets/Visión, Informes de Fases 0–7, Guión Demo y presentación `EcoVision_Presentacion_Jurado.pptx`. |

> **Nota sobre pesos binarios grandes:** Los archivos `.onnx` / `.pt` (`~404 MB`) y los datasets públicos (`datasets/`) se excluyen intencionalmente del PR para mantener el repositorio ligero y limpio (GitHub `< 100 MB`). La cabeza especializada `ecovision_5c_head.npz` (`362 KB`), los metadatos `.meta.json`, el modelo 3D `.glb` (`847 KB`) y el script offline reproducible `app/scripts/vision/build_precision_models.py` sí están incluidos; sin los `.onnx`, la aplicación degrada de forma segura y transparente (`--mock` o `coco_fallback` / `SAFE-STOP`).

---

## Arranque Rápido Local (Offline)

```powershell
# 1. Backend (Python 3.11 CPU-only)
cd equipo/EcoVision/app/backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Frontend (Node.js 20+)
cd ..\frontend
npm install
npm run build

# 3. Ejecutar todo en 1 comando (modo cámara real o simulador sin webcam)
cd ..
.\scripts\dev\start_local.ps1         # Cámara real
.\scripts\dev\start_local.ps1 -Mock   # Simulador determinístico offline
```

Rutas activas tras iniciar:
- Portal Ejecutivo: `http://localhost:3000/`
- Kiosco en Vivo (Multi-Cámara + HUD): `http://localhost:3000/kiosk`
- Gemelo Robótico 3D: `http://localhost:3000/simulation`
- Dashboard DATA & ESG: `http://localhost:3000/dashboard`
- Salud API: `http://127.0.0.1:8000/api/health`
