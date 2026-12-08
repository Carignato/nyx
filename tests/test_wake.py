"""Checks that "Olá Nyx" wakes in Portuguese, "Hi Nyx" in English, and similar speech does not.

The audio is synthesized with the local Kokoro voices: no microphone, no sound, no network.
It is not a substitute for a test with a human voice. The two Vosk models and Kokoro are read from
`assistente`, or from the folder in NYX_ASSETS (an installed copy).
"""
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

os.environ["NYX_CONFIG"] = str(Path(tempfile.mkdtemp(prefix="nyx-wake-")) / "config.json")
sys.stdout.reconfigure(encoding="utf-8")
ASSISTANT = Path(__file__).resolve().parent.parent / "assistente"
sys.path.insert(0, str(ASSISTANT))
ASSETS = Path(os.environ.get("NYX_ASSETS") or ASSISTANT)

import kokoro_voice  # noqa: E402
import nyx  # noqa: E402

kokoro_voice.MODELO = ASSETS / "kokoro" / kokoro_voice.MODELO.name
kokoro_voice.VOZES = ASSETS / "kokoro" / kokoro_voice.VOZES.name
nyx.PASTA, nyx.MODEL_EN = ASSETS, ASSETS / "model-en"

from kokoro_onnx import Kokoro  # noqa: E402

EN = ["af_bella", "af_heart", "af_nicole", "af_sarah", "am_adam", "am_michael", "am_puck",
      "bf_emma", "bm_george"]
PT = ["pf_dora", "pm_alex", "pm_santa", "af_bella"]
# (group, expected wake, phrases, voices, language of the synthesis)
CASES = [
    ("Hi Nyx", "en", ["Hi Nyx.", "Hi, Nyx!"], EN, "en-us"),
    ("Hi Nyx, Brazilian accent", "en", ["Rái Níks.", "Rai, Nix!"], PT, "pt-br"),
    ("Olá Nyx", "pt", ["Olá Nyx.", "Olá, Níks!"], PT, "pt-br"),
    ("other English", None, ["Hi there.", "Nice to meet you.", "I need this.", "Hi Mike.",
                             "Bye, Nick.", "High school.", "My knee.", "I think so.",
                             "Hello everyone.", "Hi Anna.", "Nyx.", "Hi."], EN[:6], "en-us"),
    ("other Portuguese", None, ["Ai que susto.", "Aí não.", "Ai, amiga.", "Vai, Nicolas.",
                                "Aí, Vinícius.", "Rai, menina.", "Ainda não.", "Olá Nicolas.",
                                "Olá, amigo.", "Olá, minha mãe.", "Aí nisso.", "Nyx.", "Olá."],
     PT, "pt-br"),
]


def heard(detector, audio):
    detector.reiniciar()
    detector.ola, detector.ruido = 0.0, nyx.VOLUME_MINIMO / 3
    silence = np.zeros(TAXA // 2, np.int16)
    data = np.concatenate([silence, audio, silence, silence, silence, silence]).tobytes()
    for start in range(0, len(data), nyx.BLOCO * 2):
        block = data[start:start + nyx.BLOCO * 2]
        if len(block) < nyx.BLOCO * 2:
            break
        wake = detector.processar(block)
        if wake:
            return wake
    return None


TAXA = nyx.TAXA
kokoro = Kokoro(str(kokoro_voice.MODELO), str(kokoro_voice.VOZES))
detector = nyx.Detector()
assert detector.rec_en, f"English model missing in {nyx.MODEL_EN}"
failures = []
for group, expected, phrases, voices, language in CASES:
    results = Counter()
    wrong = []
    for phrase in phrases:
        for voice in voices:
            for speed in (0.9, 1.1):
                audio, rate = kokoro.create(phrase, voice=voice, speed=speed, lang=language)
                size = int(len(audio) * TAXA / rate)
                audio = np.interp(np.linspace(0, len(audio) - 1, size), np.arange(len(audio)), audio)
                wake = heard(detector, (np.clip(audio, -1, 1) * 26000).astype(np.int16))
                results[wake] += 1
                if wake != expected:
                    wrong.append((phrase, voice, speed, wake))
    total = sum(results.values())
    print(f"{group}: {results[expected]}/{total} certos", dict(results))
    for line in wrong:
        print("    ", line)
    # Waking in the wrong language is never accepted; misses and false wakes have a small margin.
    # "Olá Nyx" misses more with synthesized voices (see docs/DEVELOPMENT.md).
    minimum = 0.7 if expected == "pt" else 0.9
    if expected and (results[expected] < total * minimum or results["pt" if expected == "en" else "en"]):
        failures.append(group)
    if not expected and results["en"] > total * 0.05:
        failures.append(group)
print("TUDO OK" if not failures else f"FALHA: {failures}")
sys.exit(1 if failures else 0)
