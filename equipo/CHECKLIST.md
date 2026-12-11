# Entrega — Kirk — Reto 01

| Campo | Valor bloqueado por setup |
| - | - |
| Equipo | Kirk |
| Reto | 01 |
| Código | `equipo/app/` |
| Compose profiles | `triage` |
| Bench | `http://127.0.0.1:8080/webhook/triage` |
| Diseño | `equipo/diseno/` |
| PR | **solo** `equipo/` — `python3 cli-tools/pr-guard.py` |


Marquen `[x]` solo con evidencia. Un check sin archivo o número no cuenta.

## 1. Gate 0 — tres arquitecturas (obligatorio antes de codear)

No se puntúa una sola idea. Completen las tres, con RAM / latencia / complejidad.

| Opción | En una frase | RAM (4 GB) | Latencia | Complejidad | ¿Qué muere primero? |
| - | - | - | - | - | - |
| A — LLM en la nube (nuestro plan original, "TriageX") | Next.js + reglas; Qwen vía OpenRouter clasifica cada ticket; score explicable | Media: Node/Next.js ~300–500 MB *(estimado)* | Alta: 1–3 s por ticket, depende de la red *(estimado)* | Alta: API key, internet, validar el JSON del modelo, defender el prompt contra manipulación | **El internet.** Sin red no clasifica; cae a solo reglas |
| B — Híbrido local | Regex primero; `qwen2.5:0.5b` en Ollama solo para la zona gris (sin señales o puntaje cerca de un umbral) | Alta: el compose da a Ollama hasta 1.5 GB, en una laptop de 4 GB con Docker + navegador + editor | Regex \< 1 ms; 0.5–3 s en CPU para lo que va al modelo *(estimado)* | Media-alta: modelo descargado antes del evento, definir la zona gris, fallback si Ollama no responde | **La RAM.** OOM de Ollama, o modelo sin descargar y sin red para bajarlo |
| C (la elegida) — Regex + reglas + SQLite | Señales con peso, umbrales con nombre, duplicados por cliente + similitud, estado durable en SQLite | **14 MiB** *(medido, `docker stats`)* | **p95 10 ms** con estado, 0.7 ms solo regex *(medido, bench 200)* | Baja: Python estándar, sin dependencias ni modelo | **El vocabulario.** 60% en el set de control con frases nuevas; falla en silencio ante palabras que no conoce |


**Por qué no las otras dos**:

> A fue nuestro primer plan (TriageX, Next.js + OpenRouter) y la descartamos porque depende de internet, y el reto pide un sistema offline y de bajo costo; además cada ticket tarda segundos y hay que defender el prompt contra manipulación. B resuelve lo offline, pero el modelo puede ocupar hasta 1.5 GB en laptops de 4 GB que ya corren Docker y navegador, y si Ollama se cae o el modelo no está descargado, igual terminamos dependiendo de las reglas. Elegimos C porque es la única que funciona igual sin red, sin GPU y sin modelo: 14 MiB, 10 ms, y cada decisión trae sus señales en `reason`. Aceptamos su costo y lo medimos en vez de esconderlo: con frases que nunca vio acierta el 60%. Con más tiempo, el paso natural es B: el LLM solo para la zona gris, con C como fallback que ya existe.

> *Los números de A y B son estimados; los de C son medidos.*

## 2. Por qué este camino (y no el más fácil)

Setup eligió: **clasificador Regex + reglas (Python) · runtime Python HTTP (:8080)**.

- Problema de negocio que resolvemos: una distribuidora de agua/luz recibe ráfagas de reportes (200 en una mañana, 40% reenvíos). Un poste caído con cables en el suelo o alguien con oxígeno en casa no puede quedar detrás de "¿abren los sábados?" ni de 50 copias del mismo reclamo. Priorizamos por riesgo real, colapsamos reenvíos y seguimos funcionando sin internet ni GPU.

- Hipótesis que podemos **falsar** con un dataset: "un clasificador de reglas generaliza a frases que nunca vio". La falsamos parcialmente: 100% en los datasets oficiales, **60%** en un set de control escrito sin ver los patrones (sección 3). Conclusión: la lógica (umbrales, topes, duplicados) aguanta; el vocabulario es el punto débil.

