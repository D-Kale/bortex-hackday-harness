# Estrategia de Pruebas y Aseguramiento de Calidad (QA)
## EcoVision (SortData)

> **Reglas aplicables:** Reglas 8, 9, 10, 11, 12, 16 y 18 de `reglamento_ecovision.md`

---

## 1. Filosofía de Verificación

En **EcoVision** ninguna funcionalidad se considera terminada solo porque compila o inicia sin excepciones. Toda fase debe cerrar con evidencia ejecutable y reproducible en local, garantizando cero regresiones sobre los 9 valores agregados y la operación offline.

---

## 2. Pirámide de Pruebas

| Capa | Herramientas | Frecuencia | Alcance Principal |
| :--- | :--- | :--- | :--- |
| **1. Unitarias (Backend & Visión)** | `pytest` + reloj inyectable | Antes de cada commit | `waste_rules.json` schema, tracker IoU, estabilización `1.5s`, cooldown `3.0s`, cálculos de llenado/ETA, contaminación evitada, cropper por bounding box. |
| **2. Integración API & WebSocket** | `pytest` + `fastapi.testclient.TestClient` + SQLite temporal (`tmp_path`) | Al completar cada módulo y al cierre de fase | Todos los endpoints REST, validación de errores `400/404/409/422`, generación real de archivos PDF/CSV, ciclo `seed -> analytics -> reset`, flujo `/ws/kiosk` y `/ws/dashboard`. |
| **3. Calidad Estática y Build Frontend** | `tsc --noEmit`, `eslint`, `next build` | Antes de commits frontend y al cierre de Fases 4 y 5 | Tipado estricto (cero `any`), cero referencias rotas a tipos compartidos, bundle sin dependencias externas bloqueantes. |
| **4. Pruebas de Rendimiento Edge AI** | `scripts/vision/benchmark_cpu.py` + `psutil` | Cierre Fase 2 y Fase 5 | Medición real en Intel Core i5-1135G7: latencia p50/p95, FPS efectivos, RAM pico y liberación de cámara OpenCV al cerrar. |
| **5. Integración E2E y Resiliencia Offline** | Checklist guiado con navegador en Modo Avión | Cierre Fase 4 y Fase 5 | Flujo completo sin Wi-Fi: Kiosco + Voz + Daltonismo + Multi-Objeto + Active Learning + QR `/claim` + Dashboard + PDF/CSV + Demo Seed/Reset. |

---

## 3. Casos Críticos Obligatorios (Regla 9 y Edge Cases de Alto Riesgo)

Cada uno de los siguientes escenarios **debe** tener prueba automatizada dedicada antes de cerrar las fases correspondientes:

| ID | Escenario Crítico | Resultado Esperado | Fase |
| :--- | :--- | :--- | :---: |
| **QA-01** | **Anti-duplicados `< 1.5s`:** Objeto visible durante `1.4s` y retirado | `0` eventos persistidos en SQLite; contador de contenedor intacto. | Fase 2 |
| **QA-02** | **Estabilización exacta `>= 1.5s` + Cooldown `3.0s`:** Objeto sostenido `4.0s` continuos | Exactamente `1` evento persistido (nunca 2 o más); track entra en `cooldown`. | Fase 2 |
| **QA-03** | **Tolerancia a parpadeo:** Objeto estable `1.0s`, ausente `0.25s` (1–2 frames), vuelve `0.6s` | No pierde el progreso y confirma al completar `1.5s` efectivos. | Fase 2 |
| **QA-04** | **Detección multi-objeto simultánea:** Lata (`metal_cans`) + servilleta (`non_recyclable`) en mismo cuadro | Ambos se confirman con el mismo `session_batch_id`, generan 1 solo token QR con suma combinada de puntos y 2 eventos en DB. | Fase 2–3 |
| **QA-05** | **Incertidumbre `< 60%`:** Detección con `confidence = 0.52` durante `2.5s` | NO registra evento automático; emite estado `low_confidence` en WS. | Fase 2 |
| **QA-06** | **Privacidad en Active Learning:** Corrección sobre frame `640x480` con bbox `100x120` | Imagen guardada en disco tiene dimensiones estrictamente acotadas al bbox (+ máx 5% margen), nunca `640x480` completo; rechazo de path traversal `../`. | Fase 2–3 |
| **QA-07** | **Predicción de llenado, ETA y alerta `>= 80%`:** Contenedor llega a 48/60 botellas con ritmo de 12/hora | `fill_percentage == 80.0`, `alert_active == True`, `eta_minutes_to_full == 60`. Tras vaciado: `0.0%` y `alert_active == False`. | Fase 3 |
| **QA-08** | **Contaminación Evitada:** 3 eventos `non_recyclable` + 2 redirecciones `low_confidence` + 1 corrección manual hacia `non_recyclable` | Índice reporta `6` incidentes evitados con desglose exacto por causa. | Fase 3 |
| **QA-09** | **Reportes ESG 1 clic (PDF y CSV):** Descarga con datos reales + demo | PDF empieza con `%PDF-`, tamaño > 2 KB, contiene aviso metodológico y sello Demo/Real; CSV válido UTF-8 con BOM y encabezados exactos. | Fase 3 |
| **QA-10** | **Reclamo QR idempotente:** Dos `POST /api/claim/{token}` seguidos | Primero devuelve `200 OK` y acredita puntos; segundo devuelve `409 Conflict` (`TOKEN_ALREADY_CLAIMED`) sin duplicar puntos. | Fase 3 |
| **QA-11** | **Reversibilidad Modo Demo (Regla 16):** 2 eventos reales + `POST /api/demo/seed` (140 demo) + `POST /api/demo/reset (demo_only)` | Quedan exactamente los 2 eventos reales; `bin_states` y `teams` coinciden exactamente con los 2 eventos reales. | Fase 3 |
| **QA-12** | **Desconexión y recuperación:** Detener backend 5s y reiniciarlo con `/kiosk` y `/dashboard` abiertos | UI muestra badge de reconexión sin crashear y restablece WebSocket automáticamente al volver el servidor. | Fase 4–5 |
| **QA-13** | **Resiliencia Offline Total (Modo Avión):** Desconectar Wi-Fi completamente | Kiosco, cámara/mock, voz en español, QR SVG, Dashboard, gráficas y descarga PDF/CSV funcionan al 100% sin errores de red externa. | Fase 5 |

---

## 4. Criterios Generales de Paso (*Quality Gates*)

Una fase **NO** puede cerrarse ni recibir `git push` si ocurre cualquiera de las siguientes condiciones:
- Algún test de `pytest` falla.
- `tsc --noEmit` o `next build` reporta errores o uso injustificado de `any`.
- Existen datos basura, archivos `.db`, recortes de imagen o pesos pesados sin ignorar en `git status`.
- Falta el informe de cierre correspondiente en `Documentacion/05_Informes_de_Fases/`.
