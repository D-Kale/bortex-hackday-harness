"""Gestión automática del túnel HTTPS con Cloudflare Tunnel (cloudflared)."""

from __future__ import annotations

import asyncio
import re
import shutil
import socket
import subprocess
import threading
from typing import Awaitable, Callable

from app.config.settings import ENABLE_TUNNEL, PORT, PUBLIC_URL_OVERRIDE

URL_PATTERN = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


class CloudflareTunnelService:
    def __init__(
        self,
        *,
        on_url_ready: Callable[[str | None, str], Awaitable[None]],
    ) -> None:
        self._on_url_ready = on_url_ready
        self._proc: subprocess.Popen[str] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.public_url: str | None = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

        if PUBLIC_URL_OVERRIDE:
            self.public_url = PUBLIC_URL_OVERRIDE.rstrip("/")
            self._emit(self.public_url, "active")
            return

        if not ENABLE_TUNNEL:
            self._emit(None, "disabled")
            return

        binary = shutil.which("cloudflared")
        if not binary:
            print("[REBORN][Tunnel] cloudflared no encontrado en PATH. Usando URL local.")
            self._emit(None, "unavailable")
            return

        cmd = [binary, "tunnel", "--url", f"http://127.0.0.1:{PORT}", "--no-autoupdate", "--protocol", "http2"]
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except Exception as exc:
            print(f"[REBORN][Tunnel] Error al iniciar cloudflared: {exc}")
            self._emit(None, "error")
            return

        thread = threading.Thread(target=self._watch_output, daemon=True)
        thread.start()

    def _emit(self, url: str | None, status: str) -> None:
        if self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self._on_url_ready(url, status), self._loop)

    def _watch_output(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        found = False
        for line in self._proc.stdout:
            match = URL_PATTERN.search(line)
            if match and not found:
                found = True
                self.public_url = match.group(0)
                print(f"[REBORN][Tunnel] URL pública lista: {self.public_url}/cam")
                self._emit(self.public_url, "active")
        if not found:
            self._emit(None, "stopped")

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self._proc = None
