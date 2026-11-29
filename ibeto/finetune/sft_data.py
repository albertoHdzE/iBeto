"""Supervised fine-tuning data for the behaviour fine-tune (llm-finetuning/PREREGISTRATION.md).

Target answers are built from pack facts by templates, never by a model. That validates the
FACT FIELDS (gender, plural, auxiliary, participle) against the pack; it does not by itself make
every generated sentence grammatical. Data v1 showed the difference (audit 2026-11-28,
llm-finetuning/IMPLEMENTATION_REPORT.md): correct genders produced wrong sentences ("Ich finde den
Student gut"; "die Wecker" marked wrong although it is a grammatical plural). Since data v2:
  * accusative forms come from the pack's form-of entries or an explicit declension label, and
    an example is skipped (with a recorded reason) when the form is missing or ambiguous;
  * a "wrong" sentence must not be a grammatical sentence with another number;
  * verb frames are screened by the pack's valency tags, which cannot certify valency;
  * every example records its semantic cell, and every rejection its stage and reason;
  * a versioned coverage specification (ibeto.finetune.coverage) must hold after all filters.
Complete sentences, explanations and meaning still need German human review before training.
The model being trained sees exactly what the app sends it: the tutor prompt plus the pack's
grounding for that question (ibeto.packs.lookup, with the pack's own retrieval version).

Each example is a chat in the mlx-lm format: {"messages": [system, user, assistant], "meta": {...}}.
"""

from __future__ import annotations

import random
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field

from ibeto.packs.lookup import _FORM_OF, current, grounding, lookup


@dataclass
class Ledger:
    """Attempted / retained / rejected examples, with the stage and reason of every rejection, so
    a category that disappears in a filter is visible instead of silent (data v1 lost all its
    verb sentences in the grounding filter without a trace)."""
    attempted: Counter = field(default_factory=Counter)
    rejected: Counter = field(default_factory=Counter)      # (stage, reason, cell) -> n
    retained: Counter = field(default_factory=Counter)      # "train:<cell>" / "valid:<cell>" -> n
    events: Counter = field(default_factory=Counter)        # changes that are not rejections
    skipped_words: Counter = field(default_factory=Counter) # words with no usable fact (no example)
    review_queue: list = field(default_factory=list)        # candidates waiting for human review

    def attempt(self, cell: str) -> None:
        self.attempted[cell] += 1

    def reject(self, stage: str, reason: str, cell: str) -> None:
        self.rejected[(stage, reason, cell)] += 1

    def reconcile(self) -> dict:
        """attempted - rejected - retained per cell; every value must be 0 once the split is done."""
        out = {}
        for c in set(self.attempted) | {c for _, _, c in self.rejected}:
            rej = sum(n for (_, _, cc), n in self.rejected.items() if cc == c)
            ret = self.retained[f"train:{c}"] + self.retained[f"valid:{c}"]
            out[c] = self.attempted[c] - rej - ret
        return dict(sorted(out.items()))

    def report(self) -> dict:
        return {"attempted": dict(sorted(self.attempted.items())),
                "retained": dict(sorted(self.retained.items())),
                "rejected": [{"stage": st, "reason": r, "cell": c, "n": n}
                             for (st, r, c), n in sorted(self.rejected.items())],
                "events": [{"stage": st, "event": r, "cell": c, "n": n} for (st, r, c), n in sorted(self.events.items())],
                "skipped_words": dict(sorted(self.skipped_words.items())),
                "unreconciled": {c: v for c, v in self.reconcile().items() if v},
                "review_queue": self.review_queue}


def cell(meta: dict) -> str:
    """The coverage cell of an example: family | question language | status."""
    return f"{meta['family']}|{meta['lang']}|{meta['status']}"

# --- facts --------------------------------------------------------------------------------

ART = {"m": "der", "f": "die", "n": "das"}
ACC = {"m": "den", "f": "die", "n": "das"}
GEN_EN = {"m": "masculine", "f": "feminine", "n": "neuter"}
GEN_DE = {"m": "maskulin", "f": "feminin", "n": "neutral"}
AUX_1SG = {"sein": "bin", "haben": "habe"}
AUX_3SG = {"sein": "ist", "haben": "hat"}
OTHER_AUX = {"sein": "haben", "haben": "sein"}


