"""Reto 01 HTTP entrypoint.

WORK ONLY IN equipo/app/  (the pull request folder).
Bind-mounted as /app. Changing harness files is a failed PR.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "0.0.0.0"
PORT = 8080


N8N_WEBHOOK = os.getenv("N8N_WEBHOOK", "http://n8n:5678/webhook/triage")
# The bench gives up at 15 s; answer degraded before that instead of timing out.
N8N_TIMEOUT = float(os.getenv("N8N_TIMEOUT", "12"))
# Kevin's priorities (Spanish, as stored in Postgres) -> the bench contract.
PRIORITY = {"critico": "critical", "alto": "high", "normal": "medium", "bajo": "low"}

# shortcut: in-memory dedup by exact message text, lost on restart; move to Postgres if it must survive one.
_seen: dict[str, dict] = {}
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def _key(ticket: dict) -> str:
    return " ".join(str(ticket.get("message", "")).casefold().split())


def _ask_n8n(ticket: dict) -> dict:
    req = urllib.request.Request(
        N8N_WEBHOOK,
        data=json.dumps(ticket).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=N8N_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def classify(ticket: dict, ask=_ask_n8n) -> dict:
    """n8n + Ollama classify; this layer only dedups, maps the contract and degrades."""
    key = _key(ticket)
    with _guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # a burst of the same message waits for the first answer instead of hitting the LLM
        if key in _seen:
            first = _seen[key]
            return {**first, "id": ticket.get("id"), "duplicate": True, "duplicate_of": first["id"], "source": "dedup"}
        try:
            out = ask(ticket)
            priority = PRIORITY[out["prioridad"]]
        except Exception as exc:  # timeout, n8n down, bad payload
            return {
                "id": ticket.get("id"),
                "priority": "medium",
                "predicted_priority": "medium",
                "source": "fallback",
                "degraded": True,
                "reason": "n8n/LLM unavailable: %s" % type(exc).__name__,
            }
        result = {
            "id": ticket.get("id"),
            "priority": priority,
            "predicted_priority": priority,
            "category": out.get("categoria"),
            "case_id": out.get("caso_id"),
            "source": "llm" if out.get("origen") == "llm" else "n8n_sin_ia",
            "degraded": out.get("origen") != "llm",
            "reason": out.get("motivo"),
            "duplicate": False,
        }
        _seen[key] = result
        return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        sys_stdout = __import__("sys").stdout
        sys_stdout.write("triage %s\n" % (fmt % args))

    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/", "/health"}:
            self._json(200, {"ok": True, "service": "bortex-triage", "workdir": str(HERE)})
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
