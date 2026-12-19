"""Calm music under Nyx's voice on the PC. It never delays the voice: it has its own output stream.

The track is background_music.mp3 ("Clean Soul", Kevin MacLeod, incompetech.com, CC BY 4.0), already at an
even loudness. Volume in config.json, 0 to 100: "background_music": 15 (default); 0 turns it off.
"""
import logging
import threading
from pathlib import Path

import numpy as np

import config

FILE = Path(__file__).resolve().parent / "background_music.mp3"
RATE = 24000
DEFAULT = 15
SCALE = 0.82                # gain at 100%
HOLD = 0.25                 # seconds it waits for the next sentence before fading
FADE_IN, FADE_OUT = 0.25, 0.35


def volume():
    value = config.carregar().get("background_music", DEFAULT)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        value = DEFAULT if value is not False else 0
    return min(100, max(0, value)) / 100 * SCALE


class Music:
    """start() when a sentence begins, stop() when it ends; between sentences it continues where it was."""

    def __init__(self):
        self.enabled = True         # a phone call turns it off: its sound does not come out here
        self.track = None
        self.stream = None
        self.position, self.gain, self.hold = 0, 0.0, 0
        self.on = False
        self.lock = threading.Lock()

    def load(self):
        """Decodes the track once; called while Nyx is still loading."""
        with self.lock:
            if self.track is not None or not self.enabled or not FILE.exists():
                return
            self.level = volume()
            if not self.level:
                self.enabled = False
                return
            try:
                import av
                resampler = av.AudioResampler(format="s16", layout="stereo", rate=RATE)
                with av.open(str(FILE)) as source:
                    parts = [p.to_ndarray() for f in source.decode(audio=0) for p in resampler.resample(f)]
                self.track = np.concatenate(parts, axis=1).reshape(-1, 2)
            except Exception:
                logging.exception("Background music unavailable")
                self.enabled = False

    def start(self):
        if not self.enabled:
            return
        self.on = True
        if self.stream is None:
            self.stream = False     # being opened
            threading.Thread(target=self._open, daemon=True).start()

    def stop(self):
        self.hold = int(HOLD * RATE)
        self.on = False

    def _open(self):
        try:
            self.load()
            if self.track is None:
                return
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="int16", callback=self._fill)
            self.stream.start()
        except Exception:
            logging.exception("Background music unavailable")
            self.enabled = False

    def _fill(self, out, frames, _time=None, _status=None):
        if self.on:
            target = self.level
        else:
            self.hold -= frames
            target = self.gain if self.hold > 0 else 0.0
        if not self.gain and not target:
            out[:] = 0
            return
        step = self.level * frames / RATE / (FADE_IN if target > self.gain else FADE_OUT)
        end = min(target, self.gain + step) if target > self.gain else max(target, self.gain - step)
        ramp = np.linspace(self.gain, end, frames)[:, None]
        index = np.arange(self.position, self.position + frames) % len(self.track)
        out[:] = (self.track[index] * ramp).astype(np.int16)
        self.gain, self.position = end, int(index[-1]) + 1


music = Music()
