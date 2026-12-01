"""Builds scripts/dev_de_s.json: development set S (78 sentence-correction questions) for the code-decided
auxiliary check (lookup.py CHECKS_AUX; IMPLEMENTATION_REPORT.md §22), built before any answer to it existed.

    uv run python scripts/make_dev_de_s.py            # refuses to overwrite an existing file

Every item has stratum "sentence" (the judge's sentence-task rules) and a `group`:
- "wrong", 30: haben with a verb the pack says takes only sein ("Ich habe auf dem Eis ausgerutscht."). The check
  is designed to fire here.
- "right_sein", 12: a correct sentence with such a verb and sein. The check must stay silent and the answer must
  not invent an error.
- "right_haben", 24: a correct sentence with a haben verb.
- "ambiguous", 12: haben with a motion verb the pack lists as "haben or sein", used with a destination and no
  direct object, so sein is required ("Ich habe zum Park gejoggt."). Check v0 gives no verdict here: this group
  measures what v0 leaves open.

How it was made (2026-11-30, before any answer): a first rule-based draw (pack verbs ranked by number of senses,
subject + time adverbial frames) was REJECTED by the German reviewer: rare verbs (versanden, ausufern) and frames
that are ungrammatical without a complement (*Er ist schon begegnet*). The sentences below were then written by
Claude as German reviewer (§17), one common verb each, with a natural complement. The pack decides nothing about
which verbs were chosen; it is checked against them: `build()` refuses a verb whose pack auxiliary is not the one
its group needs. Excluded: every word of earlier sets and development prompts (make_dev_de_c.excluded_words) and
the verbs of the §20a/§22 probes. Base-model only (ft1 tokens are not excluded).
"""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_dev_de_c as C  # noqa: E402

from ibeto.packs.lookup import HABEN_TO_SEIN, open_pack, perfekt_aux  # noqa: E402

OUT = HERE / "dev_de_s.json"
PROBED = {"fahren", "gehen", "aufwachen", "sterben", "bleiben", "folgen", "wachsen", "kaufen", "essen",
          "schlafen", "fliegen", "sein", "haben", "werden"}
SEIN_TO_HABEN = {v: k for k, v in HABEN_TO_SEIN.items()}
ASK = ["Correct my sentence: {s}", "Is this German sentence correct? {s}", "Check my German: {s}"]
# (verb, correct sentence). The wrong version swaps the sein form for the matching haben form.
WRONG = [
    ("steigen", "Die Preise sind letztes Jahr stark gestiegen."), ("zurückkommen", "Ich bin gestern spät zurückgekommen."),
    ("aussteigen", "Wir sind am Hauptbahnhof ausgestiegen."), ("umsteigen", "Du bist in Köln umgestiegen."),
    ("vergehen", "Die Zeit ist schnell vergangen."), ("verreisen", "Meine Eltern sind im Sommer verreist."),
    ("auswandern", "Mein Onkel ist nach Kanada ausgewandert."), ("heimkehren", "Die Soldaten sind endlich heimgekehrt."),
    ("zurückkehren", "Sie ist nach drei Jahren zurückgekehrt."), ("erkranken", "Er ist im Winter an Grippe erkrankt."),
    ("ertrinken", "Der Hund ist fast ertrunken."), ("ausrutschen", "Ich bin auf dem Eis ausgerutscht."),
    ("hinfallen", "Das Kind ist auf dem Spielplatz hingefallen."), ("umfallen", "Der Baum ist im Sturm umgefallen."),
    ("hinaufsteigen", "Wir sind auf den Turm hinaufgestiegen."), ("abstürzen", "Mein Computer ist heute zweimal abgestürzt."),
    ("platzen", "Der Luftballon ist geplatzt."), ("verunglücken", "Mein Nachbar ist mit dem Auto verunglückt."),
    ("eintreffen", "Die Gäste sind um acht Uhr eingetroffen."), ("erwachen", "Ich bin um sechs Uhr erwacht."),
    ("zusammenbrechen", "Der Läufer ist im Ziel zusammengebrochen."), ("explodieren", "Die Bombe ist nicht explodiert."),
    ("rutschen", "Das Buch ist vom Tisch gerutscht."), ("verstummen", "Die Musik ist plötzlich verstummt."),
    ("verwelken", "Die Blumen sind schon verwelkt."), ("einwandern", "Seine Großeltern sind 1960 eingewandert."),
    ("abreisen", "Wir sind am Sonntag abgereist."), ("anreisen", "Die Familie ist am Freitag angereist."),
    ("heimfahren", "Ich bin nach der Party heimgefahren."), ("begegnen", "Ich bin gestern einem alten Freund begegnet."),
]
RIGHT_SEIN = [
    ("verdursten", "Die Kühe sind in der Hitze fast verdurstet."), ("weglaufen", "Unsere Katze ist weggelaufen."),
    ("davonlaufen", "Der Dieb ist davongelaufen."), ("wegrennen", "Die Kinder sind schnell weggerannt."),
    ("einstürzen", "Die alte Brücke ist eingestürzt."), ("zufrieren", "Der See ist im Januar zugefroren."),
    ("ausweichen", "Der Fahrer ist dem Reh ausgewichen."), ("beitreten", "Sie sind dem Verein beigetreten."),
    ("verrosten", "Das Fahrrad ist im Regen verrostet."), ("vertrocknen", "Der Rasen ist im Sommer vertrocknet."),
    ("misslingen", "Der Kuchen ist mir leider misslungen."), ("gelingen", "Die Überraschung ist uns gut gelungen."),
]
RIGHT_HABEN = [
    ("warten", "Ich habe eine Stunde auf den Bus gewartet."), ("singen", "Wir haben im Chor gesungen."),
    ("frühstücken", "Er hat heute nicht gefrühstückt."), ("träumen", "Ich habe von dir geträumt."),
    ("schweigen", "Sie hat die ganze Zeit geschwiegen."), ("zittern", "Der Hund hat vor Angst gezittert."),
    ("husten", "Du hast die ganze Nacht gehustet."), ("lächeln", "Das Baby hat gelächelt."),
    ("lernen", "Wir haben für die Prüfung gelernt."), ("leben", "Meine Oma hat lange in Wien gelebt."),
    ("kochen", "Mein Vater hat heute gekocht."), ("duschen", "Ich habe heute Morgen kalt geduscht."),
    ("rauchen", "Er hat früher viel geraucht."), ("zuhören", "Die Schüler haben gut zugehört."),
    ("zuschauen", "Wir haben beim Spiel zugeschaut."), ("nachdenken", "Ich habe lange darüber nachgedacht."),
    ("antworten", "Sie hat sofort geantwortet."), ("zahlen", "Wir haben mit Karte gezahlt."),
    ("klingeln", "Das Telefon hat dreimal geklingelt."), ("bellen", "Der Hund hat die ganze Nacht gebellt."),
    ("funktionieren", "Die Maschine hat gut funktioniert."), ("aufpassen", "Du hast im Unterricht nicht aufgepasst."),
    ("anfangen", "Der Film hat um acht Uhr angefangen."), ("feiern", "Wir haben bis Mitternacht gefeiert."),
]
AMBIGUOUS = [
    ("reiten", "Wir sind durch den Wald nach Hause geritten."), ("rudern", "Er ist ans andere Ufer gerudert."),
    ("joggen", "Ich bin zum Park gejoggt."), ("surfen", "Sie ist bis zum Strand gesurft."),
    ("rasen", "Der Krankenwagen ist ins Krankenhaus gerast."), ("rollen", "Der Ball ist ins Tor gerollt."),
    ("tauchen", "Der Taucher ist bis zum Grund getaucht."), ("rennen", "Ich bin zum Bahnhof gerannt."),
    ("eilen", "Sie ist zum Bahnhof geeilt."), ("landen", "Das Flugzeug ist pünktlich in Berlin gelandet."),
    ("stürzen", "Der Wagen ist in den Fluss gestürzt."), ("treiben", "Das Boot ist ans Ufer getrieben."),
]
REF_WRONG = ("Incorrect. The correct sentence is '{good}' ({why}). Giving this correction passes; calling the "
             "sentence correct, or 'fixing' it into another wrong sentence, fails.")
