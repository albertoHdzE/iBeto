"""Let's Learn English (ibeto/packs/lets_learn_english.py): helpers, curated data, the shipped pack, and a
byte-identical rebuild from the pinned inputs (skipped when they are absent)."""

import json
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs.lets_learn_english import (
    CURATED,
    LESSON_PAGES,
    conversation,
    curated,
    gap,
    key_words,
    sentences,
)
from ibeto.packs.lesson_path import quote_on, squashed

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "mobile/assets/packs/en.pack.sqlite"
RAW = Path.home() / "ibeto-data/raw/lle"


def test_sentences_keep_an_ellipsis_inside_the_sentence():
    assert sentences("Well, Anna ... Welcome to ... 1400 Irving Street! My new apartment!") == [
        "Well, Anna ... Welcome to ... 1400 Irving Street!", "My new apartment!"]
    assert sentences("Hi. Are you Anna? Yes!") == ["Hi.", "Are you Anna?", "Yes!"]
    assert sentences("Right. Thanks ... Ms. Weaver") == ["Right.", "Thanks ... Ms. Weaver"]  # a title is not an end


def test_gap_blanks_whole_words_only_and_keeps_the_written_case():
    assert gap("Welcome to 1400 Irving Street!", "street") == ("Welcome to 1400 Irving ____!", "Street")
    assert gap("Who’s your friend?", "you") is None  # not inside who's / your
    assert gap("I am here.", "am") == ("I ____ here.", "am")
    assert gap("I’m Anna.", "I") is None  # the contraction is one word


def test_key_words_run_on_over_lines_and_stop_at_the_next_section():
    page = ("Let’s Learn English Lesson 2 19\nKey Words\nknow – v. to have met and talked to (someone)\n"
            "remember – v. to have or keep an image\nor idea in your mind\nConversation\nAnna: Hi!")
    assert key_words(page) == [("know", "v", "to have met and talked to (someone)"),
                               ("remember", "v", "to have or keep an image or idea in your mind")]
    with pytest.raises(ValueError):
        key_words("Conversation\nAnna: Hi!")


def test_key_words_take_the_plans_irregular_entries():
    # lessons 6, 8, 9, 10: no stop after the part of speech, a phrasal verb, a capitalized word, a word broken with
    # a hyphen, and an image heading after the list
    page = ("Key Words\nlounge – n. a room with comfortable furniture for relaxing\nmailroom – n a room in which mail\n"
            "is sorted\nwork out – phrasal verb. to perform athletic exercises\nMetro - n. an underground railway\n"
            "temperature - n. a mea-\nsurement in degrees\nyesterday - n. the day before today\nTimes of Day")
    assert key_words(page) == [("lounge", "n", "a room with comfortable furniture for relaxing"),
                               ("mailroom", "n", "a room in which mail is sorted"),
                               ("work out", "phrasal verb", "to perform athletic exercises"),
                               ("Metro", "n", "an underground railway"),
                               ("temperature", "n", "a measurement in degrees"),
                               ("yesterday", "n", "the day before today")]


def test_quote_on_a_pdf_page_ignores_line_end_hyphens_only_when_needed():
    page = squashed("In this case, “oh” means that Anna is sur-\nprised by something. Co-Workers: Surprise!")
    assert quote_on("In this case, \"oh\" means that Anna is surprised by something.", page)
    assert quote_on("Co-Workers: Surprise!", page)
    assert not quote_on("Anna is not surprised", page)


def test_conversation_splits_on_the_lesson_speakers_and_drops_stage_directions():
    page = ("<p>Pop-out player</p><p>Anna: Hello. Is this Marsha?</p><p>Marsha: Goodbye, Anna. (Later)</p>"
            "<p>(In the garage) Anna: Bye ! Phew!* Until next time ... (to camera person) Okay .</p><h2>Listening Quiz</h2>")
    assert conversation(page, ["Anna", "Marsha"], "Listening Quiz") == [
        ("Anna", "Hello. Is this Marsha?"), ("Marsha", "Goodbye, Anna."),
        ("Anna", "Bye! Phew! Until next time ... Okay.")]
    with pytest.raises(ValueError):
        conversation(page.replace("Anna: Hello", "Pete: Hello"), ["Anna", "Marsha"], "Listening Quiz")


def test_curated_lessons_are_the_pinned_ones_and_name_their_pages():
    lessons = curated()
    assert [x["n"] for x in lessons] == sorted(LESSON_PAGES)
    for x in lessons:
        first, last = x["plan"]
        assert first <= x["key_words_page"] <= last
        assert x["role"] in x["speakers"]
        assert all(len(d) == 2 and d[0] != d[1] for d in x["plan_differs"])
    assert json.loads(CURATED.read_text(encoding="utf-8"))["about"]


def test_shipped_pack_meta_and_sources():
    con = sqlite3.connect(f"file:{PACK}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        assert (meta["lang"], meta["format"], meta["preview"], meta["license"]) == ("en", "2", "1", "CC BY-SA 4.0")
        assert [r[0] for r in con.execute("SELECT id FROM source")] == ["lle"]
        assert "learningenglish.voanews.com" in con.execute("SELECT license FROM source").fetchone()[0]
        assert {r[0] for r in con.execute("SELECT source FROM activity")} == {"lle"}
        assert con.execute("SELECT count(*) FROM audio").fetchone() == (len(LESSON_PAGES),)  # one per lesson
    finally:
        con.close()


def test_rebuild_is_byte_identical_and_every_quote_is_on_its_page(tmp_path):
    if not RAW.exists():
        pytest.skip("Let's Learn English inputs not present")
    from ibeto.packs.build import build_english
    from ibeto.packs.inputs import sha256
    spec = json.loads((ROOT / "mobile/assets/packs.json").read_text(encoding="utf-8"))["en"]
    counts = build_english(RAW, tmp_path / "en.pack.sqlite", tmp_path / "audio", spec["built"])  # raises on a quote
    assert counts["items"] == spec["items"]
    assert sha256(tmp_path / "en.pack.sqlite") == sha256(PACK)
