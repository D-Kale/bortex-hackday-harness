"""Reto 01 HTTP entrypoint.

WORK ONLY IN equipo/app/  (the pull request folder).
Bind-mounted as /app. Changing harness files is a failed PR.
"""

from __future__ import annotations

import json
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import duplicados
import estado
from clasificar import prioridad
from reglas import evaluar, normalizar

HERE = Path(__file__).resolve().parent
HOST = "0.0.0.0"
PORT = 8080

PRIORIDAD_DEGRADADA = "medium"


def classify(ticket: dict) -> dict:
    """Regex + estado. Si SQLite falla, responde igual con la regex y degraded=true."""
    respuesta = clasificar_regex(ticket)
    if respuesta["degraded"]:
        return respuesta
    ticket_id = ticket.get("id")
    try:
        with estado.lock():
            texto = normalizar(ticket.get("message"))
            if ticket_id is not None:
                previa = estado.obtener(str(ticket_id))
                if previa is not None:
                    if previa[0] == texto:
                        return previa[1]  # mismo id y texto -> misma respuesta, aunque se reinicie
                    # Mismo id con otro texto: versión nueva del ticket, se reclasifica y reemplaza.
                    respuesta["reason"] = respuesta["reason"] + ["id_reutilizado"]

            original = duplicados.buscar(ticket)
            if original is not None:
                original_id, prioridad_original, sim = original
                respuesta["priority"] = prioridad_original
                respuesta["duplicate_of"] = original_id
                respuesta["duplicate_count"] = estado.incrementar(original_id)
                respuesta["similarity"] = round(sim, 2)
                respuesta["reason"] = respuesta["reason"] + ["duplicado"]

            if ticket_id is not None:
                estado.guardar(
                    str(ticket_id),
                    duplicados.cliente_de(ticket),
                    texto,
                    duplicados.epoch(ticket.get("timestamp")),
                    original[0] if original else None,
                    respuesta,
                )
        return respuesta
    except Exception as exc:  # noqa: BLE001 — sin estado se sigue clasificando
        traceback.print_exc(file=sys.stdout)
        respuesta["degraded"] = True
        respuesta["reason"] = respuesta["reason"] + [f"estado_no_disponible:{type(exc).__name__}"]
        return respuesta


def clasificar_regex(ticket: dict) -> dict:
    """Solo mira `message`. category, is_duplicate y expected_priority no deciden nada."""
    ticket_id = ticket.get("id") if isinstance(ticket, dict) else None
    try:
        mensaje = ticket.get("message")
        if mensaje is None or (isinstance(mensaje, str) and not mensaje.strip()):
            return {
                "id": ticket_id,
                "priority": "low",
                "source": "regex",
                "degraded": False,
                "reason": ["sin_mensaje"],
            }
        puntaje, senales = evaluar(mensaje)
        return {
            "id": ticket_id,
            "priority": prioridad(puntaje, senales),
            "source": "regex",
            "degraded": False,
            "score": puntaje,
            "reason": senales,
        }
    except Exception as exc:  # noqa: BLE001 — nunca dejar un ticket sin respuesta
        traceback.print_exc(file=sys.stdout)
        return {
            "id": ticket_id,
            "priority": PRIORIDAD_DEGRADADA,
            "source": "regex",
            "degraded": True,
            "reason": [f"error:{type(exc).__name__}"],
        }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        sys_stdout = sys.stdout
        sys_stdout.write("triage %s\n" % (fmt % args))

    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/dashboard", "/dashboard/"}:
            raw = (HERE / "dashboard.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/api/cola":
            try:
                with estado.lock():
                    self._json(200, {"degraded": False, **estado.cola()})
            except Exception as exc:  # noqa: BLE001
                self._json(200, {"degraded": True, "error": type(exc).__name__, "cola": []})
            return
        if self.path in {"/", "/health"}:
            try:
                with estado.lock():
                    info = {"estado": estado.resumen(), "degraded": False}
            except Exception as exc:  # noqa: BLE001
                info = {"estado": f"no disponible: {type(exc).__name__}", "degraded": True}
            self._json(200, {"ok": True, "service": "bortex-triage", "workdir": str(HERE), **info})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.startswith("/webhook"):
            self._json(404, {"error": "POST /webhook/triage"})
            return
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            ticket = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid json"})
            return
        if not isinstance(ticket, dict):
            self._json(400, {"error": "object required"})
            return
        self._json(200, classify(ticket))


def main() -> None:
    print("=" * 56)
    print("  BorTex Reto 01 · workdir =", HERE)
    print("  POST http://127.0.0.1:%s/webhook/triage" % PORT)
    print("  Bind mount: equipo/app → /app")
    print("=" * 56)
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
