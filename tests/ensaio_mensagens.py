"""Rehearsal without voice: Claude, with the same model, rules and tools as Nyx, receives a request
as if it were the transcribed speech and uses the messaging tools. Shows each tool
called, the confirmation request that would be spoken and the final answer.

SPENDS TOKENS. Do not be in a conversation with Nyx (the WhatsApp session is the same).

    python tests\\ensaio_mensagens.py "Le as ultimas mensagens do grupo o no WhatsApp"
    set NYX_TESTE_CONTATO=o
    python tests\\ensaio_mensagens.py --enviar "Manda no WhatsApp para o grupo o: teste da Nyx"

Sending: without --enviar, every confirmation is denied (as if you said "nao"). With --enviar,
only sending to the contact in NYX_TESTE_CONTATO is approved; any other is denied.
"""
import asyncio
import os
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "assistente"
sys.path.insert(0, str(PASTA))

import mensagens  # noqa: E402

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
        "sábado", "domingo"]


def normalizar(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().casefold().strip()


async def principal(pedido, pode_enviar):
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
                                  HookMatcher, ResultMessage, TextBlock, ToolResultBlock,
                                  ToolUseBlock, UserMessage)
    contato_teste = normalizar(os.environ.get("NYX_TESTE_CONTATO", ""))
    m = mensagens.Mensagens()
    servidor = m.servidor()
    if not servidor:
        print("Nenhum serviço conectado: conecte pelo Painel do Nyx primeiro.")
        return 1

    async def autorizar(entrada, id_uso, contexto):
        """Same rule as conversa.py: reading is free; sending asks for confirmation."""
        ferramenta, dados = entrada["tool_name"], entrada.get("tool_input", {})
        print(f"\n>> ferramenta: {ferramenta} {dados}")
        if not mensagens.servico_da_ferramenta(ferramenta):
            print("   (fora do ensaio: negada)")
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                           "permissionDecision": "deny",
                                           "permissionDecisionReason": "Neste ensaio só mensagens."}}
        permitido = True
        if dados.get("acao") == "enviar":
            print("   Nyx falaria: Preciso da sua autorização, porque isto envia uma mensagem em seu "
                  f"nome: {mensagens.descrever_envio(ferramenta, dados)}. Posso fazer? Diga confirmo.")
            permitido = (pode_enviar and bool(contato_teste)
                         and normalizar(str(dados.get("contato", ""))) == contato_teste)
            print("   Você diria:", "confirmo" if permitido else "não")
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow" if permitido else "deny",
            "permissionDecisionReason": "ok" if permitido else "O usuário não confirmou por voz."}}

    opcoes = ClaudeAgentOptions(           # espelha Conversa.opcoes() do conversa.py
        model="haiku", effort="medium", cwd=str(Path.home()),
        system_prompt=(PASTA / "voz_regras.md").read_text(encoding="utf-8")
                      .replace("{PASTA}", str(PASTA)).replace("{IDENTIDADE}", "Seu nome é Nyx."),
        tools=["Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"],
        skills=[], extra_args={"no-session-persistence": None}, setting_sources=[],
        strict_mcp_config=True, mcp_servers={"mensagens": servidor},
        env={"ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
             "MAX_MCP_OUTPUT_TOKENS": "3000"},
        permission_mode="default", disallowed_tools=["AskUserQuestion"],
        hooks={"PreToolUse": [HookMatcher(hooks=[autorizar], timeout=180)]},
    )
    inicio = time.time()
    aquecer = asyncio.create_task(m.aquecer())      # as in Conversa.rodar()
    cliente = ClaudeSDKClient(opcoes)
    await cliente.connect()
    try:
        await aquecer
        print(f"(pronto em {time.time() - inicio:.1f}s: Claude conectado e WhatsApp aberto)")
        agora = datetime.now()
        print(f"\nVocê: {pedido}")
        inicio = time.time()
        await cliente.query(f"[Agora: {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M}. "
                            f"Informação automática.]\n{pedido}")
        falado = []
        async for msg in cliente.receive_response():
            if isinstance(msg, AssistantMessage):
                falado += [b.text for b in msg.content if isinstance(b, TextBlock)]
                for b in msg.content:
                    if isinstance(b, ToolUseBlock):
                        pass                          # the hook already showed it
            elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                for b in msg.content:
                    if isinstance(b, ToolResultBlock):
                        conteudo = b.content if isinstance(b.content, str) else " ".join(
                            c.get("text", "") for c in (b.content or []))
                        print(f"   resultado{' (erro)' if b.is_error else ''}: "
                              f"{conteudo[:400].replace(chr(10), ' / ')}")
            elif isinstance(msg, ResultMessage):
                custo = f"US$ {msg.total_cost_usd:.4f}" if msg.total_cost_usd else "?"
                print(f"\nNyx falaria: {' '.join(falado).strip()}")
                print(f"(resposta em {time.time() - inicio:.1f}s, custo {custo})")
    finally:
        await cliente.disconnect()
        await m.fechar()
    return 0


if __name__ == "__main__":
    argumentos = [a for a in sys.argv[1:] if a != "--enviar"]
    if not argumentos:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(principal(" ".join(argumentos), "--enviar" in sys.argv)))
