"""The local models behind PDF chat, each a llama.cpp server on 127.0.0.1: embedding, reranking, and the way to start them.

One owner: scripts/bench_pdf_chat.py imports these, so the app searches exactly as the bench measured.
"""
import json
import os
import secrets
import socket
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from ibeto.config import load_config
from ibeto.pdf.chat import Chunk, Embed

# Query/document prefixes from each model's card.
PREFIX = {"embeddinggemma": ("task: search result | query: ", "title: none | text: "),
          "Qwen3-Embedding": ("Instruct: Given a question, retrieve passages that answer it\nQuery: ", "")}

KEY = secrets.token_urlsafe(24)  # new at each start: any program or web site on this computer can reach 127.0.0.1


@contextmanager
def server(model: str, *extra: str):
    """A llama.cpp server for one GGUF file, stopped at the end; gives its address. It answers only with KEY."""
    binary, model = Path(load_config().pdf_server).expanduser(), str(Path(model).expanduser())
    for f in (binary, Path(model)):
        if not f.exists():
            raise FileNotFoundError(f"{f} (see pdf_* in configs/ibeto.toml)")
    with socket.socket() as s:  # a free port, so that runs of different models can go side by side
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([str(binary), "-m", model, "--port", str(port), "-ngl", "99", "--no-slots", *extra],
                         env={**os.environ, "LLAMA_API_KEY": KEY},  # not an argument: `ps` shows those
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
        else:
            raise RuntimeError(f"llama-server not ready: {model}")
        yield f"http://127.0.0.1:{port}"
    finally:
        p.terminate()
        p.wait()


def request(url: str, body: dict) -> urllib.request.Request:
    return urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})


def post(url: str, body: dict) -> dict:
    return json.load(urllib.request.urlopen(request(url, body), timeout=300))


def embedding_server(model: str):
    return server(model, "--embedding", "-c", "8192", "-ub", "8192", "-b", "8192",
                  *(("--pooling", "last") if "Qwen3" in model else ()))


def embedder(base: str, model: str) -> Embed:
    q, d = next(v for k, v in PREFIX.items() if k in Path(model).name)

    def embed(texts, is_query):
        rows = []
        for i in range(0, len(texts), 16):
            out = post(f"{base}/v1/embeddings", {"input": [(q if is_query else d) + t for t in texts[i:i + 16]]})
            rows += [x["embedding"] for x in sorted(out["data"], key=lambda x: x["index"])]
        return np.array(rows, dtype=np.float32)
    return embed


def rerank_server(model: str):
    return server(model, "--reranking", "-c", "8192", "-ub", "8192", "-b", "8192")


def rerank(base: str, question: str, chunks: list[Chunk], ranked: list[int]) -> list[int]:
    """The candidates put in the order of a model that reads question and chunk together."""
    out = post(f"{base}/v1/rerank", {"query": question, "documents": [chunks[i].text for i in ranked]})["results"]
    return [ranked[x["index"]] for x in sorted(out, key=lambda x: -x["relevance_score"])]
