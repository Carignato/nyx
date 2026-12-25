"""Subagents for the Haiku orchestrator (Agent SDK `agents=`).

Off by default. Turn it on with {"subagents": true} in config.json (or NYX_SUBAGENTS=1);
turn it off with false (or NYX_SUBAGENTS=0, which wins over the file).
Least privilege: no subagent gets messages, email, phone, home, screen or browser tools;
those stay with the orchestrator, where the user's permission table and rules apply.
"""
import json
import os

import ai_engine
import config

# Every answer is spoken aloud: the orchestrator turns it into one or two short sentences.
_FALADO = ("Responda em português do Brasil, em no máximo 3 frases curtas, sem markdown, "
           "sem listas e sem emojis: o texto será falado em voz alta. Entregue só o "
           "resultado e, se houver, a decisão que o usuário precisa tomar. Ações como "
           "excluir arquivos pedem autorização do usuário por voz no próprio sistema: "
           "tente a ação normalmente e, se for negada, conte isso em uma frase.")

_DEFINITIONS = {
    # Hard work, rare: programming and planning. Opus.
    "codigo": dict(
        description=("Programa: escreve, corrige, depura ou refatora código e mexe em "
                     "arquivos de um projeto, rodando comandos do PowerShell para isso. Use "
                     "só para tarefas de programação de verdade, que são raras."),
        prompt=("Você é o especialista em programação da Nyx, uma assistente de voz. Faça a "
                "tarefa por inteiro com as ferramentas, confira o resultado e conte o que "
                "mudou. " + _FALADO),
        tools=["Read", "Write", "Edit", "Glob", "Grep", "mcp__ps__powershell"],
        model="opus", effort="high", maxTurns=30),
    "raciocinio": dict(
        description=("Planeja e aconselha: planejamento de uma tarefa, arquitetura, "
                     "estratégia e qualquer pedido de opinião ou decisão (X ou Y, vale a "
                     "pena, qual o melhor caminho). Olhar crítico. Só lê e pesquisa; não "
                     "altera nada."),
        prompt=("Você é o conselheiro da Nyx, uma assistente de voz. Pense com cuidado, "
                "aponte riscos e dê uma recomendação clara em vez de listar opções. " + _FALADO),
        tools=["Read", "Glob", "Grep", "WebSearch", "WebFetch"],
        model="opus", effort="high", maxTurns=15),
    # Medium tasks that must not go wrong: Gmail, WhatsApp/Teams/Facebook, Stremio. Sonnet.
    "integracoes": dict(
        description=("Faz o que envolve Gmail, WhatsApp, Teams, Facebook ou Stremio: ler e "
                     "resumir mensagens e e-mails, enviar ou responder, buscar e tocar "
                     "títulos. Padrão para essas integrações, porque não podem errar."),
        prompt=("Você é a especialista em integrações da Nyx, uma assistente de voz. Use só "
                "as ferramentas de mensagens, e-mail e Stremio. Confira destinatário e texto "
                "antes de enviar; envio sempre pede o \"confirmo\" do usuário pelo sistema, "
                "então tente normalmente. Nunca invente contato, texto ou título. " + _FALADO),
        tools=["mcp__mensagens__whatsapp", "mcp__mensagens__teams",
               "mcp__mensagens__facebook", "mcp__email__gmail", "mcp__stremio__stremio"],
        model="sonnet", effort="medium", maxTurns=20),
}
# "Minhas regras" live in the orchestrator's system prompt; these agents get a copy.
_COM_REGRAS = ("integracoes",)


def enabled():
    """Switch in config.json ("subagents": true) or NYX_SUBAGENTS=1. Off by default."""
    if ai_engine.is_nvidia():           # one model, and the free limit is 40 requests a minute
        return False
    switch = os.environ.get("NYX_SUBAGENTS")
    if switch in ("0", "1"):             # the environment wins over config.json
        return switch == "1"
    try:
        data = json.loads(config.ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("subagents") is True


def definitions():
    """{name: AgentDefinition} for ClaudeAgentOptions(agents=...)."""
    from claude_agent_sdk import AgentDefinition
    import permissions
    agents = {}
    for name, spec in _DEFINITIONS.items():
        spec = dict(spec, background=False)
        if name in _COM_REGRAS:
            spec["prompt"] += "\n" + permissions.para_a_conversa().strip()
        agents[name] = AgentDefinition(**spec)
    return agents


def blocks_background(tool, data):
    """True when the orchestrator asks for a subagent to run in the background: breaks voice."""
    return tool in ("Agent", "Task") and bool(data.get("run_in_background"))
