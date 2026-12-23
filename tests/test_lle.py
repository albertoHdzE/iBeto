"""Let's Learn English (ibeto/packs/lets_learn_english.py): helpers, curated data, the shipped pack, and a
byte-identical rebuild from the pinned inputs (skipped when they are absent)."""

import json
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs.lets_learn_english import (
    CURATED,
    LESSON_PAGES,
    LEVEL2,
    Course,
    conversation,
    conversation_mp3,
    conversation_video,
    curated,
    fix_key_word_typos,
    fix_speakers,
    fix_typos,
    grammar_skip,
    gap,
    key_words,
    listed_key_words,
    sentences,
    word_forms,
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
    assert sentences("In Washington, D.C. seeing a politician is usual. Seeing the Queen is not!") == [
        "In Washington, D.C. seeing a politician is usual.", "Seeing the Queen is not!"]  # nor an abbreviation
    assert sentences("I want to see the U.S. Capitol. Me too!") == ["I want to see the U.S. Capitol.", "Me too!"]


def test_page_typos_are_corrected_and_must_be_used():
    turns = [("Marsha", "That-That';s very different."), ("Anna", "Hi!")]
    assert fix_typos(turns, [["That';s", "That’s"]], 12) == [("Marsha", "That-That’s very different."), ("Anna", "Hi!")]
    with pytest.raises(ValueError, match="page_typos not on the page"):
        fix_typos(turns, [["memorial s", "memorials"]], 16)
    assert fix_typos([("Marsh and Anna", "Ice cream!!")], [["Marsh and", "Marsha and"]], 11) == [
        ("Marsha and Anna", "Ice cream!!")]


def test_gap_blanks_whole_words_only_and_keeps_the_written_case():
    assert gap("Welcome to 1400 Irving Street!", "street") == ("Welcome to 1400 Irving ____!", "Street")
    assert gap("Who’s your friend?", "you") is None  # not inside who's / your
    assert gap("I am here.", "am") == ("I ____ here.", "am")
    assert gap("I’m Anna.", "I") is None  # the contraction is one word
    assert gap("Of course. Good-bye.", "good") is None  # nor half of a hyphenated word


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



def test_key_words_take_entries_without_a_part_of_speech_and_odd_words():
    # lessons 12, 15, 17: no part of speech, no space after the dash, a hyphen or a long form in the word,
    # "trademark" and "modal verb", a definition running on over a capitalized line
    page = ("Key Words\nalways - adv. at all times\nboard games - a game (such as chess) that is played by moving\n"
            "pieces on a special board\nphoto (photograph) - n. a picture made by a camera\nsheep -n. an animal\n"
            "people-watch - v. to spend time idly observing people\nhave a seat - a polite invitation to sit down.\n"
            "Scrabble - trademark. a board game\nU.S. Capitol – n. the building\nStar Wars - n. a film series about Anakin\nSkywalker\nweek - n. seven days - in the U.S., a week starts on\nSunday and ends on Saturday, while in the U.K.\n"
            "it starts on Monday\nwill - modal verb. used to say that something is expected\n"
            "Days of the Week:\nIn the U.S., the week starts on Sunday")
    assert key_words(page) == [("always", "adv", "at all times"),
                               ("board games", "", "a game (such as chess) that is played by moving pieces on a special board"),
                               ("photo (photograph)", "n", "a picture made by a camera"), ("sheep", "n", "an animal"),
                               ("people-watch", "v", "to spend time idly observing people"),
                               ("have a seat", "", "a polite invitation to sit down."),
                               ("Scrabble", "trademark", "a board game"),
                               ("U.S. Capitol", "n", "the building"),
                               ("Star Wars", "n", "a film series about Anakin Skywalker"),
                               ("week", "n", "seven days - in the U.S., a week starts on Sunday and ends on Saturday, "
                                         "while in the U.K. it starts on Monday"),
                               ("will", "modal verb", "used to say that something is expected")]


def test_key_words_take_the_dash_and_stop_variants_and_end_at_a_second_list():
    # lessons 19, 20, 22, 23, 24: "v..", "n. -", "expression", "beef- n.", "shrimp -- n.", "right now = ...", and a
    # second list ("Past tense verbs\nstart - started") that is not key words
    page = ("Key Words\nmean - v.. to cause\ncode - n. - a set of instructions\ngood luck - expression. used to say\n"
            "right - adv. in a direct course\nright now = immediately\nbeef- n. meat from a cow\n"
            "shrimp -- n. small shellfish\ntraditional - adj. following the tradition\nPast tense verbs\n"
            "start - started\nwant - wanted")
    assert key_words(page) == [("mean", "v", "to cause"), ("code", "n", "a set of instructions"),
                               ("good luck", "expression", "used to say"), ("right", "adv", "in a direct course"),
                               ("right now", "", "immediately"), ("beef", "n", "meat from a cow"),
                               ("shrimp", "n", "small shellfish"), ("traditional", "adj", "following the tradition")]


def test_key_words_take_forms_stops_senses_phrases_and_subheadings():
    # lessons 25-31: "build / built", "catch/caught", "be careful!", "Watch out!", "Guess what?", "(air)plane",
    # "proper noun", "um–hum / uh-huh - interjection —", a second sense ("- n."), a phrase with the word above, a
    # title-case sub-heading before more entries, and a definition's capitalized last line ending in a stop
    page = ("Key Words\nbuild / built - v. to make\nbe careful! - an instruction to take care\ncatch/caught - v. to "
            "capture\nmemory - n. the power of remembering\nin memory of or in someone’s memory - made to honor\n"
            "Watch out! - phrasal verb. to be aware\nGuess what? - expression. a phrase\n(air)plane - n. a vehicle\n"
            "Potomac River - proper noun. a river\nbrake - v. to use the brake\n- n. a device for slowing\n"
            "um–hum / uh-huh - interjection — used to express agreement\nFord’s Theatre - n. the site of the shooting of"
            "\nPresident Abraham Lincoln on April 14, 1865.\nplanet - n. a large object\nPast Tense Verbs\n"
            "cut / cut - v. to use a sharp tool\nAmerican Presidents and Symbols (Part Two)\nAbraham Lincoln\n"
            "America’s 16th President")
    assert key_words(page) == [
        ("build / built", "v", "to make"), ("be careful!", "", "an instruction to take care"),
        ("catch/caught", "v", "to capture"), ("memory", "n", "the power of remembering"),
        ("in memory of or in someone’s memory", "", "made to honor"), ("Watch out!", "phrasal verb", "to be aware"),
        ("Guess what?", "expression", "a phrase"), ("(air)plane", "n", "a vehicle"),
        ("Potomac River", "proper noun", "a river"), ("brake", "v", "to use the brake"),
        ("brake", "n", "a device for slowing"), ("um–hum / uh-huh", "interjection", "used to express agreement"),
        ("Ford’s Theatre", "n", "the site of the shooting of President Abraham Lincoln on April 14, 1865."),
        ("planet", "n", "a large object"), ("cut / cut", "v", "to use a sharp tool")]


def test_key_words_continue_on_the_next_page_without_its_header():
    first = "Let’s Learn English Lesson 25 279\nKey Words\nsymbol - n. an object that\nrepresents an idea"
    second = "Let’s Learn English Lesson 25 280\nUncle Sam - n. A common symbol\nAmerica’s Presidents\nThomas Jefferson"
    assert key_words(first) == [("symbol", "n", "an object that represents an idea")]
    assert key_words(first, second) == [("symbol", "n", "an object that represents an idea"),
                                        ("Uncle Sam", "n", "A common symbol")]
    with pytest.raises(ValueError, match="not a plan page header"):
        key_words(first, "Uncle Sam - n. A common symbol")


def test_key_words_take_footnotes_short_parts_of_speech_and_printed_superlatives():
    page = ("Key Words\nmound – n. the raised area\nout* – adv. baseball. no longer batting\n"
            "* This word is not in the conversation but may be used\nmight - modal. used to say that something is "
            "possible\ninside - p. in or into the inner part of\nlucky - adj. having good luck luckiest - superlative "
            "adj.\nmessy - adj. not clean or tidy messiest superlative adj.\nsilly - adj. silliest - superlative adj. "
            "playful and funny")
    assert key_words(page) == [("mound", "n", "the raised area"), ("out", "adv", "baseball. no longer batting")]
    assert key_words(page.replace("* This word", "This word"))[1:] == [
        ("out", "adv", "baseball. no longer batting This word is not in the conversation but may be used"),
        ("might", "modal", "used to say that something is possible"),
        ("inside", "p", "in or into the inner part of"), ("lucky / luckiest", "adj", "having good luck"),
        ("messy / messiest", "adj", "not clean or tidy"), ("silly / silliest", "adj", "playful and funny")]


def test_key_words_take_inflected_forms_in_parentheses_and_phrase_kinds():
    page = ("Key Words\ncrime - n. an illegal act\nfall (past tense: fell) - v. to come or go down suddenly\n"
            "lie - v. (gerund: lying) to be in a flat position\nminding my own business - idiom. doing what you "
            "normally do\nfreeze - v. to become a hard substance because of cold (past participle: frozen)\n"
            "right-side up - noun phrase. with the top facing up")
    assert key_words(page) == [
        ("crime", "n", "an illegal act"), ("fall / fell", "v", "to come or go down suddenly"),
        ("lie / lying", "v", "to be in a flat position"),
        ("minding my own business", "idiom", "doing what you normally do"),
        ("freeze / frozen", "v", "to become a hard substance because of cold"),
        ("right-side up", "noun phrase", "with the top facing up")]


def test_key_words_take_phrases_abbreviations_and_drop_zero_width_spaces():
    page = ("Key Words\nH.Q. - abbrev. headquarters - n. a place from which something is directed\n"
            "pay attention - phrase to listen to something carefully\ntake chances - phrase. to do things\n"
            "zoo - n. a place where animals are kept\u200b\naction movie - n. a movie with events \u200b")
    assert key_words(page) == [
        ("H.Q.", "abbrev", "headquarters - n. a place from which something is directed"),
        ("pay attention", "phrase", "to listen to something carefully"), ("take chances", "phrase", "to do things"),
        ("zoo", "n", "a place where animals are kept"), ("action movie", "n", "a movie with events")]


def test_grammar_skip_names_sentences_of_the_conversation():
    sents = [("Anna", "I would!"), ("Ashley", "I would have gone.")]
    assert grammar_skip({"n": 9, "grammar": {"blanks": ["would"]}}, sents) == set()
    assert grammar_skip({"n": 9, "grammar": {"blanks": ["would"], "skip": ["I would!"]}}, sents) == {"I would!"}
    with pytest.raises(ValueError):
        grammar_skip({"n": 9, "grammar": {"blanks": ["would"], "skip": ["I wish!"]}}, sents)


def test_speaker_typos_replace_whole_labels_and_must_be_used():
    turns = [("C", "Anna, I'm calling for help."), ("Guy", "News Channel XYZ.")]
    assert fix_speakers(turns, [["C", "Ms. Weaver"]], 42) == [
        ("Ms. Weaver", "Anna, I'm calling for help."), ("Guy", "News Channel XYZ.")]  # not the C in "Channel"
    with pytest.raises(ValueError, match="lesson 42: speaker_typos not a speaker on the page"):
        fix_speakers(turns, [["A VO", "Anna"]], 42)


def test_key_word_typos_are_corrected_and_must_be_used():
    words = [("fix", "v", "to make (something) work againorto repair (something)")]
    assert fix_key_word_typos(words, [["againorto", "again or to"]], 32) == [
        ("fix", "v", "to make (something) work again or to repair (something)")]
    with pytest.raises(ValueError, match="lesson 32: key_words_typos not in a definition"):
        fix_key_word_typos(words, [["asfacts", "as facts"]], 32)


def test_word_forms_are_the_answers_a_key_word_accepts():
    assert word_forms("flag") == ["flag"]
    assert word_forms("build / built") == ["build / built", "build", "built"]
    assert word_forms("cut / cut") == ["cut / cut", "cut"]
    assert word_forms("bicycle/bike") == ["bicycle/bike", "bicycle", "bike"]
    assert word_forms("photo (photograph)") == ["photo (photograph)", "photo", "photograph"]
    assert word_forms("cheer(s)") == ["cheer(s)", "cheer", "cheers"]
    assert word_forms("(air)plane") == ["(air)plane", "airplane", "plane"]
    assert word_forms("Watch out!") == ["Watch out!", "Watch out"]
    assert word_forms("in memory of or in someone’s memory") == [
        "in memory of or in someone’s memory", "in memory of", "in someone’s memory"]
    assert word_forms("lot(s) or a lot (informal)") == ["lot(s) or a lot (informal)"]  # lesson 20: as printed
    assert word_forms("catch up (with)") == ["catch up (with)", "catch up", "catch up with"]
    assert word_forms("lucky / luckiest") == ["lucky / luckiest", "lucky", "luckiest"]


def test_quote_on_a_pdf_page_ignores_line_end_hyphens_only_when_needed():
    page = squashed("In this case, “oh” means that Anna is sur-\nprised by something. Co-Workers: Surprise!")
    assert quote_on("In this case, \"oh\" means that Anna is surprised by something.", page)
    assert quote_on("Co-Workers: Surprise!", page)
    assert not quote_on("Anna is not surprised", page)
    assert quote_on("Grammar: reflexive pronouns", squashed("Grammar: reﬂexive pronouns"))  # the PDF's ligature


def test_conversation_splits_on_the_lesson_speakers_and_drops_stage_directions():
    page = ("<p>Pop-out player</p><p>Anna: Hello. Is this Marsha?</p><p>Marsha: Goodbye, Anna. (Later)</p>"
            "<p>(In the garage) Anna: Bye ! Phew!* Until next time ... (to camera person) Okay .</p><h2>Listening Quiz</h2>")
    assert conversation(page, ["Anna", "Marsha"], "Listening Quiz") == [
        ("Anna", "Hello. Is this Marsha?"), ("Marsha", "Goodbye, Anna."),
        ("Anna", "Bye! Phew! Until next time ... Okay.")]
    assert conversation(page.replace("Goodbye, Anna. (Later)</p><p>(In the garage)", "(laughs)</p><p>"), ["Anna", "Marsha"], "Listening Quiz")[1] == (
        "Marsha", "(laughs)")  # a turn that is only a direction keeps it (lesson 29)
    with pytest.raises(ValueError):
        conversation(page.replace("Anna: Hello", "Pete: Hello"), ["Anna", "Marsha"], "Listening Quiz")
    assert conversation(page.replace("Marsha:", "Marsha*:"), ["Anna", "Marsha"], "Listening Quiz")[1] == (
        "Marsha", "Goodbye, Anna.")  # a footnote mark on the label (lesson 44's "Healthy*:")
    assert conversation(page.replace("Okay .", "Okay. Marsha (on the radio): “Lesson 11.”"), ["Anna", "Marsha"],
                        "Listening Quiz")[2:] == [("Anna", "Bye! Phew! Until next time ... Okay."), ("Marsha", "“Lesson 11.”")]
    # a stage direction on the label (lesson 47's "Dan (in the online video course):")


def test_conversation_starts_at_a_video_pages_transcript_heading():
    page = ("<p>Direct link 240p | 13.2MB</p><p>Lesson 8 Conversation</p><p>Anna: Thanks.</p><p>Kelly: Sure.</p>"
            "<h2>Listening Quiz</h2>")
    with pytest.raises(ValueError):  # no audio player on the page
        conversation(page, ["Anna", "Kelly"], "Listening Quiz")
    assert conversation(page, ["Anna", "Kelly"], "Listening Quiz", start="Lesson 8 Conversation") == [
        ("Anna", "Thanks."), ("Kelly", "Sure.")]


def test_the_recording_is_the_pages_mp3_or_for_a_video_page_its_240p_video():
    mp3 = "https://voa-audio.voanews.eu/vle/2017/10/25/x"
    assert conversation_mp3(f'<a href="{mp3}_hq.mp3"></a><a href="{mp3}.mp3"></a>') == f"{mp3}.mp3"
    with pytest.raises(ValueError):
        conversation_mp3('<a href="https://voa-video-ns.akamaized.net/p/v_240p.mp4"></a>')
    video = "https://voa-video-ns.akamaized.net/pangeavideo/2021/02/6/6a/v"
    page = "".join(f'<a href="{video}_{q}.mp4"></a>' for q in ("1080p", "240p", "480p", "240p"))
    assert conversation_video(page) == f"{video}_240p.mp4"
    with pytest.raises(ValueError):
        conversation_video(page.replace("_240p", "_360p"))
    assert LEVEL2.audio_rel(8) == "level2/aud/l08.mp4" and LEVEL2.audio_rel(9) == "level2/aud/l09.mp3"


def test_page_only_sentences_must_be_on_the_page_and_not_in_the_plan(tmp_path):
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages/l01.html").write_text(
        "<p>Pop-out player</p><p>Anna: Hi there. I am nervous.</p><p>Caty: Ready?</p><h2>Quiz</h2>", encoding="utf-8")
    plan = {"Hi there.", "Ready?"}

    def found(lesson, quote):
        if quote not in plan:
            raise ValueError(f"not on plan pages: {quote}")
        return 1
    course = Course.__new__(Course)
    course.raw, course.found = tmp_path, found
    lesson = {"n": 1, "speakers": ["Anna", "Caty"], "conversation_end": "Quiz", "plan_differs": [],
              "page_only": ["Anna: I am nervous."]}
    assert course.checked_turns(lesson) == [("Anna", "Hi there. I am nervous."), ("Caty", "Ready?")]
    with pytest.raises(ValueError, match="not on plan pages: I am nervous"):
        course.checked_turns({**lesson, "page_only": []})
    with pytest.raises(ValueError, match="page_only not on the page"):
        course.checked_turns({**lesson, "page_only": ["Anna: I am nervous.", "Caty: Gone."]})
    plan.add("I am nervous.")
    with pytest.raises(ValueError, match="page_only is in the plan"):
        course.checked_turns(lesson)


