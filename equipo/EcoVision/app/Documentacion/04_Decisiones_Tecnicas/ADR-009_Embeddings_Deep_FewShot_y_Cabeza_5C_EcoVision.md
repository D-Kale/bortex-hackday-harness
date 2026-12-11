# ADR-009: Embeddings Semánticos Deep Few-Shot 768-D y Cabeza Clasificadora Especializada de 5 Clases (`EcoVision5CHead`)

- **Estado:** Aprobado, Validado Empíricamente y Promovido por Puerta Regla 16
- **Fecha:** 2026-12-10
- **Extiende:** `ADR-007` (Pipeline Híbrido Etapa 1 + Etapa 2) y `ADR-008` (Modo Banda Rápida `<= 0.5 s` + ROI + Filtro Anti-Persona)
- **Reglas asociadas:** Reglas 6, 7, 8, 9, 10, 12 y 16 de `reglamento_ecovision.md`

---

## 1. Contexto y Limitaciones Identificadas

Con `ADR-008` (`YOLO11m-256 + SigLIP2-10c` en ROI con estabilización de `0.45 s`), la velocidad de detección y el rechazo de camisa/rostro quedaron resueltos, pero persistían dos límites medidos empíricamente:

1. **Techo de la categoría `No Reciclable` (`F1 = 0.523`–`0.584`):** La cabeza original de `SigLIP2` predice 10 clases genéricas mapeadas manualmente a 5 categorías EcoVision, debilitando la discriminación de residuos no reciclables y empaques mixtos.
2. **Sensibilidad lumínica del Active Learning HSV 48-D:** El descriptor manual `PrototypeMemory v1` (48 dimensiones HSV/Sobel) caía a **`20%` de recall (`5/25`)** bajo cambios reales de iluminación de webcam (`+25%` brillo o `-22%` oscuridad) y presentaba `36.0%` de falsos overrides.

---

## 2. Arquitectura Implementada (`+0.049 ms` en CPU, 0 Dependencias Nuevas, 100% Offline)

### Mejora 1 — `SigLIP2` Dual-Output (`logits` + `embedding` 768-D) y `PrototypeMemory v2.0.0`
- Verificamos en `SiglipForImageClassification.forward()` que el modelo calcula internamente `emb = torch.mean(vision_model(pixel_values).last_hidden_state, dim=1)` (`[1, 768]`, paridad exacta `0.0`).
- Re-exportamos `backend/weights/ecovision_material_cls_fp32.onnx` (`327.46 MB`) con salidas `["logits", "embedding"]` (`max_logit_diff = 0.000004`, `max_emb_diff = 0.000000`), obteniendo el vector semántico profundo `768-D` normalizado L2 en la **misma pasada ONNX (`0.0 ms` extra)**.
- Actualizamos `backend/app/vision/prototype_memory.py` a `schema_version = "2.0.0"`: al aprobar una muestra HITL en `PATCH /api/active-learning/{id}`, `VisionWorker.extract_crop_embedding()` guarda el vector `768-D` (con respaldo automático 48-D para modo Mock). La búsqueda coseno en tiempo real (`min_embedding_similarity = 0.91`) corre en `< 0.05 ms` en NumPy puro.

### Mejora 2 — Cabeza Especializada de 5 Clases (`EcoVision5CHead`, `ecovision_5c_head.npz`)
- Entrenada localmente en CPU (`scripts/vision/train_ecovision_5c_head.py`) sobre **`1,100` imágenes reales CC-BY-4.0 estrictamente disjuntas** (`220` por categoría):
  - `dmedhi/garbage-image-classification-detection` (**split `train`**, disjunto del split `validation` usado en evaluación)
  - `AI-ServicesBB/food-waste-dataset` (**split `test`**, disjunto del split `train` usado en evaluación)
  - `Project-AgML/BananaImageBD_ripeness_classification` (deduplicado por **SHA-256**: **`35` colisiones detectadas y excluidas**, garantizando **0% fuga de datos** contra las 300 imágenes del benchmark).
