# ADR-003: Fuente Única de Verdad (`waste_rules.json`) y Transparencia de Métricas ESG / Demo

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Línea Base Fase 0)
- **Reglas asociadas:** Reglas 7 y 16

## 1. Problema que Resuelve
Duplicar nombres de contenedores, colores, formas geométricas, pesos estimados, factores de $CO_2$ y mensajes de micro-educación entre backend Python, generador PDF y componentes React genera inconsistencias difíciles de detectar y viola la Regla 7. Adicionalmente, mezclar datos simulados de presentación con detecciones reales en vivo comprometería la integridad analítica exigida por la Regla 16.

## 2. Decisión
1. **SSOT estricto:** `backend/config/waste_rules.json` almacena toda la taxonomía, accesibilidad, capacidades de contenedores, factores ambientales estimados, frases de voz, micro-consejos y mapeos de clases de modelos. Al iniciar FastAPI, `rules_loader.py` lo valida con Pydantic v2 (fallando rápido si falta alguna de las 5 categorías o un campo obligatorio) y lo expone en `GET /api/config/waste-rules`.
2. **Transparencia de estimaciones:** Todo KPI derivado de peso o $CO_2$ lleva asociada la nota metodológica (`methodology_disclaimer`) tanto en la UI del Dashboard como en el pie de página del PDF ESG.
3. **Aislamiento Real vs. Demo:** Toda entidad transaccional (`waste_events`, `active_learning_queue`, `qr_claim_tokens`, `bin_emptying_logs`) incluye la columna booleana `is_demo`. Todos los endpoints analíticos y de reportes soportan `data_scope=all|real_only|demo_only`, y `POST /api/demo/reset` recalcula determinísticamente `bin_states` y `teams`.

## 3. Alternativas Evaluadas
- **Constantes duplicadas en Python y TypeScript:** Rechazada explícitamente por Regla 7.
- **Base de datos separada para Modo Demo:** Rechazada por añadir complejidad de cambio de conexión en caliente y dificultar la demostración fluida de combinar histórico simulado + evento real en vivo durante la presentación (siempre con insignia visible).

## 4. Ventajas y Desventajas
- **Ventajas:** Cero divergencia visual o numérica entre Kiosco, Dashboard y PDF; calibración de factores de $CO_2$ o capacidades editando un solo archivo JSON; limpieza reversible garantizada antes de presentar al jurado.
- **Desventajas:** El frontend depende de cargar `GET /api/config/waste-rules` al inicio (mitigado con estado de carga explícito y caché en memoria mientras dure la sesión).

## 5. Impacto en CPU y RAM
- **CPU / RAM:** Despreciable (< 50 KB en memoria, cargado una vez en arranque y servido desde RAM).
