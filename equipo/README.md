# `equipo/` — único diff de la pull request

No se sube otro repositorio. Se abre **un PR** a este harness.

| Aquí | Qué es |
|------|--------|
| `CHECKLIST.md` | Paquete del jurado (lo genera `setup.py`, lo llenan ustedes) |
| `diseno/` | Capturas, HUD, paleta, exports |
| `app/` | Código que Docker monta en `/app` (Reto 01 o 02) |
| `workflows/` | Export n8n, si eligieron ese runtime |

Todo lo demás (`.opencode/`, `cli-tools/`, `datasets/`, `infrastructure/`, `setup.py`, `AGENTS.md`) es **norma del evento**. `pr-guard` rechaza el PR si se toca.

## Kevin — cómo levantarlo (Reto 01, n8n + Ollama)

Desde la raíz del repo:

```bash
docker compose -f docker-compose.yml -f equipo/docker-compose.kevin.yml up -d --build
python3 cli-tools/bortex-bench.py --dataset datasets/tickets_10_easy.json --url http://127.0.0.1:8080/webhook/triage
```

| Servicio | Qué hace | Puerto |
|----------|----------|--------|
| `triage` (`app/main.py`) | Contrato del bench: reenvía a n8n, colapsa duplicados por texto, responde degradado si n8n/LLM no contesta en 12 s | 8080 |
| `n8n` (`workflows/kevin.json`) | Inserta el caso, clasifica con `kevin-qwen`, asigna empleado y notifica | 5678 |
| `n8n-init` | Importa credenciales y workflows y los publica (una vez) | — |
| `ollama` + `ollama-init` | Sirve `kevin-qwen` (qwen3.5 2B Q4, `app/ollama/Modelfile`); el init lo baja la primera vez | — |
| `postgres` (`app/db/init.sql`) | Casos, empleados, notificaciones | — |
| `kevin-web` (`app/web/`) | Dashboard | 8000 |

- El override sube n8n a 3.5.6 y Ollama a 0.40.21: los workflows y el modelo no corren en las versiones fijadas por el harness.
- La primera vez `ollama-init` descarga unos 2 GB; sin red el triage responde `degraded: true` con prioridad `medium`.
- Contraseña de Postgres: `POSTGRES_PASSWORD` del `.env` (por defecto `kevin`).
