# Plan de Implementación — Fase 01: Cimientos, Fuente Única de Verdad y Base de Datos
## EcoVision (SortData)

> **Fase:** 01 de 05  
> **Prerrequisito:** Aprobación humana expresa de la Fase 0 (Planificación Maestra)  
> **Documentos de referencia:** `Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md`, `ADR-001`, `ADR-003`

---

## 1. Identificación y Objetivo de la Fase

- **Nombre:** Cimientos del Monorepo, Configuración SSOT (`waste_rules.json`) y Esquema SQLite.
- **Objetivo principal:** Establecer la infraestructura local limpia y reproducible (Git, `.gitignore`, entornos backend/frontend, configuración centralizada validada, base de datos SQLite con las 7 tablas en modo WAL, primeros endpoints REST y contrato TypeScript espejo) dejando una base verificada y libre de deuda técnica para montar el Motor de Visión en Fase 2.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### T1.1 — Control de Versiones, Seguridad del Repositorio y Entorno Base (Reglas 2, 13 y INC-001)
- [ ] Inicializar repositorio Git (`git init -b main`) si aún no existe y verificar configuración de usuario/remoto (informando si falta URL de GitHub).
- [ ] Crear `.gitignore` excluyendo `.venv/`, `venv/`, `__pycache__/`, `.pytest_cache/`, `node_modules/`, `frontend/.next/`, `backend/data/*.db*`, `backend/data/active_learning/`, `backend/weights/*.pt`, `backend/weights/*.onnx`, `datasets/`, `.env` y archivos temporales del SO.
- [ ] Crear `.env.example` con todas las variables documentadas en `ARQUITECTURA_INICIAL.md` (Sección 9) y `README.md` inicial con instrucciones de arquitectura y arranque local.
- [ ] Realizar el primer commit atómico con la documentación de Fase 0 y archivos base (`docs(planning): initialize repository and commit phase 0 planning`).

### T1.2 — Entorno Backend Python y Fuente Única de Verdad (`waste_rules.json`)
- [ ] Crear entorno virtual local (`backend/.venv`) e instalar dependencias mínimas de Fase 1 (`fastapi`, `uvicorn[standard]`, `sqlmodel`, `pydantic-settings`, `pytest`, `httpx`).
- [ ] Crear `backend/config/waste_rules.json` respetando exactamente el esquema aprobado en `ARQUITECTURA_INICIAL.md` (5 categorías, colores WCAG, formas geométricas, pesos, $CO_2$, micro-tips, alertas, `model_class_mappings`).
- [ ] Implementar `backend/app/core/config.py` (`Settings` vía `pydantic-settings`) y `backend/app/core/logging_config.py` (logging estructurado con timestamps y módulo).
- [ ] Implementar `backend/app/schemas/rules.py` y `backend/app/core/rules_loader.py` con función `load_waste_rules(path: Path) -> WasteRulesConfig` que valide:
  - Existencia obligatoria de las 5 categorías exactas (`plastic_pet`, `metal_cans`, `paper_cardboard`, `organic`, `non_recyclable`).
  - Unicidad de `id`, `yolo_class_id` y `accessibility.shape`.
  - Rangos válidos (`0 < confidence_min < 1`, `stabilization_seconds > 0`, `bin_alert_threshold_pct` en `(0, 100]`, pesos/volúmenes > 0).

### T1.3 — Base de Datos SQLite (SQLModel) e Inicialización Idempotente
- [ ] Implementar `backend/app/db/session.py`: motor SQLite con `check_same_thread=False`, activación automática de `PRAGMA journal_mode=WAL` y `PRAGMA foreign_keys=ON`, y generador `get_session()`.
- [ ] Implementar `backend/app/db/models.py` con las 7 tablas exactas definidas en `ARQUITECTURA_INICIAL.md`: `Team`, `BinState`, `BinEmptyingLog`, `WasteEvent`, `ActiveLearningItem`, `QrClaimToken`, `DemoRun`.
- [ ] Implementar `backend/app/db/init_db.py` (`init_db(engine, rules)`) que cree las tablas y haga *upsert* idempotente de:
  - Los 5 registros base en `bin_states` derivados exclusivamente de `waste_rules.json`.
  - Los 4 equipos institucionales base en `teams` (`ING` Ingeniería, `DIS` Diseño, `OPS` Operaciones, `VIS` Visitantes marcado `is_default=True`).

### T1.4 — Aplicación FastAPI Base y Endpoints de Cimientos
- [ ] Implementar `backend/app/main.py` con `lifespan` (carga/validación de reglas + `init_db`), CORS configurado desde `.env` y manejador uniforme de errores (`detail` + `error_code`).
- [ ] Implementar `backend/app/api/routes/health.py` (`GET /api/health`) reportando `status`, `db_ok`, `vision_mode: "not_initialized"`, `camera_connected: false`, `active_fps: 0.0`, `rules_version`, `demo_data_present`.
- [ ] Implementar `backend/app/api/routes/config.py` (`GET /api/config/waste-rules`) devolviendo `WasteRulesConfig` desde memoria.

