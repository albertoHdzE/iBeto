"""Restamp an existing pack's grounding parameters with the current owner's (retrieval v2),
without rebuilding it. Writes a COPY; the input pack is never modified.

    uv run python -m ibeto.packs.migrate ~/ibeto-data/packs/de.pack.sqlite /tmp/de.pack.v3.sqlite
    uv run python -m ibeto.packs.migrate --retrieval 2 SRC DST     # the v2 parameters, byte for byte
    uv run python -m ibeto.packs.migrate --retrieval 2 --facts 2 SRC DST   # v2 + facts style 2 (§20a)
    uv run python -m ibeto.packs.migrate --retrieval 2 --facts 2 --checks aux3 SRC DST   # + auxiliary verdict v3 (§26); aux5: the app writes the reply (§27.4)
    uv run python -m ibeto.packs.migrate --retrieval 2 --facts 2 --checks aux5 --topics 1 SRC DST   # + topic routing (§28.2)

Retrieval v2 needs no new tables: it reads the existing entry/form/sense rows (form-of glosses
name their lemma), so only meta 'grounding' changes. Packs that are not migrated keep v1
behaviour on both the desktop and the phone, because both read the parameters from the pack.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

from ibeto.packs.build import grounding_config


def migrate(src: Path, dst: Path, retrieval: int | None = None, facts: int | None = None,
            checks: str | None = None, topics: int | None = None) -> dict:
    src, dst = Path(src).expanduser(), Path(dst).expanduser()
    if src.resolve() == dst.resolve():
        raise ValueError("refusing to migrate in place: give a new output path")
    if dst.exists():
        raise ValueError(f"refusing to overwrite {dst}: give a new output path")
    shutil.copyfile(src, dst)
    con = sqlite3.connect(dst)
    lang = con.execute("SELECT value FROM meta WHERE key='lang'").fetchone()[0]
    old = json.loads(con.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])
    new = grounding_config(lang, retrieval, facts, checks, topics)
    con.execute("UPDATE meta SET value=? WHERE key='grounding'", (json.dumps(new, ensure_ascii=False),))
    con.execute("INSERT OR REPLACE INTO meta VALUES ('grounding_migrated_from', ?)",
                (hashlib.sha256(src.read_bytes()).hexdigest(),))
    con.commit()
    con.close()
    return {"lang": lang, "from_retrieval": old.get("retrieval", 1), "to_retrieval": new["retrieval"],
            "changed_keys": sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--retrieval", type=int, help="parameter set to write (default: the current one)")
    ap.add_argument("--facts", type=int, help="facts style: 2 = explicit gender contrast, no grammar notes")
    ap.add_argument("--checks", choices=["aux3", "aux5"],
                    help="code-decided verdicts: aux3 = wrong Perfekt auxiliary (v3), aux5 = same, reply by the app (v5)")
    ap.add_argument("--topics", type=int, choices=[1], help="§28.2: questions naming a course grammar topic get its notes")
    a = ap.parse_args()
    print(migrate(Path(a.src), Path(a.dst), a.retrieval, a.facts, a.checks, a.topics))


if __name__ == "__main__":
    main()