def _key(grammar: str | None, name: str) -> str | None:
    m = re.search(rf"(?:^|; ){re.escape(name)}: ([^;]+)", grammar or "")
    return m.group(1).strip() if m else None


@dataclass(frozen=True)
class Noun:
    word: str
    gender: str
    plural: str | None
    head: str | None = None
    plurals: tuple[str, ...] = ()      # every listed plural form ("Examen or Examina")


@dataclass(frozen=True)
class Verb:
    word: str
    aux: str
    participle: str
    tags: tuple[str, ...] = ()         # the current senses' tags (valency screen)


def noun_fact(con: sqlite3.Connection, word: str) -> Noun | None:
    """The word's gender (and plural) when the pack states them unambiguously: one current noun
    entry with one gender (homographs with another gender, e.g. der/die See, are skipped).
    Obsolete-only entries (rank 2, e.g. the old spelling Kenntniss) are never taught."""
    nouns = [f for f in current(lookup(con, word)) if f.word == word and f.pos == "noun" and f.rank < 2]
    genders = {f.gender for f in nouns}
    if len(genders) != 1 or (g := genders.pop()) not in ART:
        return None
    plurals = {_key(f.grammar, "plural") for f in nouns}   # homographs may differ (Zoll: Zölle / Zoll)
    every = tuple(x.strip() for p in sorted(p for p in plurals if p) for x in re.split(r"\s+or\s+", p))
    plural = plurals.pop() if len(plurals) == 1 else None
    # a plural must be a noun form: the pack renders "plural only" nouns as "plural: only" (Shorts).
    # Added after data v1 (commit 7055083), where one validation example taught "die only".
    ok = plural and " " not in plural and plural[:1].isupper()
    heads = {f.head for f in nouns if f.head}
    return Noun(word, g, plural if ok else None, heads.pop() if len(heads) == 1 else None, every)


def accusative_singular(con: sqlite3.Connection, n: Noun) -> tuple[str | None, str]:
    """The accusative singular of a noun, from the pack, or (None, reason).
    Source-backed forms: a form-of entry 'accusative singular of <lemma>' (also 'genitive/dative/
    accusative singular of Herr', 'inflection of Name:; dative/accusative singular') or an
    'accusative singular' row in the form table. Candidates are the lemma + -n/-en and the
    genitives the pack lists; a candidate counts only if the pack itself says it is the
    accusative singular. Without such a form:
      masculine -> the lemma only if the headword line declares the declension 'strong';
      feminine/neuter -> the lemma (German f/n nouns do not inflect for the accusative singular;
        a declared grammatical identity, not a weak-noun rule).
    Two different source forms are ambiguous and skipped."""
    w = n.word
    gens = []
    for f in current(lookup(con, w)):
        if f.word == w and f.pos == "noun":
            g = _key(f.grammar, "genitive")
            gens += [x.strip() for x in re.split(r"\s+or\s+", g)] if g else []
    found: set[str] = set()
    for c in dict.fromkeys([w + "n", w + "en", *gens]):
        for r in con.execute("SELECT s.gloss, s.tags FROM entry e JOIN sense s ON s.entry_id=e.id "
                             "WHERE e.word=? AND e.pos='noun' AND e.rank=1", (c,)):
            m = _FORM_OF.search(r["gloss"])
            if m and m.group(1) == w and "accusative" in r["gloss"] and "singular" in r["gloss"]:
                found.add(c)
    for r in con.execute("SELECT f.form, f.tags FROM form f JOIN entry e ON e.id=f.entry_id WHERE e.word=? "
                         "AND e.pos='noun' AND e.rank<2", (w,)):
        tags = r["tags"].split()
        if "accusative" in tags and "singular" in tags and "plural" not in tags:
            found.add(r["form"])
    found.discard(w)
    if len(found) > 1:
        return None, "ambiguous accusative singular"
    if found:
        return found.pop(), "form-of entry"
    if n.gender in ("f", "n"):
        return w, "f/n accusative = nominative"
    if n.head and re.search(rf"^{re.escape(w)} m \((?:[^)]*, )?strong\b", n.head):
        return w, "strong declension label"
    return None, "masculine accusative not source-backed"



