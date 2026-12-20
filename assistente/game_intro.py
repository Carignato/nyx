"""Game mode intro: the user's song plays while game mode is being set up, then Nyx says the goodbye.

The song starts as soon as the request is heard and keeps going (looping if it is short) until the
setup task finishes. Then the song goes low, Nyx says PHRASE over it, and the song fades out.

The song is game_mode_music.mp3 next to this file (personal, never published). Without it,
game mode just speaks as before.
"""
import logging
import threading
from pathlib import Path

import numpy as np

import state
import voice

MUSIC = Path(__file__).resolve().parent / "game_mode_music.mp3"
PHRASE = "Boa jogatina."
RATE = 48000
TOTAL = 90.0          # seconds of song kept in memory (loops if setup takes longer)
LOW = 0.30            # volume while Nyx speaks
RAMP = 0.4            # full <-> low
FADE = 2.0            # fade out at the end
TAIL = 3.0            # song after Nyx finishes, including the fade
STEP = RATE // 20


def available():
    return MUSIC.exists()


def _song():
    """First TOTAL seconds as float32 (samples, 2)."""
    import av
    parts, size = [], 0
    with av.open(str(MUSIC)) as source:
        resampler = av.AudioResampler(format="flt", layout="stereo", rate=RATE)
        for frame in source.decode(audio=0):
            for out in resampler.resample(frame):
                block = out.to_ndarray().reshape(-1, 2)
                parts.append(block)
                size += len(block)
            if size >= TOTAL * RATE:
                break
    return np.concatenate(parts)[:int(TOTAL * RATE)].copy()


async def _speech():
    """PHRASE as float32 mono at RATE."""
    pcm = b"".join([block async for block in voice.pcm(PHRASE, "pt-br")])
    speech = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    seconds = len(speech) / voice.TAXA
    return np.interp(np.arange(int(seconds * RATE)) / RATE,
                     np.arange(len(speech)) / voice.TAXA, speech).astype(np.float32)


async def play(stop, work):
    """Plays the song until `work` (an asyncio task) is done, then the phrase over it and the fade.

    Stops early when `stop()` returns True.
    """
    import asyncio
    speech_task = asyncio.create_task(_speech())
    song = await asyncio.to_thread(_song)
    speech = await speech_task
    logging.info("Claude: %s", PHRASE)
    finished = threading.Event()
    work.add_done_callback(lambda _: finished.set())
    n = len(song)
    ramp = int(RAMP * RATE)

    def output():
        import sounddevice as sd
        pos, begin, talking = 0, None, False
        with sd.RawOutputStream(samplerate=RATE, channels=2, dtype="int16") as out:
            while True:
                if stop():
                    out.abort()
                    break
                if begin is None and finished.is_set():
                    begin = pos                          # setup is done: duck the song
                    voice_start = begin + ramp
                    voice_end = voice_start + len(speech)
                    end = voice_end + int(TAIL * RATE)
                if begin is not None and pos >= end:
                    break
                idx = np.arange(pos, pos + STEP)
                block = song[idx % n].copy()
                if begin is not None:
                    gain = np.interp(idx, [begin, voice_start, voice_end, voice_end + ramp,
                                           end - int(FADE * RATE), end],
                                     [1, LOW, LOW, 1, 1, 0]).astype(np.float32)
                    block *= gain[:, None]
                    offset = idx - voice_start
                    inside = (offset >= 0) & (offset < len(speech))
                    block[inside] += speech[offset[inside]][:, None]
                    now = voice_start <= pos < voice_end
                    if now != talking:                   # the face pulses while she talks
                        talking = now
                        state.definir("falando") if now else state.definir("trabalhando", "jogo")
                out.write((np.clip(block, -1, 1) * 32767).astype(np.int16).tobytes())
                pos += STEP

    await asyncio.to_thread(output)