### T1.5 — Scaffolding Frontend Next.js Offline-Ready y Tipos Compartidos
- [ ] Inicializar `frontend/` con Next.js (App Router), TypeScript (`strict: true`), Tailwind CSS y `lucide-react` sin peticiones a Google Fonts en tiempo de ejecución.
- [ ] Crear `frontend/src/types/ecovision.ts` con todas las interfaces compartidas sincronizadas con Pydantic (`ARQUITECTURA_INICIAL.md` Sección 8).
- [ ] Crear `frontend/src/lib/api.ts` (cliente HTTP tipado con timeout y errores estructurados) y `frontend/src/hooks/useWasteRules.ts`.
- [ ] Crear página índice mínima `frontend/src/app/page.tsx` que conecte a `GET /api/health` y `GET /api/config/waste-rules`, mostrando los 5 contenedores (color + forma geométrica SVG preliminar) y enlaces preparados a `/kiosk` y `/dashboard`.

### T1.6 — Suite de Pruebas de Fase 1, Documentación y Cierre
- [ ] Escribir y ejecutar `backend/tests/conftest.py` y `backend/tests/test_rules_and_db.py`.
- [ ] Ejecutar verificación frontend (`npx tsc --noEmit`, `npm run lint`, `npm run build`).
- [ ] Actualizar documentación y generar `Documentacion/05_Informes_de_Fases/INFORME_FASE_01.md`.
- [ ] Commits atómicos + `git push` (si hay remoto configurado) y detenerse esperando aprobación para Fase 2.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Raíz:** `.gitignore`, `.env.example`, `README.md`
- **Backend:**
  - `backend/requirements.txt`
  - `backend/config/waste_rules.json`
  - `backend/app/main.py`
  - `backend/app/core/{config.py, logging_config.py, rules_loader.py}`
  - `backend/app/schemas/rules.py`
  - `backend/app/db/{session.py, models.py, init_db.py}`
  - `backend/app/api/routes/{health.py, config.py}`
  - `backend/tests/{conftest.py, test_rules_and_db.py}`
- **Frontend:**
  - `frontend/package.json`, `frontend/tsconfig.json`, `frontend/next.config.ts`
  - `frontend/src/types/ecovision.ts`
  - `frontend/src/lib/api.ts`
  - `frontend/src/hooks/useWasteRules.ts`
  - `frontend/src/app/{layout.tsx, page.tsx, globals.css}`
- **Endpoints entregados:** `GET /api/health`, `GET /api/config/waste-rules`

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

### Pruebas Obligatorias (`pytest` + Frontend)
1. `test_load_valid_waste_rules`: valida carga de las 5 categorías, formas geométricas únicas y umbrales (`0.60`, `1.5s`, `80%`).
2. `test_invalid_waste_rules_fails_fast`: confirma que un JSON sin una categoría obligatoria o con forma repetida lanza `ValueError` / `ValidationError`.
3. `test_init_db_is_idempotent`: ejecutar `init_db` dos veces sobre la misma SQLite mantiene exactamente `5` `bin_states` y `4` `teams` base sin duplicados.
4. `test_sqlite_wal_and_foreign_keys_enabled`: verifica `PRAGMA journal_mode == 'wal'` y `PRAGMA foreign_keys == 1` (rechaza insertar evento con `category_id` inexistente).
5. `test_health_and_config_endpoints`: `GET /api/health` y `GET /api/config/waste-rules` responden `200 OK` con payload exacto del contrato.
6. Frontend: `npx tsc --noEmit` pasa con 0 errores y `npm run build` compila limpio.

### Review Focus (Edge Cases Cubiertos)
- Ejecución repetida de arranque de FastAPI sobre BD existente (idempotencia).
- Intento de insertar `waste_event` con `category_id` o `team_code` inválido (rechazado por FK).
- Arranque con archivo `waste_rules.json` corrupto (error claro al iniciar, nunca fallo silencioso).

### Criterios de Aceptación
- [ ] `backend/config/waste_rules.json` existe y es la única definición de taxonomía y factores.
- [ ] SQLite crea las 7 tablas y respeta claves foráneas y modo WAL.
- [ ] `pytest` pasa al 100% y `npm run build` / `tsc --noEmit` pasan sin errores.
- [ ] `.gitignore` bloquea `.venv`, `node_modules`, `.next`, `*.db` y `.env`.
- [ ] Informe de cierre de Fase 1 entregado y cambios subidos con commits atómicos.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Impacto | Plan de Contingencia |
| :--- | :---: | :--- |
| Conflicto de versión de Python o Node en Windows | Medio | Verificar `python --version` (>=3.11) y `node --version` (>=18/20) al inicio de Fase 1; fijar versiones compatibles en `requirements.txt` y `package.json`. |
| Bloqueo de `PRAGMA journal_mode=WAL` en carpeta sincronizada con OneDrive | Alto | **Riesgo específico del entorno (`OneDrive\Desktop\EcoVision`):** OneDrive puede bloquear archivos `.db-wal`/`.db-shm`. Permitir override de `DATABASE_URL` o fallback automático probado a `DELETE` journal mode si falla WAL, registrándolo en `INC-XXX` y `ADR`. |
| Falta de remoto GitHub configurado aún | Bajo | Realizar commits atómicos locales completos y solicitar URL del repositorio al usuario al cerrar la fase (Regla 4). |
