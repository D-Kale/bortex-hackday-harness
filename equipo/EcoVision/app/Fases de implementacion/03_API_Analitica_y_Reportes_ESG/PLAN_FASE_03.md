# Plan de Implementación — Fase 03: API Analítica DATA, Reportes ESG, Active Learning, QR y Modo Demo
## EcoVision (SortData)

> **Fase:** 03 de 05  
> **Prerrequisito:** Aprobación humana expresa del informe de cierre de Fase 02  
> **Documentos de referencia:** `ARQUITECTURA_INICIAL.md`, `ESTRATEGIA_DE_PRUEBAS_Y_QA.md`, `ADR-003`, `ADR-005`

---

## 1. Identificación y Objetivo de la Fase

- **Nombre:** Servicios de Dominio DATA, Telemetría Transaccional, Reportes ESG (PDF/CSV), Active Learning, Gamificación QR y Modo Demo Reversible.
- **Objetivo principal:** Conectar las confirmaciones del Motor de Visión con persistencia transaccional en SQLite e implementar la lógica completa del reto DATA y sus valores agregados de backend: predicción de llenado y ETA de contenedores con alertas `>=80%`, Índice de Contaminación Evitada, cola *Active Learning* con exportación YOLO, generación offline de reportes ESG en 1 clic (ReportLab PDF + CSV UTF-8), gamificación de equipos con tokens QR idempotentes, Modo Demo / Seed reversible y notificaciones en tiempo real vía `/ws/dashboard`.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### T3.1 — Dependencias de Reportes y Esquemas Pydantic de Dominio
- [ ] Instalar `reportlab` en `backend/.venv` (verificando importación offline en Windows, ADR-005) y actualizar `backend/requirements.txt`.
- [ ] Crear esquemas estrictos en `backend/app/schemas/`:
  - `events.py`: `WasteEventRead`, `ManualEventCreate`, `BatchConfirmResponse`, `EventListResponse`.
  - `analytics.py`: `CategoryBreakdown`, `AnalyticsSummary`, `TimeseriesBucket`, `TimeseriesResponse`, `BinStatusRead`, `BinEmptyRequest`, `ContaminationMetrics`.
  - `active_learning.py`: `ActiveLearningCorrectRequest`, `ActiveLearningReviewPatch`, `ActiveLearningItemRead`, `ActiveLearningExportResponse`.
  - `gamification.py`: `TeamCreate`, `TeamRead`, `QrClaimDetail`, `QrClaimActionRequest`, `QrClaimActionResponse`.
  - `demo.py`: `DemoStatusResponse`, `DemoSeedRequest`, `DemoSeedResponse`, `DemoSimulateRequest`, `DemoResetRequest`, `DemoResetResponse`.

### T3.2 — Servicio de Telemetría Transaccional y Enlace con `VisionWorker`
- [ ] Implementar `backend/app/services/telemetry_service.py`:
  - `record_confirmed_batch(session, rules, detections, team_code, detection_source, is_demo=False) -> BatchConfirmResponse`:
    - Genera un `session_batch_id` (UUID4) para agrupar objetos confirmados en el mismo cuadro (multi-objeto).
    - Calcula `estimated_weight_g`, `estimated_volume_ml`, `co2_saved_g`, `eco_points_awarded` y `is_recyclable` leyendo exclusivamente desde `waste_rules.json` (Regla 7).
    - Marca `is_contamination_prevented = True` (`contamination_reason = "non_recyclable_intercepted"`) cuando la categoría es `non_recyclable`, o acepta bandera explícita en eventos manuales (`low_confidence_redirected`).
    - Actualiza en la misma transacción `bin_states` (incrementando conteo/peso/volumen y recalculando `fill_percentage` y `alert_active`), `teams` (puntos, ítems, CO₂ y racha) y crea 1 registro en `qr_claim_tokens` con TTL configurable.
- [ ] Conectar el callback de confirmación del `VisionWorker` (Fase 2) hacia `telemetry_service` + broadcast instantáneo de `batch_confirmed` en `/ws/kiosk` y `event_recorded` (+ `bin_alert` si `>=80%`) en `/ws/dashboard`.
- [ ] Exponer `backend/app/api/routes/events.py` (`GET /api/events`, `POST /api/events/manual`).

