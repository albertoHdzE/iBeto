"""An answer spoken while it is still being written."""
import base64
import sys
import threading
from collections.abc import Callable, Iterable, Iterator
from queue import SimpleQueue

from ibeto.audio.tts import sentence_end, speakable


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
