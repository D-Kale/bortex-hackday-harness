#!/usr/bin/env python3
"""BorTex Hackday 2026 — branded TUI installer (Python stdlib only)."""

from __future__ import annotations

import curses
import json
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIBRARY = ROOT / ".opencode" / "skills-library"
SKILLS_DST = ROOT / ".opencode" / "skills"
INFRA = ROOT / "infrastructure"
EQUIPO = ROOT / "equipo"
STUBS = INFRA / "stubs"
CORE_GROUP = "core"

# Event palette approximated on 16-color terminals
# Magenta ~ #A855F7, Cyan ~ #22D3EE, Black ~ #0B0914

RETO_COMPOSE = {
    "1": INFRA / "docker-compose.reto1.yml",
    "2": INFRA / "docker-compose.reto2.yml",
}

MCP_CONFIG = {
    "mcpServers": {
        "bortex-bench": {
            "command": "python3",
            "args": [str(ROOT / "cli-tools" / "bortex-bench.py")],
        },
        "bortex-n8n-lint": {
            "command": "python3",
            "args": [str(ROOT / "cli-tools" / "n8n-lint.py")],
        },
        "bortex-cam-check": {
            "command": "python3",
            "args": [str(ROOT / "cli-tools" / "cam-check.py")],
        },
    },
    "_comment": "Optional MCP mapping to local CLIs. Terminal CLIs are enough to score.",
}

CLASSIFIERS = [
    ("regex", "Regex + reglas (Python)", "Opcion rigurosa. Umbrales que se pueden defender."),
    ("pln", "PLN clasico (Python)", "Tokens, n-gramas, lexicon. Sin GPU ni pip de ultimo minuto."),
    ("n8n", "Solo n8n", "Valido. Nodos IF/Code/Switch. No es obligatorio un motor Python."),
    ("hibrido", "Hibrido (filtros + LLM 0.5B)", "El modelo solo ve lo ambiguo. Hay que justificar el umbral."),
    ("llm", "LLM-first (desaconsejado)", "Todo por el modelo. En 4 GB suele morir. Requiere por que."),
]

RUNTIMES = [
    ("python", "Python HTTP (:8080)", "Codigo en equipo/app, medible con bortex-bench."),
    ("n8n", "n8n (:5678)", "Orquestacion. Puede ser TODA la solucion, o un frente."),
    ("ambos", "Python + n8n", "n8n llama a Python (o al reves). Mas piezas, mas fallos."),
]

VISION_STACKS = [
    ("onnx", "ONNX en CPU + debounce N frames", "Confirmar clase antes de actuar."),
    ("opencv", "OpenCV clásico / heurística", "Menos RAM, más frágil a la luz."),
]


@dataclass
class Choices:
    team: str = "Equipo sin nombre"
    reto: str = "1"
    classifier: str = "regex"
    runtime: str = "python"
    vision: str = "onnx"
    mqtt: bool = False
    use_cli: bool = True
    use_mcp: bool = False
    skill_groups: list[str] = field(default_factory=list)


def profiles_for(c: Choices) -> list[str]:
    if c.reto == "2":
        return ["mqtt"] if c.mqtt else []
    out: list[str] = []
    if c.runtime in {"python", "ambos"}:
        out.append("triage")
    if c.runtime in {"n8n", "ambos"}:
        out.append("n8n")
    if c.classifier in {"hibrido", "llm"}:
        out.append("ollama")
    # classifier "n8n" already set runtime n8n — no extra profile here
    return out


def bench_url(c: Choices) -> str:
    if c.reto == "2":
        return "n/a"
    if c.runtime == "n8n":
        return "http://127.0.0.1:5678/webhook/triage"
    return "http://127.0.0.1:8080/webhook/triage"


def workdir_for(c: Choices) -> str:
    if c.reto == "2":
        return "equipo/app/"
    if c.runtime == "n8n":
        return "equipo/workflows/ + editor n8n"
    if c.runtime == "ambos":
        return "equipo/app/ y equipo/workflows/"
    return "equipo/app/"


# ---------------------------------------------------------------------------
# Curses TUI
# ---------------------------------------------------------------------------

