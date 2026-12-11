# Arquitectura Inicial del Sistema
## EcoVision (SortData) — Estación Inteligente de Clasificación y Analítica de Residuos

> **Estado del documento:** Vigente — Línea Base Fase 0  
> **Fecha:** 2026-12-09  
> **Reglas rectoras:** Reglas 6, 7, 8, 9, 10, 11, 12 y 16 de `reglamento_ecovision.md`

---

## 1. Visión Arquitectónica y Principios de Diseño

**EcoVision** sigue una arquitectura modular monolítica-local desacoplada en **tres capas** que operan 100% en el equipo anfitrión (*Edge AI*), sin dependencia de servicios externos ni conexión a internet durante la clasificación o demostración:

1. **Capa de Visión Edge AI (`backend/app/vision/`):** Captura frames de webcam vía OpenCV (o genera escenas sintéticas reproducibles mediante `VISION_MOCK_MODE=true`), ejecuta inferencia local en CPU con YOLOv8n / YOLO11n (PyTorch u ONNX Runtime), realiza seguimiento multi-objeto por IoU y aplica estabilización continua de `1.5s` antes de emitir eventos confirmados.
2. **Capa Backend, Datos y Analítica (`backend/app/`):** FastAPI expone contratos REST, streaming MJPEG (`GET /api/vision/stream`) y canales WebSocket (`/ws/kiosk`, `/ws/dashboard`). Persiste telemetría estructurada en SQLite (vía SQLModel, migrable a PostgreSQL/Supabase), gestiona la cola de *Active Learning* (recortes limitados a bounding box), calcula KPIs ESG / llenado predictivo / ETA / contaminación evitada, genera reportes PDF/CSV offline y controla el Modo Demo reversible.
3. **Capa de Interfaz Visual (`frontend/src/`):** Aplicación Next.js (App Router) + TypeScript estricto + Tailwind CSS que consume dinámicamente `GET /api/config/waste-rules` (Fuente Única de Verdad) y presenta tres experiencias:
   - **`/kiosk`:** Pantalla frontal de lectura <2s con overlay vectorial multi-objeto, daltonismo (color + forma geométrica + texto), voz Web Speech API, micro-educación, corrección *Active Learning* y QR local.
   - **`/dashboard`:** Panel DATA en tiempo real con métricas ESG, horas pico, predicción de llenado y ETA, alertas `>=80%`, contaminación evitada, bandeja de *Active Learning*, exportación 1 clic PDF/CSV y controles de Modo Demo.
   - **`/claim/[token]`:** Vista móvil accesible vía QR para consultar impacto personal/de equipo y reclamar Eco-Puntos.

### 1.1 Presupuesto de Hardware Objetivo (Regla 10)

| Recurso | Especificación Disponible | Presupuesto Operativo EcoVision |
| :--- | :--- | :--- |
| **CPU** | Intel Core i5-1135G7 (4C / 8T) | Inferencia limitada a 4 hilos (`OMP_NUM_THREADS=4`); tasa controlada a `6–8 FPS` en `640x480` con descarte de frames atrasados (*frame dropping*). |
| **RAM** | 16 GB | Backend + Modelo YOLO nano + OpenCV: `< 1.2 GB`; Next.js + Chromium: `< 1.5 GB`. Margen libre > 12 GB. |
| **GPU** | Integrada (sin CUDA) | Ejecución 100% CPU (PyTorch CPU / ONNX Runtime CPU). |
| **Red** | Opcional / Offline | 100% funcional en `localhost` sin Wi-Fi; soporte LAN local opcional para escaneo QR móvil. |

---

## 2. Diagramas de Arquitectura y Flujo en Tiempo Real

### 2.1 Arquitectura de Componentes

```mermaid
flowchart LR
    subgraph Hardware["Hardware Local (Edge)"]
        CAM["Webcam USB / Integrada<br/>640x480"]
        MOCK["Mock Vision Provider<br/>VISION_MOCK_MODE=true"]
    end

    subgraph Backend["Backend FastAPI (Python 3.11+ / Puerto 8000)"]
        RULES["waste_rules.json<br/>Fuente Unica de Verdad"]
        VW["VisionWorker Thread<br/>YOLO nano + IoU Tracker + 1.5s"]
        MJPEG["MJPEG Stream<br/>GET /api/vision/stream"]
        WSK["WebSocket Hub<br/>/ws/kiosk y /ws/dashboard"]
        SVC["Servicios de Dominio<br/>Telemetry, Bins/ETA, ESG,<br/>ActiveLearning, QR, Demo"]
        REP["Report Generator<br/>ReportLab PDF + CSV"]
        DB[("SQLite Local<br/>backend/data/ecovision.db")]
        CROPS[("Active Learning Crops<br/>backend/data/active_learning/images/")]
    end

    subgraph Frontend["Frontend Next.js (TypeScript / Puerto 3000)"]
        KIOSK["/kiosk<br/>Video + Canvas + Voz + QR"]
        DASH["/dashboard<br/>Analitica DATA + ESG + Demo"]
        CLAIM["/claim/token<br/>Eco-Puntos Movil"]
    end

    CAM --> VW
    MOCK --> VW
    RULES --> VW
    RULES --> SVC
    VW --> MJPEG
    VW --> WSK
    VW --> SVC
    SVC --> DB
    SVC --> CROPS
    SVC --> REP
    SVC --> WSK

    MJPEG --> KIOSK
    WSK <--> KIOSK
    WSK <--> DASH
    SVC <--> KIOSK
    SVC <--> DASH
    SVC <--> CLAIM
    REP --> DASH
```

### 2.2 Flujo en Tiempo Real: Detección, Estabilización `1.5s` y Registro

```mermaid
sequenceDiagram
    participant U as Usuario
    participant V as VisionWorker (YOLO + Tracker)
    participant API as FastAPI Services + SQLite
    participant K as Frontend /kiosk
    participant D as Frontend /dashboard

    U->>V: Acerca 1 o mas residuos a la camara
    loop Cada frame (6-8 FPS, 640x480)
        V->>V: Inferencia YOLO nano + mapeo waste_rules.json
        V->>V: Matching IoU por objeto + reloj de estabilidad
        V-->>K: WS /ws/kiosk (frame_telemetry: bboxes, progress 0..1, state)
        K->>K: Dibuja bboxes en Canvas + muestra guia color/forma + voz (si cambia)
    end
    Note over V: Objeto(s) estable(s) >= 1.5s y confianza >= 0.60
    V->>API: confirm_batch(detections, team_code, frame_buffer)
    API->>API: Transaccion SQLite: waste_events + bin_states + teams + qr_token
    API-->>K: WS /ws/kiosk (batch_confirmed: event_ids, points, qr_token, bin_alerts)
    API-->>D: WS /ws/dashboard (event_recorded + bin_status_updated)
    K->>K: Muestra confirmacion + QR local + racha + activa cooldown 3.0s
    opt Usuario pulsa "Error? Corregir"
        U->>K: Selecciona categoria correcta
        K->>API: POST /api/active-learning/correct
        API->>API: Recorta SOLO bounding box en disco + inserta en active_learning_queue
        API-->>D: WS /ws/dashboard (active_learning_added)
    end
```

