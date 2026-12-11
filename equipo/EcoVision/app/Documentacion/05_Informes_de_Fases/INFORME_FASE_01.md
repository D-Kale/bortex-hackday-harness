# Informe de Cierre — Fase 01: Cimientos, Fuente Única de Verdad y Base de Datos
## EcoVision (SortData)

> **Fecha de cierre:** 2026-12-09  
> **Plan de referencia:** `Fases de implementacion/01_Cimientos_y_Base_de_Datos/PLAN_FASE_01.md`  
> **Estado de la fase:** COMPLETADA (detenido en espera de aprobación humana expresa para iniciar Fase 02)

---

## 1. Objetivos Establecidos
1. Configurar entorno base reproducible (`.env.example`, `README.md`, `backend/.venv` en Python 3.11).
2. Crear y validar estrictamente la Fuente Única de Verdad `backend/config/waste_rules.json` (Regla 7).
3. Implementar la capa de base de datos SQLite vía SQLModel con las 7 tablas del contrato, claves foráneas activas, modo WAL con fallback defensivo e inicialización idempotente de contenedores y equipos base.
4. Implementar la aplicación FastAPI base con `GET /api/health` y `GET /api/config/waste-rules`.
5. Crear el scaffolding `frontend/` en Next.js (App Router) + TypeScript estricto + Tailwind CSS 100% offline-ready, tipos espejo `ecovision.ts`, cliente HTTP y página índice de verificación conectada al backend.
6. Ejecutar pruebas automatizadas (`pytest`, `tsc --noEmit`, `eslint`, `next build`), documentar cierre y sincronizar con GitHub.

---

## 2. Actividades Planificadas y Realizadas

| ID | Actividad | Estado | Evidencia Verificable |
| :--- | :--- | :---: | :--- |
| T1.1 | Control de versiones, `.gitignore`, `.env.example` y `README.md` | **Terminado** | `.gitignore`, `.env.example`, `README.md`, repo sincronizado `eduardoevz/EcoVision` |
| T1.2 | `backend/.venv` (Python 3.11.9), `waste_rules.json` y validador Pydantic | **Terminado** | `backend/config/waste_rules.json`, `backend/app/schemas/rules.py`, `backend/app/core/{config.py, logging_config.py, rules_loader.py}` |
| T1.3 | Capa SQLite SQLModel (7 tablas, WAL, FK, inicialización idempotente) | **Terminado** | `backend/app/db/{models.py, session.py, init_db.py}` + prueba en workspace real (`db_journal_mode='wal'`) |
| T1.4 | Aplicación FastAPI base + `/api/health` y `/api/config/waste-rules` | **Terminado** | `backend/app/main.py`, `backend/app/api/{deps.py, routes/health.py, routes/config.py}` |
| T1.5 | Scaffolding `frontend/` Next.js 16 offline-ready + tipos espejo TS | **Terminado** | `frontend/src/types/ecovision.ts`, `frontend/src/lib/api.ts`, `frontend/src/hooks/useWasteRules.ts`, `frontend/src/components/shared/BinShapeIcon.tsx`, `frontend/src/app/{layout.tsx, globals.css, page.tsx}` |
| T1.6 | Suite `pytest`, verificación estática/build frontend, informe y `git push` | **Terminado** | `7 passed` en `pytest`; `0` errores en `tsc`, `eslint` y `next build`; sincronizado en `origin/main` |

---

## 3. Funcionalidades Implementadas y Cambios Realizados
- **Configuración y documentación:** `.env.example`, `README.md`, `ADR-006_Seleccion_Runtime_Python_3_11.md` y actualización de `ADR_INDEX.md` y `REGISTRO_INCIDENCIAS.md`.
- **Backend FastAPI + SQLite:**
  - `backend/config/waste_rules.json`: 5 categorías (`plastic_pet`, `metal_cans`, `paper_cardboard`, `organic`, `non_recyclable`), accesibilidad color WCAG + 5 formas geométricas exclusivas (`circle`, `triangle`, `square`, `hexagon`, `diamond`), métricas estimadas, micro-consejos, voz en español y mapeos `ecovision_custom_5c` / `coco_fallback`.
  - Validación *fail-fast* con Pydantic v2 (unicidad de categorías, IDs YOLO `0..4`, formas geométricas distintas, colores hexadecimales válidos).
  - 7 tablas SQLModel (`teams`, `bin_states`, `bin_emptying_logs`, `waste_events`, `active_learning_queue`, `qr_claim_tokens`, `demo_runs`) con `PRAGMA foreign_keys=ON`, `CheckConstraint` de confianza `[0, 1]` y `PRAGMA journal_mode=WAL` con fallback defensivo.
  - Endpoints `GET /api/health` y `GET /api/config/waste-rules` con manejo uniforme de errores (`detail` + `error_code`) y CORS configurado.
- **Frontend Next.js (App Router, offline-first):**
  - Eliminada la dependencia de `next/font/google` generada por plantilla para garantizar 0 peticiones de red en Modo Avión (Regla 8 y ADR-005).
  - Contrato compartido estricto `frontend/src/types/ecovision.ts` sin ningún `any`.
  - Componente accesible `BinShapeIcon.tsx` y página índice `src/app/page.tsx` que consume `/api/health` y `/api/config/waste-rules` dinámicamente.

---

