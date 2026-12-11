# Entrega — Equipo EcoVision (SortData) — Reto 02

> Paquete oficial del jurado — Hackday BorTex 2026 (Noxxity × Boreal Labs · UAM, Nicaragua).
> Entrega: **viernes 11 de diciembre, 14:00** · Pitches 14:15 · UAM.

| Campo | Valor bloqueado por setup |
|-------|---------------------------|
| Equipo | **EcoVision (SortData)** |
| Reto | **02** — Visión en el borde, clasificación asistida y analítica DATA |
| Código | `equipo/EcoVision/app/` (`main.py` + `backend/` + `frontend/` + `blender/`) |
| Compose profiles | `—` (sin MQTT; WebSockets + serial directo / Gemelo 3D local) |
| Bench | `n/a` (Reto 02 — medido con `cam-check.py`, `benchmark_cpu.py` y `evaluate_precision.py`) |
| Diseño | `equipo/EcoVision/diseno/` |
| PR | **solo** `equipo/` — verificado con `python3 cli-tools/pr-guard.py` |

Marquen `[x]` solo con evidencia. Cada check abajo apunta a un archivo o medición verificable.

---

## 1. Gate 0 — tres arquitecturas (obligatorio antes de codear)

Evaluamos tres arquitecturas reales antes de escribir código (`Documentacion/04_Decisiones_Tecnicas/ADR-001` y `ADR-007`):

| Opción | En una frase | RAM (laptop sin GPU) | Latencia | Complejidad | ¿Qué muere primero? |
|--------|--------------|----------------------|----------|-------------|---------------------|
| **A — OpenCV clásico / `yolov8n` COCO puro** | Heurísticas de color/contorno o detector genérico COCO de 80 clases en CPU | ~370 MB | ~32.6 ms/frame (~30 FPS) | Baja (1 proceso) | **La precisión real:** en benchmark sobre 300 imágenes CC-BY-4.0 logró solo `25.7%` detección, `12.3%` accuracy global y `0/60` en latas/metal; altamente frágil a cambios de iluminación y fondo. |
| **B — Microservicios + Broker MQTT (`Mosquitto`) + Cloud Vision API** | Visión separada publicando en MQTT hacia servicios externos / inferencia cloud | ~1.8–2.4 GB (contenedores + broker + red) | 350–1,200 ms (red + hop MQTT) | Alta (broker, red, reconexiones, múltiples procesos) | **La conectividad y el tiempo del Hackday:** falla al caerse el Wi-Fi del recinto, agrega un dominio de fallo extra (caída del broker Mosquitto) y expone video de personas a terceros. |
| **C (la elegida) — Monolito Edge AI Local ONNX 2 Etapas + Cabeza 5C + Estabilizador Temporal + Gemelo 3D** | FastAPI + `YOLO11-Waste` ONNX (`256/320px`) + `SigLIP2 FP32` Dual-Output con caché asíncrona (`350–450 ms`) + Cabeza 5C (`0.049 ms`) + SQLite WAL + WebSockets directos a Kiosco y Gemelo Robótico 3D | ~1.22 GB (`hybrid_onnx` completo) / ~50 MB (`mock`) | `24–30 FPS` video MJPEG desacoplado; `47.9–104.9 ms` reposo (`0` FP); `134 ms` con objeto en caché; `0.049 ms` cabeza 5C | Media y contenida (1 backend Python + 1 frontend Next.js, 0 brokers, 0 cloud) | **CPU sostenida bajo >4 cámaras simultáneas**, mitigado mediante planificación *round-robin* acotada (`MAX_ACTIVE_CAMERAS=4`), `OMP_NUM_THREADS=4`, 1 sola sesión ONNX compartida en RAM y tope de `30 FPS` en WebGL. |

**Por qué no las otras dos:**