def _ascii(text: str) -> str:
    table = str.maketrans(
        {
            "á": "a",
            "é": "e",
            "í": "i",
            "ó": "o",
            "ú": "u",
            "ñ": "n",
            "Á": "A",
            "É": "E",
            "Í": "I",
            "Ó": "O",
            "Ú": "U",
            "Ñ": "N",
            "ü": "u",
            "¿": "?",
            "¡": "!",
            "—": "-",
            "–": "-",
            "·": "-",
            "▸": ">",
            "▌": "_",
            "█": "#",
            "─": "-",
            "↑": "^",
            "↓": "v",
        }
    )
    raw = text.translate(table)
    return "".join(ch if (ch == " " or 32 <= ord(ch) <= 126) else "?" for ch in raw)


class Tui:
    def __init__(self, stdscr: curses.window) -> None:
        self.s = stdscr
        self.s.keypad(True)
        curses.curs_set(0)
        curses.noecho()
        curses.cbreak()
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
            except curses.error:
                pass
            curses.init_pair(1, curses.COLOR_MAGENTA, curses.COLOR_BLACK)
            curses.init_pair(2, curses.COLOR_CYAN, curses.COLOR_BLACK)
            curses.init_pair(3, curses.COLOR_WHITE, curses.COLOR_BLACK)
            curses.init_pair(4, curses.COLOR_BLACK, curses.COLOR_MAGENTA)
            curses.init_pair(5, curses.COLOR_YELLOW, curses.COLOR_BLACK)
            self.MAG = curses.color_pair(1) | curses.A_BOLD
            self.CYA = curses.color_pair(2) | curses.A_BOLD
            self.DIM = curses.color_pair(3)
            self.HL = curses.color_pair(4) | curses.A_BOLD
            self.YEL = curses.color_pair(5) | curses.A_BOLD
            self.WHT = curses.color_pair(3) | curses.A_BOLD
        else:
            self.MAG = curses.A_BOLD
            self.CYA = curses.A_NORMAL
            self.DIM = curses.A_DIM
            self.HL = curses.A_REVERSE | curses.A_BOLD
            self.YEL = curses.A_BOLD
            self.WHT = curses.A_BOLD
        try:
            self.s.bkgd(" ", self.WHT)
        except curses.error:
            pass

    def add(self, y: int, x: int, text: str, attr: int) -> None:
        h, w = self.s.getmaxyx()
        if h < 3 or w < 20:
            return
        if y < 0 or y >= h or x < 0 or x >= w - 1:
            return
        room = w - x - 1
        s = _ascii(text)[:room]
        try:
            self.s.addstr(y, x, s, attr)
        except curses.error:
            try:
                self.s.insstr(y, x, s[: max(0, room - 1)], attr)
            except curses.error:
                pass

    def _paint_chrome(self, subtitle: str) -> None:
        self.s.erase()
        h, w = self.s.getmaxyx()
        bar = "#" * max(0, min(w - 2, 80))
        self.add(0, 0, bar, self.MAG)
        self.add(1, 0, " HACKDAY BORTEX 2026", self.HL)
        self.add(2, 0, " Noxxity x Boreal Labs | UAM | 11 dic | 9:45-14:00", self.CYA)
        self.add(3, 0, " " + subtitle, self.YEL)
        self.add(4, 0, "-" * max(0, min(w - 2, 80)), self.MAG)
        self.add(h - 1, 0, " flechas / j k  |  Enter  |  q atras  |  1-9 atajo", self.HL)

    def menu(self, subtitle: str, options: list[tuple[str, str, str]], start: int = 0) -> int | None:
        idx = max(0, min(start, len(options) - 1))
        while True:
            self._paint_chrome(subtitle)
            h, w = self.s.getmaxyx()
            y = 6
            for i, (key, label, hint) in enumerate(options):
                selected = i == idx
                marker = ">" if selected else " "
                line = f" {marker} [{i + 1}] {label}    "
                attr = self.HL if selected else self.WHT
                if y >= h - 3:
                    break
                self.add(y, 0, line, attr)
                if y + 1 < h - 3:
                    self.add(y + 1, 0, f"      {hint}", self.CYA if selected else self.DIM)
                y += 3
            self.s.refresh()
            ch = self.s.getch()
            if ch == curses.KEY_RESIZE:
                continue
            if ch in (curses.KEY_UP, ord("k")):
                idx = (idx - 1) % len(options)
            elif ch in (curses.KEY_DOWN, ord("j")):
                idx = (idx + 1) % len(options)
            elif ch in (curses.KEY_ENTER, 10, 13):
                return idx
            elif ch in (27, ord("q")):
                return None
            elif ord("1") <= ch <= ord("9"):
                n = ch - ord("1")
                if n < len(options):
                    return n

    def confirm(self, subtitle: str, lines: list[str]) -> bool:
        while True:
            self._paint_chrome(subtitle)
            h, _w = self.s.getmaxyx()
            y = 6
            for line in lines:
                if y >= h - 6:
                    break
                self.add(y, 2, line, self.WHT)
                y += 1
            self.add(min(h - 4, y + 2), 2, "[Enter] aplicar kit y generar checklist", self.HL)
            self.add(min(h - 3, y + 3), 2, "[q] cancelar", self.DIM)
            self.s.refresh()
            ch = self.s.getch()
            if ch == curses.KEY_RESIZE:
                continue
            if ch in (curses.KEY_ENTER, 10, 13):
                return True
            if ch in (27, ord("q")):
                return False

    def text(self, subtitle: str, prompt: str, default: str) -> str | None:
        curses.curs_set(1)
        buf = default
        try:
            while True:
                self._paint_chrome(subtitle)
                h, w = self.s.getmaxyx()
                box = min(52, max(20, w - 6))
                inner = (buf + "_")[: box - 4]
                self.add(6, 2, prompt, self.WHT)
                self.add(8, 2, "+" + "-" * (box - 2) + "+", self.MAG)
                self.add(9, 2, "| " + inner.ljust(box - 4) + " |", self.CYA)
                self.add(10, 2, "+" + "-" * (box - 2) + "+", self.MAG)
                self.add(12, 2, "Enter confirma | Esc cancela | Backspace borra", self.DIM)
                self.s.refresh()
                try:
                    ch = self.s.get_wch()
                except curses.error:
                    ch = self.s.getch()
                if ch in (10, 13, "\n", "\r") or ch == curses.KEY_ENTER:
                    return buf.strip() or default
                if ch in (27, "\x1b"):
                    return None
                if ch in ("\x7f", "\b", curses.KEY_BACKSPACE, 127, 8):
                    buf = buf[:-1]
                    continue
                if isinstance(ch, str) and ch.isprintable() and len(buf) < 48:
                    buf += ch
        finally:
            curses.curs_set(0)

    def flash_done(self, lines: list[str]) -> None:
        self._paint_chrome("kit listo - el checklist ya es de ustedes")
        h, _w = self.s.getmaxyx()
        y = 6
        for line in lines:
            if y >= h - 3:
                break
            self.add(y, 2, line, self.CYA)
            y += 1
        self.add(h - 2, 2, "una tecla para salir", self.YEL)
        self.s.refresh()
        self.s.getch()


