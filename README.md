<p align="center">
  <img src="docs/branding/reto1.png" alt="Hackday BorTex 2026 — Noxxity × Boreal Labs, UAM" width="100%" />
</p>

# Kit de equipo — Hackday BorTex 2026

Este repositorio es el **banco de trabajo del día**: Docker ya recortado para laptops de 4 GB, datasets, y tres comandos para medir. No es un tutorial de vibe coding.

**Viernes 11 de diciembre · 9:00 am – 4:00 pm**  
Auditorio Central Rubén Darío · UAM, Nicaragua  
Organizan **Noxxity** y **Boreal Labs** · [borealabs.org/registro](https://borealabs.org/registro)

> **Entrega = un pull request.** No se sube otro repo. El diff válido es **solo `equipo/`**.  
> Las normas del agente (`.opencode/`, `AGENTS.md`, `cli-tools/`, `setup.py`) se confirman iguales con `python3 cli-tools/pr-guard.py`.

## Arranque (3 pasos)

1. `python3 setup.py` — **TUI del evento** (colores BorTex). Eligen reto, clasificador (regex / PLN / híbrido), runtime, skills. Genera el checklist **de ese** stack.
2. `docker compose up -d` — profiles según `.env` (no levanta Ollama si eligieron regex puro).
3. Verifican: Python triage → [http://127.0.0.1:8080/health](http://127.0.0.1:8080/health) · n8n (si lo eligieron) → [http://localhost:5678](http://localhost:5678) · Reto 02 → `python3 cli-tools/cam-check.py`

Sin pip. Stdlib + Docker. Terminal real (no un panel que no sea TTY).

## Agenda del día

Los equipos arrancan a las **9:45**. La **entrega es a las 14:00**. En el medio hay charlas: no son tiempo extra de código, son parte del programa.

| Hora | Bloque |
|------|--------|
| 9:00 – 9:30 | Registro y acreditación |
| 9:30 – 9:45 | Bienvenida y presentación de los retos |
| **9:45** | **Arrancan los equipos** |
| 10:00 – 10:30 | Marca visual: tipografía, color y composición |
| 10:40 – 11:10 | Taller práctico: n8n y visión artificial |
| 11:20 – 11:50 | Diseño e IA: prompts para crear artes |
| 12:00 – 12:40 | Almuerzo o refrigerio |
| 12:40 – 14:00 | Desarrollo, stands y dinámicas |
| **14:00** | **Entrega de soluciones** |
| 14:15 – 14:45 | Pitches de los equipos |
| 14:45 – 15:15 | Robótica educativa |
| 15:30 | Ganadores y premiación |
| 15:45 – 16:00 | Foto grupal y cierre |

<p align="center">
  <img src="docs/branding/agenda-oficial.png" alt="Agenda oficial Hackday BorTex 2026" width="520" />
</p>

Paleta del evento (UI, HUD, slides): fondo `#0B0914`, acento `#A855F7`, vivo `#22D3EE`. HUD de partida: `equipo/app/static/hud.html` (lo copia el setup en Reto 02).

## Dónde se trabaja (leer esto antes de crear carpetas)

| Reto | Lo que corre | Escribir aquí | No sirve |
|------|----------------|-------------|----------|
| **01** · Triage | Python `:8080` y/o n8n `:5678` | **`equipo/app/`** y, si n8n, `equipo/workflows/` | tocar `.opencode/` o `cli-tools/` |
| **02** · Visión | Contenedor `vision` | **`equipo/app/`** (`main.py`) | otro repo, `src/` en la raíz |

Detalle de volúmenes, MQTT y límites de RAM: [`infrastructure/README.md`](infrastructure/README.md).

```text
HackDay/
├── setup.py              ← TUI (congela el stack en el checklist)
├── equipo/               ← ÚNICO contenido del PR
│   ├── CHECKLIST.md
│   ├── diseno/
│   ├── app/              ← bind-mount Docker
│   └── workflows/        ← n8n optativo
├── cli-tools/pr-guard.py ← rechaza PRs que toquen normas
├── .opencode/            ← agente (intocable)
└── infrastructure/       ← compose + stubs (intocable)
```

## Reto 01 — triage sin internet (n8n no es el reto)

El desafío es el **clasificador**, elegido en la TUI:

| Vía | Qué pide el jurado |
|-----|-------------------|
| **Regex + reglas** | Patrones propios, umbrales, falsos positivos conscientes |
| **PLN clásico** | Tokens / n-gramas / lexicon (ENEL, ENACAL, SINPE). Sin transformer de 1 GB |
| **Híbrido** | Filtros primero; `qwen2.5:0.5b` solo en la zona gris |
| **LLM-first** | Permitido solo con un “por qué” escrito; en 4 GB suele ser un fail |

Runtime aparte: Python en `equipo/app` (`:8080`) y/o n8n (`:5678`). Un grafo n8n sin regex/PLN no está completo.

```bash
python3 cli-tools/bortex-bench.py \
  --dataset datasets/tickets_10_easy.json \
  --url http://127.0.0.1:8080/webhook/triage
```

Suban 10 → 50 → 100 → **200 stress**. Esos números van a `equipo/CHECKLIST.md`: así se justifica que terminaron.

Ollama solo si eligieron híbrido/LLM **y** aún hay red:

```bash
docker exec ollama ollama pull qwen2.5:0.5b
```

## Reto 02 — cámara, CPU, microcontrolador

1. Código **solo** en `equipo/app/` (el contenedor monta esa carpeta en `/app`).
2. `python3 cli-tools/cam-check.py` — índices de cámara y puertos USB/COM.
3. Debounce temporal (N frames) **antes** de pulsar el MCU.
4. MQTT (`docker compose --profile mqtt up -d`) es **optativo**. Suma RAM. Por defecto: serie directo desde el host.

Plantilla visual: `equipo/app/static/hud.html`.

## Datasets (Reto 01)

Cada ítem: `id`, `timestamp`, `client`, `message`, `expected_priority`, `category`, `is_duplicate`.  
Contexto: cortes ENEL/ENACAL, cobros, spam, urgencias reales en Nicaragua.

| Archivo | n | Para qué |
|---------|---|----------|
| `datasets/tickets_10_easy.json` | 10 | ¿El webhook respira? |
| `datasets/tickets_50_medium.json` | 50 | Mezcla + 4 duplicados |
| `datasets/tickets_100_prod.json` | 100 | Ritmo de demo |
| `datasets/tickets_200_stress.json` | 200 | Tormenta de duplicados |

## Restricciones que puntúan

- Muchas laptops: **4 GB RAM, sin GPU**, Docker ya limitado en los compose.
- **Sin internet garantizado** — no cuentes con `pip install` ni bajar un modelo a las 13:50.
- Jueces: criterio, resiliencia, arquitectura. Un JSON gigante de n8n pegado sin diseño **no suma**.

Antes de codear: **tres arquitecturas** (RAM, latencia, complejidad) y qué pasa si llegan 50 duplicados, se va la luz, o se desconecta la cámara. Las reglas largas para agentes están en [`AGENTS.md`](AGENTS.md).

## Entrega = pull request (14:00)

No se publica un repo propio. Se abre **un PR** a este harness con la plantilla de `.github/PULL_REQUEST_TEMPLATE.md`.

```bash
python3 cli-tools/pr-guard.py
```

Tiene que salir `OK`. Si el diff toca `.opencode/` o `AGENTS.md`, el PR no entra a jurado: las normas del agente tienen que ser **las mismas** para todos.

`setup.py` escribe `equipo/CHECKLIST.md` según el stack. Ahí van Gate 0, porqués, números, `equipo/diseno/`, hitos y las cajas 0–5. El jurado abre esa carpeta primero.
