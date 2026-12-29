"""Beta UI check on an Android QA emulator: a clean install of the Release APK, first launch, the bundled French
pilot, the German pack downloaded in the app, quizzes answered offline in both courses, course switching and
relaunch; optionally the update from a German v1 pack. Every answer is typed into the real screen; the expected
answer is looked up in the same packs (ibeto.packs.lookup.quiz_items).

    .venv/bin/python -m scripts.phone.android_beta_ui --apk APK --de V2_PACK --fr FR_PACK --shots DIR
    .venv/bin/python -m scripts.phone.android_beta_ui --apk APK --de V2_PACK --fr FR_PACK --shots DIR --v1 V1_PACK
"""

import argparse
import json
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
        dev.above_keyboard("message")
        if "send" in dev.ids():
            raise RuntimeError("Send shown with nothing to send")
        dev.type(answer)
        dev.above_keyboard("send")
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
    dev.tap_fixed("stop-quiz")
    return out


def lesson(dev: Device, pack, title_prefix: str) -> str:
    unit = next(u for u in units(pack) if u["title"].startswith(title_prefix))
    dev.chapters()
    dev.tap_scrolling(unit["title"])
    dev.tap_id("start-chapter")
    dev.find([unit["title"]])  # the lesson bar
    dev.tap("Quiz")
    return unit["id"]


def run_step(dev: Device, scn: str, title: str, st: dict, shots: Path) -> dict:
    """One planned step of the lesson path (scripts/phone/course_plan.py), on screen; returns what was done."""
    ord_ = st["ord"]
    dev.tap_id(f"step-{ord_}")
    dev.find([st["title"]], 20)
    if st.get("reading"):
        dev.screenshot(shots / f"{scn}_s{ord_}_reading.png")
        dev.tap_id("reading-done")
        return back_to_steps(dev, title) or {"ord": ord_, "read": True}
    if st.get("play"):
        dev.tap_id("play")
        dev.find(["■ Stop"], 10, contains=True)  # a bundled recording is playing
        dev.screenshot(shots / f"{scn}_s{ord_}_playing.png")
        dev.tap_id("play")
        dev.find(["▶ Play the recording"], 10, contains=True)
    done = []
    for i, x in enumerate(st["inputs"]):
        x = (x | x["android"] if x["android"] else None) if "android" in x else x  # adb types ASCII only
        if x is None:  # a French answer adb cannot type (no ASCII form): leave the step unfinished
            return back_to_steps(dev, title) or {"ord": ord_, "items": done, "finished": False}
        prompt = dev.by_id("item-prompt")[0]
        if prompt != st["inputs"][i]["prompt"]:
            raise RuntimeError(f"{scn} step {ord_} item {i}: shown {prompt!r}, planned {st['inputs'][i]['prompt']!r}")
        if x["do"] == "self":
            if x.get("play"):
                dev.tap("▶ Listen", 10, prefix=True)
                dev.find(["■ Stop"], 10, contains=True)
                dev.screenshot(shots / f"{scn}_s{ord_}_i{i}_listening.png")
                dev.tap("■ Stop", 10, prefix=True)
            dev.tap_id("show-reference")
            dev.tap_id("self-ok")
            done.append("self")
            continue
        if x["do"] == "choice":
            dev.tap_id(f"choice-{x['text']}")
        else:
            dev.tap_id("answer")
            if x["text"].isascii():
                dev.type(x["text"])
            else:
                dev.type_ja(x["text"])
            dev.shell("input", "keyevent", "66")  # Enter: submit (the field checks the answer)
        said = dev.by_id("verdict")[0]
        if said != x["says"]:
            dev.screenshot(shots / f"{scn}_s{ord_}_i{i}_unexpected.png")
            raise RuntimeError(f"{scn} step {ord_} item {i} {x['text']!r}: said {said!r}, planned {x['says']!r}")
        if said != "Right.":
            dev.screenshot(shots / f"{scn}_s{ord_}_i{i}_verdict.png")
        done.append(said)
        dev.tap_id("next")
    if st["finish"]:
        score = dev.by_id("activity-score")[0]
        want = st.get("score_android") or st["score"]
        if score != want:
            raise RuntimeError(f"{scn} step {ord_}: score {score!r}, planned {want!r}")
        dev.screenshot(shots / f"{scn}_s{ord_}_score.png")
        dev.tap_id("activity-finish")
    return back_to_steps(dev, title) or {"ord": ord_, "items": done, "finished": st["finish"]}


