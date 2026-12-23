"""Build a language pack (SQLite) from registered open sources.

    uv run python -m ibeto.packs.build de --kaikki ~/ibeto-data/raw/kaikki/German.jsonl \
        --dib ~/ibeto-data/raw/dib/html --grimm ~/ibeto-data/raw/gg --out ~/ibeto-data/packs/de.pack.sqlite
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import tempfile
import time
from importlib.resources import files
from pathlib import Path

from ibeto.packs.dib import add_course
from ibeto.packs.dictionary import KAIKKI_SOURCE, read_kaikki
from ibeto.packs.francais_interactif import add_french_course
from ibeto.packs.grimm import add_grammar
from ibeto.packs.jpn101 import add_japanese_starter
from ibeto.packs.lesson_path import add_step_legacy
from ibeto.packs.lets_learn_english import add_english_course
from ibeto.packs.lookup import CHECKS_AUX, FACTS_V2, GROUNDING_CONFIG
from ibeto.packs.trayectos import add_spanish_course

PACK_FORMAT = 1
# Retrieval v2 cue words: articles, auxiliaries and grammar terms that are usually the OPTIONS
# or the topic of a question ("der, die or das?", "haben or sein?") rather than its target, so
# lookup demotes them; and words that name the next word as the target ("das Wort Milch").
_DE_CUES = """der die das den dem des ein eine einen einem einer eines haben sein werden oder
ich du er sie es wir ihr
Perfekt Plural Singular Mehrzahl Einzahl Artikel Geschlecht Hilfsverb Fall Kasus Nominativ Akkusativ
Dativ Genitiv Präposition Verb Nomen Substantiv Wort Satz Englisch Deutsch maskulin feminin neutral
plural gender article case dative accusative genitive nominative auxiliary helper preposition verb
noun sentence masculine feminine neuter""".split()
# Retrieval v3: English words that would match a German noun only through capitalisation. Derived
# from the pack by english_homographs() and stored as data so that every pack (and every test
# fixture extracted from one) carries the same list; tests check it against a fresh derivation.
_HOMOGRAPHS = Path(__file__).with_name("de_english_homographs.json")
LANGS = {
    "en": {"name": "English", "endonym": "English", "articles": {}},
    "fr": {"name": "French", "endonym": "Français", "articles": {}},
    "es": {"name": "Spanish", "endonym": "Español", "articles": {}},
    "ja": {"name": "Japanese", "endonym": "日本語", "articles": {}},
    "de": {"name": "German", "endonym": "Deutsch", "articles": {"m": "der", "f": "die", "n": "das"},
           "grounding": {"cue_words": _DE_CUES,
                         "name_cues": GROUNDING_CONFIG["name_cues"]
                         + ["Wort", "Nomen", "Substantiv", "Verb", "Präposition", "Adjektiv"],
                         "english_homographs": json.loads(_HOMOGRAPHS.read_text(encoding="utf-8"))["words"]
                         if _HOMOGRAPHS.exists() else [],
                         "homograph_articles": ["der", "die", "das"]}},
}
V3_KEYS = ("english_homographs", "homograph_articles", "homograph_noun_cues", "homograph_frames",
           "homograph_links", "homograph_meaning")


def english_homographs(con: sqlite3.Connection, min_count: int = 20) -> list[str]:
    """Lower-case words written at least `min_count` times in the pack's English glosses (German nouns
    there are capitalised, so they do not count) that are the lower-case form of a German noun and
    have no lower-case entry of their own: in English text they would reach a German entry only
    through capitalisation ("go" -> Go, "letter" -> Letter)."""
    counts = collections.Counter(w for (g,) in con.execute("SELECT gloss FROM sense")
                                 for w in re.findall(r"\b[a-z]+\b", g))
    nouns = {r[0].lower() for r in con.execute("SELECT word FROM entry WHERE pos = 'noun'")}
    lower = {r[0] for r in con.execute("SELECT word FROM entry WHERE word = lower(word)")}
    return sorted(w for w, c in counts.items() if c >= min_count and w in nouns and w not in lower)


def grounding_config(lang: str, retrieval: int | None = None, facts: int | None = None,
                     checks: str | None = None, topics: int | None = None) -> dict:
    """The grounding parameters written into a pack: the owner's (lookup.GROUNDING_CONFIG) plus
    the language's particularities. retrieval=2 gives the v2 parameters exactly as v2 packs carry
    them (no v3 keys), so earlier v2 packs and results stay reproducible. facts=2 adds the facts
    style 2 parameters (lookup.FACTS_V2); None or 1 leaves the config exactly as before. checks='aux3' (verdict lines
    for the model) or 'aux5' (the app writes the reply) enables the wrong-auxiliary check (lookup.CHECKS_AUX); None leaves the config exactly as before."""
    cfg = GROUNDING_CONFIG | LANGS[lang].get("grounding", {})
    if retrieval is not None and retrieval < cfg["retrieval"]:
        if retrieval != 2:
            raise ValueError(f"no parameter set for retrieval {retrieval}")
        cfg = {k: v for k, v in cfg.items() if k not in V3_KEYS} | {"retrieval": 2}
    if facts not in (None, 1, 2):
        raise ValueError(f"no parameter set for facts style {facts}")
    if checks not in (None, *CHECKS_AUX):
        raise ValueError(f"no such check set: {checks}")   # v0 'aux' (§23a), v1 'aux1' (§24.5), v2 'aux2' (§25.7) withdrawn
    if topics not in (None, 0, 1):
        raise ValueError(f"no topic routing {topics}")
    cfg = cfg | FACTS_V2 if facts == 2 else cfg
    cfg = cfg | {"topics": 1} if topics == 1 else cfg   # §28.2 topic routing (lookup.topic_notes); else as before
    return cfg | {"checks": [checks]} if checks else cfg


def create(out: Path, lang: str, built: str | None = None) -> sqlite3.Connection:
    """A new empty pack at `out`. `built` (YYYY-MM-DD) is the date recorded in its meta, today by default;
    fixing it makes a rebuild from the same source byte-identical (the bundled French pack)."""
    if out.exists():
        out.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(out)
    con.executescript(files("ibeto.packs").joinpath("schema.sql").read_text())
    meta = {"format": str(PACK_FORMAT), "lang": lang, "name": LANGS[lang]["name"],
            "endonym": LANGS[lang]["endonym"],
            "license": "CC BY-SA 4.0", "built": built or time.strftime("%Y-%m-%d"),
            "articles": json.dumps(LANGS[lang]["articles"], ensure_ascii=False),
            "grounding": json.dumps(grounding_config(lang), ensure_ascii=False)}
    con.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
    return con


def add_source(con: sqlite3.Connection, src: dict) -> None:
    con.execute("INSERT INTO source VALUES (:id,:title,:author,:license,:url,:changes)", src)


def add_dictionary(con: sqlite3.Connection, lines, lang: str) -> int:
    add_source(con, KAIKKI_SOURCE)
    n = 0
    for e in read_kaikki(lines, lang):
        cur = con.execute("INSERT INTO entry(word,pos,gender,ipa,head,grammar,rank,source) "
                          "VALUES (?,?,?,?,?,?,?,?)",
                          (e.word, e.pos, e.gender, e.ipa, e.head, e.grammar, e.rank,
                           KAIKKI_SOURCE["id"]))
        eid = cur.lastrowid
        con.executemany("INSERT INTO sense VALUES (?,?,?,?)",
                        [(eid, i, g, t) for i, (g, t) in enumerate(e.senses)])
        con.executemany("INSERT INTO form VALUES (?,?,?)", [(eid, f, t) for f, t in e.forms])
        n += 1
    # a form that is also a headword is found through its own (form-of) entry
    con.execute("DELETE FROM form WHERE form IN (SELECT word FROM entry)")
    return n


def build_course(lang: str, out: Path, add, built: str | None = None) -> dict:
    """A course pack (format 2): `add(con)` writes the course into a new pack for `lang` and returns its counts;
    the pack is staged and renamed to `out` only once complete (no half-built file under the final name). The
    single owner of the staged build for every bundled course."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        staged = Path(scratch) / out.name
        con = create(staged, lang, built)
        con.execute("UPDATE meta SET value = '2' WHERE key = 'format'")
        try:
            with con:
                counts = add(con)
                add_step_legacy(con, lang)
            con.execute("VACUUM")
        finally:
            con.close()
        staged.replace(out)
    return counts


