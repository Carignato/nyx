"""Task checklist shown on the screen while Nyx works (the small window of task_overlay.py).

Claude calls the `tarefas` tool: iniciar (title + steps), passo (mark one step) and concluir.
The state goes to tasks.json (Nyx folder in LOCALAPPDATA); the overlay is a separate process that
only reads that file. Failing here must never take the conversation down.
"""
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_TAREFAS") or
               Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "tasks.json")
OVERLAY = Path(__file__).resolve().parent / "task_overlay.py"
ESTADOS = ("pendente", "andando", "feito", "erro")
MAX_PASSOS = 8
MAX_TEXTO = 60

DESCRICAO = (
    "Lista de tarefas na tela do dono, para ele acompanhar. iniciar: titulo curto e passos "
    "(3 a 6, verbo no infinitivo, curtos). passo: indice (a partir de 1) e estado "
    "(andando, feito, erro). concluir: fecha a lista (ok=false se algo falhou). "
    "Chame sem comentar em voz alta."
)
ESQUEMA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["iniciar", "passo", "concluir"]},
        "titulo": {"type": "string", "description": "Só no iniciar. Ex.: Instalar o Discord"},
        "passos": {"type": "array", "items": {"type": "string"},
                   "description": "Só no iniciar. Ex.: [\"Baixar o instalador\", \"Instalar\"]"},
        "indice": {"type": "integer", "description": "Só no passo: número do passo, de 1"},
        "estado": {"type": "string", "enum": ["andando", "feito", "erro"],
                   "description": "Só no passo"},
        "ok": {"type": "boolean", "description": "Só no concluir. Padrão: true"},
    },
    "required": ["acao"],
}


def _limpar(texto, limite=MAX_TEXTO):
    return " ".join(str(texto or "").split())[:limite]


def _ler():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else None
    except (OSError, ValueError):
        return None


def _gravar(dados):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    os.replace(temporario, ARQUIVO)


def _abrir_janela():
    """Starts the overlay. A second copy exits on its own (it holds a mutex)."""
    if not OVERLAY.exists():
        return
    exe = Path(sys.executable).with_name("pythonw.exe")
    exe = exe if exe.exists() else Path(sys.executable)
    try:
        subprocess.Popen([str(exe), str(OVERLAY)], cwd=str(OVERLAY.parent),
                         creationflags=subprocess.CREATE_NO_WINDOW | 0x00000008,
                         close_fds=True)
    except OSError:
        logging.exception("Não abri a janela de tarefas")


def iniciar(titulo, passos):
    lista = [_limpar(p) for p in (passos or []) if _limpar(p)][:MAX_PASSOS]
    if not lista:
        return "Informe os passos."
    _gravar({"id": time.time_ns(), "titulo": _limpar(titulo, 40) or "Tarefa", "fim": None,
             "ok": True, "passos": [{"texto": p, "estado": "pendente"} for p in lista]})
    _abrir_janela()
    return f"Lista com {len(lista)} passos na tela."


def passo(indice, estado):
    dados = _ler()
    if not dados or dados.get("fim"):
        return "Não há lista aberta."
    passos = dados["passos"]
    if estado not in ESTADOS or not isinstance(indice, int) or not 1 <= indice <= len(passos):
        return f"Passo inválido: use 1 a {len(passos)} e andando, feito ou erro."
    if estado == "andando":                    # a new step started: the one before is done
        for p in passos:
            if p["estado"] == "andando":
                p["estado"] = "feito"
    passos[indice - 1]["estado"] = estado
    _gravar(dados)
    return "ok"


def concluir(ok=True):
    dados = _ler()
    if not dados or dados.get("fim"):
        return "Não há lista aberta."
    for p in dados["passos"]:
        if p["estado"] == "andando":
            p["estado"] = "feito" if ok else "erro"
        elif p["estado"] == "pendente" and ok:
            p["estado"] = "feito"
    dados["fim"] = time.time()
    dados["ok"] = bool(ok)
    _gravar(dados)
    return "Lista concluída."


def finalizar():
    """The answer ended or was cut: closes a list that was left open."""
    try:
        dados = _ler()
        if dados and not dados.get("fim"):
            concluir(all(p["estado"] != "erro" for p in dados["passos"]))
    except Exception:
        logging.exception("Não fechei a lista de tarefas")


def servidor():
    """MCP server with the `tarefas` tool."""
    from claude_agent_sdk import create_sdk_mcp_server, tool

    @tool("tarefas", DESCRICAO, ESQUEMA)
    async def tarefas(argumentos):
        acao = argumentos.get("acao")
        try:
            if acao == "iniciar":
                texto = iniciar(argumentos.get("titulo"), argumentos.get("passos"))
            elif acao == "passo":
                texto = passo(argumentos.get("indice"), argumentos.get("estado"))
            elif acao == "concluir":
                texto = concluir(argumentos.get("ok", True))
            else:
                texto = "Ação inválida: use iniciar, passo ou concluir."
        except Exception as erro:
            logging.exception("tarefas")
            texto = f"Não consegui atualizar a lista: {erro!r}"
        return {"content": [{"type": "text", "text": texto}]}

    return create_sdk_mcp_server("tarefas", tools=[tarefas])
