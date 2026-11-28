"""Query a language pack and render verified facts for the model's context."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass

from ibeto.packs.dictionary import OLD_TAGS


@dataclass
class Fact:
    word: str
    pos: str
    gender: str | None
    ipa: str | None
    head: str | None
    rank: int
    senses: list[tuple[str, str]]
    via_form: str | None = None      # set when the query matched an inflected form


def open_pack(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _facts(con: sqlite3.Connection, rows, via: dict[int, str] | None = None) -> list[Fact]:
    out = []
    for r in rows:
        senses = [(s["gloss"], s["tags"]) for s in con.execute(
            "SELECT gloss, tags FROM sense WHERE entry_id=? ORDER BY ord", (r["id"],))]
        out.append(Fact(r["word"], r["pos"], r["gender"], r["ipa"], r["head"], r["rank"],
                        senses, (via or {}).get(r["id"])))
    return out


def lookup(con: sqlite3.Connection, word: str, limit: int = 4) -> list[Fact]:
    """Exact headword first (case-sensitive, then case-insensitive), then inflected forms.
    Ordered by rank so current usage comes before obsolete senses."""
    w = word.strip()
    q = "SELECT * FROM entry WHERE word=? ORDER BY rank, id LIMIT ?"
    rows = con.execute(q, (w, limit)).fetchall()
    if not rows:
        rows = con.execute("SELECT * FROM entry WHERE word=? COLLATE NOCASE "
                           "ORDER BY rank, id LIMIT ?", (w, limit)).fetchall()
    if rows:
        return _facts(con, rows)
    hits = con.execute("SELECT e.*, f.tags AS ftags FROM form f JOIN entry e ON e.id=f.entry_id "
                       "WHERE f.form=? ORDER BY e.rank, e.id LIMIT ?", (w, limit)).fetchall()
    return _facts(con, hits, {r["id"]: f"{w} = {r['ftags']} of {r['word']}" for r in hits})


def articles(con: sqlite3.Connection) -> dict[str, str]:
    row = con.execute("SELECT value FROM meta WHERE key='articles'").fetchone()
    return json.loads(row["value"]) if row else {}


def render(facts: list[Fact], arts: dict[str, str]) -> str:
    """Compact, model-facing fact block. Old senses are labelled, never hidden."""
    lines = []
    for f in facts:
        g = ""
        if f.gender:
            art = "/".join(arts[x] for x in f.gender.split("/") if x in arts)
            g = f", {f.gender}" + (f" ({art})" if art else "")
        lines.append(f"{f.word} — {f.pos}{g}" + (f", IPA {f.ipa}" if f.ipa else "")
                     + (f" [{f.via_form}]" if f.via_form else "")
                     + (" [only obsolete/rare senses]" if f.rank == 2 else ""))
        if f.head:
            lines.append(f"  head: {f.head}")
        for gloss, tags in f.senses:
            lines.append(f"  - {gloss}" + (f"  ({tags})" if tags else ""))
    return "\n".join(lines)


_QUOTED = re.compile(r'["“„«*]([^"“”„«»*]{1,40})["”“»*]')
_WORD = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")

GROUNDING_HEADER = (
    "Verified facts from the iBeto {name} language pack (Wiktionary, CC BY-SA). "
    "They are correct: use them, and prefer them over your own memory."
)


def current(facts: list[Fact]) -> list[Fact]:
    """Facts for the model: drop obsolete/rare senses and obsolete-only entries when a
    current one exists (measured: Granite hedged "Gift can mean ..." when shown the
    obsolete feminine 'gift' entry, even labelled). The dictionary view keeps them."""
    out = []
    for f in facts:
        senses = [(g, t) for g, t in f.senses if not set(t.split()) & OLD_TAGS]
        if senses:
            out.append(Fact(**{**f.__dict__, "senses": senses}))
    return out or facts


def pick_words(text: str, max_words: int = 3) -> list[str]:
    """Words the learner is asking about: quoted words first, then words with
    non-ASCII letters (ä, ß, é, ...) that English questions rarely contain."""
    out: list[str] = []
    for q in _QUOTED.findall(text):
        if len(q.split()) <= 2:
            out.append(q.strip())
    for w in _WORD.findall(text):
        if not w.isascii():
            out.append(w)
    return list(dict.fromkeys(out))[:max_words]


def grounding(con: sqlite3.Connection, text: str) -> str:
    """System-prompt block with verified facts for the words in `text` ('' if none)."""
    facts = [f for w in pick_words(text) for f in current(lookup(con, w))]
    if not facts:
        return ""
    name = con.execute("SELECT value FROM meta WHERE key='name'").fetchone()["value"]
    return GROUNDING_HEADER.format(name=name) + "\n" + render(facts, articles(con))
