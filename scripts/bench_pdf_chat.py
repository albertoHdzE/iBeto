"""PDF chat bench: which page search finds, and whether a small model answers from it (or says it cannot).

    uv run python scripts/bench_pdf_chat.py retrieve --embed GGUF --out F
    uv run python scripts/bench_pdf_chat.py answer --model GGUF --embed GGUF --out F

Statistics: ibeto.eval.metrics. The judge step is not written yet: it must reuse bench_correctness.judge_one with
its own hand-labelled controls. Every model runs in llama.cpp (as on the phone).
"""
import argparse
import json
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from pdf_chat_questions import Q

from ibeto.eval.metrics import hit_rate_at_k, reciprocal_rank
from ibeto.pdf.chat import Index, messages, read_pdf

DATA = Path.home() / "ibeto-data/pdfchat"
PAGES = {"en": 24, "es": 9, "nist": 64}
NATIVE = {"en": "English", "es": "Spanish", "nist": "English"}
SERVER = DATA / "llama.cpp/build/bin/llama-server"  # 1e7cca6; older builds do not know gemma-embedding2
K = 5
# Query/document prefixes from each model's card.
PREFIX = {"embeddinggemma": ("task: search result | query: ", "title: none | text: "),
          "Qwen3-Embedding": ("Instruct: Given a question, retrieve passages that answer it\nQuery: ", "")}


@contextmanager
def server(model: str, *extra: str):
    with socket.socket() as s:  # a free port, so that runs of different models can go side by side
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([str(SERVER), "-m", model, "--port", str(port), "-ngl", "99", *extra],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            if p.poll() is not None:
                raise RuntimeError(f"llama-server exited {p.returncode}: {model}")
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        yield f"http://127.0.0.1:{port}"
    finally:
        p.terminate()
        p.wait()


def post(url: str, body: dict) -> dict:
    r = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=300))


def embedder(base: str, model: str):
    q, d = next(v for k, v in PREFIX.items() if k in Path(model).name)

    def embed(texts, is_query):
        rows = []
        for i in range(0, len(texts), 16):
            out = post(f"{base}/v1/embeddings", {"input": [(q if is_query else d) + t for t in texts[i:i + 16]]})
            rows += [x["embedding"] for x in sorted(out["data"], key=lambda x: x["index"])]
        return np.array(rows, dtype=np.float32)
    return embed


def indexes(embed):
    return {d: Index(read_pdf(DATA / f"pdfs/{d}.pdf", n), embed) for d, n in PAGES.items()}


def emb_args(model):
    return ("--embedding", "-c", "8192", "-ub", "8192", "-b", "8192",
            *(("--pooling", "last") if "Qwen3" in model else ()))


def retrieve(a):
    with server(a.embed, *emb_args(a.embed)) as base:
        t0 = time.perf_counter()
        ix = indexes(embedder(base, a.embed))
        rows = [{"id": i, "same_language": lang == NATIVE[d], "gold": gold,
                 **{m: [h.page for h in ix[d].search(q, 10, m)] for m in ("words", "meaning", "hybrid")}}
                for i, d, lang, q, gold, _ in Q if gold]
        print(f"indexed + searched in {time.perf_counter() - t0:.1f}s")
    for m in ("words", "meaning", "hybrid"):
        line = []
        for name, sel in (("same language", True), ("other language", False)):
            r = [x for x in rows if x["same_language"] == sel]
            line.append(f"{name} hit@{K} {sum(hit_rate_at_k(x[m], set(x['gold']), K) for x in r):.0f}/{len(r)} "
                        f"mrr {np.mean([reciprocal_rank(x[m], set(x['gold']), 10) for x in r]):.2f}")
        print(f"{m:8} " + " | ".join(line))
    Path(a.out).write_text(json.dumps({"embed": Path(a.embed).name, "rows": rows}, indent=1))


def answer(a):
    with server(a.embed, *emb_args(a.embed)) as eb, \
            server(a.model, "-c", "16384", "-np", "4", "--jinja", "--reasoning-budget", "0") as lb:
        ix = indexes(embedder(eb, a.embed))

        found = [ix[item[1]].search(item[3], a.k, a.search) for item in Q]  # here: SQLite stays in its own thread

        def one(item, hits):
            i, d, lang, q, gold, ref = item
            r = post(f"{lb}/v1/chat/completions", {"messages": messages(q, hits, lang), "temperature": 0.3, "seed": 1,
                     "max_tokens": 300, "chat_template_kwargs": {"enable_thinking": False}})
            return {"id": i, "doc": d, "language": lang, "question": q, "gold": gold, "ref": ref,
                    "pages": [h.page for h in hits], "passages": [h.text for h in hits],
                    "answer": (r["choices"][0]["message"].get("content") or "").strip(),
                    "prompt_tokens": r["usage"]["prompt_tokens"], "tokens": r["usage"]["completion_tokens"]}
        with ThreadPoolExecutor(4) as ex:
            rows = list(ex.map(one, Q, found))
    Path(a.out).write_text(json.dumps({"model": Path(a.model).name, "embed": Path(a.embed).name, "k": a.k, "search": a.search,
                                       "rows": rows}, indent=1, ensure_ascii=False))
    print(Path(a.model).name, len(rows), "answers; empty:", sum(not r["answer"] for r in rows),
          "| median prompt tokens", int(np.median([r["prompt_tokens"] for r in rows])))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("retrieve", "answer"):
        s = sub.add_parser(name)
        s.add_argument("--embed", required=True)
        s.add_argument("--out", required=True)
        if name == "answer":
            s.add_argument("--model", required=True)
            s.add_argument("--k", type=int, default=K)
            s.add_argument("--search", choices=("words", "meaning", "hybrid"), default="hybrid")
    args = ap.parse_args()
    {"retrieve": retrieve, "answer": answer}[args.cmd](args)
