# Informe de Cierre — Fase 06: Puesta a Punto del Entorno, Multi-Cámara y Celulares como Webcam Local
## EcoVision (SortData) — Rama `feat/eduardo-jostin` (`ADR-010`, `ADR-011`)

> **Fecha de cierre:** 2026-12-11  
> **Plan de referencia:** `Fases de implementacion/06_MultiCamara_y_Webcam_Movil/PLAN_FASE_06.md`  
> **ADRs asociados:** `ADR-010`, `ADR-011`  
> **Estado de la fase:** COMPLETADA — En espera de aprobación humana antes de iniciar **Fase 07** (Regla 5)

---

## 1. Objetivos Establecidos

1. Documentar formalmente la enmienda de alcance post-Fase 5 aprobada por el responsable humano (`ADR-010`, `ADR-011`, `ADR-012`, actualización de `GOBIERNO_Y_ALCANCE.md`, `PLAN_MAESTRO.md` y planes de Fases 6 y 7) sin alterar los documentos base inmutables (`reglamento_ecovision.md` y `contexto_del_proyecto_ecovision.md`).
2. Dejar completamente operativo el repositorio clonado instalando `backend/.venv` (Python 3.11.4 CPU-only + `requirements.txt`), `frontend/node_modules`, `.env` local y los modelos de precisión ONNX 100% offline (`ecovision_waste_det_256.onnx` + `ecovision_material_cls_fp32.onnx`).
3. Eliminar la restricción de cámara única implementando soporte multi-cámara concurrente (hasta 4 cámaras activas por defecto) con un único detector ONNX compartido en RAM, estabilizador independiente por cámara y descubrimiento no intrusivo de webcams USB.
4. Permitir conectar celulares como webcam del Kiosco 100% en red local (vía navegador con QR local `/mobile-cam/[cameraId]` en streaming WebSocket + fallback de captura HTTP, y vía stream IP LAN MJPEG/RTSP).
5. Verificar regresión completa, ejecutar auditoría independiente de toda la rama y aplicar el pase de correcciones TDD antes del cierre.

---

## 2. Actividades Planificadas y Realizadas

| ID | Actividad | Estado | Evidencia Verificable |
| :--- | :--- | :---: | :--- |
| B0.1 | Redacción `ADR-010`, `ADR-011`, `ADR-012`, actualización `ADR_INDEX.md`, `GOBIERNO_Y_ALCANCE.md`, `PLAN_MAESTRO.md`, `PLAN_FASE_06.md` y `PLAN_FASE_07.md` | **Terminado** | Commit `fca40ca` |
| B0.2 | Instalación `backend/.venv` (Python 3.11 + PyTorch CPU), `frontend/node_modules`, `.env` local y generación de pesos ONNX offline | **Terminado** | `ecovision_waste_det_256.onnx` (`76.53 MB`), `ecovision_material_cls_fp32.onnx` (`327.46 MB`), smoke test `hybrid_onnx` `47.9 ms/frame` en i5-12450H |
| T6.1 | Grabbers multi-cámara (`usb`, `ip_stream`, `mobile_push`, `mock`), descubrimiento USB y guardia SSRF de URLs LAN (`camera_sources.py`) | **Terminado** | Commit `b90d0ee` |
| T6.2 | `VisionWorker` multi-slot con detector compartido, caché Etapa 2 particionada por `camera_id` y estabilizadores independientes | **Terminado** | Commit `dc2404d` |
| T6.3 | Endpoints CRUD `/api/vision/cameras*`, `/api/vision/network-info`, streams por cámara, ingesta móvil HTTP + WS, CORS LAN y Active Learning por cámara | **Terminado** | Commit `58d8133` |
| T6.4 | Frontend Kiosco multi-cámara (vista enfocada / mosaico 2×2, `CameraManagerModal` con USB/QR/IP, `useKioskSocket`, resolución automática de host LAN) | **Terminado** | Commit `d95db06` |
| T6.5 | Página móvil `/mobile-cam/[cameraId]` (WebSocket binario `640×480` + fallback captura instantánea HTTP) | **Terminado** | Commit `86bab68` |
| T6.6 | Revisión independiente de rama (subagente `pro`), corrección TDD de 1 hallazgo Crítico y 8 Importantes, actualización `ARQUITECTURA_INICIAL.md` y este informe | **Terminado** | `62/62` `pytest` (0 skipped), `tsc`/`eslint`/`next build` en verde |