def run_tui(stdscr: curses.window) -> Choices | None:
    ui = Tui(stdscr)
    c = Choices()

    team = ui.text("paso 1 / 7  ·  nombre del equipo", "¿Cómo los anuncia el jurado a las 14:15?", c.team)
    if team is None:
        return None
    c.team = team

    r = ui.menu(
        "paso 2 / 7  - reto",
        [
            ("1", "Reto 01 - triage offline", "Regex, PLN, solo n8n o hibrido. Eligen ustedes."),
            ("2", "Reto 02 - vision en el borde", "CPU, debounce, serial. MQTT solo si lo defienden."),
        ],
    )
    if r is None:
        return None
    c.reto = "1" if r == 0 else "2"

    if c.reto == "1":
        i = ui.menu(
            "paso 3 / 7  - via (regex, PLN o n8n: todas valen)",
            [(k, lab, hint) for k, lab, hint in CLASSIFIERS],
        )
        if i is None:
            return None
        c.classifier = CLASSIFIERS[i][0]
        if c.classifier == "n8n":
            c.runtime = "n8n"
        else:
            i = ui.menu(
                "paso 4 / 7  - runtime",
                [(k, lab, hint) for k, lab, hint in RUNTIMES],
                start=0,
            )
            if i is None:
                return None
            c.runtime = RUNTIMES[i][0]
    else:
        i = ui.menu(
            "paso 3 / 7  - stack de vision",
            [(k, lab, hint) for k, lab, hint in VISION_STACKS],
        )
        if i is None:
            return None
        c.vision = VISION_STACKS[i][0]
        i = ui.menu(
            "paso 4 / 7  - MQTT (desacople vision / robot)",
            [
                ("n", "No - serial directo (menos RAM)", "Default honesto en una laptop de 4 GB."),
                ("y", "Si - profile mqtt / Mosquitto", "Aisla crashes. Hay que explicar el hop extra."),
            ],
        )
        if i is None:
            return None
        c.mqtt = i == 1

    i = ui.menu(
        "paso 5 / 7  ·  herramientas",
        [
            ("cli", "Solo CLI locales (default)", "cli-tools/ basta para puntuar."),
            ("mcp", "CLI + generar MCP JSON", "Opcional. No sustituye medir en terminal."),
        ],
    )
    if i is None:
        return None
    c.use_cli = True
    c.use_mcp = i == 1

    groups = discover_skill_groups()
    optional = [g for g in groups if g != CORE_GROUP]
    suggested = {"transversal", "reto1" if c.reto == "1" else "reto2"}
    skill_opts = [
        ("s", "Sugeridas para este reto", ", ".join(sorted(suggested))),
        ("a", "Todas las skills de la librería", "core + reto1 + reto2 + transversal"),
        ("c", "Solo core/", "socratic-architect + scalability-resilience"),
    ]
    i = ui.menu("paso 6 / 7  ·  skills del agente", skill_opts)
    if i is None:
        return None
    if i == 0:
        c.skill_groups = [g for g in optional if g in suggested]
    elif i == 1:
        c.skill_groups = list(optional)
    else:
        c.skill_groups = []

    summary = [
        f"Equipo     {c.team}",
        f"Reto       0{c.reto}",
        f"Trabajo    {workdir_for(c)}",
        f"Profiles   {', '.join(profiles_for(c)) or '(ninguno extra)'}",
        f"Bench URL  {bench_url(c)}",
        f"Skills     core + {', '.join(c.skill_groups) or '—'}",
        f"Checklist  equipo/CHECKLIST.md  (jurado + PR)",
        f"Diseño     equipo/diseno/",
    ]
    if c.reto == "1":
        summary.insert(2, f"Clase      {c.classifier}  ·  runtime {c.runtime}")
    else:
        summary.insert(2, f"Visión     {c.vision}  ·  mqtt {'sí' if c.mqtt else 'no'}")

    if not ui.confirm("paso 7 / 7  ·  confirmar", summary):
        return None
    return c


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------

