"""Beto leads the lesson, in every course (French, Japanese, English and Spanish bundled, German's pack downloaded
in the app), on an Android QA emulator with a clean install of the Release APK. Per course: the chat opens with
Beto's hello (no "Course language" legend) and its header has no lesson buttons; a chapter started from the class
screen gets a hello from Beto, then its 10 words, then Beto's lead-in and the first gap in their own messages, each
after a "writing…" pause (never all at once); a hello back to Beto is not judged (the same gap comes again); a near
miss gets its letters marked and comes back later; "how do I say …?" mid-round is answered from the course and the
open gap is asked again; the round ends with the score and the plan goes on: the first note in a short piece
with buttons (Tell me more / Got it / Skip), the class screen shows the plan, and after the app is closed and
opened Beto welcomes back and Continue brings the plan and its step.
Answers are typed as a learner would (adb input; Japanese through Gboard's romaji keyboard); a Latin-script answer
with letters adb cannot type (ü, é, ß, ¿) is skipped ("skip")."""

import argparse
import re
import sqlite3
import time
from pathlib import Path

from scripts.phone.android_ui import DEFAULT_ADB, PACKAGE, Device

PACKS = Path(__file__).resolve().parents[2] / "mobile/assets/packs"

# per course: chat name, the chapter (offset in course order), what the learner says back to Beto's lead-in, the
# "how do I say" question and a form the course's answer must hold. A chapter with at least 10 words (the word cards):
# English's first has 7, Spanish's first none.
COURSES = {
    "fr": {"name": "French", "chapter": 1, "social": "Salut", "ask": "how do I say where are you from?", "holds": "Vous êtes d'où"},
    "ja": {"name": "Japanese", "chapter": 0, "social": "ok", "ask": "how do I say house?", "holds": "いえ"},
    "de": {"name": "German", "chapter": 0, "social": "Hallo", "ask": "how do I say where are you from?", "holds": "Woher kommst du?"},
    "en": {"name": "English", "chapter": 2, "social": "Hi", "ask": "how do I say the main meal of the day?", "holds": "dinner"},
    "es": {"name": "Spanish", "chapter": 1, "social": "Hola", "ask": "how do I say where are you from?", "holds": "¿De dónde eres?"},
}