> Descartamos la **Opción A** porque las heurísticas OpenCV y el baseline `yolov8n` COCO (`ADR-007`) fallaron empíricamente al no distinguir latas de aluminio (`0/60`), cartón, ni contaminantes no reciclables (`Macro F1 = 0.181`), convirtiendo el sistema en un demo poco fiable para datos ESG reales.
> Descartamos la **Opción B** porque agregar un broker MQTT externo o llamadas a la nube introduce un punto adicional de fallo en un entorno sin internet garantizado (auditorio UAM), viola la privacidad física al subir frames de personas y dispara la latencia por encima de la meta `< 2 s`.
> La **Opción C** resuelve ambos problemas: mantiene una única sesión ONNX compartida en CPU local, separa el stream de video (`24–30 FPS`) de la inferencia pesada (Etapa 2 asíncrona), exige estabilización temporal antes de confirmar y degrada limpiamente (`hybrid_onnx → open_vocab_onnx → yolo_onnx → coco_fallback → mock / SAFE-STOP`) sin colgar el proceso.

---

## 2. Por qué este camino (y no el más fácil)

Setup eligió: **ONNX en CPU + debounce temporal (`N` frames) · serial directo / WebSocket local (sin MQTT)**.

- **Problema de negocio que resolvemos:** En plantas y campus universitarios, más del 40% del material reciclable se pierde por contaminación cruzada en el punto de descarte y las organizaciones carecen de telemetría real para reportes ESG y rutas de recolección por llenado. EcoVision asiste al usuario en `< 2 s` con accesibilidad inclusiva (color + forma WCAG + voz) y transforma cada descarte validado en analítica prescriptiva y actuación robótica 3D sincronizada.
- **Hipótesis que podemos falsar con un dataset o una cámara:** *"Un pipeline híbrido ONNX de 2 etapas + cabeza 5C en CPU estándar sin GPU puede superar el 85% de precisión en confirmaciones (`>= 60%`) sobre residuos reales nunca vistos, con `0` falsos positivos en cámara en reposo y `< 2 s` de respuesta."* — **Medido y verificado** sobre 300 imágenes CC-BY-4.0 estrictamente disjuntas (`0%` fuga SHA-256): **`90.56%`** de precisión confirmada (`ADR-009`) y **`0` FP** en reposo.
- **Qué sería "hacer trampa de vibe coding" en este reto y cómo lo evitamos:** (1) Inventar métricas de precisión o maquillar un detector COCO que solo reconoce botellas → evitado con evaluación reproducible (`scripts/vision/evaluate_precision.py`) y 12 ADRs documentando modelos descartados (como `SigLIP2 INT8`, rechazado por caer a `40%` recall en plástico). (2) Mezclar datos demo con reales → evitado con bandera `is_demo` en SQLite y badge transparente `Solo Datos Reales / Incluye datos Demo` (`DataScopeBadge`). (3) Disparar acciones en un solo frame ruidoso → evitado con estabilizador multi-objeto + ROI + filtro anti-persona/rostro.
- **Trade-off que aceptamos (qué no hacemos a propósito):** No desplegamos Mosquitto/MQTT ni inferencia en nube, ni entrenamos modelos en la laptop durante el Hackday. Aceptamos una taxonomía cerrada y auditable de **5 categorías SSOT** (`waste_rules.json`) y que las equivalencias ambientales (peso, CO₂, agua, valor MXN) sean estimaciones configurables basadas en factores públicos EPA WARM declaradas explícitamente en la UI y en el PDF ESG.

---

## 3. Cómo justificamos que terminamos

