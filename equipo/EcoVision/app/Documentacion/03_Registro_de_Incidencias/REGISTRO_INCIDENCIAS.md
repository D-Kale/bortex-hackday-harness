# Registro de Incidencias y Cambios Correctivos
## EcoVision (SortData)

> **Regla aplicable:** Regla 17 del `reglamento_ecovision.md`  
> Todo error relevante (fallos de cámara, cuellos de botella en WebSocket, errores de generación de PDF, inconsistencias de conteo o bloqueos de entorno) debe quedar documentado aquí con evidencia verificable, nunca omitido aunque ya haya sido resuelto.

---

## 1. Clasificación de Severidad

| Nivel | Descripción | Acción Requerida |
| :--- | :--- | :--- |
| **P0 — Bloqueante** | Impide ejecutar la demo local, rompe la inferencia, corrompe datos o falla el build. | Detener avance de fase hasta resolver y verificar con prueba. |
| **P1 — Alto** | Afecta uno de los 9 valores agregados, latencia > 300ms sostenida o fallo de accesibilidad. | Resolver dentro de la fase actual antes del informe de cierre. |
| **P2 — Medio** | Defecto visual menor, mensaje impreciso o degradación recuperable con fallback. | Resolver en fase actual o documentar explícitamente como pendiente no bloqueante. |
| **P3 — Bajo** | Mejora cosmética o deuda técnica menor sin impacto en demo. | Registrar en backlog post-MVP. |

---

## 2. Plantilla de Registro de Incidencia

```markdown
### INC-XXX — [Título breve y descriptivo]
- **Fecha:** YYYY-MM-DD
- **Fase:** Fase 0X
- **Severidad:** P0 / P1 / P2 / P3
- **Estado:** Abierta | En investigación | Resuelta | Mitigada
- **Descripción del problema:** [Síntoma exacto y cómo reproducirlo]
- **Causa raíz:** [Diagnóstico técnico comprobado]
- **Solución aplicada:** [Cambio concreto implementado]
- **Archivos afectados:**
  - `ruta/al/archivo`
- **Verificación:** [Comando o prueba ejecutada que confirma la resolución]
```

---

## 3. Historial de Incidencias

| ID | Fecha | Fase | Severidad | Estado | Resumen |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `INC-001` | 2026-12-09 | Fase 0 | P2 (Entorno) | Resuelta | Repositorio Git inicializado en rama `main`, protegido con `.gitignore` y sincronizado con GitHub (`eduardoevz/EcoVision`). |
| `INC-002` | 2026-12-09 | Fase 1 | P2 (Frontend/Lint) | Resuelta | Regla estricta `react-hooks/set-state-in-effect` de React 19 / Next.js 16 en carga inicial de `useWasteRules.ts` y `page.tsx`. |
| `INC-003` | 2026-12-09 | Fase 4 | P2 (Frontend/Build) | Resuelta | Prerenderizado Next.js 16 (Cache Components) requirió envolver `useParams()` de `/claim/[token]` en `<Suspense>`. |
| `INC-004` | 2026-12-10 | Post-Fase 5 | P1 (WebSocket/Kiosco) | Resuelta | Handshake WebSocket (`/ws/kiosk` y `/ws/dashboard`) rechazado con `HTTP 431 Request Header Fields Too Large` cuando el navegador adjunta cookies acumuladas en `localhost` > `8 KiB`. |

---

### INC-001 — Repositorio Git local sin inicializar al inicio de Fase 0
- **Fecha:** 2026-12-09
- **Fase:** Fase 0 (Planificación Maestra)
- **Severidad:** P2 (Entorno / Control de versiones)
- **Estado:** Resuelta (con autorización expresa del usuario previo al inicio de Fase 1)
- **Descripción del problema:** Al inspeccionar el directorio raíz `EcoVision/`, únicamente existen `reglamento_ecovision.md` y `contexto_del_proyecto_ecovision.md`; no existe carpeta `.git` ni remoto de GitHub configurado.
- **Causa raíz:** El repositorio fue creado como carpeta local inicial con los documentos rectores antes de inicializar Git.
- **Solución aplicada:** Tras autorización expresa del usuario antes de iniciar la Fase 1, se creó `.gitignore` (Regla 13), se inicializó Git en la rama `main`, se realizaron commits atómicos bajo *Conventional Commits* para los documentos base y la documentación de Fase 0, y se creó/vinculó el repositorio privado en GitHub (`https://github.com/eduardoevz/EcoVision`) sincronizando la rama `main`.
- **Archivos afectados:** `.gitignore`, `Documentacion/03_Registro_de_Incidencias/REGISTRO_INCIDENCIAS.md`, `Documentacion/05_Informes_de_Fases/INFORME_FASE_00_PLANIFICACION_MAESTRA.md`.
- **Verificación:** Verificado mediante `git status`, `git log --oneline` y `gh repo view eduardoevz/EcoVision`.

---

