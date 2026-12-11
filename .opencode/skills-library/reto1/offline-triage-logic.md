# Skill: Offline Triage Logic (Reto 01)

n8n and a local LLM are **options**, not the assignment. Judges reward a defended classifier, especially **regex** and **classical NLP**, on a 4 GB offline laptop.

## Choose a classifier (Gate 0)

| Track | What it is | RAM / latency | Why it is hard (good) |
|-------|------------|---------------|------------------------|
| **Regex / rules** | Unicode normalize, patterns, scored keywords, explicit thresholds | Lowest | Must handle typos, voseo/usted mix, ENEL vs “se fue la luz”, and not page on 50 duplicates |
| **PLN clásico** | Tokenize, n-grams, lexicon weights, optional naive Bayes / cosine vs tiny prototypes — **no** GPU model required | Low | Must justify features, stopwords (Nicaragua), and evaluation vs `expected_priority` |
| **Híbrido** | Regex + PLN first; `qwen2.5:0.5b` **only** on the gray band | Medium | Ambiguity gate + timeout + fallback if Ollama is missing |
| **LLM-first** | Every ticket through a model | Highest — often a 4 GB fail | Allowed only with a written why; never the silent default |

The team must name **three** of these (or variants: n8n vs Python HTTP) and pick one **in `equipo/CHECKLIST.md`**.

## Runtime (orthogonal to the classifier)

- **Python HTTP** in `equipo/app/` (`POST /webhook/triage` on `:8080`) — bind-mounted; code elsewhere is invisible and a failed PR.
- **n8n** on `:5678` — orchestration, not a substitute for a classifier. Export JSON to `equipo/workflows/` and lint.
- **Both** — n8n calls Python, or Python is the source of truth. Extra moving parts = extra failure story.

Do not treat n8n as “the reto”. A rigorous regex engine that benches cleanly can beat a copied n8n graph.

## Regex track ( rigor )

- Normalize: NFKC, casefold, collapse whitespace, optional strip of punctuation.
- Patterns the team **owns** (outage, payment, spam, duplicate). Show 1–3 examples in the checklist, not a 200-line dump from an agent.
- Score + thresholds written down. False critical vs missed critical trade-off.
- Unit-like cases: duplicate burst, spam that contains “urgente”, polite outage.

## PLN track ( rigor )

- Features: tokens, n-grams, domain lexicon (ENEL, ENACAL, SINPE, “reconexión”).
- Something measurable: confusion vs `expected_priority` on `tickets_50_medium.json` before touching 200.
- No “we imported a 1 GB transformer”. If sklearn/spacy are not already on the machine, **do not pip mid-heat**. Stdlib + your code is a valid PLN stack.

## Dedup (all tracks)

- Key: client + normalized text and/or time bucket (`America/Managua`).
- 50 duplicates → counter, not 50 critical pages.
- Prove it on `datasets/tickets_200_stress.json`.

## If you add qwen2.5:0.5b

Scalpel, not conveyor. Timeout 2–4 s. On miss: deterministic result + `degraded=true`.

## Measure

Python runtime:

```text
python3 cli-tools/bortex-bench.py \
  --dataset datasets/tickets_10_easy.json \
  --url http://127.0.0.1:8080/webhook/triage
```

n8n webhook: same tool, port `5678`. Paste mean / p95 / mismatches into the checklist — that is how you justify “we finished”.
