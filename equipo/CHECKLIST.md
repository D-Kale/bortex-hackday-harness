# Entrega — Lo hice con IA — Reto 01

> Generado por `setup.py` para **este** stack. El jurado empieza **aquí**, no en el chat del agente.
> Entrega: **viernes 11 de diciembre, 14:00** · Pitches 14:15 · UAM.

| Campo | Valor bloqueado por setup |
|-------|---------------------------|
| Equipo | Lo hice con IA |
| Reto | 01 |
| Código | `equipo/app/ y equipo/workflows/` |
| Compose profiles | `triage, n8n, ollama` |
| Bench | `http://127.0.0.1:8080/webhook/triage` |
| Diseño | `equipo/diseno/` |
| PR | **solo** `equipo/` — `python3 cli-tools/pr-guard.py` |

Marquen `[x]` solo con evidencia. Un check sin archivo o número no cuenta.

## 1. Gate 0 — tres arquitecturas (obligatorio antes de codear)

No se puntúa una sola idea. Completen las tres, con RAM / latencia / complejidad.

| Opción | En una frase | RAM (4 GB) | Latencia | Complejidad | ¿Qué muere primero? |
|--------|----------------|------------|----------|-------------|---------------------|
| A | Revisión a mano: una persona lee cada correo y decide | 0 | Minutos a horas por caso | Baja | La persona: con más de 100 solicitudes al día un crítico queda detrás de una consulta |
| B | IA en la nube: n8n manda cada solicitud a una API externa | Baja (solo n8n) | 1–3 s + red | Baja | El internet: si cae la red la clasificación se detiene; además cobra por solicitud |
| C (la elegida) | Kevin: n8n + Ollama con `kevin-qwen` (qwen3.5 2B Q4) + PostgreSQL, todo en local con Docker | Modelo < 4 GB en una laptop común (ver honestidad abajo) | No medido en el endpoint del bench | Media | La RAM del modelo |

**Por qué no las otras dos** (5–8 líneas, no un slogan):

> A no escala: con más de 100 solicitudes al día los críticos esperan en la misma fila que las consultas.
> B depende de internet y cobra por cada solicitud; cuando cae la red la fila vuelve a ser manual.
> C corre completo en la red local: si se cae internet nada cambia.
> Elegimos solo LLM (sin regex ni PLN) porque `kevin-qwen` clasificó bien 63 de 67 tickets del dataset de estrés y detectó 9/9 críticos sin falsos críticos.
> Si el modelo no responde, el caso entra igual y queda en «Revisar a mano»; no se pierde.

## 2. Por qué este camino (y no el más fácil)

Setup eligió: **clasificador Hibrido (filtros + LLM 0.5B) · runtime Python + n8n**.

> Nota: `setup.py` dejó "Híbrido"; el equipo eligió **solo LLM** (n8n + Ollama, sin filtros regex ni PLN).

- Problema de negocio que resolvemos: más de 100 solicitudes al día y los críticos esperan en la misma fila que las demás. Kevin lee cada solicitud, le pone prioridad, categoría y motivo, y la asigna al empleado de esa especialidad con menos casos abiertos.
- Hipótesis que podemos **falsar** con un dataset o una cámara: un modelo local de 2B clasifica la prioridad con ≥ 90 % de acierto sin dejar escapar críticos. Resultado: 63/67 = 94 % y 9/9 críticos (`equipo/bench/kevin-67-pruebas.md`).
- Qué sería “hacer trampa de vibe coding” en este reto y cómo lo evitamos: pegar números sin correr el dataset. El log por ticket (esperado, LLM, final, motivo) está en `equipo/bench/kevin-67-pruebas.md`.
- Trade-off que aceptamos (qué no hacemos a propósito): no hay filtros deterministas antes del modelo; toda la clasificación depende de `kevin-qwen`. Si el modelo falla el caso cae a `normal` y se marca para revisar a mano.

## 3. Cómo justificamos que terminamos

El demo no basta. Pegar números de `cli-tools/bortex-bench.py`.

Comando:

```bash
python3 cli-tools/bortex-bench.py --dataset datasets/tickets_10_easy.json --url http://127.0.0.1:8080/webhook/triage
```

| Evidencia | 10 easy | 50 medium | 100 prod | 200 stress |
|-----------|---------|-----------|----------|------------|
| p95 latencia (s) | pendiente | pendiente | pendiente | pendiente |
| throughput (rps) | pendiente | pendiente | pendiente | pendiente |
| errores HTTP / transporte | pendiente | pendiente | pendiente | 0 de 67 (muestra, ver abajo) |
| accuracy vs `expected_priority` | pendiente | pendiente | pendiente | 63/67 = 94 % (muestra, ver abajo) |
| duplicados colapsados (sí/no + cómo) | — | pendiente | pendiente | En el endpoint: sí, por texto exacto del mensaje (`app/main.py`). En la muestra de 67: no aplica, entró por el formulario |

**Muestra de 67** (`equipo/bench/kevin-67-pruebas.md`): 1 de cada 3 tickets de `tickets_200_stress.json`, enviados al formulario n8n (`/form/kevin`), no a `:8080/webhook/triage`. Mapeo: critical→critico, high→alto, medium→normal, low/spam→bajo. Kevin no tiene nivel `spam`, así que en el bench oficial los `spam` cuentan como fallo.

