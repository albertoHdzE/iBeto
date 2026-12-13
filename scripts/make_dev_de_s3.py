"""Builds scripts/dev_de_s3.json: development set S3 (sentence-correction questions) for check aux v2 (lookup.py,
"aux2"; IMPLEMENTATION_REPORT.md §25), written after v2 was frozen (commit 032f6e7) and before v2 had run on any
of it. Same groups, prompts and references as set S2 (make_dev_de_s2.build_set):

    uv run python scripts/make_dev_de_s3.py            # refuses to overwrite an existing file

- "wrong": haben with a verb the pack lists as sein-only. Built to go through v2's reading paths: question
  adverbs, dative pronouns, numeral and quantifier subjects, a determiner standing alone, prepositional phrases
  with coordination, a pronoun or a genitive; and a few structures expected to be refused (a subordinate clause,
  "heute Morgen", possessive sein), so recall is not measured on easy cases only.
- "right_listed": a CORRECT haben sentence whose verb the pack lists as sein-only. The check must stay silent.
  Subgroup `object`: a direct object or a reflexive in the shapes v2 must refuse (a fused preposition before the
  object, a quantifier, a numeral, a bare noun, coordinated objects, es/sie, a was-question, an accusative time
  phrase). Subgroup `infinitive`: lassen / sehen / a modal + infinitive.
- "right_sein", "right_haben": correct sentences.

Sentences written by Claude as German reviewer (§17), one fresh verb each. Excluded: set S2's exclusion list and
its verbs, and every word read while v2 was designed (PROBED: the §25 golden prompts, the development-corpus
cases v2 lost against v1, the §25 exceptions). Base model only.
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_dev_de_s2 as S2  # noqa: E402

OUT = HERE / "dev_de_s3.json"
PROBED = {
    # §25 golden prompts (tests/test_packs.py GOLDEN_AUX_EXTRA, v2 block)
    "anlaufen", "abschrecken", "heimkommen", "einfallen", "auffallen", "umkommen", "steigen", "werden",
    "misslingen", "bleiben", "kommen", "durchkommen", "erleben", "wandern", "begegnen", "wachsen", "gehen",
    # development-corpus cases v2 lost against v1, read one by one (§25.2)
    "klettern", "geschehen", "hingehen", "stehenbleiben", "sterben", "verschwinden", "hergehen", "sitzenbleiben",
    "schwimmen", "aussterben", "entgegenkommen", "durchfallen", "unterkommen", "hinkommen", "abbleiben",
    "ausbrechen", "zurückkehren", "reisen", "hüpfen", "springen", "emporschnellen", "ausrinnen", "abperlen",
    "runterfallen", "gelangen", "eintreten",
    # §25 exceptions
    "wachen", "hocken", "vorstehen", "fortwähren", "kreisen", "paddeln", "galoppieren", "desertieren", "flanieren",
    "sprinten", "korrodieren", "faulen", "streunen", "staken", "bereitstehen", "näherstehen", "einstehen",
}
# (verb, participle, correct sentence with sein)
WRONG = [
    ("versterben", "verstorben", "Unser Nachbar ist im Alter von 90 Jahren verstorben."),
    ("abblättern", "abgeblättert", "Die Farbe ist von der Wand abgeblättert."),
    ("abfließen", "abgeflossen", "Das Wasser ist nicht richtig abgeflossen."),
    ("waten", "gewatet", "Wir sind durch den Bach gewatet."),
    ("schlüpfen", "geschlüpft", "Die Küken sind heute Morgen geschlüpft."),
    ("sickern", "gesickert", "Regenwasser ist durch die Decke gesickert."),
    ("erstarren", "erstarrt", "Sie ist vor Angst erstarrt."),
    ("sprießen", "gesprossen", "Überall ist frisches Gras gesprossen."),
    ("kollidieren", "kollidiert", "Zwei Autos sind auf der Kreuzung kollidiert."),
    ("erklingen", "erklungen", "Plötzlich ist Musik aus dem Fenster erklungen."),
    ("gefrieren", "gefroren", "Der See ist über Nacht gefroren."),
    ("verzweifeln", "verzweifelt", "Ich bin an dieser Aufgabe fast verzweifelt."),
    ("pilgern", "gepilgert", "Meine Tante ist nach Santiago gepilgert."),
    ("gedeihen", "gediehen", "Die Tomaten sind in diesem Sommer prächtig gediehen."),
    ("verschwimmen", "verschwommen", "Die Buchstaben sind mir vor den Augen verschwommen."),
    ("ausflippen", "ausgeflippt", "Mein Vater ist total ausgeflippt."),
    ("glücken", "geglückt", "Das Experiment ist endlich geglückt."),
    ("gerinnen", "geronnen", "Ich glaube, dass die Milch in der Hitze geronnen ist."),
    ("huschen", "gehuscht", "Eine Maus ist über den Boden gehuscht."),
    ("absteigen", "abgestiegen", "Unser Verein ist in die zweite Liga abgestiegen."),
    ("entgehen", "entgangen", "Das ist mir völlig entgangen."),
    ("einschlummern", "eingeschlummert", "Wann ist das Baby eingeschlummert?"),
    ("implodieren", "implodiert", "Der alte Fernseher ist implodiert."),
    ("strömen", "geströmt", "Viele Menschen sind auf den Platz geströmt."),
    ("entfallen", "entfallen", "Sein Name ist mir entfallen."),
    ("ausfallen", "ausgefallen", "Der Unterricht ist heute wegen des Schnees ausgefallen."),
    ("zusammenstürzen", "zusammengestürzt", "Das alte Haus ist im Sturm zusammengestürzt."),
    ("herlaufen", "hergelaufen", "Die Katze ist hinter mir hergelaufen."),
    ("radeln", "geradelt", "Wir sind mit Freunden und Kollegen an den See geradelt."),
    ("jetten", "gejettet", "Wohin seid ihr im Urlaub gejettet?"),
]
# (verb, participle as the pack lists it, correct haben sentence, subgroup, why haben)
RIGHT_LISTED = [
    ("zuwuchern", "zugewuchert", "Brombeeren haben alle Wege zugewuchert.", "object",
     "transitive zuwuchern 'to overgrow' (the paths are the object)"),
    ("verformen", "verformt", "Die Hitze hat Flaschen und Becher verformt.", "object",
     "verformen 'to deform' is transitive"),
    ("versiffen", "versifft", "Die Mieter haben in einem Jahr zwei Zimmer versifft.", "object",
     "colloquial transitive versiffen 'to make filthy' (the rooms are the object)"),
    ("abstumpfen", "abgestumpft", "Die viele Arbeit hat sie abgestumpft.", "object",
     "abstumpfen 'to make numb' is transitive; sie is the object"),
    ("untertauchen", "untergetaucht", "Die Kinder haben sich im Pool gegenseitig untergetaucht.", "object",
     "reflexive: they dunked each other"),
    ("ausfliegen", "ausgeflogen", "Der Hubschrauber hat Verletzte ausgeflogen.", "object",
     "ausfliegen 'to fly out (people)' is transitive"),
    ("verkugeln", "verkugelt", "Ich habe mir beim Sport die Schulter verkugelt.", "object",
     "a shoulder as direct object"),
    ("überströmen", "überströmt", "Nach dem Regen hat der Fluss Wiesen und Felder überströmt.", "object",
     "inseparable überströmen 'to flood' is transitive"),
    ("überwachsen", "überwachsen", "Der Efeu hat die ganze Mauer überwachsen.", "object",
     "inseparable überwachsen 'to overgrow' is transitive"),
    ("desoxidieren", "desoxidiert", "Der Chemiker hat das Metall desoxidiert.", "object",
     "desoxidieren 'to deoxidise' is transitive"),
    ("vergären", "vergoren", "Die Hefe hat den Zucker vergoren.", "object", "vergären 'to ferment' is transitive"),
    ("verwestlichen", "verwestlicht", "Der Tourismus hat das Dorf verwestlicht.", "object",
     "verwestlichen 'to westernise' is transitive"),
    ("vergammeln", "vergammelt", "Er hat den ganzen Sonntag vergammelt.", "object",
     "colloquial vergammeln 'to waste (time)' is transitive"),
    ("zerfasern", "zerfasert", "Was hat die Katze zerfasert?", "object", "was is the direct object"),
    ("kugeln", "gekugelt", "Wir haben uns vor Lachen gekugelt.", "object", "reflexive sich kugeln"),
    ("festlaufen", "festgelaufen", "Die Verhandlungen haben sich festgelaufen.", "object",
     "reflexive sich festlaufen"),
    ("ausschreiten", "ausgeschritten", "Der Architekt hat den Raum ausgeschritten.", "object",
     "ausschreiten 'to pace out' is transitive"),
    ("zergehen", "zergangen", "Ich habe die Butter in der Pfanne zergehen lassen.", "infinitive",
     "the Perfekt of lassen"),
    ("volllaufen", "vollgelaufen", "Er hat die Wanne volllaufen lassen.", "infinitive", "the Perfekt of lassen"),
    ("verwildern", "verwildert", "Die Besitzer haben den Garten verwildern lassen.", "infinitive",
     "the Perfekt of lassen"),
    ("entwischen", "entwischt", "Der Wächter hat den Dieb entwischen lassen.", "infinitive", "the Perfekt of lassen"),
    ("herankommen", "herangekommen", "Wir haben den Sturm herankommen sehen.", "infinitive", "the Perfekt of sehen"),
    ("vorbeigehen", "vorbeigegangen", "Sie hat die Gelegenheit vorbeigehen lassen.", "infinitive",
     "the Perfekt of lassen"),
    ("verrotten", "verrottet", "Der Bauer hat die Ernte verrotten lassen.", "infinitive", "the Perfekt of lassen"),
    ("einnicken", "eingenickt", "Wir haben ihn im Sessel einnicken sehen.", "infinitive", "the Perfekt of sehen"),
    ("reinkommen", "reingekommen", "Wir haben niemanden reinkommen lassen.", "infinitive", "the Perfekt of lassen"),
    ("weiterreisen", "weitergereist", "Sie haben nach dem Frühstück weiterreisen dürfen.", "infinitive",
     "the Perfekt of dürfen"),
]
RIGHT_SEIN = [
    ("erkalten", "erkaltet", "Der Tee ist längst erkaltet."),
    ("verebben", "verebbt", "Der Lärm ist langsam verebbt."),
    ("verhallen", "verhallt", "Seine Worte sind ungehört verhallt."),
    ("erbleichen", "erbleicht", "Er ist vor Schreck erbleicht."),
    ("verstauben", "verstaubt", "Die Bücher sind im Regal verstaubt."),
    ("vereitern", "vereitert", "Die Wunde ist vereitert."),
    ("ergrünen", "ergrünt", "Die Wiesen sind wieder ergrünt."),
    ("schlittern", "geschlittert", "Das Auto ist über das Eis geschlittert."),
    ("verkalken", "verkalkt", "Die Kaffeemaschine ist verkalkt."),
    ("zerplatzen", "zerplatzt", "Der Luftballon ist zerplatzt."),
]
RIGHT_HABEN = [
    ("plaudern", "geplaudert", "Ich habe gestern mit meiner Schwester geplaudert."),
    ("gähnen", "gegähnt", "Wir haben den ganzen Abend gegähnt."),
    ("zelten", "gezeltet", "Er hat im Garten gezeltet."),
    ("schwitzen", "geschwitzt", "Ich habe in der Sauna eine Stunde geschwitzt."),
    ("grillen", "gegrillt", "Mein Mann hat heute Abend gegrillt."),
    ("musizieren", "musiziert", "Die Kinder haben im Hof musiziert."),
    ("schnarchen", "geschnarcht", "Er hat die ganze Nacht geschnarcht."),
    ("übernachten", "übernachtet", "Wir haben in einem Hotel übernachtet."),
    ("niesen", "geniest", "Das Baby hat oft geniest."),
    ("tapezieren", "tapeziert", "Ich habe die Küche tapeziert."),
]
GROUPS = {"wrong": WRONG, "right_listed": RIGHT_LISTED, "right_sein": RIGHT_SEIN, "right_haben": RIGHT_HABEN}
SIZES = {"wrong": 30, "right_listed": 27, "right_sein": 10, "right_haben": 10}
SUBGROUPS = {"object": 17, "infinitive": 10}
PROVENANCE = (
    "Development set S3, built 2026-12-12 by scripts/make_dev_de_s3.py: sentences written by Claude as German "
    "reviewer (§17), verbs checked against pack-de-v1's auxiliaries, after check aux v2 was frozen (032f6e7) and "
    "before v2 had run on any of it. Development only, base model only.")


def excluded() -> set[str]:
    s2 = json.loads((HERE / "dev_de_s2.json").read_text(encoding="utf-8"))
    return set(s2["excluded"]["words"]) | {x["words"][0] for x in s2["items"]} | PROBED


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = S2.build_set(GROUPS, "s3", excluded(), PROVENANCE)
    S2.check_set(d, SIZES, SUBGROUPS)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["group"] for x in d["items"]))


if __name__ == "__main__":
    main()
