# Informe de Cierre — Fase 02: Motor de Visión Edge AI y Estabilización Multi-Objeto
## EcoVision (SortData)

> **Fecha de cierre:** 2026-12-09  
> **Plan de referencia:** `Fases de implementacion/02_Motor_de_Vision_Edge_AI/PLAN_FASE_02.md`  
> **Estado de la fase:** COMPLETADA (detenido en espera de aprobación humana expresa para iniciar Fase 03)

---

## 1. Objetivos Establecidos
1. Instalar dependencias de Visión Artificial CPU-only en `backend/.venv` (Python 3.11) respetando el hardware sin GPU (`Intel Core i5-1135G7 / 15.74 GB RAM`).
2. Implementar el tracker multi-objeto por IoU (`MultiObjectStabilizer`) con estabilización continua `1.5s`, tolerancia a parpadeo (`0.40s`), coalescencia multi-objeto (`250ms`), baja confianza (`< 60%`) y bloqueo anti-duplicados (`cooldown 3.0s` + estacionario).
3. Implementar `YOLODetector` (ONNX Runtime CPU / PyTorch CPU / `coco_fallback` transparente) y `MockVisionDetector` (`VISION_MOCK_MODE=true` con 6 escenarios deterministas).
4. Implementar el recortador estricto de privacidad `BoundingBoxCropper` (solo bounding box + máx. 5% de margen, Regla 12).
5. Integrar `VisionWorker` con tasa controlada (`6–8 FPS`, `640x480`), liberación garantizada de cámara (`cap.release()`), `ConnectionManager`, streaming MJPEG (`GET /api/vision/stream`), estado (`GET /api/vision/status`), escenarios mock (`POST /api/vision/mock/scenario`) y canal `WS /ws/kiosk`.
6. Crear scripts reproducibles de dataset, exportación ONNX y benchmark empírico, registrando métricas reales en `ESTRATEGIA_DATASETS_Y_VISION.md`.

---

## 2. Actividades Planificadas y Realizadas

| ID | Actividad | Estado | Evidencia Verificable |
| :--- | :--- | :---: | :--- |
| T2.1 | Dependencias Edge AI CPU (`torch 2.15.0+cpu`, `ultralytics 8.4.231`, `onnxruntime 1.32.0`, `opencv 5.1.0`) y `schemas/vision.py` | **Terminado** | `backend/requirements.txt`, `backend/app/schemas/vision.py`, `backend/app/core/config.py` |
| T2.2 | `MultiObjectStabilizer` (IoU `>= 0.35`, `1.5s`, flicker `0.40s`, coalescencia `250ms`, cooldown `3.0s`) | **Terminado** | `backend/app/vision/tracker.py` + 5 tests unitarios `QA-01..QA-05` en verde |
| T2.3 | `YOLODetector` (ONNX/CPU/fallback) y `MockVisionDetector` (6 escenarios) | **Terminado** | `backend/app/vision/{base.py, yolo_detector.py, mock_detector.py}` + smoke-test `coco_fallback` |
| T2.4 | `BoundingBoxCropper` (privacidad estricta solo bbox) | **Terminado** | `backend/app/vision/cropper.py` + `test_cropper_privacy_strictly_bounds_bbox` |
| T2.5 | `VisionWorker`, `ConnectionManager`, `/api/vision/*`, `WS /ws/kiosk` y `/api/health` en vivo | **Terminado** | `backend/app/vision/worker.py`, `backend/app/api/ws/manager.py`, `backend/app/api/routes/vision.py`, `backend/app/main.py` |
| T2.6 | Scripts `prepare_dataset.py`, `export_onnx.py`, `benchmark_cpu.py`, `weights/README.md` y benchmark real | **Terminado** | `scripts/vision/*`, `backend/weights/yolov8n.onnx` (12.14 MB, gitignored), métricas registradas en `ESTRATEGIA_DATASETS_Y_VISION.md` |
| T2.7 | Suite `pytest`, sincronización tipos TS, informe de cierre y `git push` | **Terminado** | `15 passed` (`0.65s`), `tsc` + `eslint` (`0` errores), sincronizado en `origin/main` |

---

