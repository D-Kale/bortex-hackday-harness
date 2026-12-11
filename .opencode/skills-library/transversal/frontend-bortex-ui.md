# Skill: Frontend BorTex UI

Minimal dark HUD / dashboard. Legible in a noisy lab, on a cheap laptop, from 1.5 m away.

## Palette (do not freelance)

| Token | Hex | Use |
|-------|-----|-----|
| Background | `#0B0914` | App chrome, canvas |
| Surface | `#12101C` | Cards, panels |
| Border | `#2A2438` | Hairlines only |
| Text | `#F5F3FF` | Primary |
| Muted | `#A39CB8` | Labels, timestamps |
| Accent purple | `#A855F7` | Primary actions, focus ring, selected |
| Accent cyan | `#22D3EE` | Live/ok, camera HUD overlays |
| Danger | `#FB7185` | Critical priority, camera fail |
| Warn | `#FBBF24` | Degraded, duplicates |

No pure white backgrounds. No rainbow charts. Contrast first.

## Typography and density

- System UI stack; large enough for a HUD (`16px` body, `12px` meta minimum).
- Monospace for IDs, ports, latency (`p95 183ms`).
- One primary number per panel (queue depth, FPS, error rate). Do not wallpaper KPIs.

## Layout

- **Dashboard (Reto 01):** queue, priority mix, duplicate rate, last error, bench summary.
- **Camera HUD (Reto 02):** video is the stage; overlays are thin (bbox, class, `N/N` debounce, serial state).
- 4–8 px radius max. No glassmorphism, no drop-shadow stacks.

## States (must be visible)

- `LIVE` (cyan), `DEGRADED` (warn), `SAFE-STOP` (danger), `NO-CAMERA`, `NO-SERIAL`, `NO-LLM`.
- Empty: one sentence + next command (`python3 cli-tools/cam-check.py`).
- Error: what failed, what the system is doing instead (fallback), not a generic toast.

## Motion

- No continuous blur/animation (CPU). Blink only for critical, 1 Hz max.
- Debounce UI with the same N-frame rule as the pipeline so the HUD does not lie.

## Accessibility

- Never encode priority by color alone — use label + icon (`CRIT`, `HIGH`, `DUP`).
- Focus visible with `#A855F7` ring on keyboard.

## Out of scope

Heavy SPA frameworks if a static HTML + few JS lines suffice. Prefer zero-build UI on 4 GB machines.
