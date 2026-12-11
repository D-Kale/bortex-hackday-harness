# ADR-004: Algoritmo de Tracking Multi-Objeto por IoU, Estabilización `1.5s` y Anti-Duplicados

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Línea Base Fase 0)
- **Reglas asociadas:** Reglas 9, 10, 11 y 16

## 1. Problema que Resuelve
En inferencia continua (6–8 FPS), sostener una botella durante 3 segundos produciría ~20 detecciones repetidas si no existe control temporal. Al mismo tiempo, EcoVision debe soportar **detección multi-objeto simultánea** (ej. una lata y una servilleta al mismo tiempo) y evitar falsos reinicios por parpadeo de 1 solo frame o registros erróneos con confianza `< 60%`.

## 2. Decisión
Implementar un **tracker ligero determinista en Python puro (`app/vision/tracker.py`)** sin librerías externas pesadas (como DeepSORT/ByteTrack con ReID neuronal):
1. **Asociación entre frames:** Emparejamiento voraz (*greedy matching*) por **IoU >= 0.35** (con fallback de distancia entre centroides normalizados `<= 0.18` para la misma categoría) entre detecciones del frame actual y tracks activos.
2. **Tolerancia al parpadeo (*grace period*):** Un track tolera hasta `0.40s` sin detección antes de expirar, evitando que un micro-parpadeo de iluminación reinicie el contador de `1.5s`.
3. **Estabilización (`1.5s`):** Cada track acumula tiempo continuo mientras `confidence >= 0.60` y mantiene la categoría dominante (votación mayoritaria de los últimos 5 frames). Su progreso (`0.0 -> 1.0`) se envía en vivo al Kiosco.
4. **Agrupación Multi-Objeto y Cooldown (`3.0s`):**
   - Cuando uno o más tracks alcanzan `>= 1.5s` simultáneamente (o dentro de una ventana de coalescencia de `250ms` para objetos presentados a la vez), se confirman bajo el mismo `session_batch_id` generando **un único QR** y sumando todos los puntos del lote.
   - Tras confirmarse, cada track confirmado entra en estado `cooldown` durante `3.0s` (y mientras siga estacionario en el mismo lugar del cuadro no vuelve a disparar otro evento hasta salir de escena y reingresar).
5. **Baja confianza (`< 0.60`):** Los tracks con `0.30 <= confidence < 0.60` se marcan `is_low_confidence=True`, no confirman automáticamente y activan la tarjeta de incertidumbre en Kiosco.

## 3. Alternativas Evaluadas
- **Contador simple global sin tracking espacial:** Falla al presentar dos objetos simultáneos o si entra un segundo objeto mientras el primero está en cooldown.
- **DeepSORT / BoT-SORT con embeddings:** Innecesariamente pesado para CPU i5-1135G7 en un plano fijo de estación de reciclaje.

## 4. Ventajas y Desventajas
- **Ventajas:** Complejidad $O(N \cdot M)$ con $N, M \le 4$ (< 0.2 ms por frame), 100% determinista y fácil de probar en `pytest` con reloj inyectable (`clock` simulado).
- **Desventajas:** Si un usuario reemplaza exactamente en la misma coordenada un objeto idéntico en menos de `0.4s`, puede heredarse el cooldown (mitigado retirando brevemente la mano o esperando `3.0s`).

## 5. Impacto en CPU y RAM
- **CPU / RAM:** < 0.2 ms por frame y < 10 KB de RAM.
