"""Language pack builder + lookup, on a tiny kaikki-shaped fixture."""

import json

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
    assert pick_words('What does the German word "Gift" mean?') == ["Gift"]
    g = grounding(con, 'What does the German word "Gift" mean?')
    assert "poison" in g and "something given" not in g
    assert "neuter" in grounding(con, "Ist Mädchen feminin?")
    assert grounding(con, "Why do nouns start with capitals?") == ""
