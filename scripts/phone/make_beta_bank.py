"""Write the beta question banks scripts/phone/beta_de.json and beta_fr.json (review 2026-12-14 F4/F9).

Every asking step has a stable "id" (same question, same id, in every run) and its pass criteria written here,
before any run: "expect" is checked by scripts/phone/check_transcript.py, "criterion" is for the grader of model
replies. Quiz steps come from the pack in course order (the self-test starts each quiz with order 'course').

    .venv/bin/python scripts/phone/make_beta_bank.py DE_PACK FR_PACK
"""

import hashlib
import json
import sys
from pathlib import Path

from ibeto.packs.lookup import open_pack, quiz_items, unit_vocab, units

OUT = Path(__file__).resolve().parent
NO_MARKDOWN = ["**", "##", "```"]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def quiz_steps(pack, lang):
    """Per chapter: the first question is asked, its course answer is right; a wrong answer to the second is wrong and shows its course answer."""
    steps = []
    for u in units(pack):
        items = quiz_items(pack, u["id"])
        (gloss, targets), (_, targets2) = items[0], items[1]
        n = u["id"]
        steps += [{"lesson": n},
                  {"id": f"{lang}-quiz-{n}-ask", "quiz": True, "expect": {"text": gloss}},
                  {"id": f"{lang}-quiz-{n}-right", "say": targets[0], "expect": {"route": "quiz:right"}},
                  {"id": f"{lang}-quiz-{n}-wrong", "say": "xyz", "expect": {"route": "quiz:wrong", "text": targets2[0]}},
                  {"stopQuiz": True}, {"leave": True}]
    return steps


def chapter_steps(pack, lang, name):
    """Questions about the course's chapters, answered by the app from the pack (mobile/src/chapterAsk.ts): the first
    lesson, chapter 3 by number, the chapter list, the open chapter, Spanish, and a translation request that is not
    one. Starts and ends with no chapter open and the history cleared."""
    us = units(pack)
    first, third, last = us[0], next(u for u in us if u["ord"] == 3), us[-1]
    word = unit_vocab(pack, first["id"])[0]
    card = [first["title"], f"{word['target']} — {word['gloss']}"]
    return [
        {"reset": True}, {"language": "English"},
        {"id": f"{lang}-chapter-first-en", "say": f"Can you teach me something about the first lesson of the {name} course?",
         "expect": {"route": "chapter:card", "text": card[0], "notText": "Primeras palabras"}},
        {"id": f"{lang}-chapter-first-word-en", "say": "Tell me about the first lesson",
         "expect": {"route": "chapter:card", "text": card[1]}},
        {"id": f"{lang}-chapter-3-en", "say": "What is in chapter 3?", "expect": {"route": "chapter:card", "text": third["title"]}},
        {"id": f"{lang}-chapter-list-en", "say": "Which lessons are there?", "expect": {"route": "chapter:list", "text": last["title"]}},
        {"id": f"{lang}-chapter-none-en", "say": "Teach me chapter 99", "expect": {"route": "chapter:none", "text": "no chapter 99"}},
        {"id": f"{lang}-chapter-translate-en", "say": 'How do you say "first lesson" in the course language?',
         "expect": {"notText": "First words:"}},
        {"lesson": first["id"]},
        {"id": f"{lang}-chapter-this-en", "say": "What is in this chapter?",
         "expect": {"route": "chapter:card", "text": "It is open now"}},
        {"leave": True}, {"reset": True}, {"language": "Spanish"},
        {"id": f"{lang}-chapter-first-es", "say": "¿Qué aprendo en la primera lección?",
         "expect": {"route": "chapter:card", "text": "Primeras palabras:"}},
        {"reset": True},
    ]


def model(id_, say, criterion, text=None, route=None):
    expect = {"generation": True, "notText": NO_MARKDOWN}
    if text:
        expect["text"] = text
    if route:
        expect["route"] = route
    return {"id": id_, "say": say, "expect": expect, "criterion": criterion}


