"""Query a language pack and render verified facts for the model's context."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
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
    id: int | None = None            # entry id (deduplication across picked words)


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
                        r["rank"], senses, (via or {}).get(r["id"]), r["id"]))
    return out


def lookup(con: sqlite3.Connection, word: str, limit: int = 4, follow: bool = False) -> list[Fact]:
    """Exact headword first (case-sensitive, then case-insensitive), then inflected forms.
    Ordered by rank so current usage comes before obsolete senses.
    follow=True (retrieval v2): a form-of entry (rank 1, e.g. 'gegangen: past participle of
    gehen') is replaced by its lemma's entries, labelled with the link; and a lower-case word
    whose capitalised form is a current noun also shows that noun (arm / Arm: both readings, the
    exact case first), so case ambiguity stays visible instead of being resolved silently."""
    facts = _lookup_v1(con, word, limit)
    if not follow:
        return facts
    out: list[Fact] = []
    for f in facts:
        lemmas = _form_of(f) if f.rank == 1 else []
        found = []
        for lemma, gloss in lemmas:
            rows = con.execute("SELECT * FROM entry WHERE word=? AND pos=? AND rank<2 ORDER BY rank, id LIMIT 2",
                               (lemma, f.pos)).fetchall()
            found += _facts(con, rows, {r["id"]: f"{f.word} = {gloss}" for r in rows})
        out += found or [f]
    w = word.strip()
    if w[:1].islower() and _cap(w) != w:
        rows = con.execute("SELECT * FROM entry WHERE word=? AND pos='noun' AND rank=0 ORDER BY id LIMIT 2",
                           (_cap(w),)).fetchall()
        out += _facts(con, rows)
    return _dedupe(out)[:limit]


_FORM_OF = re.compile(r"(?:^|\s)of ([^\W\d_][^\s:;,()]*)")


def _cap(w: str) -> str:
    return w[:1].upper() + w[1:]


def _form_of(f: Fact) -> list[tuple[str, str]]:
    """(lemma, gloss) pairs named by the form-of senses of an entry (at most 2 lemmas)."""
    out: list[tuple[str, str]] = []
    for gloss, tags in f.senses:
        m = _FORM_OF.search(gloss) if "form-of" in tags.split() else None
        if m and m.group(1) not in [x for x, _ in out]:
            out.append((m.group(1), gloss))
    return out[:2]


def _dedupe(facts: list[Fact]) -> list[Fact]:
    seen: set = set()
    out = []
    for f in facts:
        if f.id not in seen:
            seen.add(f.id)
            out.append(f)
    return out


def _lookup_v1(con: sqlite3.Connection, word: str, limit: int) -> list[Fact]:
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


GENDER_NAMES = {"m": "masculine", "f": "feminine", "n": "neuter"}


def _gender(f: Fact, arts: dict[str, str], style: int) -> str:
    """Facts style 1: ", n (das)". Facts style 2 (llm-finetuning/IMPLEMENTATION_REPORT.md §20a):
    ", gender: NEUTER (das Kind); it is not masculine or feminine". Measured on the phone GGUF:
    "Why is Kind feminine?" 2/10 right with ", n (das)", 2/10 with "neuter (das Kind)" and 10/10
    with the explicit contrast. The contrast is drawn from the pack's own articles (its genders)."""
    codes = f.gender.split("/")
    art = "/".join(arts[x] for x in codes if x in arts)
    if style < 2 or not all(x in GENDER_NAMES and x in arts for x in codes):
        return f", {f.gender}" + (f" ({art})" if art else "")
    others = [GENDER_NAMES[x] for x in arts if x in GENDER_NAMES and x not in codes]
    return (f", gender: {' or '.join(GENDER_NAMES[x].upper() for x in codes)} ({art} {f.word})"
            + (f"; it is not {' or '.join(others)}" if others else ""))


def render(facts: list[Fact], arts: dict[str, str], max_senses: int = 99, style: int = 1) -> str:
    """Compact, model-facing fact block. Old senses are labelled, never hidden.
    Key grammar gets its own line (measured: "auxiliary sein" buried at the end of the
    headword line was ignored by Granite); the raw headword line is then omitted.
    style: the pack's grounding "facts" parameter (1 if absent; see _gender)."""
    lines = []
    for f in facts:
        g = _gender(f, arts, style) if f.gender else ""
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
    # --- retrieval v2 (llm-finetuning/IMPLEMENTATION_REPORT.md). A pack whose stored config has
    # no "retrieval" key behaves as v1, byte for byte; `python -m ibeto.packs.migrate` restamps
    # an existing pack with this config (plus its language's cue words, see build.LANGS).
    "retrieval": 3,
    "max_facts": 6,              # entries rendered, after deduplication across picked words
    "unquoted_pos": ["noun", "prep", "verb"],   # what an unquoted lower-case word may be a target as
    "name_cues": ["word", "noun", "verb", "preposition", "adjective"],   # "the noun X": X is named
    "cue_words": [],             # per language (build.LANGS): grammar/option words, demoted as targets
    # --- retrieval v3 (2026-11-29): English words that would only match a German noun through
    # capitalisation ("go" -> Go, "letter" -> Letter) are not targets in English text unless the
    # message names them as German words ("der bank", "gender of hand", "does gift mean").
    "english_homographs": [],    # per language (build.LANGS, derived from the pack's glosses)
    "homograph_articles": [],    # per language: "der, die or das kind?"
    "homograph_noun_cues": ["noun", "word"],
    "homograph_frames": ["gender", "plural", "article"],
    "homograph_links": ["is", "of", "for"],
    "homograph_meaning": ["mean", "means"],
}

# Facts style 2 (2026-11-30, IMPLEMENTATION_REPORT.md §20a): explicit gender contrast and no grammar
# notes (the best-ranked note was off-topic for 3 of 3 failing smoke questions and turned a right
# "Probleme" into "den Problemen"). Opt-in per pack (build.grounding_config(facts=2), migrate
# --facts 2): packs without the "facts" key keep style 1 byte for byte.
FACTS_V2 = {"facts": 2, "note_k": 0}
# Checks (2026-11-30, IMPLEMENTATION_REPORT.md §22): verdicts decided by code from the pack and written into the
# fact block; the model only phrases them (§20a: with a correct written verdict Granite relays it 9-10/10, and
# without one it neither accepts nor rejects sentences reliably). Opt-in per pack (migrate --checks aux3).
# "aux3" is check v3 (§26); v0 "aux", v1 "aux1" and v2 "aux2" are withdrawn (CHECKS_WITHDRAWN) and refused when a
# pack names them. "aux5" (§27.4) gives the same verdicts, but the app writes the reply (verdict_reply) and the model
# is not called for that message; the reply names only the auxiliary swap (aux4 is withdrawn).
CHECK_LINES, CHECK_REPLY = "aux3", "aux5"
CHECKS_AUX = (CHECK_LINES, CHECK_REPLY)


