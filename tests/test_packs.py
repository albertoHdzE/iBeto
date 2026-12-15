"""Language pack builder + lookup, on a tiny kaikki-shaped fixture."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs.build import add_dictionary, create
from ibeto.packs.dib import head_of, link, parse_voc_html
from ibeto.packs.lookup import articles, lookup, open_pack, render


def _e(word, pos, head, senses, forms=(), ipa=None):
    return json.dumps({
        "word": word, "pos": pos, "lang_code": "de",
        "head_templates": [{"expansion": head}] if head else [],
        "senses": [{"glosses": [g], "tags": t} for g, t in senses],
        "forms": [{"form": f, "tags": t} for f, t in forms],
        "sounds": [{"ipa": ipa}] if ipa else [],
    })


FIXTURE = [
    _e("Mädchen", "noun", "Mädchen n (strong, genitive Mädchens, plural Mädchen)",
       [("girl", ["neuter", "strong"])], [("Mädchens", ["genitive"])], "/ˈmɛːtçən/"),
    _e("Gift", "noun", "Gift f (genitive Gift, plural Giften)",
       [("gift; something given", ["feminine", "obsolete"])]),
    _e("Gift", "noun", "Gift n (strong, genitive Giftes, plural Gifte)",
       [("poison; toxin; venom", ["neuter", "strong"])], [("Giftes", ["genitive"])]),
    _e("Schweiz", "name", "die Schweiz f (proper noun, usually definite)",
       [("Switzerland", [])]),
    _e("tschüss", "intj", "tschüss", [("bye", [])]),
    _e("Eltern", "noun", "Eltern pl (plural only)", [("parents", ["plural", "plural-only"])]),
    _e("ging", "verb", "ging", [("first/third-person singular preterite of gehen",
                                 ["form-of", "preterite"])]),
    json.dumps({"word": "Haus", "pos": "noun", "lang_code": "en", "senses": [{"glosses": ["x"]}]}),
]


def _pack(tmp_path):
    out = tmp_path / "de.pack.sqlite"
    con = create(out, "de")
    n = add_dictionary(con, FIXTURE, "de")
    con.commit()
    con.close()
    return out, n


def test_dictionary_build_and_gender(tmp_path):
    out, n = _pack(tmp_path)
    assert n == 7  # other-language line skipped
    con = open_pack(str(out))
    (m,) = lookup(con, "Mädchen")
    assert (m.gender, m.ipa, m.rank) == ("n", "/ˈmɛːtçən/", 0)
    (ch,) = lookup(con, "Schweiz")
    assert ch.gender == "f"  # proper-noun head starts with the article
    (ging,) = lookup(con, "ging")
    assert ging.rank == 1


def test_obsolete_sense_ranked_last_and_labelled(tmp_path):
    out, _ = _pack(tmp_path)
    con = open_pack(str(out))
    facts = lookup(con, "Gift")
    assert [f.gender for f in facts] == ["n", "f"]  # poison first, obsolete 'gift' last
    text = render(facts, articles(con))
    assert text.index("poison") < text.index("something given")
    assert "only obsolete/rare senses" in text and "n (das)" in text


def test_inflected_form_lookup(tmp_path):
    out, _ = _pack(tmp_path)
    con = open_pack(str(out))
    (f,) = lookup(con, "Giftes")
    assert f.word == "Gift" and f.gender == "n" and "genitive" in f.via_form


def test_dib_parse_and_crosscheck(tmp_path):
    html = ('<div class="voc_sec bot_025"><span class="hi_12_0057d1">Herkunft</span>'
            '<span class="sm_sepbull">&#149;</span><span class="hi_12_0057d1">Origin</span></div>'
            '<table><tr><td>das M&auml;dchen (M&auml;dchen)</td><td>girl</td></tr>'
            '<tr><td>der M&auml;dchen</td><td>wrong</td></tr>'
            '<tr><td>Tsch&uuml;ss!</td><td>Bye!</td></tr>'
            '<tr><td>die Eltern (only plural)</td><td>parents</td></tr>'
            '<tr><td>die Schweiz</td><td>Switzerland</td></tr>'
            '<tr><td>Wie hei&szlig;t du?</td><td>What is your name?</td></tr></table>')
    rows = parse_voc_html(html)
    assert [r.topic for r in rows] == ["Herkunft • Origin"] * 6
    assert rows[0].target == "das Mädchen (Mädchen)"
    assert head_of("der Bruder (Brüder)") == ("m", "Bruder")
    assert head_of("Wie heißt du?") == (None, None)
    out, _ = _pack(tmp_path)
    con = open_pack(str(out))
    problems = [link(con, r.target)[1] for r in rows]
    assert problems[0] is None
    assert "gender mismatch" in problems[1]          # der Mädchen is caught
    assert problems[2] is None                       # sentence-initial capital
    assert problems[3] is None                       # plural "die" is not a gender claim
    assert problems[4] is None                       # proper noun
    assert problems[5] is None                       # phrase: not linked, not a problem


def test_grounding_omits_obsolete_when_current_exists(tmp_path):
    from ibeto.packs.lookup import grounding, pick_words
    out, _ = _pack(tmp_path)
    con = open_pack(str(out))
    assert pick_words(con, 'What does the German word "Gift" mean?') == ["Gift"]
    g = grounding(con, 'What does the German word "Gift" mean?')
    assert "poison" in g and "something given" not in g
    assert "neuter" in grounding(con, "Ist Mädchen feminin?")
    assert grounding(con, "Why do nouns start with capitals?") == ""


# --- Golden file: the phone's TypeScript port (mobile/src/pack.ts) must produce exactly
# what ibeto.packs.lookup.grounding produces. The fixture is a real excerpt of the German
# pack (all grammar notes + false friends + the dictionary rows the prompts touch), so the
# comparison runs through every branch. Regenerate:
#   IBETO_REGEN_GOLDEN=1 uv run pytest -q tests/test_packs.py            (outputs only)
#   IBETO_PACK=~/ibeto-data/packs/de.pack.sqlite IBETO_REGEN_GOLDEN=1 ...  (re-extract too)
GOLDEN_DIR = Path(__file__).resolve().parents[1] / "mobile" / "__tests__" / "fixtures"
GOLDEN_EXTRA = [
    "Ich habe gestern mit der Mädchen gesprochen.",
    "Gestern ich bin in die Schule gegangen und es war schön.",
    "Mein Bruder hat zwei Kinder und ein Haus.",
    "Wir haben das Auto gefahren.",
    'Was heißt "Häuser"?',
    'What does "ging" mean?',
    "How do I say I am hungry in German?",
    "Tell me about German adjective endings after der-words.",
    "Kannst du mir helfen?",
    "tschüss",
    "",
    'What does "Zabel" mean?',                      # obsolete-only entry
    "Ich bin hungry und tired heute.",              # mixed, near the language threshold
    "Das ist ein very gutes Buch für mich.",
    "Ich gehe heute mit meinem Freund ins Kino.",
]
GOLDEN_PROMPTS_FILE = GOLDEN_DIR / "pack_golden_prompts.json"   # generated from the real pack


def _golden_prompts() -> list[str]:
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "bench", Path(__file__).resolve().parents[1] / "scripts" / "bench_correctness.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    generated = (json.loads(GOLDEN_PROMPTS_FILE.read_text(encoding="utf-8"))
                 if GOLDEN_PROMPTS_FILE.exists() else [])
    return ([t[1] for t in bench.TRAPS + bench.HELDOUT_DE + bench.HELDOUT_DE2] + GOLDEN_EXTRA
            + generated)


def _generate_prompts(real: Path) -> list[str]:
    """Broad coverage from the pack itself: a question per grammar note, and course
    phrases (every 5th row of 3+ words) as learner sentences."""
    con = open_pack(str(real))
    notes = [f"Can you explain {r['title'].split(':')[0].strip()} in German?"
             for r in con.execute("SELECT title FROM note ORDER BY id")]
    phrases = [r["target"] for r in con.execute(
        "SELECT target FROM unit_vocab WHERE length(target) - length(replace(target, ' ', '')) >= 2 "
        "ORDER BY unit_id, ord")][::5]
    return notes + phrases


def _extract(real: Path, out: Path, prompts: list[str]) -> None:
    import re
    import sqlite3
    words = set()
    for p in prompts:
        for w in re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*", p) + re.findall(r'"([^"]+)"', p):
            words |= {w, w.lower(), w[:1].upper() + w[1:]}
    # retrieval v2 follows form-of glosses to their lemma ("past participle of gehen"): include
    # the lemmas named by the form-of senses of every matched entry
    r = sqlite3.connect(real)
    r.execute("CREATE TEMP TABLE w(x TEXT)")
    r.executemany("INSERT INTO w VALUES (?)", [(w,) for w in words])
    form_of = re.compile(r"(?:^|\s)of ([^\W\d_][^\s:;,()]*)")
    for gloss, in r.execute("SELECT s.gloss FROM entry e JOIN sense s ON s.entry_id=e.id WHERE e.rank=1 "
                            "AND e.word IN (SELECT x FROM w) AND ' ' || s.tags || ' ' LIKE '% form-of %'"):
        if m := form_of.search(gloss):
            words.add(m.group(1))
    r.close()
    if out.exists():
        out.unlink()
    con = create(out, "de")
    con.execute("ATTACH ? AS r", (str(real),))
    con.execute("DELETE FROM meta")
    for t in ["meta", "source", "unit", "unit_note", "unit_vocab", "note", "false_friend"]:
        con.execute(f"INSERT INTO {t} SELECT * FROM r.{t}")
    con.execute("INSERT INTO note_chunk(note_id, ord, heading, body) "
                "SELECT note_id, ord, heading, body FROM r.note_chunk")
    con.execute("CREATE TEMP TABLE w(x TEXT)")
    con.executemany("INSERT INTO w VALUES (?)", [(w,) for w in words])
    ids = ("SELECT id FROM r.entry WHERE word IN (SELECT x FROM w) OR lower(word) IN "
           "(SELECT lower(x) FROM w) UNION SELECT entry_id FROM r.form WHERE form IN "
           "(SELECT x FROM w)")
    con.execute(f"INSERT INTO entry SELECT * FROM r.entry WHERE id IN ({ids})")
    con.execute(f"INSERT INTO sense SELECT * FROM r.sense WHERE entry_id IN ({ids})")
    con.execute("INSERT INTO form SELECT * FROM r.form WHERE form IN (SELECT x FROM w)")
    con.execute("UPDATE meta SET value='2000-01-01' WHERE key='built'")
    con.commit()
    con.execute("DETACH r")
    con.execute("VACUUM")
    con.close()


# Retrieval v2 (pack meta 'grounding' with "retrieval": 2): the same fixture restamped by
# ibeto.packs.migrate, plus prompts aimed at the v2 tiers: unquoted and lower-case targets,
# option words, inflected forms, distractors, other languages and ambiguous case variants.
GOLDEN_V2_EXTRA = [
    "der die or das lampe?", "is zimmer der die or das?", "plural of freund in german?",
    "What is the plural of Lehrer in German?", "Does fallen take haben or sein in the Perfekt?",
    "is it ich bin gearbeitet or ich habe gearbeitet?", "Welches Geschlecht hat das Wort Milch?",
    "Welchen Fall verlangt die Präposition bis?", "Heißt Pickel auf Englisch pickle?",
    'Is this German sentence correct? "Ich habe gestern nach Berlin geflogen."',
    "Correct my German: Er hat heute früh aufgewacht.", "Ich finde den Studenten gut.",
    'What does the German word "der" do?', 'Explain the verb "sein" please.',
    "Is arm a German word?", "On the other hand, what is the plural of kind?",
    "Why do German nouns never start with a capital letter?",
    "What does the French word maison mean?", "How do I say thank you in Japanese?",
    "ich trinke gern tee.", "Was bedeutet Stau auf Englisch?", "Which case comes after the preposition zu?",
    # segment-initial nouns (independent review, 2026-11-28)
    "Haus: wie lautet die Mehrzahl?", "Tisch im Plural?", "Lampe, der die oder das?", "A or B?",
    # many entries per word: exercise the max_facts budget
    "Ich habe Junge, Gift, Kiefer und See gesehen.", 'Was heißt "See", "Kiefer", "Leiter" und "Band"?',
    "Der Kiefer, die Leiter, das Band und der See sind Wörter mit zwei Bedeutungen.",
]


def _golden_v2_prompts() -> list[str]:
    from ibeto.eval.runs import load_bench
    bench = load_bench()
    dev = json.loads((Path(__file__).resolve().parents[1] / "scripts" / "retrieval_dev_prompts.json")
                     .read_text(encoding="utf-8"))["items"]
    return list(dict.fromkeys(_golden_prompts() + [t[1] for t in bench.HELDOUT_DE3 + bench.HELDOUT_DE4]
                              + [x["prompt"] for x in dev] + GOLDEN_V2_EXTRA))


# Retrieval v3 (2026-11-29): English homographs in English text, the distractors that motivated it,
# and the Unicode cases where Python and the phone used to tokenise differently.
GOLDEN_V3_EXTRA = [
    "what gender is hand?", "der, die or das kind?", "plural of ball in german?", "what gender is bank in german?",
    "is it der die or das art?", "gender of baby in german?", "how do i say the bank in german, is it der bank?",
    "what does gift mean in german?", "is the noun hand feminine?", "what does the verb go mean in german?",
    "In a German main clause, does the conjugated verb go at the end of the sentence?",
    "Does Termin mean term in German?", "Why do German nouns never start with a capital letter?",
    "Ⅻ ² test", "² test", "Ist „Straße²“ richtig?", "Das ist mein Ball.", "the letter of the law in german?",
]


def _golden_v3_prompts() -> list[str]:
    return list(dict.fromkeys(_golden_v2_prompts() + GOLDEN_V3_EXTRA))


# Facts style 2 (2026-11-30, IMPLEMENTATION_REPORT.md §20a): the six simulator smoke questions, the
# probes of the fix experiment, and nouns with two genders (the "X or Y" contrast).
GOLDEN_F2_EXTRA = [
    "Is hotel der, die or das in German?", "What is the plural of the German noun Problem?",
    "Correct my sentence: Ich habe gestern nach Berlin gefahren.", "Why is the German word Kind feminine?",
    "What does bekommen mean?", "How do you say I am hungry in German?",
    "Why is the German word Mädchen feminine?", "Why is the German word Haus masculine?",
    "Correct my sentence: Wir haben letzte Woche nach Wien gefahren.",
    "Is it der or das Keks?", "What gender is Bonbon in German?",
]


def _golden_f2_prompts() -> list[str]:
    return list(dict.fromkeys(_golden_v2_prompts() + GOLDEN_F2_EXTRA))


# Check "aux3" (2026-12-13, IMPLEMENTATION_REPORT.md §26; v0 §22, v1 §24 and v2 §25 withdrawn): flagged, skipped (ambiguous verb,
# mixed participles, a sein form present, haben verbs, a possible object) and case / punctuation / quoting variants.
from ibeto.packs.lookup import HABEN_TO_SEIN, SEIN_FORMS  # noqa: E402

GOLDEN_AUX_EXTRA = [
    "Correct my sentence: Ich habe heute früh aufgewacht.", "Er hat letztes Jahr gestorben.",
    'Is this right? "Gestern habe ich, weil es regnete, zu Hause geblieben."', "Wir haben ihm gefolgt.",
    "Die Kinder haben schnell gewachsen.", "Sie hatten schon gegangen.", "Hast du gut geschlafen?",
    "Ich habe gegessen und dann nach Hause gegangen.", "Ich bin nach Hause gegangen.", "Ich habe ein Buch gekauft.",
    "Ich habe Hunger, weil ich spät aufgewacht bin.", "I have a hat, gone with the wind.",
    "Hat er wirklich gestorben?", "habe ich gestern geblieben", "Bist du gestern gegangen oder hast du gegangen?",
    "Correct my sentence: Ich habe gestern nach Berlin gefahren.",
    # v1: v0's false verdicts on correct sentences (§23a finding 2) must stay silent
    "Er hat mich übergangen.", "Das Kind hat nicht gefolgt.", "Er hat das Rennen gelaufen.",
    "Ich habe mir die Füße wund gelaufen.", "Er hat Peter übergangen.", "Er hat sich verkrochen.",
    "Ich habe mich erschrocken.", "Misserfolg hat ihn verbittert.", "Er hatte in den letzten Jahren gealtert.",
    "Er sagte, er habe mit der Linken kokettiert und sei geblieben.",
    # v1 coverage: separable participle from the form table, participle = finite form at clause end, dative object
    "Ich habe nach der Party heimgefahren.", "Meine Eltern haben im Sommer verreist.",
    "Ich habe gestern einem alten Freund begegnet.", "Wie ihr wisst, habe ich in Dortmund aufgewachsen.",
    "Die Preise haben letztes Jahr stark gestiegen.", "Gestern habe ich früh aufgewacht.",
    "Der Hund hat entlaufen.", "Die Gefangenen haben entflohen.", "Ich habe versucht zu entkommen.",
    "Sie hat heute frei und verreist morgen.", "Ich habe in der Stadt Peter begegnet.", "Er hat, als es dunkel wurde, im Wald verschwunden.",
    # v2 (§25): v1's false verdicts on set S2 (§24.5) must stay silent; the reader's paths, flagged and refused
    "Das Schiff hat am Morgen den Hafen angelaufen.", "Der hohe Preis hat viele Kunden abgeschreckt.",
    "Check my German: Wann hast du gestern heimgekommen?", "Mir hat der Name nicht eingefallen.",
    "Der Fehler hat niemandem aufgefallen.", "Bei dem Unfall haben zwei Menschen umgekommen.",
    "Die Kosten für Strom und Gas haben stark gestiegen.", "Diese Partei hat für mich unwählbar geworden.",
    "Das hat dir aber gründlich misslungen!", "Wo hast du so lange geblieben?",
    "Ich habe ihn kommen sehen.", "Er hat nicht durchkommen können.", "Viele haben etwas erlebt.",
    "Wir haben den ganzen Tag gewandert.", "Er hat Peter und Maria begegnet.",
    "Das Kind hat etwas gewachsen.", "Gestern habe gegangen.",
    # v3 (§26, Review 5 F9): a participle of two sein-only verbs names both
    "Die Milch hat über Nacht geronnen.",
    # v4 (§27): the reply keeps the learner's sentence mark (none, . ! ?, quoted, before a colon, two errors)
    "Is this German sentence correct? Wann hat sie nach Hause gekommen?", "Ich habe nach Hause gegangen!",
    'Ist das richtig: "Wann hat sie nach Hause gekommen?"', "Ich habe nach Hause gegangen: stimmt das?",
    "Ich habe gestern gegangen. Er hat gestorben?", "Ich habe nach Hause gegangen",
] + [  # every haben form the check maps, and every sein form that silences it (§23a finding 11)
    f"{h.capitalize() if k % 2 else h} wir schon gegangen?" for k, h in enumerate(HABEN_TO_SEIN)
] + [f"Ich habe gestern gegangen, {s_}." for s_ in sorted(SEIN_FORMS)]


# Set S3 (§25.3, spent): its 77 prompts are in the golden so the phone port is compared on them too (Review 5)
S3_ITEMS = json.loads((Path(__file__).resolve().parents[1] / "scripts" / "dev_de_s3.json").read_text("utf-8"))["items"]


# Set S4's model set (§26.3) too: §27's V3/V4 are measured on its replies
S4_ITEMS = json.loads((Path(__file__).resolve().parents[1] / "scripts" / "dev_de_s4.json").read_text("utf-8"))["items"]


def _golden_aux_prompts() -> list[str]:
    return list(dict.fromkeys(_golden_f2_prompts() + GOLDEN_AUX_EXTRA + [i["prompt"] for i in S3_ITEMS + S4_ITEMS]))


def test_golden_for_mobile_port(tmp_path):
    import os

    from ibeto.packs.lookup import grounding, verdict_reply
    from ibeto.packs.migrate import migrate
    gj, gp = GOLDEN_DIR / "pack_golden.json", GOLDEN_DIR / "pack_golden.sqlite"
    gj2, gp2 = GOLDEN_DIR / "pack_golden_v2.json", GOLDEN_DIR / "pack_golden_v2.sqlite"
    gj3, gp3 = GOLDEN_DIR / "pack_golden_v3.json", GOLDEN_DIR / "pack_golden_v3.sqlite"
    gj2f, gp2f = GOLDEN_DIR / "pack_golden_v2f2.json", GOLDEN_DIR / "pack_golden_v2f2.sqlite"
    gj2fa, gp2fa = GOLDEN_DIR / "pack_golden_v2f2aux3.json", GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite"
    prompts = _golden_prompts()
    if os.environ.get("IBETO_PACK"):
        real = Path(os.environ["IBETO_PACK"]).expanduser()
        GOLDEN_PROMPTS_FILE.write_text(json.dumps(_generate_prompts(real), ensure_ascii=False,
                                                  indent=1) + "\n", encoding="utf-8")
        prompts = _golden_prompts()
        _extract(real, gp, list(dict.fromkeys(_golden_v3_prompts() + GOLDEN_F2_EXTRA + GOLDEN_AUX_EXTRA
                                              + [i["prompt"] for i in S3_ITEMS + S4_ITEMS])))
        for dst, version, facts, checks in ((gp2, 2, None, None), (gp3, 3, None, None), (gp2f, 2, 2, None),
                                            (gp2fa, 2, 2, "aux3")):
            dst.unlink(missing_ok=True)            # migrate never overwrites
            migrate(gp, dst, version, facts, checks)
            c = sqlite3.connect(dst)           # the source hash differs per extraction; keep bytes stable
            c.execute("UPDATE meta SET value='fixture' WHERE key='grounding_migrated_from'")
            c.commit()
            c.execute("VACUUM")
            c.close()
    con2fa = open_pack(str(gp2fa))
    # check v5 (§27.4) needs no fixture of its own: the same data with checks ["aux5"] (jest derives it the same way)
    gp4 = tmp_path / "aux5.sqlite"
    migrate(gp2fa, gp4, 2, 2, "aux5")
    con4 = open_pack(str(gp4))
    golden2fa = {"prompts": [{"text": p, "grounding": grounding(con2fa, p), "reply": verdict_reply(con4, p)}
                             for p in _golden_aux_prompts()]}
    assert all((r["reply"] != "") == ("Checked by iBeto" in r["grounding"]) for r in golden2fa["prompts"])
    # v4 sends v3's grounding wherever v3 sends no verdict, and never a verdict line (the reply replaces the model)
    assert all("Checked by iBeto" not in grounding(con4, r["text"]) and
               (r["reply"] or grounding(con4, r["text"]) == r["grounding"]) for r in golden2fa["prompts"])
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        gj2fa.write_text(json.dumps(golden2fa, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(con2fa.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])["checks"] == ["aux3"]
    assert json.loads(gj2fa.read_text(encoding="utf-8")) == golden2fa, \
        "aux-check grounding changed: regenerate the golden (see comment) and update mobile/src/pack.ts"
    con2f = open_pack(str(gp2f))
    golden2f = {"prompts": [{"text": p, "grounding": grounding(con2f, p)} for p in _golden_f2_prompts()]}
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        gj2f.write_text(json.dumps(golden2f, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cfg2f = json.loads(con2f.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])
    assert (cfg2f["retrieval"], cfg2f["facts"], cfg2f["note_k"]) == (2, 2, 0)
    assert json.loads(gj2f.read_text(encoding="utf-8")) == golden2f, \
        "facts-2 grounding changed: regenerate the golden (see comment) and update mobile/src/pack.ts"
    con3 = open_pack(str(gp3))
    golden3 = {"prompts": [{"text": p, "grounding": grounding(con3, p)} for p in _golden_v3_prompts()]}
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        gj3.write_text(json.dumps(golden3, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(con3.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])["retrieval"] == 3
    assert json.loads(gj3.read_text(encoding="utf-8")) == golden3, \
        "v3 grounding changed: regenerate the golden (see comment) and update mobile/src/pack.ts"
    con2 = open_pack(str(gp2))
    golden2 = {"prompts": [{"text": p, "grounding": grounding(con2, p)} for p in _golden_v2_prompts()]}
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        gj2.write_text(json.dumps(golden2, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(con2.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])["retrieval"] == 2
    assert json.loads(gj2.read_text(encoding="utf-8")) == golden2, \
        "v2 grounding changed: regenerate the golden (see comment) and update mobile/src/pack.ts"
    con = open_pack(str(gp))
    golden = {"prompts": [{"text": p, "grounding": grounding(con, p)} for p in prompts]}
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        gj.write_text(json.dumps(golden, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    g = [x["grounding"] for x in golden["prompts"]]
    assert sum(bool(x) for x in g) >= 20 and "" in g
    for needle in ("neuter", "Grammar note", "FALSE FRIEND", "key facts", "of gehen",
                   "only obsolete/rare senses"):
        assert any(needle in x for x in g), f"golden no longer exercises {needle!r}"
    assert json.loads(gj.read_text(encoding="utf-8")) == golden, \
        "grounding changed: regenerate the golden (see comment) and update mobile/src/pack.ts"


# --- retrieval v2 on a constructed fixture (no full pack needed) -----------------------------
def _fo(word, pos, gloss, tags):
    return json.dumps({"word": word, "pos": pos, "lang_code": "de",
                       "senses": [{"glosses": [gloss], "tags": ["form-of", *tags]}]})


V2_FIXTURE = [
    _e("Lampe", "noun", "Lampe f (genitive Lampe, plural Lampen)", [("lamp", ["feminine"])]),
    _e("Hand", "noun", "Hand f (genitive Hand, plural Hände)", [("hand", ["feminine"])]),
    _e("Arm", "noun", "Arm m (strong, genitive Armes, plural Arme)", [("arm", ["masculine"])]),
    _e("arm", "adj", "arm (comparative ärmer)", [("poor", [])]),
    _e("gehen", "verb", "gehen (class 7 strong, past participle gegangen, auxiliary sein)", [("to go", [])]),
    _fo("gegangen", "verb", "past participle of gehen", ["participle", "past"]),
    _e("sein", "verb", "sein (irregular, past participle gewesen, auxiliary sein)", [("to be", [])]),
    _fo("ist", "verb", "third-person singular present of sein", ["present", "singular"]),
    _e("Student", "noun", "Student m (weak, genitive Studenten, plural Studenten)", [("student", ["masculine"])]),
    _fo("Studenten", "noun", "accusative singular of Student", ["accusative", "singular"]),
    _e("der", "article", "der", [("the", ["definite"])]),
    _e("die", "article", "die", [("the", ["definite"])]),
    _e("das", "article", "das", [("the", ["definite"])]),
    _e("um", "prep", "um", [("around", [])]),
]


@pytest.fixture
def v2(tmp_path):
    return _fixture_pack(tmp_path, 2)


@pytest.fixture
def v3(tmp_path):
    return _fixture_pack(tmp_path, 3)


def _fixture_pack(tmp_path, retrieval):
    from ibeto.packs.build import grounding_config
    out = tmp_path / f"v{retrieval}.pack.sqlite"
    con = create(out, "de")
    add_dictionary(con, V2_FIXTURE, "de")
    con.execute("INSERT INTO meta VALUES ('name', 'German')") if not con.execute(
        "SELECT 1 FROM meta WHERE key='name'").fetchone() else None
    con.execute("UPDATE meta SET value=? WHERE key='grounding'",
                (json.dumps(grounding_config("de", retrieval), ensure_ascii=False),))
    con.commit()
    con.close()
    return open_pack(str(out))


def test_v2_unquoted_lowercase_target_beats_option_words(v2):
    from ibeto.packs.lookup import grounding, pick_words
    assert pick_words(v2, "der die or das lampe?") == ["lampe"]      # options demoted, case variant found
    assert "Lampe — noun, f (die)" in grounding(v2, "der die or das lampe?")
    assert pick_words(v2, "Does gehen take haben or sein?") == ["gehen"]


def test_v2_quoted_function_word_stays_a_target(v2):
    from ibeto.packs.lookup import pick_words
    assert pick_words(v2, 'What does "der" mean in German?') == ["der"]
    assert pick_words(v2, 'Explain "sein" in German.') == ["sein"]
    # demoted words are still used when nothing else is there
    assert pick_words(v2, "Does sein take haben or sein?") == ["sein"]
    assert pick_words(v2, "der, die or das in German?") == []      # unquoted articles are never targets


def test_v2_inflected_forms_follow_to_the_lemma(v2):
    from ibeto.packs.lookup import grounding, pick_words
    text = 'Is this German sentence correct? "Er ist schon gegangen."'
    assert pick_words(v2, text) == ["gegangen"]                     # 'ist' -> sein: an option, demoted
    g = grounding(v2, text)
    assert "gehen — verb [gegangen = past participle of gehen]" in g
    assert "Perfekt auxiliary: sein" in g
    g = grounding(v2, "Ich finde den Studenten gut, oder?")
    assert "Student — noun, m (der) [Studenten = accusative singular of Student]" in g


def test_v2_case_ambiguity_is_shown_not_resolved(v2):
    from ibeto.packs.lookup import lookup
    assert [(f.word, f.pos) for f in lookup(v2, "arm", follow=True)] == [("arm", "adj"), ("Arm", "noun")]
    assert [(f.word, f.pos) for f in lookup(v2, "arm")] == [("arm", "adj")]           # v1 unchanged


def test_v2_other_languages_and_plain_english_pick_nothing(v2):
    from ibeto.packs.lookup import grounding, pick_words
    assert pick_words(v2, "On the other hand, what is the weather today?") == []    # not about German
    assert grounding(v2, "How do I say thank you in Japanese?") == ""
    # known distractor, kept visible: an English homograph when the message IS about German
    assert pick_words(v2, "On the other hand, what is the plural of um in German?") == ["hand", "um"]


def test_v3_drops_english_homographs_unless_named(v3):
    from ibeto.packs.lookup import pick_words
    assert pick_words(v3, "On the other hand, what is the plural of um in German?") == ["um"]   # v2's distractor
    assert pick_words(v3, "what gender is hand in German?") == ["hand"]          # gender frame names it
    assert pick_words(v3, "der, die or das hand?") == ["hand"]                   # article option names it
    assert pick_words(v3, "Is the noun hand feminine in German?") == ["hand"]    # noun cue
    assert pick_words(v3, "Does the German verb hand mean anything?") == []      # verb cue, noun entry: no


def test_v1_packs_keep_v1_behaviour(v2):
    """A pack whose stored config has no 'retrieval' key behaves as before (published pack-de-v1)."""
    import sqlite3 as sq

    from ibeto.packs.lookup import pick_words
    path = v2.execute("PRAGMA database_list").fetchone()[2]
    con = sq.connect(path)
    cfg = json.loads(con.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])
    for k in ("retrieval", "max_facts", "unquoted_pos", "name_cues", "cue_words"):
        cfg.pop(k)
    con.execute("UPDATE meta SET value=? WHERE key='grounding'", (json.dumps(cfg),))
    con.commit()
    v1 = open_pack(path)
    assert pick_words(v1, "der die or das lampe?") == []
    assert pick_words(v1, 'Is this right? "Er ist schon gegangen."') == []


def test_migrate_writes_a_copy(tmp_path):
    from ibeto.packs.migrate import migrate
    src, _ = _pack(tmp_path)
    with pytest.raises(ValueError):
        migrate(src, src)
    info = migrate(src, tmp_path / "copy.sqlite")
    assert info["to_retrieval"] == 3
    assert migrate(src, tmp_path / "copy2.sqlite", 2)["to_retrieval"] == 2
    with pytest.raises(ValueError):
        migrate(src, tmp_path / "copy1.sqlite", 1)


def test_pack_without_grounding_meta_stays_v1(tmp_path):
    """Review finding: the fallback config must not switch an unconfigured pack to v2."""
    import shutil
    import sqlite3 as sq

    from ibeto.packs.lookup import config, pick_words
    p = tmp_path / "nogr.sqlite"
    shutil.copy(GOLDEN_DIR / "pack_golden.sqlite", p)
    c = sq.connect(p)
    c.execute("DELETE FROM meta WHERE key='grounding'")
    c.commit()
    c.close()
    con = open_pack(str(p))
    assert config(con)["retrieval"] == 1
    assert pick_words(con, "Ich finde den Studenten gut.") == []


def test_oracle_words_bypass_only_the_picker():
    """grounding(words=...) (Stage B oracle) = the normal path with the picker's choice replaced."""
    from ibeto.packs.lookup import grounding, open_pack, pick_words

    con = open_pack(str(GOLDEN_DIR / "pack_golden_v2.sqlite"))
    changed = 0
    prompts = _golden_v2_prompts()[:60]
    for i, p in enumerate(prompts):
        picked = pick_words(con, p)
        assert grounding(con, p, picked) == grounding(con, p)
        other = next((w for q in prompts[i + 1:] for w in pick_words(con, q) if w not in picked), None)
        if picked and other and grounding(con, p, [other]) != grounding(con, p):
            changed += 1       # the oracle's words, not the picker's, decide the facts
    assert changed >= 30, changed


