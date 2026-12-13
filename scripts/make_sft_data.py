"""Write the behaviour fine-tune's training data (llm-finetuning/PREREGISTRATION.md).

uv run python scripts/make_sft_data.py --pack <pack.sqlite> --out <new dir> [--coverage quality|smoke]

Always writes <out>/build_report.json: provenance (pack sha256 and retrieval version, coverage
spec, commit), the ledger of attempted / retained / rejected examples with stage and reason, and
the coverage check AFTER all filters, separately for train and validation. train.jsonl and
valid.jsonl are written only if the coverage check passes; otherwise the build exits 1 with the
failing cells. It never overwrites existing data (data v1 is in ~/ibeto-data/sft/de, frozen).
"""

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from ibeto.finetune import coverage
from ibeto.finetune.sft_data import Ledger, build, cell, drop_leaks, leakage, split
from ibeto.packs.lookup import config, open_pack

ROOT = Path(__file__).resolve().parents[1]


def heldout() -> tuple[set[str], list[str], str]:
    """Held-out words and prompts, from the owner of the question sets."""
    spec = importlib.util.spec_from_file_location("bench", ROOT / "scripts" / "bench_correctness.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    # sets 1-3 and the traps: the quoted words; set 4 and dev_de_b: their declared words (its prompts also quote
    # non-target words, e.g. "sein" in q_wohnen_sein)
    words = {w.lower() for qs in (b.TRAPS, b.HELDOUT_DE, b.HELDOUT_DE2, b.HELDOUT_DE3)
             for t in qs for w in re.findall(r'"([^"]+)"', t[1])}
    # set 4 + the dev sets. Sets H, F, S, S2 and S3 are excluded: they are base-model only and were built WITHOUT
    # excluding ft1 tokens, so they can never evaluate a model trained on this data (IMPLEMENTATION_REPORT §18,
    # §21, §22, §24, §25)
    base_only = b.DEV_DE_H_ITEMS + b.DEV_DE_F_ITEMS + b.DEV_DE_S_ITEMS + b.DEV_DE_S2_ITEMS + b.DEV_DE_S3_ITEMS
    words |= {w.lower() for x in b.WORD_ITEMS if x not in base_only for w in x["words"]}
    return words, [t[1] for t in b.ALL_QUESTIONS], b.APP_SYSTEM


def run(con, system: str, heldout_words: set[str], prompts: list[str], level: str, **kw) -> dict:
    """Build, filter, split and check; returns everything the CLI writes (tests call this)."""
    words = heldout_words
    ledger = Ledger()
    raw = build(con, system, words, ledger=ledger, **kw)
    clean = drop_leaks(raw, words, prompts, ledger)
    if leakage(clean, words, prompts):      # not an assert: must also hold under python -O
        raise RuntimeError("leakage remains after the filter")
    train, valid = split(clean)
    for name, rows in (("train", train), ("valid", valid)):
        for e in rows:
            ledger.retained[f"{name}:{cell(e['meta'])}"] += 1
    rep = ledger.report()
    if rep["unreconciled"]:
        raise RuntimeError(f"ledger does not reconcile: {rep['unreconciled']}")
    return {"train": train, "valid": valid, "ledger": rep,
            "coverage": coverage.check(train, valid, level),
            "leakage_reasons": Counter(re.sub(r"^\d+: ", "", x) for x in leakage(raw, words, prompts)).most_common(12)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--coverage", choices=sorted(coverage.LEVELS), default="quality")
    args = ap.parse_args()
    out = Path(args.out).expanduser()
    if (out / "train.jsonl").exists() or (out / "valid.jsonl").exists():
        print(f"refusing to overwrite data in {out}", file=sys.stderr)
        return 2
    words, prompts, system = heldout()
    pack = Path(args.pack).expanduser()
    con = open_pack(str(pack))
    res = run(con, system, words, prompts, args.coverage)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT).stdout)
    report = {"provenance": {"pack": pack.name, "pack_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
                             "retrieval": config(con).get("retrieval", 1), "coverage_spec": coverage.SPEC_VERSION,
                             "commit": commit, "worktree_dirty": dirty, "heldout_words": len(words),
                             "review_status": "unreviewed: needs German human review before training"},
              "counts": {"train": len(res["train"]), "valid": len(res["valid"])},
              "coverage": res["coverage"], "ledger": res["ledger"], "leakage_reasons": res["leakage_reasons"]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(coverage.explain(res["coverage"]))
    print(f"train {len(res['train'])}, valid {len(res['valid'])}; report -> {out / 'build_report.json'}")
    if not res["coverage"]["ok"]:
        print("NOT WRITTEN: the coverage specification is not met (see the failing cells above).")
        return 1
    for name in ("train", "valid"):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for e in res[name]:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