def grammar_key(grammar: str | None, name: str) -> str | None:
    """One key fact from an entry's grammar line ('past participle: gegangen; Perfekt auxiliary: sein')."""
    m = re.search(rf"(?:^|; ){re.escape(name)}: ([^;]+)", grammar or "")
    return m.group(1).strip() if m else None


def config(con: sqlite3.Connection) -> dict:
    """The pack's own grounding parameters. A pack without them (none built by ibeto.packs.build)
    gets the owner's values with retrieval v1: an unconfigured pack never silently changes
    behaviour (the phone refuses such a pack instead, see mobile/src/pack.ts)."""
    row = con.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()
    return json.loads(row["value"]) if row else GROUNDING_CONFIG | {"retrieval": 1}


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
    """Words to look up. v1 (packs without "retrieval" >= 2): quoted words, words with non-ASCII
    letters (ä, ß, é, ...), and when the learner writes in the pack's language, its nouns.
    v2 adds unquoted targets, in priority tiers (see _pick_words_v2)."""
    if config(con).get("retrieval", 1) >= 2:
        return _pick_words_v2(con, text)
    return _pick_words_v1(con, text)


def _pick_words_v1(con: sqlite3.Connection, text: str) -> list[str]:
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


_SENTENCE = re.compile(r"[.!?\n]+")
_CLAUSE = re.compile(r"[:;]+")


def _segments(text: str) -> list[tuple[str, bool]]:
    """Learner text units, each with whether its first word starts a sentence: quoted passages
    of 3+ words (usually the learner's sentence), then the rest of the message (short quotes
    stay in it: 'Why is it "der Haus"?') split at sentence
    punctuation and at colons. After a colon the first word may be a noun ("Ich habe gelernt:
    Haus ist neutral"), so it is not skipped as sentence-initial."""
    quoted = [(q, True) for q in _QUOTED_LONG.findall(text) if len(q.split()) > 2]
    rest = _QUOTED_LONG.sub(lambda m: " " if len(m.group(1).split()) > 2 else m.group(0), text)
    out = []
    for sentence in _SENTENCE.split(rest):
        out += [(c, j == 0) for j, c in enumerate(_CLAUSE.split(sentence)) if c.strip()]
    return quoted + out


_QUOTED_LONG = re.compile(r'["“„«]([^"“”„«»]{1,200})["”“»]')


def _analyse(con: sqlite3.Connection, w: str, pos_ok: set[str], headword_first: bool = True) -> tuple[str, list[str]] | None:
    """What an unquoted word could be a target as:
      ('noun', [Lemma]) for a noun entry (rank <= 1: the pack ranks agent nouns such as Lehrer,
        tagged form-of by Wiktionary, as 1), also the capitalised form of a lower-case word that
        has no entry of its own (lampe -> Lampe);
      (pos, [w]) for a current headword of an allowed part of speech;
      ('participle', lemmas) for a form that is only a past participle (gegangen -> gehen);
      ('ambiguous', lemmas) for a participle that is also a finite form (verlangt, bedeutet);
      ('finite', lemmas) for another inflected verb form (kommt, habe): not a target;
      None otherwise. Bounded: at most four indexed queries.
    headword_first=False (the aux check only) skips the current-headword answer, so a participle spelled like a
    headword (entflohen, also an old verb entry) gets its participle reading; the default is unchanged."""
    if w[:1].isupper():
        if con.execute("SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank<2 LIMIT 1", (w,)).fetchone():
            return "noun", [w]
        return None
    exact = con.execute("SELECT * FROM entry WHERE word=? AND rank<2 ORDER BY rank, id LIMIT 4", (w,)).fetchall()
    for r in exact:
        if headword_first and r["rank"] == 0 and r["pos"] in pos_ok:
            return r["pos"], [w]
    if not exact:
        if "noun" in pos_ok and con.execute(
                "SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank<2 LIMIT 1", (_cap(w),)).fetchone():
            return "noun", [_cap(w)]
        hit = con.execute("SELECT e.word, e.pos FROM form f JOIN entry e ON e.id=f.entry_id "
                          "WHERE f.form=? AND e.rank=0 ORDER BY e.id LIMIT 1", (w,)).fetchone()
        return ("finite", [hit["word"]]) if hit and hit["pos"] in pos_ok else None
    participle, finite = [], []
    for f in _facts(con, [r for r in exact if r["rank"] == 1 and r["pos"] in pos_ok]):
        for gloss, tags in f.senses:
            m = _FORM_OF.search(gloss) if "form-of" in tags.split() else None
            if m:
                (participle if "participle" in tags.split() else finite).append(m.group(1))
    if participle:
        return ("ambiguous" if finite else "participle"), list(dict.fromkeys(participle + finite))
    if finite:
        return "finite", list(dict.fromkeys(finite))
    return None


def _named_homograph(ws: list[str], i: int, cfg: dict) -> bool:
    """v3: is the English-looking word ws[i] named as a German word? A non-noun cue ("the verb go")
    says no; an article, a noun cue, a gender/plural/article frame or a meaning question says yes."""
    prev = ws[i - 1].lower() if i else ""
    nxt = ws[i + 1].lower() if i + 1 < len(ws) else ""
    noun_cues = set(cfg["homograph_noun_cues"])
    if prev in {c.lower() for c in cfg["name_cues"]} - noun_cues:
        return False
    if prev in set(cfg["homograph_articles"]) | noun_cues or nxt in set(cfg["homograph_meaning"]):
        return True
    return prev in set(cfg["homograph_links"]) and any(
        t.lower() in set(cfg["homograph_frames"]) for t in ws[max(0, i - 4):i - 1])


