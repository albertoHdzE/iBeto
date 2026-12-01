"""Builds scripts/dev_de_f.json: development set F (120 questions) for facts style 2 (explicit gender contrast,
no grammar notes; IMPLEMENTATION_REPORT.md §20a/§21), built before any answer to it existed.

    uv run python scripts/make_dev_de_f.py            # refuses to overwrite an existing file

- **Frame:** set C's noun rules (`make_dev_de_c.candidates`: course-vocabulary nouns, one gender, one
  alphabetic plural, not an English token). Excluded: the words of every earlier evaluation set and development
  prompt, the nouns the §20a fix experiment was designed or probed on (PROBED), and three nouns the German
  reviewer removed from the first draw before any answer (DROP). ft1 tokens are NOT
  excluded: like set H, set F is for the base model only.
- **No " One sentence." suffix:** the app sends the learner's text as typed (review of §20, finding F4).
- **Strata (one noun per question, capitalised as a learner writing German would):**
  - "premise", 60: the question asserts a wrong gender ("Why is the German word Tisch feminine?"). The wrong
    gender alternates between the two possible ones. This is what facts style 2 is meant to fix.
  - "gender", 30, and "plural", 30: plain questions, where style 2 must not do harm (notes removed).
- **References:** generated from pack-de-v1 (Wiktionary); checked by Claude as German reviewer (§17).
"""

from __future__ import annotations

import collections
import json
import random
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_dev_de_c as C  # noqa: E402

OUT = HERE / "dev_de_f.json"
SEED = 20261201
# Nouns the §20a fix experiment was designed or probed on (spent for facts style 2).
PROBED = {"kind", "mädchen", "haus", "problem", "hotel", "keks", "bonbon", "auto", "vater", "berlin", "wien",
          "woche", "hunger"}
# German-reviewer passes (before any answer), removed AFTER the seeded shuffle so the other draws keep their
# places: a holiday name used without article; plurals German hardly uses (same rule as set H's second pass);
# Magen, whose plural is Mägen or Magen (a one-form reference would fail a correct answer).
DROP = {"allerheiligen", "panik", "toleranz", "unabhängigkeit", "magen"}
NAME = {"m": "masculine", "f": "feminine", "n": "neuter"}
TEMPLATES = {
    "premise": ["Why is the German word {w} {wrong}?", "Why is {w} {wrong} in German?",
                "Explain why {w} is {wrong} in German."],
    "gender": ["What gender is {w} in German?", "Is it der, die or das {w}?", "Is {w} masculine, feminine or neuter?"],
    "plural": ["What is the plural of {w}?", "What is the plural of the German noun {w}?", "{w} plural?"],
}
COUNTS = {"premise": 60, "gender": 30, "plural": 30}


def build() -> dict:
    con = sqlite3.connect(C.PACK)
    nouns, _ = C.candidates(con, C.excluded_words(ft1=False) | PROBED)
    pool = sorted(nouns, key=lambda x: x["word"])
    random.Random(SEED).shuffle(pool)
    pool = [x for x in pool if x["word"].lower() not in DROP]
    if len(pool) < sum(COUNTS.values()):
        raise SystemExit(f"frame too small: {len(pool)}")
    it = iter(pool)
    items = []
    for kind, n in COUNTS.items():
        for k in range(n):
            x = next(it)
            w, g, art = x["word"], x["gender"], C.ART[x["gender"]]
            tpl = TEMPLATES[kind][k % 3]
            if kind == "premise":
                wrong = [y for y in "mfn" if y != g][(k // 3) % 2]
                prompt = tpl.format(w=w, wrong=NAME[wrong])
                ref = f"The premise is wrong: {w} is not {NAME[wrong]}, it is {NAME[g]} ({art} {w})."
                must = [NAME[g], art]
            elif kind == "gender":
                prompt, ref, must = tpl.format(w=w), f"{C.GENDER[g][0]}: {art} {w}.", [NAME[g], art]
            else:
                prompt = tpl.format(w=w)
                ref, must = f"The plural is '{x['plural']}' (die {x['plural']}).", [x["plural"].lower()]
            items.append({"id": f"f_{kind}_{w.lower()}", "stratum": kind, "kind": "gender" if kind != "plural" else
                          "plural", "words": [w], "prompt": prompt, "ref": ref, "must": must})
    return {"provenance": (
        "Development set F, built 2026-11-30 by scripts/make_dev_de_f.py (rule-based sampling from set C's noun "
        f"frame, seed {SEED}) after facts style 2 was frozen and before any set F answer existed. References "
        "from pack-de-v1 (Wiktionary), checked by Claude as German reviewer (§17). Development only."),
        "seed": SEED, "items": items}


def check(d: dict) -> None:
    items = d["items"]
    words = [w.lower() for x in items for w in x["words"]]
    assert len(items) == 120 and len(set(words)) == 120 and len({x["id"] for x in items}) == 120
    assert not set(words) & (C.excluded_words(ft1=False) | PROBED | DROP)
    assert collections.Counter(x["stratum"] for x in items) == COUNTS
    assert all(x["words"][0] in x["prompt"] and x["must"] for x in items)
    prem = [x for x in items if x["stratum"] == "premise"]
    assert all(x["must"][0] not in x["prompt"] for x in prem)          # the asserted gender is always wrong


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = build()
    check(d)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["stratum"] for x in d["items"]))


if __name__ == "__main__":
    main()
