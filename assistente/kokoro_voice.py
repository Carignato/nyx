"""Local Kokoro voice (af_bella), used for Brazilian Portuguese and for English: it runs on the CPU, with no
network and no VRAM. 24 kHz, mono.

The model files live in the `kokoro` folder.
"""
import logging
import re
import threading
from pathlib import Path

import numpy as np

PASTA = Path(__file__).resolve().parent / "kokoro"
MODELO = PASTA / "kokoro-v1.0.onnx"
VOZES = PASTA / "voices-v1.0.bin"
VOZES_POR_IDIOMA = {"pt-br": "af_bella", "en-us": "af_bella"}   # the same feminine voice speaks both
VELOCIDADE = 1.08                 # +8%: less drawn-out speech
TAXA = 24000

_modelo = None
_trava = threading.Lock()
_uso = threading.Lock()         # the phonemizer (espeak) does not accept two threads
logging.getLogger("phonemizer").setLevel(logging.ERROR)


def disponivel():
    return MODELO.exists() and VOZES.exists()


URL_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def baixar():
    """Downloads the model and the voices (about 350 MB) if they are not yet in kokoro/."""
    import urllib.request
    PASTA.mkdir(exist_ok=True)
    for arquivo in (VOZES, MODELO):
        if arquivo.exists():
            continue
        parcial = arquivo.with_suffix(arquivo.suffix + ".parcial")
        with urllib.request.urlopen(URL_BASE + arquivo.name, timeout=60) as origem,                 open(parcial, "wb") as destino:
            while True:
                bloco = origem.read(1 << 20)
                if not bloco:
                    break
                destino.write(bloco)
        parcial.replace(arquivo)


def carregar():
    """Loads the model once (about 2 s and 400 MB of RAM)."""
    global _modelo
    with _trava:
        if _modelo is None:
            from kokoro_onnx import Kokoro
            modelo = Kokoro(str(MODELO), str(VOZES))
            # The voices file (zip) does not accept reads from several threads: reads the voice now.
            modelo.voices = {v: np.array(modelo.voices[v]) for v in VOZES_POR_IDIOMA.values()}
            _modelo = modelo
            logging.info("Vozes Kokoro carregadas (%s)", ", ".join(VOZES_POR_IDIOMA.values()))
    return _modelo


def _int16(audio):
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16)


async def pcm(texto, lang):
    """Delivers the sound (16-bit PCM) sentence by sentence, as soon as each one is ready."""
    import asyncio
    modelo = await asyncio.to_thread(carregar)
    # One sentence at a time: the first is ready right away, without waiting for the whole text.
    for frase in re.split(r"(?<=[.!?])\s+", texto.strip()):
        if not re.search(r"\w", frase):
            continue
        idioma = lang(frase) if callable(lang) else lang
        async for audio, _ in modelo.create_stream(frase, voice=VOZES_POR_IDIOMA[idioma],
                                                   speed=VELOCIDADE, lang=idioma):
            yield _int16(audio).tobytes()


def gravar_mp3(texto, lang, destino):
    """Writes the whole utterance to MP3 (ready-made phrases and greeting)."""
    with _uso:
        audio, _ = carregar().create(texto, voice=VOZES_POR_IDIOMA[lang], speed=VELOCIDADE, lang=lang)
    salvar_mp3(audio, destino)


def salvar_mp3(audio, destino):
    """Float32 samples at 24 kHz, (n,) or (n, 2), to an MP3 file."""
    import av
    amostras = _int16(audio)
    parcial = Path(destino).with_suffix(".parcial")
    with av.open(str(parcial), "w", format="mp3") as saida:
        fluxo = saida.add_stream("libmp3lame", rate=TAXA)
        fluxo.layout = canais = "stereo" if amostras.ndim == 2 else "mono"
        fluxo.bit_rate = 160000
        quadro = av.AudioFrame.from_ndarray(amostras.reshape(1, -1), format="s16", layout=canais)
        quadro.sample_rate = TAXA
        for pacote in [*fluxo.encode(quadro), *fluxo.encode(None)]:
            saida.mux(pacote)
    parcial.replace(destino)
