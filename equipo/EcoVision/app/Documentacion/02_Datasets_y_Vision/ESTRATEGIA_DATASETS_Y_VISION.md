# Estrategia de Datasets, Visión Edge AI y Privacidad
## EcoVision (SortData)

> **Reglas aplicables:** Reglas 6, 8, 10, 12 y 16 de `reglamento_ecovision.md`  
> **Estado:** Actualizado con Pipeline Híbrido Edge AI (`ADR-007`) y métricas empíricas verificadas (2026-12-10)

---

## 1. Taxonomía de Clases del MVP (5 Clases)

El modelo de detección se enfoca en **5 clases operativas** que maximizan la precisión en CPU y mapean 1 a 1 con los contenedores del Kiosco definidos en `backend/config/waste_rules.json`:

| Class ID (YOLO) | `category_id` | Nombre Operativo | Ejemplos Representativos en Escena |
| :---: | :--- | :--- | :--- |
| `0` | `plastic_pet` | Plástico PET | Botellas de agua/refresco transparentes o tintadas, envases PET rígidos |
| `1` | `metal_cans` | Metales y Latas | Latas de aluminio de bebida, latas de conserva limpias |
| `2` | `paper_cardboard` | Papel y Cartón | Hojas de papel, cajas pequeñas de cartón, tubos de cartón, vasos de cartón limpios |
| `3` | `organic` | Orgánico | Cáscaras de fruta (plátano, naranja), manzanas, restos vegetales sólidos |
| `4` | `non_recyclable` | No Reciclable | Servilletas usadas, empaques metalizados (frituras), unicel/poliestireno, vasos sucios, bolsas contaminadas |

---

## 2. Fuentes de Datos Públicas, Licencias y Estrategia de Entrenamiento (Regla 12)

Ningún dataset se alojará dentro del repositorio Git (`datasets/` y `backend/weights/*.pt|*.onnx` permanecen en `.gitignore`). Toda fuente utilizada debe registrarse aquí con origen y licencia verificables:

| Fuente | Origen Verificable | Licencia | Uso en EcoVision |
| :--- | :--- | :--- | :--- |
| **TACO** (*Trash Annotations in Context*) | `https://github.com/pedropro/TACO` / `http://tacodataset.org` | MIT (código) / CC-BY 4.0 (imágenes) | Base principal de detección con bounding boxes reales (60 categorías originales remapeadas a las 5 clases EcoVision). |
| **TrashNet** | `https://github.com/garythung/trashnet` | MIT | Refuerzo de clasificación y generación de recortes/escenas para vidrio/metal/papel/plástico/basura. |
| **Micro-dataset Local EcoVision** | Capturas propias tomadas con la misma webcam del equipo de despliegue | Propiedad del equipo EcoVision (sin rostros ni datos personales) | *Fine-tuning* final de adaptación de dominio (iluminación, fondo y residuos locales reales del Hackday: 30–50 fotos por clase). |
| **Cola de Active Learning** | `backend/data/active_learning/images/` | Datos locales anónimos (solo bounding box) | Mejora continua *Human-in-the-Loop* exportable a formato YOLO. |
| **Modelo Etapa 1 (`khanhromvn/waste-detection-yolo11`)** | `https://huggingface.co/khanhromvn/waste-detection-yolo11` | MIT | Localizador YOLO11m de residuos (3 flujos: `organic`, `recyclable`, `residual`) exportado a `backend/weights/ecovision_waste_det_320.onnx` (`imgsz=320`, 76.5 MB). |
| **Modelo Etapa 2 (`prithivMLmods/Augmented-Waste-Classifier-SigLIP2`)** | `https://huggingface.co/prithivMLmods/Augmented-Waste-Classifier-SigLIP2` | Apache-2.0 | Especialista SigLIP2 (10 clases de materiales de residuos) exportado sin pérdida FP32 a `backend/weights/ecovision_material_cls_fp32.onnx` (327.5 MB). |
| **Set de Evaluación Empírica (300 imágenes reales)** | `dmedhi/garbage-image-classification-detection` + `Project-AgML/BananaImageBD_ripeness_classification` + `AI-ServicesBB/food-waste-dataset` (Hugging Face) | CC-BY-4.0 (las 3 fuentes) | Benchmark estratificado fuera de muestra (60 imágenes por cada una de las 5 categorías EcoVision) almacenado únicamente en `datasets/eval_benchmark/` (excluido de Git). |

### 2.1 Estrategia de Dos Niveles para Garantizar Velocidad y Estabilidad

