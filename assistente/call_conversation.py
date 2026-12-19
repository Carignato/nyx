"""Conversation mode with a phone call in place of the PC microphone and speaker.

Started by call_server.py. The conversation itself is conversation.py, unchanged: spoken password,
permissions and "confirmo" work the same way. Only the audio devices are swapped.

Pipes (no audio device is opened):
  stdin   one line "go pt" or "go en", then the phone microphone: 16 kHz mono 16-bit PCM
  stdout  frames "<kind><length><payload>": A = 24 kHz PCM for the phone, F = drop what is queued,
          J = JSON event for the page
Closing stdin hangs up. Anything pending is denied, never approved.
"""
import asyncio
import json
import logging
import math
import os
import queue
import struct
import sys
import threading
import time
from array import array

import conversation as c
import flow as flow_module
import nyx

RATE_OUT = c.vozes.TAXA
CHUNK_OUT = RATE_OUT // 10 * 2          # 100 ms in bytes
LEAD = 0.25                             # seconds of audio sent ahead of the phone's playback
BLOCK_BYTES = c.BLOCO * 2


class HungUp(BaseException):
    """The call ended. BaseException: the conversation's error handlers must not swallow it."""


class Link:
    """The two pipes to call_server.py."""

    def __init__(self, audio_in, frames_out):
        self.input, self.output = audio_in, frames_out
        self.closed = threading.Event()
        self.lock = threading.Lock()

    def send(self, kind, payload=b""):
        try:
            with self.lock:
                self.output.write(struct.pack("<cI", kind, len(payload)) + payload)
                self.output.flush()
        except (OSError, ValueError):
            self.closed.set()

    def event(self, **data):
        self.send(b"J", json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def play(self, chunks, stop):
        """Sends PCM at real speed, so the conversation knows when she is still talking."""
        started, sent = time.monotonic(), 0.0
        for chunk in chunks:
            for i in range(0, len(chunk), CHUNK_OUT):
                if self.closed.is_set() or stop():
                    self.send(b"F")
                    return
                piece = chunk[i:i + CHUNK_OUT]
                self.send(b"A", piece)
                sent += len(piece) / 2 / RATE_OUT
                time.sleep(max(0.0, started + sent - LEAD - time.monotonic()))
        while time.monotonic() < started + sent + LEAD:   # the tail still on its way to the phone
            if self.closed.is_set() or stop():
                self.send(b"F")
                return
            time.sleep(0.02)


class CallQueue(queue.Queue):
    """Microphone queue that raises when the call is over, which ends any listening."""

    def __init__(self, link):
        super().__init__(maxsize=100)
        self.link = link

    def get(self, block=True, timeout=None):
        if self.link.closed.is_set():
            raise HungUp
        return super().get(block, timeout)


class CallMicrophone(c.Microfone):
    """The same utterance detection, fed by the phone instead of a sound device."""

    link = None                       # set before the conversation creates the microphone

    def __init__(self):
        self.copia = None
        self.fila = CallQueue(self.link)
        self.volumes = c.deque(maxlen=100)
        self.fluxo = None
        self.on = True
        self.incoming = queue.Queue(maxsize=100)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._feed, daemon=True).start()

    def ligar(self):
        self.on = True

    def cortar(self):
        self.on = False

    def _read(self):
        while True:
            block = self.link.input.read(BLOCK_BYTES)
            if len(block) < BLOCK_BYTES:
                break
            try:
                self.incoming.put_nowait(block)
            except queue.Full:
                pass
        self.link.closed.set()

    def _feed(self):
        """Delivers the phone audio; a stalled network becomes silence, not an error."""
        while not self.link.closed.is_set():
            try:
                block = self.incoming.get(timeout=0.5)
            except queue.Empty:
                block = bytes(BLOCK_BYTES)
            if self.on:
                self._capturar(block, c.BLOCO, None, None)


def decode(path):
    """MP3 (greeting and ready-made phrases) to the PCM format of the voices."""
    import av
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE_OUT)
    pcm = bytearray()
    with av.open(str(path)) as source:
        for frame in source.decode(audio=0):
            for part in resampler.resample(frame):
                pcm += bytes(part.planes[0])[:part.samples * 2]
    for part in resampler.resample(None):
        pcm += bytes(part.planes[0])[:part.samples * 2]
    return bytes(pcm)