---

## 3. Funcionalidades Implementadas y Cambios Realizados

- **Backend Visión & Seguridad:**
  - `backend/app/vision/camera_sources.py`: `OpenCVCameraGrabber` (timeouts acotados de 3s en streams IP, `stop_event` por ejecución y liberación segura en único hilo propietario), `MobilePushGrabber` (buffer 1-slot, validación JPEG y expiración automática tras 6s), `MockCameraGrabber`, `discover_usb_cameras` y `validate_local_stream_url` (bloquea `file://`, IPs públicas, `0.0.0.0`, `::`, link-local/metadata `169.254.x.x`, puertos inválidos y caracteres de control).
  - `backend/app/vision/worker.py`, `material_classifier.py`, `yolo_detector.py`: planificación *round-robin* real acotada en CPU, `track_id` prefijado por `camera_id`, caché Etapa 2 particionada por `camera_id`, aislamiento estricto de modo mixto (`VISION_MOCK_MODE=true` + cámara real/móvil) y limpieza inmediata de telemetría al pausar/eliminar cámaras.
  - `backend/app/api/routes/vision.py`, `main.py`, `active_learning_service.py`: CRUD completo de cámaras, prioridad de IP LAN de ruta por defecto sobre adaptadores virtuales en Windows, validación de token/pausa/tamaño *antes* de leer cuerpo en `POST /frame`, ejecución fuera del event loop (`asyncio.to_thread`), `WS /ws/camera/ingest/{camera_id}`, CORS LAN RFC-1918 y recorte de *Active Learning* por `camera_id`.
- **Frontend Kiosco & Móvil:**
  - `CameraManagerModal.tsx`: gestión de cámaras activas/pausadas/principal + pestañas *Celular (QR sin apps)*, *Webcam USB* y *App IP / RTSP*.
  - `kiosk/page.tsx`, `VoiceControlBar.tsx`, `VideoOverlayCanvas.tsx`, `useKioskSocket.ts`: vista **1 Cámara** ↔ **Mosaico 2×2**, badges de fuente (`USB`/`Celular`/`IP`/`Mock`), aislamiento de estado visual y de voz por cámara (`savedHoldByCamera`, `lowConfidenceSinceByCamRef`, `confirmationFlash` por cámara).
  - `frontend/src/app/mobile-cam/[cameraId]/page.tsx`: streamer móvil 100% offline con selección de cámara trasera/frontal, control reactivo de FPS (`4`/`6`/`8 FPS`), liberación segura de `MediaStream` al desconectar y captura instantánea HTTP compatible con Wi-Fi sin HTTPS.

---

## 4. Problemas y Errores Encontrados, Causas y Soluciones

1. **Orden de hidratación en `/ws/kiosk`:** Al enviar `cameras_updated` antes de `frame_telemetry`, dos tests previos (`test_scan_mode_api_and_ws_endpoint` y `test_mock_vision_ws_kiosk_status_and_mjpeg_stream`) fallaron al esperar `frame_telemetry` como primer mensaje. *Solución:* Hidratar primero `frame_telemetry` de la cámara primaria y luego cámaras secundarias + `cameras_updated`.
2. **Regla ESLint React 19 (`react-hooks/set-state-in-effect`):** `mobile-cam/[cameraId]/page.tsx` disparaba advertencia/error al detectar `getUserMedia` dentro de `useEffect`. *Solución:* Uso de `useSyncExternalStore` seguro para hidratación.
3. **Hallazgos de la revisión independiente de rama (1 Crítico + 8 Importantes):**
   - *Crítico:* Posible `cap.release()` concurrente desde `stop()` mientras `cap.read()` estaba bloqueado y falta de timeouts en streams IP → corregido con propiedad exclusiva del handle en `_reader_loop`, timeouts de 3s y `stop_event` por ejecución (`test_opencv_grabber_stop_does_not_release_blocked_read_and_clears_stale_frame`).
   - *Importantes:* Lectura de cuerpo HTTP antes de auth/tamaño y bloqueo del loop async; huecos SSRF (`0.0.0.0`, `169.254.169.254`, `.local` malformado); orden de IP LAN frente a adaptadores virtuales; fugas de estado UI entre cámaras y `MediaStream` móvil; aislamiento en modo mixto mock + móvil; y concurrencia en caché Etapa 2 → todos corregidos con tests de regresión RED → GREEN.

