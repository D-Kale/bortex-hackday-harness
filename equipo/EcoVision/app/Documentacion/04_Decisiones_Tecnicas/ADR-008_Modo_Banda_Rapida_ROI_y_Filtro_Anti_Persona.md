# ADR-008: Modo Banda Rápida (`<= 0.5 s`), Zona de Escaneo (ROI), Filtro Anti-Persona/Ropa y Checklist en Vivo

- **Estado:** Aprobado e Implementado
- **Fecha:** 2026-12-10
- **Supersede parcialmente:** `ADR-004` (parámetros de estabilización `1.5 s` → `0.45 s + min_stable_frames = 3`) y `ADR-007` (Etapa 1 `320px` → `256px` en ROI)
- **Reglas asociadas:** Reglas 6, 7, 8, 9, 10, 11, 12 y 16 de `reglamento_ecovision.md`

---

## 1. Contexto y Problemas Reales Detectados en Webcam

Durante pruebas reales frente a cámara física en `/kiosk`, se identificaron 3 problemas operativos críticos:

1. **Falsos positivos simultáneos de ropa/persona junto al objeto:** Al mostrar un cuaderno vistiendo una camisa blanca, el detector marcaba simultáneamente la camisa y el cuaderno. Causas raíz:
   - `waste_rules.json` v1.2.0 mapeaba `"clothes"` y `"shoes"` de Etapa 2 (`SigLIP2`) a `non_recyclable` (`"Textil / Ropa"`), validando la ropa del operador como residuo.
   - `max_bbox_area_ratio = 0.995` permitía cajas de torso/fondo de pantalla completa.
   - Sin Zona de Escaneo (ROI) ni modo Foco Único por defecto, se rastreaban hasta 4 cajas a la vez en toda la imagen.
2. **Latencia total de clasificación percibida (`~1.9 s`):** Incompatible con una estación rápida tipo banda transportadora (`<= 0.5 s`). Causas raíz:
   - `stabilization_seconds = 1.5 s`, `TARGET_FPS = 8` (`125 ms/frame`), `YOLO11m-320` (`~80–155 ms`) + `SigLIP2-FP32` síncrono (`~177 ms`), y `dedup_cooldown_seconds = 3.0 s`.
3. **Bloqueo visual tras cada confirmación:** La tarjeta `QrRewardCard` cubría todo el panel derecho tras confirmar un ítem, impidiendo pasar productos consecutivos y ocultando qué productos ya habían sido procesados.

---

## 2. Benchmark Empírico Real de Candidatos Etapa 1 (300 Imágenes CC-BY-4.0 — Regla 16)

Evaluación real ejecutada en `Intel Core i5-1135G7` (4 hilos CPU, sin GPU) sobre el conjunto estratificado de 300 imágenes etiquetadas (`datasets/eval_benchmark/`, 60 por categoría EcoVision):

| Configuración (Etapa 1 + Etapa 2) | Licencia | DetRate | Acc Global | Precisión Confirmados (`>=60%`) | Macro F1 | Etapa 1 `p50` (CPU) | Decisión |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `HrutikAdsare/waste-detection-yolov8` (256px) solo | MIT | `70.3%` | `32.0%` | `66.67%` (66) | `0.300` | `160.7 ms` | **Descartada** (bajo recall y más pesada: 98.7 MB) |
| `HrutikAdsare/waste-detection-yolov8` (256px) + `SigLIP2-FP32` | MIT + Apache-2.0 | `70.3%` | `60.0%` | `87.63%` (194) | `0.691` | `160.7 ms` | **Descartada** (`-0.11` Macro F1 y 1.78× más lenta) |
| `YOLO11m-320` + `SigLIP2-FP32` (ADR-007) | MIT + Apache-2.0 | `90.0%` | `76.3%` | `84.85%` (264) | `0.801` | `155.4 ms` | Superada en velocidad y tasa de detección |
| **`YOLO11m-256` (`ecovision_waste_det_256.onnx`) + `SigLIP2-FP32`** | **MIT + Apache-2.0** | **`92.0%`** | **`76.7%`** | **`83.88%` (273)** | **`0.796`** | **`90.2 ms` (`~69 ms` reposo)** | **SELECCIONADA (+42% más rápida, mayor detección y accuracy global)** |

