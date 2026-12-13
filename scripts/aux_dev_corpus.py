"""Development corpus for the wrong-auxiliary check (IMPLEMENTATION_REPORT.md §24, §25): Wiktionary example
sentences (kaikki.org extract, registered in docs/content/SOURCES.md), used while checks v1 and v2 were designed.
SPENT for v1 and v2: it is not a test of either, only a record of what they were tuned on.

    uv run python scripts/aux_dev_corpus.py --pack ~/ibeto-data/packs/de.pack.v2f2.sqlite [--out ...summary.json]

- negative: every example (<= 200 chars) with a haben form. They are published, mostly edited sentences, so a
  verdict on one is a candidate FALSE verdict (each one is listed for a German check).
- positive: every one-line example with exactly one indicative sein form and only participles of sein-only verbs
  (by the pack and v1's participle reader), turned into an error by swapping that sein form for its haben form.
  A catch is a verdict whose correction is part of the original sentence. The cases are selected with v1's own
  participle reader, which favours v1's recall.
- v0 (withdrawn, commit 289fa0a) runs on the same cases as the negative control: it must fire on the negative
  corpus, or the corpus could not show a false verdict at all. v1 (withdrawn, commit 963acee) runs beside it
  for comparison; "current" is the check in ibeto/packs/lookup.py.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ibeto.packs import lookup as cur

ROOT = Path(__file__).resolve().parents[1]
KAIKKI = Path("~/ibeto-data/raw/kaikki/German.jsonl").expanduser()
WITHDRAWN = {"v0": "289fa0a", "v1": "963acee"}
SEIN_IND = {"bin", "bist", "ist", "sind", "seid", "war", "warst", "waren", "wart"}


def load_withdrawn(name: str):
    """lookup.py as of a withdrawn check's commit, imported as its own module."""
    src = subprocess.run(["git", "-C", str(ROOT), "show", f"{WITHDRAWN[name]}:ibeto/packs/lookup.py"],
                         check=True, capture_output=True, text=True).stdout
    f = Path(tempfile.mkdtemp()) / f"lookup_{name}.py"
    f.write_text(src, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(f"lookup_{name}", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"lookup_{name}"] = mod
    spec.loader.exec_module(mod)
    return mod


def examples() -> list[str]:
    out, seen = [], set()
    with KAIKKI.open(encoding="utf-8") as f:
        for line in f:
            if '"examples"' not in line:
                continue
            for s in json.loads(line).get("senses", []):
                for ex in s.get("examples", []):
                    t = (ex.get("text") or "").strip()
                    if t and t not in seen and len(t) <= 200:
                        seen.add(t)
                        out.append(t)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    mods = {name: load_withdrawn(name) for name in WITHDRAWN} | {"current": cur}
    cons = {name: m.open_pack(a.pack) for name, m in mods.items()}
    c1 = cons["current"]
    v1 = cur
    xs = examples()
    haben = {h for h in v1.HABEN_TO_SEIN}
    neg = [t for t in xs if {w.lower() for w in re.findall(r"\w+", t)} & haben]
    s2h = {v: k for k, v in v1.HABEN_TO_SEIN.items() if k[:2] == "ha"}
    pos = []
    for t in xs:
        if "\n" in t:
            continue
        toks = re.findall(r"\w+", t)
        aux = [w for w in toks if w.lower() in SEIN_IND]
        if len(aux) != 1:
            continue
        parts = [w for w in toks if w[:1].islower() and v1.participle_lemmas(c1, w, True)]
        if not parts or not all(v1.perfekt_aux(c1, lem, w) == "sein" for w in parts
                                for lem in v1.participle_lemmas(c1, w, True)):
            continue
        if toks[-1] not in parts and not any(re.search(rf"\b{p}\s*[,.!?]", t) for p in parts):
            continue                                   # a participle must end a clause
        h = s2h[aux[0].lower()]
        pos.append((t, re.sub(rf"\b{aux[0]}\b", h.capitalize() if aux[0][:1].isupper() else h, t, count=1)))
    if not neg or not pos:
        raise SystemExit(f"empty corpus: {len(neg)} negative, {len(pos)} positive")
    res = {"pack": a.pack, "withdrawn_commits": WITHDRAWN, "n_examples": len(xs), "negative": {}, "positive": {}}
    for name, mod in mods.items():
        con = cons[name]
        fired = [{"text": t, "verdict": mod.aux_errors(con, t)} for t in neg]
        fired = [f for f in fired if f["verdict"]]
        caught = [w for t, w in pos if any(f.rstrip(".!?") in t for _, f in mod.aux_errors(con, w))]
        wrong = [w for t, w in pos if mod.aux_errors(con, w) and w not in caught]
        res["negative"][name] = {"n": len(neg), "fired": len(fired), "fired_on": fired}
        res["positive"][name] = {"n": len(pos), "caught": len(caught), "other_correction": len(wrong),
                                 "other_correction_on": wrong}
        print(f"{name}: false verdicts {len(fired)}/{len(neg)}; caught {len(caught)}/{len(pos)}, "
              f"other correction {len(wrong)}")
    if res["negative"]["v0"]["fired"] == 0:
        raise SystemExit("negative control failed: v0 fired on no sentence, the corpus cannot show a false verdict")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
