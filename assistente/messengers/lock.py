"""Per-profile file lock: prevents two processes from opening the same session at once.

Playwright's Chromium does not lock the user-data-dir. Without this, the MCP server and the
configurator (or the CLI) could open the same profile together and corrupt the WhatsApp session.
The operating system releases the lock by itself if the process dies.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .errors import PerfilEmUso


class TravaPerfil:
    def __init__(self, caminho: Path, servico: str) -> None:
        self.caminho = caminho
        self.servico = servico
        self._fd: int | None = None

    def adquirir(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.caminho, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise PerfilEmUso(
                f"O {self.servico} já está aberto por outro programa (uma conversa com o Nyx, "
                f"o Painel do Nyx ou um terminal). Termine o outro e tente de novo."
            ) from None
        self._fd = fd

    def soltar(self) -> None:
        if self._fd is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt
                os.lseek(self._fd, 0, 0)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)
            self._fd = None
