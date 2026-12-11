# `infrastructure/` — harness (no se toca en el PR)

Compose, Dockerfiles y stubs. El código y el checklist del equipo viven en **`/equipo`**.  
`pr-guard.py` falla si este directorio cambia en la pull request.

## Montaje

```text
./equipo/app  →  /app
```

`setup.py` copia el stub de `stubs/reto1` o `stubs/reto2` a `equipo/app/` si aún no hay `main.py`.

## Profiles Reto 01

| Profile | URL |
|---------|-----|
| `triage` | http://127.0.0.1:8080/webhook/triage |
| `n8n` | http://localhost:5678 |
| `ollama` | http://localhost:11434 (solo híbrido / LLM-first) |

## Reto 02

`docker compose --profile mqtt up -d` solo si lo eligieron en la TUI. Serial al MCU: en la laptop.
