import json
import shutil
import threading
import urllib.error
import urllib.request

import pytest

from ibeto.packs.lesson_path import pdf_page_png, pdf_page_sizes
from ibeto.pdf.chat import Hit
from ibeto.pdf.session import PdfSession
from ibeto.pdf.talk import asks_for_references, is_courtesy, is_stop, is_unfinished
from ibeto.pdf.voice import is_echo, speak_along
from ibeto.pdf.web import MAX_BODY, Conversation, serve

pytestmark = pytest.mark.skipif(not shutil.which("pdftoppm"), reason="needs poppler")


class Backend:
    fail = False

    def chat(self, messages):
        return "rewritten"

    def stream(self, messages):
        yield "Yes, "
        if self.fail:
            raise RuntimeError("model gone")
        yield "from page 99."


@pytest.fixture
def pdf(tmp_path):
    """Two pages: one upright, one turned by 90 degrees and with a smaller visible part."""
    f = tmp_path / "a b.pdf"
    f.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R 4 0 R]/Count 2>>endobj\n"
                  b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 400]>>endobj\n"
                  b"4 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 400]/CropBox[0 0 200 400]/Rotate 90>>endobj\n"
                  b"trailer<</Root 1 0 R/Size 5>>\n%%EOF\n")
    return f


@pytest.fixture
def session():
    return PdfSession(Backend(), lambda *t: [Hit(2, "b", 0), Hit(1, "a", 0), Hit(2, "c", 0)])


def get(url, body=None, **headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=10) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def ask(url, question):
    status, body, _ = get(url + "ask", json.dumps({"question": question}).encode())
    return status, [json.loads(x) for x in body.splitlines()]


def test_picture_has_the_shape_announced(pdf):
    assert pdf_page_sizes(pdf) == [(300, 400), (400, 200)]
    for n, (w, h) in enumerate(pdf_page_sizes(pdf), 1):
        png = pdf_page_png(pdf, n, 800)
        assert (int.from_bytes(png[16:20]), int.from_bytes(png[20:24])) == (round(800 * w / max(w, h)), round(800 * h / max(w, h)))


def test_answer_streams_and_pages_come_from_the_index(session, pdf):
    with serve(session, pdf) as url:
        assert url.startswith("http://127.0.0.1:")
        assert json.loads(get(url + "document")[1]) == {"name": "a b.pdf", "pages": [[300, 400], [400, 200]], "voice": False, "handsfree": False}
        assert ask(url, " Is it? ") == (200, [{"text": "Yes, "}, {"text": "from page 99."}, {"pages": [1, 2]}])
        assert json.loads(get(url + "turns")[1]) == [{"question": "Is it?", "answer": "Yes, from page 99.", "pages": [1, 2]}]


def test_nothing_without_the_secret_and_nothing_stored(session, pdf):
    with serve(session, pdf) as url:
        base, secret = url.rsplit("/", 2)[:2]
        for path in ("/", "/document", "/page/1", f"/{secret}", f"/{secret[:-1]}x/document", "/é/"):
            assert get(base + urllib.request.quote(path))[0] == 404
        assert ask(base + "/", "Hello?") == (404, []) and session.messages[1:] == []
        for path in ("", "document", "turns", "page/1"):
            status, body, headers = get(url + path)
            assert status == 200 and body and headers["Cache-Control"] == "no-store"
    with serve(session, pdf) as again:
        assert secret not in again


def test_bad_requests_are_refused(session, pdf):
    with serve(session, pdf) as url:
        for path in ("page/0", "page/3", "page/x", "page/-1", "page/01", "page/1/../2", "nothing"):
            assert get(url + path)[0] == 404
        for body in (b"", b"x", b"[]", b"{}", b'{"question": 3}', b'{"question": " "}', b"\xff"):
            assert get(url + "ask", body)[0] == 400
        assert get(url + "ask", b"{}", **{"Content-Length": str(MAX_BODY + 1)})[0] == 413


def test_failed_answer_is_said_and_forgotten(session, pdf, capsys):
    with serve(session, pdf) as url:
        ask(url, "First?")
        kept = list(session.messages)
        session.backend.fail = True
        parts = ask(url, "Second?")[1]
        assert parts[0] == {"text": "Yes, "} and set(parts[1]) == {"error"} and session.messages == kept
        session.backend.fail = False
        assert ask(url, "Third?")[1][-1] == {"pages": [1, 2]}
        assert [t["question"] for t in json.loads(get(url + "turns")[1])] == ["First?", "Third?"]
    assert "model gone" in capsys.readouterr().err


def test_two_tabs_take_turns(session):
    talk = Conversation(session)
    first = talk.ask("One?")
    next(first)
    done = threading.Event()
    other = threading.Thread(target=lambda: (list(talk.ask("Two?")), done.set()))
    other.start()
    assert not done.wait(0.2)
    list(first)
    other.join(5)
    assert [m["content"] for m in session.messages if m["role"] == "user"] == ["One?", "Two?"]


class Ears:
    def transcribe(self, sound, only_speech):
        assert only_speech and sound.dtype == "float32" and abs(sound).max() <= 1
        return f"{len(sound)} samples"


