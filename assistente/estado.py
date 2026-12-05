"""Escreve o estado da Nyx em estado.txt (pasta Nyx em LOCALAPPDATA), para a carinha na tela.

Estados: dormindo, acordando, ouvindo, pensando, trabalhando, falando, erro.
Só a carinha (Nyx-Carinha.exe) lê esse arquivo; errar aqui nunca pode derrubar a conversa.
"""
import os
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_ESTADO") or
               Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "estado.txt")
_atual = None


def definir(nome):
    global _atual
    if nome == _atual:
        return
    _atual = nome
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(nome, encoding="ascii")
        os.replace(temporario, ARQUIVO)
    except OSError:
        pass


class Conversa:
    """Traduz os eventos de tempos.marcar no estado da carinha."""

    def __init__(self):
        self.falando = 0              # trechos de som tocando agora
        self.pendente = False         # pedido enviado, resposta ainda não terminou

    def evento(self, nome):
        if nome == "conversa":
            definir("acordando")
        elif nome == "pronto_para_ouvir":
            self.falando = 0
            definir("ouvindo")
        elif nome in ("enviado", "fala_fim", "fala_durante"):
            self.pendente = nome == "enviado" or self.pendente
            if not self.falando:
                definir("pensando")
        elif nome == "ferramenta_pedida":
            if not self.falando:
                definir("trabalhando")
        elif nome == "ferramenta_fim":
            if not self.falando:
                definir("pensando")
        elif nome == "som_inicio":
            self.falando += 1
            definir("falando")
        elif nome == "som_fim":
            self.falando = max(0, self.falando - 1)
            if not self.falando:
                definir("pensando" if self.pendente else "ouvindo")
        elif nome == "resposta_fim":
            self.pendente = False
            if not self.falando:
                definir("ouvindo")


conversa = Conversa()