def _pick_words_v2(con: sqlite3.Connection, text: str) -> list[str]:
    """Tiers, each in text order, deduplicated case-insensitively:
      0. quoted words (explicit targets; a quoted 'der' or 'sein' stays a target);
      1. words named by a cue ("the noun Schule", "das Wort Milch", "die Präposition bis");
      2. words with non-ASCII letters; current nouns written with a capital after the first word
         of a segment; and, in segments written in the pack's language, lower-case nouns/verbs
         and past participles (gegangen -> gehen; tee -> Tee), not ASCII prepositions;
      3. in other segments, only when the message is about the pack's language: lower-case words
         that are nouns (lampe -> Lampe), prepositions, verbs or past participles; then
         capitalised nouns that START a segment ("Haus: wie lautet die Mehrzahl?").
    v3 (retrieval >= 3): outside segments written in the pack's language, a lower-case word from
    english_homographs is skipped unless _named_homograph says the message names it.
    Finite verb forms (verlangt, kommt) are never unquoted targets.
    Cue words (articles, auxiliaries, grammar terms: options in "der, die or das?" rather than
    targets) are demoted from tiers 1-3: used only when nothing else was found."""
    cfg = config(con)
    stop, pos_ok = set(cfg["stop"]), set(cfg["unquoted_pos"])
    homographs = set(cfg.get("english_homographs", [])) if cfg.get("retrieval", 1) >= 3 else set()
    if cfg.get("retrieval", 1) >= 3:
        # v3: non-letter "alphanumerics" (², Ⅻ) are word characters for Python's \w but not for the
        # phone's \p{L}; blank them so both tokenise identically (full review 2026-11-29, #7)
        text = "".join(" " if unicodedata.category(c) in ("No", "Nl") else c for c in text)
    cues = {c.lower() for c in cfg["cue_words"]}
    name_cues = {c.lower() for c in cfg["name_cues"]}
    tiers: list[list[str]] = [[], [], [], []]
    demoted: list[str] = []
    for q in _QUOTED.findall(text):
        if len(q.split()) <= 2:
            tiers[0].append(q.strip())
    cache: dict[str, tuple[str, list[str]] | None] = {}

    def analyse(w):
        if w not in cache:
            cache[w] = _analyse(con, w, pos_ok)
        return cache[w]

    def place(w, tier, native=False, aux=False):
        a = analyse(w)
        if a is None and w[:1].isupper():
            a = analyse(w.lower())        # sentence-initial verb: "Heißt Pickel ...?"
            a = a if a and a[0] in ("finite", "ambiguous") else None
        if a is None and tier != 1 and w.isascii():
            return
        kind = a[0] if a else None
        if kind == "ambiguous":           # a participle only next to an auxiliary
            kind = "participle" if aux else "finite"
        if tier != 1 and (kind == "finite" or (native and kind == "prep" and w.isascii())):
            return      # finite verbs are not targets; every German sentence has prepositions
        lemmas = a[1] if a else [w]
        if w.lower() in cues or any(x.lower() in cues for x in lemmas):
            demoted.append(w)
        else:
            tiers[tier].append(w)

    initial_nouns: list[str] = []
    whole = _WORD.findall(text)
    about = about_pack_language(con, text) or any(w.lower() in cues for w in whole)
    for seg, initial in _segments(text):
        ws = _WORD.findall(seg)
        native = written_in_pack_language(con, seg)
        # an auxiliary in the segment: a verb (form) of a cue lemma (haben, sein, werden)
        aux = any((a := analyse(x)) and a[0] in ("verb", "finite") and {y.lower() for y in a[1]} & cues
                  for x in ws if x.islower())
        for i, w in enumerate(ws):
            if w.lower() in stop:
                continue
            if not native and w in homographs and not _named_homograph(ws, i, cfg):
                continue        # v3: an English word, not a German target
            if i and ws[i - 1].lower() in name_cues and w.lower() not in cues:
                place(w, 1)
            elif not w.isascii():
                place(w, 2, aux=aux)
            elif w[:1].isupper():
                if i or not initial:
                    place(w, 2)
                elif len(w) > 1:            # "Haus: wie lautet die Mehrzahl?" (lowest tier)
                    initial_nouns.append(w)
            elif native:
                place(w, 2, native=True, aux=aux)
            else:
                tiers[3].append((w, aux))
    about = about or any(tiers[:3])
    lower = tiers[3]
    tiers[3] = []
    if about:
        for w, aux in lower:
            place(w, 3, aux=aux)
        for w in initial_nouns:
            if (a := analyse(w)) and a[0] == "noun":
                place(w, 3)
    picked = [w for t in tiers for w in t] or demoted
    out, seen = [], set()
    for w in picked:
        if w.lower() not in seen:
            seen.add(w.lower())
            out.append(w)
    return out[:cfg["max_words"]]


def about_pack_language(con: sqlite3.Connection, text: str) -> bool:
    """The message names the pack's language ("German", "Deutsch") or is written in it."""
    names = {r["value"].lower() for r in con.execute(
        "SELECT value FROM meta WHERE key IN ('name', 'endonym')")}
    return bool(names & {w.lower() for w in _WORD.findall(text)}) or \
        written_in_pack_language(con, text)


def notes_for(con: sqlite3.Connection, text: str, unit: str | None = None,
              topics: list[tuple[str, list[str]]] | None = None) -> list[sqlite3.Row]:
    """Best grammar-note sections for the content words of `text` (FTS5, bm25).
    topics (topic_spans, §28.2): the named topics' sections, chosen by topic_sections (§29), not by bm25."""
    cfg = config(con)
    if topics:
        return topic_sections(con, text, topics)
    # unit (lesson chat, §28): only the notes the course links to that chapter, LESSON_NOTE_K of them
    k = LESSON_NOTE_K if unit else cfg["note_k"]
    if k <= 0:   # notes off (facts style 2); the loop below would otherwise return up to k + 3
        return []
    return _notes_ranked(con, text, cfg, k, "(? IS NULL OR c.note_id IN (SELECT note_id FROM unit_note WHERE unit_id = ?))",
                         (unit, unit))


def _notes_ranked(con: sqlite3.Connection, text: str, cfg: dict, k: int, where: str, args: tuple) -> list[sqlite3.Row]:
    stop = set(cfg["stop"])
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
        f"AND {where} ORDER BY core DESC, bm25(note_chunk) LIMIT ?", (query, *args, k + 3)).fetchall()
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


# --- check "aux3": wrong Perfekt auxiliary (haben with a sein-only verb) ---------------------------------
# v3 (2026-12-13, IMPLEMENTATION_REPORT.md §26) is v2 with the same verdicts and two changes to the words (Review 5,
# §25.7): the tail no longer asks the model to explain (F1: its added reasons were often false grammar), and a
# participle of more than one sein-only verb names them all (F9: geronnen is rinnen or gerinnen).
# v2 (2026-12-12, IMPLEMENTATION_REPORT.md §25). v0 ("aux", §22) and v1 ("aux1", §24) are WITHDRAWN: both wrote
# false verdicts on correct sentences (v0: "Er hat mich übergangen", §23a; v1: "Das Schiff hat am Morgen den Hafen
# angelaufen", "Der hohe Preis hat viele Kunden abgeschreckt", set S2 §24.5). A pack that still names one is
# refused, never silently run with other code. v1 looked for an object and gave a verdict when it found none;
# v2 REFUSES BY DEFAULT: it gives a verdict only when every word of the clause is read as something that cannot
# be a direct object (clause_safe). A word it cannot read means no verdict; the model answers, as before.
HABEN_TO_SEIN = {"habe": "bin", "hast": "bist", "hat": "ist", "haben": "sind", "habt": "seid",
                 "hatte": "war", "hattest": "warst", "hatten": "waren", "hattet": "wart",
                 "hätte": "wäre", "hättest": "wärst", "hätten": "wären", "hättet": "wärt"}
