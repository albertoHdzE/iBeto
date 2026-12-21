"""Packs shipped inside the app (mobile/assets/packs/ and their recordings in mobile/assets/audio/), rebuilt from
their registered, pinned sources.

The recipe is mobile/assets/packs.json, the app's course registry: every course's metadata (language, names,
script, chat support, preview) and, for each course with "delivery": "bundled", the pinned inputs (their SHA-256),
the build date written into the pack, the SHA-256 and size the app checks before installing the pack on first
launch, and a digest of the recordings (each file's SHA-256 is in the pack's `audio` table). A rebuild from the
same inputs with the same ffmpeg build is byte-identical.

    python -m ibeto.packs.bundled                  # rebuild every bundled pack, compare with the shipped files
    python -m ibeto.packs.bundled --only ja        # one course
    python -m ibeto.packs.bundled --write          # replace the shipped files (then update the recipe)
"""

import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from ibeto.packs import francais_interactif, jpn101, lets_learn_english, trayectos
from ibeto.packs.build import build_english, build_french, build_japanese, build_spanish
from ibeto.packs.inputs import sha256

MOBILE = Path(__file__).resolve().parents[2] / "mobile"
RECIPE = MOBILE / "assets/packs.json"
SHIPPED = MOBILE / "assets/packs"
AUDIO = MOBILE / "assets/audio"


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
    """What the recipe records about a built pack: size, hash, counts and (if it has any) its recordings."""
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    try:
        count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        counts = {t: count(t) for t in ("unit", "unit_vocab", "activity", "activity_item", "audio")}
    finally:
        con.close()
    out = {"bytes": pack.stat().st_size, "sha256": sha256(pack), "units": counts["unit"],
           "words": counts["unit_vocab"], "activities": counts["activity"], "items": counts["activity_item"]}
    return out | ({"audio": audio_digest(pack, audio_root)} if counts["audio"] else {})


# course -> (pinned inputs file, default raw dir, builder(raw, pack, audio dir, built) -> counts)
BUILDERS = {
    "en": (lets_learn_english.INPUTS, "~/ibeto-data/raw/lle",
           lambda raw, pack, audio, built: build_english(raw, pack, audio, built)),
    "fr": (francais_interactif.INPUTS, "~/ibeto-data/raw/fi",
           lambda raw, pack, audio, built: build_french(raw, pack, audio, built)),
    "ja": (jpn101.INPUTS, "~/ibeto-data/raw/jpn101",
           lambda raw, pack, audio, built: build_japanese(raw, pack, built)),
    "es": (trayectos.INPUTS, "~/ibeto-data/raw/tr",
           lambda raw, pack, audio, built: build_spanish(raw, pack, audio, built)),
}
KEYS = ("bytes", "sha256", "units", "words", "activities", "items", "audio")


def bundled() -> list[str]:
    return [c for c, spec in recipe().items() if spec.get("delivery") == "bundled"]


def rebuild(course: str, raw: Path, scratch: Path) -> tuple[Path, Path, dict]:
    """Rebuild a bundled course's pack (and recordings) into `scratch`; raise if its pinned inputs are not the
    recipe's. Returns (pack, audio root, description)."""
    spec = recipe()[course]
    inputs, _, build = BUILDERS[course]
    if sha256(inputs) != spec["source"]["sha256"]:
        raise SystemExit(f"{inputs} changed ({sha256(inputs)}); the recipe pins {spec['source']['sha256']}. "
                         "Review the inputs before updating the recipe.")
    pack, audio = scratch / spec["file"], scratch / "audio"
    counts = build(raw, pack, audio, spec["built"])
    if counts["problems"]:
        raise SystemExit(f"{course}: importer problems: {counts['problems'][:5]}")
    return pack, audio, describe(pack, audio)


def ffmpeg_version() -> str:
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout.split("\n")[0]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=sorted(BUILDERS), help="one course (default: every bundled course)")
    ap.add_argument("--fi", type=Path, help="pinned Français interactif inputs (default ~/ibeto-data/raw/fi)")
    ap.add_argument("--jpn101", type=Path, help="pinned JPN101 PDFs (default ~/ibeto-data/raw/jpn101)")
    ap.add_argument("--lle", type=Path, help="pinned Let's Learn English inputs (default ~/ibeto-data/raw/lle)")
    ap.add_argument("--tr", type=Path, help="pinned Trayectos inputs (default ~/ibeto-data/raw/tr)")
    ap.add_argument("--write", action="store_true", help="replace the shipped packs and recordings with the rebuild")
    args = ap.parse_args()
    raws = {"en": args.lle, "es": args.tr, "fr": args.fi, "ja": args.jpn101}
    failed = []
    for course in [args.only] if args.only else bundled():
        spec = recipe()[course]
        raw = (raws[course] or Path(BUILDERS[course][1])).expanduser()
        shipped = SHIPPED / spec["file"]
        with tempfile.TemporaryDirectory() as scratch:
            pack, audio, built = rebuild(course, raw, Path(scratch))
            same = all(built.get(k) == spec.get(k) for k in KEYS)
            if args.write:
                shutil.copyfile(pack, shipped)
                for d in {p.parent.relative_to(audio) for p in audio.rglob("*.m4a")}:
                    shutil.rmtree(AUDIO / d, ignore_errors=True)
                    shutil.copytree(audio / d, AUDIO / d)
                print(f"{course}: wrote {shipped}: {json.dumps(built)}" + (f" ({ffmpeg_version()})" if "audio" in built else "")
                      + ("" if same else "\n  update the recipe with these values"))
                continue
        if not same:
            failed.append(f"{course}: rebuild {json.dumps(built)} differs from the recipe "
                          f"{json.dumps({k: spec.get(k) for k in KEYS if k in spec or k in built})}")
        elif describe(shipped, AUDIO) != built:
            failed.append(f"{course}: {shipped} or its recordings are not the recipe's")
        else:
            print(f"{course}: reproduced {spec['file']}" + (f" and {built['audio']['files']} recordings" if "audio" in built
                                                         else "") + f": sha256 {built['sha256']} = shipped")
    if failed:
        raise SystemExit("\n".join(failed))


if __name__ == "__main__":
    main()