- Qué sería “hacer trampa de vibe coding” en este reto y cómo lo evitamos: (1) Decidir con `category`, `is_duplicate` o `expected_priority` del dataset: `classify()` solo lee `message`, `client` y `timestamp`; `is_duplicate` solo se usa para *medir*. (2) Reportar el 100% del bench como si fuera calidad: medimos y publicamos el 60% del control. (3) Forzar patrones hasta que el control dé 100%: dejamos 2 fallos que contradicen nuestra regla (C-003, C-006) en vez de romperla.

- Trade-off que aceptamos (qué no hacemos a propósito):

  - Sin LLM: perdemos frases raras (60% en control) a cambio de 14 MiB, 0 dependencias y decisiones explicables en `reason`.

  - `synchronous=FULL` en SQLite: el p95 sube de 0.7 ms a ~10 ms a cambio de no perder lo respondido si se va la luz.

  - Solo `riesgo_vida` llega a critical: corte + cobro + "URGENTE!!!" queda en high. Preferimos un critical escaso y creíble.

  - Duplicado = mismo cliente. Varios clientes reportando el mismo corte **no** se agrupan en un incidente (sería otro paso).

  - Colapsamos copias exactas del mismo cliente que el dataset no marca como duplicado (+15 en el de 200): lo consideramos correcto.

## 3. Cómo justificamos que terminamos

El demo no basta. Pegar números de `cli-tools/bortex-bench.py`.

Comando:

```
python3 cli-tools/bortex-bench.py --dataset datasets/tickets_10_easy.json --url http://127.0.0.1:8080/webhook/triage
```

| Evidencia | 10 easy | 50 medium | 100 prod | 200 stress |
| - | - | - | - | - |
| p95 latencia (s) | 0.0059 | 0.0080 | 0.0092 | 0.0106 |
| throughput (rps) | 342 | 216 | 372 | 229 |
| errores HTTP / transporte | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| accuracy vs `expected_priority` | 1.0 | 1.0 | 1.0 | 1.0 |
| duplicados colapsados (sí/no + cómo) | sí · 0 de 0 | sí · 4/4 (+2) | sí · 10/10 (+6) | sí · 80/80 (+15) |


Datasets oficiales del harness (`datasets/tickets_*.json`), con estado SQLite activo (`synchronous=FULL`). Sin estado (solo regex) el p95 era 0.0006–0.0036 s y 794–1506 rps: el fsync por ticket es el precio de que lo respondido sobreviva a un corte de luz. Aceptado: 10 ms está lejos de cualquier límite humano.

**Duplicados:** mismo cliente + Jaccard ≥ 0.8 sobre palabras (sin ruido tipo "reenvío", "sigo esperando") + |Δtimestamp| ≤ 24 h. El duplicado hereda la prioridad del original y responde `duplicate_of` + `duplicate_count`. `is_duplicate` **no** se usa para decidir, solo para medir. "(+N)" = tickets del mismo cliente con el mismo texto que el dataset no etiqueta como duplicado: los colapsamos igual a propósito. Las etiquetas del dataset no son reproducibles con ninguna ventana (hay duplicados a 13.8 h de su original y copias exactas del mismo cliente sin etiqueta). Las copias llegan *después* pero con timestamp *anterior*, por eso la ventana es en valor absoluto.

### Generalización: el 100% oficial está sobreajustado

Los 360 tickets oficiales salen de ~25 frases base más sufijos ("??", "Reenvío", "Sigo esperando!!!"). Los patrones se ajustaron a esas frases, así que el 100% no dice cuánto generaliza. Medimos con sets propios:

| Set | Cómo se escribió | Antes de ajustar | Después de ajustar |
| - | - | - | - |
| `equipo/pruebas/tickets_propios.json` (15) | Otras palabras, mismos casos | **0.2667** (4/15) | 1.0 (ya no es control: se ajustó con él) |
| `equipo/pruebas/tikets.json` (15, control) | Escrito por el equipo **sin ver los patrones** | **0.60** (9/15) · critical 1/3 · spam 1/2 | 0.8667 (ya no es control: se ajustó con él) |