def test_v3_homograph_list_and_v2_parameters_are_reproducible():
    """The stored homograph list is the derivation from pack-de-v1, and grounding_config(de, 2) is
    exactly what the Stage B v2 pack carries (so v2 results stay reproducible after v3)."""
    from ibeto.packs.build import _HOMOGRAPHS, english_homographs, grounding_config
    real = Path("~/ibeto-data/packs/de.pack.sqlite").expanduser()
    v2 = Path("~/ibeto-data/packs/de.pack.v2.sqlite").expanduser()
    if not real.exists() or not v2.exists():
        pytest.skip("real packs not downloaded")
    assert json.loads(_HOMOGRAPHS.read_text(encoding="utf-8"))["words"] == english_homographs(sqlite3.connect(real))
    stored = sqlite3.connect(v2).execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0]
    assert json.dumps(grounding_config("de", 2), ensure_ascii=False) == stored


def test_facts_style_2_contrast_and_no_notes():
    """Facts style 2 (§20a): gender written out with its contrast, two-gender nouns name both,
    and no grammar note is ever sent (note_k 0 used to return up to 3 notes)."""
    from ibeto.packs.lookup import grounding, notes_for
    f2 = open_pack(str(GOLDEN_DIR / "pack_golden_v2f2.sqlite"))
    v2 = open_pack(str(GOLDEN_DIR / "pack_golden_v2.sqlite"))
    kind = grounding(f2, "Why is the German word Kind feminine?")
    assert "Kind — noun, gender: NEUTER (das Kind); it is not masculine or feminine" in kind
    assert "Kind — noun, n (das)" in grounding(v2, "Why is the German word Kind feminine?")
    assert "gender: MASCULINE or NEUTER (der/das Keks); it is not feminine" in grounding(f2, "Is it der or das Keks?")
    prompts = _golden_f2_prompts()
    with_notes = [p for p in prompts if notes_for(v2, p)]
    assert len(with_notes) >= 50, len(with_notes)        # the v2 twin does send notes for these
    assert [p for p in prompts if notes_for(f2, p) or "Grammar note" in grounding(f2, p)] == []


