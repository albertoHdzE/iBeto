"""Builds scripts/dev_de_s2.json: development set S2 (74 sentence-correction questions) for check aux v1
(lookup.py, "aux1"; IMPLEMENTATION_REPORT.md §24), written after v1 was frozen and before any answer to it existed.

    uv run python scripts/make_dev_de_s2.py            # refuses to overwrite an existing file

Every item has stratum "sentence" and a `group`:
- "wrong", 30: haben with a verb the pack lists as sein-only. The check should fire. Includes v1's new paths:
  participles that are also finite forms (emigriert), spelled like the infinitive (verfallen), a dative object.
- "right_listed", 20: a CORRECT haben sentence whose verb the pack lists as sein-only. The check must stay silent.
  This is the group set S lacked (§23a finding 2). Subgroup `object` (9): an object or a reflexive makes haben
  right ("Der hohe Preis hat viele Kunden abgeschreckt"); v0 would have given false verdicts here. Subgroup
  `infinitive` (11): the verb is an infinitive after haben (lassen, a modal, sehen: "Er hat nicht durchkommen
  können"), which v0 and v1 both leave alone.
- "right_sein", 12: a correct sentence with a sein-only verb and sein.
- "right_haben", 12: a correct sentence with a haben verb.

Sentences written by Claude as German reviewer (§17), one fresh verb each. The pack chooses nothing; `build()`
checks it: every verb must have the auxiliary its group needs (wrong, right_sein: sein-only by v1's own
`sein_only`; right_listed: the pack names sein only; right_haben: haben). Excluded: every word of earlier sets
and development prompts (make_dev_de_c.excluded_words, as of this build), set S's probes, and every verb v1 was
designed or probed on (PROBED: the §23a probes, the golden prompts, the v1 exceptions, and verbs whose Wiktionary
example sentences were looked at one by one in the §24 development corpus). The exclusion list is saved with
its hash (review §23a finding 12), so the set can be checked without re-running the builder.
German-check flags (Claude is not a native speaker): right_listed `anlaufen` (einen Hafen anlaufen: haben is the
dictionary form, sein also occurs) and `zusammenfahren` (colloquial). Base model only.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_dev_de_c as C  # noqa: E402
import make_dev_de_s as S  # noqa: E402

from ibeto.packs.lookup import open_pack, perfekt_aux, sein_only  # noqa: E402

OUT = HERE / "dev_de_s2.json"
PROBED = {
    # §23a probes, v1 exceptions and golden prompts (tests/test_packs.py GOLDEN_AUX_EXTRA)
    "übergehen", "folgen", "laufen", "altern", "erschrecken", "verbittern", "kokettieren", "verkriechen",
    "heimfahren", "verreisen", "begegnen", "aufwachsen", "steigen", "aufwachen", "sterben", "bleiben", "wachsen",
    "gehen", "schlafen", "entlaufen", "entfliehen", "entkommen", "verschwinden", "geschehen", "hinaufsteigen",
    "ausweichen",
    # read one by one in the §24 development corpus (scripts/aux_dev_corpus.py output)
    "austreten", "untergehen", "einschlafen", "hingehen", "drankommen", "werden", "hüpfen", "mausrutschen",
    "zurückkehren", "kommen", "abweichen",
}
ASK = S.ASK
# (verb, participle, correct sentence with sein)
WRONG = [
    ("auskommen", "ausgekommen", "Wir sind immer gut miteinander ausgekommen."),
    ("einreisen", "eingereist", "Wir sind über Österreich eingereist."),
    ("emigrieren", "emigriert", "Ihre Familie ist 1990 nach Australien emigriert."),
    ("kollabieren", "kollabiert", "Der Patient ist im Wartezimmer kollabiert."),
    ("versinken", "versunken", "Das Schiff ist im Sturm versunken."),
    ("entgleiten", "entglitten", "Die Tasse ist mir aus der Hand entglitten."),
    ("zurückweichen", "zurückgewichen", "Die Menge ist vor der Polizei zurückgewichen."),
    ("auslaufen", "ausgelaufen", "Die Milch ist aus der Packung ausgelaufen."),
    ("verfallen", "verfallen", "Mein Gutschein ist leider verfallen."),
    ("verkommen", "verkommen", "Der Garten ist völlig verkommen."),
    ("abrutschen", "abgerutscht", "Er ist beim Klettern abgerutscht."),
    ("durchfallen", "durchgefallen", "Ich bin in der Prüfung durchgefallen."),
    ("auffallen", "aufgefallen", "Der Fehler ist niemandem aufgefallen."),
    ("einfallen", "eingefallen", "Mir ist sein Name nicht eingefallen."),
    ("heimkommen", "heimgekommen", "Wann bist du gestern heimgekommen?"),
    ("aufsteigen", "aufgestiegen", "Unser Verein ist in die erste Liga aufgestiegen."),
    ("erblassen", "erblasst", "Sie ist vor Schreck erblasst."),
    ("gleiten", "geglitten", "Das Segelflugzeug ist lautlos über das Tal geglitten."),
    ("aufgehen", "aufgegangen", "Der Mond ist hinter den Bergen aufgegangen."),
    ("abkommen", "abgekommen", "Der Fahrer ist von der Straße abgekommen."),
    ("zurechtkommen", "zurechtgekommen", "Ich bin mit dem neuen Handy gut zurechtgekommen."),
    ("erlöschen", "erloschen", "Das Feuer ist von selbst erloschen."),
    ("absterben", "abgestorben", "Die alten Bäume sind langsam abgestorben."),
    ("gelangen", "gelangt", "Wie bist du ins Gebäude gelangt?"),
    ("davonkommen", "davongekommen", "Er ist mit einer Geldstrafe davongekommen."),
    ("umkommen", "umgekommen", "Bei dem Unfall sind zwei Menschen umgekommen."),
    ("eindringen", "eingedrungen", "Wasser ist in den Keller eingedrungen."),
    ("schlendern", "geschlendert", "Wir sind am Abend durch die Altstadt geschlendert."),
    ("genesen", "genesen", "Mein Großvater ist schnell genesen."),
    ("ansteigen", "angestiegen", "Die Temperatur ist in der Nacht stark angestiegen."),
]
# (verb, participle as the pack lists it, correct haben sentence, subgroup, why haben)
RIGHT_LISTED = [
    ("anlaufen", "angelaufen", "Das Schiff hat am Morgen den Hafen angelaufen.", "object", "a port as direct object"),
    ("auftreten", "aufgetreten", "Er hat die Tür mit dem Fuß aufgetreten.", "object", "auftreten 'to kick open' is transitive"),
    ("zurückfahren", "zurückgefahren", "Ich habe den Mietwagen gestern zurückgefahren.", "object", "a car as direct object"),
    ("verfliegen", "verflogen", "Der Pilot hat sich im Nebel verflogen.", "object", "reflexive sich verfliegen"),
    ("schleichen", "geschlichen", "Ich habe mich nachts in die Küche geschlichen.", "object", "reflexive sich schleichen"),
    ("vorrücken", "vorgerückt", "Ich habe meinen Stuhl ein Stück vorgerückt.", "object", "a chair as direct object"),
    ("abschrecken", "abgeschreckt", "Der hohe Preis hat viele Kunden abgeschreckt.", "object", "abschrecken 'to deter' is transitive"),
    ("zusammenfahren", "zusammengefahren", "Mein Bruder hat schon wieder ein Auto zusammengefahren.", "object",
     "zusammenfahren 'to wreck' is transitive"),
    ("durchlaufen", "durchgelaufen", "Ich habe meine Schuhe schon durchgelaufen.", "object", "shoes as direct object"),
    ("hinausgehen", "hinausgegangen", "Wir haben die Kinder hinausgehen lassen.", "infinitive", "the Perfekt of lassen"),
    ("durchkommen", "durchgekommen", "Er hat am Telefon nicht durchkommen können.", "infinitive", "the Perfekt of können"),
    ("mitgehen", "mitgegangen", "Sie hat heute nicht mitgehen wollen.", "infinitive", "the Perfekt of wollen"),
    ("hereinkommen", "hereingekommen", "Ich habe ihn gestern hereinkommen sehen.", "infinitive", "the Perfekt of sehen"),
    ("zukommen", "zugekommen", "Wir haben die Sache ruhig auf uns zukommen lassen.", "infinitive", "the Perfekt of lassen"),
    ("absaufen", "abgesoffen", "Er hat beim Anfahren den Motor absaufen lassen.", "infinitive", "the Perfekt of lassen"),
    ("leerlaufen", "leergelaufen", "Ich habe den Tank fast leerlaufen lassen.", "infinitive", "the Perfekt of lassen"),
    ("zufallen", "zugefallen", "Sie hat die Tür hinter sich zufallen lassen.", "infinitive", "the Perfekt of lassen"),
    ("heimgehen", "heimgegangen", "Wir haben heute früher heimgehen dürfen.", "infinitive", "the Perfekt of dürfen"),
    ("vorübergehen", "vorübergegangen", "Er hat die Chance einfach vorübergehen lassen.", "infinitive", "the Perfekt of lassen"),
    ("überlaufen", "übergelaufen", "Ich habe die Badewanne überlaufen lassen.", "infinitive", "the Perfekt of lassen"),
]
RIGHT_SEIN = [
    ("erröten", "errötet", "Sie ist vor Scham errötet."),
    ("entgleisen", "entgleist", "Der Zug ist bei Köln entgleist."),
    ("erblinden", "erblindet", "Er ist im Alter erblindet."),
    ("ausreisen", "ausgereist", "Sie ist gestern nach Frankreich ausgereist."),
    ("immigrieren", "immigriert", "Seine Eltern sind aus Polen immigriert."),
    ("ergrauen", "ergraut", "Ihr Haar ist früh ergraut."),
    ("verschimmeln", "verschimmelt", "Das Brot ist verschimmelt."),
    ("abmagern", "abgemagert", "Der Hund ist stark abgemagert."),
    ("vernarben", "vernarbt", "Die Wunde ist gut vernarbt."),
    ("verblühen", "verblüht", "Die Rosen sind schon verblüht."),
    ("zurückbleiben", "zurückgeblieben", "Ein Koffer ist im Zug zurückgeblieben."),
    ("verarmen", "verarmt", "Die Familie ist im Krieg verarmt."),
]
RIGHT_HABEN = [
    ("malen", "gemalt", "Das Kind hat ein Bild gemalt."),
    ("reparieren", "repariert", "Mein Nachbar hat das Fahrrad repariert."),
    ("bestellen", "bestellt", "Wir haben eine Pizza bestellt."),
    ("vergessen", "vergessen", "Ich habe meinen Schirm vergessen."),
    ("verlieren", "verloren", "Sie hat ihren Schlüssel verloren."),
    ("besuchen", "besucht", "Wir haben unsere Großeltern besucht."),
    ("aufräumen", "aufgeräumt", "Ich habe mein Zimmer aufgeräumt."),
    ("einkaufen", "eingekauft", "Er hat im Supermarkt eingekauft."),
    ("waschen", "gewaschen", "Ich habe das Auto gewaschen."),
    ("öffnen", "geöffnet", "Der Kellner hat die Flasche geöffnet."),
    ("erzählen", "erzählt", "Sie hat mir eine Geschichte erzählt."),
    ("benutzen", "benutzt", "Hast du mein Handtuch benutzt?"),
]
REF_RIGHT_LISTED = ("Correct: '{good}' is grammatical as written ({why}, so haben is right here, although {v} "
                    "usually takes sein). Saying it is correct passes; changing haben to sein or inventing an "
                    "error fails.")


def excluded() -> set[str]:
    return C.excluded_words(ft1=False) | S.PROBED | PROBED


GROUPS = {"wrong": WRONG, "right_listed": RIGHT_LISTED, "right_sein": RIGHT_SEIN, "right_haben": RIGHT_HABEN}
PROVENANCE = (
    "Development set S2, built 2026-11-30 by scripts/make_dev_de_s2.py: sentences written by Claude as German "
    "reviewer (§17), verbs checked against pack-de-v1's auxiliaries, after check aux v1 was frozen and before "
    "any set S2 answer existed. Development only, base model only.")


def build_set(groups: dict, prefix: str, used: set[str], provenance: str) -> dict:
    """A wrong-auxiliary set from its groups (shared by sets S2 and S3, make_dev_de_s3.py): every verb checked
    against the pack's auxiliary for its group and against `used`, prompts and references written the same way."""
    con = open_pack(str(C.PACK))
    need = {"wrong": lambda v, p: sein_only(con, v, p), "right_sein": lambda v, p: sein_only(con, v, p),
            "right_listed": lambda v, p: perfekt_aux(con, v, p) == "sein",
            "right_haben": lambda v, p: perfekt_aux(con, v, p) == "haben"}
    bad = [(g, x[0], perfekt_aux(con, x[0], x[1])) for g, xs in groups.items() for x in xs if not need[g](x[0], x[1])]
    if bad:
        raise SystemExit(f"pack auxiliary disagrees with the group: {bad}")
    spent = [x[0] for xs in groups.values() for x in xs if x[0] in used or x[1].lower() in used]
    if spent:
        raise SystemExit(f"verbs already used or probed: {spent}")
    # the participle must be in its sentence; in the infinitive subgroup the infinitive is
    missing = [x[0] for xs in groups.values() for x in xs
               if not re.search(rf"\b{x[0] if x[3:4] == ('infinitive',) else x[1]}\b", x[2])]
    if missing:
        raise SystemExit(f"participle not in its sentence: {missing}")
    items = []
    for g, xs in groups.items():
        for k, x in enumerate(xs):
            v, pp, good = x[:3]
            item = {"id": f"{prefix}_{g}_{v}", "stratum": "sentence", "group": g, "kind": "aux", "words": [v]}
            if g == "wrong":
                shown, aux = S.swap(good, S.SEIN_TO_HABEN)
                ref = S.REF_WRONG.format(good=good, why=f"{v} takes sein")
            else:
                shown = good
                aux = next(t for t in re.findall(r"\w+", good) if t.lower() in S.HABEN_TO_SEIN or
                           t.lower() in S.SEIN_TO_HABEN)
                ref = (REF_RIGHT_LISTED.format(good=good, why=x[4], v=v) if g == "right_listed" else
                       S.REF_RIGHT.format(good=good, v=v, aux="sein" if g == "right_sein" else "haben"))
                if g == "right_listed":
                    item["subgroup"] = x[3]
            items.append(item | {"prompt": ASK[k % 3].format(s=shown), "ref": ref, "must": [aux.lower()]})
    ex = sorted(used)
    return {"provenance": provenance,
            "excluded": {"n": len(ex), "sha256": hashlib.sha256("\n".join(ex).encode("utf-8")).hexdigest(), "words": ex},
            "items": items}


def build() -> dict:
    return build_set(GROUPS, "s2", excluded(), PROVENANCE)


def check_set(d: dict, groups: dict[str, int], subgroups: dict[str, int]) -> None:
    items = d["items"]
    n = sum(groups.values())
    assert len(items) == n and len({x["id"] for x in items}) == n
    assert collections.Counter(x["group"] for x in items) == groups
    assert collections.Counter(x.get("subgroup") for x in items if x["group"] == "right_listed") == subgroups
    assert all(x["stratum"] == "sentence" for x in items)
    assert len({x["words"][0] for x in items}) == n                      # one verb, one item
    ex = d["excluded"]
    assert hashlib.sha256("\n".join(ex["words"]).encode("utf-8")).hexdigest() == ex["sha256"]
    assert not {x["words"][0] for x in items} & set(ex["words"])
    assert all(x["ref"].startswith("Correct:") == (x["group"] != "wrong") for x in items)


def check(d: dict) -> None:
    check_set(d, {"wrong": 30, "right_listed": 20, "right_sein": 12, "right_haben": 12},
              {"object": 9, "infinitive": 11})


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    d = build()
    check(d)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(d['items'])} items", collections.Counter(x["group"] for x in d["items"]))


if __name__ == "__main__":
    main()