---

## 5. Problemas que Permanecen sin Resolver / Pendientes Menores Diferidos

- **Pruebas físicas en hardware real:** La validación con múltiples webcams USB físicas simultáneas y un smartphone físico en Wi-Fi / `adb reverse` queda lista para verificación manual del usuario (todas las rutas lógicas, WebSockets, HTTP fallback, CORS LAN y el smoke test real de ONNX fueron verificados automáticamente).
- **Detalles menores diferidos de la revisión (no bloqueantes):**
  - Refrescar automáticamente `usbList` dentro de `CameraManagerModal` tras eliminar una cámara USB y limpiar el timeout de "Copiado".
  - Separar botón "Reintentar video" fuera del contenedor `role="button"` en `VideoOverlayCanvas` y personalizar texto de error por tipo de fuente (`mobile_push`/`ip_stream`).
  - Cachear el frame estático de error por `(camera_id, state)` en `_handle_slot_no_frame` y ampliar `WasteEvent.track_id` a `max_length=64` si se migra a PostgreSQL.

---

## 6. Pruebas Ejecutadas y Resultados Obtenidos

| Comando / Prueba | Alcance | Resultado | Evidencia |
| :--- | :--- | :---: | :--- |
| `scripts\vision\build_precision_models.py --imgsz 256` | Construcción y smoke test modelos ONNX offline | **PASS** | `hybrid_onnx`, `stage2_active=True`, `steady_idle_ms=47.9 ms`, `0` FP en reposo |
| `backend\.venv\Scripts\python.exe -m pytest -v` | Suite completa backend (Fases 1–6 + ONNX real) | **PASS** | **`62 passed, 0 failed, 0 skipped`** en `9.06s` (incluye 15 tests nuevos en `test_multicamera_and_mobile.py` y `test_real_dual_output_siglip2_onnx_smoke`) |
| `npx tsc --noEmit` (`frontend/`) | Tipado estricto TypeScript | **PASS** | `0` errores |
| `npm run lint` (`frontend/`) | ESLint + React 19 rules | **PASS** | `0` errores, `0` warnings |
| `npm run build` (`frontend/`) | Build producción Next.js 16 Turbopack | **PASS** | Compilado en `800 ms`; rutas `/`, `/kiosk`, `/dashboard`, `/claim/[token]`, `/mobile-cam/[cameraId]` |

---

## 7. Decisiones Técnicas Tomadas

- Registradas en `ADR-010` y `ADR-011` (`Documentacion/04_Decisiones_Tecnicas/`).
- Decisiones de ejecución documentadas durante la fase:
  1. Partición de caché `Stage2MaterialClassifier` por `camera_id` para evitar contaminación cruzada entre cámaras con ROIs solapados.
  2. Hidratación de `frame_telemetry` de la cámara primaria antes de `cameras_updated` en `/ws/kiosk` por retrocompatibilidad estricta.

---

## 8. Conclusiones y Recomendaciones para Fase 07

- La arquitectura multi-cámara y de webcam móvil local quedó integrada, blindada y verificada con `62/62` pruebas backend y build de producción frontend en verde, manteniendo 100% compatibilidad con la estación base y operación offline.
- **Siguiente paso tras aprobación humana (Regla 5):** Ejecutar **Fase 07 (`PLAN_FASE_07.md` / `ADR-012`)** — generador paramétrico modular en **Blender 5.2.2 LTS** de la máquina robótica clasificadora EcoVision con su estructura mecánica completa + visor 3D Gemelo Digital offline (`/simulation`).