### T3.3 — Motor de Predicción de Llenado, ETA de Vaciado y Analítica DATA
- [ ] Implementar `backend/app/services/bin_service.py`:
  - `recompute_bin_states(session, rules, data_scope="all")`: cálculo determinístico del llenado desde `last_emptied_at` usando `fill_pct = min(100.0, max(items/max_items, vol/max_vol) * 100)`.
  - Predicción de **ETA de vaciado**: calcula la tasa horaria (`items_per_hour_rate`) sobre los eventos de las últimas `4h` (con fallback a ventana `24h` si no hay actividad reciente); si tasa `> 0` y `fill_pct < 100`, computa `remaining_items / rate * 60` en minutos y etiqueta legible (`"~48 min"`, `"~2h 15m"`, o `"Sin ritmo reciente"` si tasa `== 0`, `"Lleno — vaciar ahora"` si `>= 100%`).
  - `empty_bin(session, rules, category_id, operator_note)`: registra fila en `bin_emptying_logs`, reinicia el contenedor a `0%` (`alert_active=False`), actualiza `last_emptied_at` y emite `bin_emptied` por `/ws/dashboard`.
- [ ] Implementar `backend/app/services/analytics_service.py`:
  - `get_summary(session, rules, data_scope, hours)`: KPIs totales, tasa de reciclaje efectivo vs rechazo, kg recuperados, kg $CO_2$ evitados (estimados), conteo y tasa de contaminación evitada, alertas activas, desglose por categoría y `methodology_disclaimer`.
  - `get_timeseries(session, rules, data_scope, hours)`: buckets por hora UTC/local con totales por categoría, hora pico (`peak_hour`) y `peak_count`.
  - `get_contamination_metrics(session, rules, data_scope)`: desglose por `contamination_reason` (`non_recyclable_intercepted`, `low_confidence_redirected`, `manual_correction_prevented`) y estimación documentada de lotes protegidos (1 lote cada 5 contaminantes interceptados, documentado como estimación).
- [ ] Exponer `backend/app/api/routes/analytics.py` (`GET /api/analytics/summary`, `GET /api/analytics/timeseries`, `GET /api/analytics/bins`, `POST /api/analytics/bins/{category_id}/empty`, `GET /api/analytics/contamination`) y `WS /ws/dashboard`.

### T3.4 — Aprendizaje Activo (*Human-in-the-Loop*) y Exportación Formato YOLO
- [ ] Implementar `backend/app/services/active_learning_service.py`:
  - `submit_correction(session, rules, worker, payload)`:
    - Obtiene el último frame en RAM de `VisionWorker` y recorta **estrictamente el bbox** mediante `save_bbox_crop` (Regla 12).
    - Si referencia un `event_id` existente, actualiza `waste_events.category_id`, `is_corrected = True`, métricas de peso/$CO_2$ y marca `is_contamination_prevented = True` (`manual_correction_prevented`) si pasó de reciclable a `non_recyclable`, recalculando `bin_states`.
    - Inserta fila en `active_learning_queue` y emite `active_learning_added` por `/ws/dashboard`.
  - `review_item(session, item_id, patch)`: actualiza `status` (`verified` / `discarded`), etiqueta corregida y `reviewed_at`.
  - `export_verified_yolo(session, rules, output_base_dir)`: exporta las muestras `verified` a una carpeta fechada con `images/`, `labels/*.txt` (`<class_id> <cx> <cy> <w> <h>`) y `data.yaml`, marcándolas como `exported`.
- [ ] Exponer `backend/app/api/routes/active_learning.py` (`POST /api/active-learning/correct`, `GET /api/active-learning/queue`, `GET /api/active-learning/images/{crop_filename}` con validación anti path-traversal, `PATCH /api/active-learning/{item_id}`, `POST /api/active-learning/export`).

