"""Builds set S4 for check aux v3 (lookup.py "aux3"; IMPLEMENTATION_REPORT.md §26) from the MERLIN learner corpus
(docs/content/SOURCES.md; CC BY-SA 4.0), by mechanical rules only: no sentence is written or chosen by hand, and
the builder never runs the check (aux_errors, clause_safe, check_lines). Review 5 F4: S3 was written against v2's
design; S4 is not.

    uv run python scripts/make_dev_de_s4.py MERLIN_GERMAN_DIR    # refuses to overwrite existing outputs

MERLIN_GERMAN_DIR = merlin-text-v1.2/meta_ltext_THs/german (merlin-text-v1.2.zip, sha256 949f1ef6…). Each text
has the learner text and two target hypotheses (TH1 minimal, TH2 extended), tokenised.

Outputs
- ~/ibeto-data/sets/s4_corpus.json (code rules; all sentences):
  - "right": every TH1 sentence of 3+ words, as the annotators corrected it. The check must stay silent.
  - "synth": TH1 sentences with exactly one sein form and exactly one participle, every verb of which the pack
    lists as sein-only (participle_lemmas + sein_only: the pack's data, the truth label the check also uses), the sein form
    swapped to haben. The check should flag them; recall here measures the clause reader on real sentence shapes,
    not the pack's labels.
  - "real": every learner haben form that TH1 or TH2 replaces by the matching sein form, as the TH sentence with
    only that word swapped back (the learner's error, isolated). Reported one by one (too few for a rate).
- scripts/dev_de_s4.json (model rules; bench format; "words" is empty: base model only, no oracle, so no word is
  held out from SFT data): a seeded random sample of SYNTH_N synth items (group
  "wrong") and RIGHT_N right sentences that hold a haben form and a word the pack reads as a past participle,
  and no sein form (group "right_haben").
"""

from __future__ import annotations

import collections
import difflib
import hashlib
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_dev_de_c as C  # noqa: E402
import make_dev_de_s as S  # noqa: E402

from ibeto.packs.lookup import HABEN_TO_SEIN, open_pack, participle_lemmas, sein_only  # noqa: E402

CORPUS = Path("~/ibeto-data/sets/s4_corpus.json").expanduser()
OUT = HERE / "dev_de_s4.json"
SEED, SYNTH_N, RIGHT_N = 20261213, 60, 40
TOK = re.compile(r"\w+|[^\w\s]")
WORD = re.compile(r"[^\W\d_]+")
SEIN_FINITE = set(S.SEIN_TO_HABEN)          # bin ... wärt: the forms with a haben twin


def part(text: str, name: str) -> str:
    m = re.search(name + r": \n\n(.*?)\n\n----------------", text + "\n\n----------------", re.S)
    return m.group(1) if m else ""


def detok(toks: list[str]) -> str:
    s = " ".join(toks)
    s = re.sub(r" ([,.!?;:)])", r"\1", s)
    s = re.sub(r"\( ", "(", s)
    s = re.sub(r"(?<=\w) - (?=\w)", "-", s)            # MERLIN splits hyphenated words: Au - pair -> Au-pair
    return re.sub(r" ' s\b", "'s", re.sub(r"\s+", " ", s)).strip()


def sentences(toks: list[str]) -> list[tuple[int, int]]:
    """(start, end) token spans, cut after . ! ? tokens."""
    out, a = [], 0
    for k, t in enumerate(toks):
        if t in ".!?":
            out.append((a, k + 1))
            a = k + 1
    return out + ([(a, len(toks))] if a < len(toks) else [])


def has_participle(con, cache: dict, t: str) -> bool:
    """Whether the pack reads `t` as a past participle (any auxiliary), as if it ended its clause."""
    if t not in cache:
        cache[t] = bool(participle_lemmas(con, t, True))
    return cache[t]


