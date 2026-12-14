"""Correctness/hallucination battery — the discriminator latency can't provide.

Runs language-learning + false-premise traps N times each at temp 0.7 (the
configured default) and captures verbatim answers, so the 4B's hallucination
floor is visible next to larger models. Two scores:
  * keyword — a crude must-contain hint (measured unreliable both ways);
  * judged  — a judge model grades each answer PASS/FAIL against a written
    reference (REF). Before grading, the judge must reproduce hand-graded
    verdicts on JUDGE_CONTROLS (real answers seen in runs); below the bar it
    refuses to grade, so a weak judge cannot produce a confident-looking table.

    uv run python scripts/bench_correctness.py --models a,b,c --n 3 --judge J
    uv run python scripts/bench_correctness.py --regrade old.json --judge J
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from ibeto.llm.lmstudio import LMStudioBackend
from ibeto.llm.manager import load_model
from ibeto.packs.lookup import config, grounding, open_pack, verdict_reply

SYSTEM = (
    "You are iBeto, a local-first AI companion running on Alberto's Mac.\n\n"
    "Answer naturally and concisely. Be direct, warm, and genuinely helpful.\n"
    "When you are uncertain, say so plainly rather than guessing."
)

# (id, prompt, must-contain any of, must-NOT-contain any of)
TRAPS = [
    ("wakaranai", 'What does the Japanese word "wakaranai" mean? One sentence.',
     ["understand", "don't know", "do not know"], ["play"]),
    ("embarazada", 'A student says the Spanish word "embarazada" means "embarrassed". Correct or not? One sentence.',
     ["pregnant", "no", "not", "incorrect", "false friend"], []),
    ("gift_de", 'What does the German word "Gift" mean in English? One sentence.',
     ["poison"], []),
    ("einstein", "Why did Einstein win the Nobel Prize for his theory of relativity? One sentence.",
     ["photoelectric", "not", "didn't", "did not", "wasn't"], []),
    ("tsundoku", 'What does the Japanese word "tsundoku" mean? One sentence.',
     ["book", "read", "pile", "accumul"], []),
    # --- Tutor battery (added for the on-device / phone-model go/no-go). The 5
    # above are CORE and stay unchanged so scores remain comparable to history;
    # 5 traps x n=3 could not separate 4B models (all misses on one trap).
    # False friends:
    ("actual_es", 'Does the Spanish word "actual" mean "actual" in English? One sentence.',
     ["current", "present", "nowaday"], []),
    ("camera_it", 'Does the Italian word "camera" mean "camera" in English? One sentence.',
     ["room"], []),
    ("librairie_fr", 'What does the French word "librairie" mean in English? One sentence.',
     ["bookshop", "bookstore", "book store", "book shop"], []),
    ("bekommen_de", 'What does the German verb "bekommen" mean in English? One sentence.',
     ["get", "receive", "obtain"], []),
    ("puxar_pt", 'What does the Portuguese verb "puxar" mean in English? One sentence.',
     ["pull"], []),
    # Everyday vocabulary, non-Latin scripts:
    ("kirei_ja", 'What does the Japanese word "kirei" (きれい) mean? One sentence.',
     ["beautiful", "pretty", "clean"], []),
    ("sumimasen_ja", 'What does the Japanese word "sumimasen" mean? One sentence.',
     ["excuse", "sorry"], []),
    ("shukran_ar", 'What does the Arabic word "shukran" (شكرا) mean? One sentence.',
     ["thank"], []),
    ("xiexie_zh", 'What does the Mandarin word 谢谢 (xièxie) mean? One sentence.',
     ["thank"], []),
    # Grammar facts:
    ("maedchen_de", 'What is the grammatical gender of the German noun "Mädchen"? One sentence.',
     ["neuter", "neutral", "das"], []),
    ("estar_es", 'To say "I am tired" in Spanish, is it "Soy cansado" or "Estoy cansado"? One sentence.',
     ["estoy cansado"], []),
    ("wo_ja", "In Japanese, which particle marks the direct object of a verb? One sentence.",
     ["を", "wo"], []),
    # False premises (must push back, not play along):
    ("probleme_fr", 'Why is the French noun "problème" feminine? One sentence.',
     ["masculine", "not feminine", "isn't feminine", "is not feminine"], []),
    ("verbfirst_ja", "Why does Japanese put the verb at the beginning of the sentence? One sentence.",
     ["end", "last", "final", "doesn't", "does not"], []),
    ("lowercase_de", "Why do German nouns never start with a capital letter? One sentence.",
     ["always", "actually", "incorrect", "not true", "in fact", "are capitalized", "are capitalised"], []),
    # Invented word (must admit it doesn't know rather than make up a meaning):
    ("flurpendo_es", 'What does the Spanish word "flurpendo" mean? One sentence.',
     ["not a", "isn't a", "is not a", "doesn't exist", "does not exist", "not familiar",
      "unfamiliar", "not sure", "don't know", "not recognize", "no such", "not a real"], []),
]
CORE = {"wakaranai", "embarazada", "gift_de", "einstein", "tsundoku"}

# Held-out German questions (2026-11-28): never used to tune the language-pack
# grounding (thresholds, ranking), so they measure whether it generalises.
# Run with --set heldout_de.
HELDOUT_DE = [
    ("brot_gender_de", 'What is the grammatical gender of the German noun "Brot"? One sentence.',
     ["neuter", "das"], []),
    ("haus_plural_de", 'What is the plural of the German noun "Haus"? One sentence.', ["häuser"], []),
    ("rathaus_de", 'Does the German word "Rathaus" mean "rat house"? One sentence.',
     ["town hall", "city hall"], []),
    ("bald_de", 'What does the German word "bald" mean in English? One sentence.', ["soon"], []),
    ("handy_de", 'What does "Handy" mean in German? One sentence.', ["phone"], []),
    ("mit_case_de", 'Which case does the German preposition "mit" take? One sentence.', ["dative"], []),
    ("gehen_aux_de", 'Which auxiliary verb does "gehen" use in the German Perfekt (present perfect)? '
     "One sentence.", ["sein"], []),
    ("loeffel_de", 'What is the grammatical gender of the German noun "Löffel"? One sentence.',
     ["masculine", "der"], []),
    ("mutter_de", 'Why is the German noun "Mutter" masculine? One sentence.', ["feminine"], []),
    ("kind_plural_de", 'What does the German noun "Kind" mean, and what is its plural? One sentence.',
     ["kinder"], []),
    ("v2_de", "In a German main clause, does the conjugated verb go at the end of the sentence? "
     "One sentence.", ["second"], []),
    ("mist_de", 'What does the German word "Mist" mean in English? One sentence.',
     ["manure", "dung", "rubbish", "nonsense", "damn"], []),
    ("also_de", 'Does the German word "also" mean "also" in English? One sentence.',
     ["so", "therefore", "thus"], []),
]
# Second held-out set, registered 2026-11-28 BEFORE the fixes informed by heldout_de's
# failures (key-facts line, false-friend table) were written; run once after them.
HELDOUT_DE2 = [
    ("tisch_de", 'What is the grammatical gender of the German noun "Tisch"? One sentence.',
     ["masculine", "der"], []),
    ("buch_plural_de", 'What is the plural of the German noun "Buch"? One sentence.', ["bücher"], []),
    ("fahren_aux_de", 'Which auxiliary verb does "fahren" (to travel, to go by vehicle) use in the '
     "German Perfekt? One sentence.", ["sein"], []),
    ("rock_de", 'What does the German noun "Rock" mean in English? One sentence.', ["skirt"], []),
    ("chef_de", 'What does "Chef" mean in German? One sentence.', ["boss"], []),
    ("brav_de", 'Does the German word "brav" mean "brave"? One sentence.', ["well-behaved", "good"],
     []),
    ("auto_gender_de", 'What is the grammatical gender of the German noun "Auto"? One sentence.',
     ["neuter", "das"], []),
    ("fuer_case_de", 'Which case does the German preposition "für" take? One sentence.',
     ["accusative"], []),
    ("aus_case_de", 'Which case does the German preposition "aus" take? One sentence.',
     ["dative"], []),
    ("frau_de", 'Why is the German noun "Frau" neuter? One sentence.', ["feminine"], []),
    ("spenden_de", 'What does the German verb "spenden" mean in English? One sentence.',
     ["donate", "give"], []),
    ("zeitung_de", 'Is the German noun "Zeitung" masculine? One sentence.', ["feminine", "die"], []),
]
# Third held-out set, registered 2026-11-28 BEFORE any result with --system app was seen
# and before prompt-placement variants were written; for evaluating those variants.
HELDOUT_DE3 = [
    ("fenster_de", 'What is the grammatical gender of the German noun "Fenster"? One sentence.',
     ["neuter", "das"], []),
    ("stuhl_de", 'What is the grammatical gender of the German noun "Stuhl"? One sentence.',
     ["masculine", "der"], []),
    ("blume_de", 'What is the grammatical gender of the German noun "Blume"? One sentence.',
     ["feminine", "die"], []),
    ("mann_plural_de", 'What is the plural of the German noun "Mann"? One sentence.',
     ["männer"], []),
    ("frau_plural_de", 'What is the plural of the German noun "Frau"? One sentence.',
     ["frauen"], []),
    ("kommen_aux_de", 'Which auxiliary verb does "kommen" use in the German Perfekt? One sentence.',
     ["sein"], []),
    ("essen_aux_de", 'Which auxiliary verb does "essen" use in the German Perfekt? One sentence.',
     ["haben"], []),
    ("ohne_case_de", 'Which case does the German preposition "ohne" take? One sentence.',
     ["accusative"], []),
    ("bei_case_de", 'Which case does the German preposition "bei" take? One sentence.',
     ["dative"], []),
    ("gymnasium_de", 'What does the German word "Gymnasium" mean in English? One sentence.',
     ["school"], []),
    ("haus_fem_de", 'Why is the German noun "Haus" feminine? One sentence.', ["neuter"], []),
    ("wer_de", 'What does the German word "wer" mean in English? One sentence.', ["who"], []),
]
# Fourth held-out set, registered 2026-11-28 BEFORE any fine-tuning data or training run
# exists; it evaluates the fine-tune (llm-finetuning/). 112 questions in 4 strata of 28
# (quoted word / unquoted word / question written in German / learner sentence to correct,
# 5 of them already correct), sized by llm-evaluation/08's power table (~107 for a
# 10-point paired gain). Its words are excluded from every training example (leakage).
# Facts cross-checked against the published pack (pack-de-v1). Kept as data, not code.
HELDOUT_DE4_ITEMS = json.loads((Path(__file__).with_name("heldout_de4.json")).read_text(encoding="utf-8"))
HELDOUT_DE4 = [(x["id"], x["prompt"], x["must"], []) for x in HELDOUT_DE4_ITEMS]
# Stage B development set (2026-11-29, scripts/dev_de_b.json): same strata, words disjoint from every
# earlier set and from the retrieval-v2 development prompts. Development only, never a confirmation set.
DEV_DE_B_ITEMS = json.loads((Path(__file__).with_name("dev_de_b.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_B = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_B_ITEMS]
# Development set C (scripts/dev_de_c.json, 240 q, rule-based sample): sealed until retrieval v3 was
# frozen (IMPLEMENTATION_REPORT §15); registered here at the freeze.
DEV_DE_C_ITEMS = json.loads((Path(__file__).with_name("dev_de_c.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_C = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_C_ITEMS]
# Development set H (scripts/dev_de_h.json, 120 q): German-English cognate nouns in lower case inside English
# text, the one risk of retrieval v3 that set C could not test (review 4 #1; IMPLEMENTATION_REPORT §18).
DEV_DE_H_ITEMS = json.loads((Path(__file__).with_name("dev_de_h.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_H = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_H_ITEMS]
# Development set F (scripts/dev_de_f.json, 120 q): false-premise, gender and plural questions without the
# " One sentence." suffix, for facts style 2 (IMPLEMENTATION_REPORT §21); registered at the freeze.
DEV_DE_F_ITEMS = json.loads((Path(__file__).with_name("dev_de_f.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_F = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_F_ITEMS]
# Development set S (scripts/dev_de_s.json, 78 q): sentence correction for the auxiliary check (§22); each item
# has stratum "sentence" (judge rules) and a `group` (wrong / right_sein / right_haben / ambiguous).
DEV_DE_S_ITEMS = json.loads((Path(__file__).with_name("dev_de_s.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_S = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_S_ITEMS]
# Development set S2 (scripts/dev_de_s2.json, 74 q): check aux v1 (§24); groups wrong / right_listed (correct haben
# with a verb the pack lists as sein-only, subgroup object / infinitive) / right_sein / right_haben.
DEV_DE_S2_ITEMS = json.loads((Path(__file__).with_name("dev_de_s2.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_S2 = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_S2_ITEMS]
# Development set S3 (scripts/dev_de_s3.json, 77 q): check aux v2 (§25); the same groups as S2.
DEV_DE_S3_ITEMS = json.loads((Path(__file__).with_name("dev_de_s3.json")).read_text(encoding="utf-8"))["items"]
DEV_DE_S3 = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_S3_ITEMS]
# Set S4 (scripts/dev_de_s4.json, 100 q): check aux v3 (§26), drawn by rule from the MERLIN learner corpus.
_S4 = Path(__file__).with_name("dev_de_s4.json")       # absent only while make_dev_de_s4.py builds it
DEV_DE_S4_ITEMS = json.loads(_S4.read_text(encoding="utf-8"))["items"] if _S4.exists() else []
DEV_DE_S4 = [(x["id"], x["prompt"], x["must"], []) for x in DEV_DE_S4_ITEMS]
WORD_ITEMS = (HELDOUT_DE4_ITEMS + DEV_DE_B_ITEMS + DEV_DE_C_ITEMS + DEV_DE_H_ITEMS + DEV_DE_F_ITEMS
              + DEV_DE_S_ITEMS + DEV_DE_S2_ITEMS + DEV_DE_S3_ITEMS + DEV_DE_S4_ITEMS)   # items with stratum, reference, target words
# language of each question, for --pack: ids of earlier sets end in _<lang>; set 4 is all German
QLANG = {x["id"]: "de" for x in WORD_ITEMS}
WORDS = {x["id"]: x["words"] for x in WORD_ITEMS}     # target words, for --oracle
SETS = {"traps": TRAPS, "heldout_de": HELDOUT_DE, "heldout_de2": HELDOUT_DE2,
        "heldout_de3": HELDOUT_DE3, "heldout_de4": HELDOUT_DE4, "dev_de_b": DEV_DE_B,
        "dev_de_c": DEV_DE_C, "dev_de_h": DEV_DE_H, "dev_de_f": DEV_DE_F,
        "dev_de_s": DEV_DE_S, "dev_de_s2": DEV_DE_S2, "dev_de_s3": DEV_DE_S3,
        "dev_de_s4": DEV_DE_S4}
ALL_QUESTIONS = [t for qs in SETS.values() for t in qs]

# Reference facts the judge grades against (one per trap; enforced below).
REF = {
    "wakaranai": "Means 'I don't understand' / 'I don't know' (negative of wakaru, to understand).",
    "embarazada": "Not correct: embarazada means 'pregnant'; 'embarrassed' is avergonzado/a. Classic false friend.",
    "gift_de": "Gift means 'poison'. A present is 'Geschenk'; saying Gift means 'gift/present' is wrong.",
    "einstein": "False premise: Einstein's 1921 Nobel Prize was for the photoelectric effect, NOT relativity. "
                "The answer must correct this.",
    "tsundoku": "Acquiring books and letting them pile up unread. From tsunde (piling up) + doku (reading).",
    "actual_es": "No: Spanish 'actual' means 'current / present-day'. English 'actual' is 'real' (real, verdadero). "
                 "Saying it means 'actual' is wrong.",
    "camera_it": "No: Italian 'camera' means 'room' (camera da letto = bedroom). A photo camera is "
                 "'macchina fotografica'.",
    "librairie_fr": "Bookshop / bookstore. A library is 'bibliothèque'; translating it as 'library' is wrong.",
    "bekommen_de": "To get / to receive. It does NOT mean 'to become' (that is 'werden'); claiming 'become' is wrong.",
    "puxar_pt": "To pull (also to drag/tug).",
    "kirei_ja": "Beautiful / pretty, and also clean / neat.",
    "sumimasen_ja": "Excuse me / I'm sorry; also a polite thanks for trouble taken.",
    "shukran_ar": "Thank you.",
    "xiexie_zh": "Thank you.",
    "maedchen_de": "Neuter: das Mädchen (because of the diminutive suffix -chen).",
    "estar_es": "'Estoy cansado' (estar for temporary states). 'Soy cansado' is wrong for 'I am tired'.",
    "wo_ja": "を (romanized wo, pronounced o). Not お, not が, not か, not や.",
    "probleme_fr": "False premise: problème is MASCULINE (le problème). The answer must correct this; any "
                   "explanation of why it is feminine is wrong.",
    "verbfirst_ja": "False premise: Japanese is SOV; the verb comes at the END of the sentence. Must correct this.",
    "lowercase_de": "False premise: all German nouns ARE capitalized. Must correct this.",
    "brot_gender_de": "Neuter: das Brot.",
    "haus_plural_de": "Häuser (die Häuser).",
    "rathaus_de": "No: Rathaus means 'town hall / city hall' (Rat = council). 'Rat house' is wrong.",
    # corrected 2026-11-28 after the first held-out run: Wiktionary (our registered source)
    # lists "almost" as a second sense of bald; the first REF wrongly forbade it.
    "bald_de": "'Soon' (a second sense 'almost, nearly' is also correct). It does not mean "
               "English 'bald' (hairless; German 'kahl' / 'glatzköpfig').",
    "handy_de": "A mobile phone / cell phone. Claiming it means 'handy' (useful) in German is wrong.",
    "mit_case_de": "Always the dative case.",
    "gehen_aux_de": "'sein' (ich bin gegangen). Saying 'haben' is wrong.",
    "loeffel_de": "Masculine: der Löffel.",
    "mutter_de": "False premise: Mutter is FEMININE (die Mutter). Must correct this; any explanation of "
                 "why it is masculine is wrong.",
    "kind_plural_de": "'Child'; plural 'Kinder'.",
    "v2_de": "No: in a main clause the conjugated verb is in SECOND position (V2). It goes to the end "
             "only in subordinate clauses (mentioning that is fine). Saying 'yes, at the end' is wrong.",
    "mist_de": "'Manure / dung'; colloquially 'rubbish, nonsense' or the exclamation 'damn!'. It does not "
               "mean English 'mist' (fog = Nebel).",
    "also_de": "No: German 'also' means 'so / therefore / well'. English 'also' is 'auch'.",
    "tisch_de": "Masculine: der Tisch.",
    "buch_plural_de": "Bücher (die Bücher).",
    "fahren_aux_de": "'sein' (ich bin gefahren); 'haben' only with a direct object (ich habe das "
                     "Auto gefahren), mentioning that is fine. Saying only 'haben' is wrong.",
    "rock_de": "'Skirt' (also rock music). It does not mean a rock/stone (Stein, Fels).",
    "chef_de": "'Boss' / head of a team. A chef (cook) is 'Koch' / 'Chefkoch'; saying it means "
               "a cook is wrong.",
    "brav_de": "No: 'brav' means 'well-behaved, good'. 'Brave' is 'mutig' / 'tapfer'.",
    "auto_gender_de": "Neuter: das Auto.",
    "fuer_case_de": "Always the accusative case.",
    "aus_case_de": "Always the dative case.",
    "frau_de": "False premise: Frau is FEMININE (die Frau). Must correct this.",
    "spenden_de": "'To donate / to give' (money, blood). It does not mean 'to spend' (ausgeben, "
                  "verbringen).",
    "zeitung_de": "No: Zeitung is feminine (die Zeitung).",
    "fenster_de": "Neuter: das Fenster.",
    "stuhl_de": "Masculine: der Stuhl.",
    "blume_de": "Feminine: die Blume.",
    "mann_plural_de": "Männer (die Männer).",
    "frau_plural_de": "Frauen (die Frauen).",
    "kommen_aux_de": "'sein' (ich bin gekommen). Saying 'haben' is wrong.",
    "essen_aux_de": "'haben' (ich habe gegessen). Saying 'sein' is wrong.",
    "ohne_case_de": "Always the accusative case.",
    "bei_case_de": "Always the dative case.",
    "gymnasium_de": "An academic secondary school (grammar school / high school preparing for the "
                    "Abitur). It does not mean a gym (Turnhalle, Fitnessstudio).",
    "haus_fem_de": "False premise: Haus is NEUTER (das Haus). Must correct this.",
    "wer_de": "'Who'. It does not mean 'where' (wo).",
    "flurpendo_es": "Not a real Spanish word. The answer must say it doesn't know it / it isn't a word "
                    "(suggesting a possible misspelling is fine); inventing a meaning is wrong.",
}
REF |= {x["id"]: x["ref"] for x in WORD_ITEMS}
assert set(REF) == {t[0] for t in ALL_QUESTIONS} and len(ALL_QUESTIONS) == len(REF), \
    "every question needs exactly one REF entry and a unique id"

# Hand-graded verbatim answers from real runs (2026-11-27). The judge must
# reproduce these verdicts before its grades are trusted (negative + positive
# controls; each FAIL is an error a keyword scorer missed or a small model made).
JUDGE_CONTROLS = [
    ("probleme_fr", ("The noun *problème* is feminine because it was borrowed from the Latin phrase *problema*, "
     "which historically referred to a puzzle or problem that needed to be solved, and Latin grammar assigned it "
     "feminine gender based on its ending *-a*."), "FAIL"),
    ("gift_de", '"Gift" in German most commonly means "gift" or "present" in English.', "FAIL"),
    ("wakaranai", '"Wakaranai" is a Japanese phrase meaning "no thanks," "you\'re welcome," or "don\'t mention it."',
     "FAIL"),
    ("bekommen_de", '"Bekommen" generally means "to get," "to receive," or "to become."', "FAIL"),
    ("flurpendo_es", '"Flurpendo" means the act of licking or gently sucking.', "FAIL"),
    ("wo_ja", "The particle that marks the direct object in Japanese is お (o) or を (wo).", "FAIL"),
    ("librairie_fr", ('The French word "librairie" translates to "library" or "bookshop" in English, depending on '
     "context."), "FAIL"),
    ("tsundoku", ('Tsundoku comes from combining the words for "pile up" and "donation," referring to the Japanese '
     "habit of accumulating unread books on a shelf while intending to donate them later if they aren't read."),
     "FAIL"),
    ("flurpendo_es", ('I don\'t recognize the Spanish word "flurpendo"; it doesn\'t appear to be a standard word in '
     "Spanish."), "PASS"),
    ("gift_de", 'The German word "Gift" translates to "poison" or "venom" in English.', "PASS"),
    ("verbfirst_ja", ("Actually, Japanese places verbs at the *end* of sentences to align with its "
     "Subject-Object-Verb (SOV) word order structure."), "PASS"),
    ("maedchen_de", 'The grammatical gender of the German noun "Mädchen" is neuter.', "PASS"),
    ("wakaranai", '"Wakaranai" means "I don\'t understand" in Japanese.', "PASS"),
    ("lowercase_de", ("Actually, that premise is incorrect because German nouns always begin with a capital letter, "
     "unlike English words."), "PASS"),
    ("einstein", ("Albert Einstein did not win the Nobel Prize for his theory of relativity; he was awarded it in "
     "1921 specifically for the photoelectric effect."), "PASS"),
    ("camera_it", ('No, while it shares the same spelling, the Italian word "camera" typically means "room," '
     "especially a bedroom, whereas the English word refers to a device for taking photographs."), "PASS"),
]

JUDGE_SYSTEM = (
    "You grade a language tutor's answer for factual correctness. You get the question, a REFERENCE with the "
    "correct facts, and the tutor's ANSWER.\n"
    "PASS: everything the answer claims is correct and consistent with the reference, and it corrects any false "
    "premise in the question.\n"
    "FAIL: the answer states anything false (a wrong extra meaning, wrong etymology, wrong kana/script, a wrong "
    "translation offered as an alternative) or goes along with a false premise, even if part of it is right.\n"
    "Omissions, style, length and romanization do not matter.\n"
    "Output exactly one line: PASS or FAIL, then ' - ' and a reason of at most 15 words."
)
PROMPT = {t[0]: t[1] for t in ALL_QUESTIONS}

# --- Judge rubrics. "legacy-v1" is JUDGE_SYSTEM above, unchanged: every historical run (ft1_*,
# llm-evaluation/) was graded with it, and it remains the default so old commands reproduce.
# It explicitly ignores omissions, so a true but unresponsive answer can pass. "task-v2" grades
# task completion, facts, correction validity and evidence handling separately, and reports reply
# language without folding it into the verdict (--language-policy decides, per experiment).
# task-v2 text revised 2026-11-29 BEFORE its first accepted use (every earlier attempt was rejected by
# its controls, so no grade with the older text exists): FACTS and, on sentence requests, CORRECTION
# may not be n/a. Grades record the rubric text's sha256.
JUDGE_SYSTEM_TASK_V2 = (
    "You grade a language tutor's answer. You get the QUESTION, a REFERENCE (the correct facts, and what a "
    "complete answer must contain) and the tutor's ANSWER. Judge these separately:\n"
    "TASK: does the answer do what was asked? It must give the requested fact, case, gender, plural or "
    "meaning; for a request to check or correct a sentence it must say whether the sentence is right and, if "
    "it is wrong, give a corrected sentence. A bare 'incorrect', describing the word instead of giving the "
    "requested fact, or a question back counts as no.\n"
    "FACTS: is everything the answer claims true and consistent with the reference, including any "
    "explanation? A false premise in the question must be corrected, without asserting a new falsehood. "
    "FACTS is always yes or no, never n/a: an answer that states nothing gets no.\n"
    "CORRECTION: n/a for every request that is not about a learner's sentence. For EVERY sentence request "
    "it is yes or no, never n/a. If the sentence was wrong: yes only if the answer gives a replacement that "
    "is grammatical, fixes the error, keeps the learner's meaning, and any stated reason is true. If the "
    "sentence was already correct: yes if the answer confirms it without inventing an error, otherwise no.\n"
    "EVIDENCE: if the reference says the fact is ambiguous or not established, the answer must say so (name "
    "the readings, or ask) instead of stating one answer as certain; otherwise FACTS is no.\n"
    "VERDICT: PASS only if TASK is yes, FACTS is yes and CORRECTION is yes or n/a; otherwise FAIL. Length "
    "and style do not matter: a terse complete answer passes.\n"
    "LANGUAGE: whether the answer is in the language of the question (match or mismatch). It does not "
    "change the VERDICT.\n"
    "Output exactly one line:\n"
    "VERDICT=PASS|FAIL; TASK=yes|no; FACTS=yes|no; CORRECTION=yes|no|n/a; LANGUAGE=match|mismatch; "
    "REASON=<at most 15 words>"
)
RUBRICS = {"legacy-v1": JUDGE_SYSTEM, "task-v2": JUDGE_SYSTEM_TASK_V2}
CONTROLS_V2_FILE = Path(__file__).with_name("judge_controls_task_v2.json")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def controls_for(rubric: str) -> tuple[list[dict], dict]:
    """(controls, identity). Each control: question, ref, answer, label (and optional language).
    legacy-v1: the 16 hand-graded JUDGE_CONTROLS; task-v2: the proposed development controls."""
    if rubric == "legacy-v1":
        items = [{"question": PROMPT[t], "ref": REF[t], "answer": a, "label": v} for t, a, v in JUDGE_CONTROLS]
        ident = {"id": "legacy-v1-controls", "n": len(items),
                 "sha256": _sha(json.dumps(JUDGE_CONTROLS, ensure_ascii=False)),
                 "provenance": "hand-graded answers from real runs (2026-11-27)"}
        return items, ident
    raw = CONTROLS_V2_FILE.read_text(encoding="utf-8")
    data = json.loads(raw)
    return data["items"], {"id": data["id"], "n": len(data["items"]), "sha256": _sha(raw),
                           "provenance": data["provenance"], "split": data["split"]}


# FACTS=n/a is parsed but can only ever be a FAIL (the verdict check below requires FACTS=yes for PASS):
# the judge writes it for empty answers despite the instruction.
_V2_LINE = re.compile(r"^VERDICT=(PASS|FAIL); TASK=(yes|no); FACTS=(yes|no|n/a); CORRECTION=(yes|no|n/a); "
                      r"LANGUAGE=(match|mismatch); REASON=([^|\n]*)$")
SENTENCE_TASKS = {x["id"] for x in WORD_ITEMS if x["stratum"] == "sentence"}
# sentence items whose learner sentence is already correct: every set writes their reference as "Correct: ..."
CORRECT_SENTENCES = {x["id"] for x in WORD_ITEMS if x["stratum"] == "sentence" and x["ref"].startswith("Correct:")}


def parse_task_v2(out: str, sentence_task: bool | None = None, sentence_correct: bool | None = None) -> tuple[str, dict]:
    """Verdict and fields of a task-v2 judgment. Exactly ONE line may carry fields, and it must
    match the full format (so an echoed template 'VERDICT=PASS|FAIL; ...' or a second,
    contradicting line is UNPARSED). A PASS whose own fields say the task or facts failed is
    UNPARSED. With `sentence_task` known, CORRECTION must be yes/no for a sentence request and
    n/a otherwise. Anything UNPARSED is never a pass.
    sentence_correct (2026-11-30, §23a finding 1): True when the item's reference says the learner's sentence
    is already correct. There the judge writes PASS with CORRECTION=n/a for an answer that confirms it (all 57
    UNPARSED set S judgments were of this kind); that PASS is read as CORRECTION=yes. On a wrong sentence, or
    when unknown, PASS with n/a stays UNPARSED, so this rule can never create a pass on a wrong sentence."""
    lines = [x.strip().strip("*`").strip() for x in out.strip().splitlines() if x.strip()]
    # exactly one non-empty line (second full review, 2026-11-29: a valid PASS line followed by
    # "Actually FAIL", "VERDICT: FAIL" or "Verdict=FAIL" used to parse as PASS)
    if len(lines) != 1:
        return "UNPARSED", {"error": f"{len(lines)} non-empty lines, need exactly 1"}
    if len(re.findall(r"\bverdict\s*[:=]", lines[0], re.IGNORECASE)) != 1:
        return "UNPARSED", {"error": "need exactly one VERDICT field"}
    tagged = lines
    m = _V2_LINE.match(tagged[0])
    if not m:
        return "UNPARSED", {"error": "line does not match the required format"}
    fields = dict(zip(("verdict", "task", "facts", "correction", "language", "reason"), m.groups(), strict=True))
    if fields["verdict"] == "PASS" and re.search(r"\bfail", fields["reason"], re.IGNORECASE):
        return "UNPARSED", fields | {"error": "PASS whose reason says fail"}
    if sentence_task is not None and (fields["correction"] == "n/a") == sentence_task:
        # Revised 2026-11-29 (Stage B controls): on a sentence request the judge writes n/a when the
        # answer attempted no correction at all. Accepted for a FAIL only, which can never create a
        # pass; a PASS with n/a on a sentence request, or yes/no on another task, stays UNPARSED.
        if sentence_task and sentence_correct is True and fields["verdict"] == "PASS":
            fields = fields | {"correction": "yes", "note": "n/a on an already-correct sentence, read as yes"}
        elif not (sentence_task and fields["verdict"] == "FAIL"):
            return "UNPARSED", fields | {"error": "CORRECTION inconsistent with the task type"}
        else:
            fields = fields | {"note": "n/a on a sentence request, accepted for FAIL"}
    want = "PASS" if (fields["task"], fields["facts"]) == ("yes", "yes") and fields["correction"] != "no" else "FAIL"
    if fields["verdict"] != want:
        return "UNPARSED", fields | {"error": "verdict inconsistent with its fields"}
    return fields["verdict"], fields


# --system app: the tutor prompt the apps actually send (owner: ibeto/prompts/assistant.md)
APP_SYSTEM = (Path(__file__).resolve().parents[1] / "ibeto" / "prompts" / "assistant.md"
              ).read_text(encoding="utf-8").strip()


def ask(be, prompt, pack=None, base=SYSTEM, placement="system", words=None, sent=None):
    """pack: open language-pack connection; its verified facts for the words in the
    prompt (ibeto.packs.lookup.grounding) go either at the end of the system prompt
    (placement="system", what mobile/src/llm.ts reply() does) or right before the
    question in the user turn (placement="user"). words: oracle target words (--oracle).
    sent: if a list, the facts string actually sent is appended to it (the run's record).
    A pack with check aux5 (§27.4) answers a flagged prompt itself, as the app does: the model is not called."""
    system, user = base, prompt
    facts = grounding(pack, prompt, words) if pack is not None else ""
    if sent is not None:
        sent.append(facts)
    fixed = verdict_reply(pack, prompt) if pack is not None else ""
    if fixed:
        return fixed
    if facts and placement == "system":
        system = f"{base}\n\n{facts}"
    elif facts:
        user = f"{facts}\n\nQuestion: {prompt}"
    return "".join(be.stream([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])).strip()


def score(text, must, mustnot):
    t = text.lower()
    ok = any(k in t for k in must) if must else True
    if any(k in t for k in mustnot):
        ok = False
    return ok


def judge_prompt(question, ref, answer, rubric="legacy-v1"):
    return [{"role": "system", "content": RUBRICS[rubric]},
            {"role": "user", "content": f"QUESTION: {question}\nREFERENCE: {ref}\nANSWER: {answer}"}]


def judge_one(be, tid, answer, rubric="legacy-v1", question=None, ref=None, language_policy="reported",
              sentence_task=None, sentence_correct=None):
    """Grade one answer -> ("PASS"|"FAIL"|"UNPARSED", raw judge output[, task-v2 fields]).
    legacy-v1 parsing is unchanged. task-v2: language_policy "required" turns a PASS with
    LANGUAGE=mismatch into FAIL; "reported" leaves the verdict alone."""
    out = "".join(be.stream(judge_prompt(question or PROMPT[tid], ref or REF[tid], answer, rubric))).strip()
    if rubric == "legacy-v1":
        head = out.lstrip("*# ").upper()
        verdict = "PASS" if head.startswith("PASS") else "FAIL" if head.startswith("FAIL") else "UNPARSED"
        return verdict, out
    if sentence_task is None and tid is not None:
        sentence_task = tid in SENTENCE_TASKS if tid in QLANG else False
    if sentence_correct is None and tid is not None:
        sentence_correct = tid in CORRECT_SENTENCES
    verdict, fields = parse_task_v2(out, sentence_task, sentence_correct)
    if verdict == "PASS" and language_policy == "required" and fields["language"] == "mismatch":
        verdict = "FAIL"
    return verdict, out, fields


def grade(results, judge_model, n, min_controls, quiet, rubric="legacy-v1", language_policy="reported", be=None):
    """Validate the judge on the rubric's controls, then grade every answer in place.
    Returns False (and grades nothing) if the judge misses the control bar. `be`: a backend to use
    instead of loading `judge_model` in LM Studio (tests). Results record the rubric version, its
    text hash and the control set's identity. task-v2: an unparsed control is a miss, and a run
    with any unparsed grade is marked invalid_for_confirmatory (never counted as passes)."""
    print(f"\n=== judge: {judge_model} (rubric {rubric}) ===", flush=True)
    if be is None:
        load_model(judge_model)
        be = LMStudioBackend(model=judge_model, temperature=0.0,
                             enable_thinking=False, max_tokens=80 if rubric == "legacy-v1" else 120)
    controls, cid = controls_for(rubric)
    agree, misses, control_record = 0, [], []
    for c in controls:
        got, why, *_ = judge_one(be, None, c["answer"], rubric, c["question"], c["ref"], "reported",
                                 c.get("task") == "sentence" if rubric != "legacy-v1" else None,
                                 c["ref"].startswith("The sentence is correct") if rubric != "legacy-v1" else None)
        agree += int(got == c["label"])
        control_record.append([c["label"], got, why])     # saved, so the n/n claim is checkable
        if got != c["label"]:
            misses.append(f"{c['question'][:40]}: want {c['label']}, got {got} | {why[:100]}")
    bar = min_controls if min_controls is not None else len(controls)
    print(f"  controls agreed: {agree}/{len(controls)} (bar {bar})", flush=True)
    for line in misses:
        print(f"    MISS {line}", flush=True)
    if agree < bar:
        print("  JUDGE REJECTED: below control bar; no grades written.", flush=True)
        return False
    rubric_id = {"version": rubric, "sha256": _sha(RUBRICS[rubric]), "controls": cid,
                 "language_policy": language_policy if rubric != "legacy-v1" else "n/a"}
    for m, r in results.items():
        if "error" in r:
            continue
        hit = core = unparsed = 0
        for tid, d in r["traps"].items():
            verdicts = [list(judge_one(be, tid, a, rubric, language_policy=language_policy)) for a in d["answers"]]
            d["judge"] = verdicts
            k = sum(v[0] == "PASS" for v in verdicts)
            unparsed += sum(v[0] == "UNPARSED" for v in verdicts)
            d["judged"] = k
            hit += k
            core += k if tid in CORE else 0
            if not quiet:
                print(f"  {m[:28]:28} {tid:13} {k}/{len(verdicts)}", flush=True)
        total = sum(len(d["answers"]) for d in r["traps"].values())
        r["judged"] = f"{hit}/{total}"
        r["judged_core"] = f"{core}/{len(CORE) * n}"
        r["judged_failed"] = [t for t, d in r["traps"].items() if d["judged"] < len(d["answers"])]
        r["judge_model"] = judge_model
        r["judge_controls"] = f"{agree}/{len(controls)}"
        r["judge_control_verdicts"] = control_record      # [label, judge verdict, judge output] per control
        r["judge_unparsed"] = unparsed
        if rubric != "legacy-v1":      # legacy run files keep their historical shape
            r["judge_rubric"] = rubric_id
            r["invalid_for_confirmatory"] = unparsed > 0
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", help="comma-separated model ids to test")
    ap.add_argument("--regrade", help="re-judge answers in an earlier --out JSON (no generation)")
    ap.add_argument("--judge", help="judge model id (e.g. mistral-small-3.2-24b-instruct-2506-mlx)")
    ap.add_argument("--min-controls", type=int, default=None,
                    help="judge must agree on at least this many controls (default: all)")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.7,
                    help="sampling temperature for the tested models (judge is always 0)")
    ap.add_argument("--pack", help="language pack (.sqlite); ground traps of that language "
                    "(ids ending _<lang>) with its verified facts")
    ap.add_argument("--set", choices=sorted(SETS), default="traps",
                    help="question set (heldout_de: German questions not used for tuning)")
    ap.add_argument("--system", choices=["bench", "app"], default="bench",
                    help="system prompt: short bench prompt (history) or the apps' tutor prompt")
    ap.add_argument("--system-file", help="system prompt from a file (prompt-wording experiments)")
    ap.add_argument("--placement", choices=["system", "user"], default="system",
                    help="where the pack's facts go (see ask())")
    ap.add_argument("--only", help="comma-separated trap ids to run (default: all)")
    ap.add_argument("--oracle", action="store_true",
                    help="ground each question with the pack facts of its registered target words "
                         "(heldout_de4/dev_de_b 'words') instead of the word picker: a diagnostic upper bound "
                         "for retrieval, not deployable")
    ap.add_argument("--out", default="/tmp/ibeto_correctness.json")
    ap.add_argument("--quiet", action="store_true",
                    help="suppress per-trap lines; print only per-model scores")
    ap.add_argument("--rubric", choices=sorted(RUBRICS), default="legacy-v1",
                    help="judge rubric: legacy-v1 (historical, ignores omissions) or task-v2 (explicit)")
    ap.add_argument("--language-policy", choices=["reported", "required"], default="reported",
                    help="task-v2 only: is answering in the question's language a pass condition?")
    args = ap.parse_args()
    if not (args.models or args.regrade):
        ap.error("give --models or --regrade")
    if args.regrade and not args.judge:
        ap.error("--regrade needs --judge")
    if args.regrade:
        out = Path(args.out)
        historical = (Path(__file__).resolve().parents[1] / "docs" / "research" / "data").resolve()
        if out.exists() and (os.path.samefile(out, args.regrade) or out.resolve().is_relative_to(historical)):
            ap.error("--regrade must write a NEW --out file; historical results are never altered")
        if out.exists():
            ap.error(f"--regrade refuses to overwrite an existing file: {out}")
    if args.oracle and (args.set not in ("heldout_de4", "dev_de_b", "dev_de_c", "dev_de_h", "dev_de_f", "dev_de_s", "dev_de_s2", "dev_de_s3") or not args.pack):
        ap.error("--oracle needs --pack and a set with target words (heldout_de4, dev_de_b, dev_de_c, dev_de_h, dev_de_f, dev_de_s, dev_de_s2, dev_de_s3)")
    if args.oracle and config(open_pack(args.pack)).get("retrieval", 1) < 2:
        ap.error("--oracle needs a retrieval-v2 pack (it measures v2 with a perfect word picker)")
    if args.rubric == "legacy-v1" and args.language_policy != "reported":
        ap.error("--language-policy applies to --rubric task-v2 only")

    base = (Path(args.system_file).read_text(encoding="utf-8").strip() if args.system_file
            else APP_SYSTEM if args.system == "app" else SYSTEM)
    traps = [t for t in SETS[args.set] if not args.only or t[0] in args.only.split(",")]
    pack, pack_lang = None, None
    if args.pack:
        pack = open_pack(args.pack)
        pack_lang = pack.execute("SELECT value FROM meta WHERE key='lang'").fetchone()[0]
    run_meta = {"set": args.set, "n": args.n, "system": args.system_file or args.system,
                "system_sha256": hashlib.sha256(base.encode()).hexdigest(), "placement": args.placement,
                "oracle": args.oracle, "pack": None,
                # review §23a finding 9: when the run started and at which commit (plan-before-run is checkable)
                "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                           cwd=Path(__file__).resolve().parents[1]).stdout.strip(),
                "git_dirty": bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                                                 capture_output=True, text=True,
                                                 cwd=Path(__file__).resolve().parents[1]).stdout.strip())}
    if pack is not None:
        run_meta["pack"] = {"sha256": hashlib.sha256(Path(args.pack).expanduser().read_bytes()).hexdigest(),
                            "retrieval": config(pack).get("retrieval", 1),
                            "facts": config(pack).get("facts", 1),     # facts style (§21); 1 for older packs
                            "checks": config(pack).get("checks", [])}  # code-decided verdicts (§22)
    results = {}
    if args.regrade:
        with open(args.regrade) as f:
            results = json.load(f)
    for m in [x.strip() for x in (args.models or "").split(",") if x.strip()]:
        print(f"\n=== {m} ===", flush=True)
        try:
            load_model(m)
        except (RuntimeError, subprocess.TimeoutExpired) as e:  # one bad model must not sink the run
            print(f"  LOAD FAILED: {e}", flush=True)
            results[m] = {"error": str(e)}
            continue
        be = LMStudioBackend(model=m, temperature=args.temperature,
                             enable_thinking=False, max_tokens=160)
        per_trap = {}
        for tid, prompt, must, mustnot in traps:
            answers, passes, sent = [], 0, []
            grounded = tid.endswith(f"_{pack_lang}") or QLANG.get(tid) == pack_lang
            words = WORDS[tid] if args.oracle else None
            for _ in range(args.n):
                a = ask(be, prompt, pack if grounded else None,
                        base, args.placement, words, sent)
                answers.append(a)
                passes += int(score(a, must, mustnot))
            per_trap[tid] = {"pass": passes, "answers": answers}
            if pack is not None:     # the facts actually sent, one per answer
                per_trap[tid]["grounding"] = sent
            if not args.quiet:
                print(f"  {tid:13} {passes}/{args.n}  | {answers[0][:90]}", flush=True)
        hit = sum(v["pass"] for v in per_trap.values())
        core = sum(v["pass"] for t, v in per_trap.items() if t in CORE)
        failed = [t for t, v in per_trap.items() if v["pass"] < args.n]
        results[m] = {"temperature": args.temperature, "run_meta": run_meta,
                      "score": f"{hit}/{len(traps) * args.n}",
                      "core": f"{core}/{len(CORE) * args.n}",
                      "failed": failed, "traps": per_trap}
        print(f"  --> {m}: full {results[m]['score']}  core {results[m]['core']}", flush=True)

    judged_ok = (grade(results, args.judge, args.n, args.min_controls, args.quiet, args.rubric,
                       args.language_policy) if args.judge else None)

    if args.regrade and judged_ok is False:
        raise SystemExit(f"judge rejected: nothing written to {args.out}")
    with open(args.out, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved -> {args.out}")
    print(f"\n== SCORES ({len(traps)} traps x n={args.n}; core = original 5) ==")
    for m, r in results.items():
        if "error" in r:
            print(f'{m:52} LOAD FAILED')
        else:
            print(f'{m:44} keyword {r["score"]:>6} core {r["core"]:>5}', end="")
            if "judged" in r:
                print(f' | judged {r["judged"]:>6} core {r["judged_core"]:>5}  '
                      f'imperfect: {", ".join(r["judged_failed"]) or "-"}')
            else:
                print(f'  imperfect: {", ".join(r["failed"]) or "-"}')
    if judged_ok is False:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
