"""Rehearsal without voice of how Nyx talks: the same instructions, model choice and history as
a real conversation, with typed utterances in place of speech. Prints what she would say.

SPENDS TOKENS. Only the Read and Write tools exist here, limited to a temporary folder.

    python tests\\try_persona.py                    # all scenarios, current instructions
    python tests\\try_persona.py --antes            # the instructions of the last commit (git HEAD)
    python tests\\try_persona.py --antes --rev abc1 # the instructions of commit abc1
    python tests\\try_persona.py kubernetes         # only the scenarios whose name has this text
"""
import asyncio
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "assistente"
sys.path.insert(0, str(PASTA))
os.environ.setdefault("NYX_PERMISSOES", str(Path(tempfile.gettempdir()) / "nyx-test-perm.json"))

import config  # noqa: E402
import conversation as c  # noqa: E402

TESTE = Path(tempfile.gettempdir()) / "nyx-persona-test"
CENARIOS = {
    "kubernetes": ["Nyx, tô pensando em colocar Kubernetes no meu servidor de casa pra rodar o "
                   "Jellyfin e o Home Assistant.",
                   "É mais pra deixar tudo organizado mesmo, não quero estudar isso agora."],
    "casual": ["Nyx, acabei de terminar de ver Dark. Que série, hein."],
    "acao": [f"Nyx, cria um arquivo nota.txt na pasta {TESTE} com o texto comprar café.",
             f"Agora cria outro, lembrete.txt, na mesma pasta, com o texto ligar pro dentista."],
    "projeto": ["Nyx, vou reescrever a carinha da Nyx em Electron pra ela ficar mais bonita.",
                "Mas o WinForms é feio demais, não tem como fazer animação decente."],
}


def regras_antigas(rev):
    """voice_rules.md of an older commit, assembled as conversation.py did before persona/."""
    texto = subprocess.run(["git", "-C", str(RAIZ), "show", f"{rev}:assistente/voice_rules.md"],
                           capture_output=True, encoding="utf-8", check=True).stdout
    return (texto.replace("{PASTA}", str(PASTA)).replace("{PEDIDOS}", "pedidos.md")
            .replace("{IDENTIDADE}", config.identidade()).replace("{SOBRE_MIM}", ""))


async def ensaiar(nome, falas, antes, rev):
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
                                  HookMatcher, ResultMessage, TextBlock)

    async def so_na_pasta_de_teste(entrada, id_uso, contexto):
        alvo = str(entrada.get("tool_input", {}).get("file_path", ""))
        dentro = Path(alvo).resolve().is_relative_to(TESTE) if alvo else False
        print(f"   [ferramenta {entrada['tool_name']} {alvo}: {'ok' if dentro else 'negada'}]")
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "allow" if dentro else "deny",
                                       "permissionDecisionReason": "Só a pasta de teste."}}

    sistema = regras_antigas(rev) if antes else c.regras_da_conversa()
    cliente = ClaudeSDKClient(ClaudeAgentOptions(
        model="haiku", effort="medium", cwd=str(TESTE), system_prompt=sistema,
        tools=["Read", "Write"], skills=[], setting_sources=[], strict_mcp_config=True,
        extra_args={"no-session-persistence": None},
        env={"ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
        permission_mode="default", disallowed_tools=["AskUserQuestion"],
        hooks={"PreToolUse": [HookMatcher(hooks=[so_na_pasta_de_teste])]}))
    await cliente.connect()
    print(f"\n##### {nome} ({'antes' if antes else 'depois'})")
    nivel, modelo_atual = "NORMAL", "haiku"
    try:
        for fala in falas:
            if antes:       # before this change there was no discussion level
                nivel = "DIFICIL" if c.PEDE_DIFICIL.search(c.normalizar(fala)) else "NORMAL"
            else:
                nivel = c.escolher_nivel(fala, nivel)
            modelo = c.NIVEIS[nivel][0]
            if modelo != modelo_atual:
                await cliente.set_model(modelo)
                modelo_atual = modelo
            print(f"\nVocê: {fala}")
            inicio = time.time()
            await cliente.query(c.com_data(fala))
            falado = []
            async for msg in cliente.receive_response():
                if isinstance(msg, AssistantMessage):
                    falado += [b.text for b in msg.content if isinstance(b, TextBlock)]
                elif isinstance(msg, ResultMessage):
                    custo = f"US$ {msg.total_cost_usd:.4f}" if msg.total_cost_usd else "?"
            texto = c.limpar_para_voz(" ".join(falado))
            print(f"Nyx ({modelo}, {time.time() - inicio:.1f}s, {custo}): {texto}")
    finally:
        await cliente.disconnect()


async def principal(argumentos):
    antes = "--antes" in argumentos
    rev = argumentos[argumentos.index("--rev") + 1] if "--rev" in argumentos else "HEAD"
    filtro = [a for a in argumentos if not a.startswith("--") and a != rev]
    TESTE.mkdir(exist_ok=True)
    for nome, falas in CENARIOS.items():
        if not filtro or any(f in nome for f in filtro):
            await ensaiar(nome, falas, antes, rev)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(principal(sys.argv[1:]))
