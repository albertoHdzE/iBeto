"""Deutsch im Blick (COERLL, CC BY 4.0) vocabulary pages -> pack course rows.

Input: the chapter pages https://coerll.utexas.edu/dib/voc.php?k=N saved as voc{N}.html.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

DIB_SOURCE = {
    "id": "dib",
    "title": "Deutsch im Blick, 2nd ed. (2017)",
    "author": "Zsuzsanna Abrams et al., COERLL, University of Texas at Austin",
    "license": "CC BY 4.0",
    "url": "https://coerll.utexas.edu/dib/",
    "changes": "Chapter vocabulary converted to structured data and linked to "
               "Wiktionary entries; course articles cross-checked against Wiktionary gender.",
}

CHAPTERS = {
    1: "Willkommen in Würzburg!", 2: "An der Uni", 3: "Der Alltag und das Studentenleben",
    4: "Freizeit und Ausgehen", 5: "Familie, Feste und Feiertage",
    6: "Durch Deutschland und die Welt reisen", 7: "Gesundheit & Fitness",
    8: "Das Traumleben: Beziehungen, Wohnen und die Karriere", 9: "Was ist deutsch?",
    10: "Auf nach Berlin!",
}
LEVEL = "A1-A2"  # first-year university course; DiB gives no per-chapter CEFR level
ARTICLE_GENDER = {"der": "m", "die": "f", "das": "n"}


@dataclass
class VocabRow:
    topic: str
    target: str
    gloss: str


class _VocParser(HTMLParser):
    """Collects (section title, [td, td]) from DiB voc.php markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[VocabRow] = []
        self._topic = ""
        self._in_sec = 0          # depth inside <div class="voc_sec ...">
        self._sec_parts: list[str] = []
        self._in_span = False
        self._td: list[str] | None = None
        self._cells: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            if self._in_sec:
                self._in_sec += 1
            elif "voc_sec" in (a.get("class") or ""):
                self._in_sec, self._sec_parts = 1, []
        elif tag == "span" and self._in_sec and "hi_12" in (a.get("class") or ""):
            self._in_span = True
            self._sec_parts.append("")
        elif tag == "tr":
            self._cells = []
        elif tag == "td" and not self._in_sec:
            self._td = []

    def handle_endtag(self, tag):
        if tag == "div" and self._in_sec:
            self._in_sec -= 1
            if not self._in_sec:
                self._topic = " • ".join(p.strip() for p in self._sec_parts if p.strip())
        elif tag == "span":
            self._in_span = False
        elif tag == "td" and self._td is not None:
            self._cells.append(" ".join("".join(self._td).split()))
            self._td = None
        elif tag == "tr" and len(self._cells) == 2 and self._topic and all(self._cells):
            self.rows.append(VocabRow(self._topic, *self._cells))

    def handle_data(self, data):
        if self._in_span:
            self._sec_parts[-1] += data
        elif self._td is not None:
            self._td.append(data)


def parse_voc_html(text: str) -> list[VocabRow]:
    p = _VocParser()
    p.feed(text)
    return p.rows


_PAREN = re.compile(r"\s*\([^)]*\)")


def head_of(target: str) -> tuple[str | None, str | None]:
    """'der Bruder (Brüder)' -> ('m', 'Bruder'); 'heißen' -> (None, 'heißen');
    phrases / multi-item rows -> (None, None)."""
    t = _PAREN.sub("", target).strip().rstrip("!.?")
    if "," in t or "/" in t or "…" in t:
        return None, None
    parts = t.split()
    gender = None
    if len(parts) == 2 and parts[0] in ARTICLE_GENDER:
        gender, parts = ARTICLE_GENDER[parts[0]], parts[1:]
    if len(parts) != 1 or not parts[0]:
        return None, None
    return gender, parts[0]


NOUNISH = ("noun", "name")


def link(con: sqlite3.Connection, target: str) -> tuple[int | None, str | None]:
    """Return (entry_id, problem). problem is set when the course and the dictionary
    disagree on gender or the word is missing from the dictionary."""
    gender, word = head_of(target)
    if word is None:
        return None, None
    q = "SELECT id, pos, gender, rank FROM entry WHERE word=? {} ORDER BY rank, id"
    rows = con.execute(q.format(""), (word,)).fetchall()
    if not rows:  # course rows are often sentence-initial: "Tschüss!" -> tschüss
        rows = con.execute(q.format("COLLATE NOCASE"), (word,)).fetchall()
    if not rows:
        return None, f"not in dictionary: {word}"
    pick = next((r for r in rows if gender and r[1] in NOUNISH), rows[0])
    if not gender:
        return pick[0], None
    nouns = [r for r in rows if r[1] in NOUNISH]
    if any(r[2] and gender in r[2].split("/") for r in nouns):
        return pick[0], None
    # "die" is also the plural article: "die Eltern", "die Abgase" are not gender claims
    if gender == "f" and _is_plural(con, [r[0] for r in nouns], target):
        return pick[0], None
    got = ", ".join(sorted({r[2] or "?" for r in nouns})) or "no noun entry"
    return pick[0], f"gender mismatch: course '{target}' vs dictionary {got}"


def _is_plural(con: sqlite3.Connection, ids: list[int], target: str) -> bool:
    if "plural" in target:
        return True
    for eid in ids:
        for (tags,) in con.execute("SELECT tags FROM sense WHERE entry_id=?", (eid,)):
            if "plural" in tags.split() or "plural-only" in tags.split():
                return True
    return False


def add_course(con: sqlite3.Connection, html_dir: Path) -> list[str]:
    """Insert DiB units + vocabulary. Returns cross-check problems (for review)."""
    con.execute("INSERT INTO source VALUES (:id,:title,:author,:license,:url,:changes)",
                DIB_SOURCE)
    problems = []
    for k, title in CHAPTERS.items():
        uid = f"dib-{k:02d}"
        con.execute("INSERT INTO unit VALUES (?,?,?,?,?)",
                    (uid, k, LEVEL, f"Kapitel {k}: {title}", DIB_SOURCE["id"]))
        rows = parse_voc_html((html_dir / f"voc{k}.html").read_text(encoding="utf-8",
                                                                     errors="replace"))
        for i, r in enumerate(rows):
            eid, problem = link(con, r.target)
            if problem:
                problems.append(f"{uid} [{r.topic}] {problem}")
            con.execute("INSERT INTO unit_vocab VALUES (?,?,?,?,?,?,?)",
                        (uid, i, r.topic, r.target, r.gloss, eid, DIB_SOURCE["id"]))
    return problems
