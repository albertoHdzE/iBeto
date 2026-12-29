"""PDF chat core, the desktop reference for the phone port: pages -> chunks -> hybrid search -> grounded prompt.

The model never cites: `Hit.page` comes from the index, so the page the app shows cannot be invented.
Page text has one owner, ibeto.packs.lesson_path.pdf_page.
"""
import re
import sqlite3
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ibeto.packs.lesson_path import pdf_page, pdf_pages
from ibeto.prompts import load_prompt

CHUNK_CHARS = 900
OVERLAP_CHARS = 150
LONGEST = 2000  # characters of one piece without a sentence end (a table): more does not fit into the models
NEIGHBOUR_WEIGHT = 0.5  # share of the chunks before and after, on the same page, in a chunk's vector (see `spread`)
LIST_HEADING = re.compile(r"(?:^|[\s.])(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY|Works Cited|Literature Cited|Referencias|REFERENCIAS|Bibliografía|BIBLIOGRAFÍA"
                          r"|Literatur|Literaturverzeichnis|LITERATUR|Quellenverzeichnis|Références|RÉFÉRENCES|Bibliographie|BIBLIOGRAPHIE|Riferimenti|Bibliografia"
                          r"|Referências|参考文献|引用文献)(?:\s*[:：])?(?=\s+[\[\d(A-ZÀ-Þ\u3040-\u9fff]|$)")
YEAR = re.compile(r"\b(?:1[89]|20)\d\d[a-z]?\b")
GAP = 4  # chunks without a year that a list of references may have
RRF_K = 60  # reciprocal rank fusion constant (Cormack et al. 2009 use 60)

Embed = Callable[[list[str], bool], np.ndarray]  # (texts, is_query) -> one row per text


@dataclass(frozen=True)
class Chunk:
    page: int
    text: str


@dataclass(frozen=True)
class Hit:
    page: int
    text: str
    score: float


def clean(text: str) -> str:
    """Join words split at a line end and collapse white space."""
    return re.sub(r"\s+", " ", re.sub(r"(\w)-\n(\w)", r"\1\2", text)).strip()


def pieces(sentence: str, longest: int = LONGEST) -> list[str]:
    """The sentence, cut at a space (or anywhere, if it has none) when it is longer than `longest`."""
    out = []
    while len(sentence) > longest:
        at = sentence.rfind(" ", 1, longest + 1)
        at = at if at > 0 else longest
        out.append(sentence[:at])
        sentence = sentence[at:].lstrip()
    return [*out, sentence]


