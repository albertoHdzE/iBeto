import numpy as np
import pytest

from ibeto.audio.stretch import Stretch

RATE = 44100


def stretched(sound, speed, size):
    s = Stretch(RATE, speed)
    return np.concatenate([*(s.feed(sound[i:i + size]) for i in range(0, len(sound), size)), s.end()])


@pytest.mark.parametrize("speed", [0.8, 0.9, 1.2])
def test_longer_but_not_lower(speed):
    t = np.arange(2 * RATE) / RATE
    sound = (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    out = stretched(sound, speed, 3528)
    assert abs(len(out) / len(sound) * speed - 1) < 0.03
    assert abs(np.argmax(np.abs(np.fft.rfft(out))) * RATE / len(out) - 220) < 1
    assert np.abs(np.diff(out)).max() < 1.3 * np.abs(np.diff(sound)).max()  # no clicks
    loud = np.sqrt(np.convolve(out ** 2, np.ones(2000) / 2000, "valid"))
    assert loud.min() > 0.9 * loud.max()  # no holes


def test_size_of_the_pieces_does_not_matter_and_short_sound_is_kept():
    sound = np.random.default_rng(0).normal(0, 0.1, RATE).astype(np.float32)
    assert np.array_equal(stretched(sound, 0.9, 700), stretched(sound, 0.9, RATE))
    assert np.array_equal(stretched(sound[:500], 0.9, 100), sound[:500]) and np.array_equal(stretched(sound, 1, 700), sound)
    assert len(stretched(sound[:0], 0.9, 10)) == 0
