"""Beto leads the lesson, on an Android QA emulator (clean install of the Release APK, the bundled French pack): the
chat header has no lesson buttons and opens the class screen; a chapter started from Chapters shows its 10 words,
then Beto starts the fill-in-the-blank round in the chat by itself; a near-miss answer gets its letters marked and
comes back later; "how do I say where are you from?" mid-round is answered from the course (Chapitre 01/02) and the
open item is asked again; the round ends with the score, the chapter's first grammar note and the word quiz.
Answers are typed as a learner would (adb input); items whose answer has non-ASCII letters are skipped ("skip")."""

import argparse
import re
import sqlite3
import time
from pathlib import Path

from scripts.phone.android_ui import DEFAULT_ADB, PACKAGE, Device

FR_PACK = Path(__file__).resolve().parents[2] / "mobile/assets/packs/fr.pack.sqlite"


def answers_by_gloss(db, unit_id):
    """gloss -> the course's first form, brackets out (what the app accepts as the whole answer)."""
    out = {}
    for target, gloss in db.execute("SELECT target, gloss FROM unit_vocab WHERE unit_id = ? ORDER BY ord", (unit_id,)):
        out.setdefault(gloss, re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", target)).strip())
    return out


def newest_ask(dev: Device):
    """The newest message's open item: (shown, gloss) from its last two lines (the lowest bubble on screen)."""
    best = None
    for label, bounds in dev.labels():
        m = re.search(r"([^\n]+)\n“([^”]+)”$", label)
        if m:
            y = int(re.findall(r"\d+", bounds)[3])
            if best is None or y > best[0]:
                best = (y, m.group(1).replace("Next: ", "").replace("Back to the practice: ", ""), m.group(2))
    if not best:
        raise RuntimeError("no practice item on screen")
    return best[1], best[2]


def send(dev: Device, text: str):
    dev.tap_fixed("message")
    dev.type(text)
    dev.tap_fixed("send")
    time.sleep(1.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--adb", default=DEFAULT_ADB)
    parser.add_argument("--shots", type=Path, required=True)
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    dev = Device(args.serial, args.adb)
    db = sqlite3.connect(FR_PACK)
    unit_id, title = db.execute("SELECT id, title FROM unit ORDER BY ord LIMIT 1 OFFSET 1").fetchone()
    answers = answers_by_gloss(db, unit_id)

    dev.run("uninstall", PACKAGE, check=False)
    dev.run("install", args.apk)
    dev.launch()

    # 1. the header: no lesson buttons; it opens the class screen
    dev.open_chat("French")
    ids = dev.ids()
    gone = [i for i in ("open-words", "open-lessons", "open-path") if i in ids]
    if gone:
        raise RuntimeError(f"removed header buttons still shown: {gone}")
    dev.tap_fixed("open-class")
    dev.by_id("class-chapters")
    dev.find(["No chapter open. Pick one in Chapters."])
    dev.screenshot(args.shots / "p1_class_empty.png")
    dev.tap_id("class-chapters")
    dev.tap_scrolling(title)
    dev.tap_id("start-chapter")

    # 2. its 10 words, then Beto starts the round by itself
    for _ in range(10):
        dev.tap_fixed("card-show")
        dev.tap_fixed("card-good")
    dev.tap_fixed("words-lesson")
    if dev.by_id("score")[0] != "0/0":
        raise RuntimeError("the round did not start at 0/0")
    dev.find(["Let's practise the words of"], prefix=True)
    dev.screenshot(args.shots / "p2_round_start.png")

    # 3. a near miss: letters marked, the item comes back
    shown, gloss = newest_ask(dev)
    want = answers[gloss]
    while not want.isascii():
        send(dev, "skip")
        shown, gloss = newest_ask(dev)
        want = answers[gloss]
    word = max(re.findall(r"[A-Za-z']+", want), key=len)
    near = word[:-1] + ("x" if word[-1] != "x" else "y")
    send(dev, near)
    letters = dev.by_id("letters")[0]
    dev.find(["This one comes back later."], contains=True)
    print(f"near miss {near!r} for {shown!r}: letters {letters!r}")
    dev.screenshot(args.shots / "p3_letters.png")

    # 4. a question mid-round: answered from the course, then the open item again
    open_shown, open_gloss = newest_ask(dev)
    send(dev, "how do I say where are you from?")
    dev.find(["In French, from the course:"], 30, prefix=True)
    dev.find(["Vous êtes d'où"], contains=True)
    back_shown, back_gloss = newest_ask(dev)
    if (back_shown, back_gloss) != (open_shown, open_gloss):
        raise RuntimeError(f"after the question Beto asked {back_shown!r}, not the open {open_shown!r}")
    dev.find(["Back to the practice:"], prefix=True)
    dev.screenshot(args.shots / "p4_how_say.png")

    # 5. the rest of the round, then the note and the word quiz
    for _ in range(40):
        if any("Now without gaps" in label for label, _ in dev.labels()):
            break
        shown, gloss = newest_ask(dev)
        want = answers[gloss]
        send(dev, want if want.isascii() else "skip")
    else:
        raise RuntimeError("the round never ended")
    dev.find(["Now without gaps"], contains=True)
    if dev.by_id("score")[0] != "0/0":
        raise RuntimeError("the word quiz did not start")
    dev.screenshot(args.shots / "p5_note_quiz.png")
    for _ in range(4):  # the score is above the note: scroll the chat back to it
        if any(label.startswith("Round over:") for label, _ in dev.labels()):
            break
        dev.shell("input", "swipe", "540", "900", "540", "1300", "300")
        time.sleep(0.4)
    over = dev.find(["Round over:"], 5, prefix=True)[0]
    dev.find(["Now a little grammar from the chapter:"], prefix=True)
    dev.screenshot(args.shots / "p5_round_over.png")

    # 6. the class screen with the chapter open
    dev.tap_fixed("open-class")
    dev.find([title])
    dev.find(["Starter words: 10 of 10 learned"])
    dev.screenshot(args.shots / "p6_class_open.png")
    dev.tap_fixed("class-close")
    crashes = dev.run("logcat", "-d", "-b", "crash", check=False)
    if PACKAGE in crashes:
        raise RuntimeError("crash log mentions the app:\n" + crashes[-2000:])
    print(f"Passed: {title}: class screen, 10 words, round started by Beto, letters on a near miss, "
          f"'how do I say' from the course with the item asked again, {over!r}, note, word quiz")


if __name__ == "__main__":
    main()
