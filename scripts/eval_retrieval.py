"""Retrieval before/after: the same questions grounded by two packs (e.g. the published pack, v1
behaviour, and its migrated copy, v2). Development diagnostics only: constructed prompts plus
the SPENT German sets (traps, held-out 1-4). Set 5 does not exist and must not be run here.

    uv run python scripts/eval_retrieval.py --before ~/ibeto-data/packs/de.pack.sqlite \
        --after /tmp/de.pack.v2.sqlite [--out docs/research/data/retrieval_v2_dev.json] [--quiet]

Metrics per question (targets: set 4's declared `words`; the quoted words of sets 1-3 and the
traps; the constructed prompts' `targets`):
  target recall   share of target entries whose headword line is in the grounding;
  other entries   rendered entries that are neither a target nor its lemma. A DISTRACTOR PROXY:
                  relevance was not labelled, so an extra entry may be useful (a second noun in
                  the learner's sentence) or noise ('hand' in "on the other hand");
  chars           length of the grounding block (prompt cost);
  ms              wall time of grounding() (lookup cost, this machine).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from pathlib import Path

from ibeto.eval.runs import DATA, load_bench, sha256
from ibeto.packs.lookup import config, grounding, open_pack

ROOT = Path(__file__).resolve().parents[1]
_HEAD = re.compile(r"^(?!Grammar note)(\S[^\n]*?) — [a-z]", re.M)   # entry headword lines


def questions() -> list[dict]:
    bench = load_bench()
    out = []
    for x in json.loads((ROOT / "scripts" / "retrieval_dev_prompts.json").read_text())["items"]:
        out.append({"set": "constructed", "id": x["id"], "prompt": x["prompt"], "targets": x["targets"]})
    for name in ("traps", "heldout_de", "heldout_de2", "heldout_de3"):
        for tid, prompt, *_ in bench.SETS[name]:
            if tid.endswith("_de"):
                out.append({"set": name, "id": tid, "prompt": prompt,
                            "targets": re.findall(r'"([^"]+)"', prompt)})
    for name, items in (("heldout_de4", bench.HELDOUT_DE4_ITEMS), ("dev_de_b", bench.DEV_DE_B_ITEMS)):
        for x in items:
            out.append({"set": f"{name}/{x['stratum']}", "id": x["id"], "prompt": x["prompt"],
                        "targets": x["words"]})
    return out


def measure(con, q: dict) -> dict:
    t0 = time.perf_counter()
    g = grounding(con, q["prompt"])
    ms = (time.perf_counter() - t0) * 1000
    heads = _HEAD.findall(g)
    hit = [t for t in q["targets"] if t in heads]
    # an entry reached through a form-of link renders as the lemma with "[form = ... of lemma]"
    others = [h for h in heads if h not in q["targets"]]
    return {"recall": len(hit) / len(q["targets"]) if q["targets"] else None,
            "all_targets": len(hit) == len(q["targets"]), "entries": len(heads),
            "other_entries": len(others), "others": others, "chars": len(g), "ms": ms}


def summary(rows: list[dict]) -> dict:
    with_t = [r for r in rows if r["recall"] is not None]
    return {"questions": len(rows),
            "target_recall_mean": statistics.mean(r["recall"] for r in with_t) if with_t else None,
            "all_targets_found": sum(r["all_targets"] for r in with_t), "with_targets": len(with_t),
            "no_target_prompts_with_entries": sum(r["entries"] > 0 for r in rows if r["recall"] is None),
            "other_entries_mean": statistics.mean(r["other_entries"] for r in rows),
            "chars_mean": statistics.mean(r["chars"] for r in rows),
            "chars_max": max(r["chars"] for r in rows),
            "ms_median": statistics.median(r["ms"] for r in rows),
            "ms_max": max(r["ms"] for r in rows)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", default=str(DATA / "retrieval_v2_dev.json"))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    qs = questions()
    packs = {"before": Path(a.before).expanduser(), "after": Path(a.after).expanduser()}
    res = {"packs": {k: {"path": p.name, "sha256": sha256(p)} for k, p in packs.items()},
           "label": "development diagnostics on constructed prompts and SPENT sets; not a held-out result",
           "per_question": {}, "summary": {}}
    for k, p in packs.items():
        con = open_pack(str(p))
        res["packs"][k]["retrieval"] = config(con).get("retrieval", 1)
        for _ in range(2):          # warm the page cache, then measure
            rows = {q["id"]: measure(con, q) for q in qs}
        for q in qs:
            res["per_question"].setdefault(q["id"], {"set": q["set"], "prompt": q["prompt"],
                                                     "targets": q["targets"]})[k] = rows[q["id"]]
        groups = sorted({q["set"] for q in qs})
        res["summary"][k] = {g: summary([rows[q["id"]] for q in qs if q["set"] == g]) for g in groups}
        res["summary"][k]["ALL"] = summary(list(rows.values()))
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"-> {a.out}")
    print(f"{'set':24} {'':6} {'recall':>7} {'all/n':>8} {'other':>6} {'chars':>7} {'ms med':>7}")
    for g in res["summary"]["before"]:
        for k in ("before", "after"):
            s = res["summary"][k][g]
            rec = "-" if s["target_recall_mean"] is None else f"{s['target_recall_mean']:.3f}"
            print(f"{g:24} {k:6} {rec:>7} {s['all_targets_found']:>3}/{s['with_targets']:<4} "
                  f"{s['other_entries_mean']:>6.2f} {s['chars_mean']:>7.0f} {s['ms_median']:>7.2f}")
    if not a.quiet:
        for qid, r in res["per_question"].items():
            if r["before"]["all_targets"] != r["after"]["all_targets"] or r["after"]["others"]:
                print(f"  {qid:22} {r['before']['all_targets']!s:5} -> {r['after']['all_targets']!s:5} "
                      f"others {r['after']['others']}")


if __name__ == "__main__":
    main()
