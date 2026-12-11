"""Estado durable en SQLite: respuestas por id y contador de duplicados.

Sobrevive a `docker compose restart triage` porque vive en /app/data (bind-mount a equipo/app/data).
Una sola conexión protegida con threading.Lock: el servidor es ThreadingHTTPServer y
buscar-duplicado + guardar tiene que ser atómico, o dos copias simultáneas se marcan ambas como originales.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

RUTA_DB = Path(__file__).resolve().parent / "data" / "triage.db"

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def _conexion() -> sqlite3.Connection:
    """Abre la base la primera vez. Si falla, la excepción sube y main.py degrada."""
    global _conn
    if _conn is None:
        RUTA_DB.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(RUTA_DB, check_same_thread=False, timeout=2.0)
        conn.execute("PRAGMA journal_mode=WAL")
        # FULL: cada commit llega a disco. Si se va la luz, lo respondido queda guardado.
        conn.execute("PRAGMA synchronous=FULL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                id          TEXT PRIMARY KEY,
                cliente     TEXT NOT NULL,
                texto       TEXT NOT NULL,
                ts          REAL,
                original_id TEXT,
                dup_count   INTEGER NOT NULL DEFAULT 0,
                respuesta   TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_cliente_ts ON tickets (cliente, ts);
            """
        )
        _conn = conn
    return _conn


def lock() -> threading.Lock:
    return _lock


def obtener(ticket_id: str) -> tuple[str, dict] | None:
    """Devuelve (texto_normalizado, respuesta) del id, o None."""
    fila = _conexion().execute("SELECT texto, respuesta FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return (fila[0], json.loads(fila[1])) if fila else None


def candidatos(cliente: str, ts: float, ventana_s: float) -> list[tuple[str, str, str]]:
    """Originales del mismo cliente dentro de ±ventana. Devuelve (id, texto, prioridad)."""
    filas = _conexion().execute(
        "SELECT id, texto, respuesta FROM tickets"
        " WHERE cliente = ? AND original_id IS NULL AND ts BETWEEN ? AND ?",
        (cliente, ts - ventana_s, ts + ventana_s),
    ).fetchall()
    return [(i, texto, json.loads(r)["priority"]) for i, texto, r in filas]


def guardar(ticket_id: str, cliente: str, texto: str, ts: float | None,
            original_id: str | None, respuesta: dict) -> None:
    conn = _conexion()
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO tickets (id, cliente, texto, ts, original_id, respuesta)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (ticket_id, cliente, texto, ts, original_id, json.dumps(respuesta, ensure_ascii=False)),
        )


def incrementar(original_id: str) -> int:
    conn = _conexion()
    with conn:
        conn.execute("UPDATE tickets SET dup_count = dup_count + 1 WHERE id = ?", (original_id,))
    fila = conn.execute("SELECT dup_count FROM tickets WHERE id = ?", (original_id,)).fetchone()
    return int(fila[0]) if fila else 0


def resumen() -> dict:
    conn = _conexion()
    total, dups = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(original_id IS NOT NULL), 0) FROM tickets"
    ).fetchone()
    return {"tickets": total, "duplicados": dups}


ORDEN_PRIORIDAD = {"critical": 0, "high": 1, "medium": 2, "low": 3, "spam": 4}


def cola(limite: int = 40) -> dict:
    """Originales ordenados por prioridad y hora, con su contador de duplicados. Para el dashboard."""
    conn = _conexion()
    filas = conn.execute(
        "SELECT id, cliente, ts, dup_count, respuesta FROM tickets WHERE original_id IS NULL"
    ).fetchall()
    items = []
    mezcla = {p: 0 for p in ORDEN_PRIORIDAD}
    degradados = 0
    for i, cliente, ts, dups, r in filas:
        resp = json.loads(r)
        p = resp.get("priority", "medium")
        mezcla[p] = mezcla.get(p, 0) + 1
        degradados += bool(resp.get("degraded"))
        items.append({"id": i, "cliente": cliente, "ts": ts, "dups": dups, "priority": p,
                      "reason": resp.get("reason", [])})
    items.sort(key=lambda x: (ORDEN_PRIORIDAD.get(x["priority"], 9), x["ts"] or 0))
    return {"cola": items[:limite], "mezcla": mezcla, "degradados": degradados, **resumen()}