def discover_skill_groups() -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {}
    if not LIBRARY.is_dir():
        return groups
    for path in sorted(LIBRARY.rglob("*.md")):
        rel = path.relative_to(LIBRARY)
        group = rel.parts[0] if len(rel.parts) > 1 else "misc"
        groups.setdefault(group, []).append(path)
    return groups


def copy_skills(c: Choices) -> list[Path]:
    groups = discover_skill_groups()
    if SKILLS_DST.exists():
        shutil.rmtree(SKILLS_DST)
    SKILLS_DST.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    selected = list(groups.get(CORE_GROUP, []))
    for g in c.skill_groups:
        selected.extend(groups.get(g, []))
    for src in selected:
        dest = SKILLS_DST / src.relative_to(LIBRARY)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied.append(dest)
    return copied


def write_env(c: Choices) -> Path:
    prof = profiles_for(c)
    dest = ROOT / ".env"
    lines = [
        "# Generated by setup.py — Compose profiles for this team",
        f"COMPOSE_PROFILES={','.join(prof)}",
        f"BORTEX_TEAM={c.team.replace(os.linesep, ' ')}",
        f"BORTEX_RETO={c.reto}",
        "",
    ]
    dest.write_text("\n".join(lines), encoding="utf-8")
    return dest


def write_mcp() -> Path:
    dest = ROOT / ".opencode" / "mcp.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(MCP_CONFIG, indent=2) + "\n", encoding="utf-8")
    return dest


def copy_compose(c: Choices) -> Path:
    src = RETO_COMPOSE[c.reto]
    dest = ROOT / "docker-compose.yml"
    shutil.copy2(src, dest)
    return dest


def write_state(c: Choices) -> Path:
    dest = ROOT / ".bortex-setup.json"
    payload = {
        "team": c.team,
        "reto": c.reto,
        "classifier": c.classifier if c.reto == "1" else None,
        "runtime": c.runtime if c.reto == "1" else None,
        "vision": c.vision if c.reto == "2" else None,
        "mqtt": c.mqtt if c.reto == "2" else None,
        "profiles": profiles_for(c),
        "bench_url": bench_url(c),
        "workdir": workdir_for(c),
        "use_mcp": c.use_mcp,
    }
    dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dest