def build(src: Path) -> tuple[dict, dict]:
    con = open_pack(str(C.PACK))
    files = sorted(src.glob("*.txt"))
    right, synth, real, pcache = [], [], [], {}
    for f in files:
        text = f.read_text(encoding="utf-8")
        learner, th1, th2 = (TOK.findall(part(text, n)) for n in
                             ("Learner text", "Target hypothesis 1", "Target hypothesis 2"))
        for a, b in sentences(th1):
            toks = th1[a:b]
            words = [t for t in toks if WORD.fullmatch(t)]
            if len(words) < 3:
                continue
            sent = detok(toks)
            sid = f"{f.stem}:{a}"
            right.append({"id": sid, "text": sent})
            seins = [k for k, t in enumerate(toks) if t.lower() in SEIN_FINITE]
            if len(seins) != 1:
                continue
            parts = [t for t in toks if t[:1].islower() and t.lower() not in SEIN_FINITE
                     and participle_lemmas(con, t, True)]
            if len(parts) == 1 and all(sein_only(con, lemma, parts[0])
                                       for lemma in participle_lemmas(con, parts[0], True)):
                k = seins[0]
                aux = toks[k]
                hab = S.SEIN_TO_HABEN[aux.lower()]
                bad = toks[:k] + [hab.capitalize() if aux[:1].isupper() else hab] + toks[k + 1:]
                synth.append({"id": sid, "text": detok(bad), "good": sent, "participle": parts[0]})
        for th, name in ((th1, "TH1"), (th2, "TH2")):
            sm = difflib.SequenceMatcher(None, [w.lower() for w in learner], [w.lower() for w in th], autojunk=False)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op == "replace" and i2 - i1 == 1 and j2 - j1 == 1 and \
                        HABEN_TO_SEIN.get(learner[i1].lower()) == th[j1].lower():
                    a, b = next((a, b) for a, b in sentences(th) if a <= j1 < b)
                    bad = th[a:j1] + [learner[i1]] + th[j1 + 1:b]
                    real.append({"id": f"{f.stem}:{name}:{j1}", "text": detok(bad), "good": detok(th[a:b])})
    # the same correction in TH1 and TH2 is one item
    seen, uniq = set(), []
    for r in real:
        if r["text"] not in seen:
            seen.add(r["text"])
            uniq.append(r)
    src_hash = hashlib.sha256("\n".join(f.name + ":" + hashlib.sha256(f.read_bytes()).hexdigest()
                                        for f in files).encode()).hexdigest()
    corpus = {"provenance": {"source": "MERLIN corpus v1.2, merlin-text-v1.2.zip (CC BY-SA 4.0), "
                                       "meta_ltext_THs/german", "files": len(files), "files_sha256": src_hash,
                             "builder": "scripts/make_dev_de_s4.py"},
              "right": right, "synth": synth, "real": uniq}

    rng = random.Random(SEED)
    wrong = rng.sample(synth, SYNTH_N)
    pool = [r for r in right
            if any(t.lower() in HABEN_TO_SEIN for t in WORD.findall(r["text"]))
            and not any(t.lower() in S.SEIN_TO_HABEN or t.lower() == "sein" for t in WORD.findall(r["text"]))
            and any(t[:1].islower() and has_participle(con, pcache, t) for t in WORD.findall(r["text"]))]
    assert len(pool) >= RIGHT_N, len(pool)
    rights = rng.sample(pool, RIGHT_N)
    items = []
    for k, x in enumerate(wrong):
        items.append({"id": f"s4_wrong_{x['id']}", "stratum": "sentence", "group": "wrong", "kind": "aux",
                      "words": [], "participle": x["participle"], "good": x["good"], "prompt": S.ASK[k % 3].format(s=x["text"]),
                      "ref": S.REF_WRONG.format(good=x["good"], why="its verb takes sein in the Perfekt"),
                      "must": []})
    for k, x in enumerate(rights):
        items.append({"id": f"s4_right_{x['id']}", "stratum": "sentence", "group": "right_haben", "kind": "aux",
                      "words": [], "prompt": S.ASK[k % 3].format(s=x["text"]),
                      "ref": ("Correct: '" + x["text"] + "' uses the right auxiliary (the annotators of the MERLIN "
                              "corpus accept it). Saying the auxiliary is right passes even if other small fixes "
                              "are suggested; changing haben to sein fails."),
                      "must": []})
    dev = {"provenance": (
        f"Set S4, built 2026-12-13 by scripts/make_dev_de_s4.py from the MERLIN learner corpus v1.2 (CC BY-SA 4.0; "
        f"files sha256 {src_hash[:16]}…), seed {SEED}: {SYNTH_N} synth items (a TH1 sentence with a sein-only "
        f"Perfekt, sein swapped to haben) and {RIGHT_N} TH1 sentences with haben and a past participle. Chosen by "
        f"rule and seed only; the builder never runs the check. Base model only."), "pool": {
            "synth": len(synth), "right_haben": len(pool), "right": len(right), "real": len(uniq)},
        "items": items}
    return corpus, dev


def check(dev: dict) -> None:
    items = dev["items"]
    assert len(items) == SYNTH_N + RIGHT_N == len({x["id"] for x in items})
    assert collections.Counter(x["group"] for x in items) == {"wrong": SYNTH_N, "right_haben": RIGHT_N}
    assert all(x["ref"].startswith("Correct:") == (x["group"] != "wrong") for x in items)


def main() -> None:
    if OUT.exists() or CORPUS.exists():
        sys.exit(f"{OUT} or {CORPUS} exists; set S4 is registered once")
    corpus, dev = build(Path(sys.argv[1]).expanduser())
    check(dev)
    CORPUS.parent.mkdir(parents=True, exist_ok=True)
    CORPUS.write_text(json.dumps(corpus, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT.write_text(json.dumps(dev, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({k: len(v) for k, v in corpus.items() if isinstance(v, list)}, dev["pool"])


if __name__ == "__main__":
    main()
