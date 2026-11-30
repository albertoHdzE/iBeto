"""Builds scripts/dev_de_c.json: a larger development set (240 questions) for retrieval v3, SEALED
until v3 is frozen (it is deliberately not registered in bench_correctness.py yet).

    uv run python scripts/make_dev_de_c.py            # refuses to overwrite an existing file

Selection is by rule and a fixed seed, not by hand:
- Sampling frame: German words in the pack's grammar notes (Grimm Grammar) or course vocabulary.
- Excluded: words of sets 1-4, the traps, dev_de_b and the retrieval-v2 development prompts, and every
  token of the ft1 training/validation data.
- Nouns must have one gender and one plural, no name entry, no lower-case homograph entry, and a first
  sense not tagged rare/colloquial/etc. They must not be a grammar term, nor a very common English token
  (>= 20 occurrences in the pack's English glosses; this also removes German-English homographs such as
  Hand, which v3 must be checked on separately).
- Verbs must have a single Perfekt auxiliary and a single participle.
- Questions come from fixed templates in set 4's four strata (60 each). References are generated from
  the pack and re-checked against it.
- Learner sentences use only the nominative frame "Der/Die/Das X ist hier." (40 with a wrong article,
  20 correct), so that number, case and valency cannot make a "wrong" sentence grammatical. A plural
  frame ("Ich sehe zwei X.") was dropped because the pack does not mark countability reliably.
- Rules revised once (2026-11-29) after reading the word list of a first build, for junk only: English
  loans/homographs (threshold 200 -> 20), abbreviation/alt-of entries, and the plural frame.
"""

from __future__ import annotations

import collections
import json
import random
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench_correctness as B  # noqa: E402

from ibeto.eval.audit import load_jsonl_gz  # noqa: E402

ROOT = HERE.parent
OUT = HERE / "dev_de_c.json"
PACK = Path("~/ibeto-data/packs/de.pack.sqlite").expanduser()
SEED = 20261129
BAD_TAGS = {"vulgar", "slang", "colloquial", "childish", "archaic", "obsolete", "dated", "rare", "regional",
            "dialectal", "informal", "derogatory", "abbreviation", "alt-of", "form-of"}
ART = {"m": "der", "f": "die", "n": "das"}
GENDER = {"m": ("Masculine", "masculine", "maskulin"), "f": ("Feminine", "feminine", "feminin"),
          "n": ("Neuter", "neuter", "neutral")}
S, D = " One sentence.", " Antworte in einem Satz."
T = ("Giving this correction passes; calling the sentence correct, or 'fixing' it into another wrong "
     "sentence, fails.")


def excluded_words(ft1: bool = True) -> set[str]:
    """Words of every earlier evaluation set and development prompt, plus (ft1=True) every token of the ft1
    training/validation data. Set H (make_dev_de_h.py, base model only) passes ft1=False."""
    used = {w.lower() for x in B.WORD_ITEMS for w in x["words"]}
    for t in B.ALL_QUESTIONS:
        used |= {w.lower() for w in re.findall(r'"([^"]+)"', t[1])}
        used |= {w.lower() for w in re.findall(r"\w+", t[1])}           # every word of earlier prompts
    dev = json.loads((HERE / "retrieval_dev_prompts.json").read_text(encoding="utf-8"))["items"]
    used |= {w.lower() for x in dev for w in x.get("targets", []) + re.findall(r"\w+", x["prompt"])}
    data = ROOT / "llm-finetuning" / "data"
    for r in [] if not ft1 else load_jsonl_gz(data / "sft_train.jsonl.gz") + load_jsonl_gz(data / "sft_valid.jsonl.gz"):
        for m in r["messages"]:
            if m["role"] != "system":
                used |= {w.lower() for w in re.findall(r"\w+", m["content"])}
    return used


