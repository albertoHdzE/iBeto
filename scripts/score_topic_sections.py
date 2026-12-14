# §29.3: topic-question section choice vs the labels (docs/research/data/stage29).
# Usage: .venv/bin/python scripts/score_topic_sections.py PACK
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ibeto.packs import lookup  # noqa: E402

LABELS = Path(__file__).resolve().parents[1] / "docs/research/data/stage29/topic_section_labels.json"

con = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
items = json.loads(LABELS.read_text(encoding="utf-8"))["items"]
if not items:
    sys.exit("no labelled items")   # refuse an empty denominator
hit: dict[str, list[bool]] = {}
for it in items:
    spans = lookup.topic_spans(con, it["q"])
    rows = lookup.notes_for(con, it["q"], None, spans) if spans else []
    sent = [f"{r['note_id']}#{r['ord']}" for r in rows]
    ok = set(sent) >= set(it["ok"]) if it.get("all") else bool(set(sent) & set(it["ok"]))
    hit.setdefault(it["set"], []).append(ok)
    print("OK  " if ok else "MISS", it["q"], sent, sum(len(r["body"]) for r in rows))
print({k: f"{sum(v)}/{len(v)}" for k, v in hit.items()})
