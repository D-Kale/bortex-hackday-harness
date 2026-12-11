# Entrega Reto 02 — REBORN (Equipo Ruleta)

- **Evento:** Hackday BorTex 2026 — Noxxity × Boreal Labs (UAM, Nicaragua)
- **Equipo:** Ruleta
- **Proyecto:** **REBORN** — Sistema Inteligente de Clasificación de Residuos con Visión Artificial y Banda 3D de 4 Carriles
- **Reto:** Reto 02 — Visión en el borde, estabilización temporal y clasificación mecánica
- **Stack:** `YOLO-World v2 (Open-Vocabulary) + CLIP ViT-B/32 (Refinamiento de Material)` · `FastAPI + WebSockets (hasta 6 cámaras simultáneas)` · `Three.js (Banda + Desviador 1 eje + 4 carriles)` · `Serial / ESP32 proyectado (sin MQTT)`

---

## 1. Gate 0 — Tres arquitecturas antes de codear

| Opción | En una frase | RAM | Latencia | Complejidad | ¿Qué muere primero? |
|--------|--------------|-----|----------|-------------|---------------------|
| **A — OpenCV clásico (CPU)** | Heurísticas de color/contorno + cámara local única | ~180 MB | ~15 ms | Baja | Cambios de iluminación, reflejos en PET/vidrio y fondos complejos (tasa alta de falsos positivos) |
| **B — Brazo Robótico 4-DOF + YOLO-World** | Brazo articulado con pinza paralela de 5 servos y cinemática inversa | ~1.4 GB (GPU) | ~45 ms visión + ~2.6 s ciclo brazo | Alta (5 ejes, torques, pinza, calibración IK) | Costo físico excesivo (**$1,187.95**), desgaste de servos y cuello de botella con 1 objeto a la vez |
| **C (la elegida) — REBORN: YOLO-World + CLIP Material + Banda 4 Carriles** | Detección open-vocabulary + refinamiento de material en GPU + banda con desviador de 1 motor y 4 carriles + hasta 6 teléfonos simultáneos | ~1.6 GB VRAM / ~900 MB RAM | ~28–45 ms/frame (~190 ms RTT con 6 teléfonos) | Media (1 motor desviador + 4 ángulos fijos + fallback CPU/simulación) | Sin GPU baja a CPU (~180 ms/frame); si se pierde red móvil, watchdog libera el stream y activa fallo seguro |

**Por qué no las otras dos:**

> Descartamos la **Opción A (OpenCV clásico)** porque en residuos reales (botellas PET transparentes, vasos con tapa, latas y papel arrugado bajo luz interior variable) las heurísticas de color/contorno fallan y no distinguen plástico transparente de vidrio. Descartamos la **Opción B (Brazo Robótico 4-DOF + pinza)** tras validar costos reales: construir el brazo físico requiere 5 servomotores de alto torque, pinza, placa de acero y 30 h de calibración de cinemática inversa (**$1,187.95** solo en hardware). Con la **Opción C (REBORN Banda + 4 Carriles)** reducimos el costo físico en **31.4% ($815.35)** usando un solo motor desviador con 4 rampas inclinadas, eliminamos falsos positivos de plástico vs. vidrio mediante un refinador **CLIP ViT-B/32** en segunda etapa y escalamos la captura hasta **6 teléfonos simultáneos** vía HTTPS/WebSockets sin comprar cámaras industriales.

---

## 2. Por qué este camino (y no el más fácil)

Setup elegido: **Visión YOLO-World + CLIP Material · Banda clasificadora 4 carriles · Serial directo proyectado (sin MQTT)**.

- **Problema de negocio que resolvemos:** la contaminación de lotes reciclables en origen (ej. mezclar cerámica con vidrio o botellas PET mal separadas) reduce la recuperación real y eleva el costo operativo. **REBORN** automatiza la identificación visual, desvía cada residuo a su carril correcto (**Esquema A: Orgánico, Plástico, Papel, Vidrio/Otros**) y educa al usuario con fichas interactivas por contenedor (*qué sí va, qué no va, cómo prepararlo e impacto ambiental*).
- **Hipótesis que podemos falsar con una cámara:** *"Un detector open-vocabulary por sí solo (`YOLO-World`) confunde botellas PET transparentes con vidrio y objetos de fondo con papel; añadir clases distractoras + refinamiento CLIP sobre el recorte + debounce temporal de 4 frames elimina esa confusión manteniendo inferencia en tiempo real para hasta 6 dispositivos."* **Verificado experimentalmente:** en 11 capturas reales con botella PET azul, la detección correcta pasó de **0/11 (0%)** a **11/11 (100%)** en ~40 ms/frame.
- **Qué sería "hacer trampa de vibe coding" en este reto y cómo lo evitamos:** pegar un detector genérico sin validar falsos positivos en objetos reales ni probar concurrencia. En cambio, inspeccionamos fallos reales (botella PET detectada como `glass bottle`, vaso con tapa como `ceramic mug`, laptop como `book`), diseñamos el refinador CLIP por prototipos promediados, hicimos prueba de estrés real con 6 WebSockets simultáneos y replanteamos la mecánica física de brazo robótico a banda de 4 carriles con presupuesto verificable.
- **Trade-off que aceptamos (qué no hacemos a propósito):** no desplegamos un broker MQTT separado (ahorra RAM y un punto de fallo adicional) y sustituimos el brazo 4-DOF por un desviador de 1 eje con 4 carriles por gravedad: perdemos manipulación en 3D arbitrario a cambio de **-31.4% de costo**, **-40% de horas de ensamblaje** y mayor velocidad de flujo.

