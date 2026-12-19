"""Goodbye detection and voice language, offline (spends no tokens, needs no models)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
import conversation as c  # noqa: E402

# Utterances Whisper really wrote on 2026-12-19, when "xau" did not end the conversation.
CASES = [
    ("Ciao Nyx!", True),
    ("eu falei tchau Nyx.", False),          # narrative sentence: not a goodbye
    ("Tá, tchau", True),
    ("Nyx, Tchau", True),
    ("Nyx, Ciao, des Liga.", True),          # "ciao, desliga"
    ("Não, só quero que você para de escutar, entra em modo espera aí, sei lá, tchau", False),
    # still working as before
    ("tchau", True), ("xau", True), ("xau Nyx", True), ("até mais", True), ("tchau tchau", True),
    ("chau", True), ("adeus", True), ("bye", True), ("ok, tchau", True), ("encerrar", True),
    # a goodbye word inside a request must not end the conversation
    ("não quero dizer tchau", False),
    ("manda tchau para a Maria no WhatsApp", False),
    ("tchau, abre o navegador e vai no google", False),
    ("diz tchau pro João", False),
    ("ok", False), ("tá bom", False), ("desliga a luz", False), ("", False),
]
for text, expected in CASES:
    got = c.e_despedida(text)
    print("OK  " if got == expected else "FAIL", repr(text), "->", got)
    assert got == expected, text

# Voice language: short farewells stay in Portuguese even if the user was heard as English.
class Voice:
    modo = None
    usuario_en = True


for sentence, expected in [("Ciao, Lucas!", "pt-br"), ("Tchau, Lucas.", "pt-br"),
                           ("Hello, how are you?", "en-us"),
                           ("I can open the browser and search for that now.", "en-us")]:
    got = c.Voz.idioma_da_frase(Voice(), sentence)
    print("OK  " if got == expected else "FAIL", repr(sentence), "->", got)
    assert got == expected, sentence
Voice.usuario_en = False
assert c.Voz.idioma_da_frase(Voice(), "Hello, how are you?") == "en-us"


# Language detection of the user's speech.
class Model:
    def __init__(self, en, pt):
        self.p = [("en", en), ("pt", pt)]

    def detect_language(self, audio):
        return "en", max(v for _, v in self.p), self.p


def detect(seconds, en, pt, preferred="pt"):
    t = c.Transcritor.__new__(c.Transcritor)
    t.modelo, t.preferred, t.idioma = Model(en, pt), preferred, preferred
    return t._idioma(np.zeros(int(16000 * seconds), dtype=np.float32))


cases = [("short, even if surely English", detect(1.0, 0.95, 0.05), "pt"),
         ("short Ciao, 70% English", detect(1.5, 0.7, 0.3), "pt"),
         ("long Portuguese", detect(4.0, 0.1, 0.9), "pt"),
         ("long, English only 1.5x more likely", detect(4.0, 0.55, 0.35), "pt"),
         ("long English speech", detect(4.0, 0.9, 0.1), "en"),
         ("long English, 2.5x", detect(3.0, 0.7, 0.28), "en"),
         ("English mode, long Portuguese", detect(4.0, 0.1, 0.9, "en"), "pt"),
         ("English mode, short utterance", detect(1.0, 0.1, 0.9, "en"), "en")]
for name, got, expected in cases:
    print("OK  " if got == expected else "FAIL", name, "->", got)
    assert got == expected, name
print("tudo certo")
