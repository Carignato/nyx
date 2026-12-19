"""Manual check: "Pare Nyx" while a subagent is running (spends tokens; needs a Claude login).

Usage: python tests/try_stop.py codigo|raciocinio [rounds] [fix]
Uses the real Conversa.responder() and the real _vigiar() watcher: the stop is injected by
setting interruptor.disparou, the same event the microphone listener sets.
Everything happens in a sandbox in D:\\testes; fake voice; no windows are opened.
"""
import asyncio
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "assistente"))
SANDBOX = Path(tempfile.mkdtemp(prefix="nyx-stop-", dir="D:/testes"))
os.environ["NYX_CONFIG"] = str(SANDBOX / "config.json")
os.environ["NYX_PERMISSOES"] = str(SANDBOX / "permissions.json")
os.environ["NYX_SUBAGENTS"] = "1"
(SANDBOX / "config.json").write_text(json.dumps({"tratamento": "senhor"}), encoding="utf-8")

import conversation as c  # noqa: E402
import browser  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(message)s")
c.winsound.Beep = lambda *a: None
c.Navegador = lambda: browser.Navegador(porta=9478, perfil=SANDBOX / "chrome-profile")
T0 = [0.0]
EVENTS = []          # (seconds since the stop, text)
STOP_AT = [None]


def now():
    return time.perf_counter()


def since_stop():
    return None if STOP_AT[0] is None else now() - STOP_AT[0]


class FakeVoice:
    modo = None
    usuario_en = False

    def __init__(self):
        self.silenced_at = None
        self.spoken = []

    def falar(self, texto):
        self.spoken.append((since_stop(), texto))

    async def terminar(self):
        await asyncio.sleep(0)

    def calar(self):
        if self.silenced_at is None:
            self.silenced_at = since_stop()


class FakeEars:
    idioma = "pt"
    preferred = "pt"


class FakeStop:
    def __init__(self):
        self.disparou = __import__("threading").Event()

    def ligar(self):
        pass

    def desligar(self):
        pass


class Spy:
    """Wraps the SDK client: records every message type and the time it arrives."""

    def __init__(self, client):
        self.client = client

    def __getattr__(self, name):
        return getattr(self.client, name)

    async def receive_response(self):
        async for msg in self.client.receive_response():
            kind = type(msg).__name__
            if kind not in ("StreamEvent",):
                EVENTS.append((since_stop(), "msg " + kind + " " + str(
                    getattr(msg, "subtype", ""))))
            yield msg


PROMPTS = {
    "codigo": ("Delegue ao subagente 'codigo' (ferramenta Agent, primeiro plano): criar em "
               "{out} trinta arquivos de texto arquivo_01.txt até arquivo_30.txt, UM POR "
               "CHAMADA da ferramenta Write, cada um com três linhas de texto sobre um "
               "animal diferente. Não use PowerShell para criar vários de uma vez."),
    "raciocinio": ("Planeja com muito cuidado, em detalhes, como migrar um app de desktop de "
                   "Python para Electron sem perder usuários. Pesquise na web pelo menos "
                   "cinco fontes diferentes antes de responder, uma busca por vez."),
}


def count_files(out):
    return len(list(out.glob("arquivo_*.txt"))) if out.exists() else 0


async def one_round(kind, fix):
    from claude_agent_sdk import ClaudeSDKClient
    out = SANDBOX / f"out_{int(time.time())}"
    out.mkdir()
    EVENTS.clear()
    STOP_AT[0] = None
    voz = FakeVoice()
    conversa = c.Conversa(voz, None, FakeEars(), FakeStop())
    c.ESPERA_CONFIRMACAO = 5
    original = conversa.autorizar
    calls = []

    async def traced(entrada, id_uso, contexto):
        answer = await original(entrada, id_uso, contexto)
        decision = answer["hookSpecificOutput"]["permissionDecision"]
        calls.append((since_stop(), entrada["tool_name"], entrada.get("agent_type"), decision))
        return answer

    conversa.autorizar = traced
    options = conversa.opcoes()
    result = {}
    async with ClaudeSDKClient(options=options) as raw:
        client = Spy(raw)
        T0[0] = now()
        task = asyncio.create_task(conversa.responder(client, PROMPTS[kind].format(out=out)))
        # Wait until the subagent is really working, then 5 s more.
        while not any(a for _, _, a, _ in calls) and not task.done():
            await asyncio.sleep(0.1)
        await asyncio.sleep(5)
        if task.done():
            result["error"] = "terminou antes do pare"
            return result
        files_before = count_files(out)
        STOP_AT[0] = now()
        conversa.interruptor.disparou.set()       # "Pare Nyx"
        await asyncio.wait_for(asyncio.shield(task), 120)
        result["return_s"] = since_stop()
        result["voice_cut_s"] = voz.silenced_at
        result["files_at_stop"], result["files_at_return"] = files_before, count_files(out)
        # Keep watching, with the stop still active: does anything keep running?
        await asyncio.sleep(25)
        result["files_after_25s"] = count_files(out)
        result["calls_after_stop"] = [(round(t, 1), n, a, d) for t, n, a, d in calls
                                      if t is not None and t >= 0]
        result["events_after_stop"] = [(round(t, 1), e) for t, e in EVENTS
                                       if t is not None and t >= 0]
        # Next utterance: is the session usable?
        t1 = now()
        conversa.voz.spoken.clear()
        await asyncio.wait_for(conversa.responder(client, "Quanto é dois mais dois?"), 90)
        result["next_s"] = now() - t1
        result["next_spoken"] = [s for _, s in conversa.voz.spoken][:3]
        late = [(round(t, 1), n, a, d) for t, n, a, d in calls if t is not None and t > 25]
        result["calls_during_next"] = late
    return result


async def main(kind, rounds, fix):
    for i in range(rounds):
        r = await one_round(kind, fix)
        print(f"[{kind} #{i + 1}]", json.dumps(r, ensure_ascii=False, default=str))
    print("SANDBOX", SANDBOX)


asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3,
                 len(sys.argv) > 3 and sys.argv[3] == "fix"))
