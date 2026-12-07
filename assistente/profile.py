"""What Nyx knows about the user ("Faça a Nyx te conhecer").

Lives in %LOCALAPPDATA%\\Nyx\\about_me.md, only on the PC, outside the project. The voice interview
(conversation.py --conhecer) writes here through the `anotar` tool; normal conversations read the
file and use its content as context. Delete the file for Nyx to forget everything.
"""
import logging
import os
import re
import threading
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_SOBRE_MIM")
               or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "about_me.md")
LIMITE = 4000                      # letters that go into the conversation
CATEGORIAS = ("nome", "chamar", "gostos", "trabalho", "familia", "rotina", "metas", "jeito",
              "evitar", "outro")
_trava = threading.Lock()


def ler():
    try:
        return ARQUIVO.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def para_a_conversa():
    """Passage added to the normal conversation rules; empty if it does not know the user yet."""
    texto = ler()
    if not texto:
        return ""
    if len(texto) > LIMITE:
        texto = texto[-LIMITE:]
    return ("O que você já sabe sobre o usuário (use com naturalidade; não recite nem repita "
            "tudo; se ele disser como prefere ser chamado, use isso no lugar do tratamento "
            "padrão):\n" + texto)


def anotar(categoria, texto):
    """Adds a line. Returns False if it is repeated or empty."""
    texto = re.sub(r"\s+", " ", str(texto)).strip()[:400]
    categoria = str(categoria).strip().lower()
    if categoria not in CATEGORIAS:
        categoria = "outro"
    if not texto:
        return False
    linha = f"- {categoria}: {texto}"
    with _trava:
        atual = ler()
        if linha.lower() in atual.lower().splitlines():
            return False
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        cabeca = "" if atual else "# Sobre o usuário (contado por ele à Nyx)\n\n"
        with open(ARQUIVO, "a", encoding="utf-8") as saida:
            saida.write(cabeca + linha + "\n")
    logging.info("Perfil: %s", categoria)
    return True


ESQUEMA = {
    "type": "object",
    "properties": {
        "categoria": {"type": "string", "enum": list(CATEGORIAS),
                      "description": "Tipo da informação."},
        "texto": {"type": "string",
                  "description": "O fato em uma frase curta, como o usuário contou."},
    },
    "required": ["categoria", "texto"],
}
DESCRICAO = ("Guarda uma informação que o usuário contou sobre si. Use assim que souber algo "
             "novo, junto com a próxima pergunta. Não fala nada para o usuário.")


def servidor():
    from claude_agent_sdk import create_sdk_mcp_server, tool

    @tool("anotar", DESCRICAO, ESQUEMA)
    async def anotar_fato(argumentos):
        novo = anotar(argumentos.get("categoria", "outro"), argumentos.get("texto", ""))
        return {"content": [{"type": "text", "text": "Anotado." if novo else "Já sabia."}]}

    return create_sdk_mcp_server("perfil", tools=[anotar_fato])
