"""Code rules for a wrong-auxiliary set (IMPLEMENTATION_REPORT.md §24.4 R1/R2, §25): runs the pack's check on every
prompt of a set and writes which items it fired on. No model, no judge.

    uv run python scripts/aux_code_rules.py --set scripts/dev_de_s3.json --pack PACK [--out .../code_rules.json]
        [--min-wrong 20]
    uv run python scripts/aux_code_rules.py --corpus ~/ibeto-data/sets/s4_corpus.json --pack PACK --min-wrong 0 ...
    ... --pack AUX3_PACK --reply-pack AUX4_PACK     # + §27 V1: v4 replies exactly where v3 gives a verdict

--corpus (set S4, §26): the MERLIN corpus file of make_dev_de_s4.py; its "right" sentences count as right items,
"synth" as wrong, and "real" (learner errors, too few for a rate) are listed apart and enter neither rule.
Every item records whether the clause reader (lookup.clause_safe) was reached, so a count of false verdicts
comes with the number of sentences that could have produced one (Review 5 F3).

- R1: the check fires on 0 of the items whose group is not "wrong" (a correct sentence: any verdict is false).
- R2: it fires on >= --min-wrong of the "wrong" items, and every correction it writes equals the reference
  sentence (the first single-quoted sentence of the item's `ref`, final punctuation ignored).
--reply-pack (§27 V1, §27.4 W1): a pack with check aux5. Each item also records whether its verdict_reply is non-empty, holds
"Write {sein form} instead of {haben form}." for each flagged segment, and (where nothing fires) whether its grounding equals --pack's byte for byte; V1 holds
when every item agrees.
The check is the one the pack enables (lookup.check_lines refuses a withdrawn one). Exits 2 on an empty set or a
pack without a check, 1 when a rule fails, 0 when both hold. (§24.5's code_rules.json was computed before this
script existed; rerunning it with --set scripts/dev_de_s2.json on the v1 pack needs lookup.py at 963acee.)
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

from ibeto.packs import lookup as L
from ibeto.packs.lookup import aux_errors, check_lines, config, grounding, open_pack, verdict_reply


def reference(ref: str) -> str:
    m = re.search(r"'([^']+)'", ref)
    if not m:
        raise ValueError(f"no quoted reference sentence in: {ref[:80]}")
    return m.group(1).rstrip(".!?")


def corpus_items(corpus: dict) -> list[dict]:
    """Set S4's corpus as items: the sentence itself is the learner's message."""
    return ([{"id": x["id"], "group": "right", "prompt": x["text"], "good": x["text"]} for x in corpus["right"]]
            + [{"id": x["id"], "group": "wrong", "prompt": x["text"], "good": x["good"]} for x in corpus["synth"]]
            + [{"id": x["id"], "group": "real", "prompt": x["text"], "good": x["good"]} for x in corpus["real"]])


def score(items: list[dict], con, reply_con=None) -> dict:
    out, reached = [], []
    real_clause_safe = L.clause_safe

    def counting(*args, **kw):                 # aux_errors calls the module's clause_safe: count, do not alter
        reached.append(1)
        return real_clause_safe(*args, **kw)

    L.clause_safe = counting
    try:
        for it in items:
            reached.clear()
            v = aux_errors(con, it["prompt"])
            corr = v[0][1].rstrip(".!?") if v else None
            good = it["good"].rstrip(".!?") if "good" in it else reference(it["ref"])
            row = {"id": it["id"], "group": it["group"], "subgroup": it.get("subgroup"), "fired": bool(v),
                   "reached_clause_reader": bool(reached), "correction": corr,
                   "correction_is_reference": bool(v) and corr == good}
            if reply_con is not None:
                rep = verdict_reply(reply_con, it["prompt"])
                row["v1_same"] = (bool(rep) == bool(v) and all(f"Write {s} instead of {h}." in rep for _, _, h, s in L._aux_errors(con, it["prompt"])) and
                                  (bool(v) or grounding(reply_con, it["prompt"]) == grounding(con, it["prompt"])))
            out.append(row)
    finally:
        L.clause_safe = real_clause_safe
    return {"items": out}


def main() -> None:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--set")
    src.add_argument("--corpus")
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out")
    ap.add_argument("--min-wrong", type=int, default=20)
    ap.add_argument("--reply-pack", help="§27.4 W1: a pack with check aux5, compared item by item with --pack")
    a = ap.parse_args()
    path = Path(a.set or a.corpus).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    items = corpus_items(data) if a.corpus else data["items"]
    pack = Path(a.pack).expanduser()
    con = open_pack(str(pack))
    checks = config(con).get("checks", [])
    check_lines(con, "")                                   # raises on a withdrawn check
    if not items or not checks:
        print(f"refused: {len(items)} items, checks {checks}")
        sys.exit(2)
    reply_con = None
    if a.reply_pack:
        reply_con = open_pack(str(Path(a.reply_pack).expanduser()))
        if "aux5" not in config(reply_con).get("checks", []):
            print(f"refused: --reply-pack enables {config(reply_con).get('checks')}, not aux5")
            sys.exit(2)
    res = score(items, con, reply_con)
    rows = res["items"]
    right = [r for r in rows if r["group"] not in ("wrong", "real")]
    real = [r for r in rows if r["group"] == "real"]
    wrong = [r for r in rows if r["group"] == "wrong"]
    if not right or not wrong:
        print(f"refused: {len(right)} right, {len(wrong)} wrong items")
        sys.exit(2)
    r1 = sum(r["fired"] for r in right)
    r2 = sum(r["fired"] for r in wrong)
    r2ref = sum(r["correction_is_reference"] for r in wrong)
    summary = {"set": str(path), "set_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
               "pack_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(), "checks": checks,
               "R1_right_fired": r1, "R1_n": len(right), "R1_pass": r1 == 0,
               "R1_right_reached_clause_reader": sum(r["reached_clause_reader"] for r in right),
               "R2_wrong_reached_clause_reader": sum(r["reached_clause_reader"] for r in wrong),
               "real_fired": sum(r["fired"] for r in real), "real_n": len(real),
               "R2_wrong_fired": r2, "R2_n": len(wrong), "R2_wrong_correction_is_reference": r2ref,
               "R2_min": a.min_wrong, "R2_pass": r2 >= a.min_wrong and r2ref == r2,
               "counts": dict(sorted(collections.Counter(f"{r['group']}/{r['fired']}" for r in rows).items())),
               **({"V1_reply_pack_sha256": hashlib.sha256(Path(a.reply_pack).expanduser().read_bytes()).hexdigest(),
                   "V1_same": sum(r["v1_same"] for r in rows), "V1_n": len(rows),
                   "V1_pass": all(r["v1_same"] for r in rows)} if reply_con is not None else {}),
               **res}
    print(f"R1 fired on {r1}/{len(right)} right items: {'pass' if summary['R1_pass'] else 'FAIL'}")
    print(f"R2 fired on {r2}/{len(wrong)} wrong items, {r2ref}/{r2} corrections = reference: "
          f"{'pass' if summary['R2_pass'] else 'FAIL'}")
    print(f"clause reader reached by {summary['R1_right_reached_clause_reader']}/{len(right)} right and "
          f"{summary['R2_wrong_reached_clause_reader']}/{len(wrong)} wrong items; real: fired on "
          f"{summary['real_fired']}/{len(real)}")
    if reply_con is not None:
        print(f"V1 v4 reply agrees with v3 on {summary['V1_same']}/{len(rows)} items: "
              f"{'pass' if summary['V1_pass'] else 'FAIL'}")
    for r in rows:
        if r["group"] == "real" or r["fired"] != (r["group"] == "wrong") or (r["fired"] and not r["correction_is_reference"]):
            print(f"  {r['group']}/{r['subgroup']} {r['id']}: fired={r['fired']} -> {r['correction']}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(0 if summary["R1_pass"] and summary["R2_pass"] and summary.get("V1_pass", True) else 1)


if __name__ == "__main__":
    main()
