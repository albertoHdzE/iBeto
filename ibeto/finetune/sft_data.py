"""Supervised fine-tuning data for the behaviour fine-tune (llm-finetuning/PREREGISTRATION.md).

Every target answer is built from one verified pack fact, never from a model, so no training
example can teach a wrong fact (FT lesson 7). The model being trained sees exactly what the app
sends it: the tutor prompt plus the pack's grounding for that question (ibeto.packs.lookup).
What it learns is behaviour: state the fact it was given, correct a false premise, correct a
learner sentence (or say that it is already right), and answer in the language of the question.

Each example is a chat in the mlx-lm format: {"messages": [system, user, assistant], "meta": {...}}.
"""

from __future__ import annotations

import random
import re
import sqlite3
from dataclasses import dataclass

from ibeto.packs.lookup import current, grounding, lookup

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


@dataclass(frozen=True)
class Verb:
    word: str
    aux: str
    participle: str


def noun_fact(con: sqlite3.Connection, word: str) -> Noun | None:
    """The word's gender (and plural) when the pack states them unambiguously: one current noun
    entry with one gender (homographs with another gender, e.g. der/die See, are skipped).
    Obsolete-only entries (rank 2, e.g. the old spelling Kenntniss) are never taught."""
    nouns = [f for f in current(lookup(con, word)) if f.word == word and f.pos == "noun" and f.rank < 2]
    genders = {f.gender for f in nouns}
    if len(genders) != 1 or (g := genders.pop()) not in ART:
        return None
    plurals = {_key(f.grammar, "plural") for f in nouns}   # homographs may differ (Zoll: Zölle / Zoll)
    plural = plurals.pop() if len(plurals) == 1 else None
    # a plural must be a noun form: the pack renders "plural only" nouns as "plural: only" (Shorts).
    # Added after data v1 (commit 7055083), where one validation example taught "die only".
    ok = plural and " " not in plural and plural[:1].isupper()
    return Noun(word, g, plural if ok else None)


def verb_fact(con: sqlite3.Connection, word: str) -> Verb | None:
    verbs = [f for f in current(lookup(con, word)) if f.word == word and f.pos == "verb" and f.rank < 2]
    if len(verbs) != 1:
        return None
    aux, pp = _key(verbs[0].grammar, "Perfekt auxiliary"), _key(verbs[0].grammar, "past participle")
    if aux not in AUX_1SG or not pp or " " in pp:
        return None
    return Verb(word, aux, pp)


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


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# --- examples ----------------------------------------------------------------------------

def _example(con, system: str, kind: str, lang: str, word: str, user: str, answer: str, rng) -> dict | None:
    """Keep only examples whose grounding shows the taught word's entry: the behaviour taught is
    'use the fact you were given', so the fact must be there."""
    facts = grounding(con, user)
    if f"\n{word} — " not in f"\n{facts}":
        return None
    return {"messages": [{"role": "system", "content": f"{system}\n\n{facts}"},
                         {"role": "user", "content": user},
                         {"role": "assistant", "content": answer}],
            "meta": {"kind": kind, "lang": lang, "word": word}}


def _pick(rng, table, kind, lang):
    return rng.choice(table[kind][lang])


def noun_examples(con, system, n: Noun, rng) -> list[dict]:
    out = []
    lang = rng.choice(["en", "en", "de"])
    v = dict(w=n.word, W=n.word, art=ART[n.gender], Art=_cap(ART[n.gender]), g=GEN_EN[n.gender],
             g_de=GEN_DE[n.gender], pl=n.plural)
    out.append(_example(con, system, "gender", lang, n.word, _pick(rng, Q, "gender", lang).format(**v),
                        _pick(rng, A, "gender", lang).format(**v), rng))
    if n.plural:
        lang = rng.choice(["en", "en", "de"])
        akind = "plural_same" if n.plural == n.word else "plural"
        out.append(_example(con, system, "plural", lang, n.word, _pick(rng, Q, "plural", lang).format(**v),
                            _pick(rng, A, akind, lang).format(**v), rng))
    wrong = rng.choice([g for g in ART if g != n.gender])
    lang = rng.choice(["en", "en", "de"])
    vp = v | dict(wrong=GEN_EN[wrong], wrong_de=GEN_DE[wrong], wart=ART[wrong])
    out.append(_example(con, system, "gender_premise", lang, n.word,
                        _pick(rng, Q, "gender_premise", lang).format(**vp),
                        _pick(rng, A, "gender_premise", lang).format(**vp), rng))
    # a learner sentence: half with the wrong article, half already correct
    frame, case = rng.choice(NOUN_FRAMES)
    arts = ART if case == "nom" else ACC
    good = frame.format(art=ART[n.gender], acc=ACC[n.gender], w=n.word)
    good = _cap(good)
    lang = rng.choice(["en", "en", "de"])
    if rng.random() < 0.5:
        bad_g = rng.choice([g for g in ART if arts[g] != arts[n.gender]])
        bad = _cap(frame.format(art=ART[bad_g], acc=ACC[bad_g], w=n.word))
        why = f"{n.word} is {GEN_EN[n.gender]}" + (", accusative " + arts[n.gender] if case == "acc" else "")
        why_de = f"{n.word} ist {GEN_DE[n.gender]}" + (", Akkusativ " + arts[n.gender] if case == "acc" else "")
        out.append(_example(con, system, "sentence_wrong", lang, n.word,
                            _pick(rng, Q, "sentence", lang).format(s=bad),
                            _pick(rng, A, "sentence_wrong", lang).format(good=good, why=why, why_de=why_de), rng))
    else:
        out.append(_example(con, system, "sentence_right", lang, n.word,
                            _pick(rng, Q, "sentence", lang).format(s=good),
                            _pick(rng, A, "sentence_right", lang), rng))
    return [e for e in out if e]


