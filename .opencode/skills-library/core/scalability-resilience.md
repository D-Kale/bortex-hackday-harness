# Skill: Scalability and Resilience

Design for bursts, duplicates, and brownouts — not for the happy screenshot.

## Queues

- Bound the queue (max N tickets or frames). When full: **shed** (drop lowest priority) or **coalesce** (merge duplicates), never grow until OOM.
- Prefer persistent queues (n8n + SQLite, or a file-backed buffer) if a power blink must not lose a `critical` ticket.
- Separate **ingest** from **decide** from **act**. Acting (email, serial pulse) must not block ingest.

## Retries and backoff

- Retry only **idempotent** side effects, or use an idempotency key (`id`, or hash of client+normalized message+bucketed timestamp).
- Exponential backoff with jitter: `sleep = min(cap, base * 2**attempt) * (0.5 + random())`.
- Cap attempts (e.g. 3). After that: dead-letter + visible error, not an infinite loop that cooks the CPU.
- Do not retry 4xx from your own validator. Do retry 5xx and timeouts to Ollama/HTTP with a short budget.

## Memory limits (4 GB laptops)

- One heavy process at a time: n8n **or** Ollama **or** ONNX session, not all at “max”.
- Ollama: single model `qwen2.5:0.5b`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`.
- n8n: prune executions, SQLite, diagnostics off (see `infrastructure/docker-compose.reto1.yml`).
- Vision: small input size, reuse one ONNX `InferenceSession`, no Python list of raw 1080p frames.
- Avoid loading the full `tickets_200_stress.json` into a GUI grid; stream or window it.

## Error handling

- Every external call: timeout. Default “wait forever” is a freeze.
- Fail **safe** for actuators (no motion if uncertain). Fail **loud** for triage dashboards (show degraded mode).
- n8n: Error Trigger / error workflow / `continueOnFail` on brittle nodes. Lint with `cli-tools/n8n-lint.py`.
- Log structured fields: `id`, attempt, latency_ms, outcome. You cannot debug 200 stress tickets from screenshots.

## Duplicates and storms

- Normalize text (lowercase, strip punctuation, collapse whitespace) before hashing.
- Time window (e.g. 15–30 min) per client for “same incident”.
- 50 duplicates must increment a counter, **not** 50 critical pages.
- Burst: measure with `cli-tools/bortex-bench.py` against `datasets/tickets_200_stress.json`.

## Degradation ladder

1. Full hybrid / full vision pipeline.
2. Deterministic-only or last-known-frame hold.
3. Accept + store, no enrichment.
4. Read-only / stop actuators.

Document which ladder step you are on in the UI (HUD badge: `LIVE` / `DEGRADED` / `SAFE-STOP`).