- Arquitectura: `Linear(768 → 128) + LayerNorm + GELU(tanh) + Dropout(0.35) + Linear(128 → 5)` con *embedding-space Gaussian noise* (`0.04`), *class-balanced cross-entropy*, *label smoothing 0.05* y calibración de temperatura (`T = 0.85`) + `fusion_alpha = 1.0` seleccionados **exclusivamente en validación interna 80/20** (`Macro F1 interno: 0.8117 → 0.9411`, `acc = 94.09%`).
- Exportada a `backend/weights/ecovision_5c_head.npz` (**`362.2 KB`**, `parity_diff = 0.0000000`) ejecutada en **NumPy puro (`p50 = 0.049 ms`)** en `backend/app/vision/ecovision_5c_head.py`, siempre **después** de la puerta anti-camisa/ropa (`stage2_ignore_classes: ["clothes", "shoes"]`).

---

## 3. Resultados Empíricos Reales — ANTES vs. DESPUÉS (Regla 16)

### A) Benchmark de 300 Imágenes Reales CC-BY-4.0 Nunca Vistas (60/clase, 0% Fuga SHA-256)

| Métrica | **ANTES** (`YOLO11m-256 + SigLIP2-10c`) | **DESPUÉS** (`YOLO11m-256 + SigLIP2-Dual + Cabeza 5C`) | Delta Real |
| :--- | :---: | :---: | :---: |
| **Precisión Confirmados (`>=60%`)** | `83.54%` (243) | **`90.56%` (233)** | **`+7.02 pts`** |
| **Accuracy sobre Detectados** | `82.2%` | **`89.1%`** | **`+6.90 pts`** |
| **Accuracy Global (300 imgs)** | `67.7%` | **`73.3%`** | **`+5.60 pts`** |
| **Macro F1** | `0.7385` | **`0.8010`** | **`+0.0625`** |
| **F1 `Plástico PET`** | `0.817` (`P=85.5% / R=78.3%`) | **`0.895` (`P=94.4% / R=85.0%`)** | **`+0.078`** |
| **F1 `Metales y Latas`** | `0.729` (`P=83.0% / R=65.0%`) | **`0.781` (`P=91.1% / R=68.3%`)** | **`+0.052`** |
| **F1 `Papel y Cartón`** | `0.718` (`P=86.1% / R=61.7%`) | **`0.714` (`P=92.1% / R=58.3%`)** | `+6.0% Precisión` |
| **F1 `Orgánico`** | `0.904` (`P=94.5% / R=86.7%`) | **`0.931` (`P=96.4% / R=90.0%`)** | **`+0.027`** |
| **F1 `No Reciclable`** | `0.523` (`P=59.6% / R=46.7%`) | **`0.684` (`P=72.2% / R=65.0%`)** | **`+0.161` (+30.8% rel.)** |
| **Latencia Cabeza 5C (NumPy puro)** | — | **`0.049 ms` (`p50`)** | Sin impacto en FPS |

### B) Benchmark Few-Shot Active Learning (25 Objetos × 5 Perturbaciones de Webcam = 125 Consultas)

| Métrica | **ANTES** (`HSV 48-D`, `cos >= 0.94`) | **DESPUÉS** (`Deep SigLIP2 768-D`, `cos >= 0.91`) | Mejora Real |
| :--- | :---: | :---: | :---: |
| **Recall Total (125 consultas)** | `68.0%` (`85/125`) | **`95.2%` (`119/125`)** | **`+27.2 pts`** |
| **Brillo `+25%`** | `20.0%` (`5/25`) | **`88.0%` (`22/25`)** | **`4.4× mejor`** |
| **Oscuridad `-22%`** | `20.0%` (`5/25`) | **`100.0%` (`25/25`)** | **`5.0× mejor`** |
| **Rotación `16°` / Recorte `12%` / Flip** | `25 / 25 / 25` | `23 / 24 / 25` | Alta estabilidad |
| **Falso Override (25 objetos no vistos)** | `36.0%` | **`12.0%`** | **`3.0× menor riesgo`** |

---

## 4. Impacto en Hardware y Decisión

- **Puerta de Promoción Regla 16:** **`APROBADA`** (`promoted=True`; `ecovision_5c_head.meta.json` reporta dinámicamente `90.56%` al Dashboard DATA y al PDF ESG).
- **Recursos:** `+362.2 KB` en disco (`backend/weights/`, gitignored), **`+0.049 ms`** CPU, `0` dependencias nuevas, `100%` offline y degradación segura si falta el archivo `.npz`.
