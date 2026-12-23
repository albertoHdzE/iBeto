"""An answer spoken while it is still being written."""
import base64
import re
import sys
import threading
from collections.abc import Callable, Iterable, Iterator
from difflib import SequenceMatcher
from queue import SimpleQueue

from ibeto.audio.tts import sentence_end, speakable

STOP = {"stop", "stop it", "be quiet", "quiet", "enough", "halt", "stopp", "ruhe", "genug", "arrête", "arrêtez", "silence", "ça suffit",
        "para", "basta", "silencio", "cállate", "pare", "chega", "fermati", "silenzio", "止めて", "やめて", "ストップ", "停", "停下"}


def words(text: str) -> list[str]:
    """Words in small letters; Japanese and Chinese, which put no spaces, character by character."""
    return re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]|[^\W\u3040-\u30ff\u4e00-\u9fff]+(?:'[^\W\u3040-\u30ff\u4e00-\u9fff]+)*", text.lower().replace("’", "'"))


def is_stop(heard: str) -> bool:
    return " ".join(words(heard)) in {" ".join(words(s)) for s in STOP}


def is_echo(heard: str, answer: str) -> bool:
    """Did the microphone hear the loudspeaker, although the sound itself (VoiceTurns) did not show it? Then most of the words stand in the answer, in runs of three or more: a
    question about the answer uses its words too, but not its sentences. One or two words are a badly heard scrap of it,
    unless they ask something ("Why?")."""
    said, spoken = words(heard), words(speakable(answer))
    if len(said) < 3:
        return bool(said) and not re.search(r"[?？]", heard)
    runs = SequenceMatcher(None, said, spoken, autojunk=False).get_matching_blocks()
    return sum(m.size for m in runs if m.size >= 3) >= 0.7 * len(said)


def speak_along(parts: Iterable[dict], voice, language: Callable[[], str], stop: threading.Event) -> Iterator[dict]:
    """`parts` ({"text": ...}, ...) as they come and, between them, {"audio": base64 of 16-bit mono, "rate": Hz} for each whole
    sentence; {"silent": true} once if the voice fails. `stop` ends the speaking, not the writing."""
    out, sentences = SimpleQueue(), SimpleQueue()

    def write():
        text, code = "", ""
        try:
            for part in parts:
                out.put(part)
                if "text" in part:
                    code = language()  # now: a question from another tab may change it while this is spoken
                    text += part["text"]
                while end := sentence_end(text):
                    sentences.put((text[:end], code))
                    text = text[end:]
            sentences.put((text, code))
        finally:
            sentences.put(None)

    def speak():
        broken = False
        for sentence, code in iter(sentences.get, None):
            sentence = speakable(sentence)
            if broken or stop.is_set() or not any(c.isalnum() for c in sentence):
                continue
            try:
                for pcm, rate in voice.stream_lang(sentence, code):
                    if stop.is_set():
                        break
                    out.put({"audio": base64.b64encode(pcm).decode(), "rate": rate})
            except Exception as exc:  # the written answer is still good
                print(f"PDF chat, voice: {exc!r}", file=sys.stderr)
                out.put({"silent": True})
                broken = True
        out.put(None)
    for job in (write, speak):
        threading.Thread(target=job, daemon=True).start()
    yield from iter(out.get, None)