## 3. Funcionalidades Implementadas y Cambios Realizados
- **Motor de Visión (`backend/app/vision/`):**
  - `base.py`: interfaz abstracta `VisionDetector` y protocolo `FrameCapture`.
  - `tracker.py`: `MultiObjectStabilizer` determinista con reloj inyectable, acumulación estricta en frames visibles confiables, tolerancia a parpadeo sin reinicio ni falsas confirmaciones, coalescencia multi-objeto y ordenación izquierda→derecha (`display_index = 1..4`).
  - `cropper.py`: recorte exclusivo del objeto detectado (+ máx. 5% de margen), validación anti-bbox degenerado y prohibición de guardar frames completos.
  - `mock_detector.py`: generador sintético `640x480` con 6 escenarios (`idle`, `single_pet`, `multi_can_napkin`, `low_confidence`, `organic_apple`, `paper_box`).
  - `yolo_detector.py`: control `OMP_NUM_THREADS=4`/`torch.set_num_threads(4)`, carga prioritaria `yolo_onnx` → `yolo_cpu` → `coco_fallback` transparente mapeado vía `waste_rules.json`.
  - `worker.py`: hilo daemon único con *frame dropping*, `CAP_DSHOW` en Windows + fallback `CAP_ANY`, recuperación limpia en `camera_error`, liberación garantizada de cámara en `finally` y hook `on_batch_confirmed` listo para Fase 3.
- **API & WebSockets (`backend/app/api/`):**
  - `ws/manager.py`: `ConnectionManager` thread-safe para `/ws/kiosk` y `/ws/dashboard`.
  - `routes/vision.py`: `GET /api/vision/stream` (MJPEG), `GET /api/vision/status`, `POST /api/vision/mock/scenario` y `WS /ws/kiosk` (`frame_telemetry`, `ping/pong`, `set_team`, `set_mock_scenario`).
  - `frontend/src/types/ecovision.ts`: sincronizados `MockScenarioName`, `VisionStatusRead` y `MockScenarioResponse`.
- **Herramientas reproducibles (`scripts/vision/`):** `prepare_dataset.py`, `export_onnx.py` y `benchmark_cpu.py`.

---

## 4. Problemas y Errores Encontrados (Resueltos)
- **Optimización de instalación PyTorch en Windows sin GPU:** Se instaló explícitamente `torch 2.15.0+cpu` + `torchvision 0.29.2+cpu` (~128 MB) antes de `ultralytics`, evitando descargar >2 GB de binarios CUDA innecesarios.
- **Ajuste de prueba de Fase 1 (`test_health_and_config_endpoints`):** Al integrarse `VisionWorker` con arranque automático en `lifespan` y `VISION_MOCK_MODE=True` en el fixture de pruebas, `/api/health` pasó de `not_initialized` a reportar `vision_mode == "mock"`; se actualizó la aserción correspondiente en `test_rules_and_db.py`.

---

## 5. Problemas que Permanecen sin Resolver / Pendientes No Bloqueantes
- **Modelo fine-tuned de 5 clases (`ecovision_5c.onnx`):** Aún no se ha ejecutado entrenamiento con datasets TACO/TrashNet + fotos locales; la infraestructura de preparación (`prepare_dataset.py`), exportación (`export_onnx.py`) y carga prioritaria (`YOLO_MODEL_PATH`) queda 100% operativa y las filas de mAP en `ESTRATEGIA_DATASETS_Y_VISION.md` permanecen honestamente en `PENDIENTE` (Regla 16).
- **Persistencia en SQLite de lotes confirmados:** Conforme al plan aprobado, `VisionWorker` expone el callback desacoplado `on_batch_confirmed`, que se conectará al servicio transaccional + QR en la Fase 03.

---

## 6. Pruebas Ejecutadas y Resultados Obtenidos