---

## 3. Estructura Objetivo del Repositorio (Fases 1–5)

```text
EcoVision/
├── .env.example
├── .gitignore
├── README.md
├── reglamento_ecovision.md
├── contexto_del_proyecto_ecovision.md
├── Documentacion/
├── Fases de implementacion/
├── backend/
│   ├── pyproject.toml / requirements.txt
│   ├── config/
│   │   └── waste_rules.json                  # Fuente unica de verdad (Regla 7)
│   ├── data/                                 # Excluida de Git (Regla 13)
│   │   ├── ecovision.db
│   │   └── active_learning/
│   │       ├── images/                       # Solo recortes de bounding box (Regla 12)
│   │       └── exports/                      # Lotes YOLO exportados
│   ├── weights/                              # Excluida de Git salvo manifiesto/README
│   │   └── README.md
│   ├── app/
│   │   ├── main.py                           # FastAPI app, lifespan, CORS, routers
│   │   ├── core/
│   │   │   ├── config.py                     # Settings Pydantic desde .env
│   │   │   ├── logging_config.py             # Logging estructurado
│   │   │   └── rules_loader.py               # Carga y validacion estricta de waste_rules.json
│   │   ├── db/
│   │   │   ├── session.py                    # Engine SQLite (WAL mode) + get_session
│   │   │   ├── models.py                     # Modelos SQLModel
│   │   │   └── init_db.py                    # Inicializacion idempotente de tablas, bins y teams base
│   │   ├── schemas/                          # Esquemas Pydantic Request/Response/WS
│   │   │   ├── rules.py
│   │   │   ├── vision.py
│   │   │   ├── events.py
│   │   │   ├── analytics.py
│   │   │   ├── active_learning.py
│   │   │   ├── gamification.py
│   │   │   └── demo.py
│   │   ├── vision/
│   │   │   ├── base.py                       # Interfaz abstracta VisionDetector
│   │   │   ├── yolo_detector.py              # Ultralytics YOLOv8n/11n + ONNX Runtime CPU
│   │   │   ├── mock_detector.py              # Escenarios deterministas VISION_MOCK_MODE=true
│   │   │   ├── tracker.py                    # Multi-object IoU tracker + estabilizacion 1.5s + cooldown
│   │   │   ├── cropper.py                    # Recorte estricto de bounding box (privacidad Regla 12)
│   │   │   └── worker.py                     # Hilo productor OpenCV/Mock + buffer MJPEG + callbacks
│   │   ├── services/
│   │   │   ├── telemetry_service.py          # Registro transaccional de eventos y lotes
│   │   │   ├── bin_service.py                # Estado de contenedores, prediccion de llenado y ETA
│   │   │   ├── analytics_service.py          # KPIs ESG, series temporales, horas pico, contaminacion evitada
│   │   │   ├── active_learning_service.py    # Correcciones, cola HITL y exportacion formato YOLO
│   │   │   ├── report_service.py             # Generacion PDF (ReportLab) y CSV UTF-8 con BOM
│   │   │   ├── gamification_service.py       # Equipos, rachas y tokens QR /claim
│   │   │   └── demo_service.py               # Seed realista y reset reversible (Regla 16)
│   │   └── api/
│   │       ├── deps.py
│   │       ├── routes/
│   │       │   ├── health.py
│   │       │   ├── config.py
│   │       │   ├── vision.py
│   │       │   ├── events.py
│   │       │   ├── analytics.py
│   │       │   ├── reports.py
│   │       │   ├── active_learning.py
│   │       │   ├── gamification.py
│   │       │   └── demo.py
│   │       └── ws/
│   │           └── manager.py                # ConnectionManager para /ws/kiosk y /ws/dashboard
│   └── tests/
│       ├── conftest.py
│       ├── test_rules_and_db.py
│       ├── test_tracker_and_vision.py
│       ├── test_analytics_and_bins.py
│       ├── test_active_learning.py
│       ├── test_reports_esg.py
│       ├── test_gamification_qr.py
│       └── test_demo_seed_reset.py
├── scripts/
│   ├── vision/
│   │   ├── benchmark_cpu.py                  # Mide FPS, latencia p50/p95, RAM y CPU reales
│   │   ├── prepare_dataset.py                # Unificacion y remapeo TACO/TrashNet -> 5 clases
│   │   └── export_onnx.py                    # Exporta modelo fine-tuned .pt -> .onnx CPU
│   └── dev/
│       └── start_local.ps1                   # Arranque coordinado local en Windows
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    └── src/
        ├── app/
        │   ├── layout.tsx
        │   ├── page.tsx                      # Portal de acceso rapido a /kiosk y /dashboard
        │   ├── kiosk/page.tsx                # Modo Kiosco (Front-facing)
        │   ├── dashboard/page.tsx            # Dashboard DATA (Back-facing)
        │   └── claim/[token]/page.tsx        # Vista movil Eco-Puntos QR
        ├── types/
        │   └── ecovision.ts                  # Contrato TypeScript sincronizado con Pydantic
        ├── lib/
        │   ├── api.ts                        # Cliente HTTP tipado y manejo de errores offline
        │   ├── ws.ts                         # Reconexion automatica exponencial WebSocket
        │   └── speech.ts                     # Controlador Web Speech API sin solapamiento
        ├── hooks/
        │   ├── useWasteRules.ts
        │   ├── useKioskSocket.ts
        │   └── useDashboardSocket.ts
        └── components/
            ├── shared/
            │   ├── BinShapeIcon.tsx          # Formas geometricas SVG accesibles (daltonismo)
            │   ├── ConnectionBadge.tsx
            │   └── DataScopeBadge.tsx        # Indicador Real vs Demo (Regla 16)
            ├── kiosk/
            │   ├── VideoOverlayCanvas.tsx    # Video MJPEG + Canvas bboxes numeradas
            │   ├── DisposalInstructionPanel.tsx # Vista simple o split multi-objeto (<2s)
            │   ├── UncertaintyCard.tsx       # Flujo <60% confianza
            │   ├── CorrectionModal.tsx       # Modal "Error? Corregir" (Active Learning)
            │   ├── QrRewardCard.tsx          # QR local SVG + Eco-Puntos + racha
            │   └── VoiceControlBar.tsx       # Mute/Unmute + selector de equipo
            └── dashboard/
                ├── KpiSummaryGrid.tsx
                ├── MaterialDistributionChart.tsx
                ├── PeakHoursChart.tsx
                ├── BinCapacityPanel.tsx      # Llenado %, ETA vaciado, alerta >=80%, vaciar
                ├── ContaminationCard.tsx     # Indice Contaminacion Evitada
                ├── ActiveLearningTable.tsx   # Revision de crops y exportacion YOLO
                ├── EsgExportBar.tsx          # Descarga PDF / CSV en 1 clic
                └── DemoControlPanel.tsx      # Seed, simulador escenarios, Reset reversible
```

