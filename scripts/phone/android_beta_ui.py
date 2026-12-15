"""Beta UI check on an Android QA emulator: a clean install of the Release APK, first launch, the bundled French
pilot, the German pack downloaded in the app, quizzes answered offline in both courses, course switching and
relaunch; optionally the update from a German v1 pack. Every answer is typed into the real screen; the expected
answer is looked up in the same packs (ibeto.packs.lookup.quiz_items).

    .venv/bin/python -m scripts.phone.android_beta_ui --apk APK --de V2_PACK --fr FR_PACK --shots DIR
    .venv/bin/python -m scripts.phone.android_beta_ui --apk APK --de V2_PACK --fr FR_PACK --shots DIR --v1 V1_PACK
"""

import argparse
import re
import time
from pathlib import Path

from ibeto.packs.lookup import open_pack, quiz_items, units
from scripts.phone.android_ui import PACKAGE, Device

ASK = re.compile(r'How do you say "(.*)" in (?:German|French)\?', re.S)


def quiz(dev: Device, pack, unit_id: str, rounds: int = 6) -> dict:
    """Answer the open quiz: the course answer to the first question that can be typed (ASCII), and a wrong
    answer once. Returns what the app said."""
    items = dict(quiz_items(pack, unit_id))
    seen: set[str] = set()
    out = {"right": 0, "wrong": 0}
    for _ in range(rounds):
        deadline = time.monotonic() + 30
        cue = None
        while cue is None and time.monotonic() < deadline:
            asked = [m.group(1) for label, _ in dev.labels() for m in [ASK.search(label)] if m]
            fresh = [c for c in asked if c not in seen]
            cue = fresh[0] if fresh else None
            time.sleep(0.3)
        if cue is None:
            raise RuntimeError("No new quiz question shown")
        seen.add(cue)
        targets = items.get(cue)
        if targets is None:
            raise RuntimeError(f"The quiz asked {cue!r}, which is not a course item of {unit_id}")
        typable = [t for t in targets if t.isascii() and "'" not in t]
        give_right = bool(typable) and out["right"] == 0
        answer = typable[0] if give_right else "xyz"
        if not give_right and out["wrong"] and out["right"]:
            break
        before = sum("Right!" in label for label, _ in dev.labels())
        before_wrong = sum("Not quite." in label for label, _ in dev.labels())
        dev.tap("Your answer in", prefix=True)
        dev.type(answer)
        dev.tap("Send")
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            labels = dev.labels()
            if give_right and sum("Right!" in label for label, _ in labels) > before:
                out["right"] += 1
                break
            if not give_right and sum("Not quite." in label for label, _ in labels) > before_wrong:
                out["wrong"] += 1
                break
            time.sleep(0.3)
        else:
            raise RuntimeError(f"No verdict for {answer!r} to {cue!r}")
        if out["right"] and out["wrong"]:
            break
    if not (out["right"] and out["wrong"]):
        raise RuntimeError(f"Quiz not exercised in full: {out}")
    dev.tap("Stop quiz")
    return out


def lesson(dev: Device, pack, title_prefix: str) -> str:
    unit = next(u for u in units(pack) if u["title"].startswith(title_prefix))
    dev.tap("Course")
    dev.tap(unit["title"])
    dev.tap("Start this lesson")
    dev.find([unit["title"]])  # the lesson bar
    dev.tap("Quiz")
    return unit["id"]


def airplane(dev: Device, on: bool):
    dev.shell("cmd", "connectivity", "airplane-mode", "enable" if on else "disable")
    time.sleep(3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--apk", required=True)
    ap.add_argument("--de", required=True, help="the German pack the app downloads (for the expected answers)")
    ap.add_argument("--fr", required=True, help="the bundled French pack")
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--v1", help="German v1 pack: check the in-app update from it instead")
    args = ap.parse_args()
    dev = Device(args.serial)
    de, fr = open_pack(args.de), open_pack(args.fr)
    args.shots.mkdir(parents=True, exist_ok=True)
    airplane(dev, False)
    dev.run("uninstall", PACKAGE, check=False)
    dev.run("install", args.apk)
    print("clean install:", dev.shell("dumpsys", "package", PACKAGE).split("versionCode=")[1].split()[0])
    if args.v1:
        return update_from_v1(dev, args)

    # 1 first launch: German chosen, its pack offered; French reachable from the header
    dev.launch()
    dev.find(["Get the German pack"], prefix=True)
    dev.screenshot(args.shots / "a1_first_launch.png")
    # 2 French pilot, offline: nothing to download, no developer step
    airplane(dev, True)
    dev.switch("German", "French")
    dev.find(["Course language: French. French pilot pack: 3 chapters, 66 words"], prefix=True)
    fr_unit = lesson(dev, fr, "Salutations")
    print("French quiz offline:", fr_unit, quiz(dev, fr, fr_unit))
    dev.screenshot(args.shots / "a2_french_quiz.png")
    # 3 German: download the pack in the app, then quiz offline
    airplane(dev, False)
    dev.switch("French", "German")
    dev.tap("Get the German pack", prefix=True)
    dev.find(["Downloading the German pack"], 30, prefix=True)
    dev.find(["Course"], 900)
    dev.gone(["Downloading the German pack", "Get the German pack"], 60, prefix=True)
    dev.find(["German pack v2 · retrieval v2"], 10, contains=True)
    airplane(dev, True)
    de_unit = lesson(dev, de, "Kapitel 1")
    print("German quiz offline:", de_unit, quiz(dev, de, de_unit))
    dev.screenshot(args.shots / "a3_german_quiz.png")
    # 4 relaunch offline: German and its lesson come back; switch to French and back
    dev.launch()
    dev.find(["German"])
    dev.find([next(u["title"] for u in units(de) if u["id"] == de_unit)])
    dev.switch("German", "French")
    dev.launch()
    dev.find(["French"])
    dev.switch("French", "German")
    dev.screenshot(args.shots / "a4_relaunch.png")
    airplane(dev, False)
    print("Passed: first launch, French offline quiz, German download + offline quiz, switch, relaunch")


def update_from_v1(dev: Device, args):
    """A German v1 pack sideloaded where a release build can read it; the reply language is set first."""
    ext = f"/sdcard/Android/data/{PACKAGE}/files/packs"
    dev.launch()
    dev.find(["Get the German pack"], prefix=True)
    dev.shell("mkdir", "-p", ext)
    dev.run("push", args.v1, f"{ext}/de.pack.sqlite")
    dev.tap("English")
    dev.tap("Español")
    dev.launch()
    dev.find(["Update to the German pack v2"], 120, prefix=True)
    dev.find(["Español"])
    dev.find(["older German pack"], 5, contains=True)
    dev.screenshot(args.shots / "b1_v1_offered.png")
    dev.tap("Update to the German pack v2", prefix=True)
    dev.find(["Downloading the German pack"], 30, prefix=True)
    dev.gone(["Downloading the German pack", "Update to the German pack"], 900, prefix=True)
    dev.find(["German pack v2 · retrieval v2"], 10, contains=True)
    dev.launch()
    dev.find(["Español"])
    dev.find(["German pack v2 · retrieval v2"], 30, contains=True)
    time.sleep(5)
    if any(label.startswith("Update to the German pack") for label, _ in dev.labels()):
        raise RuntimeError("Update still offered after relaunch")
    dev.screenshot(args.shots / "b2_v2_installed.png")
    print("Passed: v1 detected, update offered, v2 installed in the app, reply language kept, not offered again")


if __name__ == "__main__":
    main()
