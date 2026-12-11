# Plan de Implementación — Fase 6: Multi-Cámara y Celulares como Webcam Local en Kiosco

> **Identificación:** Fase 6 (Proyecto Independiente 1 — Extensión aprobada `ADR-010` / `ADR-011`)  
> **Rama:** `feat/eduardo-jostin`  
> **Fecha:** 2026-12-11  
> **Autoridad:** `reglamento_ecovision.md`, `ADR-010`, `ADR-011`

---

## 1. Objetivo de la Fase

Eliminar la restricción de cámara única en **EcoVision** permitiendo conectar y gestionar simultáneamente hasta 4 cámaras en el **Modo Kiosco (`/kiosk`)** — incluyendo múltiples webcams USB locales, celulares como webcam vía navegador local (QR sin apps externas) o stream IP LAN (MJPEG/RTSP) y cámaras simuladas (`mock`) — operando **100% offline**, compartiendo un solo motor ONNX CPU en RAM y preservando compatibilidad total con la cámara primaria `cam-0` y todas las pruebas de Fases 1–5.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución (TDD)

### Tarea 6.1 — Grabbers de cámara, descubrimiento USB y guardia de URL LAN
- **Pruebas primero (`RED`):** Validar rechazo de URLs no locales/esquemas inválidos (`file://`, IPs públicas), decodificación JPEG móvil, límite de bytes (`512 KB`), timeout de desconexión y liberación limpia de `VideoCapture`.
- **Implementación (`GREEN`):**
  - Crear `backend/app/vision/camera_sources.py` con `validate_local_stream_url`, `discover_usb_cameras`, `BaseCameraGrabber`, `OpenCVCameraGrabber`, `MobilePushGrabber`, `MockCameraGrabber`.
  - Extender `backend/app/core/config.py` y `.env.example` con `MAX_ACTIVE_CAMERAS`, `ADDITIONAL_CAMERA_INDICES`, `MOBILE_FRAME_MAX_BYTES`, `ALLOW_LAN_CORS`.
- **Commit:** `feat(vision): add multi-camera grabbers, USB discovery and local URL guard`

### Tarea 6.2 — `VisionWorker` multi-slot con detector ONNX compartido y estabilizador por cámara
- **Pruebas primero (`RED`):** Verificar múltiples cámaras simultáneas con estabilizadores independientes (`track_id` prefijado por `camera_id`), límite `MAX_ACTIVE_CAMERAS`, aislamiento ante fallo de una cámara, y retrocompatibilidad completa de los métodos sin `camera_id`.
- **Implementación (`GREEN`):**
  - Extender `backend/app/schemas/vision.py`, `backend/app/schemas/events.py` y `backend/app/schemas/active_learning.py`.
  - Refactorizar `backend/app/vision/worker.py` para gestionar `_CameraSlot` múltiples compartiendo `self._detector` con `self._infer_lock` y *round-robin* adaptativo en CPU.
- **Commit:** `feat(vision): support concurrent multi-camera tracking with shared CPU detector`

### Tarea 6.3 — Endpoints REST Multi-Cámara, Ingesta Móvil WS/HTTP, CORS LAN y Active Learning por cámara
- **Pruebas primero (`RED`):** Probar CRUD `/api/vision/cameras`, `GET /api/vision/cameras/discover`, `GET /api/vision/network-info`, stream MJPEG `?camera_id=`, `POST /api/vision/cameras/{id}/frame` y `WS /ws/camera/ingest/{id}` (token válido/inválido, JPEG corrupto/grande), CORS LAN y Active Learning desde cámara secundaria.
- **Implementación (`GREEN`):**
  - Actualizar `backend/app/api/routes/vision.py`, `backend/app/main.py` y `backend/app/services/active_learning_service.py`.
- **Commit:** `feat(api): add multi-camera CRUD, LAN network info and mobile webcam ingest`

### Tarea 6.4 — Frontend Kiosco Multi-Cámara (Vista Enfocada / Mosaico + Modal Conectar Cámara/Celular)
- Sincronizar `frontend/src/types/ecovision.ts` y `frontend/src/lib/api.ts` (incluyendo resolución automática de host LAN para dispositivos móviles).
- Actualizar `frontend/src/hooks/useKioskSocket.ts` (`telemetryByCamera`, `cameras`, `cameras_updated`).
- Crear `frontend/src/components/kiosk/CameraManagerModal.tsx` (pestañas: USB Local, Celular QR sin apps, Celular App IP/RTSP + administración de cámaras).
- Actualizar `VideoOverlayCanvas.tsx`, `VoiceControlBar.tsx`, `CorrectionModal.tsx` y `frontend/src/app/kiosk/page.tsx`.
- **Commit:** `feat(kiosk): add multi-camera mosaic view and camera manager modal`

