"""Starter flashcards on an Android QA emulator (clean install of the Release APK, the bundled French pack):
starting a chapter opens its 10 words first; each card shows a course word, Listen, the meaning, and the four
answers with their intervals; Again asks the card again in the session; after the 10 words "Start the lesson" opens
Beto's practice in the chat. Then a word answered Again and left is due a minute later: the chat row says "1 word to
review", the chat header counts it, both survive a relaunch, and the class screen's Words reviews it."""

import argparse
import sqlite3
import time
from pathlib import Path

from scripts.phone.android_ui import DEFAULT_ADB, PACKAGE, Device

FR_PACK = Path(__file__).resolve().parents[2] / "mobile/assets/packs/fr.pack.sqlite"


def chapter(db, n):
    unit_id, title = db.execute("SELECT id, title FROM unit ORDER BY ord LIMIT 1 OFFSET ?", (n,)).fetchone()
    targets = {t for (t,) in db.execute("SELECT target FROM unit_vocab WHERE unit_id = ?", (unit_id,))}
    return title, targets


def start_chapter(dev: Device, title: str):
    dev.open_chat("French")
    dev.chapters()
    dev.tap_scrolling(title)
    dev.tap_id("start-chapter")


def front(dev: Device, targets: set) -> str:
    word = dev.by_id("card-front")[0]
    if not all(w in targets for w in word.split(" · ")):
        raise RuntimeError(f"card {word!r} is not a word of the chapter")
    return word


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

    dev.run("uninstall", PACKAGE, check=False)
    dev.run("install", args.apk)
    dev.launch()
    pid = None

    # 1. a chapter starts with its words
    title, targets = chapter(db, 1)
    start_chapter(dev, title)
    seen = [front(dev, targets)]
    pid = dev.shell("pidof", PACKAGE).strip()
    dev.screenshot(args.shots / "w1_card.png")
    if "card-listen" in dev.ids():
        dev.tap_fixed("card-listen")
        time.sleep(1.5)
    dev.tap_fixed("card-show")
    dev.by_id("card-back")
    answers = {a: dev.by_id(f"card-{a}")[0] for a in ("again", "hard", "good", "easy")}
    dev.screenshot(args.shots / "w2_answers.png")
    print("answers:", {a: label for a, label in answers.items()})
    dev.tap_fixed("card-again")  # asked again at the end of the session
    for _ in range(10):
        seen.append(front(dev, targets))
        dev.tap_fixed("card-show")
        dev.tap_fixed("card-good")
    if seen[-1] != seen[0] or len(set(seen)) != 10:
        raise RuntimeError(f"expected 10 words with the first one again last, got {seen}")
    dev.by_id("words-done")
    dev.screenshot(args.shots / "w3_done.png")
    dev.tap_fixed("words-lesson")
    dev.by_id("score")  # build 8: Beto starts the practice in the chat
    dev.screenshot(args.shots / "w4_practice.png")
    dev.tap_fixed("stop-quiz")
    print(f"Passed: {title}: 10 words {seen[:10]}, Again asked again last, then Beto's practice")

    # 2. a word left due: counted on the chat row and the Words button, also after a relaunch
    dev.tap_top("‹ Close")
    title2, targets2 = chapter(db, 2)
    dev.chapters()
    dev.tap_scrolling(title2)
    dev.tap_id("start-chapter")
    word = front(dev, targets2)
    dev.tap_fixed("card-show")
    dev.tap_fixed("card-again")
    dev.tap("‹ Close")
    if "stop-quiz" in dev.ids():
        dev.tap_fixed("stop-quiz")
    time.sleep(75)  # Again: due in 1 minute; the chat list re-reads the clock each minute
    dev.to_tab("chats")
    label = dev.by_id("due-fr", 90)[0]
    if label != "1 word to review":
        raise RuntimeError(f"chat row says {label!r}")
    dev.screenshot(args.shots / "w5_chat_row.png")
    dev.launch()
    dev.to_tab("chats")
    if dev.by_id("due-fr", 30)[0] != "1 word to review":
        raise RuntimeError("the due word was lost on relaunch")
    dev.open_chat("French")
    if dev.by_id("head-due")[0] != "1":
        raise RuntimeError(f"header count: {dev.by_id('head-due')[0]!r}")
    dev.class_row("words")
    if front(dev, targets2) != word:
        raise RuntimeError("the review is not the word left due")
    dev.screenshot(args.shots / "w6_review.png")
    crashes = dev.run("logcat", "-d", "-b", "crash", check=False)
    if PACKAGE in crashes:
        raise RuntimeError("crash log mentions iBeto:\n" + crashes[-2000:])
    print(f"Passed: {word!r} due after a minute: chat row, relaunch, Words button, review (pid {pid})")


if __name__ == "__main__":
    main()
