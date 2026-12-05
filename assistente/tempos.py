"""Registra o horário de cada etapa em tempos.jsonl (acumula entre conversas)."""
import json
import time
from pathlib import Path

import estado

ARQUIVO = Path(__file__).resolve().parent / "tempos.jsonl"
ativo = False             # ligado só na conversa real, não nos testes


def marcar(evento, **dados):
    if not ativo:
        return
    try:
        estado.conversa.evento(evento)      # a carinha na tela segue os mesmos eventos
    except Exception:
        pass
    try:
        with ARQUIVO.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps({"t": round(time.time(), 3), "e": evento, **dados},
                                   ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass              # medir nunca pode derrubar a conversa