### T3.5 — Generador de Reportes ESG en 1 Clic (PDF ReportLab + CSV UTF-8)
- [ ] Implementar `backend/app/services/report_service.py`:
  - `generate_esg_csv(session, rules, data_scope, hours) -> bytes`: CSV UTF-8 con BOM (`\ufeff`) compatible directo con Excel, columnas: `id,created_at,session_batch_id,category_id,category_name,is_recyclable,confidence,estimated_weight_g,co2_saved_g,eco_points_awarded,team_code,is_contamination_prevented,contamination_reason,is_corrected,detection_source,is_demo`.
  - `generate_esg_pdf(session, rules, data_scope, hours) -> bytes`: documento PDF ejecutivo 100% offline con ReportLab que incluye:
    - Encabezado EcoVision + fecha de emisión + insignia explícita de alcance (`SOLO DATOS REALES` / `INCLUYE DATOS DEMO` / `SOLO DATOS DEMO`, Regla 16).
    - Resumen de KPIs ejecutivos (ítems totales, tasa de reciclaje %, kg recuperados estimados, kg $CO_2$ evitados estimados, incidentes de contaminación evitada).
    - Tabla desglosada por las 5 categorías y estado actual de contenedores (llenado % y ETA).
    - Gráfica de barras vectorial nativa (`VerticalBarChart` de ReportLab) de distribución por material.
    - Pie metodológico obligatorio declarando que pesos y $CO_2$ son estimaciones configurables basadas en `waste_rules.json`.
- [ ] Exponer `backend/app/api/routes/reports.py` (`GET /api/reports/esg.csv`, `GET /api/reports/esg.pdf`).

### T3.6 — Gamificación Institucional (Equipos + Tokens QR Idempotentes)
- [ ] Implementar `backend/app/services/gamification_service.py`:
  - Listado/creación de equipos con agregados filtrables por `data_scope`.
  - Consulta de token QR `get_claim_token(session, token)` verificando expiración (`410 Gone` si vencido, `404` si no existe).
  - Reclamo atómico e idempotente `claim_token(session, token, team_code, claimed_by_label)`: si ya `claimed=True` responde `409 Conflict` (`TOKEN_ALREADY_CLAIMED`); si el usuario reasigna el token a otro equipo distinto del predeterminado `VIS`, transfiere limpiamente los puntos del equipo anterior al elegido y emite `team_updated` por `/ws/dashboard`.
- [ ] Exponer `backend/app/api/routes/gamification.py` (`GET /api/teams`, `POST /api/teams`, `GET /api/claim/{token}`, `POST /api/claim/{token}`).

### T3.7 — Modo Demo / Seed Reversible y Simulador en Vivo (Regla 16)
- [ ] Implementar `backend/app/services/demo_service.py`:
  - `seed_demo_data(session, rules, preset="hackday_full", events_count=140)`: inserta histórico determinista distribuido en las últimas 24h con curva realista de horas pico (12:00–15:00 y 17:00–19:00), fuerza al menos 1 contenedor (`plastic_pet`) a `>= 82%` para evidenciar alertas/ETA, genera eventos de contaminación evitada, asigna puntos a los 4 equipos, crea 3 recortes sintéticos de prueba en `active_learning_queue` y marca **absolutamente todo** con `is_demo = True` + registro en `demo_runs`.
  - `simulate_live_event(session, rules, categories, team_code, confidence)`: crea un lote `is_demo=True` (simple o multi-objeto) disparando WebSockets en vivo.
  - `reset_data(session, rules, scope)`:
    - `scope="demo_only"`: borra exclusivamente registros `is_demo=True` (y sus crops demo asociados), cierra `demo_runs` activos y recalcula determinísticamente `bin_states` y `teams` sobre eventos `is_demo=False`.
    - `scope="all"`: reinicia todas las tablas transaccionales conservando los 5 contenedores en `0%` y los 4 equipos base en `0` puntos.
- [ ] Exponer `backend/app/api/routes/demo.py` (`GET /api/demo/status`, `POST /api/demo/seed`, `POST /api/demo/simulate-event`, `POST /api/demo/reset`).