---

## 3. Cómo justificamos que terminamos

| Evidencia | Valor medido | Dónde se ve |
|-----------|--------------|-------------|
| `python cli-tools/cam-check.py` | `cameras: 0` · `serial: (pyserial not installed; sin MCU conectado)` | Salida registrada abajo |
| Debounce temporal `N` | `AUTO_STABLE_FRAMES = 4` frames consecutivos + `AUTO_COOLDOWN_SECONDS = 3.5 s` | `equipo/Ruleta/app/app/vision/tracker.py` y anillo HUD móvil |
| SAFE-STOP si no hay cámara / objeto | Sin detección estable o sin cámara no acciona desvío ni clasificación; modo respaldo teclas `1–4` | `equipo/Ruleta/app/app/services/classification_service.py` y `web/static/js/scanner/app.js` |
| No-bloqueo / Timeout I/O | `asyncio.Lock` FIFO en GPU + `DASHBOARD_SEND_TIMEOUT = 1.8 s` en broadcast paralelo + watchdog móvil `3.5 s` | `connection_manager.py`, `classification_service.py`, `scanner/app.js` |
| Latencia / estrés multi-dispositivo | **28–45 ms/frame** (RTX 3050 Ti CUDA) · **6 teléfonos simultáneos:** 36 frames en **2.86 s** (~190 ms RTT promedio, 36/36 aciertos plástico, 7.º rechazado limpio) | `detector.py` + prueba de carga |
| Precisión plástico vs. vidrio (capturas reales) | Antes: **0/11** (confundía PET con vidrio/taza/libro) → Después: **11/11 (100%)** `plastic bottle` | `waste_catalog.py` + `detector.py` |

Salida literal de `python cli-tools/cam-check.py`:

```text
BorTex cam-check
----------------
cameras: 0
serial:
  - (pyserial not installed; cannot enumerate COM ports)
```

- [x] Código completo y autocontenido en `equipo/Ruleta/app/` (`main.py` es el punto de entrada)
- [x] Aplicación real funcional (no stub): detección YOLO-World + CLIP en vivo, banda 3D de 4 carriles, fichas educativas e impacto sostenible
- [x] Respaldo automático a `yolov8s.pt` si `YOLO-World` no está disponible y operación sin CLIP si no cargara (sin crash-loop)

---

## 4. Interfaces y diseño (archivos en `equipo/Ruleta/diseno/`)

Identidad visual propia **REBORN**: Bosque Profundo (`#1B472B`), Crema Brote (`#EAF4D3`), Lima Renacer (`#A9F32B`) y Papel Cálido (`#F7F8F3`), con tipografías `Bricolage Grotesque` y `Plus Jakarta Sans`.

| Entregable | Archivo | Por qué existe |
|------------|---------|----------------|
| Logo oficial REBORN | `equipo/Ruleta/diseno/reborn-logo.jpg` | Identidad visual aplicada al dashboard, app móvil y favicon |
| Sistema de color y tipografía | `equipo/Ruleta/diseno/reborn-sistema-color-tipografia.jpg` | Guía oficial de paleta y fuentes usada en todo el sistema |
| Presupuesto comparativo (Banda vs. Brazo) | `equipo/Ruleta/diseno/Presupuesto_REBORN_Banda_4_Carriles.xlsx` | Justificación financiera del cambio a banda de 4 carriles (**$815.35** vs. **$1,187.95**) y horas del equipo de 4 personas |
| Dashboard 3D + Fichas interactivas | `equipo/Ruleta/app/web/pages/dashboard.html` (y `diseno/captura-dashboard-3d.png` si se adjunta) | Visualización 3D de banda 4 carriles, QR, KPIs y fichas por contenedor al tocar cada bote |
| App móvil REBORN Eye | `equipo/Ruleta/app/web/pages/scanner.html` (y `diseno/captura-escaner-movil.png` si se adjunta) | Escáner móvil con overlay de cajas, anillo de debounce `k/N`, modo manual/auto y soporte hasta 6 teléfonos |

