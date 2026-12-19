"""Background music: fades, keeps its place between sentences, goes silent. No sound is played."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
from background_music import RATE, Music

m = Music()
m.track, m.level = np.full((RATE, 2), 10000, np.int16), 0.2
out = np.empty((1200, 2), np.int16)


def run(seconds):
    for _ in range(int(seconds * RATE / 1200)):
        m._fill(out, 1200)
    return abs(int(out[-1, 0]))


assert run(0.2) == 0                         # quiet before any speech
m.on = True
assert run(0.5) in (1999, 2000)              # full volume; also wraps around the end of the track
assert run(1.5) in (1999, 2000)
m.stop()
assert run(0.1) in (1999, 2000)              # short pause between sentences: still there
m.on = True
assert run(0.3) in (1999, 2000)
m.stop()
place = m.position
assert run(1.0) == 0 and m.position != 0     # faded out
m.enabled = False
m.on = False
m.start()
assert not m.on and m.stream is None         # a phone call never opens the speaker
print("ok")