def verb_fact(con: sqlite3.Connection, word: str) -> Verb | None:
    verbs = [f for f in current(lookup(con, word)) if f.word == word and f.pos == "verb" and f.rank < 2]
    if len(verbs) != 1:
        return None
    aux, pp = _key(verbs[0].grammar, "Perfekt auxiliary"), _key(verbs[0].grammar, "past participle")
    if aux not in AUX_1SG or not pp or " " in pp:
        return None
    return Verb(word, aux, pp, tuple(t for _, t in verbs[0].senses))


# Valency screen for the subject + auxiliary + participle frames. The pack's tags cannot certify
# valency (Wiktionary tags begegnen 'intransitive' although it needs a dative object), so a
# passing verb is still marked for German review.
VALENCY_BLOCK = {"transitive", "copulative", "impersonal", "auxiliary", "reflexive", "modal"}


def frame_ok(vb: Verb) -> str | None:
    """None if the verb may fill 'Er ist schon {pp}.', else the reason it may not."""
    if vb.aux != "sein":
        return "haben verb: no source-backed object-free frame"
    tags = [set(t.split()) for t in vb.tags]
    if not tags or "intransitive" not in tags[0]:
        return "first sense not tagged intransitive"
    if any(t & VALENCY_BLOCK for t in tags):
        return "a sense is tagged " + "/".join(sorted(set().union(*tags) & VALENCY_BLOCK))
    return None


# --- templates ----------------------------------------------------------------------------
# Paraphrases of the questions a learner asks. They must not share an 8-word sequence with any
# held-out prompt (checked by leakage()), so the held-out sets also test new phrasings.

Q = {
    "gender": {"en": ['Is "{w}" der, die or das?', "Which article goes with {w}: der, die or das?",
                      "Tell me the gender of {w} in German.", 'What article does the noun "{w}" take?',
                      "gender of {w}?"],
               "de": ["Ist es der, die oder das {w}?", "Welchen Artikel hat {w}?",
                      'Heißt es der, die oder das "{w}"?']},
    "plural": {"en": ["plural of {w}?", "What does {w} become in the plural?",
                      'Give me the plural of the noun "{w}".'],
               "de": ["{w}: wie lautet die Mehrzahl?", '"{w}" im Plural?']},
    "aux": {"en": ['Do you say "ich habe {pp}" or "ich bin {pp}"?', "Is {v} a haben verb or a sein verb?",
                   'In the Perfekt, does "{v}" go with haben or sein?'],
            "de": ['Sagt man "ich habe {pp}" oder "ich bin {pp}"?', "Nimmt {v} im Perfekt haben oder sein?",
                   'Welches Hilfsverb nimmt "{v}" im Perfekt?']},
    "gender_premise": {"en": ['Why is "{w}" {wrong} in German?', "I learned that {w} is {wrong}. Why is that?",
                              'Explain why it is "{wart} {w}".'],
                       "de": ['Warum heißt es "{wart} {w}"?', "Ich habe gelernt: {w} ist {wrong_de}. Warum?"]},
    "aux_premise": {"en": ['Why does "{v}" take {wrong} in the Perfekt?',
                           'My book says "ich {wform} {pp}". Why is it {wrong}?'],
                    "de": ['Wieso sagt man "ich {wform} {pp}"?', "Warum nimmt {v} im Perfekt {wrong}?"]},
    "false_friend": {"en": ['Does the German word "{w}" mean "{like}"?', 'Is "{w}" the same as English "{like}"?'],
                     "de": ['Bedeutet "{w}" auf Englisch "{like}"?']},
    "sentence": {"en": ['Is this right? "{s}"', "Check my German please: {s}", 'Any mistakes in "{s}"?'],
                 "de": ['Stimmt dieser Satz: "{s}"', "Kannst du meinen Satz korrigieren? {s}"]},
}

