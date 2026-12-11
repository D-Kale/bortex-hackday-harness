# `equipo/` — único diff de la pull request

No se sube otro repositorio. Se abre **un PR** a este harness.

| Aquí | Qué es |
|------|--------|
| `CHECKLIST.md` | Paquete del jurado (lo genera `setup.py`, lo llenan ustedes) |
| `diseno/` | Capturas, HUD, paleta, exports |
| `app/` | Código que Docker monta en `/app` (Reto 01 o 02) |
| `workflows/` | Export n8n, si eligieron ese runtime |

Todo lo demás (`.opencode/`, `cli-tools/`, `datasets/`, `infrastructure/`, `setup.py`, `AGENTS.md`) es **norma del evento**. `pr-guard` rechaza el PR si se toca.