# v1 adds the subjunctive I forms (sei, seien: reported speech, where v0 wrote "... kokettiert bin")
SEIN_FORMS = {"bin", "bist", "ist", "sind", "seid", "war", "warst", "waren", "wart", "sein", "gewesen",
              "wäre", "wären", "wärst", "wärt", "sei", "seist", "seien", "seiet"}
CHECK_TAIL = "Tell the learner this result and the correct sentence. Do not add any other grammar rule or reason."
CHECKS_WITHDRAWN = {
    "aux": "check aux v0 wrote false verdicts (IMPLEMENTATION_REPORT.md §23a); migrate with --checks aux3",
    "aux1": "check aux v1 wrote false verdicts (IMPLEMENTATION_REPORT.md §24.5); migrate with --checks aux3",
    "aux2": "check aux v2 asked the model to explain, and its reasons were often false (IMPLEMENTATION_REPORT.md "
            "§25.7); migrate with --checks aux3",
    "aux4": "check aux v4's reply called the learner's whole sentence correct after changing only the auxiliary "
            "(IMPLEMENTATION_REPORT.md §27.3); migrate with --checks aux5"}
# Sein-only in the source but haben in a common sense the source does not mark. Each entry needs its reason;
# the list is for a German speaker to audit (the 943 sein-only entries were never reviewed by one).
AUX_SENSE_EXCEPTIONS = {
    "folgen": "'to obey' takes haben (Das Kind hat nicht gefolgt); Wiktionary lists sein only (§23a finding 2)",
    "altern": "ist gealtert and hat gealtert are both standard; Wiktionary lists sein only (a Wiktionary example "
              "uses 'hatte ... gealtert', §24 development corpus)",
    "abschrecken": "transitive 'to deter, to put off' and 'to quench' take haben (hat viele Kunden abgeschreckt); "
                   "Wiktionary lists sein only (set S2, §24.5)",
    # §25 audit of the sein-only verbs (Claude as German reviewer, §17): haben with no object, where the clause
    # reader cannot help. Verbs that take haben only with an object are NOT listed: clause_safe refuses those.
    "wachen": "'to keep watch' takes haben (hat am Bett gewacht)",
    "hocken": "hat gehockt in standard German, ist gehockt in the south",
    "vorstehen": "'to head, to preside over' takes haben (hat dem Verein vorgestanden); south German ist",
    "fortwähren": "takes haben (hat fortgewährt)",
    "kreisen": "hat gekreist and ist gekreist are both standard",
    "paddeln": "hat gepaddelt (the activity) and ist gepaddelt (to a place) are both standard",
    "galoppieren": "hat galoppiert and ist galoppiert are both standard",
    "desertieren": "hat desertiert and ist desertiert are both standard",
    "flanieren": "hat flaniert and ist flaniert are both standard",
    "sprinten": "hat gesprintet and ist gesprintet are both standard",
    "korrodieren": "hat korrodiert and ist korrodiert are both standard",
    "faulen": "hat gefault and ist gefault are both standard",
    "streunen": "hat gestreunt and ist gestreunt are both standard",
    "staken": "hat gestakt and ist gestakt are both standard",
    "bereitstehen": "-stehen verbs take haben in standard German (hat bereitgestanden), ist in the south",
    "näherstehen": "-stehen verbs take haben in standard German (hat nähergestanden), ist in the south",
    "einstehen": "'für etwas einstehen' takes haben or sein (hat/ist eingestanden)",
}
# Closed classes for the clause reader (German grammar, not teaching content).
AUX_PREPOSITIONS = {"an", "auf", "aus", "bei", "bis", "durch", "für", "gegen", "hinter", "in", "mit", "nach",
                    "neben", "ohne", "seit", "über", "um", "unter", "von", "vor", "während", "wegen", "zu",
                    "zwischen", "ab", "gegenüber", "außer", "trotz", "statt", "entlang"}
# a preposition fused with its article: the phrase has its determiner already ("am Morgen den Hafen": §24.5)
AUX_CONTRACTED = {"am", "ans", "aufs", "beim", "im", "ins", "vom", "zum", "zur", "durchs", "fürs", "ums", "übers",
                  "unters", "vors", "hinters"}
# accusative-only (or reflexive, or ambiguous accusative/dative) forms: no verdict wherever they stand outside a
# prepositional phrase
AUX_OBJECT_ONLY = {"mich", "dich", "ihn", "sich", "uns", "euch", "einander", "den", "einen", "keinen", "meinen",
                   "deinen", "seinen", "ihren", "unseren", "euren", "diesen", "jeden", "jenen", "welchen", "manchen"}
# subject pronouns; sie and es may also be objects, so each counts as one phrase
AUX_PRONOUNS = {"ich", "du", "er", "sie", "es", "wir", "ihr", "man"}
# dative-only pronouns: a dative is fine with sein ("Die Tasse ist mir entglitten")
AUX_DATIVE_PRONOUNS = {"mir", "dir", "ihm", "ihnen", "niemandem", "jemandem"}
# determiners that may start a nominative or accusative phrase (counted: the subject, or a possible object)
AUX_NP_DET = {"der", "die", "das", "ein", "eine", "kein", "keine", "mein", "meine", "dein", "deine", "sein", "seine",
              "ihre", "unser", "unsere", "euer", "eure", "diese", "dieses", "dieser", "jede", "jedes", "jeder",
              "jene", "jenes", "jener", "manche", "manches", "mancher", "welche", "welches", "welcher", "alle"}
# dative- or genitive-only determiners: their phrase is not counted ("Ich bin einem alten Freund begegnet")
AUX_OBLIQUE_DET = {"dem", "des", "einem", "einer", "eines", "keinem", "keiner", "keines", "meinem", "meiner",
                   "meines", "deinem", "deiner", "deines", "seinem", "seiner", "seines", "ihrem", "ihrer", "ihres",
                   "unserem", "unserer", "unseres", "eurem", "eurer", "eures", "diesem", "jedem", "jenem", "manchem",
                   "welchem", "allen", "aller"}
# question adverbs (wo also has a pronoun reading in the pack: the regional relative "wo", never an object)
AUX_WH = {"wo", "wie", "wann", "warum", "wieso", "weshalb", "weswegen", "wohin", "woher"}
# personal pronouns that close a prepositional phrase ("für mich", "mit ihm")
AUX_PERSONAL = AUX_PRONOUNS | AUX_DATIVE_PRONOUNS | {"mich", "dich", "ihn", "sich", "uns", "euch", "einander"}
# a free word is an adverbial only when the pack gives it no reading that could head or start an object
AUX_ADVERB_POS = {"adv", "particle"}
AUX_NOT_ADVERB_POS = {"pron", "det", "article", "num", "verb", "noun", "name", "prep", "postp"}


