import numpy as np
import pytest

from ibeto.pdf.chat import CHUNK_CHARS, Chunk, Index, chunk_page, messages, spread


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
