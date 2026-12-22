"""PDF chat core, the desktop reference for the phone port: pages -> chunks -> hybrid search -> grounded prompt.

The model never cites: `Hit.page` comes from the index, so the page the app shows cannot be invented.
Page text has one owner, ibeto.packs.lesson_path.pdf_page.
"""
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ibeto.packs.lesson_path import pdf_page
from ibeto.prompts import load_prompt

CHUNK_CHARS = 900
OVERLAP_CHARS = 150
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


def chunk_page(page: int, text: str) -> list[Chunk]:
    """Whole sentences up to CHUNK_CHARS, starting again with the last OVERLAP_CHARS; never across a page, so that
    every chunk has exactly one page to show."""
    out, cur = [], ""
    for s in re.split(r"(?<=[.!?。！？])\s+", clean(text)):
        if cur and len(cur) + len(s) > CHUNK_CHARS:
            out.append(Chunk(page, cur))
            cur = cur[-OVERLAP_CHARS:].partition(" ")[2]
        cur = f"{cur} {s}".strip()
    return [*out, Chunk(page, cur)] if cur else out


def read_pdf(pdf: Path, pages: int) -> list[Chunk]:
    return [c for p in range(1, pages + 1) for c in chunk_page(p, pdf_page(pdf, p, raw=False))]


class Index:
    def __init__(self, chunks: list[Chunk], embed: Embed | None = None):
        if not chunks:
            raise ValueError("no text in this PDF (a scan needs OCR first)")
        self.chunks, self.embed = chunks, embed
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE c USING fts5(text, tokenize='unicode61 remove_diacritics 2')")
        self.db.executemany("INSERT INTO c(rowid, text) VALUES (?, ?)", [(i, c.text) for i, c in enumerate(chunks)])
        self.vectors = _unit(embed([c.text for c in chunks], False)) if embed else None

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

    def search(self, query: str, k: int = 5, mode: str = "hybrid", pool: int = 20) -> list[Hit]:
        runs = {"words": [self.words(query, pool)], "meaning": [self.meaning(query, pool)],
                "hybrid": [self.words(query, pool), self.meaning(query, pool)]}[mode]
        score: dict[int, float] = {}
        for run in runs:
            for rank, i in enumerate(run, 1):
                score[i] = score.get(i, 0.0) + 1 / (RRF_K + rank)
        best = sorted(score, key=lambda i: -score[i])[:k]
        return [Hit(self.chunks[i].page, self.chunks[i].text, score[i]) for i in best]


def _unit(m: np.ndarray) -> np.ndarray:
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def messages(question: str, hits: list[Hit], language: str, history: list[dict] = ()) -> list[dict]:
    passages = "\n\n".join(f"[{i}] {h.text}" for i, h in enumerate(hits, 1))
    system = load_prompt("pdf_chat").replace("{language}", language).replace("{passages}", passages)
    return [{"role": "system", "content": system}, *history, {"role": "user", "content": question}]
