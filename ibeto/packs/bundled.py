"""Packs shipped inside the app (mobile/assets/packs/ and their recordings in mobile/assets/audio/), rebuilt from
their registered, pinned sources.

The recipe is mobile/assets/packs.json: for each bundled course the pinned inputs (their SHA-256), the build date
written into the pack, the SHA-256 and size the app checks before installing the pack on first launch, and a digest
of the recordings (each file's SHA-256 is in the pack's `audio` table). A rebuild from the same inputs with the
same ffmpeg build is byte-identical.

    python -m ibeto.packs.bundled              # rebuild from ~/ibeto-data/raw/fi, compare with the shipped files
    python -m ibeto.packs.bundled --fi DIR     # the same from another copy of the pinned inputs
    python -m ibeto.packs.bundled --write      # replace the shipped pack and recordings (then update the recipe)
"""

import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from ibeto.packs.build import build_french
from ibeto.packs.francais_interactif import INPUTS

MOBILE = Path(__file__).resolve().parents[2] / "mobile"
RECIPE = MOBILE / "assets/packs.json"
SHIPPED = MOBILE / "assets/packs"
AUDIO = MOBILE / "assets/audio"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recipe() -> dict:
    return json.loads(RECIPE.read_text(encoding="utf-8"))


def audio_digest(pack: Path, audio_root: Path) -> dict:
    """Count, bytes and one SHA-256 over the recordings a pack names ("<file> <sha256>" lines, sorted), after
    checking each file under `audio_root` against its row; no other file may sit in the pack's audio dirs."""
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    try:
        rows = sorted(con.execute("SELECT file, bytes, sha256 FROM audio"))
    finally:
        con.close()
    for file, size, digest in rows:
        p = audio_root / file
        if not p.exists() or p.stat().st_size != size or sha256(p) != digest:
            raise SystemExit(f"{p} is missing or differs from the pack's audio row")
    dirs = {(audio_root / f).parent for f, _, _ in rows}
    extra = sorted(str(p) for d in dirs for p in d.iterdir() if p.relative_to(audio_root).as_posix()
                   not in {f for f, _, _ in rows})
    if extra:
        raise SystemExit(f"recordings not named by the pack: {extra[:5]}")
    lines = "".join(f"{f} {d}\n" for f, _, d in rows)
    return {"files": len(rows), "bytes": sum(s for _, s, _ in rows),
            "sha256": hashlib.sha256(lines.encode()).hexdigest()}


def describe(pack: Path, audio_root: Path) -> dict:
    """What the recipe records about a built pack: size, hash, counts and its recordings."""
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    try:
        count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        counts = {t: count(t) for t in ("unit", "unit_vocab", "activity", "activity_item")}
    finally:
        con.close()
    return {"bytes": pack.stat().st_size, "sha256": sha256(pack), "units": counts["unit"],
            "words": counts["unit_vocab"], "activities": counts["activity"], "items": counts["activity_item"],
            "audio": audio_digest(pack, audio_root)}


def rebuild_french(raw: Path, scratch: Path) -> tuple[Path, Path, dict]:
    """Rebuild the French course pack and its recordings into `scratch`; raise if the pinned inputs are not the
    recipe's. Returns (pack, audio root, description)."""
    fr = recipe()["fr"]
    if sha256(INPUTS) != fr["source"]["sha256"]:
        raise SystemExit(f"{INPUTS} changed ({sha256(INPUTS)}); the recipe pins {fr['source']['sha256']}. "
                         "Review the inputs before updating the recipe.")
    pack, audio = scratch / fr["file"], scratch / "audio"
    counts = build_french(raw, pack, audio, fr["built"])
    if counts["problems"]:
        raise SystemExit(f"importer problems: {counts['problems'][:5]}")
    return pack, audio, describe(pack, audio)


def ffmpeg_version() -> str:
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout.split("\n")[0]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fi", type=Path, default=Path("~/ibeto-data/raw/fi"), help="pinned Français interactif inputs")
    ap.add_argument("--write", action="store_true", help="replace the shipped pack and recordings with the rebuild")
    args = ap.parse_args()
    fr = recipe()["fr"]
    shipped = SHIPPED / fr["file"]
    with tempfile.TemporaryDirectory() as scratch:
        pack, audio, built = rebuild_french(args.fi.expanduser(), Path(scratch))
        keys = ("bytes", "sha256", "units", "words", "activities", "items", "audio")
        same = all(built[k] == fr.get(k) for k in keys)
        if args.write:
            shutil.copyfile(pack, shipped)
            for d in {p.parent.relative_to(audio) for p in audio.rglob("*.m4a")}:
                shutil.rmtree(AUDIO / d, ignore_errors=True)
                shutil.copytree(audio / d, AUDIO / d)
            print(f"wrote {shipped} and {AUDIO}: {json.dumps(built)} ({ffmpeg_version()})"
                  + ("" if same else "\nupdate the recipe with these values"))
            return
    if not same:
        raise SystemExit(f"Rebuild {json.dumps(built)} differs from the recipe {json.dumps({k: fr.get(k) for k in keys})}")
    if describe(shipped, AUDIO) != built:
        raise SystemExit(f"{shipped} or {AUDIO} is not the recipe's")
    print(f"reproduced {fr['file']} and {built['audio']['files']} recordings: sha256 {built['sha256']} = shipped")


if __name__ == "__main__":
    main()
