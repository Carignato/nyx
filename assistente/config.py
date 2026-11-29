"""Nome do assistente e como ele chama o usuário. Altere com configurar.cmd.

Fica em %LOCALAPPDATA%\\OlaClaude\\config.json, fora do projeto.
"""
import json
import logging
import os
import re
import unicodedata
from pathlib import Path

ARQUIVO = Path(os.environ.get("OLA_CONFIG")
               or Path(os.environ["LOCALAPPDATA"]) / "OlaClaude" / "config.json")
PADRAO = {"nome": "Claude", "tratamento": "senhor",
          "variacoes": ["cláudio", "claudio", "cláudia"]}


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def carregar(arquivo=ARQUIVO):
    dados = dict(PADRAO)
    try:
        dados.update(json.loads(arquivo.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as erro:
        logging.warning("Configuração ilegível, usando a padrão: %r", erro)
    return dados


_dados = carregar()
NOME = _dados["nome"].strip()
TRATAMENTO = _dados["tratamento"].strip()      # vazio: não usa vocativo
# Formas que o Vosk (som) pode reconhecer, em minúsculas e com acento.
CHAMADOS = list(dict.fromkeys(
    [NOME.lower(), *(v.strip().lower() for v in _dados["variacoes"] if v.strip())]))
# As mesmas formas como aparecem no texto transcrito, já sem acento.
NOMES = sorted({sem_acento(c) for c in CHAMADOS}
               | ({"cloud"} if NOME.lower() == "claude" else set()))


def alternativas(formas):
    """Trecho de expressão regular que aceita qualquer uma das formas."""
    return "|".join(re.escape(f) for f in sorted(formas, key=len, reverse=True))


def com_tratamento(frase):
    """"Até mais" -> "Até mais senhor." (sem vírgula: a voz faria uma pausa longa)."""
    return f"{frase} {TRATAMENTO}." if TRATAMENTO else f"{frase}."


def saudacao():
    vocativo = f" {TRATAMENTO}" if TRATAMENTO else ""
    return f"Olá{vocativo}, o que deseja?"


def identidade():
    """Linha acrescentada às regras do assistente."""
    texto = f"Seu nome é {NOME}."
    if TRATAMENTO:
        texto += f' Quando se dirigir ao usuário pelo nome, chame de "{TRATAMENTO}".'
    return texto
