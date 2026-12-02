"""Trava de arquivo por perfil: impede dois processos de abrirem a mesma sessão ao mesmo tempo.

O Chromium do Playwright não trava o user-data-dir. Sem isto, o servidor MCP e o configurador
(ou a CLI) podiam abrir o mesmo perfil juntos e corromper a sessão do WhatsApp.
O sistema operacional solta a trava sozinho se o processo morrer.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .erros import PerfilEmUso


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
                f"o configurar-mensagens ou um terminal). Termine o outro e tente de novo."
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