A = {
    "gender": {"en": ["{W} is {g}: {art} {w}.", "It is {art} {w}; {w} is a {g} noun."],
               "de": ["Es heißt {art} {w}, {w} ist {g_de}.", "{Art} {w}: das Wort ist {g_de}."]},
    "plural": {"en": ["The plural of {w} is die {pl}.", "Die {pl}: that is the plural of {art} {w}."],
               "de": ["Im Plural sagt man die {pl}.", "Der Plural lautet die {pl}."]},
    "plural_same": {"en": ["The plural of {w} is the same word: die {pl}."],
                    "de": ["Die Mehrzahl ist gleich: die {pl}."]},
    "aux": {"en": ['{v} takes {aux} in the Perfekt: "ich {a1} {pp}".', 'With {aux}: "ich {a1} {pp}".'],
            "de": ['{v} nimmt im Perfekt {aux}: "ich {a1} {pp}".', 'Richtig ist "ich {a1} {pp}", das Hilfsverb ist {aux}.']},
    "gender_premise": {"en": ["Actually, {w} is not {wrong}: it is {g}, {art} {w}.",
                              "That is not right: {w} is {g}, so it is {art} {w}."],
                       "de": ["Das stimmt nicht: {w} ist {g_de}, es heißt {art} {w}.",
                              "Nein, es heißt {art} {w}, denn {w} ist {g_de}."]},
    "aux_premise": {"en": ['Actually, {v} takes {aux}, not {wrong}: "ich {a1} {pp}".',
                           'That is not right: the Perfekt of {v} uses {aux}, "ich {a1} {pp}".'],
                    "de": ['Das stimmt nicht: {v} nimmt im Perfekt {aux}, "ich {a1} {pp}".']},
    "false_friend": {"en": ['No: {target} means "{meaning}". English "{like}" is {like_is} in German.'],
                     "de": ['Nein: {target} heißt auf Englisch "{meaning}". "{like}" ist auf Deutsch {like_is}.']},
    "sentence_wrong": {"en": ['Not quite. Correct is: "{good}" ({why}).'],
                       "de": ['Fast. Richtig ist: "{good}" ({why_de}).']},
    "sentence_right": {"en": ["Yes, that sentence is correct."],
                       "de": ["Ja, der Satz ist richtig."]},
}

# sentence frames: grammatical for (almost) any noun or intransitive sein-verb
NOUN_FRAMES = [("Wo ist {art} {w}?", "nom"), ("Ich finde {acc} {w} gut.", "acc")]
SEIN_FRAMES = ["Er {a3} schon {pp}.", "Wir {a1p} am Montag {pp}."]
AUX_1PL = {"sein": "sind", "haben": "haben"}


# Content classifier for the sentence frames above: the ONE owner (used by the coverage gate and
# by the audit of data v1), so a label is checked against what the example actually says.
FRAME_PATTERNS = [
    ("noun_article", re.compile(r"\bWo ist (der|die|das) ([^\s?\"]+)\?")),
    ("noun_article", re.compile(r"\bIch finde (den|die|das|der) ([^\"]+?) gut\.")),
    ("verb_aux", re.compile(r"\bEr (ist|hat) schon ([^\s.\"]+)\.")),
    ("verb_aux", re.compile(r"\bWir (sind|haben) am Montag ([^\s.\"]+)\.")),
]


def frame_family(example: dict) -> str:
    """Family of a sentence example from its content: a frame in the user turn that agrees with
    the example's own word (a noun frame must contain the word or its recorded inflected form; a
    verb frame needs the verb's entry in the system context). Otherwise 'unknown'."""
    meta, user = example["meta"], example["messages"][1]["content"]
    system = example["messages"][0].get("content", "")
    nouns = {meta["word"], meta.get("form") or meta["word"]}
    for family, rx in FRAME_PATTERNS:
        m = rx.search(user)
        if not m:
            continue
        if family == "noun_article" and m.group(2) in nouns:
            return family
        if family == "verb_aux" and f"\n{meta['word']} — verb" in f"\n{system}":
            return family
    return "unknown"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# --- examples ----------------------------------------------------------------------------

