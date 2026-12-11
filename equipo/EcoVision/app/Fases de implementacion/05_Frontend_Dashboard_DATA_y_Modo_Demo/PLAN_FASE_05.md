# Plan de Implementación — Fase 05: Frontend Dashboard DATA (`/dashboard`), Modo Demo y Validación E2E Offline
## EcoVision (SortData)

> **Fase:** 05 de 05 (Cierre Integral del Proyecto)  
> **Prerrequisito:** Aprobación humana expresa del informe de cierre de Fase 04  
> **Documentos de referencia:** `ARQUITECTURA_INICIAL.md`, `ESTRATEGIA_DE_PRUEBAS_Y_QA.md`, `GUION_DEMO_Y_RESILIENCIA_HACKDAY.md`, `ADR-003`, `ADR-005`

---

## 1. Identificación y Objetivo de la Fase

- **Nombre:** Dashboard Analítico DATA en Tiempo Real, Gestión de Contenedores/Active Learning, Reportes ESG 1 Clic, Control de Modo Demo y Validación Final Offline.
- **Objetivo principal:** Construir el panel ejecutivo `/dashboard` reactivo por WebSocket para demostrar la categoría DATA del Hackday (KPIs de sostenibilidad con transparencia metodológica, distribución por material, horas pico, predicción de llenado/ETA con alertas `>=80%` y vaciado operativo, Índice de Contaminación Evitada, revisión y exportación de Active Learning, descarga PDF/CSV en 1 clic, ranking de equipos y consola reversible de Modo Demo/Seed), culminando con pruebas E2E completas en Modo Avión y script de arranque local en 1 paso.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### T5.1 — Dependencias de Gráficas Locales y Hook Reactivo `/ws/dashboard`
- [ ] Instalar `recharts` en `frontend/` (librería cliente bundleada localmente, 100% offline) o validar rendimiento ligero en React/Next.js.
- [ ] Crear `frontend/src/components/shared/DataScopeBadge.tsx`: insignia y selector global de transparencia de datos (`Todo (Real + Demo)` / `Solo Datos en Vivo` / `Solo Datos Demo`), mostrando advertencia visual inequívoca siempre que existan registros `is_demo = True` (Regla 16).
- [ ] Implementar `frontend/src/hooks/useDashboardSocket.ts`: se conecta a `WS /ws/dashboard`, escucha `event_recorded`, `bin_alert`, `bin_emptied`, `active_learning_added`, `demo_state_changed` y `team_updated`, y dispara refresco controlado (*debounced* 300ms) de las vistas afectadas con respaldo de polling opcional si el socket reconecta.

### T5.2 — KPIs Ejecutivos ESG y Visualizaciones DATA
- [ ] Implementar `frontend/src/components/dashboard/KpiSummaryGrid.tsx`:
  - Tarjetas de KPIs con `tabular-nums`: Total Residuos Clasificados, Tasa de Reciclaje Efectivo (%) vs. Rechazo, Material Recuperado (kg estimados), $CO_2$ Evitado (kg estimados), Alertas Activas de Contenedores.
  - Nota metodológica transparente visible bajo los KPIs (`methodology_disclaimer` de `waste_rules.json`).
- [ ] Implementar `frontend/src/components/dashboard/MaterialDistributionChart.tsx`: gráfica de barras/dona coloreada dinámicamente con `color_hex` y acompañada de `BinShapeIcon` + tabla de conteo, peso y $CO_2$ por categoría.
- [ ] Implementar `frontend/src/components/dashboard/PeakHoursChart.tsx`: gráfica temporal de barras/área por hora destacando la **Hora Pico** (`peak_hour`, `peak_count`) y diferenciando reciclables vs. no reciclables.