def _box_item(title: str, body: str) -> str:
    return f"### {title}\n\n{body.strip()}\n"


def _reto1_milestones(c: Choices) -> str:
    """Only the path they chose — n8n-only is valid; regex/PLN are not mandatory extras."""
    rows = {
        "regex": "| Clasificador regex con scores (via elegida) | [ ] | | | |",
        "pln": "| PLN clasico: tokens / n-gramas / lexicon (via elegida) | [ ] | | | |",
        "n8n": "| Flujo n8n defendible nodo a nodo (via elegida) | [ ] | | | |",
        "hibrido": "| Filtros + umbral de ambiguedad + LLM gris (via elegida) | [ ] | | | |",
        "llm": "| LLM-first con degradacion documentada (via elegida) | [ ] | | | |",
    }
    chosen = rows.get(c.classifier, "| Via de setup | [ ] | | | |")
    extra = ""
    if c.runtime == "ambos":
        extra = "| Contrato n8n <-> Python (quien clasifica de verdad) | [ ] | | | |\n"
    return f"""
## 5. Hitos de ingenieria (solo lo que aplica a ESTA via)

No hay que hacer regex Y PLN Y n8n. La TUI ya eligio **una** via; el jurado mira esa.
Filas extra = hitos reales que si hicieron (no teatro).

| Hito | Lo hicimos? | Donde esta en equipo/ | Por que importa | Evidencia |
|------|-------------|----------------------|-----------------|-----------|
{chosen}
{extra}| Deduplicacion ante rafaga 50-80 | [ ] | | | |
| Medicion p95 vs 10->200 | [ ] | | | |
| (hito propio) | [ ] | | | |
"""


