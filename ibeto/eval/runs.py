"""Read stored benchmark runs (scripts/bench_correctness.py --out JSON) as flat rows.

A run file maps a model id (or a variant name) to {"traps": {qid: {"answers": [...],
"judge": [[verdict, raw], ...], "judged": int}}, "judge_model": ..., ...}.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "docs" / "research" / "data"
EVAL_DATA = REPO / "llm-evaluation" / "data"
FT_DATA = REPO / "llm-finetuning" / "data"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rows(path: Path, key: str) -> list[dict]:
    """One row per sampled answer: run, qid, sample index, answer, judge verdict (1/0/None)."""
    run = load(path)[key]
    out = []
    for qid, t in run["traps"].items():
        verdicts = t.get("judge") or [None] * len(t["answers"])
        for i, (a, v) in enumerate(zip(t["answers"], verdicts, strict=True)):
            verdict = None if v is None else {"PASS": 1, "FAIL": 0}.get(v[0])
            out.append({"run": key, "qid": qid, "sample": i, "answer": a.strip(),
                        "judge": verdict})
    return out


def load_bench():
    """The question sets, references and judge controls (owner: scripts/bench_correctness.py)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("bench_correctness",
                                                  REPO / "scripts" / "bench_correctness.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
