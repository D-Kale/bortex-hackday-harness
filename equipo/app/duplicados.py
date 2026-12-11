"""Detección de duplicados: mismo cliente + texto parecido + timestamps cercanos.

La ventana se mide con el timestamp del ticket, en valor absoluto: en los datasets las
copias llegan después del original pero con una hora anterior.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import estado
from reglas import normalizar

UMBRAL_SIMILITUD = 0.8        # Jaccard sobre palabras con contenido
VENTANA_HORAS = 24            # el mismo cliente reenviando el mismo reclamo durante el día
MANAGUA = timezone(timedelta(hours=-6))  # Nicaragua no usa horario de verano

# Ruido típico de reenvíos: no cambia el incidente.
RUIDO = {"reenvio", "sigo", "esperando", "favor", "por", "ayuden", "urgente", "hola", "buenas", "gracias"}


def palabras(texto: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9]+", normalizar(texto)) if len(p) > 2 and p not in RUIDO}


def similitud(a: str, b: str) -> float:
    pa, pb = palabras(a), palabras(b)
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def epoch(timestamp: object) -> float | None:
    """ISO 8601 -> segundos. Sin zona se asume Managua, nunca la hora local de la laptop."""
    if not isinstance(timestamp, str) or not timestamp.strip():
        return None
    try:
        dt = datetime.fromisoformat(timestamp.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=MANAGUA)
    return dt.timestamp()


def cliente_de(ticket: dict) -> str:
    return normalizar(ticket.get("client"))


def buscar(ticket: dict) -> tuple[str, str, float] | None:
    """Devuelve (id_original, prioridad_original, similitud) o None. Llamar con estado.lock() tomado."""
    ts = epoch(ticket.get("timestamp"))
    cliente = cliente_de(ticket)
    mensaje = ticket.get("message")
    if ts is None or not cliente or not isinstance(mensaje, str):
        return None
    mejor: tuple[str, str, float] | None = None
    for original_id, texto, prioridad in estado.candidatos(cliente, ts, VENTANA_HORAS * 3600):
        s = similitud(mensaje, texto)
        if s >= UMBRAL_SIMILITUD and (mejor is None or s > mejor[2]):
            mejor = (original_id, prioridad, s)
    return mejor