class Voice:
    def __init__(self):
        self.said = []

    def stream_lang(self, text, lang):
        self.said.append((text, lang))
        if "bad" in text:
            raise RuntimeError("no voice")
        yield b"\1\0", 44100


def test_spoken_question_gets_sound_and_a_typed_one_does_not(session, pdf):
    voice = Voice()
    with serve(session, pdf, Ears(), voice) as url:
        assert json.loads(get(url + "document")[1])["voice"] is True
        assert json.loads(get(url + "listen", b"\0\x80" * 5)[1]) == {"text": "5 samples", "stop": False, "echo": False, "unfinished": False}
        assert json.loads(get(url + "listen", b"")[1]) == {"text": "", "stop": False, "echo": False, "unfinished": False} and get(url + "listen", b"x")[0] == 400
        assert not any("audio" in x for x in ask(url, "Typed?")[1]) and voice.said == []
        body = json.dumps({"question": "Wie alt ist die Katze?", "aloud": True}).encode()
        parts = [json.loads(x) for x in get(url + "ask", body)[1].splitlines()]
        assert {"audio": "AQA=", "rate": 44100} in parts and {"pages": [1, 2]} in parts
        assert voice.said == [("Yes, from page 99.", "de")]
    with serve(session, pdf) as url:
        assert get(url + "listen", b"")[0] == 404 and json.loads(get(url + "document")[1])["voice"] is False


def test_picture_is_of_the_page_asked_for(session, pdf):
    with serve(session, pdf) as url:
        got = [get(f"{url}page/{n}")[1] for n in (1, 2)]
    assert got == [pdf_page_png(pdf, n) for n in (1, 2)] and got[0] != got[1]


def test_answer_keeps_its_language_when_another_tab_asks():
    voice, now = Voice(), ["de"]

    def parts():
        yield {"text": "Eins. Zwei"}
        yield {"pages": [1]}
        now[0] = "es"  # the answer is written; the next question may start while the rest is spoken
    list(speak_along(parts(), voice, lambda: now[0], threading.Event()))
    assert voice.said == [("Eins.", "de"), ("Zwei", "de")]


class Turns:
    def feed(self, pcm, played):
        assert len(pcm) == len(played)
        return ["start"] if pcm else []


def test_only_the_last_page_listens_hands_free(session, pdf):
    with serve(session, pdf, Ears(), Voice(), Turns) as url:
        assert json.loads(get(url + "document")[1])["handsfree"] is True
        assert get(url + "follow/a", bytes(4))[0] == 409  # it has not begun
        assert get(url + "follow/a", b"")[0] == 200 and json.loads(get(url + "follow/a", bytes(4))[1]) == ["start"]
        assert get(url + "follow/b", b"")[0] == 200 and get(url + "follow/a", bytes(4))[0] == 409
        assert get(url + "follow/b", bytes(2))[0] == 400 and get(url + "follow/", b"")[0] == 404
    with serve(session, pdf, Ears(), Voice()) as url:
        assert get(url + "follow/a", b"")[0] == 404


def test_what_is_heard_over_an_answer(session, pdf):
    class Hears:
        text = ""

        def transcribe(self, sound, only_speech):
            return self.text
    ears = Hears()
    with serve(session, pdf, ears, Voice()) as url:
        ask(url, "Is it?")  # "Yes, from page 99."
        for path, said, text, stop in (("listen/over", "From page 99.", "", False), ("listen", "From page 99.", "From page 99.", False),
                                       ("listen/over", "Stop!", "", True), ("listen", "Stop!", "Stop!", False),
                                       ("listen/over", "And why?", "And why?", False), ("listen", "Thank you.", "Thank you.", False)):
            ears.text = said
            assert json.loads(get(url + path, b"\0\0")[1]) == {"text": text, "stop": stop, "echo": not text and not stop, "unfinished": False}


def test_noise_heard_hands_free_is_no_question(session, pdf):
    class Hears:
        def transcribe(self, sound, only_speech):
            return "Thank you."
    with serve(session, pdf, Hears(), Voice()) as url:
        for path in ("listen/free", "listen/over"):
            assert json.loads(get(url + path, bytes(2))[1]) == {"text": "", "stop": False, "echo": False, "unfinished": False}
        assert get(url + "listen/x", bytes(2))[0] == 404


def test_echo_is_not_a_question_about_the_answer():
    answer = "Confabulation is the production of **confidently stated** but false content. It is also called hallucination."
    for heard in ("production of confidently stated but false content", "It's also called hallucination.", "is the production of confidently", "Work.", "We're called"):
        assert is_echo(heard, answer)
    for heard in ("What is false content?", "Why is it called hallucination?", "And who said so?", "Why?", "Explain the second kind to me.", "Tell me more about false content.", "What does confidently stated mean?", ""):
        assert not is_echo(heard, answer)
    assert is_echo("自信をもって述べられた", "それは自信をもって述べられた誤りです。") and not is_echo("それはなぜですか", "それは誤りです。")
    assert is_stop("Stop.") and is_stop("¡Para!") and is_stop("やめて。") and not is_stop("Stop where?")
    for heard in ("Stop please.", "Okay, stop.", "Stop, stop!", "Wait.", "Para, para.", "Stopp bitte."):
        assert is_stop(heard)
    for heard in ("Okay, okay.", "Please.", "Wait, what is that?", "Don't stop."):
        assert not is_stop(heard)
    assert not is_echo("Go on.", answer) and is_echo("Jill.", answer)