### T5.3 — Panel de Predicción de Llenado, ETA, Alertas `>=80%` e Índice de Contaminación Evitada
- [ ] Implementar `frontend/src/components/dashboard/BinCapacityPanel.tsx`:
  - Muestra los 5 contenedores con `BinShapeIcon` + color + nombre, barra de llenado (`0%–100%`), conteo actual vs. capacidad, ritmo por hora (`items_per_hour_rate`) y **ETA de vaciado** (`eta_label`).
  - Resalta visualmente con banner de alerta de alto contraste cualquier contenedor `>= 80%` (`alert_active=true`).
  - Incluye botón operativo **"Registrar vaciado"** (`POST /api/analytics/bins/{category_id}/empty`) que reinicia el contenedor a `0%` y actualiza el historial al instante.
- [ ] Implementar `frontend/src/components/dashboard/ContaminationCard.tsx`:
  - Presenta el **Índice de "Contaminación Evitada"** (total interceptado, porcentaje, lotes protegidos estimados) y el desglose visual por causa (`No reciclable interceptado`, `Baja confianza redirigida`, `Corrección manual`).

### T5.4 — Bandeja de Active Learning, Ranking de Equipos y Descarga Reporte ESG 1 Clic
- [ ] Implementar `frontend/src/components/dashboard/ActiveLearningTable.tsx`:
  - Muestra las muestras en cola (`GET /api/active-learning/queue`) con miniatura del recorte estrictamente limitado al bounding box (`GET /api/active-learning/images/{crop_filename}`), predicción original + confianza, etiqueta corregida, estado y acciones **Aprobar (`verified`)** / **Descartar (`discarded`)**.
  - Botón **"Exportar lote YOLO"** (`POST /api/active-learning/export`) mostrando conteo exportado y ruta local generada.
- [ ] Implementar `frontend/src/components/dashboard/EsgExportBar.tsx`:
  - Botones de 1 clic **"Descargar Reporte ESG (PDF)"** y **"Exportar Datos (CSV)"**, respetando el filtro activo (`data_scope`) con feedback visual de descarga y manejo de errores.
- [ ] Incluir tabla/ranking de Gamificación Institucional (`GET /api/teams`) mostrando puntos, ítems, $CO_2$ evitado y racha por equipo/área.

### T5.5 — Consola de Control de Modo Demo / Seed Reversible y Script de Arranque Local
- [ ] Implementar `frontend/src/components/dashboard/DemoControlPanel.tsx`:
  - Muestra conteo explícito de eventos reales vs. demo (`GET /api/demo/status`).
  - Botón **"Cargar Escenario Demo 24h"** (`POST /api/demo/seed`), botón **"Simular Detección Multi-Objeto en Vivo"** (`POST /api/demo/simulate-event`) y botones diferenciados con confirmación **"Limpiar Solo Demo"** (`reset demo_only`) y **"Reiniciar Todo a 0"** (`reset all`).
- [ ] Ensamblar `frontend/src/app/dashboard/page.tsx` y pulir navegación limpia en `frontend/src/app/page.tsx` entre `/kiosk` y `/dashboard`.
- [ ] Crear script utilitario `scripts/dev/start_local.ps1` para iniciar Backend (`uvicorn`) y Frontend (`next start` / `next dev`) coordinadamente en Windows, documentándolo en `README.md`.

### T5.6 — Validación Integral E2E, Ensayo Offline en Modo Avión y Cierre Definitivo
- [ ] Ejecutar toda la suite backend (`pytest -v`) verificando 0 regresiones.
- [ ] Ejecutar verificación frontend completa (`npx tsc --noEmit`, `npm run lint`, `npm run build`).
- [ ] Ejecutar **Prueba E2E Offline (QA-13)** con Wi-Fi desconectado (Modo Avión), recorriendo el guión completo de 4 minutos de `GUION_DEMO_Y_RESILIENCIA_HACKDAY.md`:
  - Kiosco (detección simple, multi-objeto, voz, daltonismo, baja confianza, Active Learning, QR `/claim/[token]`).
  - Dashboard (recepción WebSocket en vivo, filtro Real vs Demo, alerta `>=80%` + ETA + vaciado, Contaminación Evitada, exportación Active Learning, descarga PDF y CSV válidos, Seed + Reset limpio).
