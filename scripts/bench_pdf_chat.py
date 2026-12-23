"""PDF chat bench: which page search finds, and whether a small model answers from it (or says it cannot).

    uv run python scripts/bench_pdf_chat.py retrieve --embed GGUF --out F
    uv run python scripts/bench_pdf_chat.py answer --model GGUF --embed GGUF --out F
    uv run python scripts/bench_pdf_chat.py passages --embed GGUF [--rerank GGUF]
    uv run python scripts/bench_pdf_chat.py pools --embed GGUF --rerank GGUF --size 450 --overlap 0 --pool 20 40 --opening 0 10
    uv run python scripts/bench_pdf_chat.py check          (the frozen questions against their PDFs; runs no model)

Statistics: ibeto.eval.metrics. The judge step is not written yet: it must reuse bench_correctness.judge_one with
its own hand-labelled controls. Every model runs in llama.cpp (as on the phone).
"""
import argparse
import json
import re
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path

import numpy as np
import pdf_chat_questions_frozen as frozen1
import pdf_chat_questions_frozen2 as frozen2
from pdf_chat_questions import NEEDS, Q

from ibeto.eval.metrics import hit_rate_at_k, reciprocal_rank
from ibeto.packs.lesson_path import pdf_page, quote_on, sha256, squashed
from ibeto.pdf.chat import (
    CHUNK_CHARS,
    NEIGHBOUR_WEIGHT,
    OVERLAP_CHARS,
    Hit,
    Index,
    messages,
    read_pdf,
)

DATA = Path.home() / "ibeto-data/pdfchat"
PAGES = {"en": 24, "es": 9, "nist": 64}
NATIVE = {"en": "English", "es": "Spanish", "nist": "English"}
SERVER = DATA / "llama.cpp/build/bin/llama-server"  # 1e7cca6; older builds do not know gemma-embedding2
K = 5
FROZEN = {"frozen": (frozen1, (66, 22)), "frozen2": (frozen2, (72, 20))}  # folder: (questions, (how many, not answered))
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


def indexes(embed, size=CHUNK_CHARS, overlap=OVERLAP_CHARS, neighbours=NEIGHBOUR_WEIGHT):
    return {d: Index(read_pdf(DATA / f"pdfs/{d}.pdf", n, size, overlap), embed, neighbours) for d, n in PAGES.items()}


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


def answer_found(needs, passages: list[str]) -> bool:
    """Do the passages hold every fact the answer rests on? (one alternative of each need, whole, in one passage or
    running on into the next one)"""
    texts = [squashed(" ".join(passages))]
    return bool(needs) and all(any(quote_on(q, t) for _, q in need for t in texts) for need in needs)


def check(a):
    bad = []
    seen = [(x[0], x[3]) for x in Q]
    dev = {d: [pdf_page(DATA / f"pdfs/{d}.pdf", p, raw=False) for p in range(1, n + 1)] for d, n in PAGES.items()}
    needs = [(i, d, p, q) for i, d, *_ in Q for need in NEEDS.get(i, ()) for p, q in need]
    bad += misquoted(needs, dev)
    if set(NEEDS) != {x[0] for x in Q if x[4]}:
        bad.append("NEEDS and the answered development questions differ")
    for folder, (part, counts) in FROZEN.items():
        pages = {}
        for d, (n, _, sha) in part.DOCS.items():
            pdf = DATA / folder / f"{d}.pdf"
            if sha256(pdf) != sha:
                bad.append(f"{folder}/{d}: not the frozen file")
            pages[d] = [pdf_page(pdf, p, raw=False) for p in range(1, n + 1)]
        quotes = [(i, d, p, q) for i, d, _, _, needs, _ in part.QF for need in needs for p, q in need]
        bad += misquoted(quotes, pages)
        bad += [f"{i}: whole document fails" for i, d, _, _, needs, _ in part.QF if needs and not answer_found(needs, pages[d])]
        bad += [f"{x[0]}: needs and reference disagree on whether the document answers" for x in part.QF
                if bool(x[4]) == x[5].startswith(("Not ", "None", "No amount"))]
        if (len(part.QF), sum(not x[4] for x in part.QF)) != counts:
            bad.append(f"{folder}: not {counts[0]} questions with {counts[1]} unanswerable")
        for d in part.DOCS:
            rows = [x for x in part.QF if x[1] == d]
            print(f"{folder}/{d:6} {len(rows)} questions, {sum(not x[4] for x in rows)} not in the document, "
                  f"{sum(len(x[4]) > 1 for x in rows)} with several facts, languages {sorted({x[2] for x in rows})}")
        seen += [(x[0], x[3]) for x in part.QF]
        print(f"{folder}: {len(quotes)} quotes")
    asked = [re.sub(r"\W", "", q).lower() for _, q in seen]
    if len({i for i, _ in seen}) != len(seen) or len(set(asked)) != len(asked):
        bad.append("a repeated id or question")
    print(len(bad), "problems")
    if bad:
        raise SystemExit("\n".join(bad))


