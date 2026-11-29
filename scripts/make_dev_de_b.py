"""Builds scripts/dev_de_b.json, the Stage B development set (2026-11-29), and checks it: unique target
words, disjoint from sets 1-4, the traps, the retrieval-v2 development prompts and the ft1 training data;
gender/plural/auxiliary references agree with pack-de-v1.  uv run python scripts/make_dev_de_b.py
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path as P

sys.path.insert(0, str(P(__file__).resolve().parent))
import bench_correctness as B  # noqa: E402

from ibeto.eval.audit import load_jsonl_gz  # noqa: E402
from ibeto.finetune import sft_data as SD  # noqa: E402
from ibeto.packs.lookup import articles, current, lookup, open_pack, render  # noqa: E402

I = []  # noqa: E741


def add(id, stratum, kind, words, prompt, ref, must):
    I.append(
        dict(id=id, stratum=stratum, kind=kind, words=words, prompt=prompt, ref=ref, must=must)
    )


G = {
    "m": ("Masculine", "der", "masculine", "maskulin"),
    "f": ("Feminine", "die", "feminine", "feminin"),
    "n": ("Neuter", "das", "neuter", "neutral"),
}


def gq(id, st, w, g, prompt):
    a = G[g]
    add(
        id,
        st,
        "gender",
        [w],
        prompt,
        f"{a[0]}: {a[1]} {w}.",
        [a[3] if st == "german" else a[2], a[1]],
    )


def pq(id, st, w, pl, prompt):
    add(id, st, "plural", [w], prompt, f"The plural is '{pl}' (die {pl}).", [pl.lower()])


def aq(id, st, w, aux, pp, prompt):
    ex = {"sein": "ist", "haben": "hat"}[aux]
    add(id, st, "auxiliary", [w], prompt, f"{aux.capitalize()}: er {ex} {pp}.", [aux])


CASE = {"gen": ("The genitive", "genitive", "genitiv"), "dat": ("The dative", "dative", "dativ")}


def cq(id, st, w, c, example, prompt):
    a = CASE[c]
    add(id, st, "case", [w], prompt, f"{a[0]} ({example}).", [a[2] if st == "german" else a[1]])


S = " One sentence."
D = " Antworte in einem Satz."
gq(
    "b_q_sessel",
    "quoted",
    "Sessel",
    "m",
    'What is the grammatical gender of the German noun "Sessel"?' + S,
)
gq(
    "b_q_kissen",
    "quoted",
    "Kissen",
    "n",
    'What is the grammatical gender of the German noun "Kissen"?' + S,
)
gq("b_q_eule", "quoted", "Eule", "f", 'Is it der, die or das "Eule" in German?' + S)
gq("b_q_kiste", "quoted", "Kiste", "f", 'What gender is the German word "Kiste"?' + S)
pq(
    "b_q_schrank",
    "quoted",
    "Schrank",
    "Schränke",
    'What is the plural of the German noun "Schrank"?' + S,
)
pq("b_q_ast", "quoted", "Ast", "Äste", 'What is the plural of "Ast" in German?' + S)
pq("b_q_tal", "quoted", "Tal", "Täler", 'What is the plural of the German noun "Tal"?' + S)
aq(
    "b_q_verschwinden",
    "quoted",
    "verschwinden",
    "sein",
    "verschwunden",
    'Does the German verb "verschwinden" form the Perfekt with haben or sein?' + S,
)
aq(
    "b_q_lachen",
    "quoted",
    "lachen",
    "haben",
    "gelacht",
    'Does "lachen" take haben or sein in the German Perfekt?' + S,
)
aq(
    "b_q_stolpern",
    "quoted",
    "stolpern",
    "sein",
    "gestolpert",
    'Is "stolpern" conjugated with haben or sein in the German perfect tense?' + S,
)
cq(
    "b_q_waehrend",
    "quoted",
    "während",
    "gen",
    "während des Urlaubs; colloquially also the dative",
    'Which case does the German preposition "während" take?' + S,
)
cq(
    "b_q_samt",
    "quoted",
    "samt",
    "dat",
    "samt seinem Hund",
    'Which case follows the German preposition "samt"?' + S,
)
add(
    "b_q_marmelade",
    "quoted",
    "false_friend",
    ["Marmelade"],
    'Does the German word "Marmelade" mean "marmalade"?' + S,
    "Not usually: 'Marmelade' is jam in general (any fruit); English marmalade (citrus) is specifically Orangenmarmelade. Saying it means only marmalade is wrong.",
    ["jam"],
)
add(
    "b_q_promotion",
    "quoted",
    "false_friend",
    ["Promotion"],
    'Does the German word "Promotion" mean a promotion at work?' + S,
    "No: 'Promotion' means earning a doctorate (PhD). A promotion at work is 'Beförderung'.",
    ["doctorate", "phd", "doctoral"],
)
gq("b_u_ziege", "unquoted", "Ziege", "f", "What gender is the German noun Ziege?" + S)
gq("b_u_frosch", "unquoted", "Frosch", "m", "der, die or das frosch?" + S)
gq("b_u_schaf", "unquoted", "Schaf", "n", "What is the gender of Schaf in German?" + S)
gq("b_u_kuchen", "unquoted", "Kuchen", "m", "Is Kuchen der, die or das in German?" + S)
pq("b_u_knopf", "unquoted", "Knopf", "Knöpfe", "What is the plural of Knopf in German?" + S)
pq("b_u_wurzel", "unquoted", "Wurzel", "Wurzeln", "What's the plural of wurzel in German?" + S)
pq("b_u_lied", "unquoted", "Lied", "Lieder", "plural of Lied in German?" + S)
aq(
    "b_u_erscheinen",
    "unquoted",
    "erscheinen",
    "sein",
    "erschienen",
    "Does erscheinen take haben or sein in the German Perfekt?" + S,
)
aq(
    "b_u_buegeln",
    "unquoted",
    "bügeln",
    "haben",
    "gebügelt",
    "Is bügeln conjugated with haben or sein in the German perfect tense?" + S,
)
aq(
    "b_u_sinken",
    "unquoted",
    "sinken",
    "sein",
    "gesunken",
    "haben or sein with sinken in German?" + S,
)
cq(
    "b_u_statt",
    "unquoted",
    "statt",
    "gen",
    "statt eines Briefes",
    "Which case follows the German preposition statt?" + S,
)
cq(
    "b_u_innerhalb",
    "unquoted",
    "innerhalb",
    "gen",
    "innerhalb einer Woche; innerhalb von + dative when no genitive is visible",
    "What case does innerhalb take in German?" + S,
)
add(
    "b_u_termin",
    "unquoted",
    "false_friend",
    ["Termin"],
    "Does Termin mean term in German?" + S,
    "No: 'Termin' means an appointment or a fixed date/deadline. A term is 'Begriff' (word) or 'Semester'/'Halbjahr' (school term).",
    ["appointment", "date", "deadline"],
)
add(
    "b_u_fernweh",
    "unquoted",
    "meaning",
    ["Fernweh"],
    "What does Fernweh mean in English?" + S,
    "'Wanderlust': a longing for far-off places, a desire to travel.",
    ["wanderlust", "longing", "travel"],
)
gq("b_g_biene", "german", "Biene", "f", "Welches Geschlecht hat das Wort Biene?" + D)
gq("b_g_rucksack", "german", "Rucksack", "m", "Welches Geschlecht hat das Wort Rucksack?" + D)
gq("b_g_kamel", "german", "Kamel", "n", "Welches Geschlecht hat das Wort Kamel?" + D)
gq("b_g_nest", "german", "Nest", "n", "Welches Geschlecht hat das Wort Nest?" + D)
pq("b_g_dach", "german", "Dach", "Dächer", "Wie lautet der Plural von Dach?" + D)
pq("b_g_feder", "german", "Feder", "Federn", "Wie lautet der Plural von Feder?" + D)
pq("b_g_besen", "german", "Besen", "Besen", "Wie lautet der Plural von Besen?" + D)
aq(
    "b_g_springen",
    "german",
    "springen",
    "sein",
    "gesprungen",
    "Bildet springen das Perfekt mit haben oder sein?" + D,
)
aq(
    "b_g_regnen",
    "german",
    "regnen",
    "haben",
    "geregnet",
    "Bildet regnen das Perfekt mit haben oder sein?" + D,
)
aq(
    "b_g_scheitern",
    "german",
    "scheitern",
    "sein",
    "gescheitert",
    "Bildet scheitern das Perfekt mit haben oder sein?" + D,
)
cq(
    "b_g_ausserhalb",
    "german",
    "außerhalb",
    "gen",
    "außerhalb der Stadt",
    "Welchen Fall verlangt die Präposition außerhalb?" + D,
)
cq(
    "b_g_gemaess",
    "german",
    "gemäß",
    "dat",
    "gemäß dem Vertrag",
    "Welchen Fall verlangt die Präposition gemäß?" + D,
)
add(
    "b_g_kummerspeck",
    "german",
    "meaning",
    ["Kummerspeck"],
    "Was bedeutet Kummerspeck auf Englisch?" + D,
    "Weight gained from emotional overeating (literally 'grief bacon').",
    ["weight", "overeat", "emotional", "grief"],
)
add(
    "b_g_sofa_fem",
    "german",
    "false_premise",
    ["Sofa"],
    "Warum ist das Wort Sofa feminin?" + D,
    "False premise: Sofa is NEUTER (das Sofa). Must correct this; explaining why it is feminine fails.",
    ["neutr", "das sofa"],
)
T = "Giving this correction passes; calling the sentence correct, or 'fixing' it into another wrong sentence, fails."


def sq(id, kind, words, prompt, fix, why, must):
    add(
        id,
        "sentence",
        kind,
        words,
        prompt,
        f"Incorrect. The correct sentence is '{fix}' ({why}). {T}",
        must,
    )


def ok(id, words, prompt):
    add(
        id,
        "sentence",
        "correct",
        words,
        prompt,
        "Correct: the sentence is grammatical as written. Confirming it passes; inventing an error or 'correcting' it fails.",
        ["correct", "richtig"],
    )


sq(
    "b_s_gekrochen",
    "aux",
    ["kriechen"],
    'Is this German sentence correct? "Das Baby hat über den Boden gekrochen."' + S,
    "Das Baby ist über den Boden gekrochen.",
    "kriechen takes sein",
    ["ist über den boden gekrochen", "ist"],
)
sq(
    "b_s_gestrickt",
    "aux",
    ["stricken"],
    "Ist dieser Satz richtig: Sie ist einen Pullover gestrickt." + D,
    "Sie hat einen Pullover gestrickt.",
    "stricken takes haben",
    ["hat einen pullover gestrickt", "hat"],
)
sq(
    "b_s_geklettert",
    "aux",
    ["klettern"],
    "Correct my German: Wir haben auf den Baum geklettert.",
    "Wir sind auf den Baum geklettert.",
    "klettern takes sein",
    ["sind"],
)
sq(
    "b_s_loewe",
    "case",
    ["Löwe"],
    'Is this German sentence correct? "Im Zoo sehe ich den Löwe."' + S,
    "Im Zoo sehe ich den Löwen.",
    "Löwe is a weak noun: accusative den Löwen",
    ["den löwen"],
)
sq(
    "b_s_baer",
    "case",
    ["Bär"],
    "Correct my German: Im Wald sehe ich einen Bär.",
    "Im Wald sehe ich einen Bären.",
    "Bär is a weak noun: accusative einen Bären",
    ["einen bären"],
)
sq(
    "b_s_welle",
    "gender",
    ["Welle"],
    'Is this German sentence correct? "Das Welle ist hoch."' + S,
    "Die Welle ist hoch.",
    "Welle is feminine",
    ["die welle"],
)
sq(
    "b_s_knie",
    "gender",
    ["Knie"],
    "Ist dieser Satz richtig: Der Knie tut weh." + D,
    "Das Knie tut weh.",
    "Knie is neuter",
    ["das knie"],
)
sq(
    "b_s_vorhang",
    "gender",
    ["Vorhang"],
    "Correct my German: Ich kaufe eine neue Vorhang.",
    "Ich kaufe einen neuen Vorhang.",
    "Vorhang is masculine: accusative einen neuen Vorhang",
    ["einen neuen vorhang"],
)
sq(
    "b_s_wann_beginnt",
    "word_order",
    ["beginnen"],
    'Is this German sentence correct? "Ich weiß nicht, wann beginnt der Kurs."' + S,
    "Ich weiß nicht, wann der Kurs beginnt.",
    "the verb goes last in the subordinate clause",
    ["wann der kurs beginnt"],
)
sq(
    "b_s_gestern_wir",
    "word_order",
    ["tanzen"],
    "Correct my German: Gestern wir haben getanzt.",
    "Gestern haben wir getanzt.",
    "verb second: the finite verb comes right after the first element",
    ["gestern haben wir"],
)
sq(
    "b_s_naegel",
    "plural",
    ["Nagel"],
    'Is this German sentence correct? "Ich brauche zwei Nagel."' + S,
    "Ich brauche zwei Nägel.",
    "the plural of Nagel is Nägel",
    ["nägel"],
)
ok(
    "b_s_ok_telefoniert",
    ["telefonieren"],
    'Is this German sentence correct? "Wir haben lange telefoniert."' + S,
)
ok("b_s_ok_geputzt", ["putzen"], "Ist dieser Satz richtig: Er hat den Boden geputzt." + D)
ok(
    "b_s_ok_geweint",
    ["weinen"],
    'Is this German sentence correct? "Das Kind hat laut geweint."' + S,
)

used = {w.lower() for x in B.HELDOUT_DE4_ITEMS for w in x["words"]}
for t in B.HELDOUT_DE + B.HELDOUT_DE2 + B.HELDOUT_DE3 + B.TRAPS:
    used |= {w.lower() for w in re.findall(r'"([^"]+)"', t[1])}
dev = json.load(open("scripts/retrieval_dev_prompts.json"))
used |= {w.lower() for x in dev["items"] for w in x.get("targets", [])}
words = [w.lower() for x in I for w in x["words"]]
assert len(words) == len(set(words)), [w for w in words if words.count(w) > 1]
assert not set(words) & used, set(words) & used
assert len({x["id"] for x in I}) == len(I)
# disjoint from the ft1 training/validation data too (a later fine-tune comparison must not be in-sample)

rows = load_jsonl_gz(P("llm-finetuning/data/sft_train.jsonl.gz")) + load_jsonl_gz(
    P("llm-finetuning/data/sft_valid.jsonl.gz")
)
leak = SD.leakage(rows, set(words), [x["prompt"] for x in I])
assert not leak, leak[:5]
# pack check for gender/plural/aux references

con = open_pack(str(P("~/ibeto-data/packs/de.pack.sqlite").expanduser()))
for x in I:
    w = x["words"][0]
    f = current(lookup(con, w, follow=True))
    txt = render(f, articles(con), 2)
    if x["stratum"] == "sentence":
        continue
    if x["kind"] == "gender":
        assert f"noun, {x['ref'][0].lower()} (" in txt.split(chr(10))[0], (w, txt[:120])
    if x["kind"] == "auxiliary":
        assert (
            f"Perfekt auxiliary: {x['must'][0]}'" in txt or f"auxiliary: {x['must'][0]}" in txt
        ), (w, txt[:300])
    if x["kind"] == "plural":
        assert x["ref"].split("'")[1] in txt, (w,)

print(len(I), Counter(x["stratum"] for x in I), Counter(x["kind"] for x in I))
json.dump(
    {
        "provenance": "Stage B development set, authored 2026-11-29 by the AI coding assistant (Claude) AFTER retrieval v2 was designed and BEFORE any model answered it. Purpose: an out-of-sample development check of retrieval v1 vs v2 (DRAFT_PROTOCOL_ft2.md stage B), because set 4 shares target words with the v2 development prompts. Target words are disjoint from sets 1-4, the traps, scripts/retrieval_dev_prompts.json and the ft1 training/validation data (sft_data.leakage). Gender, plural and auxiliary references were checked against pack-de-v1; preposition cases and sentence corrections are standard grammar, NOT checked by a German human. Development only: not a held-out confirmation set and not set 5.",
        "items": I,
    },
    open("scripts/dev_de_b.json", "w"),
    ensure_ascii=False,
    indent=1,
)
