"""Voice effect: format, length, no clipping, untouched original. Run: python tests/test_voice_effect.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
import voice_effect as v

t = np.arange(v.RATE * 2) / v.RATE
speech = (0.9 * np.sin(2 * np.pi * 130 * t) * np.abs(np.sin(2 * np.pi * 2 * t))).astype(np.float32)

assert v.render(speech, "original") is speech
for preset in ("jarvis", "jarvis_subtle"):
    effect = v.Effect(preset)
    out = np.concatenate([effect.process(speech[i:i + 1920]) for i in range(0, len(speech), 1920)])
    assert out.shape == (len(speech), 2) and out.dtype == np.float32
    assert np.isfinite(out).all() and np.abs(out).max() < 1
    assert np.abs(out - v.render(speech, preset)[:len(out)]).max() < 1e-4      # no seams between blocks
    assert np.abs(out[:, 0] - out[:, 1]).max() > 0.01                          # really stereo
    assert effect.flush().shape == (int(v.RATE * 0.35), 2)
assert v.settings("nonsense")[0] == v.DEFAULT
dry_room = v.render(speech, {"preset": "jarvis", "effects": {"room": False}})
assert np.allclose(dry_room[:, 0], dry_room[:, 1])
broken = v.Effect("jarvis")
broken._process = lambda x: 1 / 0
assert broken.process(speech) is speech
print("ok")
