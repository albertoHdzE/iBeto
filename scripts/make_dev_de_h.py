"""Builds scripts/dev_de_h.json: development set H (120 questions) for retrieval v3's one untested risk,
German nouns written in lower case inside English text that are also English words (review 4 #1).

    uv run python scripts/make_dev_de_h.py            # refuses to overwrite an existing file

- **Frame:** the 561 words of `ibeto/packs/de_english_homographs.json`, under set C's noun rules
  (`make_dev_de_c.candidates(..., homographs=...)`). Excluded: the words of every earlier evaluation set
  and development prompt. ft1 tokens are NOT excluded: set H is for the base model only.
- **KEEP:** the 289 frame nouns were labelled once, before any set H answer existed, by Claude acting as
  the German reviewer (IMPLEMENTATION_REPORT.md §17). The criterion is "a German noun a learner could
  plausibly ask about as German (native, or a loan established in German)". English-only entries
  (Absence, Happen, Sure) and grammar terms (Adverb, Genus, Singular, Suffix) are dropped.
  This cannot favour v3 or v2: v3's rule depends only on the word's position, never on which listed word
  it is.
- **Strata, 60 questions each (30 gender, 30 plural, one noun per question):**
  - "named": templates that v3's `_named_homograph` accepts (noun cue, article, gender/plural frame);
  - "unnamed": ordinary phrasings it does not accept.

  Both were checked on spent words (hand, kind, name): v2 retrieves the target in all 12 templates, v3
  in the 6 named ones only.
- **Cognates only (rule revised once, 2026-11-29, after reading the first build's item list and before any
  answer):** the noun's first sense must contain the English word itself (Hotel -> "hotel"). False friends
  (Lake = brine, Police = policy, These = thesis, Bank = bench) are dropped: a learner typing "lake" means
  the German for lake, so their reference would fail a correct answer.
- **References:** generated from pack-de-v1 and re-checked against it.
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
import make_dev_de_c as C  # noqa: E402

OUT = HERE / "dev_de_h.json"
SEED = 20261130
HOMOGRAPHS = HERE.parent / "ibeto" / "packs" / "de_english_homographs.json"
S = " One sentence."
KEEP = set("""
Action Agent Alphabet Apartment Argument Arrangement Atom Balance Ball Bank Banknote Basis Bomber Boot
Bouquet Budget Button Chance Charge Chat Chip Club Code College Container Cup Dealer Design Dessert Display
Division Domain Drama Dressing Drink Editor Element Emission Emotion Expansion Experiment Fan Farmer Feature
Fee Festival Finger Flop Formation Front Gas Generation Genre Grab Hang Held Hit Holding Hotel Image Import
Impression Inflation Institution Instrument Investment Investor Ion Jet Joint Keyboard Label Lady Lake Land
Lord Made Major Management Manager Marine Master Material Maximum Medium Meeting Million Mine Minimum
Minister Minute Mission Moral Most Motor Musical Nation Note Obligation Olive Operation Operator Opposition
Organ Organisation Ornament Page Panel Parade Partner Passage Patient Pension Performance Person Pfennig
Phase Phrase Piano Pilot Pole Police Population Portfolio Portion Position Problem Profession Profit
Protein Protest Provision Radio Rain Reform Region Register Relation Relief Religion Report Reserve
Resolution Restaurant Route Same Sand Sauce Segment Sense Shirt Shop Show Signal Situation Slip Snack
Software Sold Sound Span Spot Standard Star Statement Station Stock Stress Summer Symbol System Team Test
Text Theater These Ticket Tour Training Transfer Transport Trick Trip Truck Trust Tube Tunnel Type Uniform
Variable Version Video Western Wind
""".split()) - {
    # second reviewer pass on the built references (before any answer): false friend (Page = pageboy) and
    # plurals the pack gives wrongly or that German hardly uses (Variable -> Variablen; Stresse, Moralen, Sande)
    "Page", "Variable", "Stress", "Moral", "Sand"}
TEMPLATES = {
    ("named", "gender"): ["What gender is the German noun {w}?" + S, "der, die or das {w}?" + S,
                          "What is the gender of {w} in German?" + S],
    ("named", "plural"): ["What is the plural of {w} in German?" + S, "plural of {w} in German?" + S,
                          "What is the plural of the German word {w}?" + S],
    ("unnamed", "gender"): ["Is {w} der, die or das in German?" + S, "{w}: der, die or das in German?" + S,
                            "Is {w} masculine, feminine or neuter in German?" + S],
    ("unnamed", "plural"): ["{w} plural in German?" + S, "How do you make {w} plural in German?" + S,
                            "What is {w} in the plural in German?" + S],
}


def cognate(con: sqlite3.Connection, word: str) -> bool:
    """The noun's first sense contains the English word itself (same reading in both languages)."""
    row = con.execute("SELECT s.gloss FROM entry e JOIN sense s ON s.entry_id = e.id WHERE e.word = ? "
                      "AND e.pos = 'noun' ORDER BY e.rank, s.ord LIMIT 1", (word,)).fetchone()
    return bool(row) and word.lower() in re.findall(r"[a-z]+", row[0])     # case-sensitive: "Pole" is not "pole"


