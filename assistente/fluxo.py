"""Toca a voz da Microsoft enquanto ela chega, sem esperar o arquivo inteiro."""
import asyncio
import logging
import queue

TAXA_VOZ = 24000                  # Hz do áudio do edge-tts
FATIA = TAXA_VOZ // 20 * 2        # 50 ms em bytes: intervalo para obedecer ao "pare"


class Fluxo:
    """Baixa uma fala e entrega o som já decodificado, pedaço por pedaço."""

    def __init__(self, texto, voz, velocidade):
        self.pedacos = queue.Queue()      # PCM 16 bits mono; None marca o fim
        self.chegou = asyncio.Event()     # há som para tocar, ou desistiu
        self.ok = False
        self.tarefa = asyncio.create_task(self._baixar(texto, voz, velocidade))

    async def _baixar(self, texto, voz, velocidade):
        try:
            for tentativa in (1, 2):
                try:
                    async with asyncio.timeout(30):
                        await self._receber(texto, voz, velocidade)
                    return
                except Exception as erro:
                    logging.warning("Falha na voz (tentativa %s): %r", tentativa, erro)
                    if self.ok:           # já tocou um pedaço: repetir duplicaria a fala
                        return
        finally:
            self.pedacos.put(None)
            self.chegou.set()

    async def _receber(self, texto, voz, velocidade):
        import av
        import edge_tts
        decodificador = av.CodecContext.create("mp3", "r")
        conversor = av.AudioResampler(format="s16", layout="mono", rate=TAXA_VOZ)

        def entregar(dados):
            for pacote in decodificador.parse(dados):
                for quadro in decodificador.decode(pacote):
                    for pronto in conversor.resample(quadro):
                        self.pedacos.put(pronto.to_ndarray().tobytes())
                        self.ok = True
                        self.chegou.set()

        async for parte in edge_tts.Communicate(texto, voz, rate=velocidade).stream():
            if parte["type"] == "audio":
                entregar(parte["data"])
        entregar(b"")                     # solta o último quadro retido
        if not self.ok:
            raise RuntimeError("o serviço não mandou áudio")


def tocar_fluxo(fluxo, parar):
    """Toca no alto-falante padrão até acabar ou `parar()` dar True. Bloqueia."""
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
            saida.abort()                 # sem abort, o que está no buffer ainda tocaria
