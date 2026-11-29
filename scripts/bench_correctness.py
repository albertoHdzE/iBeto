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
import json
import subprocess
from pathlib import Path

from ibeto.llm.lmstudio import LMStudioBackend
from ibeto.llm.manager import load_model
from ibeto.packs.lookup import grounding, open_pack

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
# language of each question, for --pack: ids of earlier sets end in _<lang>; set 4 is all German
QLANG = {x["id"]: "de" for x in HELDOUT_DE4_ITEMS}
SETS = {"traps": TRAPS, "heldout_de": HELDOUT_DE, "heldout_de2": HELDOUT_DE2,
        "heldout_de3": HELDOUT_DE3, "heldout_de4": HELDOUT_DE4}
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
REF |= {x["id"]: x["ref"] for x in HELDOUT_DE4_ITEMS}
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


# --system app: the tutor prompt the apps actually send (owner: ibeto/prompts/assistant.md)
APP_SYSTEM = (Path(__file__).resolve().parents[1] / "ibeto" / "prompts" / "assistant.md"
              ).read_text(encoding="utf-8").strip()


def ask(be, prompt, pack=None, base=SYSTEM, placement="system"):
    """pack: open language-pack connection; its verified facts for the words in the
    prompt (ibeto.packs.lookup.grounding) go either at the end of the system prompt
    (placement="system", what mobile/src/llm.ts reply() does) or right before the
    question in the user turn (placement="user")."""
    system, user = base, prompt
    facts = grounding(pack, prompt) if pack is not None else ""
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


def judge_one(be, tid, answer):
    """Grade one answer -> ("PASS"|"FAIL"|"UNPARSED", reason)."""
    out = "".join(be.stream([
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": f"QUESTION: {PROMPT[tid]}\nREFERENCE: {REF[tid]}\nANSWER: {answer}"},
    ])).strip()
    head = out.lstrip("*# ").upper()
    verdict = "PASS" if head.startswith("PASS") else "FAIL" if head.startswith("FAIL") else "UNPARSED"
    return verdict, out


def grade(results, judge_model, n, min_controls, quiet):
    """Validate the judge on JUDGE_CONTROLS, then grade every answer in place.
    Returns False (and grades nothing) if the judge misses the control bar."""
    print(f"\n=== judge: {judge_model} ===", flush=True)
    load_model(judge_model)
    be = LMStudioBackend(model=judge_model, temperature=0.0,
                         enable_thinking=False, max_tokens=80)
    agree, misses = 0, []
    for tid, ans, want in JUDGE_CONTROLS:
        got, why = judge_one(be, tid, ans)
        agree += int(got == want)
        if got != want:
            misses.append(f"{tid}: want {want}, got {got} | {why[:100]}")
    bar = min_controls if min_controls is not None else len(JUDGE_CONTROLS)
    print(f"  controls agreed: {agree}/{len(JUDGE_CONTROLS)} (bar {bar})", flush=True)
    for line in misses:
        print(f"    MISS {line}", flush=True)
    if agree < bar:
        print("  JUDGE REJECTED: below control bar; no grades written.", flush=True)
        return False
    for m, r in results.items():
        if "error" in r:
            continue
        hit = core = unparsed = 0
        for tid, d in r["traps"].items():
            verdicts = [judge_one(be, tid, a) for a in d["answers"]]
            d["judge"] = verdicts
            k = sum(v == "PASS" for v, _ in verdicts)
            unparsed += sum(v == "UNPARSED" for v, _ in verdicts)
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
        r["judge_controls"] = f"{agree}/{len(JUDGE_CONTROLS)}"
        r["judge_unparsed"] = unparsed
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
    ap.add_argument("--out", default="/tmp/ibeto_correctness.json")
    ap.add_argument("--quiet", action="store_true",
                    help="suppress per-trap lines; print only per-model scores")
    args = ap.parse_args()
    if not (args.models or args.regrade):
        ap.error("give --models or --regrade")
    if args.regrade and not args.judge:
        ap.error("--regrade needs --judge")

    base = (Path(args.system_file).read_text(encoding="utf-8").strip() if args.system_file
            else APP_SYSTEM if args.system == "app" else SYSTEM)
    traps = [t for t in SETS[args.set] if not args.only or t[0] in args.only.split(",")]
    pack, pack_lang = None, None
    if args.pack:
        pack = open_pack(args.pack)
        pack_lang = pack.execute("SELECT value FROM meta WHERE key='lang'").fetchone()[0]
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
            answers, passes = [], 0
            for _ in range(args.n):
                grounded = tid.endswith(f"_{pack_lang}") or QLANG.get(tid) == pack_lang
                a = ask(be, prompt, pack if grounded else None,
                        base, args.placement)
                answers.append(a)
                passes += int(score(a, must, mustnot))
            per_trap[tid] = {"pass": passes, "answers": answers}
            if not args.quiet:
                print(f"  {tid:13} {passes}/{args.n}  | {answers[0][:90]}", flush=True)
        hit = sum(v["pass"] for v in per_trap.values())
        core = sum(v["pass"] for t, v in per_trap.items() if t in CORE)
        failed = [t for t, v in per_trap.items() if v["pass"] < args.n]
        results[m] = {"temperature": args.temperature,
                      "score": f"{hit}/{len(traps) * args.n}",
                      "core": f"{core}/{len(CORE) * args.n}",
                      "failed": failed, "traps": per_trap}
        print(f"  --> {m}: full {results[m]['score']}  core {results[m]['core']}", flush=True)

    judged_ok = grade(results, args.judge, args.n, args.min_controls, args.quiet) if args.judge else None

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