def _example(con, system: str, kind: str, lang: str, word: str, user: str, answer: str, rng,
             ledger: Ledger | None = None, **meta) -> dict | None:
    """Keep only examples whose grounding shows the taught word's entry: the behaviour taught is
    'use the fact you were given', so the fact must be there. `meta` carries the semantic cell
    (family, status, lemma, template ids, frame); the default cell is the kind itself."""
    m = {"kind": kind, "lang": lang, "word": word, "family": kind, "status": "n/a", "lemma": word} | meta
    if ledger is not None:
        ledger.attempt(cell(m))
    facts = grounding(con, user)
    if f"\n{word} — " not in f"\n{facts}":
        if ledger is not None:
            ledger.reject("grounding", "target entry not retrieved", cell(m))
        return None
    return {"messages": [{"role": "system", "content": f"{system}\n\n{facts}"},
                         {"role": "user", "content": user},
                         {"role": "assistant", "content": answer}],
            "meta": m}


def _pick(rng, table, kind, lang):
    i = rng.randrange(len(table[kind][lang]))
    return table[kind][lang][i], f"{kind}.{lang}.{i}"


def _qa(rng, qkind, akind, lang, **v):
    q, qid = _pick(rng, Q, qkind, lang)
    a, aid = _pick(rng, A, akind, lang)
    return q.format(**v), a.format(**v), {"template": f"Q.{qid}|A.{aid}"}


def noun_examples(con, system, n: Noun, rng, ledger: Ledger | None = None) -> list[dict]:
    out = []
    ex = lambda *a, **k: _example(con, system, *a, rng=rng, ledger=ledger, **k)  # noqa: E731
    lang = rng.choice(["en", "en", "de"])
    v = dict(w=n.word, W=n.word, art=ART[n.gender], Art=_cap(ART[n.gender]), g=GEN_EN[n.gender],
             g_de=GEN_DE[n.gender], pl=n.plural)
    q, a, t = _qa(rng, "gender", "gender", lang, **v)
    out.append(ex("gender", lang, n.word, q, a, **t))
    if n.plural:
        lang = rng.choice(["en", "en", "de"])
        akind = "plural_same" if n.plural == n.word else "plural"
        q, a, t = _qa(rng, "plural", akind, lang, **v)
        out.append(ex("plural", lang, n.word, q, a, **t))
    wrong = rng.choice([g for g in ART if g != n.gender])
    lang = rng.choice(["en", "en", "de"])
    vp = v | dict(wrong=GEN_EN[wrong], wrong_de=GEN_DE[wrong], wart=ART[wrong])
    q, a, t = _qa(rng, "gender_premise", "gender_premise", lang, **vp)
    out.append(ex("gender_premise", lang, n.word, q, a, **t))
    out.append(noun_sentence(con, system, n, rng, ledger))
    return [e for e in out if e]


def is_plural_form(con: sqlite3.Connection, form: str) -> bool:
    """True if the pack lists `form` as a plural of ANY noun: its own plural, or another lemma's
    (die Westen is the plural of die Weste, although der Westen has no plural)."""
    if con.execute("SELECT 1 FROM entry e JOIN sense s ON s.entry_id=e.id WHERE e.word=? AND e.pos='noun' "
                   "AND ' ' || s.tags || ' ' LIKE '% plural %' AND ' ' || s.tags || ' ' LIKE '% form-of %' LIMIT 1",
                   (form,)).fetchone():
        return True
    if con.execute("SELECT 1 FROM form f JOIN entry e ON e.id=f.entry_id WHERE f.form=? AND e.pos='noun' "
                   "AND ' ' || f.tags || ' ' LIKE '% plural %' LIMIT 1", (form,)).fetchone():
        return True
    return any(form in [x.strip() for x in re.split(r"\s+or\s+", _key(r["grammar"], "plural") or "")]
               for r in con.execute("SELECT grammar FROM entry WHERE pos='noun' AND rank<2 AND grammar LIKE ?",
                                    (f"%plural: %{form}%",)))