| Evidencia | Valor | Dónde se ve |
|-----------|-------|-------------|
| `python3 cli-tools/cam-check.py` (índice cámara + serial) | `cameras: 0, 1` · `serial: (pyserial not installed; cannot enumerate COM ports)` | Salida real capturada en host Windows el 2026-12-11 (ver bloque abajo) |
| Debounce `N =` | `min_stable_frames = 4` + `stabilization_seconds = 0.65 s` + `dedup_cooldown_seconds = 2.0 s` + `post_confirm_hold_seconds = 1.8 s` | `equipo/EcoVision/app/backend/config/waste_rules.json` y `backend/app/vision/tracker.py` |
| SAFE-STOP si no hay cámara | Estado explícito `camera_error` (cero actuaciones espurias), reconexión con backoff acotado y cambio transparente a `--mock` | `backend/app/vision/camera_sources.py`, `worker.py` y badge de estado en `/kiosk` |
| Timeout / no bloqueo del loop | Timeouts de apertura/lectura de `3.0 s` en streams IP, `join_timeout_s = 1.5 s`, lectura de cámara en hilo productor separado con *1-slot frame dropping* | `backend/app/vision/camera_sources.py` (`OpenCVCameraGrabber`, `MobilePushGrabber`) |
| FPS / ms por frame en CPU | Stream MJPEG desacoplado **`24–30 FPS`**; `hybrid_onnx` reposo **`47.9 ms`** (i5-12450H, `imgsz=256`) / `74–105 ms` (i5-1135G7, `imgsz=320`); con objeto en caché asíncrona **`6.6–12 FPS`**; Cabeza 5C **`0.049 ms`** | `Documentacion/02_Datasets_y_Vision/ESTRATEGIA_DATASETS_Y_VISION.md`, `ADR-007`, `ADR-009`, `INFORME_FASE_06.md` |
| Precisión empírica (300 imágenes inéditas CC-BY-4.0) | **`90.56%`** precisión confirmados (`>= 60%`), **`89.1%`** accuracy sobre detectados, **`0.8010`** Macro F1, **`0`** FP en webcam en reposo; Deep Few-Shot 768-D **`95.2%`** recall bajo cambios de luz (`4.4×`–`5.0×` vs HSV) | `Documentacion/04_Decisiones_Tecnicas/ADR-009_Embeddings_Deep_FewShot_y_Cabeza_5C_EcoVision.md` |
| Suites de pruebas automatizadas | **`65/65 pytest`** en verde (`0` skipped) + **`4/4 npm test`** (cinemática IK/FK `< 1 µm`) + `tsc --noEmit` (`0` err) + `eslint` (`0` err) + `next build` (`9/9` rutas) | `backend/tests/`, `frontend/src/lib/robotKinematics.test.mjs`, `INFORME_FASE_07.md` |

Salida real de `cli-tools/cam-check.py` en la máquina de demostración:

```text
BorTex cam-check
----------------
cameras: 0, 1
serial:
  - (pyserial not installed; cannot enumerate COM ports)
```

- [x] Código **solo** en `equipo/EcoVision/app/` (`main.py` es la entrada estándar + backend/frontend/blender completos)
- [x] El stub ya no es el programa (sistema completo end-to-end funcional en vivo)
- [x] Sesión ONNX creada **una vez** y compartida entre hasta 4 cámaras (`VisionWorker`); pesos ausentes → degradación segura encadenada / `SAFE-STOP`, nunca *crash-loop* (`ADR-007`, `backend/app/vision/yolo_detector.py`)

---

## 4. Interfaces y diseño (archivos en `equipo/EcoVision/diseno/`)

Sistema **EcoVision Dual Glass v2.0** 100% offline (CSS puro, sin fuentes externas) + accesibilidad inclusiva WCAG AA/AAA (cada categoría combina color + forma geométrica única: `●` PET, `▲` Metal, `■` Papel/Cartón, `⬡` Orgánico, `◆` No Reciclable + guía por voz en español).