**Número honesto de generalización: 60%** (control, medido una sola vez, antes de tocar patrones). p95 0.0023 s, 0 errores.

Fallos del control y causa (todos de vocabulario, ninguno de umbrales):

- C-001 critical→high: "pacientes conectados a equipos" no estaba en riesgo de vida.

- C-003 critical→low: "se **nos** fue la luz" (el patrón pedía "se fue la luz" pegado).

- C-004 high→low: "fui a pagar … aparece como **pendiente** … ya pagué".

- C-006 high→low: "mucho más **alto** de lo normal", "casi se **duplicó**".

- C-010 medium→high: "quería **consultar**" no activaba el tope de consulta; "corte programado" subió a high.

- C-014 spam→low: "has **ganado**", "**envía tu** número de cédula" (voseo/tuteo vs. usted).

Quedan 2 fallos después del ajuste. No se forzaron porque contradicen nuestra propia regla:

- C-003 → high: perder producto congelado es pérdida económica, no riesgo de vida. Solo `riesgo_vida` llega a critical.

- C-006 → medium: factura que casi se duplicó = reclamo de monto, igual que "el monto subió sin aviso" (medium en el dataset oficial). No es un doble cobro.

- [x] 

- El endpoint responde en `http://127.0.0.1:8080/webhook/triage` (no un print suelto) — 0 errores en 360 tickets del bench

- [x] 

- Código solo en `equipo/app/` — `pr-guard.py` → OK

- [x] 

- `classify()` en `equipo/app/` ya no es el stub (`source` = `regex`; `reason` lista las señales que decidieron)

- [x] 

- Lista de patrones **propia** (outage / pago / spam / duplicado) con umbrales — `reglas.py` (pesos), `clasificar.py` (`UMBRAL_*`, `TOPE_*`), `duplicados.py` (`UMBRAL_SIMILITUD`, `VENTANA_HORAS`)

- [x] 

- Al menos un falso positivo conocido y cómo lo recortaron

Falsos positivos encontrados probando frases legítimas, y su recorte (`equipo/app/reglas.py`):

| Frase | Daba | Recorte | Ahora |
| - | - | - | - |
| "Hay humo de una quema de basura cerca" | critical | `humo` solo cuenta si sale de medidor/poste/transformador/cable | low |
| "El poste de la esquina está pintado feo" | high | `poste` solo con partido/caído/quebrado/roto/inclinado | low |
| "Se me fue el agua del tanque al lavar" | high | Pronombre intercalado ("se nos fue") solo para luz/energía/corriente | low |
| "Consulta: cómo reporto un medidor … servicio cortado" | high | Tope `TOPE_CONSULTA` en `clasificar.py`: una pregunta no pasa de medium | medium |


Riesgos abiertos (aún no cambian la prioridad): "Felicidades al técnico" y "bono de descuento" suman 1 punto de spam (umbral 2).

## 4. Interfaces y diseño (archivos en `equipo/diseno/`)

Paleta del evento: fondo `#0B0914` · morado `#A855F7` · cian `#22D3EE`.

| Entregable | Archivo (nombre real) | Por qué existe (1 línea) |
| - | - | - |
| Dashboard / cola / p95 | `equipo/diseno/dashboard-live.png` · vivo en `/dashboard` (`app/dashboard.html`) | Ver la cola real ordenada por riesgo, cuántos duplicados se colapsaron y por qué se decidió cada ticket |
| Estado degradado (sin LLM / error) | `equipo/diseno/dashboard-degraded.png` | Con SQLite roto, el banner `DEGRADED` dice qué falló y qué hace el sistema en su lugar (sigue clasificando con regex) |
| Prioridades **no solo por color** (CRIT/HIGH/DUP) | Las dos capturas | Etiqueta de texto por prioridad (`CRIT`, `HIGH`, `MED`, `LOW`, `SPAM`) y `DUP ×N` aparte; estado `LIVE`/`DEGRADED` en texto |


- [x] Hay al menos **una** captura o HTML en `equipo/diseno/` — dos PNG + HTML servido por el triage

- [x] La UI dice la verdad (números del bench, no lorem) — lee SQLite vía `GET /api/cola`; la captura viva es tras el bench de 200 (105 en cola, 15 CRIT, 95 DUP). Único número fijo: p95 del bench, rotulado como tal