def render_checklist(c: Choices) -> str:
    prof = ", ".join(profiles_for(c)) or "—"
    classifier_label = next((lab for k, lab, _ in CLASSIFIERS if k == c.classifier), c.classifier)
    runtime_label = next((lab for k, lab, _ in RUNTIMES if k == c.runtime), c.runtime)
    vision_label = next((lab for k, lab, _ in VISION_STACKS if k == c.vision), c.vision)

    header = f"""# Entrega — {c.team} — Reto 0{c.reto}

> Generado por `setup.py` para **este** stack. El jurado empieza **aquí**, no en el chat del agente.
> Entrega: **viernes 11 de diciembre, 14:00** · Pitches 14:15 · UAM.

| Campo | Valor bloqueado por setup |
|-------|---------------------------|
| Equipo | {c.team} |
| Reto | 0{c.reto} |
| Código | `{workdir_for(c)}` |
| Compose profiles | `{prof}` |
| Bench | `{bench_url(c)}` |
| Diseño | `equipo/diseno/` |
| PR | **solo** `equipo/` — `python3 cli-tools/pr-guard.py` |

Marquen `[x]` solo con evidencia. Un check sin archivo o número no cuenta.
"""

    gate0 = """
## 1. Gate 0 — tres arquitecturas (obligatorio antes de codear)

No se puntúa una sola idea. Completen las tres, con RAM / latencia / complejidad.

| Opción | En una frase | RAM (4 GB) | Latencia | Complejidad | ¿Qué muere primero? |
|--------|----------------|------------|----------|-------------|---------------------|
| A | | | | | |
| B | | | | | |
| C (la elegida) | | | | | |

**Por qué no las otras dos** (5–8 líneas, no un slogan):

>
>
>
"""

    why = f"""
## 2. Por qué este camino (y no el más fácil)

Setup eligió: **{'clasificador ' + classifier_label + ' · runtime ' + runtime_label if c.reto == '1' else vision_label + (' · MQTT' if c.mqtt else ' · serial directo')}**.

- Problema de negocio que resolvemos:
- Hipótesis que podemos **falsar** con un dataset o una cámara:
- Qué sería “hacer trampa de vibe coding” en este reto y cómo lo evitamos:
- Trade-off que aceptamos (qué no hacemos a propósito):
"""

    if c.reto == "1":
        finish = f"""
## 3. Cómo justificamos que terminamos

El demo no basta. Pegar números de `cli-tools/bortex-bench.py`.

Comando:

```bash
python3 cli-tools/bortex-bench.py --dataset datasets/tickets_10_easy.json --url {bench_url(c)}
```

| Evidencia | 10 easy | 50 medium | 100 prod | 200 stress |
|-----------|---------|-----------|----------|------------|
| p95 latencia (s) | | | | |
| throughput (rps) | | | | |
| errores HTTP / transporte | | | | |
| accuracy vs `expected_priority` | | | | |
| duplicados colapsados (sí/no + cómo) | | | | |

- [ ] El endpoint responde en `{bench_url(c)}` (no un print suelto)
- [ ] Código solo en `{workdir_for(c)}`
"""
        if c.runtime in {"python", "ambos"}:
            finish += """
- [ ] `classify()` en `equipo/app/` ya no es el stub (`source` distinto de `stub`)
"""
        if c.runtime in {"n8n", "ambos"}:
            finish += """
- [ ] Export n8n en `equipo/workflows/` y `python3 cli-tools/n8n-lint.py …`
- [ ] Hay Error Trigger o `errorWorkflow` (el linter no se ignora)
"""
        if c.classifier in {"hibrido", "llm"}:
            finish += """
- [ ] `qwen2.5:0.5b` pre-pulleado **o** degradación documentada si Ollama no está
- [ ] Timeout al modelo + fallback determinista
"""
        if c.classifier == "regex":
            finish += """
- [ ] Lista de patrones **propia** (outage / pago / spam / duplicado) con umbrales
- [ ] Al menos un falso positivo conocido y cómo lo recortaron
"""
        if c.classifier == "pln":
            finish += """
- [ ] Features descritas (tokens, n-gramas, lexicon Nicaragua)
- [ ] Sin descargar un transformer a las 13:50
"""
        if c.classifier == "n8n":
            finish += """
- [ ] El workflow **es** la solución (no un Python paralelo olvidado)
- [ ] La prioridad se puede explicar nodo a nodo (no “el LLM lo decide todo” sin diseño)
"""
        design = """
## 4. Interfaces y diseño (archivos en `equipo/diseno/`)

Paleta del evento: fondo `#0B0914` · morado `#A855F7` · cian `#22D3EE`.

| Entregable | Archivo (nombre real) | Por qué existe (1 línea) |
|------------|------------------------|---------------------------|
| Dashboard / cola / p95 | `equipo/diseno/` | |
| Estado degradado (sin LLM / error) | | |
| Prioridades **no solo por color** (CRIT/HIGH/DUP) | | |

- [ ] Hay al menos **una** captura o HTML en `equipo/diseno/`
- [ ] La UI dice la verdad (números del bench, no lorem)
"""
        milestones = _reto1_milestones(c)
        chaos = """
## 6. Chaos (mínimo tres, con comportamiento)

| Fallo | Qué hace el sistema | Dónde se ve |
|-------|---------------------|-------------|
| 50 duplicados del mismo corte ENEL | | |
| Se va la luz a mitad del batch | | |
| Mensaje spam que dice “URGENTE” | | |
| (elijan otro) | | |
"""
    else:
        finish = """
## 3. Cómo justificamos que terminamos

| Evidencia | Valor | Dónde se ve |
|-----------|-------|-------------|
| `python3 cli-tools/cam-check.py` (índice cámara + serial) | | pegar salida |
| Debounce N = | | HUD o log `k/N` |
| SAFE-STOP si no hay cámara | | |
| Timeout serial (no bloquea el loop) | | |
| FPS o ms/frame en CPU | | |

- [ ] Código **solo** en `equipo/app/` (`main.py` es la entrada)
- [ ] El stub ya no es el programa (“SAFE-STOP until…” no vale como demo final)
"""
        if c.mqtt:
            finish += """
- [ ] `docker compose --profile mqtt up -d` y un tópico documentado
- [ ] Qué pasa si Mosquitto muere (la actuación no debe dispararse loca)
"""
        if c.vision == "onnx":
            finish += """
- [ ] Sesión ONNX creada **una vez**; modelo ausente → SAFE-STOP, no crash-loop
"""
        design = """
## 4. Interfaces y diseño (archivos en `equipo/diseno/`)

Partan de `equipo/app/static/hud.html` (misma paleta del afiche).

| Entregable | Archivo | Por qué existe |
|------------|---------|----------------|
| HUD cámara (bbox / clase / k/N) | `equipo/diseno/` | |
| Badge LIVE / DEGRADED / SAFE-STOP | | |
| Estado NO-CAMERA y NO-SERIAL | | |

- [ ] Al menos una captura del HUD en `equipo/diseno/`
"""
        milestones = """
## 5. Hitos de ingeniería

| Hito | ¿Lo hicimos? | Dónde | Por qué | Evidencia |
|------|--------------|-------|---------|-----------|
| Debounce temporal N frames | [ ] | | | |
| Inferencia CPU (ONNX u OpenCV) | [ ] | | | |
| Serial con timeout / checksum | [ ] | | | |
| Fixture de imágenes si no hay cámara | [ ] | | | |
| MQTT desacoplado (si aplica) | [ ] | | | |
| (hito propio) | [ ] | | | |
"""
        chaos = """
## 6. Chaos (mínimo tres)

| Fallo | Qué hace el sistema | Dónde se ve |
|-------|---------------------|-------------|
| Se desenchufa `/dev/video0` | | |
| Un frame falso positivo | | |
| Cable USB del MCU | | |
| (elijan otro) | | |
"""

    jury = """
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
"""
    return "\n".join(
        [header, gate0, why, finish, design, milestones, chaos, jury]
    ).replace("\n\n\n", "\n\n")


