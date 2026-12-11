"""Reto 01 HTTP entrypoint.

WORK ONLY IN equipo/app/  (the pull request folder).
Bind-mounted as /app. Changing harness files is a failed PR.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "0.0.0.0"
PORT = 8080


def classify(ticket: dict) -> dict:
    """Replace with regex, classical NLP, or a documented hybrid."""
    return {
        "id": ticket.get("id"),
        "priority": "unclassified",
        "predicted_priority": "unclassified",
        "category": ticket.get("category", "unknown"),
        "source": "stub",
        "degraded": True,
        "reason": "Replace classify() — stub is not a solution",
    }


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
