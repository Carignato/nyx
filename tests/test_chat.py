"""Tests the text chat without Claude or network: password lockout, confirmation routing,
"pare", voice priority and the history. Uses a test password, never the real one."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

PASTA = Path(tempfile.mkdtemp(prefix="nyx-chat-"))
os.environ.update(NYX_CHAT_PORT="18768", NYX_CHAT_SECRET=str(PASTA / "secret.json"),
                  NYX_ESTADO=str(PASTA / "state.txt"), NYX_PERMISSOES=str(PASTA / "perm.json"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import password  # noqa: E402

SENHA = PASTA / "password.json"
password.gravar("abacaxi azul", arquivo=SENHA)
password.configurada.__defaults__ = (SENHA,)
password.confere.__defaults__ = (SENHA,)

import chat_server  # noqa: E402

falhas = 0


def confere(nome, obtido, esperado):
    global falhas
    ok = obtido == esperado
    falhas += not ok
    print(("ok   " if ok else "FALHA"), nome, "" if ok else f"-> {obtido!r} (esperado {esperado!r})")


async def principal():
    chat = chat_server.Chat()
    chat.warm = lambda: None                      # no Claude session in this test

    confere("celular começa trancado", chat.is_unlocked("phone"), False)
    confere("PC com senha começa trancado", chat.is_unlocked("pc:x"), False)
    r = await chat.unlock("phone", "errada")
    confere("senha errada", r["error"].startswith("Senha incorreta. Restam 2"), True)
    await chat.unlock("phone", "errada")
    r = await chat.unlock("phone", "errada")
    confere("3 erros bloqueiam", "Bloqueado" in r["error"], True)
    r = await chat.unlock("phone", "abacaxi azul")
    confere("bloqueado mesmo com a senha certa", r["ok"], False)
    chat.failures.clear()
    r = await chat.unlock("phone", "Abacaxi, azul!")
    confere("senha certa (como falada)", (r["ok"], chat.is_unlocked("phone")), (True, True))
    confere("PC continua trancado", chat.is_unlocked("pc:x"), False)
    chat.unlocked["phone"] = 0
    confere("tranca de novo depois do prazo", chat.is_unlocked("phone"), False)
    confere("senha fora do histórico", any("abacaxi" in e["text"].lower()
                                            for e in chat.hub.events), False)

    chat.unlocked["phone"] = 9e12
    chat.send("phone", "oi Nyx")
    confere("mensagem vai para a fila", chat.queue.qsize(), 1)
    confere("histórico", [(e["kind"], e["text"], e.get("origin")) for e in chat.hub.events],
            [("user", "oi Nyx", "celular")])

    resposta = asyncio.get_running_loop().create_future()
    chat.conversa.confirmacao = (resposta, 0)
    chat.send("phone", "confirmo")
    confere("resposta à confirmação não vai para a fila", (resposta.result(), chat.queue.qsize()),
            ("confirmo", 1))
    chat.conversa.confirmacao = None

    chat.send("phone", "pare")
    confere("pare trava as ferramentas e esvazia a fila",
            (chat.conversa.interruptor.disparou.is_set(), chat.queue.qsize()), (True, 0))

    (PASTA / "state.txt").write_text("ouvindo", encoding="ascii")
    confere("voz em conversa", chat_server.voice_state() in chat_server.VOICE_FREE, False)
    (PASTA / "state.txt").write_text("pausada", encoding="ascii")
    confere("voz pausada libera o chat", chat_server.voice_state() in chat_server.VOICE_FREE, True)

    voz = chat.conversa.voz
    voz.falar("Um momento.")
    voz.falar("Excluir o arquivo x. Posso fazer? Diga confirmo.")
    confere("texto da confirmação no chat", chat.hub.events[-1]["text"],
            "Excluir o arquivo x. Posso fazer? Toque em Confirmo ou escreva confirmo.")
    confere("'Um momento' vira status", chat.hub.events[-2]["kind"], "status")

    depois = chat.hub.next - 1
    tarefa = asyncio.ensure_future(chat.hub.since(depois, 5))
    await asyncio.sleep(0.1)
    chat.hub.add("nyx", "pronto")
    confere("espera longa acorda com evento novo", [e["text"] for e in await tarefa], ["pronto"])


asyncio.run(principal())
print("\n" + ("Tudo certo." if not falhas else f"{falhas} falha(s)."))
sys.exit(1 if falhas else 0)
