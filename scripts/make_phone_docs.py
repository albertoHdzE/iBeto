"""Documents for trying PDF chat by hand in the PDF bench app (mobile/bench/Ask.tsx): page text only, made on the Mac.

    uv run python scripts/make_phone_docs.py OUT.json "Name=file.pdf" ...
"""
import json
import sys
from pathlib import Path

from bench_pdf_chat import K

from ibeto.pdf.chat import read_pdf
from ibeto.pdf.models import PREFIX
from ibeto.prompts import load_prompt

out, *specs = sys.argv[1:]
q, d = PREFIX["embeddinggemma"]
docs = []
for spec in specs:
    name, _, file = spec.partition("=")
    pdf = Path(file).expanduser()
    chunks = read_pdf(pdf)
    if not chunks:
        sys.exit(f"{pdf}: no text (a scan needs OCR first)")
    docs.append({"name": name, "chunks": [{"page": c.page, "text": c.text} for c in chunks]})
    print(name, len(chunks), "chunks")
Path(out).write_text(json.dumps({"llm": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "embed": "embeddinggemma-2-Q8_0.gguf",
                                 "prompt": load_prompt("pdf_chat"), "queryPrefix": q, "docPrefix": d, "k": K, "docs": docs},
                                ensure_ascii=False))