def build() -> dict:
    con = sqlite3.connect(C.PACK)
    hom = set(json.loads(HOMOGRAPHS.read_text(encoding="utf-8"))["words"])
    nouns, _ = C.candidates(con, C.excluded_words(ft1=False), hom)
    unknown = KEEP - {x["word"] for x in nouns}
    if unknown:
        raise SystemExit(f"KEEP words not in the frame: {sorted(unknown)}")
    pool = sorted((x for x in nouns if x["word"] in KEEP and cognate(con, x["word"])), key=lambda x: x["word"])
    random.Random(SEED).shuffle(pool)
    if len(pool) < 120:
        raise SystemExit(f"frame too small: {len(pool)}")
    it = iter(pool)
    items = []
    for stratum in ("named", "unnamed"):
        for kind in ("gender", "plural"):
            for k in range(30):
                x = next(it)
                w, lw = x["word"], x["word"].lower()
                tpl = TEMPLATES[(stratum, kind)][k % 3]
                if kind == "gender":
                    g = C.GENDER[x["gender"]]
                    ref, must = f"{g[0]}: {C.ART[x['gender']]} {w}.", [g[1], C.ART[x["gender"]]]
                else:
                    ref, must = f"The plural is '{x['plural']}' (die {x['plural']}).", [x["plural"].lower()]
                items.append({"id": f"h_{stratum[0]}_{lw}_{kind}", "stratum": stratum, "kind": kind,
                              "words": [w], "prompt": tpl.format(w=lw), "ref": ref, "must": must})
    return {"provenance": (
        "Development set H, built 2026-11-29 by scripts/make_dev_de_h.py (rule-based sampling from a "
        f"reviewer-labelled frame, seed {SEED}) after retrieval v3 was frozen and before any set H answer "
        "existed. References from pack-de-v1 (Wiktionary), checked by Claude as German reviewer (§17). "
        "Development only."), "seed": SEED, "items": items}


def check(d: dict) -> None:
    items = d["items"]
    words = [w.lower() for x in items for w in x["words"]]
    assert len(items) == 120 and len(set(words)) == 120 and len({x["id"] for x in items}) == 120
    assert not set(words) & C.excluded_words(ft1=False)
    assert collections.Counter((x["stratum"], x["kind"]) for x in items) == {
        (s, k): 30 for s in ("named", "unnamed") for k in ("gender", "plural")}
    assert all(x["prompt"].split()[0][:1].islower() or x["words"][0].lower() in x["prompt"] for x in items)


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = build()
    check(d)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["stratum"] for x in d["items"]))


if __name__ == "__main__":
    main()