def back_to_steps(dev: Device, title: str):
    if f"‹ {title}" in [label for label, _ in dev.labels()]:
        dev.tap(f"‹ {title}")
    dev.by_id("lesson-status")


def open_steps(dev: Device, title: str):
    """A chapter's step list: start it from Chapters; Beto then opens its words (closed here) or, for a chapter
    without a word list, its steps; the class screen's Lesson steps opens them in either case."""
    dev.chapters()
    dev.tap_scrolling(title, prefix=True)
    dev.tap_id("start-chapter")
    end = time.monotonic() + 30
    while time.monotonic() < end:
        ids = dev.ids()
        if "lesson-status" in ids:
            return
        if "words-count" in ids or "words-done" in ids:
            dev.tap("‹ Close")
            break
        time.sleep(0.4)
    else:
        raise RuntimeError(f"{title}: neither its words nor its steps opened")
    dev.class_row("steps")
    dev.by_id("lesson-status")


def ticked(dev: Device, ord_: int) -> bool:
    return dev.on_screen(f"step-{ord_}")[0].startswith("✓")


def course_paths(dev: Device, plan: dict, shots: Path) -> dict:
    """Every planned chapter (French, the Japanese preview typed through the Japanese IME, English, Spanish), offline;
    the German pack is in place; then a relaunch keeps the course and the finished steps. German's practice with Beto
    is android_practice_test.py's."""
    report, current = {}, None
    for scn in plan["scenarios"]:
        name = scn["row"].split(",")[0].split(" (")[0]
        if name != current:
            dev.switch_row(current, scn["row"], name)
            current = name
        open_steps(dev, scn["title"])
        dev.screenshot(shots / f"{scn['name']}_steps.png")
        report[scn["name"]] = [run_step(dev, scn["name"], scn["title"], st, shots) for st in scn["steps"]]
        for r in report[scn["name"]]:
            if (r.get("finished") or r.get("read")) and not ticked(dev, r["ord"]):
                raise RuntimeError(f"{scn['name']} step {r['ord']} not ticked")
        dev.screenshot(shots / f"{scn['name']}_done.png")
        dev.tap_top("‹ Close")
    dev.to_tab("profile")
    dev.find(["German pack v2 · retrieval v2"], 30, contains=True)
    last = plan["scenarios"][-1]
    name = last["row"].split(",")[0].split(" (")[0]
    dev.switch_row("German", last["row"], name)
    dev.launch()
    dev.by_id("chat-de", 60)
    dev.open_chat(name)
    open_steps(dev, last["title"])
    kept = [r["ord"] for r in report[last["name"]] if r.get("finished") or r.get("read")]
    if not all(ticked(dev, o) for o in kept):
        raise RuntimeError("finished steps lost after relaunch")
    dev.screenshot(shots / "relaunch_progress_kept.png")
    report["relaunch_kept"] = kept
    return report


