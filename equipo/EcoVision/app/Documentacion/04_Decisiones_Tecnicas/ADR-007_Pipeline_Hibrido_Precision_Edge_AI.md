# ADR-007: Pipeline Híbrido Edge AI de 2 Etapas (Localizador YOLO11-Waste + Especialista de Materiales SigLIP2 FP32 ONNX)

- **Estado:** Aprobado e Implementado
- **Fecha:** 2026-12-10
- **Reglas asociadas:** Reglas 6, 7, 8, 10, 11, 12 y 16 de `reglamento_ecovision.md`

---

## 1. Contexto y Problema

En la configuración baseline (`coco_fallback` con `yolov8n.pt`, 80 clases generales de COCO), la estación EcoVision no reconocía la mayoría de los residuos reales (latas de aluminio, cartón, papel, empaques, servilletas, vidrio o baterías): sobre un conjunto estratificado real de 300 imágenes etiquetadas CC-BY-4.0 (60 por categoría EcoVision), `coco_fallback` obtuvo apenas `25.7%` de tasa de detección, `12.3%` de accuracy global y `0.181` de Macro F1 (`0/60` en metales y latas).

Se requería elevar la precisión de clasificación de cualquier tipo de residuo al máximo nivel posible cumpliendo simultáneamente:
1. **100% offline en tiempo de ejecución** (cero APIs cloud, cero descargas en vivo).
2. **Hardware objetivo sin GPU:** Intel Core i5-1135G7 / 15.74 GB RAM, sosteniendo `>= 6 FPS` efectivos sin falsos positivos de fondo en la webcam.
3. **Respeto a la Fuente Única de Verdad (`waste_rules.json`)** y entrega del nombre específico en español del residuo detectado (`detected_item_es`), su contenedor y los Eco-Puntos ganados.

---

## 2. Alternativas Evaluadas Empíricamente (300 Imágenes Reales CC-BY-4.0)

| Alternativa Evaluada | Licencia | DetRate | Acc Global | Precisión (`>=60%`) | Macro F1 | Latencia CPU / Observación | Decisión |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `yolov8n.pt` (`coco_fallback`) | AGPL-3.0 | `25.7%` | `12.3%` | `59.1%` (44) | `0.181` | `32.6 ms` — sin latas/papel/cartón/no reciclables | **Descartada como principal** (solo fallback) |
| `yolov8s-worldv2.onnx` (Open-Vocab solo, 72 prompts) | AGPL-3.0 | `49.3%` | `24.3%` | `70.5%` (44) | `0.305` | `130.2 ms` — diluye confianza entre sinónimos | **Conservada como perfil secundario opcional** |
| `YOLO-World + SigLIP2 INT8` (cuantización dinámica QUInt8/QInt8) | AGPL-3.0 + Apache-2.0 | `52.7%` | `31.0%` | `74.7%` (95) | `0.394` | La cuantización dinámica INT8 en SigLIP2 degradó el recall de plástico de `85%` a `40%` (`-17 pts` de accuracy) | **Descartada** (pérdida severa por cuantización ViT) |
| **`khanhromvn/waste-detection-yolo11` (`320px` ONNX) + `prithivMLmods/Augmented-Waste-Classifier-SigLIP2` (FP32 ONNX + caché asíncrona 450 ms)** | **MIT + Apache-2.0** | **`90.0%`** | **`76.3%`** | **`84.85%` (264)** | **`0.801`** | **`74–105 ms` reposo (`9.4–13 FPS`), `134 ms` con objeto en caché asíncrona (`6.6 FPS`), `0` falsos positivos en webcam real** | **SELECCIONADA (Modo `hybrid_onnx`)** |

---

## 3. Decisión Arquitectónica

Adoptar un **pipeline híbrido local de 2 etapas en ONNX Runtime CPU puro (`hybrid_onnx`)**:

1. **Etapa 1 — Localizador Especializado de Residuos (`ecovision_waste_det_320.onnx`, 76.54 MB, licencia MIT):**
   - Exportado desde `khanhromvn/waste-detection-yolo11` (`waste_detection_yolo11m.pt`) a ONNX `imgsz=320`, `opset=17`.
   - Localiza hasta 4 residuos simultáneos en 3 flujos gruesos (`organic`, `recyclable`, `residual`) con `90.0%` de tasa de detección y **0 falsos positivos** verificados en la webcam real en reposo.
2. **Etapa 2 — Especialista de Materiales de Residuos (`ecovision_material_cls_fp32.onnx`, 327.47 MB, licencia Apache-2.0):**
   - Exportado sin pérdida numérica (`max_logit_diff = 0.000006`) desde `prithivMLmods/Augmented-Waste-Classifier-SigLIP2` (`google/siglip2-base-patch16-224`, 10 clases: `Battery`, `Biological`, `Cardboard`, `Clothes`, `Glass`, `Metal`, `Paper`, `Plastic`, `Shoes`, `Trash`).
   - Ejecutado **100% en `onnxruntime` CPU puro** (sin importar `transformers` ni acceder a red en arranque o ejecución) exclusivamente sobre recortes de bounding box en RAM (Regla 12: jamás guarda frames completos).
   - **Marginalización probabilística exacta:** las probabilidades softmax de subclases que pertenecen al mismo contenedor EcoVision (ej. `Paper + Cardboard -> paper_cardboard`, `Trash + Glass + Battery + Clothes + Shoes -> non_recyclable`) se suman antes de decidir la categoría ganadora.
   - **Caché espacial por IoU (`450 ms`) + refresco asíncrono en hilo único:** la primera aparición del objeto clasifica inmediatamente con máxima precisión; los frames consecutivos durante la estabilización de `1.5 s` reciben aciertos de caché (`< 0.1 ms`) y refrescan en segundo plano sin bloquear el video, sosteniendo `6.6 FPS` en vivo con objeto y `9.4–13 FPS` en reposo.
3. **Fusión Anti-Contaminación y Nombres en Español (SSOT en `waste_rules.json` v1.1.0):**
   - Si Etapa 1 detecta `residual` con alta confianza (`>= 0.60`) y Etapa 2 no supera `0.88` en reciclable, se rescata como `non_recyclable` para proteger la pureza de los contenedores reciclables.
   - Todo conflicto real cae intencionalmente por debajo de `0.60` para activar la tarjeta de incertidumbre del Kiosco (`UncertaintyCard`).
   - Cada detección entrega `detected_item_es` suavizado temporalmente en `MultiObjectStabilizer` hasta la confirmación (`batch_confirmed`), tarjeta QR y voz en español.

---

## 4. Impacto en Recursos (Medición Empírica en i5-1135G7 / 15.74 GB RAM)

- **Almacenamiento local (gitignored en `backend/weights/`):** `~404 MB` combinados (`76.5 MB` Etapa 1 + `327.5 MB` Etapa 2 FP32).
- **RAM del proceso backend autónomo en modo `hybrid_onnx`:** `~1.22 GB` (`< 8%` de los 15.74 GB disponibles).
- **Latencia y FPS:** `p50 = 104.9 ms` (`9.4 FPS`, `74–90 ms` en webcam real) en reposo y `p50 = 134.0 ms` (`6.6 FPS`) con objeto activo bajo caché asíncrona de `450 ms`.
- **Degradación segura:** si faltan los pesos en otro equipo, el motor degrada transparentemente a `open_vocab_onnx` → `yolo_onnx` (`ecovision_5c.onnx`) → `coco_fallback` → `mock`, reportándolo honestamente en `GET /api/health` y en el `ConnectionBadge` del Kiosco.