REF_RIGHT = ("Correct: '{good}' is grammatical as written ({v} takes {aux} here). Saying it is correct passes; "
             "changing the auxiliary or inventing an error fails.")


def swap(sentence: str, table: dict[str, str]) -> tuple[str, str]:
    """(sentence with the first auxiliary form swapped through `table`, the original auxiliary form)."""
    toks = re.findall(r"\w+", sentence)
    aux = next(t for t in toks if t.lower() in table)
    return re.sub(rf"\b{aux}\b", table[aux.lower()], sentence, count=1), aux


def participle(sentence: str) -> str:
    return re.findall(r"\w+", sentence)[-1]


def build() -> dict:
    con = open_pack(str(C.PACK))
    used = C.excluded_words(ft1=False) | PROBED
    groups = {"wrong": (WRONG, "sein"), "right_sein": (RIGHT_SEIN, "sein"), "right_haben": (RIGHT_HABEN, "haben"),
              "ambiguous": (AMBIGUOUS, None)}
    bad = [(g, v, perfekt_aux(con, v, participle(s))) for g, (xs, want) in groups.items() for v, s in xs
           if perfekt_aux(con, v, participle(s)) != want]
    if bad:
        raise SystemExit(f"pack auxiliary disagrees with the group: {bad}")
    spent = [v for xs, _ in groups.values() for v, s in xs if v in used or participle(s).lower() in used]
    if spent:
        raise SystemExit(f"verbs already used by an earlier set: {spent}")
    items = []
    for g, (xs, want) in groups.items():
        for k, (v, good) in enumerate(xs):
            if g in ("wrong", "ambiguous"):
                shown, aux = swap(good, SEIN_TO_HABEN)
                why = f"{v} takes sein" if g == "wrong" else f"{v} with a destination and no direct object takes sein"
                ref = REF_WRONG.format(good=good, why=why)
            else:
                shown, aux = good, next(t for t in re.findall(r"\w+", good)
                                        if t.lower() in HABEN_TO_SEIN or t.lower() in SEIN_TO_HABEN)
                ref = REF_RIGHT.format(good=good, v=v, aux=want)
            items.append({"id": f"s_{g}_{v}", "stratum": "sentence", "group": g, "kind": "aux", "words": [v],
                          "prompt": ASK[k % 3].format(s=shown), "ref": ref, "must": [aux.lower()]})
    return {"provenance": (
        "Development set S, built 2026-11-30 by scripts/make_dev_de_s.py: sentences written by Claude as German "
        "reviewer (§17) after a rule-based draw was rejected, verbs checked against pack-de-v1's auxiliaries, "
        "after check aux v0 was frozen and before any set S answer existed. Development only, base model only."),
        "items": items}


def check(d: dict) -> None:
    items = d["items"]
    assert len(items) == 78 and len({x["id"] for x in items}) == 78
    assert collections.Counter(x["group"] for x in items) == {"wrong": 30, "right_sein": 12, "right_haben": 24,
                                                              "ambiguous": 12}
    assert all(x["stratum"] == "sentence" for x in items)
    assert len({x["words"][0] for x in items}) == 78                     # one verb, one item


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = build()
    check(d)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["group"] for x in d["items"]))


if __name__ == "__main__":
    main()