### T3.8 — Suite Completa de Pruebas de Backend, Documentación y Cierre
- [ ] Escribir y ejecutar las 5 suites `pytest`: `test_analytics_and_bins.py`, `test_active_learning.py`, `test_reports_esg.py`, `test_gamification_qr.py`, `test_demo_seed_reset.py`.
- [ ] Verificar regresión completa ejecutando toda la suite (`pytest -v`).
- [ ] Actualizar documentación y generar `Documentacion/05_Informes_de_Fases/INFORME_FASE_03.md`.
- [ ] Commits atómicos + `git push` y esperar aprobación para Fase 4.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Schemas:** `backend/app/schemas/{events.py, analytics.py, active_learning.py, gamification.py, demo.py}`
- **Servicios:** `backend/app/services/{telemetry_service.py, bin_service.py, analytics_service.py, active_learning_service.py, report_service.py, gamification_service.py, demo_service.py}`
- **Rutas:** `backend/app/api/routes/{events.py, analytics.py, active_learning.py, reports.py, gamification.py, demo.py}` + `WS /ws/dashboard`
- **Tests:** `backend/tests/{test_analytics_and_bins.py, test_active_learning.py, test_reports_esg.py, test_gamification_qr.py, test_demo_seed_reset.py}`

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

### Pruebas Obligatorias (`pytest`)
1. `test_bin_fill_eta_alert_and_empty_cycle` (QA-07): verifica cálculo de `%`, disparo de `alert_active` en `80%`, ETA en minutos exactos y reseteo limpio al vaciar.
2. `test_contamination_prevented_index_breakdown` (QA-08): valida suma exacta de las 3 causas (`non_recyclable_intercepted`, `low_confidence_redirected`, `manual_correction_prevented`).
3. `test_active_learning_crop_review_and_yolo_export` (QA-06): verifica guardado de recorte bbox, rechazo de `../` en `/images/{filename}`, cambio a `verified` y creación válida de `data.yaml` + `labels/*.txt`.
4. `test_esg_pdf_and_csv_generation_offline` (QA-09): comprueba cabecera `%PDF-`, tamaño > 2 KB, CSV UTF-8 con BOM y respeto estricto del filtro `data_scope=real_only` vs `all`.
5. `test_qr_claim_idempotency_and_team_transfer` (QA-10): primer reclamo acredita y retorna `200`; segundo reclamo retorna `409 Conflict` sin alterar totales; token expirado retorna `410`.
6. `test_demo_seed_and_reversible_reset_preserves_real_events` (QA-11): 2 eventos reales + seed de 140 eventos demo + `reset(demo_only)` dejan exactamente los 2 eventos reales y contadores de `bin_states` y `teams` idénticos a los reales.
7. `test_dashboard_websocket_receives_live_events`: verifica entrega en tiempo real de `event_recorded`, `bin_alert`, `bin_emptied` y `demo_state_changed`.

### Criterios de Aceptación
- [ ] Todos los endpoints del contrato en `ARQUITECTURA_INICIAL.md` responden según esquema y códigos HTTP definidos.
- [ ] Reporte PDF y CSV descargan en `< 500 ms` sin internet y reflejan correctamente `data_scope`.
- [ ] Suite completa `pytest -v` (Fases 1, 2 y 3) pasa con 0 fallos.
- [ ] Ninguna constante de `waste_rules.json` está duplicada en los servicios.
- [ ] Informe de cierre de Fase 3 generado y commits sincronizados.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Impacto | Plan de Contingencia |
| :--- | :---: | :--- |
| Concurrencia de escritura SQLite entre hilo `VisionWorker` y peticiones REST del Dashboard | Medio | Usar sesiones cortas por transacción + `timeout=15` en conexión SQLite + modo WAL (o bloqueo ligero en servicio de escritura si OneDrive restringe WAL). |
| Cálculo de ETA engañoso con pocos eventos (división por cero o picos irreales) | Medio | Aplicar ventana de `4h` con fallback a `24h`, tope máximo legible (`"> 48h"`) y etiqueta explícita `"Sin ritmo reciente"` cuando la tasa es `0`. |
| Caracteres acentuados en ReportLab PDF (`ó`, `ñ`, `CO₂`) | Bajo | Usar fuente estándar con codificación apropiada o fuente TrueType local de sistema/empaquetada (ej. DejaVuSans/Arial TTF) verificada en test de generación PDF. |