- [x] Activos visuales, guía de marca y presupuesto incluidos en `equipo/Ruleta/diseno/`

---

## 5. Hitos de ingeniería

| Hito | ¿Lo hicimos? | Dónde | Por qué | Evidencia |
|------|--------------|-------|---------|-----------|
| Debounce temporal `N=4` frames + cooldown `3.5 s` | [x] | `equipo/Ruleta/app/app/vision/tracker.py` | Evita disparos por parpadeos o un solo frame ruidoso | Progreso circular en HUD móvil + cooldown visible |
| Pipeline IA 2 etapas (YOLO-World + CLIP Material) | [x] | `equipo/Ruleta/app/app/vision/detector.py`, `waste_catalog.py` | Corrige sesgo de PET transparente detectado como vidrio y descarta distractores (`laptop`, `table`, `person`) | 11/11 capturas reales corregidas a `PLÁSTICO` |
| Concurrencia para 6 teléfonos simultáneos | [x] | `connection_manager.py`, `classification_service.py`, `routes_ws.py`, `scanner/app.js` | Evita congelamientos con múltiples cámaras en el túnel Cloudflare | Prueba 6 WS paralelos: 36 frames en 2.86 s, 7.º rechazado `6/6` |
| Simulación 3D Banda + Desviador + 4 Carriles | [x] | `equipo/Ruleta/app/web/static/js/dashboard/robot3d.js` | Sustituye brazo robótico costoso por banda con desviador de 1 eje y 4 rampas | Escena interactiva con raycasting y velocidad adaptativa |
| Fichas educativas interactivas por contenedor | [x] | `schema.js`, `dashboard.html`, `dashboard/app.js` | Muestra *qué sí va, qué no va, preparación e impacto* al tocar cualquier bote 3D o tarjeta | Modal REBORN con 4 pestañas y llenado en vivo |
| Modo fixture / simulación offline (teclas `1–4`) | [x] | `routes_pages.py` (`/api/simulate/{category}`), `dashboard/app.js` | Permite demostrar todo el flujo 3D e impacto sin cámara ni internet | Teclas `1`, `2`, `3`, `4` disparan los 4 carriles |

---

## 6. Chaos Engineering (mínimo tres)

| Fallo | Qué hace el sistema | Dónde se ve |
|-------|---------------------|-------------|
| **Se desconecta cámara móvil / cae paquete en red** | El watchdog móvil de `3.5 s` libera `inFlight`, reintenta automáticamente el WebSocket cada `1.5 s` y la banda permanece en **SAFE-STOP** (no acciona ningún carril en falso). | `web/static/js/scanner/app.js` (`inFlightWatchdog`, `ws.onclose`) |
| **Frame falso positivo o confusión PET vs. vidrio** | `StabilityTracker` exige `4` frames estables consecutivos + `agnostic_nms=True` + clases distractoras ignoradas + refinador CLIP por prototipos promediados. | `app/vision/tracker.py`, `app/vision/detector.py`, `app/config/waste_catalog.py` |
| **Saturación con >6 teléfonos o navegador remoto colgado** | Tope explícito `6/6` que responde `{"type": "rejected"}` al 7.º dispositivo sin afectar los 6 activos; `broadcast_dashboard` corre en paralelo con timeout de `1.8 s` y poda sockets muertos; GPU ordenada por `asyncio.Lock` FIFO. | `app/core/connection_manager.py`, `app/api/routes_ws.py`, `app/services/classification_service.py` |
| **Ausencia de pesos YOLO-World o CLIP / sin GPU** | Si falla YOLO-World cae automáticamente a `yolov8s.pt`; si falta CLIP sigue operando solo con YOLO; si no hay CUDA corre en CPU sin crash-loop. | `app/vision/detector.py` (`load`, `_load_clip_refiner`) |

---

## 7. Espacio del jurado (no llenar)

| Criterio | 0–5 | Nota |
|----------|-----|------|
| Gate 0 real (tres opciones, no teatro) | | |
| Rigor del clasificador / pipeline (regex, PLN, debounce…) | | |
| Resiliencia / chaos | | |
| Medición (números, no vibes) | | |
| Diseño / HUD / dashboard | | |
| Honestidad de alcance | | |
| **Total** | | |

**Firmas equipo Ruleta:**

1. Abdías Natanael López Rocha
2. Scarlett Valentina Cerna González
3. Ileana Mishell Ruiz Bello
4. Junieth Lucresia Soza Gutiérrez
