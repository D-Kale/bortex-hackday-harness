# ADR-011: Arquitectura Multi-Cámara Concurrente y Conexión de Celulares como Webcam Local

- **Estado:** Aprobado (Fase 6)
- **Fecha:** 2026-12-11
- **Depende de:** `ADR-002`, `ADR-004`, `ADR-007`, `ADR-008`, `ADR-010`
- **Reglas asociadas:** Reglas 6, 7, 8, 9, 10, 11, 12 y 13 de `reglamento_ecovision.md`

---

## 1. Problema a Resolver

En la arquitectura original (Fases 2–5), `VisionWorker` solo admite una cámara física (`CAMERA_INDEX`), una instancia de `cv2.VideoCapture`, un `MultiObjectStabilizer`, un stream MJPEG (`/api/vision/stream`) y una sola fuente de telemetría en `/ws/kiosk`. Esto impide:
1. Conectar múltiples webcams USB en paralelo al Kiosco (p. ej. ángulo cenital + lateral o varias zonas de escaneo).
2. Usar smartphones como cámaras adicionales del Kiosco en una red local/hotspot sin depender de servicios en la nube.

---

## 2. Alternativas Evaluadas

| Alternativa | Ventajas | Desventajas | Decisión |
| :--- | :--- | :--- | :--- |
| **A. Un `VisionWorker` + un `YOLODetector`/`SigLIP2` por cámara** | Aislamiento completo por proceso/hilo | Duplica ~600 MB RAM por cámara y satura CPU de 4–8 núcleos (`Regla 10`). | **Descartada** |
| **B. WebRTC con servidor ICE/STUN/TURN** | Baja latencia nativa en móviles | Exige señalización compleja, dependencias pesadas (`aiortc`/coturn) y puede fallar sin internet (`Reglas 7 y 8`). | **Descartada** |
| **C. `VisionWorker` multi-slot con Detector ONNX compartido + Grabbers dedicados + Ingesta Móvil WS/HTTP + IP LAN** | 1 sola copia del modelo en RAM, FPS adaptativo en CPU, 0 dependencias pesadas, 100% retrocompatible con `cam-0` y 3 modos offline para celular | Con 3–4 cámaras activas simultáneas el FPS por cámara se reparte (`TARGET_FPS / N`), suficiente para banda (`4–6 FPS`). | **SELECCIONADA** |

---

## 3. Diseño Técnico Seleccionado

1. **Detector compartido + Estabilizador independiente por cámara:**
   - Una sola instancia de `VisionDetector` (ONNX Runtime CPU) protegida por `threading.Lock`.
   - Cada cámara registrada (`_CameraSlot`) posee su propio `BaseCameraGrabber`, su propio `MultiObjectStabilizer` (con `track_id` prefijado `"{camera_id}:"` para evitar colisiones de tracking o cooldown entre cámaras), su buffer JPEG (`latest_jpeg`), su frame BGR en RAM (para recortes de *Active Learning* por `camera_id`) y su estado de telemetría.
   - Tope configurable `MAX_ACTIVE_CAMERAS=4` con planificador *round-robin* y presupuesto adaptativo de FPS.
2. **Cuatro tipos de fuente soportados (`CameraSourceType`):**
   - `usb`: Webcam física local OpenCV (`CAP_DSHOW` en Windows), con descubrimiento no intrusivo (`GET /api/vision/cameras/discover`) que omite índices ya abiertos.
   - `ip_stream`: URL de cámara IP / app móvil LAN (`http://`, `https://`, `rtsp://`), validada estrictamente contra hosts privados/locales (RFC-1918, `localhost`, `.local`) para bloquear SSRF o acceso a archivos locales (`Regla 13`).
   - `mobile_push`: Ingesta directa desde el navegador del celular sin instalar apps externas mediante QR local hacia `/mobile-cam/[cameraId]?token=...`:
     - **Streaming en vivo (`WS /ws/camera/ingest/{camera_id}?token=...`):** activo cuando el celular accede en contexto seguro (`localhost` vía `adb reverse` o HTTPS local). Envía JPEG `640×480` con control de *backpressure* (`ack`) y tope `512 KB/frame`.
     - **Captura instantánea fallback (`POST /api/vision/cameras/{camera_id}/frame`):** activo automáticamente sobre HTTP plano en Wi-Fi LAN donde los navegadores bloquean `getUserMedia`.
   - `mock`: Cámaras simuladas deterministas adicionales en `VISION_MOCK_MODE=true` para probar vistas mosaico sin hardware (`Regla 8`).
3. **Resolución automática LAN y CORS:**
   - `GET /api/vision/network-info` detecta las IPs IPv4 LAN del equipo usando `socket` estándar.
   - `CORSMiddleware` habilita `allow_origin_regex` restringido a redes privadas RFC-1918 + `localhost` cuando `ALLOW_LAN_CORS=true`.
   - En frontend (`api.ts`), cuando el navegador abre la app desde una IP LAN (no `localhost`), el cliente deriva automáticamente el backend `:8000` sobre esa misma IP LAN.
4. **Retrocompatibilidad garantizada:**
   - La cámara primaria `cam-0` mantiene intactos `/api/vision/stream`, `/api/vision/telemetry`, `/api/vision/status`, `/ws/kiosk` y toda la suite de tests de Fases 1–5.

---

## 4. Impacto en CPU / RAM y Riesgos Mitigados

- **RAM:** 1 sola carga ONNX (~550 MB) + ~15–25 MB por cámara adicional (buffers BGR/JPEG `640×480` de 1 slot). Total `< 1.2 GB` con 4 cámaras.
- **CPU:** Hilos lectores ligeros con *frame dropping* + inferencia secuencial controlada (`CPU_THREADS=4`).
- **Aislamiento de fallos:** Si una cámara IP/USB falla o un celular se desconecta (`timeout 6s`), solo esa cámara pasa a estado `camera_error` / `disconnected` y libera su `VideoCapture` sin bloquear las demás.
