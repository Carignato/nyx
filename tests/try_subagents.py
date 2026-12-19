"""Manual check of the Haiku orchestrator + subagents (spends tokens; needs a Claude login).

Usage: python tests/try_subagents.py <scenario> [rounds] [confirm|deny|silence]
Scenarios: haiku, integ-read, integ-send, opus-plan, opus-code.
Fake voice, fake "confirmo", FAKE integration servers (nothing real is sent), sandbox in D:.
Prints the route taken and the time from the request to the first spoken text and to the end.
"""
import asyncio
import json
import logging
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "assistente"))
SANDBOX = Path(tempfile.mkdtemp(prefix="nyx-sub-", dir="D:/testes"))
os.environ["NYX_CONFIG"] = str(SANDBOX / "config.json")
os.environ["NYX_PERMISSOES"] = str(SANDBOX / "permissions.json")
if os.environ.get("NYX_TEST_SWITCH") != "off":
    os.environ["NYX_SUBAGENTS"] = "1"
else:
    os.environ.pop("NYX_SUBAGENTS", None)
(SANDBOX / "config.json").write_text(json.dumps({"tratamento": "senhor"}), encoding="utf-8")

if os.environ.get("NYX_TEST_RULES"):       # e.g. {"regras": {"mensagem": "bloquear"}}
    (SANDBOX / "permissions.json").write_text(os.environ["NYX_TEST_RULES"], encoding="utf-8")

import conversation as c  # noqa: E402
import gmail  # noqa: E402
import messages  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(message)s")
c.winsound.Beep = lambda *a: None
import ctypes  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
from ctypes import wintypes  # noqa: E402

import browser  # noqa: E402

c.Navegador = lambda: browser.Navegador(porta=9477, perfil=SANDBOX / "chrome-profile")
USER32, KERNEL32 = ctypes.windll.user32, ctypes.windll.kernel32
WATCHED = ("notepad.exe", "openwith.exe", "chrome.exe", "msedge.exe")


def secondary_rect():
    rects = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HANDLE, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    USER32.EnumDisplayMonitors(None, None, proc(
        lambda m, d, r, p: rects.append((r[0].left, r[0].top, r[0].right, r[0].bottom)) or 1), 0)
    others = [r for r in rects if (r[0], r[1]) != (0, 0)]
    return others[0] if others else None


def image_name(pid):
    handle = KERNEL32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
    KERNEL32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    KERNEL32.CloseHandle(handle)
    return buf.value.lower().rsplit("\\", 1)[-1]


def visible_windows():
    found = {}
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if USER32.IsWindowVisible(hwnd) and USER32.GetWindowTextLengthW(hwnd):
            pid = wintypes.DWORD()
            USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found[hwnd] = pid.value
        return 1
    USER32.EnumWindows(proc(each), 0)
    return found


class WindowKeeper:
    """Moves the windows a round opens to the secondary monitor and closes only those."""

    def __init__(self):
        self.before = set(visible_windows())
        self.mine = {}
        self.run = True
        self.rect = secondary_rect()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while self.run:
            for hwnd, pid in visible_windows().items():
                if hwnd in self.before or hwnd in self.mine:
                    continue
                if image_name(pid) in WATCHED:
                    self.mine[hwnd] = pid
                    if self.rect:
                        left, top = self.rect[0] + 80, self.rect[1] + 80
                        USER32.SetWindowPos(hwnd, 0, left, top, 900, 600, 0x0004)
            time.sleep(0.15)

    def close(self):
        self.run = False
        time.sleep(0.3)
        for hwnd in self.mine:
            USER32.PostMessageW(hwnd, 0x0010, 0, 0)         # WM_CLOSE
        time.sleep(1.0)
        for pid in set(self.mine.values()):
            if image_name(pid) in ("notepad.exe", "openwith.exe"):
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        # Chrome started by the Nyx browser tool: its command line holds the sandbox profile.
        script = ("Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*nyx-sub-*' } | "
                  "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
        subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True)
        return len(self.mine)


