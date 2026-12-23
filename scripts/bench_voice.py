"""Voice bake-off for spoken PDF chat: the same conversational answers, in the app's five languages, from every
candidate TTS. One process per engine (clean memory reading); run engines one at a time, so timings do not compete.

    ~/ibeto-data/voice-bench/venv/bin/python scripts/bench_voice.py ENGINE OUT_DIR

Writes OUT_DIR/ENGINE/<lang>.wav and OUT_DIR/ENGINE.json. Measured per clip after one warm-up: audio seconds,
synthesis seconds, RTF (synthesis / audio; below 1 = faster than speech) and first-audio seconds (streaming engines
only; for the others the whole clip has to be ready, so it equals the synthesis time). These are Mac numbers: they
rank engines, they are not phone numbers. Naturalness is NOT measured here, only a listener can judge it.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

# Spoken answers as the PDF chat would give them: a reaction, the answer, the page, a question back. No digits, so
# that no engine is scored on its number reading here.
TEXTS = {
    "en": "Oh, good question! So, the author actually changes her mind halfway through. At first she says memory works "
          "like a library, but on page twelve she calls that idea misleading. Do you want me to read you that part?",
    "de": "Ah, gute Frage! Also, die Autorin ändert ihre Meinung mitten im Text. Zuerst sagt sie, das Gedächtnis sei wie "
          "eine Bibliothek, aber auf Seite zwölf nennt sie diese Idee irreführend. Soll ich dir die Stelle vorlesen?",
    "fr": "Ah, bonne question ! En fait, l'auteure change d'avis au milieu du texte. Au début, elle dit que la mémoire est "
          "comme une bibliothèque, mais à la page douze, elle trouve cette idée trompeuse. Tu veux que je te lise ce passage ?",
    "es": "¡Ah, buena pregunta! Mira, la autora cambia de opinión a mitad del texto. Primero dice que la memoria es como una "
          "biblioteca, pero en la página doce dice que esa idea es engañosa. ¿Quieres que te lea esa parte?",
    "ja": "ああ、いい質問ですね。実は、著者は途中で考えを変えているんです。最初は、記憶は図書館のようなものだと言っていますが、"
          "十二ページでは、その考えは誤解を招くと書いています。その部分を読みましょうか。",
}
# Native voices where the model has one; it has none for Japanese (Sakura is an English voice).
ZONOS_VOICE = {"en": "savannah", "de": "liesel", "fr": "gaspard", "es": "ximena", "ja": "sakura"}
QWEN_LANG = {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "ja": "Japanese"}
STYLE = "Warm, relaxed and curious, like a friend explaining something over coffee."


def mlx(repo, call, stream):
    from mlx_audio.tts.utils import load_model
    model = load_model(repo)

    def synth(text, lang):
        t0, first, parts, sr = time.perf_counter(), None, [], model.sample_rate
        for r in call(model, text, lang):
            parts.append(np.asarray(r.audio, dtype=np.float32).reshape(-1))
            sr = r.sample_rate or sr
            first = first or time.perf_counter() - t0
        return np.concatenate(parts), sr, first if stream else None
    return synth


def ming(out):
    """Ming's built-in voices are English/Chinese; the other languages clone Ming's own English clip (no real person)."""
    ref = out / "en.wav"

    def call(m, text, lang):
        if lang == "en":
            return m.generate(text, voice="UK_Charlotte")
        return m.generate(text, lang_code=lang, ref_audio=str(ref), ref_text=TEXTS["en"])
    return mlx("mlx-community/Ming-3.0-tts-0.5B-bf16", call, False)


def supertonic(_):
    import supertonic
    tts = supertonic.TTS()
    style = tts.get_voice_style("F1")

    def synth(text, lang):
        wav, _dur = tts.synthesize(text, style, lang=lang)
        return np.asarray(wav, dtype=np.float32).reshape(-1), tts.sample_rate, None
    return synth


def kitten(_):
    from kittenml import KittenTTS
    m = KittenTTS("KittenML/kitten-tts-2-mini")

    def synth(text, lang):
        return np.asarray(m.generate(text, language=lang), dtype=np.float32).reshape(-1), 24000, None
    return synth


def kokoro(_):
    from kokoro_onnx import Kokoro
    d = Path.home() / ".cache/ibeto/kokoro"
    k = Kokoro(str(d / "kokoro-v1.0.onnx"), str(next(d.glob("voices*"))))
    voices = {"en": ("af_heart", "en-us"), "fr": ("ff_siwis", "fr-fr"), "es": ("ef_dora", "es")}

    def synth(text, lang):
        v, code = voices[lang]  # no German voice; Japanese needs a kanji reader (see ibeto/audio/tts.py)
        wav, sr = k.create(text, voice=v, lang=code)
        return wav.astype(np.float32), sr, None
    return synth


ENGINES = {
    "zonos3": lambda o: mlx("mlx-community/ZONOS3-Mini", lambda m, t, lang: m.generate(
        t, voice=ZONOS_VOICE[lang], stream=True, streaming_interval=0.4), True),
    "ming05": ming,
    "qwen06": lambda o: mlx("mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit", lambda m, t, lang: m.generate_custom_voice(
        text=t, speaker="Serena", language=QWEN_LANG[lang], stream=True, streaming_interval=0.4), True),
    "qwen17": lambda o: mlx("mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit", lambda m, t, lang: m.generate_voice_design(
        text=t, language=QWEN_LANG[lang], instruct="A young woman. " + STYLE, stream=True, streaming_interval=0.4), True),
    "voxcpm2": lambda o: mlx("mlx-community/VoxCPM2-8bit", lambda m, t, lang: m.generate(
        text=t, instruct="A young woman. " + STYLE), False),
    "chatterbox": lambda o: mlx("mlx-community/chatterbox-multilingual-v3", lambda m, t, lang: m.generate(
        t, lang_code=lang, verbose=False), False),
    "kitten2": kitten,
    "supertonic": supertonic,
    "kokoro": kokoro,
}


def main():
    name, root = sys.argv[1], Path(sys.argv[2]).expanduser()
    out = root / name
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    synth = ENGINES[name](out)
    res = {"engine": name, "load_s": round(time.perf_counter() - t0, 2), "clips": {}}
    synth("Hello there, nice to meet you.", "en")  # warm-up, not timed
    for lang, text in TEXTS.items():
        t0 = time.perf_counter()
        try:
            wav, sr, first = synth(text, lang)
        except Exception as e:  # noqa: BLE001 - recorded, never skipped silently
            res["clips"][lang] = {"error": repr(e)[:300]}
            continue
        dt = time.perf_counter() - t0
        sf.write(out / f"{lang}.wav", wav, sr)
        sec = len(wav) / sr
        res["clips"][lang] = {"audio_s": round(sec, 2), "synth_s": round(dt, 2), "rtf": round(dt / sec, 3),
                              "first_audio_s": round(first or dt, 2), "streamed": first is not None}
    try:
        import mlx.core as mx
        res["mlx_peak_gb"] = round(mx.get_peak_memory() / 1e9, 2)
    except ImportError:
        pass
    (root / f"{name}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