| Prueba / Comando | Tipo | Resultado | Métrica / Evidencia |
| :--- | :--- | :---: | :--- |
| `backend\.venv\Scripts\python.exe -m pytest -v` | Unitaria + Integración WS/MJPEG | **PASS** | `15 passed, 0 failed` en `0.65s` (7 de Fase 1 + 8 nuevos de Fase 2 cubriendo `QA-01..QA-06`, WS/MJPEG y `cap.release()`) |
| `scripts\vision\export_onnx.py --weights backend\weights\yolov8n.pt --imgsz 416` | Exportación ONNX CPU | **PASS** | `backend/weights/yolov8n.onnx` (`12.14 MB`) exportado en `1.5s` |
| `scripts\vision\benchmark_cpu.py` | Benchmark empírico CPU/RAM real | **PASS** | **ONNX CPU:** `p50=27.52 ms`, `p95=31.04 ms`, `36.05 FPS`, `426.1 MB RAM` · **PyTorch CPU:** `p50=32.59 ms`, `p95=37.41 ms`, `30.24 FPS`, `369.4 MB RAM` · **Mock:** `p50=1.75 ms`, `514.05 FPS`, `50.1 MB RAM` |
| Smoke-test `YOLODetector` + Webcam integrada (`cv2.CAP_DSHOW`) | Integración Hardware Local | **PASS** | `mode_name='coco_fallback'`; webcam `opened=True, read_ok=True, shape=(480, 640, 3)` y liberada limpiamente |
| `npx tsc --noEmit` + `npm run lint` (`frontend/`) | Regresión tipos compartidos | **PASS** | `0` errores, `0` warnings |

---

## 7. Decisiones Técnicas Tomadas y Desviaciones Respecto al Plan
- Confirmada empíricamente la ventaja de **ONNX Runtime CPU** sobre PyTorch CPU en el `Intel Core i5-1135G7`: **+19.2% más FPS** (`36.05` vs `30.24`) y **-15.3 puntos porcentuales de CPU** en carga sin tope.
- Se añadió parámetro opcional `max_frames` en `GET /api/vision/stream` (por defecto `None` = stream infinito) para permitir pruebas deterministas rápidas de MJPEG en `pytest`.

---

## 8. Control de Versiones y Estado de GitHub (Reglas 2 y 4)
- **Commits atómicos generados en Fase 02:**
  - `e6169c8` — `feat(vision): add Edge AI detectors, 1.5s multi-object stabilizer and privacy cropper`
  - `f1b81da` — `feat(api): expose MJPEG stream, vision status, mock control and /ws/kiosk`
  - `eb35862` — `test(vision): add multi-object stabilizer, cropper privacy and WS/MJPEG tests`
  - `55d9756` — `perf(vision): add dataset mapper, ONNX CPU exporter and real CPU benchmark scripts`
  - Commit documental de cierre de Fase 02 (`docs(phase-02): record real CPU/ONNX benchmarks and Phase 2 closure report`).
- **Higiene `.gitignore`:** Confirmado mediante `git status -u` que `backend/weights/yolov8n.pt`, `backend/weights/yolov8n.onnx`, `backend/data/*.db*` y recortes están 100% excluidos.
- **Estado de GitHub:** Sincronizado en `origin/main` (`https://github.com/eduardoevz/EcoVision`).

---

## 9. Verificación de Criterios de Aceptación (*Definition of Done*)
- [x] `VISION_MOCK_MODE=true` ejecuta el flujo completo sin webcam y pasa todas las pruebas automatizadas.
- [x] Inferencia local en CPU medida empíricamente (`36.05 FPS` ONNX / `30.24 FPS` PyTorch CPU a `imgsz=416`, muy por encima de la meta `>= 6 FPS`) y documentada con evidencia real.
- [x] `cap.release()` verificado tanto en prueba unitaria con capturador espía como con la webcam integrada real.
- [x] Ningún peso `.pt`/`.onnx` ni recorte de imagen rastreado en Git.
- [x] Informe de cierre completo y commits sincronizados en GitHub.

---

## 10. Conclusiones, Riesgos para la Fase 03 y Solicitud de Aprobación
- **Conclusión:** El motor de visión Edge AI corre con holgura sobre CPU estándar, soporta multi-objeto, protege privacidad en *Active Learning* y entrega telemetría y MJPEG en tiempo real con modo fallback determinista.
- **Riesgos principales para la Fase 03 (API Analítica DATA y Reportes ESG):**
  1. Concurrencia de escritura en SQLite entre el callback de `VisionWorker` y peticiones REST del Dashboard → se usará sesión corta transaccional por lote y recálculo determinístico de `bin_states`.
  2. Fuente TTF con soporte UTF-8 (`ó`, `ñ`, `CO₂`) en ReportLab PDF bajo Windows → se verificará en test automatizado de Fase 3.
- **Estado de avance:** Detenido en espera de aprobación humana expresa conforme a las Reglas 5 y 18 para iniciar la **Fase 03: API Analítica DATA y Reportes ESG**.