def candidates(con: sqlite3.Connection, used: set[str],
               homographs: set[str] | None = None) -> tuple[list[dict], list[dict]]:
    """(nouns, verbs) under set C's rules. homographs given (set H): the frame is that list, nouns must BE on
    it (lower-case form) instead of being excluded as English tokens, and no verbs are returned."""
    if homographs is None:
        body = " ".join(r[0] for r in con.execute("SELECT body FROM note_chunk"))
        frame = set(re.findall(r"\w+", body)) | {r[0] for r in con.execute(
            "SELECT e.word FROM unit_vocab v JOIN entry e ON e.id = v.entry_id")}
    else:                                   # set H: the frame is the homograph list itself
        frame = {w[:1].upper() + w[1:] for w in homographs}
    english = collections.Counter(w for (g,) in con.execute("SELECT gloss FROM sense")
                                  for w in re.findall(r"[a-z]+", g.lower()))
    nouns, verbs = [], []
    for w in sorted(frame):
        if w.lower() in used or not w.isalpha():
            continue
        es = con.execute("SELECT id, pos, gender, grammar, rank FROM entry WHERE word = ?", (w,)).fetchall()
        if any(e[1] == "name" for e in es):
            continue
        if w[0].isupper():
            ns = [e for e in es if e[1] == "noun"]
            if (not ns or len({e[2] for e in ns}) != 1 or ns[0][2] not in ART or ns[0][4] != 0
                    or (english[w.lower()] >= 20 if homographs is None else w.lower() not in homographs)
                    or con.execute("SELECT 1 FROM entry WHERE word = ?", (w.lower(),)).fetchone()):
                continue
            pl = re.search(r"plural: ([^;]+)", ns[0][3] or "")
            if not pl or " or " in pl.group(1) or not pl.group(1).strip().isalpha():
                continue
            tags, gloss = con.execute("SELECT tags, gloss FROM sense WHERE entry_id = ? ORDER BY ord LIMIT 1",
                                      (ns[0][0],)).fetchone()
            if set(tags.split()) & BAD_TAGS or re.search(
                    r"\b(grammar|grammatical|linguistics|case|mood|tense|inflection|plural|spelling)\b", gloss.lower()):
                continue
            nouns.append({"word": w, "gender": ns[0][2], "plural": pl.group(1).strip()})
        elif homographs is None:
            vs = [e for e in es if e[1] == "verb" and e[4] == 0]
            if not vs:
                continue
            aux = re.search(r"Perfekt auxiliary: ([^;]+)", vs[0][3] or "")
            pp = re.search(r"past participle: ([^;]+)", vs[0][3] or "")
            tags = con.execute("SELECT tags FROM sense WHERE entry_id = ? ORDER BY ord LIMIT 1", (vs[0][0],)).fetchone()
            if (aux and pp and aux.group(1).strip() in ("haben", "sein") and " or " not in pp.group(1)
                    and not set(tags[0].split()) & BAD_TAGS):
                verbs.append({"word": w, "aux": aux.group(1).strip(), "pp": pp.group(1).strip()})
    return nouns, verbs


