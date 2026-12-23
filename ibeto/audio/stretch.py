"""Slower or faster speech at the same pitch, piece by piece (WSOLA: overlapping frames, each moved a little to fit the one before)."""
import numpy as np

FRAME, SEARCH = 0.04, 0.01  # seconds: length of a frame, and how far one may be moved


class Stretch:
    """`feed` takes sound (float, one channel) and gives what is ready; `end` gives the rest. `speed` 0.9 = a tenth fewer words a minute."""

    def __init__(self, rate: int, speed: float):
        self.half, self.reach, self.speed = int(rate * FRAME / 2), int(rate * SEARCH), speed
        self.window = 0.5 - 0.5 * np.cos(np.pi * (np.arange(2 * self.half) + 0.5) / self.half)  # two half over each other make 1
        self.sound, self.gone = np.zeros(0, dtype=np.float32), 0  # not used up yet; samples dropped before it
        self.frames, self.last, self.tail = 0, 0, None  # frames made; where the last one began; its second half

    def feed(self, sound: np.ndarray) -> np.ndarray:
        if self.speed == 1:
            return sound
        self.sound = np.concatenate([self.sound, sound])
        out = []
        while (want := round(self.frames * self.half * self.speed)) + self.reach + 2 * self.half <= self.gone + len(self.sound):
            at = want if self.tail is None else self._fitting(want)
            frame = self.sound[at - self.gone:][:2 * self.half] * self.window
            out.append(self.sound[at - self.gone:][:self.half] if self.tail is None else self.tail + frame[:self.half])
            self.tail, self.last, self.frames = frame[self.half:], at, self.frames + 1
            keep = min(self.last + self.half, round(self.frames * self.half * self.speed) - self.reach)
            if keep > self.gone:
                self.sound, self.gone = self.sound[keep - self.gone:], keep
        return np.concatenate(out).astype(np.float32) if out else np.zeros(0, dtype=np.float32)

    def _fitting(self, want: int) -> int:
        """The beginning near `want` that goes on most like the last frame would have."""
        natural = self.sound[self.last + self.half - self.gone:][:self.half]
        first = max(want - self.reach, self.gone)
        near = self.sound[first - self.gone:want + self.reach + self.half - self.gone]
        match = np.correlate(near, natural, "valid")
        total = np.concatenate([[0.0], np.cumsum(near.astype(np.float64) ** 2)])
        return first + int(np.argmax(match / np.sqrt(total[self.half:] - total[:-self.half] + 1e-6)))

    def end(self) -> np.ndarray:
        if self.speed == 1 or not len(self.sound):
            return np.zeros(0, dtype=np.float32)
        if self.tail is None:  # shorter than one frame
            return self.sound
        rest = self.sound[self.last + self.half - self.gone:]
        return rest.astype(np.float32)
