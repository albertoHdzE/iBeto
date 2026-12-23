"""Pinned inputs: every file a pack build reads, with the URL it came from, its SHA-256 and its size, in
`ibeto/packs/data/<source>_inputs.json` ({"source": ..., "files": {path under raw: {url, sha256, bytes}}}).

The single owner of file hashing and of pinning, for every importer (francais_interactif, jpn101,
lets_learn_english), the bundled-pack recipe (bundled.py) and the evaluation runs (ibeto/eval/runs.py). Before it,
five files carried their own sha256 and two their own verify, and the verify copies had drifted: the JPN101 one
did not check that the pins and the inputs the build reads are the same set. Guard: tests/test_pack_owners.py.
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from collections.abc import Iterable
from pathlib import Path


def sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch(raw: Path, urls: dict[str, str], headers: dict[str, str] | None = None) -> int:
    """Download every input of `urls` (path under `raw` -> URL) not yet present. Returns the number downloaded.
    A present file is never re-downloaded: the pinned copy is the evidence, and a publisher's page may change."""
    n = 0
    for rel, url in urls.items():
        p = raw / rel
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=120) as r:
            p.write_bytes(r.read())
        n += 1
    return n


def pinned(pins: Path) -> dict[str, dict]:
    return json.loads(pins.read_text(encoding="utf-8"))["files"]


def verify(raw: Path, pins: Path, wanted: Iterable[str] | None = None, label: str = "") -> None:
    """Every pinned input present under `raw` with its SHA-256; if `wanted` (the inputs the build will read) is
    given, it must be exactly the pinned set: no input left unpinned, no stale pin."""
    files = pinned(pins)
    if wanted is not None and set(wanted) != set(files):
        wanted = set(wanted)
        raise SystemExit(f"{label}Inputs differ from the pins: missing pins {sorted(wanted - set(files))[:5]}, "
                         f"stale pins {sorted(set(files) - wanted)[:5]}")
    bad = [rel for rel, p in files.items() if not (raw / rel).exists() or sha256(raw / rel) != p["sha256"]]
    if bad:
        raise SystemExit(f"{label}{len(bad)} inputs missing or changed since pinned, e.g. {bad[:5]}. "
                         "Review the change before re-pinning.")


def write_pins(raw: Path, urls: dict[str, str], pins: Path, source: str) -> int:
    """Pin every input of `urls` as it is now under `raw`. Returns the number pinned."""
    files = {rel: {"url": url, "sha256": sha256(raw / rel), "bytes": (raw / rel).stat().st_size}
             for rel, url in urls.items()}
    pins.write_text(json.dumps({"source": source, "files": files}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    return len(files)
