"""Draw the app icon from the pixel robot (mobile/src/ui/robot.json, the map the app's RobotIcon draws): the base
robot (antenna ball, no flag) on the robot's strong blue. Writes the iOS 1024 px icon (AppIcon.appiconset) and the Android
launcher icons (mipmap-*/ic_launcher.png and ic_launcher_round.png). Pure Python (zlib PNG), no image library.

    python3 scripts/make_app_icon.py            # write the icons
    python3 scripts/make_app_icon.py --preview /tmp/icon.png   # one 512 px preview only
"""

import argparse
import json
import struct
import zlib
from pathlib import Path

MOBILE = Path(__file__).resolve().parents[1] / "mobile"
ROBOT = MOBILE / "src/ui/robot.json"

def rgb(hex_: str):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


SPEC = json.loads(ROBOT.read_text())
PALETTE = {k: rgb(v) for k, v in SPEC["palette"].items()}
BG = rgb(SPEC["background"])
ANDROID = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
ADAPTIVE = """<?xml version="1.0" encoding="utf-8"?>
<!-- Android 8+: cream background, the pixel robot in front (scripts/make_app_icon.py) -->
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
</adaptive-icon>
"""


def png(path: Path, rows, alpha=True):
    """Write RGBA rows (lists of 4-tuples) as a PNG; `alpha=False` drops the alpha channel (the App Store refuses
    an app icon that has one)."""
    h, w = len(rows), len(rows[0])
    k = 4 if alpha else 3
    raw = b"".join(b"\0" + bytes(v for px in row for v in px[:k]) for row in rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if alpha else 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def icon(size: int, round_: bool = False, pad: float = 0.17, clear: bool = False):
    """The robot centred on cream with `pad` margin on each side; `round_` clears the corners outside a circle,
    `clear` leaves the background transparent (the adaptive icon's foreground layer)."""
    pixels = SPEC["base"]
    gh, gw = len(pixels), len(pixels[0])
    cell = (size * (1 - 2 * pad)) / max(gw, gh)
    x0, y0 = (size - cell * gw) / 2, (size - cell * gh) / 2
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            gx, gy = int((x + 0.5 - x0) // cell), int((y + 0.5 - y0) // cell)
            ch = pixels[gy][gx] if 0 <= gx < gw and 0 <= gy < gh else "."
            colour = PALETTE.get(ch, BG)
            inside = not round_ or (x + 0.5 - size / 2) ** 2 + (y + 0.5 - size / 2) ** 2 <= (size / 2) ** 2
            row.append((*colour, 255 if inside and not (clear and ch == ".") else 0))
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    if args.preview:
        png(args.preview, icon(512))
        return
    ios = MOBILE / "ios/IBeto/Images.xcassets/AppIcon.appiconset"
    png(ios / "icon-1024.png", icon(1024), alpha=False)
    contents = {"images": [{"filename": "icon-1024.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}],
                "info": {"author": "xcode", "version": 1}}
    (ios / "Contents.json").write_text(json.dumps(contents, indent=2) + "\n")
    res = MOBILE / "android/app/src/main/res"
    for density, px in ANDROID.items():
        png(res / f"mipmap-{density}/ic_launcher.png", icon(px))
        png(res / f"mipmap-{density}/ic_launcher_round.png", icon(px, round_=True, pad=0.24))
        # adaptive foreground: a 108 dp canvas of which the launcher shows the middle ~66 dp
        png(res / f"mipmap-{density}/ic_launcher_foreground.png", icon(px * 108 // 48, pad=0.28, clear=True))
    anydpi = res / "mipmap-anydpi-v26"
    anydpi.mkdir(exist_ok=True)
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        (anydpi / name).write_text(ADAPTIVE)
    hex_bg = "".join(f"{v:02X}" for v in BG)
    (res / "values/ic_launcher_background.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">#{hex_bg}</color>\n'
        "</resources>\n")
    print(f"wrote {ios / 'icon-1024.png'} and {len(ANDROID) * 3} Android launcher icons + adaptive icon")


if __name__ == "__main__":
    main()
