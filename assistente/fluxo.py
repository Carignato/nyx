"""Toca a voz da Microsoft enquanto ela chega, sem esperar o arquivo inteiro."""
import asyncio
import io
import logging
import queue
import re

TAXA_VOZ = 24000                  # Hz do áudio do edge-tts
FATIA = TAXA_VOZ // 20 * 2        # 50 ms em bytes: intervalo para obedecer ao "pare"

# Uma palavra só, com ponto no fim: a voz Thalita corta ("Pronto." sai como "P").
CURTA = re.compile(r"(^|[.!?]\s+)([^\s.!?]+)\.\s*$")


def sem_cortar(texto):
    """Troca o ponto final de uma frase curta por exclamação, que é falada inteira."""
    return CURTA.sub(r"\1\2!", texto)


# A voz multilíngue adivinha o idioma pelo texto: estas frases, sozinhas, saem com sotaque
# espanhol ou inglês. São gravadas depois de uma frase em português, que é recortada.
AMBIGUAS = {"pronto", "liberado", "esta autorizado", "de nada", "modelo haiku",
            "modelo sonnet", "modelo opus", "modelo automatico"}
CONTEXTO = "Não se preocupe, senhor. Então, {}."


async def gravar_em_contexto(frase, voz, velocidade, destino):
    """Grava em `destino` (MP3) só a `frase`, falada em contexto português."""
    import av
    import edge_tts
    import numpy as np
    frase = frase.rstrip(".! ")
    audio, marcas = io.BytesIO(), []
    async for parte in edge_tts.Communicate(CONTEXTO.format(frase), voz, rate=velocidade,
                                            boundary="WordBoundary").stream():
        if parte["type"] == "audio":
            audio.write(parte["data"])
        elif parte["type"] == "WordBoundary":
            marcas.append((parte["offset"] / 1e7, parte["duration"] / 1e7))
    palavras = len(frase.split())
    if len(marcas) <= palavras:
        raise RuntimeError("o serviço não marcou as palavras")
    audio.seek(0)
    conversor = av.AudioResampler(format="s16", layout="mono", rate=TAXA_VOZ)
    with av.open(audio) as entrada:
        pcm = b"".join(q.to_ndarray().tobytes() for quadro in entrada.decode(audio=0)
                       for q in conversor.resample(quadro))
    amostras = np.frombuffer(pcm, dtype=np.int16)
    inicio = int((marcas[-palavras][0] - 0.04) * TAXA_VOZ)
    fim = int((sum(marcas[-1]) + 0.18) * TAXA_VOZ)
    trecho = amostras[max(0, inicio):fim].astype(np.float32)
    rampa = np.linspace(0, 1, TAXA_VOZ // 100)      # 10 ms, para o corte não estalar
    trecho[:len(rampa)] *= rampa
    trecho[-len(rampa):] *= rampa[::-1]
    silencio = np.zeros(TAXA_VOZ // 10, np.float32)
    final = np.concatenate([silencio, trecho, silencio, silencio]).astype(np.int16)
    with av.open(str(destino), "w", format="mp3") as saida:
        fluxo = saida.add_stream("libmp3lame", rate=TAXA_VOZ)
        fluxo.layout = "mono"
        quadro = av.AudioFrame.from_ndarray(final.reshape(1, -1), format="s16", layout="mono")
        quadro.sample_rate = TAXA_VOZ
        for pacote in [*fluxo.encode(quadro), *fluxo.encode(None)]:
            saida.mux(pacote)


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

        async for parte in edge_tts.Communicate(sem_cortar(texto), voz,
                                                 rate=velocidade).stream():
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