def tone(frequency, milliseconds):
    return array("h", (int(9000 * math.sin(2 * math.pi * frequency * i / RATE_OUT))
                       for i in range(RATE_OUT * milliseconds // 1000))).tobytes()


def install(link):
    """Points the conversation's microphone, speaker, beep and state at the call."""

    def play_file(path, stop=None):
        link.play([decode(path)], stop or (lambda: False))

    def play_stream(flow, stop):
        def chunks():
            while not (stop() or link.closed.is_set()):
                try:
                    pcm = flow.pedacos.get(timeout=0.05)
                except queue.Empty:
                    continue
                if pcm is None:
                    return
                yield pcm
        link.play(chunks(), stop)
        if stop():
            link.send(b"F")

    class Beeper:
        @staticmethod
        def Beep(frequency, milliseconds):
            link.play([tone(frequency, milliseconds)], lambda: False)

    set_state = c.state.definir

    def show_state(name, activity=""):
        set_state(name, activity)
        link.event(state=name, activity=activity)

    speak = c.Voz.falar

    def caption(voice, text):
        spoken = c.limpar_para_voz(text)
        if spoken:
            link.event(said=spoken)
        speak(voice, text)

    async def end_instead_of_muting(conversation):
        # The muted mode is left with a key or a click on the PC. On a call it is safer to hang up:
        # calling again asks for the password again.
        conversation.voz.falar(conversation.say(c.EM_ESPERA, c.english.standby()))
        await conversation.voz.terminar()
        return False

    flow_module.CANAIS = 1          # the call carries one channel
    c.music.enabled = False         # it would come out of the PC, not of the phone
    CallMicrophone.link = link
    c.Microfone = CallMicrophone
    c.tocar, c.tocar_fluxo, c.winsound = play_file, play_stream, Beeper
    c.state.definir = show_state
    c.Voz.falar = caption
    c.Conversa.cortar_microfone = end_instead_of_muting


async def call(link, language):
    """The conversation, cancelled as soon as the phone hangs up."""
    greeting, waking = ((nyx.GREETING_EN, nyx.WAKING_EN) if language == "en"
                        else (nyx.RESPOSTA, nyx.ACORDANDO))
    first = waking if c.password.configurada() and waking.exists() else greeting
    interrupters = []
    create = c.Interruptor.__init__

    def keep(self, *args, **kwargs):
        create(self, *args, **kwargs)
        interrupters.append(self)

    c.Interruptor.__init__ = keep
    task = asyncio.ensure_future(c.principal(lambda: c.tocar(first), language))
    while not task.done():
        if link.closed.is_set():
            for interrupter in interrupters:
                interrupter.disparou.set()      # as "pare": no tool runs after this
            task.cancel()
            break
        await asyncio.wait([task], timeout=0.1)
    try:
        await asyncio.wait_for(task, 10)
    except (asyncio.CancelledError, asyncio.TimeoutError, HungUp):
        logging.info("Ligação encerrada pelo celular")


def main():
    # The pipes carry audio: nothing else may print into them or read from them.
    audio_in = os.fdopen(os.dup(0), "rb")
    frames_out = os.fdopen(os.dup(1), "wb")
    devnull = os.open(os.devnull, os.O_RDONLY)
    os.dup2(devnull, 0)
    os.dup2(2, 1)
    sys.stdout = sys.stderr

    c.preparar_dlls()
    import av, claude_agent_sdk, faster_whisper, numpy  # noqa: F401, E401  (preload)
    c.modelo_vosk()
    order = audio_in.readline().decode("ascii", "ignore").split()
    if order[:1] != ["go"]:
        return 0                      # the server closed without a call
    language = "en" if order[1:] == ["en"] else "pt"
    logging.basicConfig(filename=c.PASTA / "call_conversation.log", filemode="w",
                        level=logging.INFO, encoding="utf-8", format="%(asctime)s %(message)s")
    link = Link(audio_in, frames_out)
    install(link)
    c.timings.ativo = True
    c.marcar("conversa")
    try:
        asyncio.run(call(link, language))
        return 0
    except SystemExit as stop:
        return stop.code or 0
    except BaseException:
        logging.exception("Erro na ligação")
        return 1
    finally:
        c.state.definir("dormindo")
        logging.shutdown()


if __name__ == "__main__":
    os._exit(main())          # threads still listening must not keep the process alive
