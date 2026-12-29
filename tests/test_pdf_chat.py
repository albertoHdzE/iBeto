import json
import sys
import urllib.error
import urllib.request

import numpy as np
import pytest

from ibeto.pdf import models as pdf_models
from ibeto.pdf.chat import (
    CHUNK_CHARS,
    LONGEST,
    Chunk,
    Hit,
    Index,
    chunk_page,
    gather,
    messages,
    reference_list,
    spread,
)
from ibeto.pdf.session import HISTORY, LISTED_AS, PdfSession, find, in_turn, language_of, rewrite


def test_chunks_keep_their_page_and_lose_no_sentence():
    s = [f"Sentence number {i} says something about memory." for i in range(80)]
    chunks = chunk_page(7, " ".join(s))
    assert len(chunks) > 1 and {c.page for c in chunks} == {7}
    assert all(any(x in c.text for c in chunks) for x in s)
    assert all(len(c.text) <= CHUNK_CHARS + 60 for c in chunks)


def test_japanese_page_is_cut_at_its_full_stops():
    s = [f"これは{i}番目の文で、記憶について何かを述べています。" for i in range(80)]
    chunks = chunk_page(3, "".join(s))
    assert len(chunks) > 1 and all(len(c.text) <= CHUNK_CHARS + 60 for c in chunks)
    assert all(any(x in c.text for c in chunks) for x in s)


def test_hyphen_at_line_end_is_joined():
    assert chunk_page(1, "problem-solv-\ning works.")[0].text == "problem-solving works."


@pytest.mark.parametrize("text", [" ".join(str(i * 7919) for i in range(1600)), "表" * 5000])
def test_text_without_sentence_ends_is_cut_and_nothing_is_lost(text):
    chunks = chunk_page(2, text, 450, 0)
    assert len(chunks) > 1 and max(len(c.text) for c in chunks) <= LONGEST
    assert (" " if " " in text else "").join(c.text for c in chunks) == text


LIST = [Chunk(1, "Ann Lee wrote this. See the References for more."), *(Chunk(2, f"Finding number {i}.") for i in range(9)),
        Chunk(3, "We thank everybody. References Abel, A. (2001). Cats. Bell, B."), Chunk(3, "(2002). Dogs. Cole, C. (2003). Birds. Dahl, D."), Chunk(4, "(2004). Fish.")]


def test_reference_list_is_found_by_its_last_heading_and_the_years_after_it():
    assert reference_list(LIST) == [10, 11, 12] and reference_list(LIST[:10]) == []
    assert reference_list([*LIST[:10], Chunk(3, "References are welcome. Write to us in 2020.")]) == []
    pages = [Chunk(p, f"REFERENCES Abel, A. (200{p}). Cats. Bell, B. (201{p}). Dogs.") for p in range(3, 8)]  # the heading on every page, and an appendix after it
    assert reference_list([*LIST[:10], *pages, *(Chunk(9, f"Appendix A. Item {i}.") for i in range(20))]) == [10, 11, 12, 13, 14]


def test_the_list_of_references_is_not_searched_unless_asked_for(monkeypatch):
    monkeypatch.setattr("ibeto.pdf.session.rerank", lambda url, q, chunks, order: sorted(order, reverse=True))  # likes the list best
    ix = Index(LIST, lambda texts, q: np.ones((len(texts), 2)))
    assert set(find(ix, "", "Purpose and methods?")[1]) == set(range(11))  # 10 holds the end of the text
    assert set(find(ix, "", "Any other references?")[1]) == set(range(13))
    assert len(find(ix, "", "Purpose and methods?", pool=8, opening=2)[1]) == 8  # the places are filled with text
    assert set(find(Index(LIST[9:], ix.embed), "", "What about cats?")[1]) == {0, 1, 2, 3}  # a bibliography: nearly all list


def test_asked_for_references_some_of_the_list_come_on_top_and_nothing_else_changes(monkeypatch):
    monkeypatch.setattr("ibeto.pdf.session.rerank", lambda url, q, chunks, order: sorted(order))
    ix = Index(LIST, lambda texts, q: np.ones((len(texts), 2)))
    plain, _ = find(ix, "", "What did they find?", budget=60)
    asked, _ = find(ix, "", "Any other references?", budget=60)
    assert asked[:len(plain)] == plain and not any(h.text.startswith(LISTED_AS) for h in plain)
    assert [h.page for h in asked[len(plain):]] == [3] and asked[-1].text.startswith(LISTED_AS) and "Bell, B. (2002). Dogs." in asked[-1].text
    s = PdfSession(FakeBackend(), lambda *t: find(ix, "", *t, budget=60)[0])
    list(s.stream("Any other references?"))
    assert "works by other people" in s.messages[0]["content"] and s.pages[-1] == 3
    s.messages = s.messages[:1]
    list(s.stream("What did they find?"))
    assert "works by other people" not in s.messages[0]["content"]


