"""Packs shipped inside the app (mobile/assets/packs/), rebuilt from their registered source.

The recipe is mobile/assets/packs.json: source URL and SHA-256, the build date written into the pack, and the
SHA-256 the app checks before installing the pack on first launch. A rebuild is byte-identical.

    python -m ibeto.packs.bundled              # download the source, rebuild, compare with the shipped file
    python -m ibeto.packs.bundled --fi PAGE    # the same from a saved copy of the page
    python -m ibeto.packs.bundled --write      # replace the shipped file (after changing the recipe)
"""

import argparse
import hashlib
import json
import tempfile
import urllib.request
from pathlib import Path

from ibeto.packs.build import build_french

MOBILE = Path(__file__).resolve().parents[2] / "mobile"
RECIPE = MOBILE / "assets/packs.json"
SHIPPED = MOBILE / "assets/packs"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recipe() -> dict:
    return json.loads(RECIPE.read_text(encoding="utf-8"))


def rebuild_french(page: Path | None, out: Path) -> dict:
    """Rebuild the French pilot pack into `out`; raise if the source or the result differs from the recipe."""
    fr = recipe()["fr"]
    with tempfile.TemporaryDirectory() as scratch:
        if page is None:
            page = Path(scratch) / "fi_voc_01.html"
            with urllib.request.urlopen(fr["source"]["url"], timeout=60) as r:
                page.write_bytes(r.read())
        if sha256(page) != fr["source"]["sha256"]:
            raise SystemExit(f"Source page changed: {sha256(page)} is not the registered "
                             f"{fr['source']['sha256']}. Review it before updating the recipe.")
        rows = build_french(page, out, fr["built"])
    if rows != fr["words"]:
        raise SystemExit(f"{rows} vocabulary rows, the recipe says {fr['words']}")
    return {"file": str(out), "bytes": out.stat().st_size, "sha256": sha256(out), "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fi", type=Path, help="saved copy of the Français interactif chapter 1 page")
    ap.add_argument("--write", action="store_true", help="replace the shipped pack with the rebuild")
    args = ap.parse_args()
    fr = recipe()["fr"]
    shipped = SHIPPED / fr["file"]
    with tempfile.TemporaryDirectory() as scratch:
        built = rebuild_french(args.fi, Path(scratch) / fr["file"])
        same = (built["sha256"], built["bytes"]) == (fr["sha256"], fr["bytes"])
        if args.write:
            shipped.write_bytes(Path(built["file"]).read_bytes())
            print(f"wrote {shipped}: {built['bytes']} bytes, sha256 {built['sha256']}"
                  + ("" if same else " (update sha256 and bytes in the recipe)"))
            return
    if not same:
        raise SystemExit(f"Rebuild {built['sha256']} ({built['bytes']} B) differs from the recipe "
                         f"{fr['sha256']} ({fr['bytes']} B)")
    if sha256(shipped) != fr["sha256"]:
        raise SystemExit(f"{shipped} is not the recipe's pack")
    print(f"reproduced {fr['file']}: {built['rows']} words, sha256 {built['sha256']} = shipped file")


if __name__ == "__main__":
    main()