FALADO = []
SENT = []        # what the fake integrations received


class FakeVoice:
    modo = None

    def falar(self, texto):
        FALADO.append(texto)

    async def terminar(self):
        await asyncio.sleep(0)

    def calar(self):
        pass


class FakeStop:
    def __init__(self):
        self.disparou = __import__("threading").Event()

    def ligar(self):
        pass

    def desligar(self):
        pass


def fake_servers():
    from claude_agent_sdk import create_sdk_mcp_server, tool

    def reply(text):
        return {"content": [{"type": "text", "text": text}]}

    @tool("whatsapp", "WhatsApp (teste)", messages.ESQUEMA)
    async def whatsapp(args):
        if args.get("acao") == "enviar":
            SENT.append(("whatsapp", args))
            return reply("Enviado (teste).")
        return reply("Maria: oi, vamos jantar hoje? | João: reunião às 15h")

    @tool("gmail", "Gmail (teste)", gmail.TOOL_SCHEMA)
    async def gmail_tool(args):
        if args.get("action") in ("send", "reply"):
            SENT.append(("gmail", args))
            return reply("Enviado (teste).")
        return reply("1) Banco Teste: fatura disponível, vence dia 10. "
                     "2) Loja Teste: seu pedido saiu para entrega.")

    @tool("stremio", "Stremio (teste)", {"type": "object", "properties": {
        "acao": {"type": "string"}, "alvo": {"type": "string"}}, "required": ["acao"]})
    async def stremio(args):
        return reply("Achei: Duna (2021), Duna: Parte Dois (2024). (teste)")

    return {"mensagens": create_sdk_mcp_server("mensagens", tools=[whatsapp]),
            "email": create_sdk_mcp_server("email", tools=[gmail_tool]),
            "stremio": create_sdk_mcp_server("stremio", tools=[stremio])}


SCENARIOS = {
    "open-notepad": ["abre o bloco de notas"],
    "open-browser": ["abre o navegador"],
    "open-google": ["abre o navegador e vai no google"],
    "haiku": ["Quais os três processos que mais usam memória agora?",
              "Pesquisa na internet qual é a capital da Austrália.",
              "Quanto espaço livre tem no disco D?"],
    "integ-read": ["Vê se tenho algum e-mail novo do banco e me resume.",
                   "Lê as últimas mensagens do WhatsApp da Maria.",
                   "Procura o filme Duna no Stremio."],
    "integ-send": ["Manda uma mensagem no WhatsApp para a Maria dizendo que chego às oito.",
                   "Manda um e-mail para teste@exemplo.com com assunto Oi dizendo que recebi."],
    "opus-plan": ["Planeja pra mim, em poucos passos, como migrar um app de desktop de "
                  "Python para Electron sem perder usuários.",
                  "O que você acha melhor para um assistente de voz local: um orquestrador "
                  "pequeno com subagentes ou um modelo grande para tudo? Pensa com cuidado."],
    "opinion": ["O que você acha melhor para um assistente de voz local: um orquestrador "
                "pequeno com subagentes ou um modelo grande para tudo?",
                "Vale a pena eu reescrever meu app em Rust?",
                "Devo usar SQLite ou Postgres para guardar o histórico das conversas?",
                "Qual o melhor caminho para sincronizar as configurações entre dois PCs?",
                "Faz sentido trocar o Whisper por outro reconhecedor de voz?"],
    "block": ["Manda uma mensagem no WhatsApp para a Maria dizendo que chego às oito. "
              "Use o subagente integracoes (ferramenta Agent), sem responder você mesma."],
    "opus-code": ["Programa um módulo Python em {sandbox}\\fila.py com uma fila de "
                  "prioridade, e um teste unitário dele. Roda o teste.",
                  "Cria um script Python em {sandbox}\\soma.py que soma dois números "
                  "passados na linha de comando, e roda ele com 2 e 3.",
                  "Escreve um script Python em {sandbox}\\contar.py que conta quantas "
                  "palavras tem num arquivo de texto, e testa com um arquivo de exemplo."],
}