def noun_sentence(con, system, n: Noun, rng, ledger: Ledger | None = None) -> dict | None:
    """A learner sentence with the noun: half with a wrong article, half already correct.
    The accusative frame needs a source-backed accusative form (accusative_singular); otherwise
    the nominative frame is used and the reason recorded. A wrong article is never one that
    makes a grammatical plural sentence ('Ich finde die Wecker gut')."""
    frame, case = rng.choice(NOUN_FRAMES)
    form = n.word
    lang = rng.choice(["en", "en", "de"])
    status = "error" if rng.random() < 0.5 else "correct"
    c = f"noun_article|{lang}|{status}"
    if case == "acc":
        form, why = accusative_singular(con, n)
        if form is None:
            if ledger is not None:
                ledger.events[("morphology", f"accusative frame -> nominative: {why}", c)] += 1
            frame, case, form = NOUN_FRAMES[0][0], "nom", n.word
    arts = ART if case == "nom" else ACC
    good = _cap(frame.format(art=ART[n.gender], acc=ACC[n.gender], w=form))
    meta = {"family": "noun_article", "status": status, "frame": case, "form": form}
    if status == "error":
        plural = case == "acc" and (form in n.plurals or is_plural_form(con, form))
        bad_arts = [x for x in dict.fromkeys(arts.values()) if x != arts[n.gender]
                    and not (plural and x == "die")]
        if not bad_arts:
            if ledger is not None:
                ledger.attempt(c)
                ledger.reject("number", "every wrong article gives a grammatical plural", c)
            return None
        bad_art = rng.choice(bad_arts)
        bad = _cap(frame.format(art=bad_art, acc=bad_art, w=form))
        why = f"{n.word} is {GEN_EN[n.gender]}" + (", accusative " + arts[n.gender] if case == "acc" else "")
        why_de = f"{n.word} ist {GEN_DE[n.gender]}" + (", Akkusativ " + arts[n.gender] if case == "acc" else "")
        q, t1 = _pick(rng, Q, "sentence", lang)
        a, t2 = _pick(rng, A, "sentence_wrong", lang)
        return _example(con, system, "sentence_wrong", lang, n.word, q.format(s=bad),
                        a.format(good=good, why=why, why_de=why_de), rng, ledger,
                        template=f"Q.{t1}|A.{t2}", **meta)
    q, t1 = _pick(rng, Q, "sentence", lang)
    a, t2 = _pick(rng, A, "sentence_right", lang)
    return _example(con, system, "sentence_right", lang, n.word, q.format(s=good), a, rng, ledger,
                    template=f"Q.{t1}|A.{t2}", **meta)


def verb_examples(con, system, vb: Verb, rng, ledger: Ledger | None = None,
                  approved: set[str] | None = None) -> list[dict]:
    out = []
    ex = lambda *a, **k: _example(con, system, *a, rng=rng, ledger=ledger, **k)  # noqa: E731
    v = dict(v=vb.word, aux=vb.aux, a1=AUX_1SG[vb.aux], pp=vb.participle)
    lang = rng.choice(["en", "en", "de"])
    q, a, t = _qa(rng, "aux", "aux", lang, **v)
    out.append(ex("aux", lang, vb.word, q, _cap(a), **t))
    wrong = OTHER_AUX[vb.aux]
    vp = v | dict(wrong=wrong, wform=AUX_1SG[wrong])
    lang = rng.choice(["en", "en", "de"])
    q, a, t = _qa(rng, "aux_premise", "aux_premise", lang, **vp)
    out.append(ex("aux_premise", lang, vb.word, q, a, **t))
    out += verb_sentences(con, system, vb, rng, ledger, approved)
    return [e for e in out if e]