def test_model_servers_are_started_with_a_key_that_is_not_an_argument(tmp_path, monkeypatch):
    fake = tmp_path / "llama-server"  # stands for llama.cpp: answers only with the key it got from its surroundings
    fake.write_text(f"""#!{sys.executable}
import os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.end_headers()
    def do_POST(self):
        ok = self.headers.get("Authorization") == "Bearer " + os.environ["LLAMA_API_KEY"]
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200 if ok else 401); self.end_headers()
        self.wfile.write(__import__("json").dumps(sys.argv).encode())
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever()
""")
    fake.chmod(0o755)
    (tmp_path / "m.gguf").touch()
    monkeypatch.setattr(pdf_models, "load_config", lambda: type("C", (), {"pdf_server": str(fake)}))
    with pdf_models.server(str(tmp_path / "m.gguf")) as url:
        seen = pdf_models.post(url, {})
        assert "--no-slots" in seen and pdf_models.KEY not in json.dumps(seen)
        with pytest.raises(urllib.error.HTTPError, match="401"):
            urllib.request.urlopen(urllib.request.Request(url, b"{}"), timeout=5)


def test_empty_pdf_is_refused():
    with pytest.raises(ValueError):
        Index([])


def test_meaning_finds_what_words_cannot():
    chunks = [Chunk(1, "The cat sleeps."), Chunk(2, "Money and markets.")]
    ix = Index(chunks, lambda t, q: np.array([[1.0, 0.0] if "cat" in x or "Katze" in x else [0.0, 1.0] for x in t]))
    assert ix.search("Wo ist die Katze", 1, "words") == []
    assert ix.search("Wo ist die Katze", 1, "hybrid")[0].page == 1


def test_prompt_holds_the_passages_and_no_page_number():
    ix = Index([Chunk(41, "Confabulation is false content.")])
    m = messages("What is confabulation?", ix.search("confabulation"), "Spanish")
    assert "Confabulation is false content." in m[0]["content"] and "Answer in Spanish" in m[0]["content"]
    assert "41" not in m[0]["content"] and "{" not in m[0]["content"]


def test_neighbours_count_only_on_the_same_page():
    chunks = [Chunk(1, "a"), Chunk(1, "b"), Chunk(2, "c")]
    out = spread(np.eye(3), chunks, 0.5)
    assert np.allclose(out[0], np.array([1, 0.5, 0]) / np.hypot(1, 0.5)) and np.allclose(out[2], [0, 0, 1])
    assert np.allclose(spread(np.eye(3), chunks, 0), np.eye(3))


def test_candidates_keep_places_for_the_opening():
    chunks = [Chunk(1, str(i)) for i in range(10)]
    ix = Index(chunks, lambda t, q: np.eye(10)[[9 if q else int(x) for x in t]], 0)
    assert ix.candidates("x", 4, 2)[0] == 9 and ix.candidates("x", 4, 2)[-2:] == [0, 1]
    assert len(set(ix.candidates("x", 4, 2))) == 4 and sorted(ix.candidates("x", 99, 3)) == list(range(10))


def test_gather_keeps_document_order_and_the_budget():
    chunks = [Chunk(1, "a" * 10), Chunk(1, "b" * 10), Chunk(2, "c" * 10), Chunk(3, "d" * 10)]
    got = gather(chunks, [2, 1, 0, 3], 30)
    assert [(h.page, h.text) for h in got] == [(1, "a" * 10 + " " + "b" * 10), (2, "c" * 10)]
    assert [h.page for h in gather(chunks, [3, 0], 5)] == [3]  # the best chunk always goes in


def test_short_question_keeps_the_language_of_the_conversation():
    assert language_of("¿Qué dice el autor sobre Marx?") == "es"  # lingua is unsure here
    assert language_of("Combien ?", "fr") == "fr" and language_of("Warum?", "en") == "de"
    assert language_of("これは何ですか") == "ja"