def _adverbial(con: sqlite3.Connection, w: str) -> bool:
    """Whether the lower-case word `w` is, as spelled, an adverb or particle (gestern, schon, miteinander) or an
    uninflected adjective used as one (gut, früh), and has no current entry of a part of speech that could
    start or be an object (viele has no entry at all, etwas is also a pronoun, kommen a verb)."""
    if w in AUX_WH:
        return True
    pos = {r["pos"] for r in con.execute("SELECT pos FROM entry WHERE word=? AND rank=0", (w,))}
    return bool(pos & (AUX_ADVERB_POS | {"adj"})) and not pos & AUX_NOT_ADVERB_POS


def clause_safe(con: sqlite3.Connection, seg: str, skip: set[str]) -> bool:
    """Whether every word of `seg` (the clauses holding the haben form and the participles) is read as one of:
    a skipped word (the haben form, the participles); exactly one phrase that may be the subject (a subject
    pronoun, a noun phrase starting with a nominative-or-accusative determiner, or a bare capitalised noun or
    name); a dative phrase or pronoun; a prepositional phrase that ends at its noun, pronoun or adverb; an adverb
    (_adverbial). Anything else (an accusative form, a second phrase, a quantifier, an infinitive, a word the pack
    does not know) returns False: no verdict. A capital on the first word is read lower-case when the lower-case
    word is a closed-class word or an adverb (Gestern, Mir), as v1 did, whether or not a sentence starts there
    (after a colon it may not)."""
    toks = _WORD.findall(seg)
    phrases, k = 0, 0
    n = len(toks)
    closed = (AUX_PREPOSITIONS | AUX_CONTRACTED | AUX_PERSONAL | AUX_NP_DET | AUX_OBLIQUE_DET | AUX_WH)
    if toks and toks[0][:1].isupper() and (toks[0].lower() in closed or toks[0].lower() in skip
                                           or _adverbial(con, toks[0].lower())):
        toks[0] = toks[0].lower()      # Mir, Bei, Gestern; also after a colon ("Check my German: Wann hast du")

    def noun_phrase(j: int) -> int | None:
        """Index after a phrase from toks[j] (a determiner, or none): lower-case modifiers, then one capital."""
        while j < n and toks[j][:1].islower():
            w = toks[j].lower()
            if (w in AUX_PREPOSITIONS or w in AUX_CONTRACTED or w in AUX_OBJECT_ONLY or w in HABEN_TO_SEIN
                    or w in AUX_NP_DET or w in AUX_OBLIQUE_DET or w in AUX_PRONOUNS or w in skip):
                return None
            j += 1
        return j + 1 if j < n and toks[j][:1].isupper() else None

    while k < n:
        t = toks[k]
        w = t.lower()
        if w in skip:
            k += 1
            continue
        if t[:1].isupper() and w not in closed:
            phrases += 1                                      # a bare noun or name (Peter, Misserfolg)
            k += 1
            continue
        if w in AUX_OBJECT_ONLY:
            return False
        if w in AUX_PRONOUNS:
            phrases += 1
            k += 1
            continue
        if w in AUX_DATIVE_PRONOUNS:
            k += 1
            continue
        if w in AUX_NP_DET or w in AUX_OBLIQUE_DET:
            end = noun_phrase(k + 1)
            if end is None and w in AUX_NP_DET:
                phrases += 1                                  # standing alone: a pronoun (Das hat dir misslungen)
                k += 1
                continue
            if end is None:
                return False
            phrases += w in AUX_NP_DET
            k = end
            continue
        if w in AUX_PREPOSITIONS or w in AUX_CONTRACTED:
            j = k + 1
            if j < n and w in AUX_PREPOSITIONS and toks[j].lower() in AUX_PERSONAL:
                k = j + 1                                     # mit ihm, für mich
                continue
            if j < n and w in AUX_PREPOSITIONS and toks[j][:1].islower() and _adverbial(con, toks[j]):
                k = j + 1                                     # bis heute, seit gestern
                continue
            if j < n and w in AUX_PREPOSITIONS and toks[j].lower() in AUX_NP_DET | AUX_OBLIQUE_DET | AUX_OBJECT_ONLY:
                j += 1                                        # its determiner (any case: in den Park)
            end = noun_phrase(j)
            # nouns coordinated inside the phrase: für Forschung und Entwicklung, mit dem Hund und der Katze
            while end is not None and end + 1 < n and toks[end].lower() in ("und", "oder"):
                j = end + 1
                if toks[j].lower() in AUX_NP_DET | AUX_OBLIQUE_DET:
                    j += 1
                end = noun_phrase(j)
            if end is None:
                return False
            k = end
            continue
        if t[:1].islower() and _adverbial(con, w):
            k += 1
            continue
        end = noun_phrase(k)
        if end is not None:
            phrases += 1                                      # modifiers and a noun: letztes Jahr, viele Kunden
            k = end
            continue
        return False
    return phrases == 1


def perfekt_aux(con: sqlite3.Connection, lemma: str, participle: str) -> str | None:
    """'haben' or 'sein' when every current entry of `lemma` with this participle names that one auxiliary;
    None when the pack says 'haben or sein', has no auxiliary, or its entries disagree (wachsen/gewachst)."""
    auxes = {grammar_key(r["grammar"], "Perfekt auxiliary") for r in con.execute(
        "SELECT grammar FROM entry WHERE word=? AND pos='verb' AND rank=0", (lemma,))
        if grammar_key(r["grammar"], "past participle") == participle}
    return auxes.pop() if len(auxes) == 1 and auxes <= {"haben", "sein"} else None


def sein_only(con: sqlite3.Connection, lemma: str, participle: str) -> bool:
    """The source says sein only and the lemma is not a declared sense exception. (Sense tags are NOT used: a
    'transitive' sense is no evidence of haben, e.g. sterben 'einen Tod sterben' still takes sein; the sentences
    where an object makes haben possible are refused by clause_safe instead.)"""
    return lemma not in AUX_SENSE_EXCEPTIONS and perfekt_aux(con, lemma, participle) == "sein"