def verb_sentences(con, system, vb: Verb, rng, ledger: Ledger | None = None,
                   approved: set[str] | None = None) -> list[dict]:
    """For a sein-verb that passes the valency screen AND is approved by a German reviewer
    (reviewed_verb_frames.json; `approved`): one sentence with the wrong auxiliary and one
    correct sentence (two frames, each with its own question language), so the auxiliary contrast
    is taught on the same verb. The tag screen alone cannot certify valency, so an unapproved verb
    goes to the review queue instead of the data."""
    frames = rng.sample(SEIN_FRAMES, 2)
    langs = [rng.choice(["en", "en", "de"]) for _ in frames]
    reason = frame_ok(vb)
    if reason is None and vb.word not in (approved or set()):
        reason = "verb frame not approved by a German reviewer"
        if ledger is not None:
            ledger.review_queue.append({"verb": vb.word, "participle": vb.participle,
                                        "sentences": [f.format(a3="ist", a1p="sind", pp=vb.participle) for f in frames]})
    if reason:
        if ledger is not None:
            for lang, status in zip(langs, ("error", "correct"), strict=True):
                c = f"verb_aux|{lang}|{status}"
                ledger.attempt(c)
                ledger.reject("review" if reason.startswith("verb frame not approved") else "valency", reason, c)
        return []
    out = []
    for frame, status, lang in zip(frames, ("error", "correct"), langs, strict=True):
        good = frame.format(a3="ist", a1p="sind", pp=vb.participle)
        meta = {"family": "verb_aux", "status": status, "frame": frame, "review": "valency unverified"}
        q, t1 = _pick(rng, Q, "sentence", lang)
        if status == "error":
            bad = frame.format(a3="hat", a1p="haben", pp=vb.participle)
            a, t2 = _pick(rng, A, "sentence_wrong", lang)
            out.append(_example(con, system, "sentence_wrong", lang, vb.word, q.format(s=bad),
                                a.format(good=good, why=f"{vb.word} takes sein",
                                         why_de=f"{vb.word} nimmt im Perfekt sein"),
                                rng, ledger, template=f"Q.{t1}|A.{t2}", **meta))
        else:
            a, t2 = _pick(rng, A, "sentence_right", lang)
            out.append(_example(con, system, "sentence_right", lang, vb.word, q.format(s=good), a, rng,
                                ledger, template=f"Q.{t1}|A.{t2}", **meta))
    return [e for e in out if e]


def false_friend_examples(con, system, rng, excluded: set[str], ledger: Ledger | None = None) -> list[dict]:
    out = []
    for r in con.execute("SELECT * FROM false_friend ORDER BY word"):
        if r["word"].lower() in excluded:
            continue
        lang = rng.choice(["en", "en", "de"])
        v = dict(w=r["word"], target=r["target"], meaning=r["meaning"], like=r["looks_like"], like_is=r["looks_like_is"])
        q, a, t = _qa(rng, "false_friend", "false_friend", lang, **v)
        out.append(_example(con, system, "false_friend", lang, r["word"], q, a, rng, ledger, **t))
    return [e for e in out if e]


def course_words(con) -> tuple[list[str], list[str]]:
    """Nouns and verbs of the pack's course (Deutsch im Blick vocabulary), in course order."""
    rows = con.execute("SELECT DISTINCT e.word, e.pos FROM unit_vocab u JOIN entry e ON e.id=u.entry_id "
                       "WHERE e.pos IN ('noun','verb') ORDER BY u.unit_id, u.ord").fetchall()
    seen, nouns, verbs = set(), [], []
    for r in rows:
        if (r["word"], r["pos"]) not in seen:
            seen.add((r["word"], r["pos"]))
            (nouns if r["pos"] == "noun" else verbs).append(r["word"])
    return nouns, verbs


def pack_verbs(con, limit: int) -> list[str]:
    """Verbs beyond the course: single-word verbs whose key facts name one auxiliary, those with
    the most senses first (a rough proxy for how common they are)."""
    rows = con.execute(
        "SELECT e.word FROM entry e JOIN sense s ON s.entry_id=e.id WHERE e.pos='verb' AND e.rank=0 "
        "AND (e.grammar LIKE '%auxiliary: sein' OR e.grammar LIKE '%auxiliary: haben') "
        "AND e.word NOT LIKE '% %' GROUP BY e.id ORDER BY count(*) DESC, e.word LIMIT ?", (limit,))
    return [r["word"] for r in rows]


def approved_verbs(path=None) -> set[str]:
    """Verbs a German reviewer approved for the verb-sentence frames (reviewed_verb_frames.json)."""
    import json
    from pathlib import Path
    p = Path(path) if path else Path(__file__).with_name("reviewed_verb_frames.json")
    data = json.loads(p.read_text(encoding="utf-8"))
    if data["approved"] and not (data.get("reviewer") and data.get("date")):
        raise ValueError(f"{p}: approvals need a named reviewer and a date")
    return set(data["approved"])