def test_listed_key_words_are_exactly_the_pages_text_in_order():
    pages = ["Let’s Learn English Level 2 Lesson 6 63\nKey Words\ncrossword\npuzzle\nn. a puzzle in which\nwords are written\n"
             "tip n an extra amount\nv\nto give an extra amount\nPrepositions\naboard prep on or into (a train, ship, etc",
             "Let’s Learn English Level 2 Lesson 6 64\nacross prep from one side to the other side of (something)"]
    entries = [["crossword puzzle", "n.", "a puzzle in which words are written"], ["tip", "n", "an extra amount"],
               ["", "v", "to give an extra amount"], ["aboard", "prep", "on or into (a train, ship, etc"],
               ["across", "prep", "from one side to the other side of (something)"]]
    other = ["Key Words", "Prepositions"]
    assert listed_key_words(pages, entries, other) == [
        ("crossword puzzle", "n", "a puzzle in which words are written"), ("tip", "n", "an extra amount"),
        ("tip", "v", "to give an extra amount"), ("aboard", "prep", "on or into (a train, ship, etc"),
        ("across", "prep", "from one side to the other side of (something)")]
    with pytest.raises(ValueError, match="differ from the page"):  # an entry left out
        listed_key_words(pages, entries[:-1], other)
    with pytest.raises(ValueError, match="not a key word entry"):  # a word run into its part of speech
        listed_key_words(pages, [["crossword", "puzzle n.", "a puzzle in which words are written"]] + entries[1:], other)
    with pytest.raises(ValueError, match="key_words_other not on"):
        listed_key_words(pages, entries, other + ["Expressions"])
    with pytest.raises(ValueError, match="not a plan page header"):
        listed_key_words(["Key Words\n" + pages[0]], entries, other)