| Entregable | Archivo | Por qué existe |
|------------|---------|----------------|
| Portal Ejecutivo `/` | `equipo/EcoVision/diseno/01-portal-home.png` | Lanzador principal con métricas 24h, estado del motor IA local y acceso a Kiosco, Dashboard y Robot 3D |
| HUD Kiosco (detección PET + bbox + instrucción WCAG) | `equipo/EcoVision/diseno/02-kiosco-hud-pet.png` | Muestra bounding box HUD, estabilización, contenedor azul + círculo `●`, peso/CO₂ y banner `+Eco-Puntos` |
| HUD Kiosco Multi-Objeto (contaminación evitada) | `equipo/EcoVision/diseno/03-kiosco-multiobjeto.png` | Demuestra clasificación simultánea (`#1 Metal ▲` + `#2 No Reciclable ◆`) interceptando contaminación cruzada |
| Centro de Inteligencia DATA & ESG (`/dashboard`) | `equipo/EcoVision/diseno/04-dashboard-data-esg.png` | KPIs, equivalencias EPA, alertas de llenado `>=80%` con ETA, decisiones prescriptivas, simulador 1–25 estaciones y PDF ESG 1 clic |
| Gemelo Digital Robótico 3D (`/simulation`) | `equipo/EcoVision/diseno/05-gemelo-robotico-3d.png` | Visor WebGL Three.js offline sincronizado por WebSocket con telemetría en vivo `J1..J6` y apertura de pinza |
| Renders de Estudio Blender 5.2 (3 vistas) | `equipo/EcoVision/diseno/06-render-maquina-isometrica.png`, `07-render-maquina-frontal.png`, `08-render-brazo-6dof.png` | Evidencia del diseño mecánico paramétrico 6-DOF con banda transportadora de 16 listones, pórtico de visión y 5 contenedores inteligentes |
| Badges `LIVE / DEGRADED / SAFE-STOP` + `NO-CAMERA` | `frontend/src/components/shared/ConnectionBadge.tsx`, `VideoOverlayCanvas.tsx` | Exponen de forma textual (no solo por color) el estado de conexión, modo de motor activo (`hybrid_onnx` / `mock`) y error de cámara |

- [x] Al menos una captura del HUD en `equipo/EcoVision/diseno/` (incluye **5 capturas reales en vivo** + **3 renders 3D de estudio** + `diseno/README.md`)

---

## 5. Hitos de ingeniería

| Hito | ¿Lo hicimos? | Dónde | Por qué | Evidencia |
|------|--------------|-------|---------|-----------|
| Debounce temporal `N` frames + anti-duplicados | [x] | `app/backend/app/vision/tracker.py` | Evita disparos espurios por parpadeo de luz o mano pasando frente al lente | `min_stable_frames=4`, `0.65s` estabilización, `2.0s` cooldown + tests `pytest` en verde |
| Inferencia CPU ONNX (2 etapas + cabeza 5C) | [x] | `app/backend/app/vision/yolo_detector.py`, `material_classifier.py`, `ecovision_5c_head.py` | Precisión industrial 100% offline en CPU sin GPU | `90.56%` precisión en 300 imgs reales (`ADR-009`), `0` FP en webcam |
| Multi-cámara concurrente + celular QR local | [x] | `app/backend/app/vision/camera_sources.py`, `worker.py`, `CameraManagerModal.tsx`, `mobile-cam/[cameraId]/page.tsx` | Escala hasta 4 cámaras (USB/MSMF/Iriun, IP/RTSP con guardia SSRF y celular por QR sin apps) compartiendo 1 sesión ONNX | `15` tests en `test_multicamera_and_mobile.py` + `62/62` `pytest` (`INFORME_FASE_06.md`) |
| Fixture / modo determinístico si no hay cámara | [x] | `app/backend/app/vision/mock_detector.py`, `camera_sources.py` (`MockCameraGrabber`) | Garantiza demo reproducible 100% offline aunque falle la webcam del recinto | `start_local.ps1 -Mock` + selector de 6 escenarios en `/kiosk` |
| Active Learning HITL con privacidad estricta + 768-D | [x] | `app/backend/app/vision/cropper.py`, `prototype_memory.py`, `active_learning_service.py` | Calibra errores en `< 0.5 ms` sin reiniciar ONNX y sin guardar nunca rostros ni frames completos | Recorte exclusivo por bbox + `95.2%` recall bajo perturbaciones (`ADR-009`) |
| Gemelo Digital Robótico 3D (Blender 5.2 + Three.js) | [x] | `app/blender/`, `app/frontend/src/app/simulation/page.tsx`, `robotKinematics.ts` | Demuestra la integración mecatrónica completa 6-DOF sincronizada por WebSocket en tiempo real | `.glb` `846.9 KB`, `4/4` tests IK/FK (`< 1 µm`), `65/65 pytest` (`INFORME_FASE_07.md`) |
| Analítica DATA + Reporte ESG PDF/CSV 1 clic | [x] | `app/backend/app/services/analytics_service.py`, `report_service.py`, `frontend/src/app/dashboard/page.tsx` | Convierte clasificaciones en valor de negocio ESG auditable offline | PDF ReportLab con gráficas + CSV UTF-8 BOM + filtro Real vs Demo |

