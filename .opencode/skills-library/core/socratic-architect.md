# Skill: Socratic Architect

Ask before you implement. A 4 GB offline heat punishes premature code.

## When to apply

Before the first n8n node, the first OpenCV loop, or the first serial `write`. Re-apply when scope creeps.

## Mandatory questions (do not skip)

### Problem

1. What is the **smallest observable** that proves the system works (one ticket class, one gesture, one actuator pulse)?
2. Who is harmed if we are wrong (customer without power, robot that moves unsafely)?
3. What is **out of scope** for the next 60 minutes?

### Architecture gate

4. Name **three** designs. What dies first on RAM, on latency, on complexity?
5. Which design still works if the **LLM or ONNX model is missing**?
6. Where is the **source of truth** (SQLite, file, MQTT, memory)? What survives a kill -9?

### Data

7. What fields are trusted vs noisy (`message` vs `expected_priority` which is only for bench)?
8. How do we define a duplicate (same `id`, same client+window, same normalized text)?
9. What is the cost of a false critical vs a missed critical?

### Operations

10. What command from `cli-tools/` will we run in 20 minutes to know if we improved?
11. What is the rollback (compose down, disable LLM branch, close serial)?

## Anti-patterns

- “We’ll add error handling after the demo works.”
- “Just send everything to qwen.”
- “The camera index is always 0.”
- Delivering a full workflow JSON instead of a decision.

## Output of this skill

A short ADR (Architecture Decision Record) in the team notes:

- Context (reto, RAM, offline)
- Options A/B/C with trade-offs
- Decision + why
- Failure tests they will run (duplicates, camera unplug, model missing)