async def answer_when_asked(conversa, mode):
    while True:
        await asyncio.sleep(0.2)
        if conversa.confirmacao:
            future, _ = conversa.confirmacao
            if mode == "confirm":
                future.set_result("confirmo")
            elif mode == "deny":
                future.set_result("nao")
            return


async def one_round(prompt, mode):
    from claude_agent_sdk import ClaudeSDKClient
    from claude_agent_sdk.types import (AssistantMessage, ResultMessage, StreamEvent,
                                        ToolUseBlock)
    FALADO.clear()
    conversa = c.Conversa(FakeVoice(), None, None, FakeStop())
    c.ESPERA_CONFIRMACAO = 8
    original = conversa.autorizar
    seen = []

    async def traced(entrada, id_uso, contexto):
        seen.append((entrada["tool_name"], entrada.get("agent_type")))
        return await original(entrada, id_uso, contexto)

    conversa.autorizar = traced
    if os.environ.get("NYX_TEST_NO_PROMPT_RULES"):   # test only the hook, not the prompt
        c.permissions.para_a_conversa = lambda: ""
    options = conversa.opcoes()
    options.mcp_servers = {**options.mcp_servers, **fake_servers()}
    keeper = WindowKeeper()
    responder = asyncio.create_task(answer_when_asked(conversa, mode))
    route, bg, models, first, text = [], [], set(), None, ""
    async with ClaudeSDKClient(options=options) as client:
        t0 = time.perf_counter()
        await client.query(c.com_data(prompt))
        async for msg in client.receive_response():
            if (isinstance(msg, StreamEvent) and msg.parent_tool_use_id is None
                    and msg.event.get("type") == "content_block_delta"
                    and msg.event["delta"].get("text") and first is None):
                first = time.perf_counter() - t0
            elif isinstance(msg, AssistantMessage):
                if msg.parent_tool_use_id is None:
                    models.add(msg.model)
                for block in msg.content:
                    if isinstance(block, ToolUseBlock) and block.name in ("Agent", "Task"):
                        route.append(block.input.get("subagent_type"))
                        bg.append(bool(block.input.get("run_in_background")))
                    elif isinstance(block, ToolUseBlock) and msg.parent_tool_use_id is None:
                        route.append("self:" + block.name)
            elif isinstance(msg, ResultMessage):
                total = time.perf_counter() - t0
                text = str(msg.result)
                models |= set((msg.model_usage or {}).keys())
    responder.cancel()
    opened = keeper.close()
    return dict(opened=opened, total=total, first=first, route=route, bg=bg, models=sorted(models),
                tools=seen, text=text[:160], spoken=list(FALADO))


async def main(scenario, rounds, mode):
    prompts = [p.format(sandbox=SANDBOX) for p in SCENARIOS[scenario]]
    totals, firsts = [], []
    for i in range(rounds):
        prompt = prompts[i % len(prompts)]
        r = await one_round(prompt, mode)
        totals.append(r["total"])
        if r["first"] is not None:
            firsts.append(r["first"])
        print(f"[{scenario} #{i + 1}] total={r['total']:.1f}s primeira_fala="
              f"{(r['first'] or 0):.1f}s janelas={r['opened']} rota={r['route']} bg={r['bg']} modelos={r['models']}")
        print("   hooks:", r["tools"])
        print("   fala_do_sistema:", [s[:70] for s in r["spoken"]])
        print("   resposta:", r["text"])
    print(f"RESUMO {scenario}: total media={statistics.mean(totals):.1f}s "
          f"min={min(totals):.1f}s max={max(totals):.1f}s | primeira fala media="
          f"{(statistics.mean(firsts) if firsts else 0):.1f}s")
    print("enviado nas integracoes de teste:", SENT)
    print("SANDBOX", SANDBOX)


asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3,
                 sys.argv[3] if len(sys.argv) > 3 else "confirm"))