### Tarea 6.5 — Página Móvil `/mobile-cam/[cameraId]` (Streaming WS + Captura Fallback)
- Crear `frontend/src/app/mobile-cam/[cameraId]/page.tsx` con detección automática de contexto seguro (`getUserMedia` → WebSocket binario `640×480` con *backpressure* `ack`) y fallback HTTP (`capture="environment"` → `POST /frame`) cuando se usa HTTP plano en LAN.
- Verificar `npx tsc --noEmit`, `npm run lint` y `npm run build`.
- **Commit:** `feat(mobile): add offline browser webcam streamer and capture fallback`

### Tarea 6.6 — Documentación, Pruebas Integrales y Cierre de Fase 6 (Reglas 1, 5 y 18)
- Actualizar contratos en `Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md`.
- Crear `Documentacion/05_Informes_de_Fases/INFORME_FASE_06.md` con evidencia real de pruebas.
- Ejecutar suite completa backend (`pytest -v`) y frontend (`tsc`, `lint`, `build`).
- **Commit:** `docs(phase-6): add phase 6 closure report and update API contracts`
- **Compuerta obligatoria:** Pausar y solicitar aprobación humana explícita antes de iniciar Fase 7.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Backend:** `backend/app/core/config.py`, `backend/app/vision/camera_sources.py`, `backend/app/vision/worker.py`, `backend/app/schemas/{vision,events,active_learning}.py`, `backend/app/api/routes/vision.py`, `backend/app/services/active_learning_service.py`, `backend/app/main.py`, `backend/tests/test_multicamera_and_mobile.py`.
- **Endpoints nuevos/extendidos:** `GET/POST /api/vision/cameras`, `PATCH/DELETE /api/vision/cameras/{camera_id}`, `GET /api/vision/cameras/discover`, `GET /api/vision/network-info`, `GET /api/vision/stream?camera_id=`, `GET /api/vision/cameras/{camera_id}/stream`, `GET /api/vision/telemetry?camera_id=`, `POST /api/vision/cameras/{camera_id}/frame`, `WS /ws/camera/ingest/{camera_id}`.
- **Frontend:** `frontend/src/types/ecovision.ts`, `frontend/src/lib/api.ts`, `frontend/src/hooks/useKioskSocket.ts`, `frontend/src/components/kiosk/{CameraManagerModal,VideoOverlayCanvas,VoiceControlBar,CorrectionModal}.tsx`, `frontend/src/app/kiosk/page.tsx`, `frontend/src/app/mobile-cam/[cameraId]/page.tsx`.

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

1. Todos los tests existentes de Fases 1–5 siguen pasando sin regresiones (`pytest -v`).
2. `backend/tests/test_multicamera_and_mobile.py` pasa al 100% tras ciclo RED → GREEN.
3. `npx tsc --noEmit`, `npm run lint` y `npm run build` terminan con código `0`.
4. Múltiples cámaras (USB/Mock/Móvil/IP) funcionan en `/kiosk` sin mezclar `track_id`, sin fugas de handles OpenCV y manteniendo voz sin solapamiento + diseño accesible (color + forma geométrica).
5. `INFORME_FASE_06.md` documentado con resultados verificables, commits atómicos limpios y sincronización Git verificada.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Mitigación / Contingencia |
| :--- | :--- |
| Navegador móvil bloquea `getUserMedia` en HTTP plano por IP LAN | Fallback automático de captura instantánea HTTP en `/mobile-cam/[cameraId]` + soporte nativo `ip_stream` (IP Webcam / DroidCam) + guía `adb reverse` USB para `localhost`. |
| Degradación de FPS con 3–4 cámaras simultáneas en CPU | Límite `MAX_ACTIVE_CAMERAS=4`, 1 solo detector ONNX compartido con lock y presupuesto adaptativo *round-robin*, más botón para pausar cámaras individuales desde el modal. |
| Desconexión brusca de webcam USB o Wi-Fi del celular | Aislamiento por slot, timeout de 6s para `mobile_push`, backoff 2s en OpenCV y liberación explícita en `finally`. |
