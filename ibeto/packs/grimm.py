"""Grimm Grammar (COERLL, CC BY) grammar pages -> pack grammar notes.

Input: pages https://coerll.utexas.edu/gg/gr/<slug>.html saved as <slug>.html, and the
Deutsch im Blick chapter pages toc{N}.html (which link each chapter to its grammar topics).
A page is split into chunks at its section headings, so retrieval hands the model one
short section, not a whole page.
"""

from __future__ import annotations

import html
import re
import sqlite3
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

GG_SOURCE = {
    "id": "grimm",
    "title": "Grimm Grammar",
    "author": "Zsuzsanna Abrams et al., COERLL, University of Texas at Austin",
    "license": "CC BY",
    "url": "https://coerll.utexas.edu/gg/",
    "changes": "Grammar pages split into sections as plain text; audio and exercises omitted.",
}
GG_URL = "https://coerll.utexas.edu/gg/gr/{slug}.html"
_BLOCK = {"p", "div", "br", "tr", "li", "table", "h1", "h2", "h3", "h4"}
_NOISE = ("Your browser does not support the audio element.",)
MAX_CHUNK = 900
MIN_SECTION = 200


@dataclass
class Note:
    slug: str
    title: str
    chunks: list[tuple[str, str]] = field(default_factory=list)   # (heading, text)


class _GGParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.started = False
        self.skip = 0
        self.heading: str | None = None
        self.sections: list[list] = []       # [heading, [text parts]]
        self._head_parts: list[str] | None = None
        self._head_depth = 0

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if tag in ("script", "style", "audio"):
            self.skip += 1
        elif tag == "span" and re.match(r"h_1[46]_", cls):
            self.started = True
            self._head_parts, self._head_depth = [], 1
        elif self._head_parts is not None and tag == "span":
            self._head_depth += 1
        elif tag in _BLOCK and self.started and self.sections:
            self.sections[-1][1].append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "audio"):
            self.skip -= 1
        elif tag == "span" and self._head_parts is not None:
            self._head_depth -= 1
            if not self._head_depth:
                self.sections.append([" ".join("".join(self._head_parts).split()), []])
                self._head_parts = None

    def handle_data(self, data):
        if self.skip or not self.started:
            return
        if self._head_parts is not None:
            self._head_parts.append(data)
        elif self.sections:
            self.sections[-1][1].append(data)


def _clean(parts: list[str]) -> str:
    text = "".join(parts)
    for n in _NOISE:
        text = text.replace(n, " ")
    lines = [" ".join(ln.split()) for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def parse_gg_html(slug: str, text: str) -> Note:
    m = re.search(r"<title>([^<]*)", text)
    title = html.unescape(m.group(1)).replace("Grimm Grammar :", "").strip() if m else slug
    p = _GGParser()
    p.feed(text)
    note = Note(slug, " ".join(title.split()))
    merged: list[list[str]] = []
    for heading, parts in p.sections:
        body = _clean(parts)
        if not body or heading.startswith("Übung"):   # exercises: no answer key in the page
            continue
        if merged and len(body) < MIN_SECTION:           # table cells, sub-labels
            merged[-1][1] += "\n" + (f"{heading}: {body}" if heading else body)
        else:
            merged.append([heading, body])
    for heading, body in merged:
        # long sections are split on line boundaries so each chunk stays short
        buf = ""
        for line in body.split("\n"):
            if buf and len(buf) + len(line) > MAX_CHUNK:
                note.chunks.append((heading, buf))
                buf = ""
            buf = f"{buf}\n{line}" if buf else line
        if buf:
            note.chunks.append((heading, buf))
    return note


_TR = re.compile(r"<tr>(.*?)</tr>", re.S)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_false_friends(page: str) -> list[tuple[str, str, str, str]]:
    """mis_03 table rows: (German, English translation, English false friend, German for it)."""
    rows = []
    for tr in _TR.findall(page):
        cells = [_text(c) for c in _TD.findall(tr)]
        if len(cells) == 4 and all(cells) and cells[0] != "False friend (German)":
            rows.append(tuple(cells))
    return rows


def _case(con: sqlite3.Connection, word: str) -> str:
    """The table capitalises every cell ("Auch", "Schlecht"); restore dictionary case."""
    if " " in word or not word[:1].isupper():
        return word
    q = "SELECT 1 FROM entry WHERE word=? AND rank=0 AND pos != 'name' LIMIT 1"  # not "Auch" (town)
    if not con.execute(q, (word,)).fetchone() and con.execute(q, (word.lower(),)).fetchone():
        return word.lower()
    return word


def add_false_friends(con: sqlite3.Connection, page: str) -> int:
    from ibeto.packs.dib import head_of   # German article stripping (one owner)
    n = 0
    for target, meaning, english, equiv in parse_false_friends(page):
        word = head_of(target)[1] or target
        equiv = ", ".join(_case(con, x.strip()) for x in equiv.split(","))
        con.execute("INSERT INTO false_friend VALUES (?,?,?,?,?,?)",
                    (word, target, meaning, english, equiv, GG_SOURCE["id"]))
        n += 1
    return n


def chapter_links(toc_html: str) -> list[str]:
    return sorted(set(re.findall(r"gg/gr/([a-z_0-9]+)\.html", toc_html)))


def add_grammar(con: sqlite3.Connection, gg_dir: Path, toc_dir: Path | None) -> int:
    con.execute("INSERT INTO source VALUES (:id,:title,:author,:license,:url,:changes)",
                GG_SOURCE)
    n = 0
    for f in sorted(gg_dir.glob("*.html")):
        if f.stem in {"credits", "about", "characters", "help", "index"}:
            continue
        note = parse_gg_html(f.stem, f.read_text(encoding="utf-8", errors="replace"))
        if not note.chunks:
            continue
        con.execute("INSERT INTO note VALUES (?,?,?,?)",
                    (note.slug, note.title, GG_URL.format(slug=note.slug), GG_SOURCE["id"]))
        for i, (heading, text) in enumerate(note.chunks):
            con.execute("INSERT INTO note_chunk(note_id, ord, heading, body) VALUES (?,?,?,?)",
                        (note.slug, i, heading, text))
        n += 1
    ff = gg_dir / "mis_03.html"
    if ff.exists():
        add_false_friends(con, ff.read_text(encoding="utf-8", errors="replace"))
    if toc_dir:
        known = {r[0] for r in con.execute("SELECT id FROM note")}
        linked: set[tuple[str, str]] = set()   # the course has toc1.html and toc01.html: link each note once
        for toc in sorted(toc_dir.glob("toc*.html")):
            k = int(re.sub(r"\D", "", toc.stem))
            for slug in chapter_links(toc.read_text(encoding="utf-8", errors="replace")):
                if slug in known and (f"dib-{k:02d}", slug) not in linked:
                    linked.add((f"dib-{k:02d}", slug))
                    con.execute("INSERT INTO unit_note VALUES (?,?)", (f"dib-{k:02d}", slug))
    return n
