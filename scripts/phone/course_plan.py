"""The on-screen course check, written as a plan both UI drivers follow (ios_beta_ui.py through
mobile/ios/IBetoUITests/BetaUITests.swift, and android_beta_ui.py): which chapters and steps to open and, for every
item, what to type or tap and the verdict the screen must show. Answers come from the shipped packs; the wrong forms
are the distinctions the checkers keep (accents in French and Spanish; Japanese small kana, voicing and script), each
placed once on the first item that allows it.

    .venv/bin/python -m scripts.phone.course_plan --de DE_PACK --out plan.json
"""

import argparse
import json
import sqlite3
import unicodedata
from pathlib import Path

from ibeto.packs.lookup import open_pack, quiz_items
from scripts.phone.android_ui import COURSE_IDS

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "mobile/assets/packs"
SAYS = {  # mobile/src/LessonView.tsx SAYS
    "right": "Right.", "accent": "Not accepted: check the accents.", "script": "Not accepted: write it in the script asked for.",
    "small": "Not accepted: mind the small letters (っ ゃ ゅ ょ).", "voicing": "Not accepted: mind the voicing marks (゛ ゜).",
    "wrong": "Not quite.",
}
SMALL = str.maketrans("っゃゅょ", "つやゆよ")
UNVOICED = str.maketrans("がぎぐげござじずぜぞだぢづでどばびぶべぼ", "かきくけこさしすせそたちつてとはひふへほ")

# (name, course row prefix in the picker, pack, chapter, [(step ord, finish?)])
SCENARIOS = [
    ("fr_first", "French, ", "fr", "fi-c00", [(1, False), (3, True), (4, True)]),  # vocabulary, reading, recordings
    ("fr_middle", "French, ", "fr", "fi-c07", [(3, True), (4, True), (17, False)]),  # grammar note + Testez-vous, dictogloss
    ("fr_last", "French, ", "fr", "fi-c13", [(18, False), (23, True)]),  # listening, chapter quiz
    ("ja", "Japanese (preview), ", "ja", "jpn-01", [(0, True), (4, True), (7, True)]),
    ("en_first", "English (preview), ", "en", "lle-l01", [(0, True), (1, True), (6, True), (8, True)]),  # reading,
    # listening with recordings, speaking (self-marked), chapter quiz
    ("en_last", "English (preview), ", "en", "lle2-l14", [(3, False), (5, True), (7, True)]),  # Level 2: vocabulary,
    # grammar with a recording, writing (self-marked)
    ("es_first", "Spanish, ", "es", "tr-0-01", [(0, True), (3, True), (7, False)]),  # recordings, reading, choices
    ("es_greetings", "Spanish, ", "es", "tr-0-02", [(0, True), (7, True)]),  # words with recordings, accents; quiz
    ("es_alphabet", "Spanish, ", "es", "tr-0-06", [(0, False), (2, True)]),  # pronunciation (one of three)
    ("es_no_quiz", "Spanish, ", "es", "tr-2-01", [(2, True)]),  # a chapter without a quiz
    ("es_last", "Spanish, ", "es", "tr-3-09", [(0, True), (3, True)]),
]
LATIN = {"fr", "en", "es"}  # the courses quizCheckFrench marks (mobile/src/pack.ts quizChecker): accents count


def strip_accents(s: str) -> str:
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD", s)
                                                if unicodedata.category(c) != "Mn"))


def katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def variants(lang: str, answer: str, accepted: list[str]) -> dict[str, str]:
    """The wrong forms of `answer` that the course's checker refuses with a reason (none of them accepted)."""
    out = {}
    if lang in LATIN:
        out["accent"] = strip_accents(answer)
    if lang == "ja" and all("ぁ" <= c <= "ゖ" or c in "。" for c in answer):
        out["small"], out["voicing"], out["script"] = answer.translate(SMALL), answer.translate(UNVOICED), katakana(answer)
    return {k: v for k, v in out.items() if v != answer and v not in accepted}