def verb_examples(con, system, vb: Verb, rng) -> list[dict]:
    out = []
    v = dict(v=vb.word, aux=vb.aux, a1=AUX_1SG[vb.aux], pp=vb.participle)
    lang = rng.choice(["en", "en", "de"])
    out.append(_example(con, system, "aux", lang, vb.word, _pick(rng, Q, "aux", lang).format(**v),
                        _cap(_pick(rng, A, "aux", lang).format(**v)), rng))
    wrong = OTHER_AUX[vb.aux]
    vp = v | dict(wrong=wrong, wform=AUX_1SG[wrong])
    lang = rng.choice(["en", "en", "de"])
    out.append(_example(con, system, "aux_premise", lang, vb.word, _pick(rng, Q, "aux_premise", lang).format(**vp),
                        _pick(rng, A, "aux_premise", lang).format(**vp), rng))
    if vb.aux == "sein":   # sein-verbs are intransitive, so the frames stay grammatical
        frame = rng.choice(SEIN_FRAMES)
        good = frame.format(a3="ist", a1p="sind", pp=vb.participle)
        lang = rng.choice(["en", "en", "de"])
        if rng.random() < 0.6:
            bad = frame.format(a3="hat", a1p="haben", pp=vb.participle)
            out.append(_example(con, system, "sentence_wrong", lang, vb.word,
                                _pick(rng, Q, "sentence", lang).format(s=bad),
                                _pick(rng, A, "sentence_wrong", lang).format(
                                    good=good, why=f"{vb.word} takes sein", why_de=f"{vb.word} nimmt im Perfekt sein"),
                                rng))
        else:
            out.append(_example(con, system, "sentence_right", lang, vb.word,
                                _pick(rng, Q, "sentence", lang).format(s=good),
                                _pick(rng, A, "sentence_right", lang), rng))
    return [e for e in out if e]


def false_friend_examples(con, system, rng, excluded: set[str]) -> list[dict]:
    out = []
    for r in con.execute("SELECT * FROM false_friend ORDER BY word"):
        if r["word"].lower() in excluded:
            continue
        lang = rng.choice(["en", "en", "de"])
        v = dict(w=r["word"], target=r["target"], meaning=r["meaning"], like=r["looks_like"], like_is=r["looks_like_is"])
        out.append(_example(con, system, "false_friend", lang, r["word"], _pick(rng, Q, "false_friend", lang).format(**v),
                            _pick(rng, A, "false_friend", lang).format(**v), rng))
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


def build(con, system: str, excluded: set[str], seed: int = 20261128, extra_verbs: int = 400) -> list[dict]:
    """All examples, deduplicated by user prompt. `excluded`: held-out words (lower case)."""
    rng = random.Random(seed)
    nouns, verbs = course_words(con)
    verbs += [v for v in pack_verbs(con, extra_verbs) if v not in set(verbs)]
    out = []
    for w in nouns:
        if w.lower() not in excluded and (n := noun_fact(con, w)):
            out += noun_examples(con, system, n, rng)
    for w in verbs:
        if w.lower() not in excluded and (vb := verb_fact(con, w)):
            out += verb_examples(con, system, vb, rng)
    out += false_friend_examples(con, system, rng, excluded)
    seen, uniq = set(), []
    for e in out:
        u = e["messages"][1]["content"]
        if u not in seen:
            seen.add(u)
            uniq.append(e)
    return uniq


def drop_leaks(examples: list[dict], heldout_words: set[str], heldout_prompts: list[str]) -> list[dict]:
    """The filter step: remove every example leakage() objects to (counted by the caller)."""
    bad = {int(b.split(":")[0]) for b in leakage(examples, heldout_words, heldout_prompts)}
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
