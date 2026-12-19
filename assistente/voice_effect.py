"""J.A.R.V.I.S.-inspired finish for the Portuguese voice (24 kHz, mono in, stereo out, block by block).

Two linear steps in one impulse response per channel: an EQ matched to the film's dubbed voice, and a small,
wide room (left and right differ, no separate echoes). The voice itself stays the same.
Chosen in config.json, read when the conversation is loaded:
    "voice_effect": "jarvis"                 (default), "jarvis_subtle" or "original" (untouched)
    "voice_effect": {"preset": "jarvis", "effects": {"room": false}}      eq, room or limiter on or off
"""
import logging
from functools import lru_cache

import numpy as np
from scipy import signal

import config

RATE = 24000
VERSION = 2                       # raise it when a preset changes: ready-made phrases are recorded again
DEFAULT = "jarvis"
EFFECTS = ("eq", "room", "limiter")

# (Hz, dB): reference voice minus the voice in phonon_voice.VOZES[0], already counting the room.
MATCH_EQ = [(20, -24), (99, 5.5), (125, -6.9), (157, -5.7), (198, -5.0), (250, 0.3), (315, -1.0), (397, -5.3),
            (500, -0.4), (630, -0.7), (794, 0.4), (1000, -2.4), (1260, 2.9), (1587, 2.7), (2000, 0.2),
            (2520, 1.9), (3175, 1.8), (4000, 2.5), (5040, 2.3), (6350, 0.9), (8000, 1.0), (11000, -1.2),
            (12000, -6)]
# eq: how much of the curve; room: wet level.
PRESETS = {"original": None, "jarvis": {"eq": 1.0, "room": 0.797}, "jarvis_subtle": {"eq": 0.6, "room": 0.32}}


def settings(value=None):
    """(preset name, {effect: on}) from the `voice_effect` setting; anything invalid becomes the default."""
    if value is None:
        value = config.carregar().get("voice_effect", DEFAULT)
    options = value if isinstance(value, dict) else {"preset": value}
    preset = options.get("preset", DEFAULT)
    if not isinstance(preset, str) or preset not in PRESETS:
        logging.warning("Unknown voice effect %r, using %s", preset, DEFAULT)
        preset = DEFAULT
    switches = options.get("effects")
    switches = switches if isinstance(switches, dict) else {}
    return preset, {e: bool(switches.get(e, True)) for e in EFFECTS}


def name():
    """Suffix for the ready-made phrase cache; empty when the voice is untouched."""
    preset, on = settings()
    return "" if preset == "original" else f"-{preset}{VERSION}" + "".join(f"-no{e}" for e in EFFECTS if not on[e])


def _eq(points, taps=2048):
    """Minimum-phase FIR (no delay) with the given magnitude."""
    freqs = np.fft.rfftfreq(taps * 4, 1 / RATE)
    hz, db = np.array(points, float).T
    log = np.interp(np.log10(np.maximum(freqs, 1)), np.log10(hz), db) / 20 * np.log(10)
    cepstrum = np.fft.irfft(log)
    half = len(cepstrum) // 2
    cepstrum[1:half] *= 2
    cepstrum[half + 1:] = 0
    return np.fft.ifft(np.exp(np.fft.fft(cepstrum))).real[:taps] * np.hanning(2 * taps)[taps:]


def _room(seed, length, rt60=0.5, predelay=0.008):
    """Diffuse room: noise in bands, the treble dying first, with a soft start."""
    rng = np.random.default_rng(seed)
    t = np.arange(length) / RATE
    out = np.zeros(length)
    edges = [60, 250, 500, 1000, 2000, 4000, 6000, 8500, 11800]
    for low, high in zip(edges, edges[1:]):
        band = signal.butter(4, [low, high], "band", fs=RATE, output="sos")
        noise = signal.sosfilt(band, rng.standard_normal(length + 2000))[2000:]
        centre = np.sqrt(low * high)
        out += noise * 10 ** (-3 * t / (rt60 * min(1, (1500 / centre) ** (0.35 / 1.3))))
    start = int(predelay * RATE)
    out = np.concatenate([np.zeros(start), out])[:length]
    out *= np.clip((np.arange(length) - start) / (0.012 * RATE), 0, 1) ** 2
    return out / np.sqrt((out ** 2).sum())


@lru_cache(maxsize=4)
def _responses(preset, eq_on, room_on):
    """(left, right) impulse responses, at about the loudness of the untouched voice."""
    level = PRESETS[preset]
    eq = _eq([(f, g * level["eq"]) for f, g in MATCH_EQ]) if eq_on else np.eye(1, 2048)[0]
    length = int(0.65 * RATE) + len(eq)
    sides = []
    for seed in (11, 23):
        side = np.zeros(length)
        side[:len(eq)] = eq
        if room_on:
            side += level["room"] * np.convolve(eq, _room(seed, length))[:length]
        sides.append(side)
    speech = signal.lfilter([1], [1, -0.95], np.random.default_rng(0).standard_normal(RATE))
    out = np.stack([signal.oaconvolve(speech, s) for s in sides])
    sides = np.stack(sides) * speech.std() / out[:, :RATE].std()
    return sides


class Effect:
    """One utterance: process(block) gives (samples, 2), as many as it receives; flush() gives the room's tail.

    "original" gives the block back untouched."""

    def __init__(self, value=None):
        self.preset, self.on = settings(value)
        if self.preset != "original":
            self.sides = _responses(self.preset, self.on["eq"], self.on["room"])
            self.tail = np.zeros((2, self.sides.shape[1] - 1))

    def process(self, block):
        if self.preset == "original" or not len(block):
            return block
        try:
            return self._process(np.asarray(block, np.float64))
        except Exception:
            logging.exception("Voice effect failed; the voice goes on without it")
            self.preset = "original"
            return block

    def _process(self, x):
        out = signal.oaconvolve(np.stack([x, x]), self.sides, axes=1)
        out[:, :self.tail.shape[1]] += self.tail
        self.tail = out[:, len(x):]
        return self._limit(out[:, :len(x)]).T.astype(np.float32)

    def _limit(self, x):
        if not self.on["limiter"]:
            return x
        loud = np.abs(x)
        return np.where(loud < 0.8, x, np.sign(x) * (0.8 + 0.18 * np.tanh((loud - 0.8) / 0.18)))

    def flush(self):
        if self.preset == "original":
            return np.zeros(0, np.float32)
        n = int(0.35 * RATE)                     # the rest is already inaudible
        out = self._limit(self.tail[:, :n] * np.linspace(1, 0, n) ** 0.5)
        self.tail = np.zeros_like(self.tail)
        return out.T.astype(np.float32)


def render(audio, value=None):
    """A whole utterance at once, tail included."""
    effect = Effect(value)
    return np.concatenate([effect.process(audio), effect.flush()]) if effect.preset != "original" else audio
