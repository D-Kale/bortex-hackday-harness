#!/usr/bin/env python3
"""Generate staged ticket datasets. Stdlib only. Deterministic seed."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
TZ = timezone(timedelta(hours=-6))  # America/Managua, no DST
SEED_SALT = "bortex-hackday-2026-uam"

CLIENTS = [
    "Doña Marta López — Barrio Martha Quezada, Managua",
    "Cooperativa El Porvenir — León",
    "Pulpería San Judas — Ciudad Sandino",
    "Clínica Concepción Palacios — Managua",
    "Taller Los Pipitos — Masaya",
    "Residencial Las Colinas — Managua",
    "Mercado de Oriental — Managua",
    "Cyber Café UCA — Managua",
    "Finca El Cortez — Granada",
    "Colegio Calasanz — Managua",
    "Tigo Hogar — Tipitapa",
    "ENACAL usuario 48211 — Chinandega",
    "ENEL Dist. Norte — Estelí",
    "Hotel Plaza Colón — Granada",
    "Taller de motos El Chele — Matagalpa",
    "Farmacia Kielsa — Carretera Masaya",
    "Soda El Güegüense — León",
    "Transporte rutero 119 — Managua",
    "Taller textil BorTex piloto — UAM",
    "Vecinos de Residencial Los Robles — Managua",
]

TEMPLATES = [
    {
        "priority": "critical",
        "category": "outage",
        "messages": [
            "URGENTE: se incendió el transformador frente a la casa, hay cables en el suelo y olor a quemado.",
            "Se fue la energía en todo el residencial desde las 05:40 y hay personas con oxígeno en casa.",
            "Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar.",
            "Poste partido por el viento en la entrada; riesgo de electrocución para los motociclistas.",
        ],
    },
    {
        "priority": "high",
        "category": "outage",
        "messages": [
            "Corte de servicio eléctrico en el barrio desde anoche, ENEL no da hora de reposición.",
            "Sin agua potable desde el martes, tanque comunitario vacío.",
            "Internet y telefonía caídos en la clínica; no podemos emitir recetas.",
            "Fluctuaciones de voltaje dañaron el refrigerador de vacunas.",
        ],
    },
    {
        "priority": "high",
        "category": "payment",
        "messages": [
            "Me cobraron doble el recibo de ENACAL del mes de noviembre y el saldo quedó en mora.",
            "La transferencia SINPE se debitó pero el servicio sigue cortado.",
            "Pagué en el agente y el sistema sigue marcando factura vencida.",
            "Cargo duplicado en tarjeta por reconexión que nunca se hizo.",
        ],
    },
    {
        "priority": "medium",
        "category": "inquiry",
        "messages": [
            "¿A qué hora reponen el servicio en el sector del Mercado Oriental?",
            "Quiero saber el detalle de mi última factura, el monto subió sin aviso.",
            "¿Pueden confirmar si hay cuadrilla asignada para el barrio Martha Quezada?",
            "Consulta: cómo reporto un medidor que gira con el servicio cortado.",
        ],
    },
    {
        "priority": "low",
        "category": "inquiry",
        "messages": [
            "Buenos días, ¿tienen oficina en León los sábados?",
            "Quisiera actualizar el número de teléfono de la cuenta.",
            "¿Dónde descargo el historial de pagos del año?",
            "Pregunta general sobre el plan de reconexión voluntaria.",
        ],
    },
    {
        "priority": "spam",
        "category": "spam",
        "messages": [
            "Gane un iPhone 16 gratis, clic aquí y cobre en córdobas YA.",
            "Invierta en cripto con retorno 400% esta semana, grupo VIP Nicaragua.",
            "Promoción de TV box desbloqueada, no es un ticket real.",
            "Sorteo millonario UAM, envíe sus datos de tarjeta para participar.",
        ],
    },
]


def stable_int(*parts: str, modulo: int) -> int:
    h = hashlib.sha256((SEED_SALT + "|" + "|".join(parts)).encode("utf-8")).hexdigest()
    return int(h[:12], 16) % modulo


def ts_for(index: int, burst: bool = False) -> str:
    base = datetime(2026, 3, 14, 8, 15, tzinfo=TZ)
    if burst:
        delta = timedelta(seconds=index * 2)
    else:
        delta = timedelta(minutes=7 * index, seconds=stable_int(str(index), modulo=50))
    return (base + delta).isoformat()


def build_ticket(
    seq: int,
    template_idx: int,
    msg_idx: int,
    client_idx: int,
    duplicate: bool,
    burst: bool = False,
    suffix: str = "",
) -> dict:
    tmpl = TEMPLATES[template_idx % len(TEMPLATES)]
    message = tmpl["messages"][msg_idx % len(tmpl["messages"])]
    if suffix:
        message = f"{message} {suffix}".strip()
    client = CLIENTS[client_idx % len(CLIENTS)]
    tid = f"T-{seq:04d}"
    return {
        "id": tid,
        "timestamp": ts_for(seq, burst=burst),
        "client": client,
        "message": message,
        "expected_priority": tmpl["priority"],
        "category": tmpl["category"],
        "is_duplicate": duplicate,
    }


def unique_mix(n: int) -> list[dict]:
    tickets: list[dict] = []
    seq = 1
    # Guarantee every template family appears at least once when n >= len(TEMPLATES)
    for i in range(n):
        t_idx = i % len(TEMPLATES) if n < 40 else stable_int("t", str(i), modulo=len(TEMPLATES))
        if n <= 10:
            t_idx = i % len(TEMPLATES)
        m_idx = stable_int("m", str(i), modulo=4)
        c_idx = stable_int("c", str(i), modulo=len(CLIENTS))
        tickets.append(build_ticket(seq, t_idx, m_idx, c_idx, duplicate=False))
        seq += 1
    return tickets


def with_duplicates(base: list[dict], extra_dupes: int, start_seq: int) -> list[dict]:
    out = list(base)
    seq = start_seq
    sources = [t for t in base if t["expected_priority"] in {"critical", "high", "medium"}]
    if not sources:
        sources = list(base)
    for i in range(extra_dupes):
        src = sources[i % len(sources)]
        noise = ["", "Por favor ayuden.", "Sigo esperando!!!", "Reenvío.", "??"][i % 5]
        ticket = {
            "id": f"T-{seq:04d}",
            "timestamp": ts_for(seq, burst=True),
            "client": src["client"],
            "message": (src["message"] + (" " + noise if noise else "")).strip(),
            "expected_priority": src["expected_priority"],
            "category": src["category"],
            "is_duplicate": True,
        }
        out.append(ticket)
        seq += 1
    return out


def write(name: str, tickets: list[dict]) -> None:
    path = OUT / name
    path.write_text(json.dumps(tickets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    dups = sum(1 for t in tickets if t["is_duplicate"])
    print(f"{name}: {len(tickets)} tickets ({dups} duplicates)")


def main() -> None:
    easy = []
    for i in range(10):
        easy.append(
            build_ticket(
                seq=i + 1,
                template_idx=i % len(TEMPLATES),
                msg_idx=i % 4,
                client_idx=i,
                duplicate=False,
            )
        )

    medium = unique_mix(46)
    medium = with_duplicates(medium, extra_dupes=4, start_seq=47)
    assert len(medium) == 50

    prod = unique_mix(90)
    prod = with_duplicates(prod, extra_dupes=10, start_seq=91)
    assert len(prod) == 100

    stress_unique = unique_mix(120)
    # Burst of duplicates (including a 50-pack on the first critical)
    stress = with_duplicates(stress_unique, extra_dupes=80, start_seq=121)
    assert len(stress) == 200

    write("tickets_10_easy.json", easy)
    write("tickets_50_medium.json", medium)
    write("tickets_100_prod.json", prod)
    write("tickets_200_stress.json", stress)


if __name__ == "__main__":
    main()