def misquoted(quotes, pages) -> list[str]:
    return [f"{i}: not on page {p}, or too short: {q}" for i, d, p, q in quotes
            if len(squashed(q)[0]) < 8 or not 1 <= p <= len(pages[d]) or not quote_on(q, squashed(pages[d][p - 1]))]


def gather(chunks, ranked: list[int], budget: int, around: int = 0) -> list[Hit]:
    """Text for the prompt, in document order: the ranked chunks, each with `around` neighbours of its page, neighbours that touch joined,
    until `budget` characters are used (the first chunk always goes in)."""
    taken: set[int] = set()
    for i in ranked:
        new = {j for j in range(i - around, i + around + 1) if 0 <= j < len(chunks) and chunks[j].page == chunks[i].page} - taken
        if taken and sum(len(chunks[j].text) for j in taken | new) > budget:
            break
        taken |= new
    out, last = [], None
    for j in sorted(taken):
        if last == j - 1 and chunks[last].page == chunks[j].page:
            out[-1] = Hit(chunks[j].page, out[-1].text + " " + chunks[j].text, 0)
        else:
            out.append(Hit(chunks[j].page, chunks[j].text, 0))
        last = j
    return out


def reranker(model: str | None):
    return server(model, "--reranking", "-c", "8192", "-ub", "8192", "-b", "8192") if model else nullcontext()


def rerank(base: str, question: str, chunks, ranked: list[int]) -> list[int]:
    """The candidates put in the order of a model that reads question and chunk together."""
    out = post(f"{base}/v1/rerank", {"query": question, "documents": [chunks[i].text for i in ranked]})["results"]
    return [ranked[x["index"]] for x in sorted(out, key=lambda x: -x["relevance_score"])]


def passages(a):
    """Development set: how often the whole answer is in the text given to the model, by chunk size, neighbours, search
    mode and text budget."""
    rows = [x for x in Q if x[4]]
    with server(a.embed, *emb_args(a.embed)) as base, \
            reranker(a.rerank) as rb:
        emb = embedder(base, a.embed)
        print(f"answer in the text, of {len(rows)} questions; columns = characters allowed")
        for size, overlap in ((450, 0), (300, 0)) if rb else ((900, 150), (600, 0), (450, 0), (300, 0)):
            ix = indexes(emb, size, overlap)
            for mode in ("meaning", "hybrid"):
                ranked = {x[0]: ix[x[1]].ranking(x[3], 40, mode) for x in rows}
                if rb:
                    t0 = time.perf_counter()
                    ranked = {x[0]: rerank(rb, x[3], ix[x[1]].chunks, ranked[x[0]]) for x in rows}
                    print(f"{Path(a.rerank).name}: {(time.perf_counter() - t0) / len(rows) * 1000:.0f} ms per question on this Mac")
                for around in ((0,) if overlap or rb else (0, 1)):
                    line = []
                    for budget in (900, 1300, 1600, 2000, 2700, 4500):
                        got = {x[0]: [h.text for h in gather(ix[x[1]].chunks, ranked[x[0]], budget, around)] for x in rows}
                        miss = [i for i, t in got.items() if not answer_found(NEEDS[i], t)]
                        mean = np.mean([sum(map(len, t)) for t in got.values()])
                        line.append(f"{budget}: {len(rows) - len(miss)} (mean {mean:.0f})" + (f" {miss}" if len(miss) < 4 else ""))
                    print(f"{size:4}+{overlap:<3} {mode:8} neighbours {around} | " + " | ".join(line), flush=True)


