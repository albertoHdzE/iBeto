import pytest

from ibeto.packs.build import create
from ibeto.packs.francais_interactif import TOPICS, add_french_pilot


def test_french_import_requires_source_license_and_preserves_course_text(tmp_path):
    tables = "".join(
        f"<table><tr><th>{topic}</th><th>topic</th></tr>"
        "<tr><td>À bientôt.</td><td>See you soon.</td></tr>"
        "<tr><td>sample ...</td><td>incomplete cue</td></tr></table>" for topic in TOPICS
    )
    page = tmp_path / "voc.html"
    db = create(tmp_path / "fr.sqlite", "fr")
    try:
        page.write_text(tables)
        with pytest.raises(ValueError, match="CC BY 3.0"):
            add_french_pilot(db, page)
        assert not db.execute("SELECT * FROM source").fetchall()
        page.write_text(tables + '<a rel="license" href="https://creativecommons.org/licenses/by/3.0/"></a>')
        assert add_french_pilot(db, page) == 3
        assert db.execute("SELECT DISTINCT target, gloss FROM unit_vocab").fetchall() == [
            ("À bientôt.", "See you soon.")
        ]
        assert db.execute("SELECT license FROM source").fetchone() == ("CC BY 3.0",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        db.close()


def test_french_rebuild_with_fixed_date_is_byte_identical(tmp_path):
    from ibeto.packs.build import build_french

    tables = "".join(
        f"<table><tr><th>{topic}</th><th>topic</th></tr><tr><td>Bonjour.</td><td>Hello.</td></tr></table>"
        for topic in TOPICS
    ) + '<a rel="license" href="https://creativecommons.org/licenses/by/3.0/"></a>'
    page = tmp_path / "voc.html"
    page.write_text(tables)
    a, b = tmp_path / "a" / "fr.sqlite", tmp_path / "b" / "fr.sqlite"
    assert build_french(page, a, "2026-12-14") == build_french(page, b, "2026-12-14") == 3
    assert a.read_bytes() == b.read_bytes()
    assert sorted(p.name for p in a.parent.iterdir()) == ["fr.sqlite"]  # no scratch file left behind


def test_shipped_french_pack_is_the_recipe():
    """The pack the app bundles (mobile/assets/packs) is the one its recipe names: the app installs it only if
    its SHA-256 matches, and `python -m ibeto.packs.bundled` reproduces it from the registered source."""
    import sqlite3

    from ibeto.packs.bundled import SHIPPED, recipe, sha256

    fr = recipe()["fr"]
    shipped = SHIPPED / fr["file"]
    assert (shipped.stat().st_size, sha256(shipped)) == (fr["bytes"], fr["sha256"])
    con = sqlite3.connect(f"file:{shipped}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        assert (meta["lang"], meta["built"], meta["source_sha256"]) == ("fr", fr["built"], fr["source"]["sha256"])
        assert con.execute("SELECT count(*) FROM unit").fetchone() == (fr["units"],)
        assert con.execute("SELECT count(*) FROM unit_vocab").fetchone() == (fr["words"],)
        assert con.execute("SELECT title, license, url FROM source").fetchall() == [
            ("Français interactif", "CC BY 3.0", fr["source"]["url"])
        ]
    finally:
        con.close()
