"""Input for the phone bench (mobile/bench): the Mac run's own questions and passages, so answers can be compared.

    uv run python scripts/make_phone_pdf_bench.py ANSWERS.json LLM_FILE OUT.json

A Mac run with a reranker is timed with it on the phone too: 10, 20 and 40 candidates, then all of them before each answer.
"""
import json
import sys
import uuid
from pathlib import Path

from bench_pdf_chat import DATA

from ibeto.pdf.chat import Hit, messages, read_pdf
from ibeto.pdf.models import PREFIX

src, llm, out = sys.argv[1:]
run = json.loads(Path(src).read_text())
q, d = PREFIX["embeddinggemma"]
items = [{"id": r["id"], "question": r["question"],
          "candidates": r.get("candidates", []), "messages": messages(r["question"], [Hit(p, t, 0) for p, t in zip(r["pages"], r["passages"], strict=True)],
                               r["language"])} for r in run["rows"][::3]]  # 15 of 45, across documents and languages
chunks = [d + c.text for c in read_pdf(DATA / "pdfs/en.pdf", 6)][:30]
Path(out).write_text(json.dumps({"runId": str(uuid.uuid4()), "llm": llm, "embed": run["embed"], "queryPrefix": q,
                                 "rerank": run.get("rerank"), "pools": [10, 20, 40],
                                 "chunks": chunks, "items": items}, ensure_ascii=False))
print(len(items), "questions,", len(chunks), "chunks")
