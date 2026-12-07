"""Plays the local voices as the sound is generated, without waiting for the whole text."""
import asyncio
import logging
import queue

TAXA_VOZ = 24000                  # Hz of the voices
FATIA = TAXA_VOZ // 20 * 2        # 50 ms in bytes: interval to obey "pare"


class FluxoLocal:
    """Sentence-by-sentence audio of the local voices: `pedacos` is a queue of PCM, None marks the end."""

    def __init__(self, texto, lang):
        self.pedacos = queue.Queue()
        self.chegou = asyncio.Event()     # there is sound to play, or it gave up
        self.som = asyncio.Event()
        self.ok = False
        self.tarefa = asyncio.create_task(self._gerar(texto, lang))

    async def _gerar(self, texto, lang):
        import voice
        try:
            async for pcm in voice.pcm(texto, lang):
                self.pedacos.put(pcm)
                self.ok = True
                self.som.set()
                self.chegou.set()
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.exception("Falha na voz local")
        finally:
            self.pedacos.put(None)
            self.chegou.set()


def tocar_fluxo(fluxo, parar):
    """Plays on the default speaker until it ends or `parar()` returns True. Blocks."""
    import sounddevice as sd
    with sd.RawOutputStream(samplerate=TAXA_VOZ, channels=1, dtype="int16") as saida:
        while not parar():
            try:
                pcm = fluxo.pedacos.get(timeout=0.05)
            except queue.Empty:
                continue
            if pcm is None:
                break
            for i in range(0, len(pcm), FATIA):
                if parar():
                    break
                saida.write(pcm[i:i + FATIA])
        if parar():
            saida.abort()                 # without abort, what is in the buffer would still play