- [ ] El endpoint responde en `http://127.0.0.1:8080/webhook/triage` (no un print suelto)
- [x] Código solo en `equipo/` (`app/`, `workflows/`, `docker-compose.kevin.yml`)

- [x] `classify()` en `equipo/app/` ya no es el stub (`source` distinto de `stub`)

- [x] Export n8n en `equipo/workflows/` y `python3 cli-tools/n8n-lint.py …`
- [x] Hay Error Trigger o `errorWorkflow` (el linter no se ignora)

- [ ] `qwen2.5:0.5b` pre-pulleado **o** degradación documentada si Ollama no está
- [x] Timeout al modelo + fallback determinista (12 s en `app/main.py` → `medium` + `degraded: true`; en n8n el caso queda `sin_ia` / revisar)

## 4. Interfaces y diseño (archivos en `equipo/diseno/`)

Paleta del evento: fondo `#0B0914` · morado `#A855F7` · cian `#22D3EE`.

| Entregable | Archivo (nombre real) | Por qué existe (1 línea) |
|------------|------------------------|---------------------------|
| Dashboard / cola / p95 | `equipo/diseno/dashboard.png` (código en `app/web/`) | Críticos pendientes, carga por empleado y mensajes de un vistazo |
| Estado degradado (sin LLM / error) | `equipo/diseno/dashboard.png` (tarjeta «Para revisar a mano») | Los casos que el modelo no pudo clasificar no se pierden |
| Prioridades **no solo por color** (CRIT/HIGH/DUP) | `equipo/diseno/dashboard.png` | Cada prioridad lleva su texto («crítico», «alto»…) además del color |
| Presentación | `equipo/diseno/kevin-triage-ops.pdf` | Pitch |

- [x] Hay al menos **una** captura o HTML en `equipo/diseno/`
- [ ] La UI dice la verdad (números del bench, no lorem)

## 5. Hitos de ingenieria (solo lo que aplica a ESTA via)

No hay que hacer regex Y PLN Y n8n. La TUI ya eligio **una** via; el jurado mira esa.
Filas extra = hitos reales que si hicieron (no teatro).

| Hito | Lo hicimos? | Donde esta en equipo/ | Por que importa | Evidencia |
|------|-------------|----------------------|-----------------|-----------|
| Filtros + umbral de ambiguedad + LLM gris (via elegida) | No | — | Elegimos solo LLM | 94 % en la muestra de 67 |
| Contrato n8n <-> Python (quien clasifica de verdad) | [x] | `app/main.py`, `workflows/kevin.json` | Python solo reenvía, deduplica y degrada; n8n + `kevin-qwen` clasifican | `app/test_main.py` |
| Deduplicacion ante rafaga 50-80 | [x] | `app/main.py` | Los repetidos esperan la primera respuesta en vez de llamar otra vez al modelo | `app/test_main.py` (sin bench) |
| Medicion p95 vs 10->200 | [ ] | | | pendiente |
| Asignación automática al empleado | [x] | `app/db/init.sql` (`asignar_caso`) | Va al de esa especialidad con menos casos abiertos | Columna «Empleado» de `bench/kevin-67-pruebas.md` |
| Correcciones humanas como ejemplos | [x] | `workflows/kevin.json` («Correcciones recientes») | Las últimas 5 correcciones entran al prompt | Dashboard → corregir caso |

## 6. Chaos (mínimo tres, con comportamiento)

| Fallo | Qué hace el sistema | Dónde se ve |
|-------|---------------------|-------------|
| 50 duplicados del mismo corte ENEL | El primero va al modelo; los demás devuelven la misma prioridad con `duplicate: true` y no crean caso | Respuesta del endpoint (`duplicate_of`) |
| Se va la luz a mitad del batch | Postgres y n8n guardan en volúmenes; los casos ya insertados quedan. Lo que estaba en vuelo responde degradado | Dashboard |
| Mensaje spam que dice “URGENTE” | El modelo lee el texto completo, no palabras clave: el spam de la muestra salió `bajo` | Filas #4, #9, #10 de `bench/kevin-67-pruebas.md` |
| Se cae internet | Nada cambia: modelo, flujo y base de datos corren en la red local | — |
| El modelo no responde | Timeout de 12 s → `medium` + `degraded: true`; en n8n el caso queda en «Revisar a mano» | Dashboard → «Para revisar a mano» |

## 7. Espacio del jurado (no llenen esto)

| Criterio | 0–5 | Nota |
|----------|-----|------|
| Gate 0 real (tres opciones, no teatro) | | |
| Rigor del clasificador / pipeline (regex, PLN, debounce…) | | |
| Resiliencia / chaos | | |
| Medición (números, no vibes) | | |
| Diseño / HUD / dashboard | | |
| Honestidad de alcance | | |
| **Total** | | |

Firmas equipo (nombres):

1.
2.
3.
4.

## Honestidad de alcance

- El `docker-compose.kevin.yml` sube n8n a 3.5.6 y Ollama a 0.40.21: los workflows y qwen3.5 no corren en las versiones fijadas por el harness.
- Ollama queda con 3 GB; con n8n, Postgres y el tablero el stack completo pasa de 4 GB.
- `app/db/init.sql` trae T-0001…T-0010 como correcciones humanas y esos son los mismos tickets de `tickets_10_easy.json`: el resultado de easy va a salir inflado.
- Kevin no tiene nivel `spam`; los manda a `bajo`.
