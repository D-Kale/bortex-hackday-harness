# Exports n8n (optativo)

Solo si el runtime incluye n8n. La fuente de verdad del PR es este JSON, no un pegado en el chat.

## `triage_n8n.json`

Webhook `POST /webhook/triage` → Code node "Clasificar y deduplicar" → Respond to Webhook.
El Code node es un port a JavaScript de la **primera versión** de `app/reglas.py` + `app/clasificar.py`.

Estado honesto (no se usó para ningún número del CHECKLIST):

- **No medido con `bortex-bench.py`**: la imagen de n8n no estaba descargada y el runtime elegido en setup es Python (:8080).
- Las reglas son anteriores a los arreglos de vocabulario ("se nos fue", "pacientes", "has ganado", "consultar"…).
  Fuente de verdad del clasificador: `equipo/app/`.
- Duplicados por texto exacto (cliente + mensaje) con ventana de 30 min, en la static data del workflow.
  No detecta reenvíos con sufijo ("Reenvío", "Sigo esperando!!!"); el runtime Python usa similitud + SQLite.
- `n8n-lint.py`: JSON válido, 3 nodos; WARN por falta de Error Trigger / `errorWorkflow`.

Siguiente paso si se adopta n8n: que el Code node se reemplace por un HTTP Request al triage Python
(una sola lógica) con fallback `medium` + `degraded=true` y un Error Trigger.
