"""Testa a ferramenta do celular. Sem argumento não gasta tokens; "real" pede ao Claude.

Não envia, não apaga e não digita nada: só lê, abre as Configurações e volta ao início.
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import celular  # noqa: E402
import conversa as c  # noqa: E402

XML = """<hierarchy><node bounds="[0,0][100,200]">
<node text="Enviar" clickable="true" bounds="[10,10][40,30]"/>
<node content-desc="Excluir conversa" clickable="true" bounds="[10,40][40,60]"/>
<node text="Pesquisar" clickable="true" bounds="[10,70][40,90]"/>
<node clickable="true" resource-id="com.x:id/send_button" bounds="[50,10][80,30]"/>
<node password="true" text="1234" clickable="true" bounds="[10,100][40,120]"/>
</node></hierarchy>"""


def confirmacao():
    falso = celular.Celular()
    assert falso.motivo({"acao": "tocar", "alvo": "Pesquisar"}) == "celular"   # sem leitura
    falso.tela = celular.ler_tela(XML)
    casos = {"Enviar": "celular", "25,20": "celular", "65,20": "celular",
             "Excluir conversa": "excluir", "25,50": "excluir",
             "Pesquisar": None, "25,80": None}
    erros = {}
    for alvo, esperado in casos.items():
        veio = falso.motivo({"acao": "tocar", "alvo": alvo})
        if veio != esperado:
            erros[alvo] = veio
    assert falso.motivo({"acao": "ver"}) is None
    assert "1234" not in str(falso.tela)
    print("erros de confirmação:", erros)
    print(c.descrever("mcp__celular__celular", {}, "celular",
                      falso.descrever({"alvo": "25,20"})))


async def aparelho():
    fone = celular.Celular()

    async def medir(acao, alvo=""):
        inicio = time.time()
        try:
            saida = await fone.executar(acao, alvo)
        except Exception as erro:
            saida = f"ERRO {erro}"
        print(f"== {acao} {alvo} ({time.time() - inicio:.1f}s)",
              saida[:160].replace("\n", " | "))

    await medir("estado")
    await medir("abrir", "configurações")
    await asyncio.sleep(1.5)
    await medir("ver")
    await medir("deslizar", "cima")
    await medir("tocar", "25,25")          # sem leitura válida: tem de recusar
    await medir("link", "file:///sdcard/x")
    await medir("abrir", "aplicativo que nao existe zzz")
    for nome in ("youtube", "whatsapp", "câmera", "spotify"):
        try:
            print("  pacote", nome, "->", await fone.pacote(nome))
        except Exception as erro:
            print("  pacote", nome, "->", erro)
    await medir("tecla", "inicio")


async def real():
    conversa = c.Conversa(None, None, None, c.Interruptor())
    falas = []
    conversa.voz = type("Voz", (), {"falar": lambda s, t: falas.append(t),
                                    "terminar": lambda s: asyncio.sleep(0),
                                    "calar": lambda s: None, "fim_da_fala": None})()
    cliente = await conversa._nova_sessao()
    try:
        for pedido in ("Quanto de bateria tem meu celular?",
                       "No celular, abra as configurações, toque em Bluetooth e depois "
                       "volte para o início."):
            falas.clear()
            await conversa.ajustar(cliente, pedido)
            await conversa.responder(cliente, pedido)
            print(">>>", pedido, "\n    falou:", falas)
        print("contexto:", (await cliente.get_context_usage()).get("totalTokens"))
    finally:
        await cliente.disconnect()
        conversa.terminal.fechar()


if "real" in sys.argv:
    asyncio.run(real())
else:
    confirmacao()
    asyncio.run(aparelho())