def test_facts_style_needs_a_known_value():
    from ibeto.packs.build import grounding_config
    assert grounding_config("de", 2, 2, "aux3") == grounding_config("de", 2, 2) | {"checks": ["aux3"]}
    for withdrawn in ("aux", "aux1", "aux2", "aux4"):      # v0 §23a, v1 §24.5, v2 §25.7, v4 §27.3
        with pytest.raises(ValueError):
            grounding_config("de", 2, 2, withdrawn)
    with pytest.raises(ValueError):
        grounding_config("de", 2, 2, "nope")
    assert grounding_config("de", 2, None) == grounding_config("de", 2, 1) == grounding_config("de", 2)
    assert grounding_config("de", 2, 2) == grounding_config("de", 2) | {"facts": 2, "note_k": 0}
    with pytest.raises(ValueError):
        grounding_config("de", 2, 3)


def test_aux_check_flags_only_haben_with_sein_only_verbs():
    """§25 v2 verdicts, §26 v3 words: flagged and corrected; everything uncertain is left alone; packs without the
    check unchanged; a pack naming a withdrawn check (v0, v1, v2) is refused."""
    from ibeto.packs.lookup import aux_errors, check_lines, grounding, verdict_reply
    from ibeto.packs.migrate import migrate
    fa = open_pack(str(GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite"))
    f2 = open_pack(str(GOLDEN_DIR / "pack_golden_v2f2.sqlite"))
    assert aux_errors(fa, "Correct my sentence: Ich habe heute früh aufgewacht.") == [("aufwachen", "Ich bin heute früh aufgewacht")]
    assert aux_errors(fa, "Sie hatten schon gegangen.") == [("gehen", "Sie waren schon gegangen")]
    assert aux_errors(fa, "Hat er wirklich gestorben?") == [("sterben", "Ist er wirklich gestorben")]
    # v1 coverage (v0 missed all three)
    assert aux_errors(fa, "Ich habe nach der Party heimgefahren.") == [("heimfahren", "Ich bin nach der Party heimgefahren")]
    assert aux_errors(fa, "Meine Eltern haben im Sommer verreist.") == [("verreisen", "Meine Eltern sind im Sommer verreist")]
    assert aux_errors(fa, "Wie ihr wisst, habe ich in Dortmund aufgewachsen.")[0][0] == "aufwachsen"
    for ok in ("Ich habe gestern nach Berlin gefahren.",          # haben or sein: no verdict
               "Ich habe gegessen und dann nach Hause gegangen.",  # mixed participles
               "Ich habe Hunger, weil ich spät aufgewacht bin.",   # a sein form present
               "Ich habe ein Buch gekauft.", "Hast du gut geschlafen?", "I have a hat, gone with the wind.",
               # v0's false verdicts (§23a finding 2, and the §24 development corpus)
               "Er hat mich übergangen.", "Das Kind hat nicht gefolgt.", "Er hat das Rennen gelaufen.",
               "Ich habe mir die Füße wund gelaufen.", "Er hat Peter übergangen.", "Ich habe mich erschrocken.",
               "Misserfolg hat ihn verbittert.", "Er hatte in den letzten Jahren gealtert.",
               "Er sagte, er habe mit der Linken kokettiert und sei geblieben.",
               "Sie hat heute frei und verreist morgen.",            # verreist is finite here, not at clause end
               # v1's false verdicts on set S2 (§24.5): a fused article, a quantifier
               "Das Schiff hat am Morgen den Hafen angelaufen.", "Der hohe Preis hat viele Kunden abgeschreckt.",
               # v2 refuses by default: an infinitive, an unread pronoun, a second phrase (also a time phrase)
               "Ich habe ihn kommen sehen.", "Er hat nicht durchkommen können.", "Viele haben etwas erlebt.",
               "Wir haben den ganzen Tag gewandert.", "Er hat Peter und Maria begegnet.",
               "Er hat letztes Jahr gestorben.",
               "Das Kind hat etwas gewachsen.",                  # etwas is also a pronoun: not an adverb here
               "Gestern habe gegangen."):                       # no subject: exactly one phrase is required
        assert aux_errors(fa, ok) == [], ok
    # v2 reading paths: question word after a colon, capitalised dative, dative indefinite, numeral subject,
    # coordination inside a prepositional phrase, preposition + pronoun, a determiner standing alone
    assert aux_errors(fa, "Check my German: Wann hast du gestern heimgekommen?") == [("heimkommen", "Wann bist du gestern heimgekommen")]
    assert aux_errors(fa, "Mir hat der Name nicht eingefallen.") == [("einfallen", "Mir ist der Name nicht eingefallen")]
    assert aux_errors(fa, "Der Fehler hat niemandem aufgefallen.") == [("auffallen", "Der Fehler ist niemandem aufgefallen")]
    assert aux_errors(fa, "Bei dem Unfall haben zwei Menschen umgekommen.")[0][0] == "umkommen"
    assert aux_errors(fa, "Die Kosten für Strom und Gas haben stark gestiegen.")[0][0] == "steigen"
    assert aux_errors(fa, "Diese Partei hat für mich unwählbar geworden.")[0][0] == "werden"
    assert aux_errors(fa, "Das hat dir aber gründlich misslungen!")[0][0] == "misslingen"
    g = grounding(fa, "Sie hatten schon gegangen.")
    assert g.endswith("Correct sentence: Sie waren schon gegangen. Tell the learner this result and the correct "
                      "sentence. Do not add any other grammar rule or reason.")
    # v3 (Review 5 F9): geronnen is the participle of rinnen and of gerinnen; v2 named rinnen alone
    assert aux_errors(fa, "Die Milch hat über Nacht geronnen.") == [
        ("rinnen or gerinnen", "Die Milch ist über Nacht geronnen")]
    assert "Checked by iBeto" not in grounding(f2, "Sie hatten schon gegangen.")
    flagged = [p for p in _golden_aux_prompts() if "Checked by iBeto" in grounding(fa, p)]
    assert 12 <= len(flagged) <= 100, flagged      # 87 since §27 added S4's 19 and six end-mark prompts
    # set S3 code rules (§25.5) hold for v3, whose verdicts are v2's: 0/47 right items flagged, 24/30 wrong items
    # flagged and each verdict's sentence is the reference's
    s3 = {i["id"]: (i["group"], aux_errors(fa, i["prompt"]), i["ref"]) for i in S3_ITEMS}
    assert [k for k, (g, e, _) in s3.items() if g != "wrong" and e] == []
    hit = {k: (e, r) for k, (g, e, r) in s3.items() if g == "wrong" and e}
    assert len(hit) == 24 and all(re.search(rf"'{re.escape(e[0][1])}[.?!]'", r) for e, r in hit.values()), hit
    # every haben form is mapped and every sein form silences the check
    assert all(aux_errors(fa, f"{h} wir schon gegangen?") for h in HABEN_TO_SEIN)
    assert not any(aux_errors(fa, f"Ich habe gestern gegangen, {x}.") for x in SEIN_FORMS)
    # the withdrawn checks are refused, not run with v2 code
    import json as _json
    import sqlite3 as _sq
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "v0.sqlite"
        dst.write_bytes((GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite").read_bytes())
        c = _sq.connect(dst)
        cfg = _json.loads(c.execute("SELECT value FROM meta WHERE key='grounding'").fetchone()[0])
        c.close()
        for withdrawn in ("aux", "aux1", "aux2", "aux4"):
            c = _sq.connect(dst)
            c.execute("UPDATE meta SET value=? WHERE key='grounding'", (_json.dumps(cfg | {"checks": [withdrawn]}),))
            c.commit()
            c.close()
            with pytest.raises(ValueError, match="withdrawn"):
                check_lines(open_pack(str(dst)), "Sie hatten schon gegangen.")
            with pytest.raises(ValueError, match="withdrawn"):
                verdict_reply(open_pack(str(dst)), "Sie hatten schon gegangen.")
        # v5 (§27.4): the reply is code-written; v3 packs (and packs without checks) never get one
        dst4 = Path(d) / "v4.sqlite"
        migrate(GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite", dst4, 2, 2, "aux5")
        a4 = open_pack(str(dst4))
        assert verdict_reply(a4, "Is this correct? Wann hat sie nach Hause gekommen?") == (
            "Not quite: kommen takes sein in the Perfekt, not haben. Write ist instead of hat."
            "\n\n(Checked by iBeto's language pack, not by the AI model. It checks only haben or sein; "
            "the rest of the sentence was not checked.)")
        assert "Write Ist instead of Hat." in verdict_reply(a4, "Hat er wirklich gestorben?")
        assert verdict_reply(a4, "Die Milch hat über Nacht geronnen").count("rinnen or gerinnen takes sein") == 1
        assert verdict_reply(a4, "Ich habe gestern gegangen. Er hat gestorben?").count("Not quite") == 2
        assert verdict_reply(a4, "Ich habe ein Buch gekauft.") == "" == verdict_reply(fa, "Sie hatten schon gegangen.")
        assert check_lines(a4, "Sie hatten schon gegangen.") == []


def test_aux_word_lists_match_mobile_port():
    """§25: every closed class of the aux check, and the exception keys, are the same in mobile/src/pack.ts (the
    golden covers only the words its prompts contain). TS sets built from other sets are expanded."""
    import re

    from ibeto.packs import lookup as L
    ts = (Path(__file__).resolve().parents[1] / "mobile" / "src" / "pack.ts").read_text(encoding="utf-8")
    names = ["AUX_PREPOSITIONS", "AUX_CONTRACTED", "AUX_OBJECT_ONLY", "AUX_PRONOUNS", "AUX_DATIVE_PRONOUNS",
             "AUX_NP_DET", "AUX_OBLIQUE_DET", "AUX_WH", "AUX_PERSONAL", "AUX_ADVERB_POS", "AUX_NOT_ADVERB_POS",
             "SEIN_FORMS", "AUX_SENSE_EXCEPTIONS"]
    sets: dict[str, set[str]] = {}
    for name in names:
        m = re.search(rf"const {name} = new Set\(\[(.*?)\]\);", ts, re.S)
        assert m, f"{name} not found in pack.ts"
        body = m.group(1)
        sets[name] = set(re.findall(r"'([^']+)'", body))
        for ref in re.findall(r"\.\.\.(\w+)", body):
            sets[name] |= sets[ref]
        py = getattr(L, name)
        assert sets[name] == set(py), (name, sets[name] ^ set(py))
    m = re.search(r"const HABEN_TO_SEIN: Record<string, string> = \{(.*?)\};", ts, re.S)
    assert dict(re.findall(r"(\w+): '(\w+)'", m.group(1))) == L.HABEN_TO_SEIN
    assert len(names) == 13


# Course (§28): units, lesson context, quiz items and checker, lesson grounding. Python writes
# pack_golden_course.json from the aux3 fixture (which holds the whole course); jest replays it on mobile/src/pack.ts.
LESSON_PROMPTS = ["What is the accusative case?", "How do I tell the time?", "Explain word order",
                  "When do I use der, die or das?", "How do you conjugate regular verbs in the present?",
                  "What does Akkusativ mean?", "Can you explain the dative?", "Wie sagt man good morning?",
                  "How do I talk about my family?", "What are modal verbs?"]


def _quiz_answers(targets: list[str]) -> list[str]:
    t = targets[0].split(" (")[0].rstrip(".!?")
    bare = t.split(" ", 1)[1] if t.split(" ", 1)[0] in ("der", "die", "das") and " " in t else t
    return [targets[0], t, t.lower(), bare, f"das {bare}", "xyz"]


# §28.2 topic routing: questions naming a course topic (and controls that must not route: a quoted word, a German
# sentence with the adjective "perfekt", a word question, an untaught phrasing)
TOPIC_PROMPTS = LESSON_PROMPTS + [
    "How do modal verbs work?", "When do I use the dative?", "How do I make the Perfekt?", "Was ist der Akkusativ?",
    "Explain two-way prepositions", "What are reflexive verbs?", "What is the Konjunktiv II?",
    "How does German word order work?", "Das ist perfekt.", "What is the plural of \"Imperfekt\"?",
    "Does \"gehen\" take haben or sein in the Perfekt?", "Which article does the noun \"Haus\" take?",
    "Ich habe viele Fragen.", "Tell me about the nominative and the accusative case",
    # §29: the verdict follow-up's question (lookup.VERDICT_WHY); not a question or request: must not route
    "Why does the Perfekt use this auxiliary?", "Perfekt, danke!", "It is imperative that I pass my exam.",
    "How do I form the imperative?"]
TOPIC_UNITS = [None, "dib-02", "dib-07"]


def test_course_golden(tmp_path):
    import os

    from ibeto.packs.lookup import (course_pointer, grounding, lesson_context, quiz_check, quiz_items,
                                    topic_notes, unit_notes, units)
    from ibeto.packs.migrate import migrate
    con = open_pack(str(GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite"))
    us = units(con)
    assert len(us) == 10
    golden = {"units": [], "grounding": []}
    for u in us:
        items = quiz_items(con, u["id"])
        assert len(items) > 50 and all(ts for _, ts in items)
        golden["units"].append({
            "id": u["id"], "title": u["title"], "level": u["level"], "course": u["course"],
            "context": lesson_context(con, u["id"]), "notes": [r["title"] for r in unit_notes(con, u["id"])],
            "quiz": [{"gloss": g, "targets": ts, "checks": {a: quiz_check(ts, a) for a in _quiz_answers(ts)}}
                     for g, ts in items]})
        golden["grounding"] += [{"unit": u["id"], "text": p, "grounding": grounding(con, p, unit=u["id"])}
                                for p in LESSON_PROMPTS]
    assert all(not topic_notes(con, p) for p in TOPIC_PROMPTS)          # no "topics" key: no routing, as before
    # topic routing (§28.2): the same fixture with "topics": 1 (jest derives it the same way)
    migrate(GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite", tmp_path / "t1.sqlite", 2, 2, "aux5", 1)
    t1 = open_pack(str(tmp_path / "t1.sqlite"))
    golden["topics"] = [{"unit": u, "text": p, "notes": topic_notes(t1, p), "pointer": course_pointer(t1, p, u),
                         "grounding": grounding(t1, p, unit=u)} for p in TOPIC_PROMPTS for u in TOPIC_UNITS]
    assert sum(bool(g["pointer"]) for g in golden["topics"]) >= 20
    controls = TOPIC_PROMPTS[18:23] + ["Perfekt, danke!", "It is imperative that I pass my exam."]
    assert len(controls) == 7 and not any(g["notes"] for g in golden["topics"] if g["text"] in controls)
    from ibeto.packs.lookup import VERDICT_WHY
    assert VERDICT_WHY in TOPIC_PROMPTS and all("Grammar note (" in g["grounding"] and "Auxiliary (helping) verbs"
                                                in g["grounding"] for g in golden["topics"] if g["text"] == VERDICT_WHY)
    checks = [v for u in golden["units"] for q in u["quiz"] for v in q["checks"].values()]
    assert {"right", "case", "article", "wrong"} <= set(checks)      # every verdict is exercised
    assert sum(bool(g["grounding"]) for g in golden["grounding"]) >= 20
    path = GOLDEN_DIR / "pack_golden_course.json"
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        path.write_text(json.dumps(golden, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8")) == golden, \
        "course golden changed: regenerate it (IBETO_REGEN_GOLDEN=1) and update mobile/src/pack.ts"


def test_quiz_keeps_meanings_apart():
    """Review 2026-12-14 F1: bracket text that changes the meaning must not merge two quiz items, and a gloss that is
    only bracket text is not a question."""
    from ibeto.packs.lookup import quiz_check, quiz_items, quiz_key, unit_vocab, units
    con = open_pack(str(GOLDEN_DIR / "pack_golden_v2f2aux3.sqlite"))
    asked = {u["id"]: dict(quiz_items(con, u["id"])) for u in units(con)}
    d1, d2, d6 = asked["dib-01"], asked["dib-02"], asked["dib-06"]
    assert quiz_check(d1["Where do you come from?(informal)"], "Woher kommen Sie?") == "wrong"
    assert quiz_check(d1["Where do you come from? (formal)"], "Woher kommen Sie?") == "right"
    assert d2["to study (for an exam)"] == ["lernen"] and d6["to miss (the train, flight)"] == ["verpassen"]
    assert all(re.sub(r"\([^)]*\)", "", g).strip() for a in asked.values() for g in a)
    for u, items in asked.items():          # every target of a question has that question's gloss
        gloss_of = {}
        for r in unit_vocab(con, u):
            gloss_of.setdefault(r["target"], set()).add(quiz_key(r["gloss"]))
        assert all(quiz_key(g) in gloss_of[t] for g, ts in items.items() for t in ts)