def test_question_that_goes_on_replaces_its_beginning(session):
    talk = Conversation(session)
    list(talk.ask("First?"))
    kept = list(session.messages)
    list(talk.ask("What is"))  # already answered
    list(talk.ask("What is it?", "What is"))
    assert [t["question"] for t in talk.turns] == ["First?", "What is it?"]
    assert [m["content"] for m in session.messages if m["role"] == "user"] == ["First?", "What is it?"]
    begun = talk.ask("And why")  # still being written
    next(begun)
    got = []
    other = threading.Thread(target=lambda: got.extend(talk.ask("And why so?", "And why")))
    other.start()
    while talk.dropped is None:
        pass
    assert list(begun) == [{"dropped": True}]
    other.join(5)
    assert got[-1] == {"pages": [1, 2]} and [t["question"] for t in talk.turns] == ["First?", "What is it?", "And why so?"]
    list(talk.ask("New?", "never asked"))
    assert len(talk.turns) == 4 and talk.dropped is None and session.messages[1:3] == kept[1:3]


def test_courtesy_has_no_pages(session):
    talk = Conversation(session)
    assert list(talk.ask("Oh well, thank you."))[-1] == {"pages": []} and list(talk.ask("Thank you. Who wrote it?"))[-1] == {"pages": [1, 2]}


def test_kinds_of_things_said():
    for x in ("How are you?", "Yeah, yeah, okay.", "¡Hola! ¿Cómo estás?", "Merci beaucoup !", "Danke schön.", "ありがとうございます。",
              "Hi there, how are you doing?", "hi there how are you doing", "Good morning, how's it going? I'm fine, thanks!"):
        assert is_courtesy(x)
    for x in ("Oh well, thank you. Let's speak about this paper.", "How are the students?", "Well, why?", "", "?", "Hi there, how are the results?", "Goodness"):
        assert not is_courtesy(x)
    for x in ("Do you have any personal opinion about the conclusions? I mean, do you have any other reference to talk about it?", "Who else wrote about this?",
              "Do you have any other similar source in order to kind of compare?", "Can you find any other similar kind of study?",
              "Is there anybody else who found something similar?", "¿Hay otros estudios?", "Welche Quellen gibt es?", "Quelles sont les références ?", "参考文献はありますか"):
        assert asks_for_references(x)
    for x in ("What did the other group do?", "Who else took part?", "What are the sources of risk?", "¿Qué es más importante?", "Was ist die Quelle des Problems?", "", "Who else should work on incident response?",
              "Which other sources of risk are there?", "What other kinds of sources of risk are there?", "Which other sources in the text?", "What was the reference group?", "What other work do they plan?", "What further research do they suggest?", "¿Cuándo es la cita?"):
        assert not asks_for_references(x)
    for x in ("So, can you tell me please what is?", "And what about the", "¿Qué dice el autor de la?", "Was ist die", "Tell me..."):
        assert is_unfinished(x)
    for x in ("What does jailbreaking mean here?", "What is it about?", "Why?", "¿Por qué?", "Stop.", ""):
        assert not is_unfinished(x)


def test_sentences_are_spoken_before_the_answer_is_complete():
    voice, more = Voice(), threading.Event()

    def parts():
        yield {"text": "One is said. Tw"}
        more.wait(5)
        yield {"text": "o as well"}
        yield {"pages": [1]}
    got = speak_along(parts(), voice, lambda: "en", threading.Event())
    assert "text" in next(got) and "audio" in next(got)  # while the writer waits
    more.set()
    assert {"pages": [1]} in list(got) and [t for t, _ in voice.said] == ["One is said.", "Two as well"]


def test_voice_that_fails_leaves_the_text(capsys):
    voice = Voice()
    got = list(speak_along(iter([{"text": "A bad one. And more. "}, {"pages": [3]}]), voice, lambda: "ar", threading.Event()))
    assert got.count({"silent": True}) == 1 and {"pages": [3]} in got and len(voice.said) == 1


def test_stop_ends_the_speaking_only():
    voice, stop = Voice(), threading.Event()
    stop.set()
    assert list(speak_along(iter([{"text": "One. Two. "}, {"pages": [3]}]), voice, lambda: "en", stop))[-1] == {"pages": [3]}
    assert voice.said == []


def test_whisper_falls_back_to_the_cpu(monkeypatch):
    from ibeto.audio import stt
    made = []

    class Model:
        def __init__(self, size, device, **_):
            made.append(device)
            if device == "mps":
                raise ValueError("unsupported device mps")
    monkeypatch.setattr(stt, "WhisperModel", Model)
    stt.WhisperSTT(gpu=True)
    stt.WhisperSTT()
    assert made == ["mps", "cpu", "cpu"]
