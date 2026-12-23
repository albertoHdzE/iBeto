"""Speech-to-text via faster-whisper."""

import os

import numpy as np
from faster_whisper import WhisperModel


class WhisperSTT:
    def __init__(self, model_size: str = "large-v3-turbo", language: str = "",
                 threads: int = 0, gpu: bool = False):
        # On the CPU, using
        # many cores is the big speed lever here (large-v3-turbo: ~8s at the
        # default thread count vs ~2.5s at 16-24 threads on the M3 Ultra).
        cpu_threads = threads if threads > 0 else min(os.cpu_count() or 4, 16)
        # "" = auto-detect the spoken language (reliable on large-v3-turbo, so you
        # can just speak any language). A fixed code ("en", "ja", ...) forces it.
        self.language = language
        self.model = None
        if gpu:  # Apple's (Metal), experimental in CTranslate2 4.9: 0.5 s for 4 s of speech against 1.5 s
            try:
                self.model = WhisperModel(model_size, device="mps", compute_type="float16")
                self.transcribe(np.zeros(16000, dtype=np.float32), "en")  # the first run is slow, and shows if it works
            except (ValueError, RuntimeError) as exc:
                print(f"(Whisper on the CPU: {exc})", flush=True)
                self.model = None
        self.model = self.model or WhisperModel(model_size, device="cpu", compute_type="int8",
                                                cpu_threads=cpu_threads)

    def transcribe(self, audio: "np.ndarray | str", language: str | None = None,
                   only_speech: bool = False) -> str:
        """Transcribe a 16 kHz mono float32 array (or an audio file path).

        `language` overrides the instance default for this call (None = use the
        default; "" = auto-detect). Lets one shared model serve per-user locks.
        `only_speech` drops the parts without a voice: Whisper makes up words for noise.
        """
        lang = self.language if language is None else language
        segments, _ = self.model.transcribe(audio, language=lang or None, vad_filter=only_speech)
        return "".join(segment.text for segment in segments).strip()
