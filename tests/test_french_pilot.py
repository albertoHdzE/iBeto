import pytest

from ibeto.packs.francais_interactif import _expand, accepted_forms, clean


@pytest.mark.parametrize("answer, forms", [
    ("vais", ["vais"]),
    ("bonnes/bien", ["bonnes", "bien"]),
    ("Oui, j'y vais souvent. / Non, je n'y vais pas souvent.",
     ["Oui, j'y vais souvent.", "Non, je n'y vais pas souvent."]),
    # the publisher's in-sentence choices become full sentences
    ("La retraite est meilleure/aussi bonne/moins bonne que le boulot.",
     ["La retraite est meilleure que le boulot.", "La retraite est aussi bonne que le boulot.",
      "La retraite est moins bonne que le boulot."]),
    ("allé(e)s", ["allé(e)s", "allées", "allés"]),
])
def test_testez_vous_keys_expand_to_explicit_accepted_forms(answer, forms):
    assert _expand(answer) == forms


def test_vocabulary_rows_accept_alternants_and_skip_cues():
    assert accepted_forms("Il fait du soleil. / Il y a du soleil.") == ["Il fait du soleil.", "Il y a du soleil."]
    assert accepted_forms("l'Alsace (f)") == ["l'Alsace"]
    assert accepted_forms("visiter... (un lieu, pas une personne)") is None


def test_inline_tags_do_not_split_words():
    assert clean("Je visite la cathé<span class='phb'>DRALE</span>.<br>Fin") == "Je visite la cathéDRALE. Fin"


def test_shipped_french_pack_is_the_recipe():
    """The pack the app bundles (mobile/assets/packs) is the one its recipe names: the app installs it only if
    its SHA-256 matches."""
    import sqlite3

    from ibeto.packs.bundled import SHIPPED, recipe, sha256

    fr = recipe()["fr"]
    shipped = SHIPPED / fr["file"]
    assert (shipped.stat().st_size, sha256(shipped)) == (fr["bytes"], fr["sha256"])
    con = sqlite3.connect(f"file:{shipped}?mode=ro", uri=True)
    try:
        assert con.execute("SELECT count(*) FROM unit").fetchone() == (fr["units"],)
        assert con.execute("SELECT count(*) FROM unit_vocab").fetchone() == (fr["words"],)
    finally:
        con.close()