def pools(a):
    """Development set, with the reranker: is the whole answer in the text given to the model, by number of candidates and
    places kept for the opening. One chunk size and neighbour weight per call, so that calls can go side by side."""
    rows = [x for x in Q if x[4]]
    with server(a.embed, *emb_args(a.embed)) as base, reranker(a.rerank) as rb:
        ix = indexes(embedder(base, a.embed), a.size, a.overlap, a.neighbours)
        for pool in a.pool:
            for opening in a.opening:
                ranked = {x[0]: rerank(rb, x[3], ix[x[1]].chunks, ix[x[1]].candidates(x[3], pool, opening)) for x in rows}
                line = []
                for budget in (900, 1300, 1600, 2000, 2700):
                    miss = [i for i, d, *_ in rows
                            if not answer_found(NEEDS[i], [h.text for h in gather(ix[d].chunks, ranked[i], budget)])]
                    line.append(f"{budget}: {len(rows) - len(miss)} {' '.join(miss)}")
                print(f"{a.size} neighbours {a.neighbours} pool {pool} opening {opening:2} | " + " | ".join(line), flush=True)


def answer(a):
    with server(a.embed, *emb_args(a.embed)) as eb, reranker(a.rerank) as rb, \
            server(a.model, "-c", "16384", "-np", "4", "--jinja", "--reasoning-budget", "0") as lb:
        ix = indexes(embedder(eb, a.embed), a.size, a.overlap, a.neighbours)

        def find(d, q):
            if not a.budget:
                return ix[d].search(q, a.k, a.search), []
            pool = ix[d].candidates(q, a.pool, a.opening) if rb else ix[d].ranking(q, 40, a.search)
            ranked = rerank(rb, q, ix[d].chunks, pool) if rb else pool
            return gather(ix[d].chunks, ranked, a.budget), [ix[d].chunks[i].text for i in pool]
        found = [find(item[1], item[3]) for item in Q]  # here: SQLite stays in its own thread

        def one(item, hits_pool):
            hits, pool = hits_pool
            i, d, lang, q, gold, ref = item
            r = post(f"{lb}/v1/chat/completions", {"messages": messages(q, hits, lang), "temperature": 0.3, "seed": a.seed,
                     "max_tokens": 300, "chat_template_kwargs": {"enable_thinking": False}})
            return {"id": i, "doc": d, "language": lang, "question": q, "gold": gold, "ref": ref,
                    "pages": [h.page for h in hits], "passages": [h.text for h in hits], "candidates": pool,
                    "answer": (r["choices"][0]["message"].get("content") or "").strip(),
                    "prompt_tokens": r["usage"]["prompt_tokens"], "tokens": r["usage"]["completion_tokens"]}
        with ThreadPoolExecutor(4) as ex:
            rows = list(ex.map(one, Q, found))
    Path(a.out).write_text(json.dumps({"model": Path(a.model).name, "embed": Path(a.embed).name, "k": a.k, "search": a.search,
                                       "size": a.size, "overlap": a.overlap, "budget": a.budget, "rerank": a.rerank and Path(a.rerank).name,
                                       "neighbours": a.neighbours, "pool": a.pool, "opening": a.opening, "seed": a.seed,
                                       "rows": rows}, indent=1, ensure_ascii=False))
    print(Path(a.model).name, len(rows), "answers; empty:", sum(not r["answer"] for r in rows),
          "| median prompt tokens", int(np.median([r["prompt_tokens"] for r in rows])))


