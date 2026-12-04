"""Escolhe o nome do assistente e como o usuário quer ser chamado.

Uso: configurar.cmd (pergunta tudo) ou
     python configurar.py --nome Sofia --tratamento chefe [--variacoes "sofía"]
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
# Palavras que o assistente já usa como comando.
RESERVADAS = set("""pare para parar chega stop silencio cancela cancele calado cala ola tchau
    confirmo encerrar modo haiku sonnet opus""".split())


def vocabulario():
    """Função que diz se o reconhecimento do chamado conhece a palavra; None sem o modelo."""
    modelo = PASTA / "model"
    if not modelo.is_dir():
        return None
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    carregado = Model(str(modelo))
    return lambda palavra: carregado.vosk_model_find_word(palavra) >= 0


def conhecida(forma, conhece):
    return conhece is None or all(conhece(p) for p in forma.lower().split())


def variacoes_de(nome, atual):
    """Formas de pronúncia já conhecidas para o nome (as salvas ou as do padrão)."""
    for origem in (atual, config.PADRAO):
        if nome.lower() == origem["nome"].lower() and origem["variacoes"]:
            return origem["variacoes"]
    return []


def validar_nome(nome):
    if not re.fullmatch(r"[^\W\d_]{3,15}( [^\W\d_]{2,15})?", nome):
        return "Use uma ou duas palavras, só com letras (mínimo de 3)."
    if set(config.sem_acento(nome).split()) & RESERVADAS:
        return "Esse nome é um comando do assistente. Escolha outro."
    return None


def validar_tratamento(tratamento):
    if tratamento and not re.fullmatch(r"[^\W\d_]+( [^\W\d_]+){0,3}", tratamento):
        return "Use só letras, em até quatro palavras."
    return None


def separar(texto):
    return [v.strip().lower() for v in texto.split(",") if v.strip()]


def perguntar(conhece):
    atual = config.carregar()
    while True:
        nome = input(f"Nome do assistente [{atual['nome']}]: ").strip() or atual["nome"]
        problema = validar_nome(nome)
        if problema:
            print(problema)
            continue
        variacoes = variacoes_de(nome, atual)
        if any(conhecida(f, conhece) for f in [nome, *variacoes]):
            break
        print(f'O reconhecimento do chamado não conhece "{nome}". Escreva como ele soa em '
              "português, com palavras comuns separadas por vírgula, ou Enter para escolher "
              "outro nome.")
        variacoes = [v for v in separar(input("Como soa: ")) if conhecida(v, conhece)]
        if variacoes:
            break
        print("Nenhuma dessas formas é reconhecida.")
    while True:
        dito = input(f"Como você quer ser chamado? [{atual['tratamento'] or 'nenhum'}] "
                     "(- para nenhum): ").strip()
        tratamento = "" if dito == "-" else dito or atual["tratamento"]
        problema = validar_tratamento(tratamento)
        if not problema:
            return nome, tratamento, variacoes
        print(problema)


def gravar(nome, tratamento, variacoes, chamados, arquivo=config.ARQUIVO, voz=None):
    """Grava a configuração. `voz` None mantém a escolha atual (kokoro, microsoft ou mista)."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    atual = config.carregar(arquivo)
    escolha = (voz or atual.get("voz") or config.PADRAO["voz"]).strip().lower()
    if escolha not in config.MOTORES_VOZ:
        escolha = config.PADRAO["voz"]
    arquivo.write_text(json.dumps(
        {"nome": nome, "tratamento": tratamento, "variacoes": variacoes,
         "chamados": chamados, "voz": escolha},
        ensure_ascii=False, indent=2), encoding="utf-8")


async def gerar_saudacao(tratamento, voz=None):
    """Grava resposta.mp3. Com a voz Kokoro fica tudo no PC; com a Microsoft, o texto da
    saudação é enviado ao serviço de voz dela."""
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
    opcoes.add_argument("--nome")
    opcoes.add_argument("--tratamento")
    opcoes.add_argument("--variacoes", default="")
    opcoes.add_argument("--voz", choices=config.MOTORES_VOZ)
    pedido = opcoes.parse_args(argumentos)
    conhece = vocabulario()
    if conhece is None:
        print("Modelo de voz ausente: não vou conferir se o nome é reconhecido.")
    if pedido.nome is None and pedido.tratamento is None:
        nome, tratamento, variacoes = perguntar(conhece)
    else:
        atual = config.carregar()
        nome = pedido.nome or atual["nome"]
        tratamento = atual["tratamento"] if pedido.tratamento is None else pedido.tratamento
        variacoes = separar(pedido.variacoes) or variacoes_de(nome, atual)
        problema = validar_nome(nome) or validar_tratamento(tratamento)
        if not problema and not any(conhecida(f, conhece) for f in [nome, *variacoes]):
            problema = f'O reconhecimento não conhece "{nome}". Informe --variacoes.'
        if problema:
            raise SystemExit(problema)
    # Só vai para o reconhecimento do chamado o que ele conhece.
    chamados = [f.lower() for f in [nome, *variacoes] if conhecida(f, conhece)]
    if conhece is None and nome.lower() == config.PADRAO['nome'].lower():
        chamados = config.PADRAO['chamados']
    gravar(nome, tratamento, variacoes, chamados, voz=pedido.voz)
    asyncio.run(gerar_saudacao(tratamento))
    print(f'\nSalvo. Chame com "Olá {nome}".')
    print("Se o assistente já estiver aberto, reinicie o Windows ou o processo nyx.py.")


if __name__ == "__main__":
    try:
        principal()
    except (KeyboardInterrupt, EOFError):
        print("\nNada foi alterado.")