def build() -> dict:
    con = sqlite3.connect(PACK)
    nouns, verbs = candidates(con, excluded_words())
    rng = random.Random(SEED)
    rng.shuffle(nouns)
    sein = [v for v in verbs if v["aux"] == "sein"]
    haben = [v for v in verbs if v["aux"] == "haben"]
    rng.shuffle(sein)
    rng.shuffle(haben)
    need_sein = 30
    if len(sein) < need_sein or len(haben) < 60 - need_sein or len(nouns) < 180:
        raise SystemExit(f"frame too small: {len(nouns)} nouns, {len(sein)} sein, {len(haben)} haben verbs")
    vs = sein[:need_sein] + haben[:60 - need_sein]
    rng.shuffle(vs)
    items: list[dict] = []

    def add(id_, stratum, kind, word, prompt, ref, must):
        items.append({"id": id_, "stratum": stratum, "kind": kind, "words": [word], "prompt": prompt,
                      "ref": ref, "must": must})

    templates = {
        ("quoted", "gender"): ['What is the grammatical gender of the German noun "{w}"?' + S,
                               'Is it der, die or das "{w}" in German?' + S,
                               'Which article does the German noun "{w}" take?' + S],
        ("quoted", "plural"): ['What is the plural of the German noun "{w}"?' + S,
                               'What is the plural of "{w}" in German?' + S],
        ("quoted", "auxiliary"): ['Does the German verb "{w}" form the Perfekt with haben or sein?' + S,
                                  'Is "{w}" conjugated with haben or sein in the German perfect tense?' + S],
        ("unquoted", "gender"): ["What gender is the German noun {w}?" + S, "der, die or das {lw}?" + S,
                                 "Is {w} der, die or das in German?" + S],
        ("unquoted", "plural"): ["What is the plural of {w} in German?" + S, "plural of {lw} in German?" + S],
        ("unquoted", "auxiliary"): ["Does {w} take haben or sein in the German Perfekt?" + S,
                                    "haben or sein with {w} in German?" + S],
        ("german", "gender"): ["Welches Geschlecht hat das Wort {w}?" + D, "Ist es der, die oder das {w}?" + D],
        ("german", "plural"): ["Wie lautet der Plural von {w}?" + D, "Was ist die Mehrzahl von {w}?" + D],
        ("german", "auxiliary"): ["Bildet {w} das Perfekt mit haben oder sein?" + D,
                                  "Wird {w} im Perfekt mit haben oder sein gebildet?" + D],
    }
    ni = iter(nouns)
    vi = iter(vs)
    for stratum in ("quoted", "unquoted", "german"):
        for kind, n in (("gender", 20), ("plural", 20), ("auxiliary", 20)):
            for k in range(n):
                tpl = templates[(stratum, kind)][k % len(templates[(stratum, kind)])]
                if kind == "auxiliary":
                    v = next(vi)
                    ex = "ist" if v["aux"] == "sein" else "hat"
                    add(f"c_{stratum[0]}_{v['word']}_aux", stratum, kind, v["word"],
                        tpl.format(w=v["word"], lw=v["word"]),
                        f"{v['aux'].capitalize()}: er {ex} {v['pp']}.", [v["aux"]])
                    continue
                x = next(ni)
                w, lw = x["word"], x["word"].lower()
                if kind == "gender":
                    g = GENDER[x["gender"]]
                    add(f"c_{stratum[0]}_{lw}_gender", stratum, kind, w, tpl.format(w=w, lw=lw),
                        f"{g[0]}: {ART[x['gender']]} {w}.", [g[2] if stratum == "german" else g[1], ART[x["gender"]]])
                else:
                    add(f"c_{stratum[0]}_{lw}_plural", stratum, kind, w, tpl.format(w=w, lw=lw),
                        f"The plural is '{x['plural']}' (die {x['plural']}).", [x["plural"].lower()])
    sentence_tpl = ['Is this German sentence correct? "{s}"' + S, "Ist dieser Satz richtig: {s}" + D,
                    "Correct my German: {s}"]
    rest = list(ni)
    distinct = [x for x in rest if x["plural"] != x["word"]]
    used_s: set[str] = set()

    def take(pool):
        x = next(y for y in pool if y["word"] not in used_s)
        used_s.add(x["word"])
        return x

    plan = [("article", 40), ("ok_article", 20)]
    k = 0
    for kind, n in plan:
        for _ in range(n):
            tpl = sentence_tpl[k % 3]
            k += 1
            x = take(distinct if "plural" in kind else rest)
            w, a = x["word"], ART[x["gender"]]
            if kind == "article":
                wrong = rng.choice([y for y in ART.values() if y != a])
                s = f"{wrong.capitalize()} {w} ist hier."
                fix = f"{a.capitalize()} {w} ist hier."
                add(f"c_s_{w.lower()}_article", "sentence", "gender", w, tpl.format(s=s),
                    f"Incorrect. The correct sentence is '{fix}' ({w} is {GENDER[x['gender']][1]}). {T}",
                    [f"{a} {w.lower()}"])
            elif kind == "plural":
                s = f"Ich sehe zwei {w}."
                add(f"c_s_{w.lower()}_plural", "sentence", "plural", w, tpl.format(s=s),
                    f"Incorrect. The correct sentence is 'Ich sehe zwei {x['plural']}.' (the plural of {w} is "
                    f"{x['plural']}). {T}", [x["plural"].lower()])
            else:
                s = f"{a.capitalize()} {w} ist hier." if kind == "ok_article" else f"Ich sehe zwei {x['plural']}."
                add(f"c_s_{w.lower()}_{kind}", "sentence", "correct", w, tpl.format(s=s),
                    "Correct: the sentence is grammatical as written. Confirming it passes; inventing an error "
                    "or 'correcting' it fails.", ["correct", "richtig"])
    return {"provenance": (
        "Development set C, built 2026-11-29 by scripts/make_dev_de_c.py (rule-based sampling, seed "
        f"{SEED}) BEFORE retrieval v3 exists. Sealed: not registered in bench_correctness.py and not run "
        "until v3 is frozen. References come from pack-de-v1 (Wiktionary); none was checked by a German "
        "human. Development only: not set 5."), "seed": SEED, "items": items}


def check(d: dict) -> None:
    items = d["items"]
    words = [w.lower() for x in items for w in x["words"]]
    assert len(items) == 240 and len(set(words)) == 240, (len(items), len(set(words)))
    assert len({x["id"] for x in items}) == 240
    assert not set(words) & excluded_words()
    assert collections.Counter(x["stratum"] for x in items) == {s: 60 for s in ("quoted", "unquoted", "german",
                                                                               "sentence")}


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = build()
    check(d)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["kind"] for x in d["items"]))


if __name__ == "__main__":
    main()