def seed_equipo(c: Choices) -> None:
    """Centralize team files under equipo/. Never overwrite existing app code."""
    app = EQUIPO / "app"
    (EQUIPO / "diseno").mkdir(parents=True, exist_ok=True)
    (EQUIPO / "workflows").mkdir(parents=True, exist_ok=True)
    app.mkdir(parents=True, exist_ok=True)
    stub_dir = STUBS / ("reto1" if c.reto == "1" else "reto2")
    target = app / "main.py"
    if not target.exists():
        shutil.copy2(stub_dir / "main.py", target)
    hud_src = STUBS / "reto2" / "static" / "hud.html"
    hud_dst = app / "static" / "hud.html"
    if c.reto == "2" and hud_src.is_file() and not hud_dst.exists():
        hud_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(hud_src, hud_dst)


def write_checklist(c: Choices) -> Path:
    seed_equipo(c)
    dest = EQUIPO / "CHECKLIST.md"
    dest.write_text(render_checklist(c), encoding="utf-8")
    return dest


def apply(c: Choices) -> list[str]:
    copied = copy_skills(c)
    compose = copy_compose(c)
    env = write_env(c)
    state = write_state(c)
    check = write_checklist(c)
    mcp = write_mcp() if c.use_mcp else None
    prof = profiles_for(c)
    up = "docker compose up -d"
    if prof:
        up = "docker compose " + " ".join(f"--profile {p}" for p in prof) + " up -d"
    lines = [
        f"equipo     {c.team}",
        f"compose    {compose.name}  profiles={','.join(prof) or '—'}",
        f"env        {env.name}",
        f"checklist  {check.relative_to(ROOT)}",
        f"diseño     equipo/diseno/",
        f"workdir    {workdir_for(c)}",
        f"skills     {len(copied)} archivos",
        f"mcp        {mcp if mcp else 'no'}",
        f"estado     {state.name}",
        "",
        "siguiente:",
        f"  {up}",
    ]
    if c.reto == "1":
        lines.append(f"  python3 cli-tools/bortex-bench.py --url {bench_url(c)} --dataset datasets/tickets_10_easy.json")
        if "ollama" in prof:
            lines.append("  docker exec ollama ollama pull qwen2.5:0.5b   # solo si hay red y eligieron híbrido/LLM")
    else:
        lines.append("  python3 cli-tools/cam-check.py")
    lines.append("  llenar equipo/CHECKLIST.md")
    lines.append("  python3 cli-tools/pr-guard.py   # el PR solo puede tocar equipo/")
    return lines


def main() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("setup.py es una TUI. Corran: python3 setup.py   (en una terminal real)", file=sys.stderr)
        return 2
    try:
        choices = curses.wrapper(run_tui)
    except curses.error as exc:
        print(f"No se pudo abrir la TUI ({exc}). Agranden la terminal e intenten de nuevo.", file=sys.stderr)
        return 2
    if choices is None:
        print("Setup cancelado.")
        return 130
    lines = apply(choices)

    def _done(stdscr: curses.window) -> None:
        Tui(stdscr).flash_done(lines)

    curses.wrapper(_done)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAbortado.")
        sys.exit(130)
