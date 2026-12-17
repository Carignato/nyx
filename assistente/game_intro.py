"""Game mode intro: the user's song starts low, Nyx announces over it, then it goes to full volume.

The song is game_mode_music.mp3 next to this file (personal, never published). Without it,
game mode just speaks as before.
"""
import logging
from pathlib import Path

import numpy as np

import state
import voice

MUSIC = Path(__file__).resolve().parent / "game_mode_music.mp3"
PHRASE = "Modo jogo ativo. Boa jogatina."
RATE = 48000
TOTAL = 15.0          # seconds of song
LOW = 0.30            # volume until Nyx finishes speaking
VOICE_AT = 2.0        # when Nyx starts speaking
RAMP = 0.6            # low -> full
FADE = 1.2            # fade out at the end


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


def mix(speech):
    """speech: float32 mono at voice.TAXA. Returns (int16 stereo, voice start, voice end) in seconds."""
    song = _song()
    n = len(song)
    seconds = len(speech) / voice.TAXA
    speech = np.interp(np.arange(int(seconds * RATE)) / RATE,
                       np.arange(len(speech)) / voice.TAXA, speech).astype(np.float32)
    end = VOICE_AT + seconds
    t = np.arange(n) / RATE
    song *= np.interp(t, [end, end + RAMP], [LOW, 1.0]).astype(np.float32)[:, None]
    song *= np.clip((n / RATE - t) / FADE, 0, 1).astype(np.float32)[:, None]
    start = int(VOICE_AT * RATE)
    speech = speech[:max(0, n - start)]
    song[start:start + len(speech)] += speech[:, None]
    return (np.clip(song, -1, 1) * 32767).astype(np.int16), VOICE_AT, end


async def _speech():
    pcm = b"".join([block async for block in voice.pcm(PHRASE, "pt-br")])
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


async def play(stop):
    """Plays the intro until the end or until `stop()` returns True."""
    import asyncio
    audio, start, end = await asyncio.to_thread(mix, await _speech())
    logging.info("Claude: %s", PHRASE)

    def output():
        import sounddevice as sd
        step = RATE // 20
        talking = False
        with sd.RawOutputStream(samplerate=RATE, channels=2, dtype="int16") as out:
            for i in range(0, len(audio), step):
                if stop():
                    out.abort()
                    break
                now = start <= i / RATE < end
                if now != talking:            # the face pulses while she talks
                    talking = now
                    state.definir("falando") if now else state.definir("trabalhando", "jogo")
                out.write(audio[i:i + step].tobytes())

    await asyncio.to_thread(output)