def test_transcript_fixes_apply_before_the_split_and_must_be_used():
    page = '<p>Pop-out player</p><p>Bot: I did. Anna said, Anna: "Late. Look!</p><p>Anna: Hi.</p><h2>Quiz</h2>'
    fix = [['Anna said, Anna: "Late.', 'Anna said, "Late."']]
    assert conversation(page, ["Anna", "Bot"], "Quiz", fix) == [("Bot", 'I did. Anna said, "Late." Look!'),
                                                                ("Anna", "Hi.")]
    with pytest.raises(ValueError, match="transcript_fixes not in the transcript"):
        conversation(page, ["Anna", "Bot"], "Quiz", fix + [["Gone:", "x"]])


def test_curated_lessons_are_the_pinned_ones_and_name_their_pages():
    lessons = curated()
    assert [x["n"] for x in lessons] == sorted(LESSON_PAGES)
    for x in lessons:
        first, last = x["plan"]
        assert first <= x["key_words_page"] <= last
        assert x["role"] in x["speakers"]
        assert all(len(d) == 2 and d[0] != d[1] for d in x["plan_differs"] + x.get("page_typos", []))
    assert json.loads(CURATED.read_text(encoding="utf-8"))["about"]
    level2 = curated(LEVEL2)
    assert [x["n"] for x in level2] == sorted(LEVEL2.pages)[:len(level2)]
    for x in level2:
        first, last = x["plan"]
        assert first <= x["key_words_page"] == x["key_words_pages"][0] <= x["key_words_pages"][-1] <= last
        assert x["role"] in x["speakers"] and x["level_of_course"] == 2


def test_shipped_pack_meta_and_sources():
    con = sqlite3.connect(f"file:{PACK}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        assert (meta["lang"], meta["format"], meta["preview"], meta["license"]) == ("en", "2", "1", "CC BY-SA 4.0")
        assert [r[0] for r in con.execute("SELECT id FROM source")] == ["lle", "lle2"]
        assert "learningenglish.voanews.com" in con.execute("SELECT license FROM source").fetchone()[0]
        assert {r[0] for r in con.execute("SELECT source FROM activity")} == {"lle", "lle2"}
        assert {r[0] for r in con.execute("SELECT source FROM unit_vocab WHERE unit_id LIKE 'lle2-%'")} == {"lle2"}
        # one recording per lesson
        assert con.execute("SELECT count(*) FROM audio").fetchone() == (len(LESSON_PAGES) + len(curated(LEVEL2)),)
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
