"""Records the time of each step in timings.jsonl (accumulates across conversations)."""
import json
import time
from pathlib import Path

import state

ARQUIVO = Path(__file__).resolve().parent / "timings.jsonl"
ativo = False             # on only in the real conversation, not in tests


def marcar(evento, **dados):
    if not ativo:
        return
    try:
        state.conversa.evento(evento, dados)      # a carinha na tela segue os mesmos eventos
    except Exception:
        pass
    try:
        with ARQUIVO.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps({"t": round(time.time(), 3), "e": evento, **dados},
                                   ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass              # measuring must never take the conversation down
