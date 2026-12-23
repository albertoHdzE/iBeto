"""The voices on Apple silicon: Ming 3.0's Charlotte for English, ZONOS3-Mini for the rest, in its own environment (mlx-audio brings some 50 packages the app does not need).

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
# Built-in voices, most of them as in the first blind round. No Japanese one exists: "sakura" is an English voice.
VOICES = {"de": "liesel", "fr": "gaspard", "es": "ximena", "it": "ginevra", "pt": "leonor", "zh": "meilin",
          "ja": "sakura"}
# English: British, female, a little slow, chosen by the user (2026-12-23). MIT licence.
CHARLOTTE, CHARLOTTE_REVISION, SPEED = "mlx-community/Ming-3.0-tts-0.5B-bf16", "283b3c342c6fb69a7a87832c97f9799567efe05d", 0.9


def charlotte(model):
    """Gives speak(text) -> pieces of sound as they are made. mlx-audio (0.6.13) decodes this model only when a text is complete;
    decoded step by step the sound is the same but for rounding, and is heard after 0.1 s instead of up to 2."""
    import mlx.core as mx
    import numpy as np
    from mlx_audio.tts.models.bailingmm.bailingmm import _add_period, ming3_instruction
    from stretch import Stretch
    rate, how = model.sample_rate, ming3_instruction(ip="UK_Charlotte")

    def pieces(text):
        heard, cache = (None, None, None), None
        for step, last in model.sample(prompt="Please generate speech based on the following description.\n", text=_add_period(" ".join(text.split())),
                                       instruction=how, prompt_text=None, max_decode_steps=1000, cfg=2.0, sigma=0.25, temperature=0.0, flow_steps=10,
                                       prompt_latent=None, spk_emb=model._speaker_embeddings(None, True)):
            wave, heard, cache = model.audio.decode(step, past_key_values=cache, use_cache=True, stream_state=heard, last_chunk=last)
            mx.eval(wave)
            yield np.asarray(wave, dtype=np.float32).reshape(-1)

    def speak(text):
        slow, begun, quiet = Stretch(rate, SPEED), False, []
        for piece in pieces(text):  # without the silence before and after
            if len(piece) and np.abs(piece).max() > 0.01:
                yield slow.feed(np.concatenate([*(quiet if begun else quiet[-1:]), piece]))
                begun, quiet = True, []
            elif len(piece):
                quiet.append(piece)
        yield np.concatenate([slow.feed(np.concatenate([*quiet[:2], np.zeros(0, dtype=np.float32)])), slow.end()])
    return speak


def main() -> None:
    out, sys.stdout = os.fdopen(os.dup(1), "w"), sys.stderr  # what libraries print must not get between the lines
    os.dup2(2, 1)

    def say(**message):
        out.write(json.dumps(message) + "\n")
        out.flush()

    import numpy as np
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load_model

    def load(repo, revision):
        try:
            return load_model(snapshot_download(repo, revision=revision, local_files_only=True))
        except FileNotFoundError:
            return load_model(snapshot_download(repo, revision=revision))
    model, english = load(REPO, REVISION), load(CHARLOTTE, CHARLOTTE_REVISION)
    in_english = charlotte(english)

    def speak(text, lang):
        if lang == "en":
            made = ((x, english.sample_rate) for x in in_english(text) if len(x))
        else:
            made = ((x.audio, x.sample_rate) for x in model.generate(text, voice=VOICES[lang], lang_code=lang, stream=True, streaming_interval=0.4))
        for sound, rate in made:
            pcm = (np.clip(np.asarray(sound, dtype=np.float32).reshape(-1), -1, 1) * 32767).astype("<i2")
            yield {"pcm": base64.b64encode(pcm.tobytes()).decode(), "rate": rate}

    for text, lang in (("Hello there, nice to meet you.", "en"), ("Hola, ¿qué tal?", "es")):
        for _ in speak(text, lang):
            pass  # the first sentence is slow: not the user's
    say(ready=True)
    for line in sys.stdin:
        try:
            for part in speak(**json.loads(line)):
                say(**part)
            say(end=True)
        except Exception as exc:  # one bad sentence must not end the voice
            say(error=repr(exc)[:300])


if __name__ == "__main__":
    main()