def participle_lemmas(con: sqlite3.Connection, t: str, last: bool, after_zu: bool = False) -> list[str]:
    """The verbs `t` is the past participle of: an entry that is only a participle (gegangen); a participle that
    is also a finite form (verreist) or spelled like a verb headword (entkommen, entflohen) when it ends its
    clause and does not follow zu (zu entkommen is an infinitive); a separable participle known only from a
    verb's form table (heimgefahren). [] otherwise."""
    a = _analyse(con, t, {"verb"})
    if a and (a[0] == "participle" or (a[0] == "ambiguous" and last)):
        return a[1]
    if a and a[0] == "verb" and last and not after_zu:
        # spelled like a verb headword: entkommen (its own participle), entflohen (form of entfliehen)
        own = [t] if any(grammar_key(r["grammar"], "past participle") == t for r in con.execute(
            "SELECT grammar FROM entry WHERE word=? AND pos='verb' AND rank=0", (t,))) else []
        b = _analyse(con, t, {"verb"}, headword_first=False)
        return list(dict.fromkeys(own + (b[1] if b and b[0] in ("participle", "ambiguous") else [])))
    if a and a[0] == "finite":
        return [r["word"] for r in con.execute(
            "SELECT DISTINCT e.word FROM form f JOIN entry e ON e.id=f.entry_id WHERE f.form=? AND e.rank=0 "
            "AND e.pos='verb' AND ' '||f.tags||' ' LIKE '% participle %' AND ' '||f.tags||' ' LIKE '% past %' "
            "ORDER BY e.id", (t,))]
    return []


def aux_errors(con: sqlite3.Connection, text: str) -> list[tuple[str, str]]:
    """(verb, corrected segment) for each flagged segment: see _aux_errors."""
    return [(verb, fixed) for verb, fixed, _, _ in _aux_errors(con, text)]


def _aux_errors(con: sqlite3.Connection, text: str) -> list[tuple[str, str, str, str]]:
    """(verb, corrected segment, haben form written, sein form that replaces it) for each learner segment (verb: "rinnen or gerinnen" when the participle is of
    more than one sein-only verb, v3) that uses haben with a verb the pack says takes
    only sein ("Ich habe gestern geschlafen" is untouched; "Ich habe ... gegangen" -> "Ich bin ... gegangen").
    Conservative by design: the segment must hold exactly one haben form, no sein form, at least one participle,
    EVERY participle in it must be of a sein-only verb (sein_only), and every other word of its clauses must be
    read as safe (clause_safe, v2)."""
    out = []
    for seg, _ in _segments(text):
        toks = _WORD.findall(seg)
        habs = [t for t in toks if t.lower() in HABEN_TO_SEIN]
        if len(habs) != 1 or any(t.lower() in SEIN_FORMS for t in toks):
            continue
        clause_ends = {len(_WORD.findall(c)) for c in _clause_prefixes(seg)}
        verbs, ok = [], True
        for k, t in enumerate(toks):
            lemmas = (participle_lemmas(con, t, k + 1 in clause_ends, k > 0 and toks[k - 1].lower() == "zu")
                      if t[:1].islower() else [])
            if not lemmas:
                continue
            if not all(sein_only(con, lemma, t) for lemma in lemmas):
                ok = False
                break
            verbs.append(" or ".join(lemmas))
        # the object test reads only the comma clauses that hold the haben form or a participle
        # ("Wie ihr wisst, habe ich in Dortmund aufgewachsen": ihr is in another clause)
        parts = {t.lower() for t in toks if t[:1].islower() and participle_lemmas(con, t, True)}
        clauses = seg.split(",")
        keep = [i for i, c in enumerate(clauses) if {w.lower() for w in _WORD.findall(c)}
                & ({h.lower() for h in habs} | parts)]
        core = ", ".join(clauses[i] for i in keep)
        if not ok or not verbs or not clause_safe(con, core, {h.lower() for h in habs} | parts):
            continue
        h = habs[0]
        sein = HABEN_TO_SEIN[h.lower()]
        sein = sein[:1].upper() + sein[1:] if h[:1].isupper() else sein
        fixed = re.sub(rf"\b{h}\b", sein, seg.strip(), count=1)
        out.append((verbs[0], fixed, h, sein))
    return out


def _clause_prefixes(seg: str) -> list[str]:
    """The segment cut after each comma and at its end: a word ends its clause when its index + 1 is the word
    count of one of these prefixes."""
    cuts = [m.start() for m in re.finditer(",", seg)] + [len(seg)]
    return [seg[:c] for c in cuts]


def active_checks(con: sqlite3.Connection) -> list[str]:
    """The checks the pack enables; raises when one is withdrawn (a pack name always means one set of code)."""
    checks = config(con).get("checks", [])
    for c in checks:
        if c in CHECKS_WITHDRAWN:
            raise ValueError(f"pack enables withdrawn check {c!r}: {CHECKS_WITHDRAWN[c]}")
    return checks


def check_lines(con: sqlite3.Connection, text: str) -> list[str]:
    """The verdict lines of the pack's enabled checks for `text` (empty when none applies)."""
    checks = active_checks(con)
    if CHECK_LINES not in checks:
        return []
    lines = [f"Checked by iBeto: the sentence has an error. {verb} takes sein in the Perfekt, not haben. "
             f"Correct sentence: {fixed.rstrip('.!?')}." for verb, fixed in aux_errors(con, text)]
    return lines + [CHECK_TAIL] if lines else []


VERDICT_FOOTER = ("(Checked by iBeto's language pack, not by the AI model. It checks only haben or sein; "
                  "the rest of the sentence was not checked.)")


def verdict_reply(con: sqlite3.Connection, text: str) -> str:
    """Check v5 (§27.4): the whole reply to `text` when the pack's aux5 check flags it, written by code so the model
    cannot reword the verdict or add a reason; '' when the check is not enabled or nothing is flagged. It names only
    the auxiliary swap: v4 showed the corrected sentence as "Correct", which kept the learner's other errors (§27.3)."""
    checks = active_checks(con)
    if CHECK_REPLY not in checks:
        return ""
    lines = [f"Not quite: {verb} takes sein in the Perfekt, not haben. Write {sein} instead of {h}."
             for verb, _, h, sein in _aux_errors(con, text)]
    return "\n\n".join(lines + [VERDICT_FOOTER]) if lines else ""


def grounding(con: sqlite3.Connection, text: str, words: list[str] | None = None, unit: str | None = None) -> str:
    """System-prompt block with verified facts and grammar notes for `text` ('' if none).
    unit: the lesson the learner is in (§28): grammar notes come only from that chapter, and are looked for
    even when no word fact matched.
    words: bypass the word picker (oracle diagnostic: the question's known target words); the
    rest (lookup, budget, notes, rendering) is unchanged. Desktop-only; the phone never passes it."""
    cfg = config(con)
    words = pick_words(con, text) if words is None else words
    old = set(cfg["old_tags"])
    if cfg.get("retrieval", 1) >= 2:
        facts = _dedupe([f for w in words for f in current(lookup(con, w, follow=True), old)])
        facts = facts[:cfg["max_facts"]]
    else:
        facts = [f for w in words for f in current(lookup(con, w), old)]
    friends = false_friends(con, words)
    topics = topic_spans(con, text, words)
    notes = notes_for(con, text, unit, topics) if (facts or unit or topics or about_pack_language(con, text)) else []
    checks = check_lines(con, text)
    if not facts and not notes and not friends and not checks:
        return ""
    name = con.execute("SELECT value FROM meta WHERE key='name'").fetchone()["value"]
    parts = [GROUNDING_HEADER.format(name=name)]
    parts += friends
    if facts:
        parts.append(render(facts, articles(con), cfg["max_senses"], cfg.get("facts", 1)))
    for r in notes:
        parts.append(f"Grammar note ({r['title']} — {r['heading']}):\n{r['body']}")
    if checks:
        parts.append(" ".join(checks))
    return "\n\n".join(parts)


