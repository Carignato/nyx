"""Voz local Kokoro (af_bella): roda na CPU, sem rede e sem VRAM. 24 kHz, mono.

Os arquivos do modelo ficam em `kokoro\\`. Sem eles, o programa volta para a voz da Microsoft.
"""
import logging
import re
import threading
from pathlib import Path

import numpy as np

PASTA = Path(__file__).resolve().parent / "kokoro"
MODELO = PASTA / "kokoro-v1.0.onnx"
VOZES = PASTA / "voices-v1.0.bin"
VOZ = "af_bella"
VELOCIDADE = 1.08                 # +8%, como era na voz da Microsoft
TAXA = 24000

_modelo = None
_trava = threading.Lock()
_uso = threading.Lock()         # o fonemizador (espeak) não aceita duas threads
logging.getLogger("phonemizer").setLevel(logging.ERROR)


def disponivel():
    return MODELO.exists() and VOZES.exists()


URL_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def baixar():
    """Baixa o modelo e as vozes (cerca de 350 MB) se ainda não estiverem em kokoro/."""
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
    """Carrega o modelo uma vez (cerca de 2 s e 400 MB de RAM)."""
    global _modelo
    with _trava:
        if _modelo is None:
            from kokoro_onnx import Kokoro
            modelo = Kokoro(str(MODELO), str(VOZES))
            # O arquivo de vozes (zip) não aceita leitura de várias threads: lê a voz agora.
            modelo.voices = {VOZ: np.array(modelo.voices[VOZ])}
            _modelo = modelo
            logging.info("Voz Kokoro carregada (%s)", VOZ)
    return _modelo


def _int16(audio):
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16)


async def pcm(texto, lang):
    """Entrega o som (PCM 16 bits) frase por frase, assim que cada uma fica pronta."""
    import asyncio
    modelo = await asyncio.to_thread(carregar)
    # Uma frase por vez: a primeira fica pronta logo, sem esperar o texto inteiro.
    for frase in re.split(r"(?<=[.!?])\s+", texto.strip()):
        if not re.search(r"\w", frase):
            continue
        idioma = lang(frase) if callable(lang) else lang
        async for audio, _ in modelo.create_stream(frase, voice=VOZ, speed=VELOCIDADE, lang=idioma):
            yield _int16(audio).tobytes()


def gravar_mp3(texto, lang, destino):
    """Grava a fala inteira em MP3 (frases prontas e saudação)."""
    import av
    with _uso:
        audio, _ = carregar().create(texto, voice=VOZ, speed=VELOCIDADE, lang=lang)
    amostras = _int16(audio)
    parcial = Path(destino).with_suffix(".parcial")
    with av.open(str(parcial), "w", format="mp3") as saida:
        fluxo = saida.add_stream("libmp3lame", rate=TAXA)
        fluxo.layout = "mono"
        quadro = av.AudioFrame.from_ndarray(amostras.reshape(1, -1), format="s16", layout="mono")
        quadro.sample_rate = TAXA
        for pacote in [*fluxo.encode(quadro), *fluxo.encode(None)]:
            saida.mux(pacote)
    parcial.replace(destino)