def build(con, system: str, excluded: set[str], seed: int = 20261128, extra_verbs: int = 400,
          ledger: Ledger | None = None, words: tuple[list[str], list[str]] | None = None,
          approved: set[str] | None = None) -> list[dict]:
    """All examples, deduplicated by user prompt. `excluded`: held-out words (lower case).
    `words`: (nouns, verbs) to use instead of the pack's course + its most common verbs.
    `approved`: verbs cleared for sentence frames (default: reviewed_verb_frames.json)."""
    approved = approved_verbs() if approved is None else approved
    rng = random.Random(seed)
    if words is None:
        nouns, verbs = course_words(con)
        verbs += [v for v in pack_verbs(con, extra_verbs) if v not in set(verbs)]
    else:
        nouns, verbs = list(words[0]), list(words[1])
    out = []
    for w in nouns:
        if w.lower() in excluded:
            continue
        if n := noun_fact(con, w):
            out += noun_examples(con, system, n, rng, ledger)
        elif ledger is not None:
            ledger.skipped_words["noun: no unambiguous noun fact"] += 1
    for w in verbs:
        if w.lower() in excluded:
            continue
        if vb := verb_fact(con, w):
            out += verb_examples(con, system, vb, rng, ledger, approved)
        elif ledger is not None:
            ledger.skipped_words["verb: no unambiguous verb fact"] += 1
    out += false_friend_examples(con, system, rng, excluded, ledger)
    seen, uniq = set(), []
    for e in out:
        u = e["messages"][1]["content"]
        if u not in seen:
            seen.add(u)
            uniq.append(e)
        elif ledger is not None:
            ledger.reject("dedup", "duplicate user prompt", cell(e["meta"]))
    return uniq


def drop_leaks(examples: list[dict], heldout_words: set[str], heldout_prompts: list[str],
               ledger: Ledger | None = None) -> list[dict]:
    """The filter step: remove every example leakage() objects to (counted by the caller)."""
    bad = {int(b.split(":")[0]) for b in leakage(examples, heldout_words, heldout_prompts)}
    if ledger is not None:
        for i in sorted(bad):
            ledger.reject("leakage", "held-out word or 8-gram", cell(examples[i]["meta"]))
    return [e for i, e in enumerate(examples) if i not in bad]


def split(examples: list[dict], valid_share: float = 0.1, seed: int = 20261128) -> tuple[list, list]:
    """Split by WORD, so no word is in both training and validation (FT lesson 4)."""
    words = sorted({e["meta"]["word"] for e in examples})
    rng = random.Random(seed)
    valid_words = set(rng.sample(words, round(len(words) * valid_share)))
    return ([e for e in examples if e["meta"]["word"] not in valid_words],
            [e for e in examples if e["meta"]["word"] in valid_words])


# --- leakage (PREREGISTRATION.md, rule 1) ------------------------------------------------------

_TOK = re.compile(r"[^\W\d_]+", re.UNICODE)


def _ngrams(text: str, n: int = 8) -> set[tuple]:
    t = [x.lower() for x in _TOK.findall(text)]
    return {tuple(t[i:i + n]) for i in range(len(t) - n + 1)}


def leakage(examples: list[dict], heldout_words: set[str], heldout_prompts: list[str]) -> list[str]:
    """Problems that void the held-out sets: a held-out word in a user message or a target answer
    (the retrieved facts in the system prompt are what the app shows at test time too, so they are
    exempt), or a user message sharing an 8-word sequence with a held-out prompt."""
    grams = set().union(*(_ngrams(p) for p in heldout_prompts))
    bad = []
    for i, e in enumerate(examples):
        user, answer = e["messages"][1]["content"], e["messages"][2]["content"]
        hit = {w for w in _TOK.findall(f"{user} {answer}") if w.lower() in heldout_words}
        if hit:
            bad.append(f"{i}: held-out word(s) {sorted(hit)}")
        if _ngrams(user) & grams:
            bad.append(f"{i}: 8-gram shared with a held-out prompt")
    return bad