def latency(a):
    """Development set, one question at a time on this Mac: ms to find, to rerank and to the first whole sentence."""
    with server(a.embed, *emb_args(a.embed)) as eb, reranker(a.rerank) as rb, server(a.model, "-c", "8192", "-np", "1", "--jinja") as lb:
        ix = indexes(embedder(eb, a.embed), 450, 0)
        rows = []
        for i, d, lang, q, *_ in [Q[0], *Q[::3]]:  # the first one only warms the models up
            t = [time.perf_counter()]
            pool = ix[d].candidates(q, 40, 10)
            t.append(time.perf_counter())
            hits = gather(ix[d].chunks, rerank(rb, q, ix[d].chunks, pool), a.budget)
            t.append(time.perf_counter())
            body = {"messages": messages(q, hits, lang), "temperature": 0.3, "seed": 1, "max_tokens": 300, "stream": True}
            text, first = "", None
            with urllib.request.urlopen(urllib.request.Request(f"{lb}/v1/chat/completions", json.dumps(body).encode(),
                                                               {"Content-Type": "application/json"}), timeout=300) as r:
                for line in r:
                    if line.startswith(b"data: {"):
                        delta = (json.loads(line[6:])["choices"] or [{}])[0].get("delta", {})
                        text += delta.get("content") or ""
                        if first is None and re.search(r"[.!?](\s|$)|[。！？]", text):
                            first = time.perf_counter()
            end = time.perf_counter()
            rows.append([(t[1] - t[0]) * 1000, (t[2] - t[1]) * 1000, ((first or end) - t[2]) * 1000, ((first or end) - t[0]) * 1000])
    r = np.array(rows[1:])
    print(f"{Path(a.model).name}, {a.budget} characters, {len(r)} questions; median (min-max) ms")
    for name, c in zip(("search", "rerank 40", "first sentence", "all three"), r.T, strict=True):
        print(f"  {name:15} {np.median(c):.0f} ({c.min():.0f}-{c.max():.0f})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    for name in ("retrieve", "answer", "passages", "pools", "latency"):
        s = sub.add_parser(name)
        s.add_argument("--embed", required=True)
        if name != "retrieve":
            s.add_argument("--rerank", help="a reranker GGUF, applied to the first 40 chunks (answer: only with --budget)")
        if name in ("answer", "pools"):
            s.add_argument("--size", type=int, default=CHUNK_CHARS)
            s.add_argument("--overlap", type=int, default=OVERLAP_CHARS)
            s.add_argument("--neighbours", type=float, default=NEIGHBOUR_WEIGHT)
            many = {"nargs": "+"} if name == "pools" else {}
            s.add_argument("--pool", type=int, default=[40] if many else 40, help="chunks the reranker reads", **many)
            s.add_argument("--opening", type=int, default=[0] if many else 0, help="of these, from the start", **many)
        if name == "latency":
            s.add_argument("--model", required=True)
            s.add_argument("--budget", type=int, default=2700)
        if name in ("retrieve", "answer"):
            s.add_argument("--out", required=True)
        if name == "answer":
            s.add_argument("--model", required=True)
            s.add_argument("--k", type=int, default=K)
            s.add_argument("--budget", type=int, default=0, help="characters of text instead of --k chunks")
            s.add_argument("--seed", type=int, default=1)
            s.add_argument("--search", choices=("words", "meaning", "hybrid"), default="hybrid")
    args = ap.parse_args()
    {"retrieve": retrieve, "answer": answer, "check": check, "passages": passages, "pools": pools, "latency": latency}[args.cmd](args)
