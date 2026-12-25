"""AI engine (Claude or NVIDIA): settings, translator and a whole conversation turn.
No network and no key: NVIDIA is a fake server on this PC. The last part runs the real
claude.exe of the Agent SDK against the translator, so tools and confirmation are the real ones."""
import asyncio
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PASTA = Path(tempfile.mkdtemp(prefix="nyx-ai-"))
# Everything Nyx and Claude Code keep goes to a temporary folder: the real user is not touched.
os.environ.update(LOCALAPPDATA=str(PASTA), CLAUDE_CONFIG_DIR=str(PASTA / "claude"),
                  NYX_ESTADO=str(PASTA / "state.txt"), NYX_PERMISSOES=str(PASTA / "perm.json"),
                  NYX_AI_ENGINE=str(PASTA / "ai_engine.json"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import ai_engine  # noqa: E402
import nvidia_proxy  # noqa: E402

KEY = "nvapi-test-0123456789abcdefghij"
falhas = 0


def confere(nome, obtido, esperado=True):
    global falhas
    ok = obtido == esperado
    falhas += not ok
    print(("ok   " if ok else "FALHA"), nome, "" if ok else f"-> {obtido!r} (esperado {esperado!r})")


def recusa(nome, funcao):
    try:
        funcao()
    except ai_engine.EngineError:
        confere(nome, True)
    else:
        confere(nome, False)


# ---------- settings ----------
confere("sem arquivo: Claude", ai_engine.load()["engine"], "claude")
confere("Claude não muda o ambiente", ai_engine.sdk_env(), {})
recusa("NVIDIA sem chave é recusada", lambda: ai_engine.save("nvidia"))
recusa("chave com espaço é recusada", lambda: ai_engine.save("nvidia", key="nvapi abc def ghi jkl mno"))
recusa("modelo inválido é recusado", lambda: ai_engine.save("nvidia", "x y", KEY))
recusa("motor desconhecido é recusado", lambda: ai_engine.save("outro"))
ai_engine.save("nvidia", "", KEY)
confere("modelo padrão", ai_engine.load()["model"], ai_engine.DEFAULT_MODEL)
confere("chave não fica em texto puro", KEY in ai_engine.FILE.read_text(encoding="utf-8"), False)
confere("chave volta inteira", ai_engine.api_key(), KEY)
ai_engine.save("claude")
confere("voltar ao Claude guarda a chave", ai_engine.api_key(), KEY)
ai_engine.save("nvidia", "nvidia/outro-modelo")
confere("ID do modelo é configurável", ai_engine.load()["model"], "nvidia/outro-modelo")
ai_engine.save("claude", forget_key=True)
confere("esquecer a chave", ai_engine.api_key(), "")
ai_engine.FILE.write_text("{quebrado", encoding="utf-8")
confere("arquivo quebrado: Claude", ai_engine.load()["engine"], "claude")

# ---------- translation ----------
pedido, nomes = nvidia_proxy.translate({
    "model": "claude-haiku", "max_tokens": 32000,
    "system": [{"type": "text", "text": "You are a Claude agent, built on the Agent SDK."},
               {"type": "text", "text": "Seu nome é Nyx."}],
    "messages": [
        {"role": "user", "content": "abre"},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "hum"},
                                          {"type": "tool_use", "id": "t1", "name": "mcp__ps__powershell",
                                           "input": {"command": "dir"}}]},
        {"role": "user", "content": [{"type": "text", "text": "depois"},
                                     {"type": "tool_result", "tool_use_id": "t1", "content": [
                                         {"type": "text", "text": "feito"},
                                         {"type": "image", "source": {}}]}]}],
    "tools": [{"name": "mcp__ps__powershell", "description": "d", "input_schema": {"type": "object"}},
              {"type": "web_search_20250305", "name": "web_search"},
              {"name": "mcp__" + "x" * 80, "input_schema": {"type": "object"}}],
}, "nvidia/m")
confere("modelo escolhido no painel", pedido["model"], "nvidia/m")
confere("sem a identidade do Claude", pedido["messages"][0],
        {"role": "system", "content": "Seu nome é Nyx."})
