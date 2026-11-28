"""Write the behaviour fine-tune's training data (llm-finetuning/PREREGISTRATION.md).

uv run python scripts/make_sft_data.py --pack ~/ibeto-data/packs/de.pack.sqlite --out ~/ibeto-data/sft/de
Writes train.jsonl and valid.jsonl (mlx-lm chat format) and prints the counts.
"""

import argparse
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

from ibeto.finetune.sft_data import build, drop_leaks, leakage, split
from ibeto.packs.lookup import open_pack

ROOT = Path(__file__).resolve().parents[1]


def heldout() -> tuple[set[str], list[str], str]:
    """Held-out words and prompts, from the owner of the question sets."""
    spec = importlib.util.spec_from_file_location("bench", ROOT / "scripts" / "bench_correctness.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    # sets 1-3 and the traps: the quoted words; set 4: its declared words (its prompts also quote
    # non-target words, e.g. "sein" in q_wohnen_sein)
    words = {w.lower() for qs in (b.TRAPS, b.HELDOUT_DE, b.HELDOUT_DE2, b.HELDOUT_DE3)
             for t in qs for w in re.findall(r'"([^"]+)"', t[1])}
    words |= {w.lower() for x in b.HELDOUT_DE4_ITEMS for w in x["words"]}
    return words, [t[1] for t in b.ALL_QUESTIONS], b.APP_SYSTEM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    words, prompts, system = heldout()
    con = open_pack(args.pack)
    raw = build(con, system, words)
    clean = drop_leaks(raw, words, prompts)
    why = Counter(re.sub(r"^\d+: ", "", x) for x in leakage(raw, words, prompts))
    print("leakage reasons (top):", why.most_common(12))
    assert not leakage(clean, words, prompts)
    train, valid = split(clean)
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("valid", valid)):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for e in rows:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"held-out words excluded: {len(words)}; examples built {len(raw)}, dropped for leakage "
          f"{len(raw) - len(clean)}; train {len(train)}, valid {len(valid)}")
    print("by kind:", dict(Counter(e["meta"]["kind"] for e in clean)))
    print("by language:", dict(Counter(e["meta"]["lang"] for e in clean)))


if __name__ == "__main__":
    main()
