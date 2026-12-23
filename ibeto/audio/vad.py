"""When does somebody start to speak, and when have they finished? Silero's detector (the one faster-whisper brings), fed piece by piece."""
import numpy as np
from faster_whisper.vad import get_vad_model

RATE, FRAME, CONTEXT = 16_000, 512, 64  # what the model wants: 32 ms at a time, with the last 4 ms before
VOICE, QUIET = 0.5, 0.35  # probability above which a frame is speech, and below which it is not
STARTS = 4  # frames of speech in a row (0.13 s): a click or a knock is shorter
ENDS = 19  # frames without speech (0.6 s): people pause inside a question
# Is it only the loudspeaker? What the microphone heard in 0.4 s is looked for in the last 1.2 s of what was played. Measured with the
# 15 spoken questions, in rooms made by computer: echo 0.44 or more in 99 % of cases, a person 0.10 in the middle and 0.37 or less in 95 %.
ECHO, HEARD, PLAYED, LATE = 0.3, 6400, 19200, 1600  # the last: what was played may reach us up to 0.1 s after its echo


def likeness(heard: np.ndarray, played: np.ndarray) -> float:
    """The best normalised correlation of `heard` with any stretch of `played`, 0 to 1, whatever the loudness and the delay."""
    heard, played = (np.diff(x.astype(np.float64), prepend=0) + 0.03 * x for x in (heard, played))  # all pitches count alike
    n, size = len(heard), len(heard) + len(played)
    match = np.fft.irfft(np.fft.rfft(played, size) * np.conj(np.fft.rfft(heard, size)), size)[:len(played) - n + 1]
    total = np.concatenate([[0], np.cumsum(played * played)])
    energy = total[n:] - total[:-n]
    top = energy.max()
    return float(np.max(np.abs(match) / np.sqrt(np.maximum(energy, 1e-3 * top) * (heard @ heard) + 1e-12))) if top > 1e-6 else 0.0


def _floats(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768


class VoiceTurns:
    """`feed` takes 16-bit mono at 16 kHz in pieces of any size and gives what happened in each: "start", "end".
    `played`: what the loudspeaker was given in the same moments. Its echo is no start."""

    def __init__(self, model=None):
        self.model = model or get_vad_model().session
        self.h = self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.left, self.before = np.zeros(0, dtype=np.float32), np.zeros(CONTEXT, dtype=np.float32)
        self.speaking, self.run = False, 0
        self.heard, self.played = (np.zeros(PLAYED, dtype=np.float32) for _ in range(2))

    def feed(self, pcm: bytes, played: bytes = b"") -> list[str]:
        self.heard, self.played = (np.concatenate([old, _floats(new)])[-PLAYED:] for old, new in (
            (self.heard, pcm), (self.played, played or bytes(len(pcm)))))
        sound = np.concatenate([self.left, _floats(pcm)])
        whole = len(sound) // FRAME * FRAME
        self.left, events = sound[whole:], []
        for frame in sound[:whole].reshape(-1, FRAME):
            p, self.h, self.c = self.model.run(None, {"input": np.concatenate([self.before, frame])[None], "h": self.h, "c": self.c})
            self.before = frame[-CONTEXT:]
            p = float(np.ravel(p)[0])
            self.run = self.run + 1 if (p < QUIET if self.speaking else p >= VOICE) else 0
            if self.run >= (ENDS if self.speaking else STARTS):
                if not self.speaking and likeness(self.heard[-LATE - HEARD:-LATE], self.played) >= ECHO:
                    self.run = 0  # looked at again a moment later: a person may speak over it
                    continue
                self.speaking, self.run = not self.speaking, 0
                events.append("start" if self.speaking else "end")
        return events
