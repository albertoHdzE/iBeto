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
    grammar: str | None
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
        out.append(Fact(r["word"], r["pos"], r["gender"], r["ipa"], r["head"], r["grammar"],
                        r["rank"], senses, (via or {}).get(r["id"])))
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


def render(facts: list[Fact], arts: dict[str, str], max_senses: int = 99) -> str:
    """Compact, model-facing fact block. Old senses are labelled, never hidden.
    Key grammar gets its own line (measured: "auxiliary sein" buried at the end of the
    headword line was ignored by Granite); the raw headword line is then omitted."""
    lines = []
    for f in facts:
        g = ""
        if f.gender:
            art = "/".join(arts[x] for x in f.gender.split("/") if x in arts)
            g = f", {f.gender}" + (f" ({art})" if art else "")
        lines.append(f"{f.word} — {f.pos}{g}" + (f", IPA {f.ipa}" if f.ipa else "")
                     + (f" [{f.via_form}]" if f.via_form else "")
                     + (" [only obsolete/rare senses]" if f.rank == 2 else ""))
        if f.grammar:
            lines.append(f"  key facts: {f.grammar}")
        elif f.head:
            lines.append(f"  head: {f.head}")
        for gloss, tags in f.senses[:max_senses]:
            lines.append(f"  - {gloss}" + (f"  ({tags})" if tags else ""))
    return "\n".join(lines)


_QUOTED = re.compile(r'["“„«*]([^"“”„«»*]{1,40})["”“»*]')
_WORD = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")

GROUNDING_HEADER = (
    "Verified facts from the iBeto {name} language pack (Wiktionary, CC BY-SA; "
    "grammar notes: Grimm Grammar, CC BY). "
    "They are correct: use them, and prefer them over your own memory."
)


def current(facts: list[Fact], old_tags: set[str] = OLD_TAGS) -> list[Fact]:
    """Facts for the model: drop obsolete/rare senses and obsolete-only entries when a
    current one exists (measured: Granite hedged "Gift can mean ..." when shown the
    obsolete feminine 'gift' entry, even labelled). The dictionary view keeps them."""
    out = []
    for f in facts:
        senses = [(g, t) for g, t in f.senses if not set(t.split()) & old_tags]
        if senses:
            out.append(Fact(**{**f.__dict__, "senses": senses}))
    return out or facts





# Grounding parameters: owned here, written into every pack as meta 'grounding' by the
# builder, and read back from the pack by BOTH this module and the phone
# (mobile/src/pack.ts) — so the two never carry their own copies.
GROUNDING_CONFIG = {
    "stop": sorted(set("""a an and are as at be but by can could did do does doing for from had has have
how i if in into is it its me my no not of on one or our sentence so than that the their them
then there these they this to too was we were what when where which who why will with would
you your german word words mean means meaning english say said please tell explain""".split())),
    "old_tags": sorted(OLD_TAGS),
    "note_min_score": 5.0,   # bm25 (negated); below this a match is too weak to show the model
    "note_max_chars": 1200,
    "note_k": 1,
    "max_words": 4,
    "max_senses": 4,
}


def config(con: sqlite3.Connection) -> dict:
    row = con.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()
    return json.loads(row["value"]) if row else GROUNDING_CONFIG


def _in_pack(con: sqlite3.Connection, w: str) -> bool:
    q = "SELECT 1 FROM entry WHERE word=? AND rank<2 LIMIT 1"
    return bool(con.execute(q, (w,)).fetchone() or
                (w[:1].isupper() and con.execute(q, (w.lower(),)).fetchone()))


def written_in_pack_language(con: sqlite3.Connection, text: str) -> bool:
    """True when the learner wrote in the pack's language (most words are known
    headwords and the text is not mostly English function words)."""
    words = _WORD.findall(text)
    if len(words) < 3:
        return False
    stop = set(config(con)["stop"])
    if sum(w.lower() in stop for w in words) / len(words) > 0.25:
        return False
    return sum(_in_pack(con, w) for w in words) / len(words) >= 0.7