class FakeBackend:
    def __init__(self, kind="A"):
        self.seen, self.kind, self.asked = [], kind, 0

    def chat(self, messages):
        if messages[1]["content"].endswith("Letter:"):
            self.asked += 1
            return self.kind
        assert messages[1]["content"].endswith("They say now: Why?") and "in English" in messages[0]["content"]
        return " Why do cats sleep? "

    def stream(self, messages):
        self.seen.append([dict(m) for m in messages])
        yield "Yes."


def test_each_question_gets_its_own_passages_and_pages():
    searched = []

    def search(*texts):
        searched.append(texts)
        return [Hit(9, "Cats sleep.", 0), Hit(4, "Cats eat.", 0)] if texts == ("What is a cat?",) else [Hit(2, "Because.", 0)]
    s = PdfSession(FakeBackend(), search)
    assert "".join(s.stream("What is a cat?")) == "Yes." and s.pages == [4, 9]
    list(s.stream("Why?"))
    assert searched == [("What is a cat?",), ("Why?", "Why do cats sleep?")]  # as said, and rewritten
    last = s.backend.seen[-1]
    assert s.pages == [2] and "Because." in last[0]["content"] and "Cats sleep." not in last[0]["content"]
    assert [m["content"] for m in last[1:]] == ["What is a cat?", "Yes.", "Why?"]
    for _ in range(9):
        list(s.stream("Why?"))
    last = s.backend.seen[-1]
    assert len(last) == HISTORY + 2 and last[0]["role"] == "system" and last[1]["role"] == "user"


@pytest.mark.parametrize(("letter", "said", "kind"), [
    ("B", "Can you search the internet?", "itself"), ("C", "I once studied the brain.", "own"), (" C.", "My brother does that.", "own"),
    ("B", "What is a cat?", "paper"), ("C", "Do you have any other references?", "paper"),  # the fixed rules come first
    ("?", "I like cats.", "paper"), ("", "I like cats.", "paper"), (None, "I like cats.", "paper"), ("A", "Thank you!", "itself"), ("A", "I want to ask you something, can I?", "itself"), ("A", "¿Te puedo hacer una pregunta? ¿Puedo?", "itself"), ("A", "Can I use this puzzle?", "paper"), ("B", "あなたは誰ですか", "itself")])
def test_kind_of_thing_said_is_the_paper_in_doubt(letter, said, kind):
    assert PdfSession(FakeBackend(letter), None).kind_of(said) == kind


def test_only_a_word_to_ibeto_itself_is_answered_without_the_document():
    s = PdfSession(FakeBackend("B"), lambda *t: pytest.fail("searched"))
    list(s.stream("Can you search the internet?"))
    assert s.pages == [] and "cannot search the internet" in s.messages[0]["content"] and "{" not in s.messages[0]["content"]
    s = PdfSession(FakeBackend("C"), lambda *t: [Hit(3, "Cats sleep.", 0)])
    list(s.stream("I have a cat."))
    assert s.pages == [3] and "Cats sleep." in s.messages[0]["content"] and "Use ONLY the passages" not in s.messages[0]["content"]
    s.rewriter = FakeBackend("A")
    list(s.stream("Why?"))
    assert s.kind == "paper" and "Use ONLY the passages" in s.messages[0]["content"]


def test_a_statement_goes_on_with_a_talk_about_ones_own_things():
    s = PdfSession(FakeBackend("A"), None)
    s.messages += [{"role": "user", "content": "I study brains."}, {"role": "assistant", "content": "Nice. What data did you use?"}]
    assert s.kind_of("Brain scans from an open archive.") == "paper"
    s.kind = "own"
    assert s.kind_of("Brain scans from an open archive.") == s.kind_of("Yes.") == "own"
    for x in ("What did they find in this paper?", "Brain scans. And they?", "Tell me about the second experiment.", "Any other references?"):
        assert s.kind_of(x) == "paper"


def test_no_emoji_is_shown_or_spoken():
    s = PdfSession(FakeBackend("B"), None)
    s.backend.stream = lambda messages: iter(["Sure, ", "go ahead 😊", "❤️", " ¿sí? 本"])
    assert list(s.stream("Can you hear me well?")) == ["Sure, ", "go ahead ", " ¿sí? 本"]


def test_two_searches_take_turns():
    assert in_turn([1, 2, 3], [3, 4, 1]) == [1, 3, 2, 4] and in_turn([2, 1]) == [2, 1]


def test_empty_rewrite_falls_back_to_the_words_said():
    class Silent:
        def chat(self, messages):
            return None
    assert rewrite(Silent(), "a", "b", "And why?", "English") == "And why?"
