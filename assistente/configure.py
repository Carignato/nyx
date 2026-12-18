"""Chooses how the user wants to be addressed. The assistant's name is always Nyx.

Usage: configure.cmd (asks) or
     python configure.py --tratamento chefe
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import argparse
import asyncio
import json
import re
from pathlib import Path

import config
import english

PASTA = Path(__file__).resolve().parent


def validar_tratamento(tratamento):
    if tratamento and not re.fullmatch(r"[^\W\d_]+( [^\W\d_]+){0,3}", tratamento):
        return "Use só letras, em até quatro palavras."
    return None


def perguntar():
    atual = config.carregar()
    while True:
        dito = input(f"Como você quer ser chamado? [{atual['tratamento'] or 'nenhum'}] "
                     "(- para nenhum): ").strip()
        tratamento = "" if dito == "-" else dito or atual["tratamento"]
        problema = validar_tratamento(tratamento)
        if not problema:
            return tratamento
        print(problema)


def gravar(tratamento, arquivo=config.ARQUIVO, language=None):
    """Writes the configuration. The name and the wake sound are always those of config.PADRAO.

    The language ("pt"/"en") is kept from the existing file unless a new one is given.
    """
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    try:
        previous = json.loads(arquivo.read_text(encoding="utf-8")).get("language")
    except (OSError, ValueError, AttributeError):
        previous = None
    dados = {**config._fixos(), "tratamento": tratamento}
    chosen = language or previous
    if chosen:
        dados["language"] = config.normalize_language(chosen)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


async def gerar_saudacao(tratamento):
    """Writes reply.mp3 with the local Portuguese voice: everything stays on the PC."""
    vocativo = f" {tratamento}" if tratamento else ""
    texto = f"Olá{vocativo}, o que deseja?"
    import voice
    if not voice.disponivel():
        await asyncio.to_thread(voice.baixar)
    await asyncio.to_thread(voice.gravar_mp3, texto, "pt-br", PASTA / "reply.mp3")
    # With a password the wake reply only says it is waking up; the question comes after it.
    await asyncio.to_thread(voice.gravar_mp3, config.acordando(tratamento), "pt-br",
                            PASTA / "waking.mp3")
    await asyncio.to_thread(write_english_greetings, tratamento)


def write_english_greetings(treatment=None, only_missing=False):
    """Writes reply_en.mp3 and waking_en.mp3, played when the user says "Hi Nyx"."""
    import voice
    for name, text in (("reply_en.mp3", english.greeting(treatment)),
                       ("waking_en.mp3", english.waking(treatment))):
        if not (only_missing and (PASTA / name).exists()):
            voice.gravar_mp3(text, "en-us", PASTA / name)


def principal(argumentos=None):
    opcoes = argparse.ArgumentParser(description=__doc__)
    opcoes.add_argument("--nome", help="ignorado: o nome é sempre Nyx")
    opcoes.add_argument("--tratamento")
    opcoes.add_argument("--variacoes", default="", help="ignorado")
    opcoes.add_argument("--language", choices=("pt", "en"), help="interface and voice language")
    pedido = opcoes.parse_args(argumentos)
    if pedido.tratamento is None:
        tratamento = perguntar()
    else:
        tratamento = "" if pedido.tratamento == "-" else pedido.tratamento
        problema = validar_tratamento(tratamento)
        if problema:
            raise SystemExit(problema)
    gravar(tratamento, language=pedido.language)
    asyncio.run(gerar_saudacao(tratamento))
    if config.normalize_language(pedido.language) == "en":
        print(f'\nSaved. Say "Hi {config.PADRAO["nome"]}" (or "Olá {config.PADRAO["nome"]}").')
    else:
        print(f'\nSalvo. Chame com "Olá {config.PADRAO["nome"]}".')
    print("Se o assistente já estiver aberto, reinicie o Windows ou o processo nyx.py.")


if __name__ == "__main__":
    try:
        principal()
    except (KeyboardInterrupt, EOFError):
        print("\nNada foi alterado.")