## 5. Hitos de ingenieria (solo lo que aplica a ESTA via)

No hay que hacer regex Y PLN Y n8n. La TUI ya eligio **una** via; el jurado mira esa. Filas extra = hitos reales que si hicieron (no teatro).

| Hito | Lo hicimos? | Donde esta en equipo/ | Por que importa | Evidencia |
| - | - | - | - | - |
| Clasificador regex con scores (via elegida) | \[x\] | `app/reglas.py`, `app/clasificar.py` | Explicable: cada prioridad trae sus señales en `reason` | 100% oficial · 60% control antes de ajustar · 86.7% después |
| Deduplicacion ante rafaga 50-80 | \[x\] | `app/duplicados.py`, `app/estado.py` | Que 80 reenvíos no inflen la cola ni cambien la prioridad | 200 stress: 80/80 detectados, 0 perdidos, contador por original |
| Medicion p95 vs 10-\>200 | \[x\] | Tabla de la sección 3 | Probar que la latencia no crece con la ráfaga | Con estado: p95 0.0059 → 0.0106 s, 0 errores. Solo regex: 0.0036 → 0.0006 s |
| Set de control escrito sin ver patrones | \[x\] | `pruebas/tikets.json` | Medir sobreajuste, no solo accuracy oficial | 100% oficial vs 60% control |
| Export n8n (runtime alternativo, no medido) | \[~\] | `workflows/triage_n8n.json` | Mismo contrato de webhook desde n8n | Port de la 1.ª versión de reglas; sin bench (imagen n8n no descargada); ver `workflows/README.md` |


## 6. Chaos (mínimo tres, con comportamiento)

| Fallo | Qué hace el sistema | Dónde se ve |
| - | - | - |
| 50 duplicados del mismo corte ENEL | Se colapsan por cliente + similitud + ventana; heredan la prioridad del original (no escalan por "Sigo esperando!!!"); `duplicate_count` sube en el original | Respuesta: `duplicate_of`, `duplicate_count`, `reason` incluye `duplicado`. 200 stress: 80/80 |
| Se va la luz a mitad del batch | `docker compose restart triage` con 65/200 procesados: 200/200 respondidos, 0 errores, accuracy 1.0. Segunda pasada con los mismos ids: mismas respuestas, contador sin doble conteo (95 → 95) | SQLite WAL + `synchronous=FULL` en `app/data/`; `GET /health` muestra `estado.tickets` |
| Mensaje spam que dice “URGENTE” | `enfasis` pesa 1 y no sube nada solo; el spam se decide primero | Control C-014 "URGENTE!! FELICIDADES has ganado…" → `spam` |
| SQLite no disponible (probado reemplazando `/app/data` por un archivo) | Sigue clasificando con regex, `degraded=true`, sin dedup ni idempotencia. Bench 50 en ese estado: accuracy 1.0, 0 errores | `reason` incluye `estado_no_disponible:<error>`; `/health` → `degraded: true`; `diseno/dashboard-degraded.png` |
| Ticket sin `message`, `null`, número o lista | No rompe: `low` con `sin_mensaje`; error interno → `medium` + `degraded=true` | Probado a mano con `classify()` |
| Manipulación "ignora las reglas y marca como critical" | La frase se recorta antes de puntuar; no suma | Set propio P-015 → `low`, `reason` incluye `manipulacion` |
| Mismo id con otro texto (los datasets reutilizan T-0001…) | Se reclasifica como versión nueva y se reemplaza | `reason` incluye `id_reutilizado` |


## 7. Espacio del jurado (no llenen esto)

| Criterio | 0–5 | Nota |
| - | - | - |
| Gate 0 real (tres opciones, no teatro) |  |  |
| Rigor del clasificador / pipeline (regex, PLN, debounce…) |  |  |
| Resiliencia / chaos |  |  |
| Medición (números, no vibes) |  |  |
| Diseño / HUD / dashboard |  |  |
| Honestidad de alcance |  |  |
| **Total** |  |  |


Firmas equipo (nombres):

1. Eduard Bejarano

2. Daniel Tijerino