def answers_by_gloss(db, unit_id):
    """gloss -> the course's first form, brackets out (what the app accepts as the whole answer)."""
    out = {}
    for target, gloss in db.execute("SELECT target, gloss FROM unit_vocab WHERE unit_id = ? ORDER BY ord", (unit_id,)):
        out.setdefault(gloss, re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", target)).strip())
    return out


def newest_ask(dev: Device):
    """The newest gap: (shown, gloss), the lowest bubble on screen that is a gap (Beto sends each in its own message)."""
    best = None
    for label, bounds in dev.labels():
        m = re.search(r"([^\n]+)\n“(.+)”$", label)  # a gloss may quote: “Hello (“good day”).”
        if m:
            y = int(re.findall(r"\d+", bounds)[3])
            if best is None or y > best[0]:
                best = (y, m.group(1), m.group(2))
    if not best:
        raise RuntimeError("no practice item on screen")
    return best[1], best[2]


def settle(dev: Device, timeout=20):
    """Until Beto has finished: no "writing…" (its Stop button) for a moment."""
    time.sleep(0.5)
    end = time.time() + timeout
    while time.time() < end:
        if "stop" not in dev.ids():
            return
        time.sleep(0.3)
    raise RuntimeError(f"Beto still writing after {timeout}s")


def send(dev: Device, text: str, lang: str = "en"):
    dev.tap_fixed("message")
    if lang == "ja" and not text.isascii():
        dev.type_ja(text)
    else:
        dev.type(text)
    dev.tap_fixed("send")
    settle(dev)


def typable(lang: str, want: str) -> bool:
    return lang == "ja" or want.isascii()


def near_miss(lang: str, want: str) -> str | None:
    """A near miss of the gap word (the app blanks the longest, the last of equal length): its last letter changed (in kana: another vowel kana)."""
    word = max(reversed(re.findall(r"[\w'’]+", want)), key=len)  # the gap: the longest word, the last of equals
    if len(word) < 3:
        return None
    if lang == "ja":
        return word[:-1] + ("う" if word[-1] != "う" else "あ")
    return word[:-1] + ("x" if word[-1] != "x" else "y")


def ensure_gone(dev: Device, texts):
    shown = [label for label, _ in dev.labels() if any(t in label for t in texts)]
    if shown:
        raise RuntimeError(f"should not be shown: {shown}")


def course_run(dev: Device, lang: str, shots: Path):
    c = COURSES[lang]
    db = sqlite3.connect(c["pack"])
    unit_id, title = db.execute("SELECT id, title FROM unit ORDER BY ord LIMIT 1 OFFSET ?", (c["chapter"],)).fetchone()
    answers = answers_by_gloss(db, unit_id)

    # 1. the chat opens with Beto's hello, no legend; the header has no lesson buttons and opens the class screen
    dev.open_chat(c["name"])
    if lang == "de":  # German's pack is downloaded in the app, as a learner gets it
        dev.tap("Get the German pack", prefix=True)
        dev.find(["Downloading the German pack"], 30, prefix=True)
        dev.gone(["Downloading the German pack", "Get the German pack"], 900, prefix=True)
    dev.find(["Hi! 👋 I'm Beto."], prefix=True)
    ensure_gone(dev, ["Course language"])
    ids = dev.ids()
    gone = [i for i in ("open-words", "open-lessons", "open-path") if i in ids]
    if gone:
        raise RuntimeError(f"removed header buttons still shown: {gone}")
    dev.tap_fixed("open-class")
    dev.by_id("class-chapters")
    dev.find(["No chapter open. Pick one in Chapters."])
    dev.tap_id("class-chapters")
    dev.tap_scrolling(title)
    dev.tap_id("start-chapter")

    # 2. Beto's hello, then (after it) the chapter's words; then its lead-in and the first gap, one after the other
    dev.by_id("card-show")  # the words open after Beto's hello (checked in the chat below)
    for _ in range(10):
        dev.tap_fixed("card-show")
        dev.tap_fixed("card-good")
    dev.tap_fixed("words-lesson")
    t0 = time.time()
    dev.find(["Nice, you've seen its words!"], prefix=True)
    lead_in = time.time() - t0
    settle(dev)
    if dev.by_id("score")[0] != "0/0":
        raise RuntimeError("the round did not start at 0/0")
    shown, gloss = newest_ask(dev)
    dev.find(["Hi! 👋 Today:"], 5, prefix=True)  # Beto's hello came before the words
    dev.screenshot(shots / f"{lang}_1_round_start.png")

    # 3. a hello back to Beto: not judged, the same gap again
    send(dev, c["social"])
    dev.find(["😊 Here you go:"], contains=True)
    if newest_ask(dev) != (shown, gloss) or dev.by_id("score")[0] != "0/0":
        raise RuntimeError(f"a hello was judged: {newest_ask(dev)} score {dev.by_id('score')[0]}")
    ensure_gone(dev, ["Not quite"])

    # 4. a near miss: letters marked, the item comes back
    for _ in range(12):
        want = answers[gloss]
        near = near_miss(lang, want) if typable(lang, want) else None
        if near:
            break
        send(dev, "skip")
        shown, gloss = newest_ask(dev)
    else:
        raise RuntimeError("no item to miss")
    send(dev, near, lang)
    letters = dev.by_id("letters")[0]
    dev.find(["This one comes back later."], contains=True)
    print(f"{lang}: near miss {near!r} for {shown!r}: letters {letters!r}")
    dev.screenshot(shots / f"{lang}_2_letters.png")

    # 5. a question mid-round: answered from the course, then the open item again
    open_ask = newest_ask(dev)
    send(dev, c["ask"])
    dev.find([f"In {c['name']}, from the course:", f"The closest the {c['name']} course has:"], 30, prefix=True)
    dev.find([c["holds"]], contains=True)
    if newest_ask(dev) != open_ask:
        raise RuntimeError(f"after the question Beto asked {newest_ask(dev)}, not the open {open_ask}")
    dev.find(["Back to our gap:"])
    dev.screenshot(shots / f"{lang}_3_how_say.png")

    # 6. the rest of the round; its end: the score, then the plan goes on with the first note, one piece, with buttons
    for _ in range(40):
        if any(label.startswith("📖 ") for label, _ in dev.labels()):
            break
        shown, gloss = newest_ask(dev)
        want = answers[gloss]
        send(dev, want if typable(lang, want) else "skip", lang)
    else:
        raise RuntimeError("the round never ended")
    ids = dev.ids()  # the buttons are under the newest message: read them before scrolling up
    for _ in range(6):  # the score is above the note piece: scroll the chat back to it
        if any(label.startswith("Round over:") for label, _ in dev.labels()):
            break
        dev.shell("input", "swipe", "540", "900", "540", "1300", "300")
        time.sleep(0.4)
    over = dev.find(["Round over:"], 5, prefix=True)[0]
    for _ in range(6):  # and back down to the buttons
        dev.shell("input", "swipe", "540", "1300", "540", "700", "300")
        time.sleep(0.3)
    if "reply-next" not in ids or "reply-skip" not in ids:
        raise RuntimeError(f"no quick replies under the note piece: {sorted(i for i in ids if i.startswith('reply-'))}")
    if "score" in ids:
        raise RuntimeError("the quiz bar is shown during a grammar step")
    dev.screenshot(shots / f"{lang}_4_note_piece.png")

    # 7. step by step: more (if the note has more), got it, skip; each by its button
    if "reply-more" in ids:
        dev.tap_id("reply-more")
        settle(dev)
        dev.find([" · 2/"], contains=True)
    dev.tap_id("reply-next")
    settle(dev)
    dev.tap_id("reply-skip")
    settle(dev)
    dev.screenshot(shots / f"{lang}_5_steps.png")

    # 8. the class screen shows the plan
    dev.tap_fixed("open-class")
    dev.find([title])
    plan = dev.by_id("class-plan")[0]
    if "✓ Words · ✓ Gaps" not in plan:
        raise RuntimeError(f"class screen plan: {plan!r}")
    dev.screenshot(shots / f"{lang}_6_class_plan.png")
    dev.tap_fixed("class-close")

    # 9. the app closed and opened again (chats are not kept): Beto welcomes back; Continue gives the plan and the step
    dev.shell("am", "force-stop", PACKAGE)
    dev.launch()
    dev.open_chat(c["name"])
    dev.find(["Welcome back! 👋 We were on"], 20, prefix=True)
    ensure_gone(dev, ["Hi! 👋 I'm Beto."])
    dev.tap_id("reply-continue")
    settle(dev)
    dev.find(["Here's our plan for"], prefix=True)
    dev.screenshot(shots / f"{lang}_7_welcome_back.png")
    return f"{c['name']} {title}: {over!r}, steps by button, plan on the class screen ({plan!r}), welcome back " \
        f"(lead-in {lead_in:.1f}s after the words)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--de", type=Path, required=True, help="a local copy of the German pack the app downloads "
                        "(models.ts PACKS), for the expected answers")
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--adb", default=DEFAULT_ADB)
    parser.add_argument("--shots", type=Path, required=True)
    parser.add_argument("--courses", default="fr,ja,en,es,de")
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    for lang, c in COURSES.items():
        c["pack"] = args.de if lang == "de" else PACKS / f"{lang}.pack.sqlite"
    dev = Device(args.serial, args.adb)
    dev.run("uninstall", PACKAGE, check=False)
    dev.run("install", args.apk)
    dev.launch()
    passed = [course_run(dev, lang, args.shots) for lang in args.courses.split(",")]
    crashes = dev.run("logcat", "-d", "-b", "crash", check=False)
    if PACKAGE in crashes:
        raise RuntimeError("crash log mentions the app:\n" + crashes[-2000:])
    print("Passed: " + "; ".join(passed))


if __name__ == "__main__":
    main()