- [ ] Verificar consumo real de CPU y RAM con ambos procesos y navegador abiertos en la laptop objetivo (Regla 10).
- [ ] Actualizar documentación final y generar `Documentacion/05_Informes_de_Fases/INFORME_FASE_05.md`.
- [ ] Commits atómicos + `git push` y presentar entrega final para aprobación humana.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Frontend nuevo/modificado:**
  - `frontend/src/hooks/useDashboardSocket.ts`
  - `frontend/src/components/shared/DataScopeBadge.tsx`
  - `frontend/src/components/dashboard/{KpiSummaryGrid.tsx, MaterialDistributionChart.tsx, PeakHoursChart.tsx, BinCapacityPanel.tsx, ContaminationCard.tsx, ActiveLearningTable.tsx, EsgExportBar.tsx, DemoControlPanel.tsx}`
  - `frontend/src/app/dashboard/page.tsx`
  - `frontend/src/app/page.tsx` (actualización final)
- **Operación y documentación:**
  - `scripts/dev/start_local.ps1`
  - `README.md` (guía definitiva de instalación, fine-tuning y arranque offline)
- **Endpoints consumidos:** `GET /api/analytics/*`, `POST /api/analytics/bins/{id}/empty`, `GET /api/reports/esg.{pdf,csv}`, `GET|PATCH|POST /api/active-learning/*`, `GET /api/teams`, `GET|POST /api/demo/*`, `WS /ws/dashboard`

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

### Pruebas y Verificaciones Obligatorias
1. `pytest -v` completo (todas las suites de Fases 1–3) en verde.
2. `npx tsc --noEmit`, `npm run lint`, `npm run build` en verde sin `any`.
3. **Actualización en vivo (`/kiosk` → `/dashboard`):** Confirmar un descarte en Kiosco (o simular evento) y observar actualización automática en `/dashboard` en `< 1s` sin recargar página.
4. **Descarga 1 Clic ESG:** Descargar PDF y CSV desde `/dashboard` tanto en modo `all` como `real_only`, abrir y verificar legibilidad, totales consistentes y nota metodológica.
5. **Flujo Demo Reversible:** Ejecutar `Cargar Demo 24h` → comprobar alerta `>=80%` y horas pico → ejecutar `Limpiar Solo Demo` → comprobar que solo permanecen los eventos reales.
6. **Prueba Modo Avión (QA-13):** Confirmar 0 peticiones fallidas a recursos externos y operación completa sin internet.

### Criterios de Aceptación
- [ ] Los 9 valores agregados del proyecto + Modo Demo funcionan integradamente y sin errores.
- [ ] Transparencia total Real vs. Demo y notas metodológicas ESG visibles en Dashboard y PDF (Regla 16).
- [ ] Consumo de CPU/RAM dentro del presupuesto del Intel Core i5-1135G7 / 16 GB RAM (Regla 10).
- [ ] Ensayo completo del guión de 4 minutos exitoso y verificado sin Wi-Fi.
- [ ] Informe de cierre de Fase 5 entregado y repositorio sincronizado en GitHub.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Impacto | Plan de Contingencia |
| :--- | :---: | :--- |
| Exceso de re-renders en gráficas de Recharts al recibir eventos rápidos por WebSocket | Bajo | Aplicar *debounce* de `300ms` en el refresco de `/dashboard` y memoizar datasets de gráficas. |
| Navegador bloquea descarga directa de PDF/CSV por CORS en `localhost` | Medio | Configurar `Content-Disposition` y `expose_headers=["Content-Disposition"]` en middleware CORS de FastAPI y descargar vía `fetch` + `Blob` URL o enlace directo verificado. |
| Latencia de arranque en `next dev` el día de la demo | Medio | Compilar versión de producción (`npm run build` + `npm run start`) en `scripts/dev/start_local.ps1` para arranque instantáneo y menor consumo de CPU/RAM en vivo. |