# --- course (2026-12-14, IMPLEMENTATION_REPORT.md §28): the pack's course units, for the Course screen, the
# vocabulary quiz and the lesson chat. The quiz is asked and checked by code against the course's own list.
LESSON_NOTE_K = 2
QUIZ_ARTICLES = ("der", "die", "das")
_QUIZ_SKIP = re.compile(r"/|\.\.\.|…")   # alternatives and gaps ("der/die Bekannte", "eine mündliche / ...")


def units(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute("SELECT u.id, u.ord, u.level, u.title, s.title AS course FROM unit u "
                       "JOIN source s ON s.id = u.source ORDER BY u.ord").fetchall()


def unit_vocab(con: sqlite3.Connection, unit: str) -> list[sqlite3.Row]:
    return con.execute("SELECT topic, target, gloss FROM unit_vocab WHERE unit_id = ? ORDER BY ord",
                       (unit,)).fetchall()


def unit_notes(con: sqlite3.Connection, unit: str) -> list[sqlite3.Row]:
    """The grammar notes the course links to the chapter, in the course's order, each once (packs built before
    2026-12-14 link dib-01's notes twice: the course has toc1.html and toc01.html)."""
    return con.execute("SELECT n.id, n.title, n.url FROM unit_note u JOIN note n ON n.id = u.note_id "
                       "WHERE u.unit_id = ? GROUP BY n.id ORDER BY MIN(u.rowid)", (unit,)).fetchall()


# Topic routing (2026-12-14, §28.2): a message that names a course grammar topic ("modal verbs", "Akkusativ",
# "the dative") gets that topic's notes, wherever the course teaches it, and the app names the chapter
# (course_pointer). Measured on the phone: without it, "How do modal verbs work?" got no note and Granite
# invented ("können is formed by adding -en to können"). Opt-in per pack ("topics": 1, migrate --topics 1).
# An alias is the head of a note title's English or German half; a single verb's page ("sehen : Sehen") has
# none (any sentence with the verb would match). TOPIC_SKIP: heads that are everyday words (§28.2 measured
# them on German learner sentences).
TOPIC_SKIP = {"fragen", "wissen", "verben", "plural", "articles"}   # "articles": "which article does X take?"
TOPIC_MIN = 4
POINTER = "From the course: {title} teaches this ({note})."
# §29: a topic is looked up only for a question or a request ("Perfekt, danke!" and "It is imperative that ..." were
# routed, Review 7 F4); "make/form ..." asks for the sections on forming (headings: Forming, participle, conjugation)
_TOPIC_ASK = re.compile(r"\?|^\W*(explain|tell|describe|teach|show|help|erklär|sag|zeig)", re.I)
_TOPIC_FORM = re.compile(r"\b(make|makes|form|forms|formed|build|conjugate|bilde|bildet|bilden)\b", re.I)
TOPIC_FORM_TERMS = {"form", "participle", "conjugate"}
TOPIC_MIN_CHARS = 100
TOPIC_NOTE_CHARS = 1800
# "Why?" right after a haben/sein verdict (check aux5): the app grounds it on the course's auxiliary rule with this
# question (Review 7 F1: the follow-up had no note, and Granite said "sehen, hören, wissen take sein")
VERDICT_WHY = "Why does the Perfekt use this auxiliary?"


def topic_aliases(con: sqlite3.Connection) -> dict[str, list[str]]:
    """alias (casefolded) -> note ids, for the notes the course links to a chapter. A German half's alias starts
    with "^" (topic_notes then wants a capital letter: "das Perfekt", not "perfekt", the adjective)."""
    out: dict[str, list[str]] = {}
    for r in con.execute("SELECT DISTINCT n.id, n.title FROM note n JOIN unit_note u ON u.note_id = n.id "
                         "ORDER BY n.id"):
        en, _, de = r["title"].partition(" : ")
        if en.strip().casefold() == de.strip().casefold():
            continue
        for half, mark in ((en, ""), (de, "^")):
            head = re.sub(r"^(der|die|das)\s+", "", re.split(r" - |[,:(]", half)[0].strip(), flags=re.I).casefold()
            for a in sorted({head, head.removesuffix(" case")} - TOPIC_SKIP):
                if len(a) >= TOPIC_MIN and r["id"] not in out.get(mark + a, []):
                    out.setdefault(mark + a, []).append(r["id"])
    return out


def topic_spans(con: sqlite3.Connection, text: str, words: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """(the words as written, note ids) for each course topic `text` names, in text order (longest alias wins where
    two overlap: "modal verbs" over "verbs"); a topic's notes in the order of the chapter that first teaches them.
    [] when the pack has no topic routing; when the message is not a question or a request (§29: "Perfekt, danke!",
    "It is imperative that I pass"); and when it also names another word (pick_words, or `words`): "Does X take
    haben or sein in the Perfekt?" is answered by X's facts, and §21 measured that notes beside them can hurt."""
    if not config(con).get("topics") or not _TOPIC_ASK.search(text):
        return []
    t = _QUOTED_LONG.sub(" ", unicodedata.normalize("NFC", text))   # a quoted word is asked about as a word
    spans = []
    for a, ids in topic_aliases(con).items():
        word = a.lstrip("^")
        pat = re.escape(word[:-1]) + "s?" if word.endswith("s") else re.escape(word)
        spans += [(m.start(), m.end(), ids) for m in re.finditer(rf"(?<!\w){pat}(?!\w)", t, re.I)
                  if not a.startswith("^") or m.group()[0].isupper()]
    kept = [s for s in spans if not any(o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)]
    named = " ".join(t[s[0]:s[1]] for s in kept).casefold()
    words = pick_words(con, text) if words is None else words
    if not kept or any(w.casefold() not in named for w in words):
        return []
    first = {r["note_id"]: r["o"] for r in con.execute(
        "SELECT u.note_id, MIN(x.ord) AS o FROM unit_note u JOIN unit x ON x.id = u.unit_id GROUP BY u.note_id")}
    out: dict[str, list[str]] = {}
    for s in sorted(kept, key=lambda s: s[0]):
        out.setdefault(t[s[0]:s[1]], []).extend(i for i in s[2] if i not in out.get(t[s[0]:s[1]], []))
    return [(w, sorted(ids, key=lambda i: first[i])) for w, ids in out.items()]


def topic_notes(con: sqlite3.Connection, text: str, words: list[str] | None = None) -> list[str]:
    """Note ids of the course topics `text` names (topic_spans), in the order of the chapter that first teaches them."""
    ids = list(dict.fromkeys(i for _, s in topic_spans(con, text, words) for i in s))
    first = {r["note_id"]: r["o"] for r in con.execute(
        "SELECT u.note_id, MIN(x.ord) AS o FROM unit_note u JOIN unit x ON x.id = u.unit_id GROUP BY u.note_id")}
    return sorted(ids, key=lambda i: first[i])


def topic_sections(con: sqlite3.Connection, text: str, spans: list[tuple[str, list[str]]]) -> list[sqlite3.Row]:
    """The note sections a topic question gets (§29). bm25 over the topic's notes chose badly (Review 7 F1: "How do I
    make the Perfekt?" got the usage section, not formation or the auxiliary rule; 9/15 labelled questions served):
    - per named topic, the section whose heading names the rest of the question ("Konjunktiv II", "auxiliary";
      "make/form" asks for the forming sections), else the opening section of the topic's first note;
    - one topic: then the sections after it in the same note; several: one section per topic, LESSON_NOTE_K topics;
    - sections under TOPIC_MIN_CHARS are skipped (fragments: "Ja, natürlich kann ich das.", "haben: •"); a section
      whose table the source lost keeps its text ("1. dürfen: •" closes the modal verbs' opening section);
      TOPIC_NOTE_CHARS in all, the first section always (the topic was named: its note is relevant)."""
    named = {w.casefold() for s, _ in spans for w in _WORD.findall(s)}
    stop = set(config(con)["stop"])
    terms = {w.casefold() for w in _WORD.findall(_QUOTED_LONG.sub(" ", text))} - stop - named
    if _TOPIC_FORM.search(text):
        terms |= TOPIC_FORM_TERMS
    keys = {w[:4] for w in terms if len(w) > 1}

    def score(r: sqlite3.Row) -> int:
        heads = [h.casefold() for h in _WORD.findall(r["heading"])]
        return sum(any(h.startswith(k) for h in heads) for k in keys)

    out: list[sqlite3.Row] = []
    for _, ids in spans[:LESSON_NOTE_K]:
        rows = [r for i in ids for r in con.execute(
            "SELECT c.note_id, c.ord, c.heading, c.body, n.title, n.url FROM note_chunk c JOIN note n ON n.id = c.note_id "
            "WHERE c.note_id = ? ORDER BY c.ord", (i,))]
        usable = [r for r in rows if len(r["body"]) >= TOPIC_MIN_CHARS] or rows[:1]
        best = max(usable, key=score)   # max keeps the first of equals: the course's order
        lead = best if score(best) else usable[0]
        if all((lead["note_id"], lead["ord"]) != (r["note_id"], r["ord"]) for r in out):
            out.append(lead)
    if len(spans) == 1:
        lead = out[0]
        out += [r for r in con.execute(
            "SELECT c.note_id, c.ord, c.heading, c.body, n.title, n.url FROM note_chunk c JOIN note n ON n.id = c.note_id "
            "WHERE c.note_id = ? AND c.ord > ? ORDER BY c.ord", (lead["note_id"], lead["ord"]))
                if len(r["body"]) >= TOPIC_MIN_CHARS][:LESSON_NOTE_K - 1]
    kept, used = [], 0
    for r in out:
        if kept and used + len(r["body"]) > TOPIC_NOTE_CHARS:
            continue
        kept.append(r)
        used += len(r["body"])
    return kept


def course_pointer(con: sqlite3.Connection, text: str, unit: str | None = None, words: list[str] | None = None) -> str:
    """The app's line under the reply: the chapter that teaches the topic `text` names, when the learner is not
    in a chapter that teaches it ('' otherwise)."""
    ids = topic_notes(con, text, words)
    if not ids or (unit and {r["id"] for r in unit_notes(con, unit)} & set(ids)):
        return ""
    r = con.execute("SELECT x.title, n.title AS note FROM unit_note u JOIN unit x ON x.id = u.unit_id "
                    "JOIN note n ON n.id = u.note_id WHERE u.note_id = ? ORDER BY x.ord LIMIT 1", (ids[0],)).fetchone()
    return POINTER.format(title=r["title"], note=r["note"].partition(" : ")[2] or r["note"])


def lesson_context(con: sqlite3.Connection, unit: str) -> str:
    """The chapter line for the lesson prompt: title, level, course, grammar topics."""
    u = next(r for r in units(con) if r["id"] == unit)
    topics = "; ".join(r["title"] for r in unit_notes(con, unit))
    return (f"{u['title']} (level {u['level']}) from the course {u['course']}."
            + (f" Grammar in this chapter: {topics}." if topics else ""))


def quiz_items(con: sqlite3.Connection, unit: str) -> list[tuple[str, list[str]]]:
    """(gloss, targets) for the chapter, in course order: every target the course gives for the same gloss
    (compared without punctuation and case) is right. Bracket text is part of the gloss: it often changes the meaning
    ("(formal)", "(female)", "(for an exam)"), so those items are asked apart. Left out: items with alternatives or
    gaps (the checker cannot read them) and glosses that are only bracket text ("(Vorlesungsverzeichnisse)")."""
    by: dict[str, tuple[str, list[str]]] = {}
    for r in unit_vocab(con, unit):
        if not _QUIZ_SKIP.search(r["target"]) and _quiz_norm(r["gloss"]):
            by.setdefault(quiz_key(r["gloss"]), (r["gloss"], []))[1].append(r["target"])
    return list(by.values())


def quiz_key(gloss: str) -> str:
    """Two glosses ask the same quiz question iff their keys are equal: punctuation, brackets and case aside."""
    s = unicodedata.normalize("NFC", gloss).replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"[()\[\].!?,;:\"\u201c\u201d\u201e\u00ab\u00bb]", " ", s)
    return " ".join(s.split()).casefold()


def _quiz_norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"\([^)]*\)", " ", s)                      # the plural: "die Socke (Socken)"
    s = re.sub(r"[.!?,;:\"\u201c\u201d\u201e\u00ab\u00bb]", " ", s)
    return " ".join(s.split())


def quiz_check(targets: list[str], answer: str) -> str:
    """'right', 'case' (only capital letters differ), 'article' (right word, no article) or 'wrong'."""
    a, ts = _quiz_norm(answer), [_quiz_norm(t) for t in targets]
    if a in ts:
        return "right"
    if a.casefold() in {t.casefold() for t in ts}:
        return "case"
    if any(t.split(" ", 1)[0] in QUIZ_ARTICLES and a.casefold() == t.split(" ", 1)[1].casefold()
           for t in ts if " " in t):
        return "article"
    return "wrong"