confere("ordem: chamada, resultado, texto", [m["role"] for m in pedido["messages"][1:]],
        ["user", "assistant", "tool", "user"])
confere("imagem vira aviso", nvidia_proxy.NO_IMAGE in pedido["messages"][3]["content"])
confere("busca do servidor fica de fora", len(pedido["tools"]), 2)
confere("nome longo encurtado", len(pedido["tools"][1]["function"]["name"]) <= 64)
confere("nome original volta", "mcp__" + "x" * 80 in nomes.values())
confere("limite de saída", pedido["max_tokens"], nvidia_proxy.MAX_OUTPUT)
confere("sem raciocínio por padrão", pedido["chat_template_kwargs"], {"enable_thinking": False})


def sse(*deltas, finish="stop"):
    linhas = [f"data: {json.dumps({'choices': [{'delta': d}]})}\n".encode() for d in deltas]
    linhas.append(f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': finish}]})}\n".encode())
    linhas.append(b'data: {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 3}}\n')
    return linhas + [b"data: [DONE]\n"]


m = nvidia_proxy.collect(nvidia_proxy.events(sse(
    {"reasoning_content": "segredo"}, {"content": "<thi"}, {"content": "nk>pensando</th"},
    {"content": "ink>Pronto, "}, {"content": "a < b."}), "m", {}))
confere("raciocínio nunca é falado", m["content"], [{"type": "text", "text": "Pronto, a < b."}])
confere("uso de tokens", (m["usage"]["input_tokens"], m["usage"]["output_tokens"]), (9, 3))
for nome, linhas in (("resposta cortada é erro", [b'data: {"choices":[{"delta":{"content":"a"}}]}\n']),
                     ("ferramenta pela metade é erro", sse({"tool_calls": [{"index": 0, "function": {
                         "name": "f", "arguments": '{"a":'}}]}, finish="tool_calls"))):
    try:
        nvidia_proxy.collect(nvidia_proxy.events(linhas, "m", {}))
        confere(nome, False)
    except ValueError:
        confere(nome, True)


# ---------- fake NVIDIA and the translator over HTTP ----------
class Falsa(BaseHTTPRequestHandler):
    recebidos, respostas, status = [], [], 200

    def log_message(self, *args):
        pass

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Falsa.recebidos.append((self.headers["Authorization"], corpo))
        self.send_response(Falsa.status)
        self.end_headers()
        if Falsa.status == 200:
            resposta = Falsa.respostas.pop(0) if Falsa.respostas else sse({"content": "Certo."})
            self.wfile.write(b"".join(resposta))


servidor = ThreadingHTTPServer(("127.0.0.1", 0), Falsa)
threading.Thread(target=servidor.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{servidor.server_address[1]}/v1"
nvidia_proxy.UPSTREAM = BASE
ai_engine.save("nvidia", "", KEY)
ambiente = ai_engine.sdk_env()
confere("claude.exe recebe só o token local", KEY in json.dumps(ambiente), False)


def chamar(token, stream=False):
    req = urllib.request.Request(
        ambiente["ANTHROPIC_BASE_URL"] + "/v1/messages?beta=true",
        json.dumps({"model": "x", "stream": stream, "messages": [{"role": "user", "content": "oi"}]}).encode(),
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


confere("sem o token local: 401", chamar("errado")[0], 401)
confere("nada foi para a NVIDIA", Falsa.recebidos, [])
status, texto = chamar(ambiente["ANTHROPIC_AUTH_TOKEN"])
confere("resposta completa", (status, json.loads(texto)["content"][0]["text"]), (200, "Certo."))
confere("chave só vai para a NVIDIA", Falsa.recebidos[-1][0], "Bearer " + KEY)
confere("resposta em fluxo", "event: message_stop" in chamar(ambiente["ANTHROPIC_AUTH_TOKEN"], True)[1])
for codigo in (429, 404):
    Falsa.status = codigo
    confere(f"erro {codigo} repassado", chamar(ambiente["ANTHROPIC_AUTH_TOKEN"], True)[0], codigo)
    confere(f"erro {codigo} lembrado", nvidia_proxy.last_status, codigo)
Falsa.status = 404
confere("teste do painel explica o 404", "não tem acesso" in ai_engine.check(base_url=BASE)[1])
Falsa.status = 200
confere("teste do painel: funciona", ai_engine.check(base_url=BASE)[0])


# ---------- a whole turn: Conversa + real claude.exe + fake NVIDIA ----------
def chamada(nome, argumentos):
    return sse({"tool_calls": [{"index": 0, "id": "call_" + str(len(argumentos["command"])),
                                "function": {"name": nome, "arguments": json.dumps({"description": "teste", **argumentos})}}]},
               finish="tool_calls")


async def conversa_inteira():
    import conversation as c

    class Voz:
        modo, usuario_en = None, False

        def __init__(self):
            self.ditas = []

        def falar(self, texto):
            self.ditas.append(texto)

        async def terminar(self):
            return None

        def calar(self):
            return None

    class Freio:
        def __init__(self):
            self.disparou = threading.Event()

        def ligar(self):
            return None

        desligar = ligar

    class Ouvidos:
        idioma, preferred = "pt", "pt"

    class Teste(c.Conversa):
        confirmacoes = 0

        async def ouvir_confirmacao(self):
            self.confirmacoes += 1
            return "não"

    Falsa.recebidos.clear()
    Falsa.respostas = [
        chamada("mcp__ps__powershell", {"command": "Write-Output nyx-ferramenta-ok"}),
        chamada("mcp__ps__powershell", {"command": "Remove-Item C:\\nyx-teste-que-nao-existe"}),
        sse({"content": "Terminei o teste."})]
    conversa = Teste(Voz(), None, Ouvidos(), Freio())
    cliente = await conversa._nova_sessao()
    try:
        await asyncio.wait_for(conversa.responder(cliente, "abre o teste"), 90)
        enviados = [corpo for _, corpo in Falsa.recebidos]
        ferramentas = {t["function"]["name"] for t in enviados[0]["tools"]}
        confere("ferramentas da Nyx chegam ao modelo",
                {"mcp__ps__powershell", "mcp__nav__navegador", "Read"} <= ferramentas)
        confere("sem WebSearch", "WebSearch" in ferramentas, False)
        resultados = [m["content"] for m in enviados[-1]["messages"] if m["role"] == "tool"]
        confere("ferramenta liberada rodou", "nyx-ferramenta-ok" in resultados[0])
        confere("exclusão pediu confirmação por voz", conversa.confirmacoes, 1)
        confere("sem o confirmo, negada", "não confirmou" in resultados[1])
        confere("instruções da Nyx", "Seu nome é Nyx" in enviados[0]["messages"][0]["content"])
        confere("sem a identidade do Claude no pedido",
                "You are a Claude" in enviados[0]["messages"][0]["content"], False)
        confere("frase falada", any("Posso fazer" in f for f in conversa.voz.ditas))

        await asyncio.wait_for(conversa.responder(cliente, "programe um script com calma"), 90)
        confere("pedido difícil liga o raciocínio",
                Falsa.recebidos[-1][1]["chat_template_kwargs"], {"enable_thinking": True})

        Falsa.status = 429
        await asyncio.wait_for(conversa.responder(cliente, "de novo"), 90)
        confere("limite da NVIDIA é falado", any("um minuto" in f for f in conversa.voz.ditas))
        Falsa.status = 200
        confere("trocar de modelo por voz avisa", "NVIDIA" in conversa.comando_de_ajuste("muda pro opus"))
    finally:
        await cliente.disconnect()
        conversa.terminal.fechar()


try:
    import claude_agent_sdk  # noqa: F401
except ImportError:
    print("pulado: sem o Claude Agent SDK neste Python")
else:
    asyncio.run(conversa_inteira())

servidor.shutdown()
print(f"\n{falhas} falha(s)")
sys.exit(1 if falhas else 0)