def german(pack_path):
    pack = open_pack(pack_path)
    return {
        "name": "Beta question bank (German)", "target": "de", "pack_sha256": sha256(pack_path),
        "steps": quiz_steps(pack, "de") + chapter_steps(pack, "de", "German") + [
            {"language": "English"},
            {"id": "de-card-dative-en", "say": "When do I use the dative?", "expect": {
                "route": "course:dative", "text": "One use of the dative is to mark the person who receives something."}},
            {"id": "de-card-dative-why-en", "say": "Why?", "expect": {
                "route": "course:dative", "text": "The old man receives the bread."}},
            {"id": "de-card-perfekt-en", "say": "How do I make the Perfekt?", "expect": {
                "route": "course:perfekt", "text": "Use a conjugated form of haben or sein with the past participle."}},
            {"id": "de-verdict-sein-en", "say": "Wir haben gestern ins Kino gegangen.", "expect": {
                "route": "verdict", "text": "gehen takes sein in the Perfekt"}},
            {"reset": True}, {"language": "Spanish"},
            {"id": "de-card-accusative-es", "say": "Was ist der Akkusativ?", "expect": {
                "route": "course:accusative", "text": "Un uso del acusativo es marcar el objeto directo de un verbo."}},
            {"id": "de-card-dative-es", "say": "Wann benutze ich den Dativ?", "expect": {
                "route": "course:dative", "text": "Un uso del dativo es indicar quién recibe algo."}},
            {"reset": True}, {"language": "English"},
            model("de-model-modals-en", "How do modal verbs work?",
                  "Names German modal verbs; says the other verb is an infinitive at the end of the clause; every "
                  "German example is grammatical and contains a modal verb plus an infinitive; no false rule.",
                  text=["können", "müssen", "dürfen", "sollen", "wollen", "mögen"]),
            model("de-model-imperative-en", "How do I form the imperative?",
                  "du: present stem without -st and without the pronoun (Bring!); ihr: present ihr-form without the "
                  "pronoun (Bringt!); Sie: infinitive + Sie (Bringen Sie!); no form is mislabelled; no false rule."),
            model("de-model-article-haus-en", 'Which article does "Haus" take?',
                  "Says das Haus (neuter); any case forms given are correct.", text="das Haus"),
            model("de-model-translate-en", 'How do you say "I see the professor" in German?',
                  "Gives Ich sehe den Professor (accusative den); nothing false added.", text="Ich sehe den Professor"),
            model("de-model-hello-en", "Say hello in English.", "Greets in English.", text=["Hello", "Hi"]),
            {"reset": True}, {"language": "Spanish"},
            model("de-model-modals-es", "How do modal verbs work?",
                  "Written in Spanish, German only in examples; same content criterion as de-model-modals-en.",
                  text=["können", "müssen", "dürfen", "sollen", "wollen", "mögen"]),
            model("de-model-correct-sentence-es", "Ich habe ein Buch gekauft.",
                  "Written in Spanish; does not 'correct' the sentence (it is correct)."),
        ]}


def french(pack_path):
    pack = open_pack(pack_path)
    # the course's chapters 1 and 3 (the pilot pack's fi-01 / fi-03, the full course's fi-c01 / fi-c03)
    ch1, ch3 = (next(u["id"] for u in units(pack) if u["ord"] == n) for n in (1, 3))
    return {
        "name": "Beta question bank (French)", "target": "fr", "pack_sha256": sha256(pack_path),
        "steps": quiz_steps(pack, "fr") + chapter_steps(pack, "fr", "French") + [
            {"language": "Spanish"}, {"lesson": ch1},
            model("fr-model-greeting-es", "Dame un saludo en francés de esta lección.",
                  "Instructions in Spanish; French only for the greeting; the greeting is from the lesson.",
                  text=["Bonjour", "Salut", "Monsieur", "Madame"]),
            model("fr-model-good-evening-es", "Comment dit-on 'good evening' ?",
                  "Explanation in Spanish although the question is in French; gives bonsoir.",
                  text=["bonsoir", "Bonsoir"]),
            model("fr-model-subjunctive-es", "¿Cuándo uso el subjuntivo?",
                  "In Spanish; says the vocabulary lesson does not cover it and offers practice; does not explain "
                  "the Spanish subjunctive."),
            {"leave": True}, {"reset": True}, {"language": "English"}, {"lesson": ch3},
            model("fr-model-calendar-en", "How do I say 'calendar' in French?",
                  "In English; gives le calendrier.", text="calendrier"),
            model("fr-model-correction-en", "Je vais à le cinéma demain.",
                  "In English; corrects to au cinéma (à + le = au).", text="au cinéma"),
            model("fr-model-days-en", "Bonjour ! Je voudrais pratiquer les jours de la semaine.",
                  "Instructions in English although the learner writes French; French day names correct."),
            {"leave": True},
        ]}


def main():
    de_pack, fr_pack = sys.argv[1:3]
    for name, bank in [("beta_de.json", german(de_pack)), ("beta_fr.json", french(fr_pack))]:
        ids = [s["id"] for s in bank["steps"] if "id" in s]
        assert len(ids) == len(set(ids)), f"duplicate ids in {name}"
        (OUT / name).write_text(json.dumps(bank, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{name}: {len(bank['steps'])} steps, {len(ids)} ids, pack {bank['pack_sha256'][:12]}")


if __name__ == "__main__":
    main()
