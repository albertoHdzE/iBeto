"""Snapshot what the language pack retrieves for every German benchmark question.

Writes llm-evaluation/data/grounding_snapshot.json: for each question id, the words picked,
the entries found (word, pos, gender, key facts), the grammar note chosen, false friends,
and the full grounding text the model saw. Records the pack's sha256, so the snapshot can be
re-derived from the published pack (GitHub release pack-de-v1).

    uv run python scripts/snapshot_grounding.py ~/ibeto-data/packs/de.pack.sqlite
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from ibeto.eval.runs import EVAL_DATA, sha256
from ibeto.packs.lookup import (config, current, false_friends, grounding, lookup, notes_for,
                                open_pack, pick_words)

HERE = Path(__file__).resolve().parent


def main(pack_path: str) -> None:
    spec = importlib.util.spec_from_file_location("bench", HERE / "bench_correctness.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    con = open_pack(pack_path)
    old = set(config(con)["old_tags"])
    out = {"pack_sha256": sha256(Path(pack_path)), "questions": {}}
    for tid, prompt, *_ in bench.TRAPS + bench.HELDOUT_DE + bench.HELDOUT_DE2 + bench.HELDOUT_DE3:
        if not tid.endswith("_de"):
            continue
        words = pick_words(con, prompt)
        entries = [{"query": w, "word": f.word, "pos": f.pos, "gender": f.gender,
                    "grammar": f.grammar, "rank": f.rank, "via_form": f.via_form,
                    "senses": [g for g, _ in f.senses]}
                   for w in words for f in current(lookup(con, w), old)]
        notes = [{"note_id": r["note_id"], "heading": r["heading"], "score": round(r["score"], 3)}
                 for r in notes_for(con, prompt)]
        out["questions"][tid] = {"prompt": prompt, "picked": words, "entries": entries,
                                 "notes": notes, "false_friends": false_friends(con, words),
                                 "grounding": grounding(con, prompt), "ref": bench.REF[tid]}
    EVAL_DATA.mkdir(parents=True, exist_ok=True)
    dest = EVAL_DATA / "grounding_snapshot.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{dest}: {len(out['questions'])} questions, pack {out['pack_sha256'][:12]}")


if __name__ == "__main__":
    main(sys.argv[1])
