# Diseño e interfaces

Dashboard real, no maqueta: lo sirve el mismo proceso de triage y lee SQLite cada 3 s.

- En vivo: `http://127.0.0.1:8080/dashboard` (código: `equipo/app/dashboard.html`, datos: `GET /api/cola`)
- Sin build, sin dependencias: un HTML + ~40 líneas de JS. Paleta del evento.

| Captura | Qué muestra |
|---------|-------------|
| `dashboard-live.png` | Tras el bench de 200 (accuracy 1.0, 0 errores): 105 incidentes en cola, 15 CRIT, 95 duplicados colapsados. Cola ordenada por prioridad con las señales que decidieron cada ticket |
| `dashboard-degraded.png` | SQLite roto a propósito (`/app/data` reemplazado por un archivo). Banner `DEGRADED` con el error real; el endpoint siguió clasificando (bench 50: accuracy 1.0, 0 errores) |

Accesibilidad: la prioridad nunca va solo por color. Cada fila lleva etiqueta de texto (`CRIT`, `HIGH`, `MED`, `LOW`, `SPAM` tachado)
y los duplicados un `DUP ×N` aparte. El estado global es texto (`LIVE` / `DEGRADED`), no un punto de color.

El panel "p95 bench 200" es un número fijo copiado del último `bortex-bench.py` (ver `../CHECKLIST.md`, sección 3); el resto es vivo.
