# ADR-002: Separación de Video MJPEG y Telemetría WebSocket JSON a Tasa Controlada

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Línea Base Fase 0)
- **Reglas asociadas:** Reglas 6, 8, 10 y 11

## 1. Problema que Resuelve
Enviar imágenes codificadas en Base64 dentro de mensajes WebSocket JSON añade un ~33% de sobrecarga de ancho de banda, presión de memoria por serialización/deserialización de cadenas gigantes en JavaScript y acumulación de *lag* en CPU sin GPU cuando hay varias pestañas abiertas.

## 2. Decisión
Separar el plano de video del plano de telemetría:
1. **Video en vivo (`GET /api/vision/stream`):** Stream HTTP MJPEG (`multipart/x-mixed-replace; boundary=frame`) servido desde un único hilo productor (`VisionWorker`) a resolución fija `640x480`, calidad JPEG `70` y tasa máxima `6–8 FPS` con *frame dropping* (siempre sirve el último frame disponible sin encolar retrasos).
2. **Telemetría y control (`WS /ws/kiosk` y `WS /ws/dashboard`):** Solo mensajes JSON pequeños (`< 2 KB`) con coordenadas normalizadas `[0..1]`, estado de estabilización `1.5s`, confirmaciones y alertas.
3. **Renderizado de Bounding Boxes:** El frontend dibuja cajas delimitadoras, etiquetas numeradas (`#1`, `#2`) y barras de progreso en un `<canvas>` superpuesto sobre el video a resolución nativa de pantalla.

## 3. Alternativas Evaluadas
- **WebRTC:** Complejidad excesiva de señalización/ICE para un enlace `localhost`, sin beneficio sobre MJPEG local.
- **Frames Base64 sobre WebSocket:** Mayor uso de CPU/GC en navegador y riesgo de bloqueo de la cola de mensajes de telemetría.

## 4. Ventajas y Desventajas
- **Ventajas:** Cero *lag* acumulado, nitidez tipográfica total en cajas y etiquetas (incluso en pantallas Full HD/4K aunque la cámara capture a `640x480`), menor uso de CPU en Python al no dibujar texto/cajas sobre cada bitmap, y compatibilidad nativa con etiqueta `<img>` HTML.
- **Desventajas:** Pequeño desfase potencial (< 80 ms en localhost) entre el frame MJPEG y el overlay JSON; imperceptible en residuos sostenidos frente a cámara durante `1.5s`.

## 5. Impacto en CPU y RAM
- **CPU:** Ahorro estimado de 10–15% frente a Base64 + dibujado OpenCV pesado por frame.
- **RAM:** Un único buffer de último frame JPEG (~35–55 KB) y último frame BGR en memoria (~900 KB) compartidos entre todos los clientes conectados.
