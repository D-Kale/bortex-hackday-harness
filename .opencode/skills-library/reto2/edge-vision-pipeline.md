# Skill: Edge Vision Pipeline (Reto 02)

CPU-only vision that may drive a microcontroller. Safety beats a flashy false positive.

## Constraints

- No GPU assumed. Prefer **ONNX Runtime** on CPU with a tiny model (or classical OpenCV if ONNX is not pre-installed).
- Camera and serial unplug are normal, not exceptional.
- Actuation is **side-effectful**: debounce before you pulse.

## Pipeline

```
camera frame
  → downsample / ROI
  → ONNX (or classical) inference
  → temporal debounce (N consecutive agreeing frames)
  → decision
       ├─ not confirmed → HUD only
       └─ confirmed → serial command (or MQTT event)
  → never block capture on serial I/O (timeout + budget)
```

## ONNX on CPU

- One `InferenceSession`, created once.
- Fixed input size; reuse buffers.
- Threads: start with 1–2 intra-op threads on 4 GB machines.
- If the `.onnx` file is missing: SAFE-STOP + HUD, do not crash-loop.

## Temporal debounce

- Parameter `N` (e.g. 5 frames) and optional `M` miss tolerance.
- Confirm class `C` only after `N` consecutive (or `N` of last `N+M`) frames agree **and** score ≥ threshold.
- Reset the counter on class switch.
- HUD shows `3/5` so humans trust the system.
- **Do not** send serial on a single-frame spike (lab lights, hand in front of lens).

## Serial / MCU

- Discover ports with `python3 cli-tools/cam-check.py` (do not hardcode `COM3` / `/dev/ttyUSB0`).
- Open with timeout. Write a short framed command (`ID + action + checksum` if you can).
- If the port disappears: SAFE-STOP actuators conceptually (stop sending), keep vision alive, badge `NO-SERIAL`.
- Never `read()` without timeout; a wedged MCU must not freeze the camera loop.

## Optional MQTT decoupling

Compose profile `mqtt` (`eclipse-mosquitto`) if vision and robotics must not share a process. Trade-off: extra RAM and failure domain vs crash isolation. Default is **direct serial** if both run on one laptop.

## Camera chaos

- Index from `cam-check.py`. Try reopen with backoff if grab fails.
- If no camera: still run a **fixture mode** (folder of images) so the pipeline is demonstrable offline.
- Lighting: document that you debounce rather than claiming invariance you did not test.

## UI

Follow `frontend-bortex-ui.md`. Overlay: class, score, debounce `k/N`, serial state. Colors are not enough — print `SAFE-STOP`.
