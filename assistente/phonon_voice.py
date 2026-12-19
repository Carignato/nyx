"""Optional local Phonon voice (a designed butler voice) for Brazilian Portuguese: CPU only, no network. 24 kHz, mono.

The model and voice files live in the `phonon` folder and ship with Nyx (see phonon/NOTICE.md: the model is
licensed CC BY-NC 4.0, so non-commercial use only). Without the files, Kokoro speaks.
"""
import asyncio
import logging
import threading
from pathlib import Path

import numpy as np

PASTA = Path(__file__).resolve().parent / "phonon"
VOZES = ("butler-light.safetensors", "butler.safetensors")      # the first one present speaks
VOZ = next((PASTA / v for v in VOZES if (PASTA / v).exists()), PASTA / VOZES[-1])
ARQUIVOS = ("config.json", "tokenizer.json", "model.q8.gguf", "default-voice.safetensors", VOZ.name)

DURACAO = 0.1                   # above 0 speaks slower, below 0 faster

_modelo = None
_trava = threading.Lock()       # loading
_uso = threading.Lock()         # one generation at a time


def disponivel():
    if not all((PASTA / nome).exists() for nome in ARQUIVOS):
        return False
    try:
        import ptts  # noqa: F401
    except ImportError:
        return False
    return True


def carregar():
    """Loads the model once (under 1 s)."""
    global _modelo
    with _trava:
        if _modelo is None:
            import ptts
            modelo = ptts.TTS(model=str(PASTA), quant="q8", lang="pt",
                             conditions={"duration_delta": DURACAO})
            modelo.add_voice("butler", str(VOZ))
            _modelo = modelo
            logging.info("Voz Phonon (%s) carregada", VOZ.stem)
    return _modelo


def gerar(texto):
    """The whole utterance as float32 samples."""
    modelo = carregar()
    with _uso:
        return modelo.synth(texto, voice="butler")


async def pcm(texto, processar=lambda bloco: bloco):
    """16-bit PCM in chunks, as the model produces them; `processar` changes each chunk before it goes out."""
    modelo = await asyncio.to_thread(carregar)
    fila = asyncio.Queue()
    laco = asyncio.get_running_loop()
    parar = threading.Event()

    def produzir():
        fim = None
        try:
            with _uso, modelo.stream(texto, voice="butler") as audio:
                for bloco in audio:
                    if parar.is_set():
                        break
                    laco.call_soon_threadsafe(fila.put_nowait, para_pcm(processar(bloco)))
        except Exception as erro:
            fim = erro
        if not laco.is_closed():
            laco.call_soon_threadsafe(fila.put_nowait, fim)

    threading.Thread(target=produzir, daemon=True).start()
    try:
        while True:
            item = await fila.get()
            if item is None:
                return
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        parar.set()              # interrupted: stops generating


def _int16(audio):
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16)


def para_pcm(audio):
    return _int16(audio).tobytes()