---

## 4. Esquema de Base de Datos SQLite (Compatible PostgreSQL / Supabase)

Se utilizará **SQLModel** sobre **SQLite** en modo `WAL` (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`) para permitir lecturas concurrentes del dashboard mientras el motor de visión escribe eventos, evitando dependencias de servidor de base de datos y garantizando compatibilidad directa de DDL con PostgreSQL/Supabase mediante cambio único de `DATABASE_URL`.

### 4.1 Diagrama Entidad-Relación

```mermaid
erDiagram
    TEAMS ||--o{ WASTE_EVENTS : "acumula"
    TEAMS ||--o{ QR_CLAIM_TOKENS : "recibe"
    BIN_STATES ||--o{ BIN_EMPTYING_LOGS : "registra"
    BIN_STATES ||--o{ WASTE_EVENTS : "clasifica"
    WASTE_EVENTS ||--o{ ACTIVE_LEARNING_QUEUE : "corrige"

    TEAMS {
        int id PK
        string team_code UK
        string name
        string department
        int total_points
        int total_items
        float total_co2_saved_g
        int current_streak
        int best_streak
        bool is_default
        datetime created_at
    }

    BIN_STATES {
        string category_id PK
        int current_items_count
        float current_weight_g
        float current_volume_ml
        int max_capacity_items
        float max_capacity_volume_ml
        float fill_percentage
        bool alert_active
        datetime last_emptied_at
        datetime updated_at
    }

    BIN_EMPTYING_LOGS {
        int id PK
        string category_id FK
        float fill_percentage_before
        int items_count_before
        float weight_g_before
        string operator_note
        bool is_demo
        datetime emptied_at
    }

    WASTE_EVENTS {
        int id PK
        string session_batch_id
        string track_id
        string category_id FK
        float confidence
        string detection_source
        float estimated_weight_g
        float estimated_volume_ml
        float co2_saved_g
        int eco_points_awarded
        string team_code FK
        bool is_recyclable
        bool is_contamination_prevented
        string contamination_reason
        bool is_corrected
        bool is_demo
        datetime created_at
    }

    ACTIVE_LEARNING_QUEUE {
        int id PK
        int event_id FK
        string crop_filename
        string original_category_id
        float original_confidence
        string corrected_category_id
        string bbox_normalized_json
        string frame_resolution
        string status
        string notes
        bool is_demo
        datetime created_at
        datetime reviewed_at
    }

    QR_CLAIM_TOKENS {
        string token PK
        string session_batch_id
        string team_code FK
        int points
        float co2_saved_g
        int items_count
        string categories_summary_json
        bool claimed
        string claimed_by_label
        datetime claimed_at
        datetime expires_at
        bool is_demo
        datetime created_at
    }

    DEMO_RUNS {
        int id PK
        string scenario_name
        int events_inserted
        bool active
        datetime created_at
        datetime cleared_at
    }
```

### 4.2 Definición Detallada de Tablas e Índices

| Tabla | Columna | Tipo SQL | Restricciones / Notas |
| :--- | :--- | :--- | :--- |
| **`teams`** | `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| | `team_code` | `VARCHAR(24)` | `UNIQUE NOT NULL`, índice. Ej: `ING`, `DIS`, `OPS`, `VIS` |
| | `name` | `VARCHAR(80)` | `NOT NULL` |
| | `department` | `VARCHAR(80)` | `NOT NULL` |
| | `total_points` | `INTEGER` | `NOT NULL DEFAULT 0` |
| | `total_items` | `INTEGER` | `NOT NULL DEFAULT 0` |
| | `total_co2_saved_g` | `REAL` | `NOT NULL DEFAULT 0.0` |
| | `current_streak` | `INTEGER` | `NOT NULL DEFAULT 0` |
| | `best_streak` | `INTEGER` | `NOT NULL DEFAULT 0` |
| | `is_default` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `created_at` | `TIMESTAMP` | `NOT NULL` (UTC ISO-8601) |
| **`bin_states`** | `category_id` | `VARCHAR(32)` | `PRIMARY KEY` (sincronizado con `waste_rules.json`) |
| | `current_items_count` | `INTEGER` | `NOT NULL DEFAULT 0` |
| | `current_weight_g` | `REAL` | `NOT NULL DEFAULT 0.0` |
| | `current_volume_ml` | `REAL` | `NOT NULL DEFAULT 0.0` |
| | `max_capacity_items` | `INTEGER` | `NOT NULL` |
| | `max_capacity_volume_ml` | `REAL` | `NOT NULL` |
| | `fill_percentage` | `REAL` | `NOT NULL DEFAULT 0.0` (`0.0` a `100.0`) |
| | `alert_active` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` (`true` si `>= 80.0`) |
| | `last_emptied_at` | `TIMESTAMP` | `NOT NULL` |
| | `updated_at` | `TIMESTAMP` | `NOT NULL` |
| **`bin_emptying_logs`** | `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| | `category_id` | `VARCHAR(32)` | `NOT NULL REFERENCES bin_states(category_id)` |
| | `fill_percentage_before` | `REAL` | `NOT NULL` |
| | `items_count_before` | `INTEGER` | `NOT NULL` |
| | `weight_g_before` | `REAL` | `NOT NULL` |
| | `operator_note` | `VARCHAR(200)` | `NULL` |
| | `is_demo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `emptied_at` | `TIMESTAMP` | `NOT NULL`, índice |
| **`waste_events`** | `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| | `session_batch_id` | `VARCHAR(36)` | `NOT NULL`, índice (agrupa lote multi-objeto) |
| | `track_id` | `VARCHAR(36)` | `NULL` |
| | `category_id` | `VARCHAR(32)` | `NOT NULL REFERENCES bin_states(category_id)`, índice |
| | `confidence` | `REAL` | `NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0)` |
| | `detection_source` | `VARCHAR(24)` | `NOT NULL` (`live_yolo`, `mock_vision`, `manual_kiosk`, `demo_seed`) |
| | `estimated_weight_g` | `REAL` | `NOT NULL` |
| | `estimated_volume_ml` | `REAL` | `NOT NULL` |
| | `co2_saved_g` | `REAL` | `NOT NULL` |
| | `eco_points_awarded` | `INTEGER` | `NOT NULL` |
| | `team_code` | `VARCHAR(24)` | `NULL REFERENCES teams(team_code)`, índice |
| | `is_recyclable` | `BOOLEAN` | `NOT NULL` |
| | `is_contamination_prevented` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `contamination_reason` | `VARCHAR(48)` | `NULL` (`non_recyclable_intercepted`, `low_confidence_redirected`, `manual_correction_prevented`) |
| | `is_corrected` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `is_demo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE`, índice |
| | `created_at` | `TIMESTAMP` | `NOT NULL`, índice compuesto `(is_demo, created_at)` |
| **`active_learning_queue`** | `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| | `event_id` | `INTEGER` | `NULL REFERENCES waste_events(id)` |
| | `crop_filename` | `VARCHAR(128)` | `NOT NULL` (archivo en `backend/data/active_learning/images/`) |
| | `original_category_id` | `VARCHAR(32)` | `NOT NULL` |
| | `original_confidence` | `REAL` | `NOT NULL` |
| | `corrected_category_id` | `VARCHAR(32)` | `NOT NULL` |
| | `bbox_normalized_json` | `TEXT` | `NOT NULL` JSON `{"x1":0..1,"y1":0..1,"x2":0..1,"y2":0..1}` |
| | `frame_resolution` | `VARCHAR(24)` | `NOT NULL` (ej. `"640x480"`) |
| | `status` | `VARCHAR(16)` | `NOT NULL DEFAULT 'pending'` (`pending`, `verified`, `exported`, `discarded`) |
| | `notes` | `VARCHAR(240)` | `NULL` |
| | `is_demo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `created_at` | `TIMESTAMP` | `NOT NULL`, índice |
| | `reviewed_at` | `TIMESTAMP` | `NULL` |
| **`qr_claim_tokens`** | `token` | `VARCHAR(32)` | `PRIMARY KEY` (URL-safe aleatorio) |
| | `session_batch_id` | `VARCHAR(36)` | `NOT NULL`, índice |
| | `team_code` | `VARCHAR(24)` | `NULL REFERENCES teams(team_code)` |
| | `points` | `INTEGER` | `NOT NULL` |
| | `co2_saved_g` | `REAL` | `NOT NULL` |
| | `items_count` | `INTEGER` | `NOT NULL` |
| | `categories_summary_json` | `TEXT` | `NOT NULL` |
| | `claimed` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `claimed_by_label` | `VARCHAR(60)` | `NULL` |
| | `claimed_at` | `TIMESTAMP` | `NULL` |
| | `expires_at` | `TIMESTAMP` | `NOT NULL` |
| | `is_demo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| | `created_at` | `TIMESTAMP` | `NOT NULL` |
| **`demo_runs`** | `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| | `scenario_name` | `VARCHAR(64)` | `NOT NULL` |
| | `events_inserted` | `INTEGER` | `NOT NULL` |
| | `active` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| | `created_at` | `TIMESTAMP` | `NOT NULL` |
| | `cleared_at` | `TIMESTAMP` | `NULL` |

> **Regla de integridad Real vs. Demo (Regla 16):** Al ejecutar `POST /api/demo/reset` con `scope="demo_only"`, se eliminan los registros con `is_demo = True` de `waste_events`, `active_learning_queue`, `qr_claim_tokens` y `bin_emptying_logs`, y se **recalculan determinísticamente** `bin_states` y los agregados de `teams` a partir de los eventos reales remanentes (`is_demo = False`). Nunca quedan contadores residuales.

---

## 5. Estructura Definitiva de `backend/config/waste_rules.json` (Fuente Única de Verdad)

Por **Regla 7**, este archivo es la única autoridad para taxonomía, accesibilidad visual (color + forma geométrica), factores ambientales estimados, micro-educación y mapeo de clases de modelos. El frontend lo obtiene vía `GET /api/config/waste-rules` y nunca hardcodea estos valores.

```json
{
  "schema_version": "1.0.0",
  "station_defaults": {
    "station_name": "EcoVision Estacion Central",
    "locale": "es-MX",
    "confidence_min": 0.60,
    "stabilization_seconds": 1.5,
    "dedup_cooldown_seconds": 3.0,
    "bin_alert_threshold_pct": 80.0,
    "qr_token_ttl_minutes": 1440,
    "max_simultaneous_objects": 4
  },
  "methodology_notes": {
    "disclaimer_es": "Los pesos (g), volumenes (ml) y gramos de CO2 evitados son estimaciones configurables basadas en promedios estandar de residuos urbanos ligeros para fines analiticos ESG.",
    "co2_basis": "Factores aproximados EPA WARM / promedios municipales de reciclaje por unidad tipica.",
    "last_reviewed": "2026-12-09"
  },
  "categories": [
    {
      "id": "plastic_pet",
      "yolo_class_id": 0,
      "display_name": "Plastico PET",
      "bin_name": "Contenedor Azul — Plastico PET",
      "short_label": "PLASTICO",
      "is_recyclable": true,
      "accessibility": {
        "color_hex": "#1D4ED8",
        "color_bg_soft_hex": "#DBEAFE",
        "text_on_color_hex": "#FFFFFF",
        "shape": "circle",
        "shape_label_es": "Circulo"
      },
      "metrics": {
        "estimated_weight_g": 28.0,
        "estimated_volume_ml": 500.0,
        "co2_saved_g": 45.0,
        "eco_points": 15,
        "bin_max_items": 60,
        "bin_max_volume_ml": 30000.0
      },
      "voice_instruction_es": "Plastico PET. Depositalo en el contenedor azul con simbolo de circulo.",
      "micro_tips_es": [
        "Vacia el liquido y aplasta la botella para ahorrar espacio.",
        "Retira o ajusta la tapa antes de depositar para mejorar el compactado.",
        "Botellas limpias y secas aumentan el valor del material recuperado."
      ],
      "contamination_warning_es": "Si contiene liquido abundante o aceite, vacialo antes de reciclar."
    },
    {
      "id": "metal_cans",
      "yolo_class_id": 1,
      "display_name": "Metales y Latas",
      "bin_name": "Contenedor Amarillo — Metales y Latas",
      "short_label": "METALES",
      "is_recyclable": true,
      "accessibility": {
        "color_hex": "#FACC15",
        "color_bg_soft_hex": "#FEF9C3",
        "text_on_color_hex": "#111827",
        "shape": "triangle",
        "shape_label_es": "Triangulo"
      },
      "metrics": {
        "estimated_weight_g": 15.0,
        "estimated_volume_ml": 355.0,
        "co2_saved_g": 130.0,
        "eco_points": 20,
        "bin_max_items": 80,
        "bin_max_volume_ml": 28000.0
      },
      "voice_instruction_es": "Lata o metal. Depositalo en el contenedor amarillo con simbolo de triangulo.",
      "micro_tips_es": [
        "El aluminio es 100% reciclable infinitas veces y ahorra hasta 95% de energia.",
        "Escurre los restos de bebida y comprime la lata si es seguro hacerlo.",
        "Evita introducir servilletas o basura dentro de la lata."
      ],
      "contamination_warning_es": "No introduzcas colillas ni servilletas dentro de las latas."
    },
    {
      "id": "paper_cardboard",
      "yolo_class_id": 2,
      "display_name": "Papel y Carton",
      "bin_name": "Contenedor Celeste — Papel y Carton",
      "short_label": "PAPEL",
      "is_recyclable": true,
      "accessibility": {
        "color_hex": "#38BDF8",
        "color_bg_soft_hex": "#E0F2FE",
        "text_on_color_hex": "#0C4A6E",
        "shape": "square",
        "shape_label_es": "Cuadrado"
      },
      "metrics": {
        "estimated_weight_g": 40.0,
        "estimated_volume_ml": 450.0,
        "co2_saved_g": 38.0,
        "eco_points": 12,
        "bin_max_items": 65,
        "bin_max_volume_ml": 30000.0
      },
      "voice_instruction_es": "Papel o carton. Depositalo en el contenedor celeste con simbolo de cuadrado.",
      "micro_tips_es": [
        "Dobla o aplana las cajas de carton para evitar llenar el contenedor rapido.",
        "Si tiene grasa, salsa o humedad, va en el contenedor gris de no reciclables.",
        "Manten el papel seco para preservar la calidad de las fibras."
      ],
      "contamination_warning_es": "Si el papel o carton tiene grasa o restos de comida, colocalo en No Reciclable."
    },
    {
      "id": "organic",
      "yolo_class_id": 3,
      "display_name": "Organico",
      "bin_name": "Contenedor Verde — Organico",
      "short_label": "ORGANICO",
      "is_recyclable": true,
      "accessibility": {
        "color_hex": "#15803D",
        "color_bg_soft_hex": "#DCFCE7",
        "text_on_color_hex": "#FFFFFF",
        "shape": "hexagon",
        "shape_label_es": "Hexagono"
      },
      "metrics": {
        "estimated_weight_g": 95.0,
        "estimated_volume_ml": 250.0,
        "co2_saved_g": 28.0,
        "eco_points": 10,
        "bin_max_items": 90,
        "bin_max_volume_ml": 22500.0
      },
      "voice_instruction_es": "Residuo organico. Depositalo en el contenedor verde con simbolo de hexagono.",
      "micro_tips_es": [
        "Separa restos de fruta y comida para compostaje y evita gas metano en rellenos.",
        "Retira etiquetas plasticas o ligas antes de depositar.",
        "Nunca mezcles bolsas plasticas comunes en el contenedor organico."
      ],
      "contamination_warning_es": "Retira envolturas plasticas o cubiertos desechables antes de depositar."
    },
    {
      "id": "non_recyclable",
      "yolo_class_id": 4,
      "display_name": "No Reciclable",
      "bin_name": "Contenedor Gris — No Reciclable",
      "short_label": "NO RECICLABLE",
      "is_recyclable": false,
      "accessibility": {
        "color_hex": "#374151",
        "color_bg_soft_hex": "#F3F4F6",
        "text_on_color_hex": "#FFFFFF",
        "shape": "diamond",
        "shape_label_es": "Rombo"
      },
      "metrics": {
        "estimated_weight_g": 30.0,
        "estimated_volume_ml": 300.0,
        "co2_saved_g": 0.0,
        "eco_points": 5,
        "bin_max_items": 75,
        "bin_max_volume_ml": 25000.0
      },
      "voice_instruction_es": "No reciclable. Depositalo en el contenedor gris con simbolo de rombo para proteger los demas contenedores.",
      "micro_tips_es": [
        "Gracias por separar: asi evitas contaminar un lote completo de reciclables.",
        "Servilletas usadas, unicel y empaques metalizados sucios van siempre aqui.",
        "Ante la duda, depositar aqui protege la pureza del reciclaje."
      ],
      "contamination_warning_es": "Este residuo ha sido interceptado para evitar contaminacion cruzada."
    }
  ],
  "model_class_mappings": {
    "ecovision_custom_5c": {
      "0": "plastic_pet",
      "1": "metal_cans",
      "2": "paper_cardboard",
      "3": "organic",
      "4": "non_recyclable"
    },
    "coco_fallback": {
      "bottle": "plastic_pet",
      "cup": "non_recyclable",
      "wine glass": "non_recyclable",
      "fork": "non_recyclable",
      "knife": "non_recyclable",
      "spoon": "non_recyclable",
      "bowl": "non_recyclable",
      "banana": "organic",
      "apple": "organic",
      "sandwich": "organic",
      "orange": "organic",
      "broccoli": "organic",
      "carrot": "organic",
      "donut": "organic",
      "cake": "organic",
      "book": "paper_cardboard"
    }
  }
}
```

---

## 6. Contratos de API REST

**Prefijo base:** `/api`  
**Formato de error estándar:**
```json
{
  "detail": "Descripcion clara del error",
  "error_code": "INVALID_CATEGORY | TOKEN_ALREADY_CLAIMED | CAMERA_UNAVAILABLE | NOT_FOUND | VALIDATION_ERROR"
}
```

### 6.1 Salud y Configuración

| Método | Ruta | Descripción | Respuesta (200 OK) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Estado del sistema, DB, modelo activo y modo visión | `{"status":"ok","db_ok":true,"db_journal_mode":"wal","vision_mode":"not_initialized" \| "yolo_cpu" \| "yolo_onnx" \| "coco_fallback" \| "mock","camera_connected":true,"active_fps":7.4,"rules_version":"1.0.0","demo_data_present":false}` |
| `GET` | `/api/config/waste-rules` | Devuelve el contenido validado de `waste_rules.json` | Objeto completo `WasteRulesConfig` |

### 6.2 Visión Edge AI y Control de Estación

| Método | Ruta | Descripción | Parámetros / Respuesta |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/vision/stream` | Stream MJPEG (`multipart/x-mixed-replace; boundary=frame`) limitado a 6–8 FPS, `640x480` | `Content-Type: multipart/x-mixed-replace; boundary=frame` |
| `GET` | `/api/vision/status` | Métricas en vivo del worker de visión | `{"running":true,"mode":"...","fps":7.2,"inference_ms_avg":58.4,"resolution":"640x480","active_tracks":1,"mock_scenario":"single_pet"}` |
| `POST` | `/api/vision/mock/scenario` | Cambia el escenario cuando `VISION_MOCK_MODE=true` (o simulación controlada) | Body: `{"scenario":"idle" \| "single_pet" \| "multi_can_napkin" \| "low_confidence" \| "organic_apple" \| "paper_box"}` → `200 OK` |

### 6.3 Eventos y Aprendizaje Activo (*Human-in-the-Loop*)

| Método | Ruta | Descripción | Request / Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/events` | Listado paginado de eventos | Query: `limit=50&offset=0&data_scope=all\|real_only\|demo_only&category_id=...` → `{"total":120,"items":[WasteEventRead]}` |
| `POST` | `/api/events/manual` | Registro manual desde Kiosco (ej. usuario redirige baja confianza a `non_recyclable` o confirma categoría) | Body: `{"category_id":"non_recyclable","confidence":0.42,"team_code":"ING","is_contamination_prevented":true,"contamination_reason":"low_confidence_redirected"}` → `201 Created` (`BatchConfirmResponse`) |
| `POST` | `/api/active-learning/correct` | Registra corrección desde botón *"¿Error? Corregir"*, recorta estrictamente el bbox del último frame y encola para reentrenamiento | Body: `{"event_id":42,"track_id":"trk_3","original_category_id":"plastic_pet","original_confidence":0.54,"corrected_category_id":"non_recyclable","bbox":{"x1":0.2,"y1":0.15,"x2":0.6,"y2":0.8},"notes":"Vaso con grasa"}` → `201 Created` (`ActiveLearningItemRead`) |
| `GET` | `/api/active-learning/queue` | Lista muestras de *Active Learning* | Query: `status=pending\|verified\|exported\|discarded&data_scope=all\|real_only\|demo_only` → `{"total":5,"items":[ActiveLearningItemRead]}` |
| `GET` | `/api/active-learning/images/{crop_filename}` | Sirve el recorte de imagen (solo bbox, validación estricta anti path-traversal) | `image/jpeg` |
| `PATCH` | `/api/active-learning/{item_id}` | Aprueba (`verified`), corrige o descarta (`discarded`) una muestra desde el Dashboard | Body: `{"status":"verified","corrected_category_id":"paper_cardboard","notes":"Confirmado"}` → `200 OK` |
| `POST` | `/api/active-learning/export` | Exporta muestras `verified` a estructura YOLO (`images/`, `labels/`, `data.yaml`) en `backend/data/active_learning/exports/` | Response: `{"export_dir":"...","exported_count":12,"class_counts":{"plastic_pet":5,...}}` |

### 6.4 Analítica DATA, Llenado Predictivo y Contaminación Evitada

| Método | Ruta | Descripción | Parámetros / Respuesta |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/analytics/summary` | KPIs ejecutivos globales | Query: `data_scope=all\|real_only\|demo_only&hours=24` → `{"data_scope":"all","has_demo_data":true,"total_items":148,"recycled_items":116,"non_recyclable_items":32,"recycling_rate_pct":78.38,"estimated_weight_kg":4.92,"estimated_co2_saved_kg":6.84,"contamination_prevented_count":35,"contamination_prevented_rate_pct":23.65,"active_alerts_count":1,"by_category":[CategoryBreakdown],"methodology_disclaimer":"..."}` |
| `GET` | `/api/analytics/timeseries` | Distribución horaria (horas pico y evolución temporal) | Query: `data_scope=all\|real_only\|demo_only&hours=24` → `{"buckets":[{"hour_iso":"2026-12-09T13:00:00Z","hour_label":"13:00","total":24,"recyclable":19,"non_recyclable":5,"by_category":{...}}],"peak_hour":"13:00","peak_count":24}` |
| `GET` | `/api/analytics/bins` | Estado de los 5 contenedores con predicción de llenado y ETA | Query: `data_scope=all\|real_only\|demo_only` → `{"bins":[{"category_id":"plastic_pet","current_items_count":50,"current_weight_g":1400.0,"fill_percentage":83.3,"alert_active":true,"items_per_hour_rate":12.5,"eta_minutes_to_full":48,"eta_label":"~48 min","status":"critical" \| "warning" \| "normal","last_emptied_at":"..."}]}` |
| `POST` | `/api/analytics/bins/{category_id}/empty` | Registra vaciado de un contenedor y reinicia su llenado a `0%` | Body: `{"operator_note":"Vaciado turno tarde"}` → `200 OK` (`BinStatusRead`) |
| `GET` | `/api/analytics/contamination` | Desglose del Índice de "Contaminación Evitada" | Query: `data_scope=all\|real_only\|demo_only` → `{"total_prevented":35,"by_reason":{"non_recyclable_intercepted":26,"low_confidence_redirected":6,"manual_correction_prevented":3},"estimated_protected_batches":7,"methodology_note":"..."}` |

### 6.5 Reportes ESG en 1 Clic

| Método | Ruta | Descripción | Parámetros / Respuesta |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/reports/esg.csv` | Descarga CSV (UTF-8 con BOM) con eventos detallados y columnas ESG + `is_demo` | Query: `data_scope=all\|real_only\|demo_only&hours=168` → `text/csv; charset=utf-8` (`Content-Disposition: attachment; filename="ecovision_esg_report_YYYYMMDD.csv"`) |
| `GET` | `/api/reports/esg.pdf` | Descarga PDF ejecutivo generado 100% offline vía ReportLab con KPIs, tabla por categoría, estado de contenedores, contaminación evitada, sello Real/Demo y metodología | Query: `data_scope=all\|real_only\|demo_only&hours=168` → `application/pdf` (`Content-Disposition: attachment; filename="ecovision_esg_report_YYYYMMDD.pdf"`) |

### 6.6 Gamificación Institucional y QR (`/claim/[token]`)

| Método | Ruta | Descripción | Request / Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/teams` | Lista equipos/áreas y ranking ordenado por puntos | Query: `data_scope=all\|real_only\|demo_only` → `{"teams":[TeamRead]}` |
| `POST` | `/api/teams` | Crea un nuevo equipo/área | Body: `{"team_code":"MKT","name":"Marketing","department":"Comercial"}` → `201 Created` |
| `GET` | `/api/claim/{token}` | Consulta el estado e impacto de un token QR desde el móvil | `{"token":"...","points":35,"co2_saved_g":175.0,"items_count":2,"categories_summary":[...],"team_code":"ING","claimed":false,"expired":false,"teams_available":[...]}` |
| `POST` | `/api/claim/{token}` | Reclama/asigna de forma idempotente los Eco-Puntos de un token QR | Body: `{"team_code":"ING","claimed_by_label":"Ana"}` → `200 OK` (si ya fue reclamado devuelve `409 Conflict` con `TOKEN_ALREADY_CLAIMED`) |

### 6.7 Modo Demo / Seed Reversible (Regla 16)

| Método | Ruta | Descripción | Request / Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/demo/status` | Indica si hay datos de demo activos y conteos separados Real vs Demo | `{"demo_active":true,"real_events_count":12,"demo_events_count":140,"active_runs":1}` |
| `POST` | `/api/demo/seed` | Inserta escenario realista de 24h (`is_demo=True`), incluyendo horas pico, 1 contenedor `>=82%`, contaminación evitada, equipos y 3 muestras de Active Learning | Body: `{"preset":"hackday_full","events_count":140}` → `201 Created` (`DemoSeedResponse`) |
| `POST` | `/api/demo/simulate-event` | Inyecta en vivo 1 evento simple o multi-objeto (`is_demo=True`) para demostrar actualización instantánea en Dashboard y Kiosco sin tocar cámara | Body: `{"categories":["metal_cans","non_recyclable"],"team_code":"ING","confidence":0.89}` → `201 Created` |
| `POST` | `/api/demo/reset` | Limpia datos de demo (`demo_only`) o reinicia todo el sistema (`all`) y recalcula contenedores y equipos | Body: `{"scope":"demo_only" \| "all","confirm":true}` → `200 OK` (`DemoResetResponse`) |

---

## 7. Contratos de WebSocket en Tiempo Real

### 7.1 Canal `/ws/kiosk` (Bidireccional)

#### Mensajes Servidor → Cliente

1. **`frame_telemetry`** (emitido a 6–8 Hz durante detección activa o cada 500 ms en estado `idle`):
```json
{
  "type": "frame_telemetry",
  "timestamp": "2026-12-09T22:55:10.420Z",
  "vision_mode": "yolo_onnx",
  "fps": 7.5,
  "state": "stabilizing",
  "active_team_code": "ING",
  "detections": [
    {
      "track_id": "trk_1",
      "display_index": 1,
      "category_id": "metal_cans",
      "raw_label": "recyclable>Metal",
      "detected_item_es": "Lata o envase metálico",
      "confidence": 0.91,
      "is_low_confidence": false,
      "bbox": { "x1": 0.14, "y1": 0.22, "x2": 0.44, "y2": 0.78 },
      "stabilization_progress": 0.67,
      "stabilization_elapsed_s": 1.01,
      "status": "stabilizing"
    },
    {
      "track_id": "trk_2",
      "display_index": 2,
      "category_id": "non_recyclable",
      "raw_label": "residual>Trash",
      "detected_item_es": "Servilleta usada",
      "confidence": 0.84,
      "is_low_confidence": false,
      "bbox": { "x1": 0.56, "y1": 0.30, "x2": 0.85, "y2": 0.74 },
      "stabilization_progress": 0.67,
      "stabilization_elapsed_s": 1.01,
      "status": "stabilizing"
    }
  ],
  "multi_object_detected": true,
  "distinct_categories_count": 2
}
```
> Valores permitidos de `state`: `"idle" | "scanning" | "stabilizing" | "low_confidence" | "confirmed" | "cooldown" | "camera_error"`.

2. **`batch_confirmed`** (emitido una única vez al completarse `1.5s` de estabilidad):
```json
{
  "type": "batch_confirmed",
  "timestamp": "2026-12-09T22:55:10.950Z",
  "session_batch_id": "b7f92c1e-4a2b-4d01-8c34-91a8d5f2e101",
  "event_ids": [151, 152],
  "items": [
    {
      "event_id": 151,
      "track_id": "trk_1",
      "category_id": "metal_cans",
      "detected_item_es": "Lata o envase metálico",
      "confidence": 0.91,
      "co2_saved_g": 130.0,
      "eco_points_awarded": 20,
      "bbox": { "x1": 0.14, "y1": 0.22, "x2": 0.44, "y2": 0.78 }
    },
    {
      "event_id": 152,
      "track_id": "trk_2",
      "category_id": "non_recyclable",
      "detected_item_es": "Servilleta usada",
      "confidence": 0.84,
      "co2_saved_g": 0.0,
      "eco_points_awarded": 5,
      "bbox": { "x1": 0.56, "y1": 0.30, "x2": 0.85, "y2": 0.74 }
    }
  ],
  "total_points_awarded": 25,
  "total_co2_saved_g": 130.0,
  "team_code": "ING",
  "team_streak": 6,
  "qr_token": "eV8xK2pQ9mTz",
  "qr_claim_path": "/claim/eV8xK2pQ9mTz",
  "bin_alerts": [
    { "category_id": "plastic_pet", "fill_percentage": 85.0, "eta_label": "~42 min" }
  ]
}
```

#### Mensajes Cliente → Servidor (`/ws/kiosk`)
- `{"type": "set_team", "team_code": "ING"}`
- `{"type": "set_mock_scenario", "scenario": "multi_can_napkin"}`
- `{"type": "ping"}` → Servidor responde `{"type": "pong", "timestamp": "..."}`

### 7.2 Canal `/ws/dashboard` (Notificaciones Push)

Eventos ligeros emitidos al instante para disparar actualización reactiva en `/dashboard`:
- `{"type": "event_recorded", "session_batch_id": "...", "categories": ["metal_cans"], "is_demo": false, "timestamp": "..."}`
- `{"type": "bin_alert", "category_id": "plastic_pet", "fill_percentage": 83.3, "eta_label": "~48 min"}`
- `{"type": "bin_emptied", "category_id": "plastic_pet", "timestamp": "..."}`
- `{"type": "active_learning_added", "item_id": 9, "corrected_category_id": "non_recyclable"}`
- `{"type": "demo_state_changed", "action": "seed" | "reset" | "simulate", "demo_active": true}`
- `{"type": "team_updated", "team_code": "ING", "total_points": 420}`

---

## 8. Contrato Compartido de Tipos TypeScript (`frontend/src/types/ecovision.ts`)

Para cumplir la **Regla 7** y la **Regla 9** (cero uso de `any`), los siguientes nombres de tipos se mantendrán en espejo estricto con los esquemas Pydantic del backend:

- `WasteCategoryId = "plastic_pet" | "metal_cans" | "paper_cardboard" | "organic" | "non_recyclable"`
- `BinShape = "circle" | "triangle" | "square" | "hexagon" | "diamond"`
- `DataScope = "all" | "real_only" | "demo_only"`
- `DetectionState = "idle" | "scanning" | "stabilizing" | "low_confidence" | "confirmed" | "cooldown" | "camera_error"`
- `NormalizedBBox`, `WasteCategoryRule`, `WasteRulesConfig`
- `TrackedDetection`, `FrameTelemetryMessage`, `BatchConfirmedMessage`, `KioskWsMessage`, `DashboardWsMessage`
- `WasteEventRead`, `AnalyticsSummary`, `TimeseriesResponse`, `BinStatusRead`, `ContaminationMetrics`
- `ActiveLearningItemRead`, `TeamRead`, `QrClaimDetail`, `DemoStatusResponse`

---

## 9. Variables de Entorno (`.env.example`)

```env
# === BACKEND ===
ECOVISION_ENV=development
DATABASE_URL=sqlite:///./data/ecovision.db
WASTE_RULES_PATH=./config/waste_rules.json
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# === VISION EDGE AI ===
VISION_MOCK_MODE=false
CAMERA_INDEX=0
FRAME_WIDTH=640
FRAME_HEIGHT=480
TARGET_FPS=8
YOLO_MODEL_PATH=./weights/ecovision_5c.onnx
YOLO_FALLBACK_MODEL=yolov8n.pt
YOLO_MODEL_PROFILE=ecovision_custom_5c
YOLO_IMGSZ=416
CPU_THREADS=4

# === FRONTEND ===
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000
NEXT_PUBLIC_PUBLIC_QR_ORIGIN=http://localhost:3000
```

> **Nota para escaneo QR en red local:** Durante la demostración con celular en el mismo Wi-Fi o hotspot local, bastará configurar `NEXT_PUBLIC_PUBLIC_QR_ORIGIN=http://<IP_LAN_LAPTOP>:3000` (sin internet ni servicios externos).

---

## 10. Extensión de Arquitectura — Fase 6: Multi-Cámara Concurrente y Webcam Móvil Local (`ADR-010`, `ADR-011`)

### 10.1 Endpoints REST y WebSocket Agregados / Extendidos

| Método | Ruta | Propósito |
| :--- | :--- | :--- |
| `GET` | `/api/vision/cameras` | Lista cámaras registradas (`usb`, `ip_stream`, `mobile_push`, `mock`), estado, FPS, `primary_camera_id` y `max_active_cameras`. |
| `GET` | `/api/vision/cameras/discover` | Sondeo no intrusivo de índices USB disponibles (`CAP_DSHOW` en Windows), omitiendo cámaras activas. |
| `GET` | `/api/vision/network-info` | Detecta IPs IPv4 LAN privadas priorizando la interfaz de ruta por defecto para generar QR locales hacia el celular. |
| `POST` | `/api/vision/cameras` | Registra nueva cámara (`usb`, `ip_stream` validada a red local/privada, `mobile_push` con token de sesión + ruta QR, o `mock`). |
| `PATCH` | `/api/vision/cameras/{camera_id}` | Activa/pausa, renombra, fija como cámara principal o ajusta `scan_mode`. |
| `DELETE` | `/api/vision/cameras/{camera_id}` | Detiene y libera limpiamente el grabber de la cámara (bloquea eliminar la última cámara). |
| `GET` | `/api/vision/stream?camera_id=` / `/api/vision/cameras/{camera_id}/stream` | Stream MJPEG por cámara (retrocompatible con cámara primaria si se omite `camera_id`). |
| `GET` | `/api/vision/telemetry?camera_id=` | Última telemetría por cámara (retrocompatible con cámara primaria si se omite `camera_id`). |
| `POST` | `/api/vision/cameras/{camera_id}/frame` | Ingesta HTTP de frame JPEG (`<= 512 KB`) con autenticación por `token` / `X-Camera-Token` antes de leer cuerpo (fallback HTTP LAN sin HTTPS). |
| `WS` | `/ws/camera/ingest/{camera_id}?token=` | Ingesta binaria JPEG en tiempo real desde navegador móvil (`/mobile-cam/[cameraId]`) con `ack` de *backpressure*. |

### 10.2 Extensiones de Contratos Sincronizados (Pydantic ↔ `frontend/src/types/ecovision.ts`)

- `FrameTelemetryMessage` añade `camera_id` (default `"cam-0"`) y `camera_label`.
- `BatchConfirmResponse` añade `camera_id` y `camera_label` opcionales.
- `ActiveLearningCorrectRequest` añade `camera_id` opcional para recortar desde el frame RAM exacto de la cámara origen.
- `/ws/kiosk` hidrata primero `frame_telemetry` de la cámara primaria (retrocompatible), seguido de cámaras secundarias y el evento `cameras_updated`.
- `CORSMiddleware` habilita `allow_origin_regex` restringido a orígenes locales/RFC-1918 cuando `ALLOW_LAN_CORS=true`.

---

## 11. Extensión de Arquitectura — Fase 7: Simulación Robótica 3D en Blender 5.2 y Gemelo Digital Web Offline (`ADR-012`)

### 11.1 Pipeline Paramétrico en Blender 5.2.2 LTS

```text
backend/config/waste_rules.json (SSOT: 5 categorías, colores hex y formas geométricas)
                │
                ▼
blender/ecovision_robot_builder.py  (invocado vía scripts/blender/build_robot.ps1)
  ├── builders/materials.py             (PBR Principled BSDF por tipo, sRGB -> linear RGBA)
  ├── builders/chassis_and_conveyor.py  (chasis aluminio, banda + 16 listones, pórtico 2 cámaras, sensores IR, consola, torreta, acrílico)
  ├── builders/robot_arm.py             (brazo industrial 6-DOF J1..J6 + pinza neumática + ventosa + IK analítica 2-link)
  ├── builders/smart_bins_and_waste.py  (5 contenedores SSOT con compuertas Lid_*, barras FillBar_*, iconos 3D y 5 muestras Waste_*)
  └── builders/animations_and_studio.py (300 frames / 5 ciclos completos en .blend + iluminación 3 puntos + 3 renders EEVEE)
                │
                ├──▶ frontend/public/models/ecovision_sorting_machine.glb  (846.9 KB, zero-pose, Y-up, sin luces/cámaras)
                ├──▶ blender/output/ecovision_sorting_machine.blend        (272.1 KB, escena editable + 5 ciclos animados)
                └──▶ blender/renders/vista_{isometrica,frontal,brazo_detalle}.png (1280×720 estudio EEVEE)
```

### 11.2 Contrato Cinemático Compartido (Blender Z-up ↔ Three.js Y-up)

- **Conversión de ejes (`export_yup=True`):** `(bx, by, bz)_Blender -> (bx, bz, -by)_Three`.
- **Cadena rígida 6-DOF verificada por contrato GLB:** `J1_Base_Yaw -> J2_Shoulder_Pitch -> J3_Elbow_Pitch -> J4_Forearm_Roll -> J5_Wrist_Pitch -> J6_Wrist_Roll -> Gripper_Finger_Left / Gripper_Finger_Right`.
- **Constantes dimensionales compartidas:** base en `(0.20, 0.44, 0.785)`, `J2_offset = 0.235 m`, `L1 = 0.76 m`, `L2 = 0.70 m`, `L3 = 0.22 m`; error de ida y vuelta IK/FK `< 1 µm` verificado en Python (`pytest`) y TypeScript (`node --test`).
- **Posiciones dinámicas de contenedores:** `RoboticSimulationCanvas.tsx` lee las posiciones mundiales reales de cada nodo `Bin_<category_id>` desde el `.glb` cargado y las inyecta en `evaluateSortingCycle(...)` para evitar acoplamiento al orden del catálogo SSOT.

### 11.3 Visor Web Gemelo Digital Offline (`/simulation`)

- **Dependencias locales:** `three` (`0.187.0`) en `frontend/node_modules`, carga local de `/models/ecovision_sorting_machine.glb`, cero CDNs ni llamadas externas (Regla 8).
- **Protección de hardware (Regla 10):** tope WebGL `30 FPS`, pausa automática con `document.hidden`, cero asignaciones y cero re-renders React mientras está en reposo/pausado, liberación completa de geometrías/materiales/texturas + `forceContextLoss()` al desmontar y manejo de evento `webglcontextlost`.
- **Sincronización bidireccional en vivo:** suscrito a `/ws/kiosk` (`batch_confirmed` encola ciclos robóticos en tiempo real) y `/ws/dashboard` (`bin_emptied`, `bin_alert`, `demo_state_changed`, `event_recorded` refrescan `/api/analytics/bins` para actualizar barras LED 3D `FillBar_*` y baliza `Beacon_Red`), con recuperación automática al reconectar el backend.
- **Accesibilidad (Regla 11):** lanzadores SSOT con contraste WCAG AAA sobre superficie oscura + distintivo geométrico `BinShapeIcon`, controles con `aria-pressed`, `aria-label` y lectura de estado `aria-live="polite"`.
