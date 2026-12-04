"""Nome do assistente e como ele chama o usuário. Altere pelo Painel do Nyx (Nome e tratamento).

Fica em %LOCALAPPDATA%\\Nyx\\config.json, fora do projeto.
"""
import json
import logging
import os
import re
import unicodedata
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_CONFIG")
               or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "config.json")
# "Nyx" não existe no reconhecimento em português: o chamado usa uma palavra de som próximo.
PADRAO = {"nome": "Nyx", "tratamento": "senhor", "variacoes": ["nique"], "chamados": ["nique"],
          "voz": "kokoro"}
# Motor da voz falada: kokoro (local), microsoft (online) ou mista (português na Microsoft,
# inglês na Kokoro).
MOTORES_VOZ = ("kokoro", "microsoft", "mista")
# Grafias que a transcrição costuma escrever para o mesmo nome.
GRAFIAS = {"nyx": {"nix", "niks", "nics", "nicks"}, "claude": {"cloud"}}
# Palavras-isca: dão ao reconhecimento outra opção para sons parecidos e evitam disparos.
ISCAS_NYX = """amigo ana menina meninos minha mãe nicolas vinícius nisso não nunca ninguém nem
    nós no mais me muito mil nina nádia natália nilson miguel marcos henrique monique família
    professor doutor querida carlos pessoal tudo bom boa dia noite gente filha de que o a e eu
    você é mariana""".split()


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def carregar(arquivo=ARQUIVO):
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        return {**PADRAO, "variacoes": [], "chamados": [], **dados}
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as erro:
        logging.warning("Configuração ilegível, usando a padrão: %r", erro)
    return dict(PADRAO)


def _limpas(formas):
    return list(dict.fromkeys(f.strip().lower() for f in formas if f.strip()))


def gravar_voz(motor, arquivo=ARQUIVO):
    """Muda só a voz (kokoro, microsoft ou mista) e mantém o resto da configuração."""
    if motor not in MOTORES_VOZ:
        raise ValueError(motor)
    dados = carregar(arquivo)
    dados["voz"] = motor
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


_dados = carregar()
NOME = _dados["nome"].strip()
TRATAMENTO = _dados["tratamento"].strip()      # vazio: não usa vocativo
# Formas que o Vosk (som) pode reconhecer, em minúsculas e com acento.
CHAMADOS = _limpas(_dados["chamados"] or [NOME, *_dados["variacoes"]])
# As mesmas formas como aparecem no texto transcrito, já sem acento.
NOMES = sorted({sem_acento(f) for f in [NOME, *_dados["variacoes"], *CHAMADOS]}
               | GRAFIAS.get(NOME.lower(), set()))
VOZ_MOTOR = str(_dados.get("voz", PADRAO["voz"])).strip().lower()
if VOZ_MOTOR not in MOTORES_VOZ:
    VOZ_MOTOR = PADRAO["voz"]
ISCAS = [i for i in ISCAS_NYX if i not in CHAMADOS] if NOME.lower() == "nyx" else []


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
