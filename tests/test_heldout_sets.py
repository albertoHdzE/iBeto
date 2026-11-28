"""Held-out set 4 is pre-registered (llm-finetuning/PREREGISTRATION.md): guard its shape."""

import importlib.util
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _bench():
    spec = importlib.util.spec_from_file_location("bench", ROOT / "scripts" / "bench_correctness.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    return bench


def test_heldout_de4_shape():
    b = _bench()
    items = b.HELDOUT_DE4_ITEMS
    assert len(items) == 112
    assert Counter(x["stratum"] for x in items) == {s: 28 for s in ("quoted", "unquoted", "german", "sentence")}
    assert sum(x["kind"] == "correct" for x in items) == 5
    assert all(x["words"] and x["ref"] and x["prompt"] for x in items)
    assert all(b.REF[x["id"]] == x["ref"] for x in items)


def test_heldout_de4_words_are_new():
    """Word questions must not reuse a word quoted in sets 1-3 (sentences may reuse prepositions)."""
    b = _bench()
    old = {w.lower() for t in b.TRAPS + b.HELDOUT_DE + b.HELDOUT_DE2 + b.HELDOUT_DE3
           for w in re.findall(r'"([^"]+)"', t[1])}
    reused = [x["id"] for x in b.HELDOUT_DE4_ITEMS if x["stratum"] != "sentence"
              and any(w.lower() in old for w in x["words"])]
    assert reused == []