def build_french(raw: Path, out: Path, audio_dir: Path, built: str | None = None) -> dict:
    """The French course pack from the pinned Français interactif inputs in `raw`; its recordings are encoded
    into `audio_dir`."""
    return build_course("fr", out, lambda con: add_french_course(con, raw, audio_dir), built)


def build_japanese(raw: Path, out: Path, built: str | None = None) -> dict:
    """The Japanese starter pack (JPN101 preview) from the pinned PDFs in `raw`."""
    return build_course("ja", out, lambda con: add_japanese_starter(con, raw), built)


def build_english(raw: Path, out: Path, audio_dir: Path, built: str | None = None) -> dict:
    """The English course pack (Let's Learn English pilot) from the pinned VOA inputs in `raw`; its recordings are
    encoded into `audio_dir`."""
    return build_course("en", out, lambda con: add_english_course(con, raw, audio_dir), built)


def build_spanish(raw: Path, out: Path, audio_dir: Path, built: str | None = None) -> dict:
    """The Spanish course pack (Trayectos Vol. 1, the modules imported so far) from the pinned inputs in `raw`; its
    recordings are encoded into `audio_dir`."""
    return build_course("es", out, lambda con: add_spanish_course(con, raw, audio_dir), built)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("lang", choices=sorted(LANGS))
    ap.add_argument("--kaikki", help="kaikki.org JSONL for the German pack")
    ap.add_argument("--fi", type=Path, help="dir with the pinned Français interactif inputs (fr)")
    ap.add_argument("--audio", type=Path, help="dir the course recordings are encoded into (en, es, fr)")
    ap.add_argument("--jpn101", type=Path, help="dir with the pinned JPN101 PDFs (ja)")
    ap.add_argument("--lle", type=Path, help="dir with the pinned Let's Learn English inputs (en)")
    ap.add_argument("--tr", type=Path, help="dir with the pinned Trayectos inputs (es)")
    ap.add_argument("--dib", help="dir with Deutsch im Blick voc{N}.html pages (de only)")
    ap.add_argument("--grimm", help="dir with Grimm Grammar <slug>.html pages (de only)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--built", help="date recorded in the pack (YYYY-MM-DD); default today")
    args = ap.parse_args()
    if args.built and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.built):
        ap.error("--built takes YYYY-MM-DD")
    out = Path(args.out).expanduser()
    if args.lang == "en":
        if not args.lle or not args.audio or args.fi or args.kaikki:
            ap.error("the English course takes --lle, --audio and --out")
        print(f"{out}: {build_english(args.lle.expanduser(), out, args.audio.expanduser(), args.built)}")
        return
    if args.lang == "es":
        if not args.tr or not args.audio or args.fi or args.kaikki:
            ap.error("the Spanish course takes --tr, --audio and --out")
        print(f"{out}: {build_spanish(args.tr.expanduser(), out, args.audio.expanduser(), args.built)}")
        return
    if args.lang == "ja":
        if not args.jpn101 or args.fi or args.kaikki:
            ap.error("the Japanese starter takes --jpn101 and --out")
        print(f"{out}: {build_japanese(args.jpn101.expanduser(), out, args.built)}")
        return
    if args.lang == "fr":
        if not args.fi or not args.audio or args.kaikki or args.dib or args.grimm:
            ap.error("the French course takes --fi, --audio and --out")
        counts = build_french(args.fi.expanduser(), out, args.audio.expanduser(), args.built)
        print(f"{out}: {counts}")
        return
    if not args.kaikki or args.fi:
        ap.error("the German pack requires --kaikki and does not use --fi")
    con = create(out, args.lang, args.built)
    with open(Path(args.kaikki).expanduser(), encoding="utf-8") as f:
        n = add_dictionary(con, f, args.lang)
    if args.dib:
        problems = add_course(con, Path(args.dib).expanduser())
        units = con.execute("SELECT count(*) FROM unit").fetchone()[0]
        vocab, linked = con.execute("SELECT count(*), count(entry_id) FROM unit_vocab").fetchone()
        print(f"course: {units} units, {vocab} vocabulary rows, {linked} linked to the dictionary, "
              f"{len(problems)} cross-check problems")
        report = out.with_suffix(".review.txt")
        report.write_text("\n".join(problems) + "\n", encoding="utf-8")
        print(f"review list -> {report}")
    if args.grimm:
        notes = add_grammar(con, Path(args.grimm).expanduser(),
                            Path(args.dib).expanduser() if args.dib else None)
        chunks = con.execute("SELECT count(*) FROM note_chunk").fetchone()[0]
        links = con.execute("SELECT count(*) FROM unit_note").fetchone()[0]
        ff = con.execute("SELECT count(*) FROM false_friend").fetchone()[0]
        print(f"grammar: {notes} notes, {chunks} sections, {links} unit links, "
              f"{ff} false friends")
    con.commit()
    con.execute("VACUUM")
    con.close()
    print(f"{out}: {n} dictionary entries, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
