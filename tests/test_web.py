"""Tests the web tool. With no argument it spends no tokens; "real" makes a request to Claude."""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import conversation as c  # noqa: E402
import web  # noqa: E402


async def medir(acao, alvo=""):
    inicio = time.time()
    try:
        saida = await web.executar(acao, alvo)
    except Exception as erro:
        saida = f"ERRO {erro!r}"
    print(f"== {acao} {alvo} ({time.time() - inicio:.1f}s, {len(saida)} car.)")
    print("  ", saida[:220].replace("\n", " "))


async def sem_tokens():
    await medir("desligar")
    await medir("ler", "quotes.toscrape.com/js/")
    await medir("links", "https://quotes.toscrape.com")
    await medir("ler", "http://127.0.0.1:3002")
    await medir("ler", "file:///C:/Windows/win.ini")
    await medir("pesquisar", "firecrawl")
    print("ligado:", web.ligado())
    await medir("ler", "quotes.toscrape.com/js/")
    await medir("desligar")
    print("ligado:", web.ligado(), "| distro:", await web.distro_rodando())
    for acao in ("ler", "desligar"):
        print(acao, "confirmação:", c.motivo_confirmacao("mcp__web__web", {"acao": acao}),
              "| fala:", c.atividade_de("mcp__web__web", {"acao": acao}))


async def real():
    conversa = c.Conversa(None, None, None, c.Interruptor())
    falas, ferramentas = [], []
    conversa.voz = type("Voz", (), {"falar": lambda s, t: falas.append(t),
                                    "terminar": lambda s: asyncio.sleep(0),
                                    "calar": lambda s: None, "fim_da_fala": None})()
    original = conversa.autorizar

    async def anotar(entrada, id_uso, contexto):
        ferramentas.append((entrada["tool_name"], entrada.get("tool_input")))
        return await original(entrada, id_uso, contexto)

    conversa.autorizar = anotar
    cliente = await conversa._nova_sessao()
    try:
        pedido = "Leia a página quotes.toscrape.com e me diga quem disse a primeira frase."
        await conversa.ajustar(cliente, pedido)
        await conversa.responder(cliente, pedido)
        print("falou:", falas)
        print("ferramentas:", ferramentas)
        print("contexto:", (await cliente.get_context_usage()).get("totalTokens"))
    finally:
        await cliente.disconnect()
        conversa.terminal.fechar()


asyncio.run(real() if "real" in sys.argv else sem_tokens())
