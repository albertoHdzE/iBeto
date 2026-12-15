"""The JPN101 Japanese starter: the worksheets' romaji spelling (the check every curated pair passes), the textbook's
two long-sound spellings, and the shipped pack against its curated file."""

import json
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs.jpn101 import CURATED, kana_romaji, romaji_forms

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "mobile/assets/packs/ja.pack.sqlite"


@pytest.mark.parametrize("kana, romaji", [
    ("あおい", "aoi"), ("きって", "kitte"), ("そっと", "sotto"), ("ちかい", "chikai"), ("あつい", "atsui"),
    ("おちゃ", "ocha"), ("じしょ", "jisho"), ("しゅみ", "shumi"), ("きょう", "kyoo"), ("とうきょう", "tookyoo"),
    ("とおい", "tooi"), ("せんせい", "sensee"), ("えいが", "eega"), ("ほんとう", "hontoo"), ("いいえ", "iie"),
])
def test_kana_romaji_follows_the_worksheets_chart(kana, romaji):
    assert kana_romaji(kana) == romaji


def test_long_sounds_doubled_or_macron():
    assert romaji_forms("tookyoo") == ["tookyoo", "tōkyō"]
    assert romaji_forms("sensee") == ["sensee", "sensē"]
    assert romaji_forms("toshokan") == ["toshokan"]


def test_curated_pairs_are_consistent():
    cur = json.loads(CURATED.read_text(encoding="utf-8"))
    pairs = [p for ws in cur["words"] for p in ws["pairs"]]
    assert len(pairs) == 41
    assert all(kana_romaji(k) == r for k, r, _ in pairs)


def test_shipped_pack_matches_the_curated_file():
    con = sqlite3.connect(f"file:{PACK}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        assert (meta["lang"], meta["format"], meta["preview"]) == ("ja", "2", "1")
        assert con.execute("SELECT count(*) FROM unit_vocab").fetchone() == (41,)
        kinds = [k for (k,) in con.execute("SELECT kind FROM step ORDER BY ord")]
        assert kinds[0] == "reading" and kinds[-1] == "quiz"
        assert {r[0] for r in con.execute("SELECT source FROM activity")} == {"jpn101"}
    finally:
        con.close()


def test_every_quote_is_on_its_pdf_page(tmp_path):
    raw = Path.home() / "ibeto-data/raw/jpn101"
    if not raw.exists():
        pytest.skip("JPN101 PDFs not present")
    from ibeto.packs.build import build_japanese
    counts = build_japanese(raw, tmp_path / "ja.pack.sqlite", "2026-12-15")  # raises on any quote not found
    assert counts["items"] == 99
    from ibeto.packs.bundled import sha256
    assert sha256(tmp_path / "ja.pack.sqlite") == sha256(PACK)  # byte-identical to the shipped pack
