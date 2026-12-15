"""Interrupted German pack updates on an iOS simulator: lay out the files a killed update can leave, relaunch
iBeto, and check what the app made of them (src/packStore.ts recoverPacks). Settings must never change.

    python3 scripts/phone/simulator_pack_states.py SIMULATOR_ID V1_PACK V2_PACK

V1_PACK/V2_PACK: local copies of pack-de-v1 and pack-de-v2. Run on a QA simulator only: it replaces the app's
German pack and settings.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP = "app.ibeto.tutor"
SETTINGS = {"language": "Spanish", "unit": "dib-03", "target": "de"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    sim, v1, v2 = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    docs = Path(subprocess.check_output(["xcrun", "simctl", "get_app_container", sim, APP, "data"],
                                        text=True).strip()) / "Documents"
    packs, dest = docs / "packs", docs / "packs/de.pack.sqlite"
    part, old = dest.with_name(dest.name + ".part"), dest.with_name(dest.name + ".old")
    half = docs / "half.tmp"
    half.write_bytes(v2.read_bytes()[: v2.stat().st_size // 2])
    # name, files to lay out (path -> source), expected pack afterwards
    cases = [
        ("download cut off: partial .part next to v1", {dest: v1, part: half}, v1),
        ("killed after moving v1 aside; verified .part", {old: v1, part: v2}, v2),
        ("killed after moving v1 aside; partial .part", {old: v1, part: half}, v1),
        ("killed after installing v2; .old left", {dest: v2, old: v1}, v2),
    ]
    failures = 0
    for name, layout, want in cases:
        subprocess.run(["xcrun", "simctl", "terminate", sim, APP], capture_output=True)
        for f in (dest, part, old):
            f.unlink(missing_ok=True)
        for f, src in layout.items():
            shutil.copyfile(src, f)
        (docs / "settings.json").write_text(json.dumps(SETTINGS))
        subprocess.run(["xcrun", "simctl", "launch", sim, APP], check=True, capture_output=True)
        time.sleep(8)
        left = sorted(p.name for p in packs.iterdir() if p.name.startswith("de.pack"))
        ok = (dest.exists() and sha(dest) == sha(want) and left == ["de.pack.sqlite"]
              and json.loads((docs / "settings.json").read_text()) == SETTINGS)
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: files {left}, pack "
              f"{sha(dest)[:12] if dest.exists() else None} (want {sha(want)[:12]})")
    half.unlink()
    sys.exit(failures)


if __name__ == "__main__":
    main()