def airplane(dev: Device, on: bool):
    dev.shell("cmd", "connectivity", "airplane-mode", "enable" if on else "disable")
    time.sleep(3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--apk", help="the Release APK (required unless --paths)")
    ap.add_argument("--de", required=True, help="the German pack the app downloads (for the expected answers)")
    ap.add_argument("--fr", help="the bundled French pack (the full-run checks)")
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--v1", help="German v1 pack: check the in-app update from it instead")
    ap.add_argument("--paths", type=Path, help="plan.json (scripts/phone/course_plan.py): run the lesson paths on "
                    "the installed app, offline, and stop")
    args = ap.parse_args()
    if args.paths:
        dev = Device(args.serial)
        args.shots.mkdir(parents=True, exist_ok=True)
        plan = json.loads(args.paths.read_text(encoding="utf-8"))
        plan["german"]["pack"] = args.de
        airplane(dev, True)
        try:
            dev.launch()
            report = course_paths(dev, plan, args.shots)
        finally:
            airplane(dev, False)
        (args.shots / "paths_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
        print("Passed: lesson paths", json.dumps(report, ensure_ascii=False)[:600])
        return
    dev = Device(args.serial)
    de, fr = open_pack(args.de), open_pack(args.fr)
    args.shots.mkdir(parents=True, exist_ok=True)
    airplane(dev, False)
    dev.run("uninstall", PACKAGE, check=False)
    dev.run("install", args.apk)
    print("clean install:", dev.shell("dumpsys", "package", PACKAGE).split("versionCode=")[1].split()[0])
    if args.v1:
        return update_from_v1(dev, args)

    # 1 first launch: a chat per course; German's pack offered in its chat
    dev.launch()
    dev.by_id("chat-fr", 60)
    dev.open_chat("German")
    dev.find(["Get the German pack"], prefix=True)
    dev.screenshot(args.shots / "a1_first_launch.png")
    # 2 French pilot, offline: nothing to download, no developer step
    airplane(dev, True)
    dev.switch("German", "French")
    dev.find(["Hi! 👋 I'm Beto."], prefix=True)  # Beto's hello (build 9: no "Course language" legend)
    fr_unit = lesson(dev, fr, "Salutations")
    print("French quiz offline:", fr_unit, quiz(dev, fr, fr_unit))
    dev.screenshot(args.shots / "a2_french_quiz.png")
    # 3 German: download the pack in the app, then quiz offline
    airplane(dev, False)
    dev.switch("French", "German")
    dev.tap("Get the German pack", prefix=True)
    dev.find(["Downloading the German pack"], 30, prefix=True)
    dev.by_id("open-class", 900)
    dev.gone(["Downloading the German pack", "Get the German pack"], 60, prefix=True)
    airplane(dev, True)
    de_unit = lesson(dev, de, "Kapitel 1")
    print("German quiz offline:", de_unit, quiz(dev, de, de_unit))
    dev.screenshot(args.shots / "a3_german_quiz.png")
    # 4 relaunch offline: German's chat keeps its chapter; switch to French and back
    dev.launch()
    dev.open_chat("German")
    dev.find([next(u["title"] for u in units(de) if u["id"] == de_unit)])
    dev.switch("German", "French")
    dev.launch()
    dev.open_chat("French")
    dev.switch("French", "German")
    dev.screenshot(args.shots / "a4_relaunch.png")
    airplane(dev, False)
    print("Passed: first launch, French offline quiz, German download + offline quiz, switch, relaunch")


def update_from_v1(dev: Device, args):
    """A German v1 pack sideloaded where a release build can read it; the reply language is set first."""
    ext = f"/sdcard/Android/data/{PACKAGE}/files/packs"
    dev.launch()
    dev.to_tab("profile")
    dev.find(["Get the German pack"], prefix=True)
    dev.shell("mkdir", "-p", ext)
    dev.run("push", args.v1, f"{ext}/de.pack.sqlite")
    dev.tap_fixed("reply-Spanish")
    dev.launch()
    dev.to_tab("profile")
    dev.find(["Update to the German pack v2"], 120, prefix=True)
    if not dev.selected("reply-Spanish"):
        raise RuntimeError("Spanish replies not kept")
    dev.find(["older German pack"], 5, contains=True)
    dev.screenshot(args.shots / "b1_v1_offered.png")
    dev.tap("Update to the German pack v2", prefix=True)
    dev.find(["Downloading the German pack"], 30, prefix=True)
    dev.gone(["Downloading the German pack", "Update to the German pack"], 900, prefix=True)
    dev.find(["German pack v2 · retrieval v2"], 10, contains=True)
    dev.launch()
    dev.to_tab("profile")
    if not dev.selected("reply-Spanish"):
        raise RuntimeError("Spanish replies not kept after the update")
    dev.find(["German pack v2 · retrieval v2"], 30, contains=True)
    time.sleep(5)
    if any(label.startswith("Update to the German pack") for label, _ in dev.labels()):
        raise RuntimeError("Update still offered after relaunch")
    dev.screenshot(args.shots / "b2_v2_installed.png")
    print("Passed: v1 detected, update offered, v2 installed in the app, reply language kept, not offered again")


if __name__ == "__main__":
    main()