Desglose F1 por categoría del motor ganador (`YOLO11m-256 + SigLIP2-FP32`):
- **Orgánico:** `0.933` (`P = 93.3%`, `R = 93.3%`)
- **Plástico PET:** `0.874` (`P = 88.1%`, `R = 86.7%`)
- **Metales y Latas:** `0.796` (`P = 84.9%`, `R = 75.0%`)
- **Papel y Cartón:** `0.793` (`P = 86.3%`, `R = 73.3%`)
- **No Reciclable:** `0.584` (`P = 62.3%`, `R = 55.0%`)

---

## 3. Decisiones Arquitectónicas Aprobadas

1. **Zona de Escaneo Activa (ROI) + 4 Capas Anti-Persona/Ropa (`backend/app/vision/roi_and_filters.py`, `< 4 ms` CPU):**
   - **Recorte ROI en RAM (`[0.16, 0.12, 0.84, 0.88]`):** Etapa 1 se ejecuta estrictamente dentro del recuadro central visible en el Kiosco, eliminando laterales/fondo y elevando la densidad de píxeles sobre el residuo.
   - **Filtro de ropa del operador en Etapa 2 (`stage2_ignore_classes: ["clothes", "shoes"]`):** Si `SigLIP2` identifica prenda/calzado (`>= 0.45` o clase top-1), la detección se descarta silenciosamente y el bucle evalúa el siguiente candidato (p. ej., el cuaderno delante de la camisa).
   - **Rechazo de silueta de torso inferior (`reject_bottom_torso_width_ratio = 0.80`) y `max_bbox_area_ratio = 0.78`:** Bloquea cajas gigantes ancladas al borde inferior del ROI.
   - **Guardia facial 100% offline (`OfflineFaceGuard`):** Cascada Haar nativa de OpenCV sobre miniatura `160×120` (`~2–3 ms`) que rechaza cualquier solapamiento facial (reforzando además la Regla 12 de privacidad).
2. **Modo Foco Único (`scan_mode = "single"`) por Defecto + Selector `Multi-Objeto`:**
   - En cámara en vivo, se prioriza el único objeto protagonista (45% cercanía al centro del ROI, 35% confianza, 20% tamaño discreto).
   - Un control en la barra del Kiosco (`Banda (1 obj)` ↔ `Multi-objeto`, sincronizado por `POST /api/vision/scan-mode` y WS `set_scan_mode`) permite alternar instantáneamente al modo multi-objeto (Valor Agregado #4) durante la demostración.
3. **Estabilización Rápida Tipo Banda (`0.45 s` + `3` frames consistentes — Evolución de Regla 9):**
   - `waste_rules.json` v1.3.0 define `stabilization_seconds = 0.45`, `min_stable_frames = 3`, `dedup_cooldown_seconds = 1.2`, `grace_period = 0.25 s` y `TARGET_FPS = 12`.
   - Un objeto estacionario sigue bloqueado contra duplicados (`confirmed_stationary`), pero al retirarse de la zona se libera en `250 ms` para procesar el siguiente producto en `<= 0.5 s`.
4. **Checklist en Vivo (`ProcessedChecklistPanel.tsx`) + QR No Bloqueante:**
   - Al confirmarse cada producto, aparece el sello instantáneo `✓ PROCESADO Y AÑADIDO` sobre el video, suena el chime offline y el ítem entra al **Checklist en vivo** con contador acumulado y botón `Ver QR` bajo demanda (que cede automáticamente si entra otro objeto).

---

## 4. Impacto en Hardware y Riesgos Mitigados

- **CPU (`i5-1135G7`):** Etapa 1 baja de `155 ms` a `~69–90 ms` (`+42%` más rápida), sosteniendo `10–12 FPS` estables en vivo. En modo Foco Único, Etapa 2 solo evalúa **1 recorte por objeto nuevo** (`~177 ms`, `< 0.1 ms` en caché).
- **RAM y Almacenamiento:** `ecovision_waste_det_256.onnx` ocupa `76.5 MB` (idéntico footprint en disco/RAM que `320px`, sin dependencias nuevas).
- **Resiliencia Offline:** 100% local (OpenCV Haar + ONNX Runtime CPU + SVG QR).