def pick_words(con: sqlite3.Connection, text: str) -> list[str]:
    """Words to look up: quoted words, words with non-ASCII letters (ä, ß, é, ...), and
    when the learner writes in the pack's language, its nouns (gender, plural)."""
    out: list[str] = []
    for q in _QUOTED.findall(text):
        if len(q.split()) <= 2:
            out.append(q.strip())
    words = _WORD.findall(text)
    out += [w for w in words if not w.isascii()]
    if written_in_pack_language(con, text):
        for w in words[1:]:                       # sentence-initial capital is not a noun cue
            if w[:1].isupper() and con.execute(
                    "SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank=0", (w,)
            ).fetchone():
                out.append(w)
    return list(dict.fromkeys(out))[:config(con)["max_words"]]


def about_pack_language(con: sqlite3.Connection, text: str) -> bool:
    """The message names the pack's language ("German", "Deutsch") or is written in it."""
    names = {r["value"].lower() for r in con.execute(
        "SELECT value FROM meta WHERE key IN ('name', 'endonym')")}
    return bool(names & {w.lower() for w in _WORD.findall(text)}) or \
        written_in_pack_language(con, text)


def notes_for(con: sqlite3.Connection, text: str) -> list[sqlite3.Row]:
    """Best grammar-note sections for the content words of `text` (FTS5, bm25)."""
    cfg = config(con)
    k, stop = cfg["note_k"], set(cfg["stop"])
    terms = [w.lower() for w in _WORD.findall(text) if len(w) > 2 and w.lower() not in stop]
    if not terms:
        return []
    query = " OR ".join(f'"{t}"' for t in dict.fromkeys(terms))
    # Notes the course itself links to a unit (core grammar) outrank peripheral pages:
    # measured, the spelling-reform page made Granite claim nouns are capitalized
    # "because of the spelling reform".
    rows = con.execute(
        "SELECT c.note_id, c.heading, c.body, -bm25(note_chunk) AS score, n.title, n.url, "
        "EXISTS (SELECT 1 FROM unit_note u WHERE u.note_id = c.note_id) AS core "
        "FROM note_chunk c JOIN note n ON n.id = c.note_id WHERE note_chunk MATCH ? "
        "ORDER BY core DESC, bm25(note_chunk) LIMIT ?", (query, k + 3)).fetchall()
    out: list[sqlite3.Row] = []
    used = 0
    stems = {t[:5] for t in terms}
    for r in rows:
        hay = f"{r['heading']} {r['body']}".lower()
        if (r["score"] < cfg["note_min_score"] or sum(st in hay for st in stems) < 2
                or used + len(r["body"]) > cfg["note_max_chars"]):
            continue
        out.append(r)
        used += len(r["body"])
        if len(out) == k:
            break
    return out


def false_friends(con: sqlite3.Connection, words: list[str]) -> list[str]:
    out = []
    for w in words:
        for r in con.execute("SELECT * FROM false_friend WHERE word=? COLLATE NOCASE", (w,)):
            out.append(f'FALSE FRIEND: "{r["target"]}" means "{r["meaning"]}". It does NOT mean '
                       f'English "{r["looks_like"]}" (that is "{r["looks_like_is"]}").')
    return out


def grounding(con: sqlite3.Connection, text: str) -> str:
    """System-prompt block with verified facts and grammar notes for `text` ('' if none)."""
    cfg = config(con)
    words = pick_words(con, text)
    old = set(cfg["old_tags"])
    facts = [f for w in words for f in current(lookup(con, w), old)]
    friends = false_friends(con, words)
    notes = notes_for(con, text) if (facts or about_pack_language(con, text)) else []
    if not facts and not notes and not friends:
        return ""
    name = con.execute("SELECT value FROM meta WHERE key='name'").fetchone()["value"]
    parts = [GROUNDING_HEADER.format(name=name)]
    parts += friends
    if facts:
        parts.append(render(facts, articles(con), cfg["max_senses"]))
    for r in notes:
        parts.append(f"Grammar note ({r['title']} — {r['heading']}):\n{r['body']}")
    return "\n\n".join(parts)
