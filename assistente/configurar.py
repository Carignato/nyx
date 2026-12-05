"""Chooses how the user wants to be addressed. The assistant's name is always Nyx.

Usage: configurar.cmd (asks) or
     python configurar.py --tratamento chefe [--voz kokoro|microsoft|mista]
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import argparse
import asyncio
import json
import re
from pathlib import Path

import config

PASTA = Path(__file__).resolve().parent
VOZ = "pt-BR-ThalitaMultilingualNeural"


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


def gravar(tratamento, arquivo=config.ARQUIVO, voz=None):
    """Writes the configuration. `voz` None keeps the current choice (kokoro, microsoft or mista).

    The name and the wake sound are always those of config.PADRAO.
    """
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    atual = config.carregar(arquivo)
    escolha = (voz or atual.get("voz") or config.PADRAO["voz"]).strip().lower()
    if escolha not in config.MOTORES_VOZ:
        escolha = config.PADRAO["voz"]
    arquivo.write_text(json.dumps(
        {**config._fixos(), "tratamento": tratamento, "voz": escolha},
        ensure_ascii=False, indent=2), encoding="utf-8")


async def gerar_saudacao(tratamento, voz=None):
    """Writes resposta.mp3. With the Kokoro voice everything stays on the PC; with Microsoft, the
    greeting text is sent to its voice service."""
    vocativo = f" {tratamento}" if tratamento else ""
    texto = f"Olá{vocativo}, o que deseja?"
    destino = PASTA / "resposta.mp3"
    import kokoro_voz
    if (voz or config.carregar().get("voz")) == "kokoro" and kokoro_voz.disponivel():
        await asyncio.to_thread(kokoro_voz.gravar_mp3, texto, "pt-br", destino)
        return
    import edge_tts
    parcial = PASTA / "resposta.parcial"
    await edge_tts.Communicate(texto, VOZ).save(str(parcial))
    parcial.replace(destino)


def principal(argumentos=None):
    opcoes = argparse.ArgumentParser(description=__doc__)
    opcoes.add_argument("--nome", help="ignorado: o nome é sempre Nyx")
    opcoes.add_argument("--tratamento")
    opcoes.add_argument("--variacoes", default="", help="ignorado")
    opcoes.add_argument("--voz", choices=config.MOTORES_VOZ)
    pedido = opcoes.parse_args(argumentos)
    if pedido.tratamento is None:
        tratamento = perguntar()
    else:
        tratamento = "" if pedido.tratamento == "-" else pedido.tratamento
        problema = validar_tratamento(tratamento)
        if problema:
            raise SystemExit(problema)
    gravar(tratamento, voz=pedido.voz)
    asyncio.run(gerar_saudacao(tratamento))
    print(f'\nSalvo. Chame com "Olá {config.PADRAO["nome"]}".')
    print("Se o assistente já estiver aberto, reinicie o Windows ou o processo nyx.py.")


if __name__ == "__main__":
    try:
        principal()
    except (KeyboardInterrupt, EOFError):
        print("\nNada foi alterado.")