1. **Nivel 1 — Modelo Fine-Tuned `ecovision_5c` (Objetivo de Demo):**
   - Arquitectura base: `YOLO11n` o `YOLOv8n` (Ultralytics, ~2.6M–3.2M parámetros).
   - Entrenamiento de *fine-tuning* sobre el dataset unificado (TACO remapeado + micro-dataset local de la webcam) ejecutado preferentemente en GPU gratuita externa (ej. Google Colab) para respetar la **Regla 10** (no saturar la laptop sin GPU durante horas), o en corridas cortas validadas en RAM/CPU si se requiere ajuste menor.
   - Exportación a **ONNX (`ecovision_5c.onnx`)** con `imgsz=416` o `640` para ejecución acelerada en **ONNX Runtime CPU** sobre Intel Core i5-1135G7.
2. **Nivel 2 — Perfil `coco_fallback` + `VISION_MOCK_MODE=true` (Resiliencia de Desarrollo y Contingencia):**
   - Permite probar la tubería completa OpenCV → YOLO → Tracker → WebSocket incluso antes de culminar el fine-tuning, mapeando clases COCO compatibles (`bottle`, `apple`, `banana`, `book`, `cup`, etc.) según `waste_rules.json`.
   - `VISION_MOCK_MODE=true` inyecta frames sintéticos etiquetados y deterministas para pruebas automatizadas (`pytest`), desarrollo sin cámara y contingencia en demo.
   - El endpoint `GET /api/health` expone explícitamente cuál modo está activo (`yolo_onnx`, `yolo_cpu`, `coco_fallback` o `mock`) en cumplimiento de la **Regla 16**.

---

## 3. Pipeline de Inferencia Edge AI en CPU (i5-1135G7)

```text
[Webcam 640x480 / Mock]
        │ (hilo productor único con drop de frames atrasados)
        ▼
[Preprocesamiento 416x416 o 640x640]
        │ (OMP_NUM_THREADS=4, target 6–8 FPS)
        ▼
[YOLOv8n / YOLO11n (ONNX Runtime CPU o PyTorch CPU)]
        │ (conf_raw >= 0.25 para capturar casos dudosos < 0.60, NMS IoU=0.45)
        ▼
[Mapeo de Clases vía waste_rules.json (SSOT)]
        │ (máx. 4 detecciones simultáneas ordenadas izquierda→derecha)
        ▼
[Multi-Object IoU Tracker + Estabilizador 1.5s + Cooldown 3.0s]
        │
        ├──► conf < 0.60 ──► Estado `low_confidence` (alerta girar objeto / redirigir / corregir)
        └──► conf >= 0.60 por >= 1.5s continuos ──► Confirmación de Lote + Registro SQLite + QR
```

### 3.1 Manejo de Incertidumbre (`confianza < 0.60`)
- El modelo detecta con umbral interno bajo (`conf_raw = 0.30`) para distinguir entre "no hay objeto" (`idle`) y "hay un objeto pero no estoy seguro" (`low_confidence`, `0.30 <= conf < 0.60`).
- Cuando la detección permanece en el rango `[0.30, 0.60)`, el sistema **NO** suma un reciclaje erróneo automáticamente: muestra la tarjeta de incertidumbre solicitando girar el objeto o elegir entre **"Enviar a No Reciclable (Evitar contaminación)"** o **"¿Error? Corregir"**.

---

## 4. Política de Privacidad en Active Learning (Regla 12)