## 4. Problemas y Errores Encontrados (Resueltos)
- **Selección de Python 3.11 frente a Python 3.14 por defecto (`ADR-006`):** Se detectó que `python` en el sistema apunta a `3.14.7`, mientras `py -3.11` (`3.11.9`) está instalado. Se fijó explícitamente Python 3.11 para `backend/.venv` evitando incompatibilidades de *wheels* en Fase 2 (PyTorch/OpenCV/ONNX).
- **`INC-002` (ESLint React 19 `react-hooks/set-state-in-effect`):** Al correr `npm run lint` en Next.js 16.5.1, `useWasteRules.ts` y `page.tsx` dispararon error por invocar `setLoading(true)` de forma síncrona dentro de `useEffect`. Se refactorizó la carga inicial asíncrona dentro de `useEffect` con cancelación en `cleanup`, pasando `eslint` con 0 errores y 0 warnings.
- **Limpieza de plantilla Next.js:** Se removieron archivos boilerplate no utilizados de `create-next-app` (`frontend/AGENTS.md`, `frontend/README.md`, `frontend/public/*.svg`) para mantener el repositorio limpio.

---

## 5. Problemas que Permanecen sin Resolver / Pendientes No Bloqueantes
- **Advertencia menor de Starlette en `pytest`:** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead` (informativa, sin impacto funcional en `fastapi-0.166.0` / `httpx-0.29.0`; se puede evaluar actualización a `httpx2` en fases posteriores si se estabiliza).
- **Riesgo OneDrive + SQLite WAL:** Confirmado funcionando actualmente en el workspace (`db_journal_mode='wal'`), pero se mantiene vigilancia durante pruebas de concurrencia alta en Fases 2 y 3.

---

## 6. Pruebas Ejecutadas y Resultados Obtenidos

| Prueba / Comando | Tipo | Resultado | Métrica / Evidencia |
| :--- | :--- | :---: | :--- |
| `backend\.venv\Scripts\python.exe -m pytest -v` | Unitaria + Integración API/DB | **PASS** | `7 passed` en `0.25s` (SSOT válido/corrupto/duplicado, idempotencia, 7 tablas, WAL+FK+CheckConstraint, `/api/health`, `/api/config/waste-rules`) |
| Prueba de arranque en workspace real (`TestClient(app)`) | Integración SQLite local | **PASS** | `HTTP 200`, `db_ok=True`, `db_journal_mode='wal'`, `rules_version='1.0.0'` |
| `npx tsc --noEmit` (`frontend/`) | Tipado estricto TS | **PASS** | `0` errores, `0` usos de `any` |
| `npm run lint` (`frontend/`) | Análisis estático ESLint 10 | **PASS** | `0` errores, `0` warnings |
| `npm run build` (`frontend/`) | Compilación producción Next.js 16 | **PASS** | Compilación Turbopack `522ms`, TS `1.6s`, prerenderizado estático limpio |

---

## 7. Decisiones Técnicas Tomadas y Desviaciones Respecto al Plan
- **Nueva decisión registrada:** `Documentacion/04_Decisiones_Tecnicas/ADR-006_Seleccion_Runtime_Python_3_11.md` (uso explícito de Python 3.11 en `backend/.venv`).
- **Extensión de esquema en `/api/health`:** Se añadió el campo informativo `db_journal_mode` en `HealthResponse` (sincronizado simultáneamente en `backend/app/schemas/rules.py` y `frontend/src/types/ecovision.ts`) para hacer observable el estado WAL en tiempo real.
- **Sin desviaciones de alcance:** 100% alineado con `PLAN_FASE_01.md` y la Regla 15.

---

## 8. Control de Versiones y Estado de GitHub (Reglas 2 y 4)
- **Commits atómicos generados en Fase 01:**
  - `dbeb02e` — `build(config): add env example, README and Python 3.11 ADR`
  - `46591c1` — `feat(backend): add waste_rules SSOT, SQLite SQLModel schema and base FastAPI API`
  - `c7a2dc6` — `feat(frontend): scaffold offline-ready Next.js app and shared TypeScript contracts`
  - Commit de cierre documental de Fase 01 (`docs(phase-01): add Phase 1 closure report and incident INC-002`).
- **Verificación `.gitignore`:** Confirmado que `backend/.venv/`, `backend/data/ecovision.db*`, `frontend/node_modules/` y `frontend/.next/` quedan excluidos del control de versiones.
- **Estado de GitHub:** Sincronizado en `origin/main` (`https://github.com/eduardoevz/EcoVision`).

---

## 9. Verificación de Criterios de Aceptación (*Definition of Done*)
- [x] `backend/config/waste_rules.json` creado y validado como Fuente Única de Verdad.
- [x] SQLite crea las 7 tablas con claves foráneas y modo WAL activos.
- [x] `pytest` pasa al 100% (7/7) y `tsc --noEmit`, `eslint` y `next build` pasan con 0 errores.
- [x] `.gitignore` protege entornos, BD local, crops, pesos y secretos.
- [x] Informe de cierre entregado y commits sincronizados en GitHub.

---

## 10. Conclusiones, Riesgos para la Fase 02 y Solicitud de Aprobación
- **Conclusión:** Los cimientos de backend, base de datos, SSOT y frontend offline-ready están probados, limpios y sincronizados en GitHub.
- **Riesgos principales para la Fase 02 (Motor de Visión Edge AI):**
  1. Consumo de CPU/latencia en `Intel Core i5-1135G7` al correr PyTorch CPU → se medirá empíricamente con `benchmark_cpu.py` y se soportará exportación a ONNX Runtime CPU (`imgsz=416`) + control `6–8 FPS`.
  2. Disponibilidad física de cámara durante pruebas automatizadas → se priorizará implementar `VISION_MOCK_MODE=true` junto con `YOLODetector` y pruebas deterministas del tracker `1.5s`.
- **Estado de avance:** Detenido en espera de aprobación humana expresa conforme a las Reglas 5 y 18 para iniciar la **Fase 02: Motor de Visión Edge AI**.
