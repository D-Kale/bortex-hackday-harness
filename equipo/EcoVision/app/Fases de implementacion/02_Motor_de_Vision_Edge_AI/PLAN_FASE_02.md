# Plan de Implementación — Fase 02: Motor de Visión Edge AI y Estabilización Multi-Objeto
## EcoVision (SortData)

> **Fase:** 02 de 05  
> **Prerrequisito:** Aprobación humana expresa del informe de cierre de Fase 01  
> **Documentos de referencia:** `ARQUITECTURA_INICIAL.md`, `ESTRATEGIA_DATASETS_Y_VISION.md`, `ADR-002`, `ADR-004`

---

## 1. Identificación y Objetivo de la Fase

- **Nombre:** Motor de Visión Edge AI (YOLO Local + Tracker Multi-Objeto `1.5s` + Streaming Controlado + Mock Mode).
- **Objetivo principal:** Construir el subsistema de Visión Artificial 100% local optimizado para CPU (`Intel Core i5-1135G7 / sin GPU`), con soporte simultáneo multi-objeto, lógica anti-duplicados de `1.5s` + cooldown `3.0s`, manejo de baja confianza (`< 60%`), recorte estricto por bounding box para *Active Learning*, modo simulado determinista (`VISION_MOCK_MODE=true`), stream MJPEG, canal `/ws/kiosk` y benchmark empírico de rendimiento.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### T2.1 — Dependencias de Visión CPU y Contratos de Esquemas
- [ ] Instalar librerías verificadas de visión CPU en `backend/.venv`: `ultralytics`, `opencv-python-headless` (o `opencv-python`), `onnxruntime`, `numpy`, `Pillow`, `psutil`.
- [ ] Configurar límites de hilos CPU en arranque (`OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `torch.set_num_threads(settings.cpu_threads)`).
- [ ] Crear `backend/app/schemas/vision.py` con modelos Pydantic exactos del contrato: `NormalizedBBox`, `RawDetection`, `TrackedDetection`, `FrameTelemetryMessage`, `VisionStatusRead`, `MockScenarioRequest`.

### T2.2 — Tracker Multi-Objeto por IoU, Estabilización `1.5s` y Anti-Duplicados (ADR-004)
- [ ] Implementar `backend/app/vision/tracker.py` (`MultiObjectStabilizer`) con reloj inyectable (`clock: Callable[[], float]`) para pruebas deterministas instantáneas:
  - Emparejamiento voraz por IoU `>= 0.35` (fallback centroide `<= 0.18` misma categoría).
  - Votación mayoritaria de los últimos 5 frames por track para evitar saltos de clase.
  - Tolerancia a parpadeo (*grace period*) de `0.40s`.
  - Detecciones con `confidence < rules.confidence_min (0.60)` quedan en `is_low_confidence=True` sin avanzar estabilización.
  - Al alcanzar `>= 1.5s` continuos, emite lista de tracks confirmados (con ventana de coalescencia `250ms` para multi-objeto simultáneo) y pasa esos tracks a estado `cooldown` (`3.0s` + bloqueo mientras permanezca estacionario).
  - Limita a `max_simultaneous_objects = 4` y asigna `display_index` (`1..4`) ordenado de izquierda a derecha (`bbox.x1`) para coherencia visual en Kiosco.

### T2.3 — Detector Real Edge AI (`YOLODetector`) y Detector Simulado (`MockVisionDetector`)
- [ ] Definir interfaz abstracta `VisionDetector` en `backend/app/vision/base.py`: `detect(frame_bgr: np.ndarray) -> list[RawDetection]`, `mode_name: str`, `close() -> None`.
- [ ] Implementar `backend/app/vision/mock_detector.py`: genera frames sintéticos `640x480` dibujados con OpenCV/Pillow y detecciones reproducibles para los escenarios `idle`, `single_pet`, `multi_can_napkin`, `low_confidence`, `organic_apple`, `paper_box`, permitiendo probar todo el sistema sin webcam (Regla 8).
- [ ] Implementar `backend/app/vision/yolo_detector.py`:
  - Prioriza carga de modelo fine-tuned ONNX (`YOLO_MODEL_PATH`, p. ej. `backend/weights/ecovision_5c.onnx` vía ONNX Runtime CPU) o `.pt` custom.
  - Si no existe aún el peso custom, cae de forma explícita y visible a `coco_fallback` (`yolov8n.pt`) mapeado con `waste_rules.json`, reportándolo honestamente en `GET /api/health` (`vision_mode="coco_fallback"`).
  - Usa `conf=0.30` interno (para capturar casos dudosos `[0.30, 0.60)`), `iou=0.45`, `imgsz=settings.yolo_imgsz` (`416`) y `device="cpu"`.

### T2.4 — Recortador Seguro de Privacidad (`BoundingBoxCropper`)
- [ ] Implementar `backend/app/vision/cropper.py` (`save_bbox_crop(frame_bgr, bbox, output_dir) -> tuple[str, tuple[int, int]]`):
  - Convierte bbox normalizado `[0..1]` a píxeles, añade margen máximo acotado del `5%` recortado a los límites del frame y guarda exclusivamente el recorte del objeto en `backend/data/active_learning/images/crop_YYYYMMDD_<hex8>.jpg` (Regla 12).
  - Garantiza rechazo de bboxes degenerados (`width <= 4px` o `height <= 4px`) y jamás persiste el frame completo.

### T2.5 — Hilo Productor (`VisionWorker`), Liberación Segura de Cámara, MJPEG y `/ws/kiosk`
- [ ] Implementar `backend/app/vision/worker.py` (`VisionWorker`):
  - Hilo dedicado con captura OpenCV (`cv2.CAP_DSHOW` en Windows + resolución `640x480`) o proveedor Mock cuando `VISION_MOCK_MODE=true`.
  - Control estricto de tasa (`TARGET_FPS=8`, intervalo `125ms`) con lectura sin cola acumulada (*frame dropping*).
  - Mantiene en memoria (protegido con `threading.Lock`) el último frame BGR limpio (para crops Active Learning), el último buffer JPEG calidad `70` (para MJPEG) y la última telemetría.
  - Si falla la webcam física en ejecución, reintenta con backoff y reporta `state="camera_error"` sin tumbar FastAPI; al apagarse (`lifespan shutdown`), garantiza `cap.release()` siempre (Regla 10).
- [ ] Implementar `backend/app/api/ws/manager.py` (WebSocket ConnectionManager thread-safe para `/ws/kiosk` y `/ws/dashboard`).
- [ ] Implementar `backend/app/api/routes/vision.py`:
  - `GET /api/vision/stream` (MJPEG streaming throttled).
  - `GET /api/vision/status` (FPS, latencia promedio ms, modo, tracks activos).
  - `POST /api/vision/mock/scenario` (cambio de escenario en modo mock).
  - `WS /ws/kiosk` (envío de `frame_telemetry` y recepción de `ping`, `set_team`, `set_mock_scenario`).
- [ ] Actualizar `GET /api/health` con métricas reales del `VisionWorker`.

### T2.6 — Herramientas Reproducibles de Dataset / Fine-Tuning y Benchmark Empírico
- [ ] Crear `scripts/vision/prepare_dataset.py` (mapeo documentado de anotaciones TACO/TrashNet → 5 clases EcoVision en formato YOLO, sin descargar archivos automáticamente hasta autorización).
- [ ] Crear `scripts/vision/export_onnx.py` (exporta pesos `.pt` → `.onnx` optimizado CPU `imgsz=416`) y `backend/weights/README.md` (instrucciones de ubicación de pesos fuera de Git).
- [ ] Crear y ejecutar `scripts/vision/benchmark_cpu.py`: mide latencia p50/p95, FPS efectivos, CPU% y RAM en la laptop real tanto en `VISION_MOCK_MODE=true` como con `yolov8n` / ONNX CPU (si los pesos están disponibles) y registra los resultados reales en `Documentacion/02_Datasets_y_Vision/ESTRATEGIA_DATASETS_Y_VISION.md` (Regla 16).

### T2.7 — Pruebas, Documentación y Cierre de Fase 2
- [ ] Escribir y ejecutar `backend/tests/test_tracker_and_vision.py`.
- [ ] Registrar métricas reales en `ESTRATEGIA_DATASETS_Y_VISION.md` y generar `Documentacion/05_Informes_de_Fases/INFORME_FASE_02.md`.
- [ ] Commits atómicos + `git push` y esperar aprobación para Fase 3.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Backend:**
  - `backend/app/schemas/vision.py`
  - `backend/app/vision/{base.py, tracker.py, mock_detector.py, yolo_detector.py, cropper.py, worker.py}`
  - `backend/app/api/ws/manager.py`
  - `backend/app/api/routes/vision.py`
  - `backend/app/api/routes/health.py` (actualización)
  - `backend/app/main.py` (integración `VisionWorker` en `lifespan` y router WS/vision)
  - `backend/weights/README.md`
  - `backend/tests/test_tracker_and_vision.py`
- **Scripts:** `scripts/vision/{prepare_dataset.py, export_onnx.py, benchmark_cpu.py}`
- **Endpoints entregados:** `GET /api/vision/stream`, `GET /api/vision/status`, `POST /api/vision/mock/scenario`, `WS /ws/kiosk`

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

### Pruebas Obligatorias (`pytest`)
1. `test_stabilizer_rejects_short_detection_under_1_5s`: exposición de `1.4s` produce `0` confirmaciones (QA-01).
2. `test_stabilizer_confirms_once_and_enforces_cooldown`: exposición continua de `4.0s` produce exactamente `1` confirmación (QA-02).
3. `test_stabilizer_tolerates_brief_flicker`: pérdida de 1–2 frames (`0.25s`) no reinicia la estabilización (QA-03).
4. `test_stabilizer_multi_object_batch`: dos objetos simultáneos (`metal_cans` + `non_recyclable`) producen 1 lote con 2 detecciones ordenadas por `display_index` (QA-04).
5. `test_low_confidence_never_auto_confirms`: objeto con `conf = 0.52` durante `3.0s` permanece en `low_confidence` y produce `0` confirmaciones (QA-05).
6. `test_cropper_privacy_strictly_bounds_bbox`: verifica que la imagen recortada en disco tiene tamaño cercano al bbox y es estrictamente menor que el frame `640x480` completo (QA-06).
7. `test_mock_vision_ws_kiosk_and_mjpeg_stream`: conecta cliente `TestClient` a `WS /ws/kiosk`, cambia escenario vía `POST /api/vision/mock/scenario`, recibe `frame_telemetry` válido y verifica encabezado `multipart/x-mixed-replace` en `GET /api/vision/stream`.
8. `test_camera_resource_released_on_shutdown`: verifica que al detener `VisionWorker` se invoca `release()` del capturador.

### Criterios de Aceptación
- [ ] `VISION_MOCK_MODE=true` ejecuta el flujo completo sin webcam y pasa todas las pruebas automatizadas.
- [ ] Inferencia local en CPU medida empíricamente (`>= 6 FPS` objetivo en `640x480`, resultados reales documentados).
- [ ] `cap.release()` verificado al apagar el servidor; cero fugas de hilos o cámara bloqueada.
- [ ] Ningún peso `.pt`/`.onnx` ni recorte de imagen se rastrea en Git.
- [ ] Informe de cierre de Fase 2 completo y commits sincronizados.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Impacto | Plan de Contingencia |
| :--- | :---: | :--- |
| Latencia > 160 ms en PyTorch CPU en i5-1135G7 | Alto | Exportar a ONNX Runtime CPU (`scripts/vision/export_onnx.py`) con `imgsz=416` y reducir `TARGET_FPS` a `6`. |
| Webcam USB ocupada por otra app o fallo de driver en Windows | Medio | Abrir con `cv2.CAP_DSHOW` como prioridad y fallback a `cv2.CAP_ANY`; si falla, emitir `camera_error` limpio y permitir activar `VISION_MOCK_MODE=true`. |
| Dataset fine-tuned aún en preparación al cerrar Fase 2 | Medio | Dejar completamente operativa la arquitectura de carga de `ecovision_5c.onnx` + `prepare_dataset.py` + `export_onnx.py`, validar con `coco_fallback` + `VISION_MOCK_MODE` y documentar la carga de pesos entrenados como hito trazable sin bloquear Fase 3. |
