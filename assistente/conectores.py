"""Conectores extras: qualquer servidor MCP que você quiser ligar ao assistente.

Ficam em %LOCALAPPDATA%\\Nyx\\conectores.json, fora do projeto (podem ter chaves de API).
Para editar: Painel do Nyx > Adicionar conectores.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQUIVO = Path(os.environ.get("NYX_CONECTORES")
               or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "conectores.json")
EXEMPLO = PASTA / "conectores.exemplo.json"
# Nomes das ferramentas que já vêm no assistente.
RESERVADOS = {"nav", "ps", "steam", "web", "celular", "mensagens", "email"}


def carregar(arquivo=ARQUIVO):
    """(servidores, nomes que pedem confirmação, problemas). Nunca derruba a conversa."""
    servidores, confirmar, problemas = {}, set(), []
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        itens = dados.get("mcpServers", {}).items()
    except FileNotFoundError:
        return servidores, confirmar, problemas
    except (OSError, ValueError, AttributeError) as erro:
        return servidores, confirmar, [f"não consegui ler o arquivo: {erro}"]
    for nome, item in itens:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,32}", nome) or nome in RESERVADOS:
            problemas.append(f"{nome}: nome inválido ou já usado (use letras, números e -)")
            continue
        if not isinstance(item, dict) or not (item.get("command") or item.get("url")):
            problemas.append(f'{nome}: falta "command" ou "url"')
            continue
        item = dict(item)
        if item.pop("confirmar", False):
            confirmar.add(nome)
        item.setdefault("type", "stdio" if item.get("command") else "http")
        servidores[nome] = item
    for problema in problemas:
        logging.warning("Conector ignorado: %s", problema)
    return servidores, confirmar, problemas


def principal():
    """Abre o arquivo no Bloco de Notas e confere o que foi salvo."""
    if not ARQUIVO.exists():
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXEMPLO, ARQUIVO)
    print("Edite, salve e feche o Bloco de Notas.")
    subprocess.run(["notepad.exe", str(ARQUIVO)])
    servidores, confirmar, problemas = carregar()
    for problema in problemas:
        print("PROBLEMA:", problema)
    for nome in servidores:
        print("Conector:", nome, "(pede confirmação)" if nome in confirmar else "")
    if not servidores:
        print("Nenhum conector extra.")
    print("As mudanças valem na próxima vez que você chamar o assistente.")


if __name__ == "__main__":
    principal()
