"""Language pack builder + lookup, on a tiny kaikki-shaped fixture."""

import json
from pathlib import Path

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
    words = set()
    for p in prompts:
        for w in re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*", p) + re.findall(r'"([^"]+)"', p):
            words |= {w, w.lower(), w[:1].upper() + w[1:]}
    if out.exists():
        out.unlink()
    con = create(out, "de")
    con.execute("ATTACH ? AS r", (str(real),))
    con.execute("DELETE FROM meta")
    for t in ["meta", "source", "unit", "unit_note", "note", "false_friend"]:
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


def test_golden_for_mobile_port():
    import os

    from ibeto.packs.lookup import grounding
    gj, gp = GOLDEN_DIR / "pack_golden.json", GOLDEN_DIR / "pack_golden.sqlite"
    prompts = _golden_prompts()
    if os.environ.get("IBETO_PACK"):
        real = Path(os.environ["IBETO_PACK"]).expanduser()
        GOLDEN_PROMPTS_FILE.write_text(json.dumps(_generate_prompts(real), ensure_ascii=False,
                                                  indent=1) + "\n", encoding="utf-8")
        prompts = _golden_prompts()
        _extract(real, gp, prompts)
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
