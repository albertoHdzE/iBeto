"""ZONOS3-Mini on Apple silicon, in its own environment (mlx-audio brings some 50 packages the app does not need).

Started by ibeto.audio.tts.ZonosTTS. One JSON object per line:
  in:  {"text": "...", "lang": "de"}
  out: {"ready": true} once loaded; then for every request {"pcm": base64 of 16-bit mono, "rate": 44100} as the sound is
       made, and {"end": true} or {"error": "..."}
"""
import base64
import json
import os
import sys

REPO, REVISION = "mlx-community/ZONOS3-Mini", "c3b1320037be83fdbe57586bd6678573de1789f4"  # Apache 2.0
# Built-in voices, most of them as in the first blind round; English is British, as the user prefers (2026-12-23). No Japanese one exists: "sakura" is an English voice.
SPEED = {"en": 0.9}  # the user likes it a little slow (2026-12-23)
VOICES = {"en": "imogen", "de": "liesel", "fr": "gaspard", "es": "ximena", "it": "ginevra", "pt": "leonor", "zh": "meilin",
          "ja": "sakura"}


def main() -> None:
    out, sys.stdout = os.fdopen(os.dup(1), "w"), sys.stderr  # what libraries print must not get between the lines
    os.dup2(2, 1)

    def say(**message):
        out.write(json.dumps(message) + "\n")
        out.flush()

    import numpy as np
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load_model
    try:
        folder = snapshot_download(REPO, revision=REVISION, local_files_only=True)
    except FileNotFoundError:
        folder = snapshot_download(REPO, revision=REVISION)
    model = load_model(folder)

    def speak(text, lang):
        for part in model.generate(text, voice=VOICES[lang], lang_code=lang, speed=SPEED.get(lang, 1.0), stream=True, streaming_interval=0.4):
            pcm = (np.clip(np.asarray(part.audio, dtype=np.float32).reshape(-1), -1, 1) * 32767).astype("<i2")
            say(pcm=base64.b64encode(pcm.tobytes()).decode(), rate=part.sample_rate)

    for _ in model.generate("Hello there, nice to meet you.", voice=VOICES["en"], stream=True):
        pass  # the first sentence is slow: not the user's
    say(ready=True)
    for line in sys.stdin:
        try:
            speak(**json.loads(line))
            say(end=True)
        except Exception as exc:  # one bad sentence must not end the voice
            say(error=repr(exc)[:300])


if __name__ == "__main__":
    main()