### INC-002 — Regla `react-hooks/set-state-in-effect` en carga inicial de datos (Next.js 16 / React 19)
- **Fecha:** 2026-12-09
- **Fase:** Fase 01 (Cimientos y Base de Datos)
- **Severidad:** P2 (Frontend / Calidad Estática)
- **Estado:** Resuelta
- **Descripción del problema:** Al ejecutar `npm run lint` sobre `frontend/`, ESLint 10 con `eslint-config-next@16.5.1` reportó 2 errores `react-hooks/set-state-in-effect` por invocar funciones `reload()`/`loadHealth()` que ejecutaban `setLoading(true)` síncronamente dentro de `useEffect`.
- **Causa raíz:** React 19 desaconseja llamadas síncronas a `setState` en el cuerpo de `useEffect` para prevenir renders en cascada.
- **Solución aplicada:** Se mantuvo `loading` inicializado en `true` y se movió la suscripción asíncrona inicial dentro de `useEffect` con bandera de cancelación `active = true` en `cleanup`, reservando `reload()`/`loadHealth()` para acciones explícitas del usuario.
- **Archivos afectados:**
  - `frontend/src/hooks/useWasteRules.ts`
  - `frontend/src/app/page.tsx`
- **Verificación:** `npx tsc --noEmit`, `npm run lint` y `npm run build` ejecutados con salida `0` (0 errores, 0 warnings).

---

### INC-003 — Prerenderizado Next.js 16 con `useParams()` fuera de `<Suspense>` en `/claim/[token]`
- **Fecha:** 2026-12-09
- **Fase:** Fase 04 (Frontend Modo Kiosco y Vista QR)
- **Severidad:** P2 (Frontend / Build Producción)
- **Estado:** Resuelta
- **Descripción del problema:** Durante `npm run build` en Next.js 16.5.1 (con Cache Components habilitado por defecto), el prerenderizado de `/claim/[token]` falló con `CLIENT_HOOK_DYNAMIC` al invocar `useParams()` sin un límite `<Suspense>`.
- **Causa raíz:** Las rutas dinámicas que leen parámetros de URL en Client Components bajo Next.js 16 Cache Components requieren `<Suspense fallback={...}>` para permitir streaming parcial del shell estático.
- **Solución aplicada:** Se extrajo el componente `ClaimTokenContent` y se envolvió en `<Suspense>` dentro de `frontend/src/app/claim/[token]/page.tsx`.
- **Archivos afectados:**
  - `frontend/src/app/claim/[token]/page.tsx`
- **Verificación:** `npx tsc --noEmit`, `npm run lint` y `npm run build` completaron con código `0` (ruta `/claim/[token]` compilada en modo Partial Prerender) y prueba E2E en navegador exitosa.

---

### INC-004 — Rechazo `HTTP 431 Request Header Fields Too Large` en WebSocket `/ws/kiosk` y `/ws/dashboard` por cookies acumuladas en `localhost`
- **Fecha:** 2026-12-10
- **Fase:** Post-Fase 5 (Verificación en vivo con navegador de escritorio)
- **Severidad:** P1 (Alto — impedía recibir telemetría y dibujar recuadros/tarjetas en el Kiosco)
- **Estado:** Resuelta
- **Descripción del problema:** Al abrir `http://localhost:3000/kiosk` desde un navegador de desarrollo con cookies previas en `localhost`, el video MJPEG (`/api/vision/stream`) cargaba normalmente (`200 OK`), pero la cámara no dibujaba ningún recuadro ni mostraba las tarjetas laterales de residuos. En los logs de `uvicorn` aparecía en bucle `HTTP response sent (431 Request Header Fields Too Large)`.
- **Causa raíz:** Los navegadores envían automáticamente todas las cookies del dominio `localhost` (sin distinguir puerto) en el handshake `ws://localhost:8000/ws/kiosk`. `websockets 17.4` aplica un límite estricto por defecto `WEBSOCKETS_MAX_LINE_LENGTH = 8192` bytes por línea de cabecera, rechazando el handshake con `431`.
- **Solución aplicada (Triple capa de defensa):**
  1. Backend (`backend/app/main.py` y `scripts/dev/start_local.ps1`): se elevó `websockets.http11.MAX_LINE_LENGTH` a `65536` (`64 KiB`) y `MAX_NUM_HEADERS` a `256` tanto por variables de entorno como al importar `app.main`.
  2. Frontend (`frontend/src/lib/api.ts`): el WebSocket local por defecto se resolvió a `ws://127.0.0.1:8000` (origen separado de cookies de `localhost`) y las llamadas `fetch` fijaron `credentials: "omit"`.
  3. Fallback automático (`backend/app/api/routes/vision.py` + `frontend/src/hooks/useKioskSocket.ts`): se agregó el endpoint ligero `GET /api/vision/telemetry` y polling de respaldo (`220 ms`) automático si el WebSocket llegara a estar desconectado.
- **Archivos afectados:**
  - `backend/app/main.py`
  - `backend/app/api/routes/vision.py`
  - `scripts/dev/start_local.ps1`
  - `.env.example`
  - `frontend/src/lib/api.ts`
  - `frontend/src/hooks/useKioskSocket.ts`
- **Verificación:** Prueba unitaria de regresión con cabecera `Cookie` de `20 KB` en `backend/tests/test_precision_vision.py`, prueba WebSocket real en vivo con `Cookie` de `20 KB` (`HTTP 101`) y verificación E2E completa en navegador sobre `/kiosk` (`0` errores de consola, `0` respuestas `431`).
