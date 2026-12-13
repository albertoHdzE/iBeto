"""Code rules for a wrong-auxiliary set (IMPLEMENTATION_REPORT.md §24.4 R1/R2, §25): runs the pack's check on every
prompt of a set and writes which items it fired on. No model, no judge.

    uv run python scripts/aux_code_rules.py --set scripts/dev_de_s3.json --pack PACK [--out .../code_rules.json]
        [--min-wrong 20]

- R1: the check fires on 0 of the items whose group is not "wrong" (a correct sentence: any verdict is false).
- R2: it fires on >= --min-wrong of the "wrong" items, and every correction it writes equals the reference
  sentence (the first single-quoted sentence of the item's `ref`, final punctuation ignored).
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

from ibeto.packs.lookup import aux_errors, check_lines, config, open_pack


def reference(ref: str) -> str:
    m = re.search(r"'([^']+)'", ref)
    if not m:
        raise ValueError(f"no quoted reference sentence in: {ref[:80]}")
    return m.group(1).rstrip(".!?")


def score(items: list[dict], con) -> dict:
    out = []
    for it in items:
        v = aux_errors(con, it["prompt"])
        corr = v[0][1].rstrip(".!?") if v else None
        out.append({"id": it["id"], "group": it["group"], "subgroup": it.get("subgroup"), "fired": bool(v),
                    "correction": corr,
                    "correction_is_reference": bool(v) and corr == reference(it["ref"])})
    return {"items": out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out")
    ap.add_argument("--min-wrong", type=int, default=20)
    a = ap.parse_args()
    items = json.loads(Path(a.set).read_text(encoding="utf-8"))["items"]
    pack = Path(a.pack).expanduser()
    con = open_pack(str(pack))
    checks = config(con).get("checks", [])
    check_lines(con, "")                                   # raises on a withdrawn check
    if not items or not checks:
        print(f"refused: {len(items)} items, checks {checks}")
        sys.exit(2)
    res = score(items, con)
    rows = res["items"]
    right = [r for r in rows if r["group"] != "wrong"]
    wrong = [r for r in rows if r["group"] == "wrong"]
    if not right or not wrong:
        print(f"refused: {len(right)} right, {len(wrong)} wrong items")
        sys.exit(2)
    r1 = sum(r["fired"] for r in right)
    r2 = sum(r["fired"] for r in wrong)
    r2ref = sum(r["correction_is_reference"] for r in wrong)
    summary = {"set": a.set, "set_sha256": hashlib.sha256(Path(a.set).read_bytes()).hexdigest(),
               "pack_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(), "checks": checks,
               "R1_right_fired": r1, "R1_n": len(right), "R1_pass": r1 == 0,
               "R2_wrong_fired": r2, "R2_n": len(wrong), "R2_wrong_correction_is_reference": r2ref,
               "R2_min": a.min_wrong, "R2_pass": r2 >= a.min_wrong and r2ref == r2,
               "counts": dict(sorted(collections.Counter(f"{r['group']}/{r['fired']}" for r in rows).items())),
               **res}
    print(f"R1 fired on {r1}/{len(right)} right items: {'pass' if summary['R1_pass'] else 'FAIL'}")
    print(f"R2 fired on {r2}/{len(wrong)} wrong items, {r2ref}/{r2} corrections = reference: "
          f"{'pass' if summary['R2_pass'] else 'FAIL'}")
    for r in rows:
        if r["fired"] != (r["group"] == "wrong") or (r["fired"] and not r["correction_is_reference"]):
            print(f"  {r['group']}/{r['subgroup']} {r['id']}: fired={r['fired']} -> {r['correction']}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(0 if summary["R1_pass"] and summary["R2_pass"] else 1)


if __name__ == "__main__":
    main()