Para proteger la privacidad de las personas frente a la estación:
1. **Recorte estricto por Bounding Box:** Al pulsar *"¿Error? Corregir"*, el módulo `app/vision/cropper.py` recorta exclusivamente el rectángulo `[x1, y1, x2, y2]` del objeto detectado (con un margen máximo acotado del `5%` para no cortar bordes del residuo, recortado a los límites del frame).
2. **Prohibición de persistir frames completos:** El último frame de cámara vive **solo en RAM** (buffer circular de 1 frame sobreescrito a 6–8 Hz) y **jamás** se guarda completo en disco.
3. **Almacenamiento aislado y excluido de Git:** Los recortes se guardan en `backend/data/active_learning/images/` con nombres UUID no identificables (`crop_YYYYMMDD_<hex8>.jpg`) y están excluidos en `.gitignore`.
4. **Sanitización de acceso:** El endpoint `GET /api/active-learning/images/{crop_filename}` valida estrictamente el patrón de nombre de archivo y prohíbe `..`, `/` o `\` para impedir *path traversal*.

---

## 5. Plantilla de Registro de Métricas Empíricas (Se llena SOLO tras ejecutar pruebas — Regla 16)

> **Prohibición estricta:** Los valores siguientes permanecerán en `PENDIENTE DE MEDICIÓN` hasta ejecutar `scripts/vision/benchmark_cpu.py` y evaluar el modelo real en Fase 2. Nunca inventar cifras de mAP ni FPS.

### 5.1 Benchmark de Rendimiento en Hardware Objetivo (Intel Core i5-1135G7 / 15.74 GB RAM / Sin GPU)

Medición real ejecutada el `2026-12-09` con `scripts/vision/benchmark_cpu.py` (`OMP_NUM_THREADS=4`, `torch 2.15.0+cpu`, `onnxruntime 1.32.0`, `ultralytics 8.4.231`):

| Motor / Peso | `imgsz` | Latencia p50 (ms) | Latencia p95 (ms) | FPS Efectivos (sin tope) | Uso CPU Norm. (%) | RAM Proceso (MB) | Fecha Medición |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `VISION_MOCK_MODE=true` | `640x480` | `1.75` | `2.54` | `514.05` | `12.5%` | `50.1` | 2026-12-09 |
| `yolov8n.pt` (PyTorch CPU) | `416` | `32.59` | `37.41` | `30.24` | `73.8%` | `369.4` | 2026-12-09 |
| `yolov8n.onnx` (ONNX Runtime CPU) | `416` | `27.52` | `31.04` | `36.05` | `58.5%` | `426.1` | 2026-12-09 |
| `hybrid_onnx` reposo (`ecovision_waste_det_320.onnx`) | `320` | `104.9` *(74–90 ms webcam real)* | `128.1` | `9.4` *(~11.5 webcam)* | `57.3%` | `1225.2` *(proceso autónomo)* | 2026-12-10 |
| `hybrid_onnx` con objeto (caché asíncrona `450 ms`) | `320 + 224` | `134.0` | `208.6` | `6.6` | `72.6%` | `1225.2` *(proceso autónomo)* | 2026-12-10 |
| `stage2_siglip2_fp32` (recorte individual sin caché) | `224` | `240.5` | `280.1` | `4.1` | `47.6%` | `1225.2` | 2026-12-10 |

> **Observación operativa:** En ejecución real dentro de `VisionWorker`, el bucle opera a `TARGET_FPS=8`. En modo `hybrid_onnx` (`ADR-007`), la webcam real en reposo corre a `74–90 ms` (`11–13 FPS`, **0 falsos positivos**) y al sostener un residuo frente al lente el caché espacial con refresco en segundo plano (`450 ms`) sostiene `6.6 FPS` efectivos (`>= 6 FPS`, Regla 10) con `~1.22 GB` de RAM (< 8% de los 15.74 GB disponibles).

### 5.2 Métricas Empíricas de Calidad de Clasificación (300 Imágenes Reales CC-BY-4.0, 60/clase)

Medición real ejecutada el `2026-12-10` con `scripts/vision/evaluate_precision.py` sobre 300 imágenes reales fuera de muestra (`60` por cada una de las 5 categorías EcoVision):

| Motor / Versión | Tasa Detección | Accuracy Global (300) | Accuracy Detectados | Precisión Auto-Confirm (`>= 60%`) | Macro F1 | Notas |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `coco_fallback` (`yolov8n.pt`, ANTES) | `25.7%` | `12.3%` | `48.0%` | `59.1%` (44) | `0.181` | Sin latas (`0/60`), cartón ni contaminantes |
| `open_vocab_onnx` (`yolov8s-worldv2.onnx`, 72 prompts) | `49.3%` | `24.3%` | `49.3%` | `70.5%` (44) | `0.305` | Perfil secundario opcional |
| `stage2_siglip2_int8_only` (INT8 descartado) | `100.0%` | `66.3%` | `66.3%` | `72.4%` (228) | `0.656` | Cuantización INT8 degradó plástico a `40%` recall |
| `stage2_siglip2_fp32_only` (solo clasificador) | `100.0%` | `84.3%` | `84.3%` | `86.5%` (282) | `0.838` | Techo de clasificación por recorte sin localizador |
| **`hybrid_onnx` (Producción: `YOLO11-320 + SigLIP2-FP32`)** | **`90.0%`** | **`76.3%`** | **`84.8%`** | **`84.85%` (264)** | **`0.801`** | **4.4× Macro F1 vs. baseline; 0 falsos positivos en webcam** |

#### Desglose Empírico por Categoría — `hybrid_onnx` (Producción)

| Categoría EcoVision | Precisión | Recall | F1-Score | Aciertos (TP / 60) |
| :--- | :---: | :---: | :---: | :---: |
| **Plástico PET** (`plastic_pet`) | `90.7%` | `81.7%` | `0.860` | `49 / 60` |
| **Metales y Latas** (`metal_cans`) | `83.0%` | `73.3%` | `0.779` | `44 / 60` |
| **Papel y Cartón** (`paper_cardboard`) | `88.5%` | `76.7%` | `0.821` | `46 / 60` |
| **Orgánico** (`organic`) | `91.8%` | `93.3%` | `0.926` | `56 / 60` |
| **No Reciclable** (`non_recyclable`) | `68.0%` | `56.7%` | `0.618` | `34 / 60` |
