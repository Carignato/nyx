"""How the assistant addresses the user and which voice it speaks with. The assistant's name is always Nyx.

The form of address and the voice are changed in the Painel do Nyx (Tratamento e voz).

Stored in %LOCALAPPDATA%\\Nyx\\config.json, outside the project.
"""
import json
import logging
import os
import re
import unicodedata
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_CONFIG")
               or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "config.json")
# "Nyx" does not exist in the Portuguese recognizer: the wake call uses a word that sounds close.
PADRAO = {"nome": "Nyx", "tratamento": "senhor", "variacoes": ["nique"], "chamados": ["nique"],
          "voz": "kokoro"}
# Engine of the spoken voice: kokoro (local), microsoft (online) or mista (Portuguese on Microsoft,
# English on Kokoro).
MOTORES_VOZ = ("kokoro", "microsoft", "mista")
# Spellings the transcription tends to write for the same name.
GRAFIAS = {"nyx": {"nix", "niks", "nics", "nicks"}, "claude": {"cloud"}}
# Decoy words: give the recognizer another option for similar sounds and avoid false triggers.
ISCAS_NYX = """amigo ana menina meninos minha mãe nicolas vinícius nisso não nunca ninguém nem
    nós no mais me muito mil nina nádia natália nilson miguel marcos henrique monique família
    professor doutor querida carlos pessoal tudo bom boa dia noite gente filha de que o a e eu
    você é mariana""".split()


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def _fixos():
    """The name is mandatory and nobody changes it: what is here wins, not what is in the file."""
    return {"nome": PADRAO["nome"], "variacoes": list(PADRAO["variacoes"]),
            "chamados": list(PADRAO["chamados"])}


def carregar(arquivo=ARQUIVO):
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        return {**PADRAO, **dados, **_fixos()}
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as erro:
        logging.warning("Configuração ilegível, usando a padrão: %r", erro)
    return dict(PADRAO)


def _limpas(formas):
    return list(dict.fromkeys(f.strip().lower() for f in formas if f.strip()))


def gravar_voz(motor, arquivo=ARQUIVO):
    """Changes only the voice (kokoro, microsoft or mista) and keeps the rest of the configuration."""
    if motor not in MOTORES_VOZ:
        raise ValueError(motor)
    dados = carregar(arquivo)
    dados["voz"] = motor
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


_dados = carregar()
NOME = _dados["nome"].strip()
TRATAMENTO = _dados["tratamento"].strip()      # empty: no form of address
# Forms the Vosk recognizer (sound) may hear, lowercase and with accents.
CHAMADOS = _limpas(_dados["chamados"] or [NOME, *_dados["variacoes"]])
# The same forms as they appear in the transcribed text, already without accents.
NOMES = sorted({sem_acento(f) for f in [NOME, *_dados["variacoes"], *CHAMADOS]}
               | GRAFIAS.get(NOME.lower(), set()))
VOZ_MOTOR = str(_dados.get("voz", PADRAO["voz"])).strip().lower()
if VOZ_MOTOR not in MOTORES_VOZ:
    VOZ_MOTOR = PADRAO["voz"]
ISCAS = [i for i in ISCAS_NYX if i not in CHAMADOS] if NOME.lower() == "nyx" else []


def alternativas(formas):
    """Regular-expression fragment that accepts any one of the forms."""
    return "|".join(re.escape(f) for f in sorted(formas, key=len, reverse=True))


def com_tratamento(frase):
    """"Até mais" -> "Até mais senhor." (no comma: the voice would make a long pause)."""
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