def chunk_page(page: int, text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    """Whole sentences up to `size`, starting again with the last `overlap`; never across a page, so that every chunk has
    exactly one page to show. Japanese puts no space after a full stop."""
    out, cur = [], ""
    sentences = re.split(r"(?<=[.!?])\s+|(?<=[。！？])\s*", clean(text))
    for s in (piece for sentence in sentences for piece in pieces(sentence)):
        if cur and len(cur) + len(s) > size:
            out.append(Chunk(page, cur))
            cur = cur[-overlap:].partition(" ")[2] if overlap else ""
        cur = f"{cur} {s}".strip()
    return [*out, Chunk(page, cur)] if cur else out


def read_pdf(pdf: Path, pages: int | None = None, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    return [c for p in range(1, (pages or pdf_pages(pdf)) + 1) for c in chunk_page(p, pdf_page(pdf, p, raw=False), size, overlap)]


class Index:
    def __init__(self, chunks: list[Chunk], embed: Embed | None = None, neighbours: float = NEIGHBOUR_WEIGHT):
        if not chunks:
            raise ValueError("no text in this PDF (a scan needs OCR first)")
        self.chunks, self.embed = chunks, embed
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE c USING fts5(text, tokenize='unicode61 remove_diacritics 2')")
        self.db.executemany("INSERT INTO c(rowid, text) VALUES (?, ?)", [(i, c.text) for i, c in enumerate(chunks)])
        self.vectors = spread(_unit(embed([c.text for c in chunks], False)), chunks, neighbours) if embed else None

    def words(self, query: str, k: int) -> list[int]:
        terms = [w for w in re.findall(r"\w+", query) if len(w) > 2]
        if not terms:
            return []
        q = " OR ".join(f'"{w}"' for w in terms)
        return [r[0] for r in self.db.execute("SELECT rowid FROM c WHERE c MATCH ? ORDER BY bm25(c) LIMIT ?", (q, k))]

    def meaning(self, query: str, k: int) -> list[int]:
        if self.vectors is None:
            return []
        return np.argsort(-(self.vectors @ _unit(self.embed([query], True))[0]))[:k].tolist()

    def candidates(self, query: str, pool: int, opening: int = 0, leave_out: Collection[int] = ()) -> list[int]:
        """For a reranker: the best chunks by meaning, `opening` of the places kept for the start of the document, where
        it says what it is, who wrote it and when ("when did this framework come out?" names nothing to search for).
        Chunks in `leave_out` are not searched."""
        first = [i for i in range(min(opening, len(self.chunks))) if i not in leave_out]
        rest = [i for i in self.meaning(query, pool + len(leave_out)) if i not in first and i not in leave_out]
        return [*rest[:pool - len(first)], *first]

    def ranking(self, query: str, pool: int = 20, mode: str = "hybrid") -> list[int]:
        """Chunk numbers, best first (reciprocal rank fusion)."""
        return [i for i, _ in self._fused(query, pool, mode)]

    def search(self, query: str, k: int = 5, mode: str = "hybrid", pool: int = 20) -> list[Hit]:
        return [Hit(self.chunks[i].page, self.chunks[i].text, s) for i, s in self._fused(query, pool, mode)[:k]]

    def _fused(self, query: str, pool: int, mode: str) -> list[tuple[int, float]]:
        runs = {"words": [self.words(query, pool)], "meaning": [self.meaning(query, pool)],
                "hybrid": [self.words(query, pool), self.meaning(query, pool)]}[mode]
        score: dict[int, float] = {}
        for run in runs:
            for rank, i in enumerate(run, 1):
                score[i] = score.get(i, 0.0) + 1 / (RRF_K + rank)
        return sorted(score.items(), key=lambda x: -x[1])


def spread(vectors: np.ndarray, chunks: list[Chunk], weight: float) -> np.ndarray:
    """Each vector with `weight` of its neighbours' on the same page: a sentence that says "it" or "the framework" is then
    also found by what stands around it, without embedding anything twice."""
    out = vectors.copy()
    for i in range(1, len(chunks)):
        if chunks[i].page == chunks[i - 1].page:
            out[i] += weight * vectors[i - 1]
            out[i - 1] += weight * vectors[i]
    return _unit(out)


def _unit(m: np.ndarray) -> np.ndarray:
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def reference_list(chunks: list[Chunk]) -> list[int]:
    """The chunks of the document's own list of references: from its last heading "References" that years follow, as long as years go on
    (an appendix has few). A heading repeated at the top of every page of the list is followed back to the first."""
    dated = [bool(YEAR.search(c.text)) for c in chunks]
    heads = [i for i, c in enumerate(chunks) if (h := LIST_HEADING.search(c.text))
             and len(YEAR.findall(" ".join([c.text[h.end():], *(x.text for x in chunks[i + 1:i + 4])]))) >= 3]
    if not heads:
        return []
    first = last = heads[-1]
    for i in reversed(heads[:-1]):
        if sum(dated[i:first]) < 0.5 * (first - i):
            break
        first = i
    while any(dated[last + 1:last + 1 + GAP]):
        last += 1 + dated[last + 1:].index(True)
    return list(range(first, last + 1))


def gather(chunks, ranked: list[int], budget: int, around: int = 0) -> list[Hit]:
    """Text for the prompt, in document order: the ranked chunks, each with `around` neighbours of its page, neighbours that touch joined,
    until `budget` characters are used (the first chunk always goes in)."""
    taken: set[int] = set()
    for i in ranked:
        new = {j for j in range(i - around, i + around + 1) if 0 <= j < len(chunks) and chunks[j].page == chunks[i].page} - taken
        if taken and sum(len(chunks[j].text) for j in taken | new) > budget:
            break
        taken |= new
    out, last = [], None
    for j in sorted(taken):
        if last == j - 1 and chunks[last].page == chunks[j].page:
            out[-1] = Hit(chunks[j].page, out[-1].text + " " + chunks[j].text, 0)
        else:
            out.append(Hit(chunks[j].page, chunks[j].text, 0))
        last = j
    return out


def messages(question: str, hits: list[Hit], language: str, history: list[dict] = (), prompt: str = "pdf_chat") -> list[dict]:
    passages = "\n\n".join(f"[{i}] {h.text}" for i, h in enumerate(hits, 1))
    system = load_prompt(prompt).replace("{language}", language).replace("{passages}", passages)
    return [{"role": "system", "content": system}, *history, {"role": "user", "content": question}]
