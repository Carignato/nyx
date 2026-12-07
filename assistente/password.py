"""Spoken password, asked once for each call of the assistant.

Only the cryptographic digest is stored, on this PC. The password goes neither to Claude, nor to the
voice service, nor to the logs. It does not recognize who is speaking.

To set or change it: Painel do Nyx > Criar senha (in its own window, never inside a chat).
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import getpass
import hashlib
import hmac
import json
import os
import re
import unicodedata
from pathlib import Path

ARQUIVO = Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "password.json"
ITERACOES = 600_000


def simplificar(texto):
    """Ignores case, accents, punctuation and spaces, which the transcription varies."""
    sem_acento = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return "".join(re.findall(r"[a-z0-9]+", sem_acento))


def resumo(texto, sal, iteracoes):
    return hashlib.pbkdf2_hmac("sha256", simplificar(texto).encode(), sal, iteracoes)


def configurada(arquivo=ARQUIVO):
    return arquivo.exists()


def gravar(texto, arquivo=ARQUIVO):
    sal = os.urandom(16)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps({"sal": sal.hex(), "iteracoes": ITERACOES,
                                   "resumo": resumo(texto, sal, ITERACOES).hex()}),
                       encoding="utf-8")


def confere(texto, arquivo=ARQUIVO):
    """Also False when the file is unreadable: when in doubt, it does not release."""
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        obtido = resumo(texto, bytes.fromhex(dados["sal"]), dados["iteracoes"])
        return hmac.compare_digest(obtido, bytes.fromhex(dados["resumo"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def testar_pela_voz():
    """Shows in this window what the microphone understood. Nothing is saved or sent."""
    import conversation

    print("\nCarregando o reconhecimento de voz...")
    mic, transcritor = conversation.Microfone(), conversation.Transcritor()
    transcritor.pronto.wait()
    while input("\nAperte Enter e diga a senha (ou digite s para sair): ").strip() != "s":
        print("Ouvindo...")
        pcm = mic.gravar(8)
        if pcm is None:
            print("Não ouvi nada.")
            continue
        ouvido = transcritor.texto(pcm)
        print(f"Entendi: {ouvido!r} ->", "CONFERE" if confere(ouvido) else "não confere")


def principal():
    if configurada() and not confere(getpass.getpass("Senha atual (não aparece): ")):
        print("Senha atual incorreta.")
        return
    print("Escolha duas ou três palavras comuns, sem números. O que você digitar não aparece.")
    primeira = getpass.getpass("Nova senha: ")
    if len(simplificar(primeira)) < 8:
        print("Curta demais: use pelo menos 8 letras. Nada foi alterado.")
        return
    if simplificar(getpass.getpass("Repita: ")) != simplificar(primeira):
        print("As duas não são iguais. Nada foi alterado.")
        return
    gravar(primeira)
    print("Senha cadastrada. O assistente vai pedi-la na próxima chamada.")
    testar_pela_voz()


if __name__ == "__main__":
    try:
        principal()
    except (KeyboardInterrupt, EOFError):
        print("\nSaindo.")
