"""Checks the extra connectors. Spends no tokens and does not touch your file."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ASSISTENTE = Path(__file__).resolve().parent.parent / "assistente"
PASTA = Path(tempfile.mkdtemp())
ARQUIVO = PASTA / "connectors.json"
OBSCURA = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "obscura" / "obscura.exe"
itens = {
    "teste": {"command": str(OBSCURA), "args": ["mcp"], "confirmar": True},
    "remoto": {"url": "https://exemplo.invalid/mcp"},
    "web": {"command": "x"},                 # name already in use
    "nome ruim": {"command": "x"},
    "vazio": {},
}
ARQUIVO.write_text(json.dumps({"mcpServers": itens}), encoding="utf-8-sig")
os.environ["NYX_CONECTORES"] = str(ARQUIVO)
sys.path.insert(0, str(ASSISTENTE))

import connectors  # noqa: E402
import conversation as c  # noqa: E402


async def principal():
    servidores, confirmar, problemas = connectors.carregar()
    assert sorted(servidores) == ["remoto", "teste"], servidores
    assert confirmar == {"teste"} and len(problemas) == 3, problemas
    assert "confirmar" not in servidores["teste"]
    assert servidores["remoto"]["type"] == "http" and servidores["teste"]["type"] == "stdio"
    assert connectors.carregar(PASTA / "nao-existe.json") == ({}, set(), [])
    (PASTA / "ruim.json").write_text("{ quebrado")
    assert connectors.carregar(PASTA / "ruim.json")[2]
    exemplo = connectors.carregar(connectors.EXEMPLO)
    assert exemplo == ({}, set(), []), exemplo

    assert c.motivo_confirmacao("mcp__remoto__delete_item", {}) == "excluir"
    assert c.motivo_confirmacao("mcp__remoto__apagar", {}) == "excluir"
    assert c.motivo_confirmacao("mcp__remoto__listar", {}) is None

    conversa = c.Conversa(None, None, None, c.Interruptor())
    opcoes = conversa.opcoes()
    # "mensagens" and "email" only exist if the service is connected on this PC, and
    # "stremio" if its helper folder exists.
    assert {"nav", "ps", "steam", "web", "celular", "ajuste", "teste", "remoto"} == (
        set(opcoes.mcp_servers) - {"mensagens", "email", "stremio", "home"})
    # A connector with "confirmar" asks before any use; without confirmation, it denies.
    ditas = []
    conversa.voz = type("Voz", (), {"falar": lambda s, t: ditas.append(t),
                                    "terminar": lambda s: asyncio.sleep(0)})()
    conversa.ouvir_confirmacao = lambda: asyncio.sleep(0, "não")
    resposta = await conversa.autorizar(
        {"tool_name": "mcp__teste__browser_navigate", "tool_input": {}}, None, None)
    assert resposta["hookSpecificOutput"]["permissionDecision"] == "deny", resposta
    assert "conector" in ditas[0], ditas
    print("regras certas |", ditas[0])

    if not OBSCURA.is_file():
        print("Obscura ausente: não testei a ligação real.")
        return
    from claude_agent_sdk import ClaudeSDKClient
    del opcoes.mcp_servers["remoto"]         # fake address
    cliente = ClaudeSDKClient(opcoes)
    await cliente.connect()
    try:
        for _ in range(30):
            estado = {s["name"]: s for s in (await cliente.get_mcp_status())["mcpServers"]}
            if estado["teste"]["status"] != "pending":
                break
            await asyncio.sleep(1)
        print("conector ligado:", estado["teste"]["status"],
              "| ferramentas:", len(estado["teste"].get("tools", [])))
        assert estado["teste"]["status"] == "connected"
    finally:
        await cliente.disconnect()
        conversa.terminal.fechar()
    print("tudo certo")


asyncio.run(principal())