---

## 6. Chaos (mínimo tres)

| Fallo | Qué hace el sistema | Dónde se ve |
|-------|---------------------|-------------|
| **Se desenchufa la cámara USB (`/dev/video0` / índice 0)** | `OpenCVCameraGrabber` detecta fallos consecutivos de lectura, libera el handle de forma segura en su único hilo propietario, emite estado `camera_error` (**fail-closed: cero confirmaciones ni actuaciones**), limpia telemetría vieja e intenta reabrir con backoff acotado; el usuario puede cambiar a cámara móvil QR o modo `--mock`. | `backend/app/vision/camera_sources.py` (`_reader_loop`), `test_opencv_grabber_stop_does_not_release_blocked_read_and_clears_stale_frame`, HUD `VideoOverlayCanvas.tsx` |
| **Un frame falso positivo (mano, rostro, camisa o destello de luz)** | (1) Filtro de zona ROI + rechazo facial/piel (`skin_rejection_max_ratio=0.62`, `face_rejection_enabled=true`) + rechazo de torso y ropa (`stage2_ignore_classes=["clothes","shoes"]`). (2) Requiere `>= 4` frames estables (`0.65 s`) con confianza `>= 0.60`. Si cae en `[0.34, 0.60)`, no recicla a ciegas: muestra `UncertaintyCard` para redirigir a No Reciclable o corregir. | `backend/app/vision/roi_and_filters.py`, `tracker.py`, `UncertaintyCard.tsx`, verificado con `0` FP en reposo (`ADR-007`, `ADR-008`) |
| **Faltan pesos ONNX o se cae el Wi-Fi / internet** | La app jamás hace `pip install` ni descarga modelos en vivo. Si faltan pesos `.onnx`, degrada de forma explícita y controlada (`hybrid_onnx → open_vocab_onnx → yolo_onnx → coco_fallback → mock`), reportándolo en `GET /api/health` y en `ConnectionBadge`. El PDF (ReportLab), QR (`qrcode.react`), fuentes CSS y modelo 3D `.glb` son 100% locales. | `backend/app/vision/yolo_detector.py`, `api/routes/health.py`, `ConnectionBadge.tsx` |
| **Stream IP colgado o intento SSRF (`file://`, IP pública, metadata `169.254.x.x`)** | `validate_local_stream_url` rechaza protocolos/IPs no RFC-1918 antes de abrir OpenCV (`HTTP 400`). Los streams IP LAN operan con timeouts acotados (`3.0 s`) y buffer 1-slot para que una cámara lenta jamás congele el bucle de las demás cámaras ni el event loop FastAPI. | `backend/app/vision/camera_sources.py` (`validate_local_stream_url`), `test_multicamera_and_mobile.py` |
| **Corte de energía / cierre abrupto durante escrituras** | SQLite configurado en modo **WAL** (`Write-Ahead Logging`) con claves foráneas activas y recálculo idempotente de capacidad de contenedores; los eventos ya confirmados persisten en disco sin corrupción y la cola de simulación 3D se re-sincroniza automáticamente al reconectar WebSockets. | `backend/app/db/session.py`, `simulation/page.tsx` (`ReconnectingWebSocket`) |

---

## 7. Espacio del jurado (no llenen esto)

| Criterio | 0–5 | Nota |
|----------|-----|------|
| Gate 0 real (tres opciones, no teatro) | | |
| Rigor del clasificador / pipeline (regex, PLN, debounce…) | | |
| Resiliencia / chaos | | |
| Medición (números, no vibes) | | |
| Diseño / HUD / dashboard | | |
| Honestidad de alcance | | |
| **Total** | | |

Firmas equipo (nombres):

1. Eduardo Velásquez (`@eduardoevz`)
2. Jostin Arias (`@jostin-arias`)
3. Hernán Gabriel Jirón Torres (`@hjtgabriel`)
4. *(Espacio disponible si hay un cuarto integrante)*