def step_plan(con: sqlite3.Connection, lang: str, unit: str, ord_: int, finish: bool) -> dict:
    s = con.execute("SELECT s.kind, s.note_id, s.activity_id, coalesce(a.title, n.title), a.grading, a.audio_id "
                    "FROM step s LEFT JOIN activity a ON a.id = s.activity_id LEFT JOIN note n ON n.id = s.note_id "
                    "WHERE s.unit_id = ? AND s.ord = ?", (unit, ord_)).fetchone()
    kind, note, act, title, grading, audio = s
    out = {"ord": ord_, "kind": kind, "title": title, "finish": finish}
    if note:
        return out | {"reading": True}
    items = con.execute("SELECT prompt, answers, choices, reference, audio_id FROM activity_item WHERE activity_id = ? "
                        "ORDER BY ord", (act,)).fetchall()
    wanted, inputs, wrong_done = {"accent", "small", "voicing", "script"}, [], False
    for i, (prompt, answers, choices, reference, item_audio) in enumerate(items if finish else items[:3]):
        answers = json.loads(answers)
        if grading == "self" or not answers:
            inputs.append({"prompt": prompt, "do": "self", "play": bool(item_audio), "reference": bool(reference)})
            continue
        if choices:
            inputs.append({"prompt": prompt, "do": "choice", "text": answers[0], "says": SAYS["right"]})
            continue
        give, says = answers[0], "right"
        if i > 0:
            for k, v in variants(lang, answers[0], answers).items():
                if k in wanted:
                    wanted.discard(k)
                    give, says = v, k
                    break
            else:
                if not wrong_done:
                    wrong_done, give, says = True, "ぬぬぬ" if lang == "ja" and not answers[0].isascii() else "xyz", "wrong"
        x = {"prompt": prompt, "do": "type", "text": give, "says": SAYS[says], "play": bool(item_audio)}
        if lang in LATIN and not give.isascii():  # adb types ASCII only: the Android run types it unaccented,
            plain = strip_accents(give).replace("¿", "").replace("¡", "")  # without ¿ ¡ (the checker ignores them)
            right = plain in {a.replace("¿", "").replace("¡", "") for a in answers}
            x["android"] = {"text": plain, "says": SAYS["right" if right else "accent"]} if plain.isascii() else None
        inputs.append(x)
    graded = sum(x["do"] != "self" for x in inputs)
    score = lambda right: f"{right} of {graded} right." if graded else "Done."
    android = [x.get("android", x) for x in inputs]
    return out | {"activity": act, "play": bool(audio), "inputs": inputs,
                  "score": score(sum(x.get("says") == SAYS["right"] for x in inputs)),
                  "score_android": None if None in android else score(sum(x.get("says") == SAYS["right"] for x in android))}


def plan(de_pack: Path) -> dict:
    out = {"chats": COURSE_IDS, "scenarios": []}
    for name, row, lang, unit, steps in SCENARIOS:
        con = sqlite3.connect(f"file:{PACKS / f'{lang}.pack.sqlite'}?mode=ro", uri=True)
        try:
            title = con.execute("SELECT title FROM unit WHERE id = ?", (unit,)).fetchone()[0]
            out["scenarios"].append({"name": name, "row": row, "unit": unit, "title": title,
                                     "steps": [step_plan(con, lang, unit, o, f) for o, f in steps]})
        finally:
            con.close()
    de = open_pack(str(de_pack))
    out["german"] = {"unit": "dib-01", "title": "Kapitel 1: Willkommen in Würzburg!",
                     "answers": dict(quiz_items(de, "dib-01"))}
    fr = sqlite3.connect(f"file:{PACKS / 'fr.pack.sqlite'}?mode=ro", uri=True)
    try:  # the pilot's lesson fi-02 is chapter 1's topic "la salle de classe"
        out["pilot"] = {"unit": "fi-02", "title": fr.execute("SELECT title FROM unit WHERE id = 'fi-c01'").fetchone()[0],
                        "topic": fr.execute("SELECT title FROM activity WHERE unit_id = 'fi-c01' AND kind = 'vocabulary' "
                                            "AND title LIKE '%: la salle de classe%'").fetchone()[0]}
    finally:
        fr.close()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--de", type=Path, required=True, help="the German pack the app uses (released v2)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.write_text(json.dumps(plan(args.de), ensure_ascii=False, indent=1), encoding="utf-8")
    p = json.loads(args.out.read_text(encoding="utf-8"))
    for s in p["scenarios"]:
        print(s["name"], s["title"], [(x["ord"], x["kind"], len(x.get("inputs", [])), x.get("score")) for x in s["steps"]])


if __name__ == "__main__":
    main()
