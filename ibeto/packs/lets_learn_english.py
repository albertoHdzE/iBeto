"""Let's Learn English (VOA Learning English, Voice of America): the English course, Level 1 lessons 1-52 (all of
Level 1) and Level 2 lessons 1-14.

Licence: public domain. The publisher's reuse page (TERMS_URL) says: "Learning English texts, MP3s, photos and videos
are in the public domain. You are allowed to reprint them for educational and commercial purposes, with credit to
learningenglish.voanews.com." News-agency material (AP, Reuters, AFP) is excluded on the same page; none is used.
The build reads that sentence from the pinned copy of the page and refuses to run without it.

Sources (registered in docs/content/SOURCES.md), pinned by SHA-256 in data/lle_inputs.json:
- the Level 1 lesson plans, one PDF for all 52 lessons (topics, goals, teaching notes, the conversation, key words
  with definitions, writing task), read page by page; the Level 2 lesson plans, one PDF per ten lessons (the
  publisher's complete Level 2 book has no usable text layer: its fonts lost their character map);
- each lesson's page (the conversation's text, a second copy the plan's text is checked against, and the link to
  the conversation's MP3; Level 2 lesson 8's page has only a video, so its recording is that video's sound);
- the conversation recordings.

The curated files data/lle_course.json (Level 1) and data/lle2_course.json (Level 2) hold what the source does not say outright: which plan pages hold which part,
the notes quoted for the learner, and the words each grammar exercise blanks. Everything the learner reads is
quoted and checked against its page before the pack is written; the exercises built from the conversation are
iBeto's adaptation and say so.

    python -m ibeto.packs.lets_learn_english fetch --raw ~/ibeto-data/raw/lle   # download + verify pins
    python -m ibeto.packs.lets_learn_english pin --raw ~/ibeto-data/raw/lle     # (re)write the pins
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ibeto.packs import inputs
from ibeto.packs.inputs import sha256
from ibeto.packs.lesson_path import LessonPath, pdf_page, quote_on, squash, squashed

VOA = "https://learningenglish.voanews.com"
TERMS_URL = f"{VOA}/p/6861.html"
HUB_URL = f"{VOA}/p/5644.html"
PLANS_URL = "https://docs.voanews.eu/en-us-learn/2021/09/09/fccd8340-337b-4d24-a750-f90c6d2d5843.pdf"
PLANS = "lesson-plans-level-1.pdf"
TERMS = "request-our-content.html"
PD_STATEMENT = ("Learning English texts, MP3s, photos and videos are in the public domain. You are allowed to reprint "
                "them for educational and commercial purposes, with credit to learningenglish.voanews.com")
# VOA answers urllib's default agent with an error page; a browser agent gets the page.
AGENT = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15"}
DATA = Path(__file__).with_name("data")
INPUTS = DATA / "lle_inputs.json"
CURATED = DATA / "lle_course.json"

# lesson -> its page on the publisher's site (the Level 1 hub lists all 52)
LESSON_PAGES = {
    1: f"{VOA}/a/lets-learn-english-lesson-one/3111026.html",
    2: f"{VOA}/a/lets-learn-english-lesson-2-hello/3113733.html",
    3: f"{VOA}/a/lets-learn-english-lesson-3-i-am-here/3126527.html",
    4: f"{VOA}/a/lets-learn-english-lesson-4/3168920.html",
    5: f"{VOA}/a/lets-learn-english-lesson-5-where-are-you/3168971.html",
    6: f"{VOA}/a/lets-learn-english-lesson-6-where-is-the-gym/3225958.html",
    7: f"{VOA}/a/lets-learn-english-lesson-7-what-are-you-doing/3240468.html",
    8: f"{VOA}/a/lets-learn-english-lesson-8-are-you-busy/3253185.html",
    9: f"{VOA}/a/lets-learn-english-lesson-9-is-it-cold/3261789.html",
    10: f"{VOA}/a/lets-learn-english-lesson-10/3285228.html",
    11: f"{VOA}/a/lets-learn-english-lesson-11-this-is-my-neighborhood/3293986.html",
    12: f"{VOA}/a/lets-learn-english-lesson-12-meet-my-family/3301733.html",
    13: f"{VOA}/a/lets-learn-english-lesson-13-happy-birthday-william-shakespeare/3312239.html",
    14: f"{VOA}/a/lets-learn-english-lesson-14-how-about-this/3323771.html",
    15: f"{VOA}/a/lets-learn-english-lesson-15-i-love-people-watching/3343720.html",
    16: f"{VOA}/a/lets-learn-english-lesson-16-where-are-you-from/3355849.html",
    17: f"{VOA}/a/are-you-free-on-friday-lets-learn-english/3355785.html",
    18: f"{VOA}/a/lets-learn-english-lesson-18-she-always-does-that/3357748.html",
    19: f"{VOA}/a/lets-learn-english-lesson-19-when-do-you-start/3357760.html",
    20: f"{VOA}/a/lets-learn-english-lesson-20-what-can-you-do/3384429.html",
    21: f"{VOA}/a/lets-learn-english-lesson-21-can-you-come-to-the-party/3406732.html",
    22: f"{VOA}/a/lets-learn-english-lesson-22/3397314.html",
    23: f"{VOA}/a/lets-learn-english-lesson-23-what-do-you-want/3413753.html",
    24: f"{VOA}/a/lets-learn-english-lesson-24-yesterday-was-amazing/3439164.html",
    25: f"{VOA}/a/lets-learn-english-lesson-25-watch-out/3431138.html",
    26: f"{VOA}/a/lets-learn-english-lesson-26-this-game-is-fun/3457248.html",
    27: f"{VOA}/a/lets-learn-english-lesson-27-i-cant-come-in/3457316.html",
    28: f"{VOA}/a/lets-learn-english-lesson-28-i-passed-it/3487865.html",
    29: f"{VOA}/a/lets-learn-english-lesson-29-a-long-time-ago/3509519.html",
    30: f"{VOA}/a/lets-learn-english-lesson-30-rolling-river/3522798.html",
    31: f"{VOA}/a/lets-learn-english-lesson-31-take-me-out-to-the-ball-game/3535235.html",
    32: f"{VOA}/a/lets-learn-english-lesson-32-welcome-treehouse/3547306.html",
    33: f"{VOA}/a/lesson-33-learning-americas-sport/3555047.html",
    34: f"{VOA}/a/lets-learn-english-lesson-34-what-will-i-do/3566043.html",
    35: f"{VOA}/a/lets-learn-english-lesson-35-lets-make-dinner/3571922.html",
    36: f"{VOA}/a/lets-learn-english-lesson-36-i-can-fix-this/3568962.html",
    37: f"{VOA}/a/lets-learn-english-lesson-37-lets-agree-to-disagree/3574029.html",
    38: f"{VOA}/a/lets-learn-english-lesson-38-shes-my-best-friend/3591967.html",
    39: f"{VOA}/a/lets-learn-english-lesson-39-its-unbelieveable/3598920.html",
    40: f"{VOA}/a/lets-learn-english-lesson-40-the-woods-are-alive/3630341.html",
    41: f"{VOA}/a/lets-learn-english-lesson-41-teamwork/3635015.html",
    42: f"{VOA}/a/lets-learn-english-lesson-42-i-was-minding-my-own-business/3647264.html",
    43: f"{VOA}/a/lets-learn-english-lesson-43-time-for-plan-b/3666458.html",
    44: f"{VOA}/a/lets-learn-english-lesson-44-making-healthy-choices/3688552.html",
    45: f"{VOA}/a/lesson-45-this-land-is-your-land/3710209.html",
    46: f"{VOA}/a/lets-learn-english-lesson-46-may-i-borrow-that/3723588.html",
    47: f"{VOA}/a/lets-learn-english-lesson-47-how-can-i-help/3737352.html",
    48: f"{VOA}/a/lets-learn-english-lesson-48-have-you-ever/3753664.html",
    49: f"{VOA}/a/lets-learn-english-lesson-49-operation-spy/3763537.html",
    50: f"{VOA}/a/lets-learn-english-lesson-50-back-to-school/3771173.html",
    51: f"{VOA}/a/lets-learn-english-lesson-51-a-good-habit/3773577.html",
    52: f"{VOA}/a/lets-learn-english-lesson-52-taking-chances/3805454.html",
}
# Level 2 (its hub lists 30 lessons and a review after every fifth; the reviews have no lesson plan)
HUB2_URL = f"{VOA}/p/6765.html"
LESSON_PAGES_2 = {
    1: f"{VOA}/a/lets-learn-english-level-2-lesson1/3960391.html",
    2: f"{VOA}/a/lets-learn-english-level-2-lesson-2/3960471.html",
    3: f"{VOA}/a/lets-learn-english-level-2-lesson-3/4027340.html",
    4: f"{VOA}/a/lets-learn-english-level-2-lesson-4-run-away-with-the-circus/4034187.html",
    5: f"{VOA}/a/lets-learn-english-level-2-lesson-5-greatest-vacation/4035571.html",
    6: f"{VOA}/a/lesson-6-will-it-float/4064553.html",
    7: f"{VOA}/a/lesson-7-tip-your-tour-guide/4064769.html",
    8: f"{VOA}/a/lets-learn-english-level-2-lesson-8-best-barbecue/4073994.html",
    9: f"{VOA}/a/lets-learn-english-level-2-lesson-9-pets-are-family-too/4074883.html",
    10: f"{VOA}/a/lets-learn-english-lesson-10-visit-to-peru/4079037.html",
    11: f"{VOA}/a/lets-learn-english-level-2-lesson-11-the-big-snow/4102755.html",
    12: f"{VOA}/a/lets-learn-english-level-2-lesson-12-run-bees/4139015.html",
    13: f"{VOA}/a/lets-learn-english-level-2-lesson-13-save-the-bees/4145716.html",
    14: f"{VOA}/a/lets-learn-english-level-2-lesson-14-made-for-each-other/4159000.html",
}
_MP3 = re.compile(r'https://voa-audio[^"\'\s]*\.voanews\.eu/[^"\'\s]+\.mp3')
_VIDEO_240 = re.compile(r'https://voa-video[^"\'\s]*/[^"\'\s]+_240p\.mp4')


@dataclass(frozen=True)
class Book:
    """One level of the course: its lesson pages, its lesson plans (PDF file under the raw dir, URL, the lessons it
    holds), where its inputs sit under the raw dir, its ids and its credit."""
    level: int
    prefix: str  # ids: "lle-l07" (Level 1), "lle2-l07" (Level 2)
    dir: str  # under the raw dir
    pages: dict[int, str]
    plans: tuple[tuple[str, str, int, int], ...]  # (file, url, first lesson, last lesson)
    curated: Path
    source: str  # source id (credits)
    narrator: str | None = None  # a speaker who talks to the viewer, not to the characters
    video_sound: frozenset[int] = frozenset()  # lessons whose page links no MP3: the recording is its video's sound

    def plan(self, n: int) -> tuple[str, str]:
        """The lesson's plan PDF: (file under the raw dir, url)."""
        return next((f, u) for f, u, a, b in self.plans if a <= n <= b)

    def tag(self, n: int) -> str:
        return f"{self.prefix}-l{n:02}"

    def name(self, n: int) -> str:
        return f"Lesson {n}" if self.level == 1 else f"Level {self.level}, Lesson {n}"

    def page_rel(self, n: int) -> str:
        return f"{self.dir}pages/l{n:02}.html"

    def audio_rel(self, n: int) -> str:
        return f"{self.dir}aud/l{n:02}.{'mp4' if n in self.video_sound else 'mp3'}"

    def m4a(self, n: int) -> str:
        """The shipped recording (flat in the pack's audio dir: bundled.audio_digest allows no subdirectory)."""
        return f"en/l{n:02}-conversation.m4a" if self.level == 1 else f"en/{self.tag(n)}-conversation.m4a"


LEVEL1 = Book(1, "lle", "", LESSON_PAGES, ((PLANS, PLANS_URL, 1, 52),), CURATED, "lle")
LEVEL2 = Book(2, "lle2", "level2/", LESSON_PAGES_2,
              (("level2/lesson-plans-1-10.pdf",
                "https://docs.voanews.eu/en-us-learn/2021/06/04/8c4a5307-c714-457f-b13d-53ba3ce3e324.pdf", 1, 10),
               ("level2/lesson-plans-11-20.pdf",
                "https://docs.voanews.eu/en-us-learn/2021/06/04/8417f087-b885-406a-a2c1-1aa4f524f79e.pdf", 11, 20)),
              DATA / "lle2_course.json", "lle2", narrator="Professor Bot", video_sound=frozenset({8}))
BOOKS = (LEVEL1, LEVEL2)


def book_of(lesson: dict) -> Book:
    return BOOKS[lesson.get("level_of_course", 1) - 1]


def read_page(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def conversation_mp3(page: str) -> str:
    """The lesson page's conversation recording: the page links exactly one MP3 (some pages also link its
    high-quality copy, <name>_hq.mp3; the standard one is taken, as the app re-encodes it to 32 kbit/s anyway)."""
    found = sorted({u.replace("_hq.mp3", ".mp3") for u in _MP3.findall(page)})
    if len(found) != 1:
        raise ValueError(f"expected one MP3 on the lesson page, found {found}")
    return found[0]


def conversation_video(page: str) -> str:
    """The lesson page's video, its smallest (240p) file, for a page that links no MP3 (Level 2 lesson 8): its sound
    is the same recording as an MP3 page's (checked on lesson 9: the same audio, with ~34 s of added pauses)."""
    found = sorted(set(_VIDEO_240.findall(page)))
    if len(found) != 1:
        raise ValueError(f"expected one 240p video on the lesson page, found {found}")
    return found[0]


def input_urls(raw: Path) -> dict[str, str]:
    """Every input (path under `raw`) and where it comes from; the recordings are the ones the lesson pages link,
    so the pages must be present first (fetch does that)."""
    urls = {TERMS: TERMS_URL}
    for b in BOOKS:
        urls |= {f: u for f, u, _, _ in b.plans}
        for n, url in b.pages.items():
            urls[b.page_rel(n)] = url
            if (raw / b.page_rel(n)).exists():
                page = read_page(raw / b.page_rel(n))
                urls[b.audio_rel(n)] = conversation_video(page) if n in b.video_sound else conversation_mp3(page)
    return dict(sorted(urls.items()))


def fetch(raw: Path) -> int:
    """Download missing inputs (pages first, then the recordings they link). Returns the number downloaded."""
    return sum(inputs.fetch(raw, input_urls(raw), AGENT) for _ in range(2))


def verify(raw: Path) -> None:
    inputs.verify(raw, INPUTS, input_urls(raw), "Let's Learn English: ")


def visible_text(page: str) -> str:
    """A page's visible text, whitespace collapsed (scripts and styles dropped)."""
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.DOTALL | re.IGNORECASE)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


SOURCE = ("lle", "Let's Learn English, Level 1 (VOA Learning English): lesson plans, lesson pages and recordings",
          "VOA Learning English · Voice of America", "Public domain (credit: learningenglish.voanews.com)", HUB_URL,
          "Lessons 1-52. Quoted from the Level 1 lesson plans: each lesson's topics, goals, learning strategy, "
          "teaching notes, key words with their definitions, the contraction exercise of lesson 3 with its answers, and "
          "the writing tasks; the conversations as the lesson pages transcribe them, with their recordings. Adapted by "
          "iBeto for self-study on the phone: the instructions, the order of the steps, and exercises built from the "
          "conversations (listen and type the missing word, grammar words, reply as Anna) and from the key words "
          "(type the word for its definition). Photographs and videos are not used. Reuse terms: " + TERMS_URL)
SOURCE2 = ("lle2", "Let's Learn English, Level 2 (VOA Learning English): lesson plans, lesson pages and recordings",
           "VOA Learning English · Voice of America", "Public domain (credit: learningenglish.voanews.com)", HUB2_URL,
           "Lessons 1-14. Quoted from the Level 2 lesson plans: each lesson's topics, goals, learning strategy, "
           "Professor Bot's lesson, key words with their definitions, and the writing tasks; the conversations as the "
           "lesson pages transcribe them, with their recordings. Adapted by iBeto for self-study on the phone: the "
           "instructions, the order of the steps, and exercises built from the conversations (listen and type the "
           "missing word, grammar words, reply as Anna) and from the key words (type the word for its definition). "
           "Photographs and videos are not used, except the sound of lesson 8's video, as its page has no MP3 "
           "recording. Reuse terms: " + TERMS_URL)
GRAMMAR_REPEATS = 2  # a grammar word is blanked in at most this many sentences
BUILT_BY_IBETO = "(Exercise made by iBeto from the VOA conversation.)"


def curated(book: Book = LEVEL1) -> list[dict]:
    """The book's curated lessons, each marked with its level ("level_of_course"; "level" is the CEFR level)."""
    if not book.curated.exists():
        return []
    return [x | {"level_of_course": book.level} for x in json.loads(book.curated.read_text(encoding="utf-8"))["lessons"]]


def sentences(text: str) -> list[str]:
    """Sentences, split after . ! ? but not after an ellipsis ("Welcome to ... 1400 Irving Street!" is one), a
    title ("Ms. Weaver"), "U.S." ("the U.S. Capitol") or before a lower-case word ("In Washington, D.C. seeing a
    politician ...")."""
    return [x for x in re.split(r"(?<=[.!?])(?<!\.\.\.)(?<!\bMs\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bDr\.)(?<!\bU\.S\.)\s+(?![a-z])",
                                text.strip()) if x]


def fix_key_word_typos(words: list[tuple[str, str, str]], typos: list[list[str]], n: int) -> list[tuple[str, str, str]]:
    """The key words with the curated corrections ([as printed, corrected]) applied to their definitions, for the
    plan's run-together words ("againorto repair", "such asfacts"); each correction must be used."""
    for printed, fixed in typos:
        if not any(printed in d for _, _, d in words):
            raise ValueError(f"lesson {n}: key_words_typos not in a definition: {printed!r}")
        words = [(w, pos, d.replace(printed, fixed)) for w, pos, d in words]
    return words


def fix_typos(turns: list[tuple[str, str]], typos: list[list[str]], n: int) -> list[tuple[str, str]]:
    """The turns with the curated typo corrections ([as printed, corrected]) applied to the speakers and the text
    after the text was checked against the plan (the plan prints some of them too, "That-That’;s"); each correction
    must be used."""
    for printed, fixed in typos:
        if not any(printed in sp or printed in text for sp, text in turns):
            raise ValueError(f"lesson {n}: page_typos not on the page: {printed!r}")
        turns = [(sp.replace(printed, fixed), text.replace(printed, fixed)) for sp, text in turns]
    return turns


def grammar_skip(lesson: dict, sents: list[tuple[str, str]]) -> set[str]:
    """The sentences the grammar step does not blank (curated "grammar": {"skip": [...]}): a blank any word could
    fill ("I ____!"); each must be a sentence of the conversation."""
    skip = set(lesson["grammar"].get("skip", ()))
    if stale := sorted(skip - {s for _, s in sents}):
        raise ValueError(f"lesson {lesson['n']}: grammar skip not a sentence of the conversation: {stale}")
    return skip


def fix_speakers(turns: list[tuple[str, str]], typos: list[list[str]], n: int) -> list[tuple[str, str]]:
    """The turns with whole speaker labels corrected ([as printed, corrected]): the page's short labels that a text
    replacement would also change elsewhere ("C" for Ms. Weaver, "A VO" for Anna's voice-over); each must be used."""
    names = dict(typos)
    if stale := [x for x in names if not any(sp == x for sp, _ in turns)]:
        raise ValueError(f"lesson {n}: speaker_typos not a speaker on the page: {stale}")
    return [(names.get(sp, sp), text) for sp, text in turns]


def conversation(page: str, speakers: list[str], end: str, fixes: list[list[str]] = (),
                 start: str = "Pop-out player") -> list[tuple[str, str]]:
    """The lesson page's transcript of the recording as (speaker, text) turns: the text between `start` (the audio
    player; a page with only a video names its transcript's heading) and `end`, split on "<speaker>:" (or "<speaker>*:", a footnote mark, or "<speaker> (a stage direction):", which is
    dropped) for the lesson's speakers. `fixes` ([as printed, corrected], each must be used) are applied before the
    split, for a label the page prints inside a turn ('Anna said, Anna: "After ...' in Professor Bot's)."""
    text = visible_text(page)
    at = text.index(start) + len(start)
    text = text[at:text.index(end, at)]
    for printed, fixed in fixes:
        if printed not in text:
            raise ValueError(f"transcript_fixes not in the transcript: {printed!r}")
        text = text.replace(printed, fixed)
    parts = re.split(rf"(?:^|\s)({'|'.join(map(re.escape, speakers))})(?:\*| \([^)]*\))?:\s", text)  # "Healthy*:" too
    if parts[0].strip():
        raise ValueError(f"text before the first speaker: {parts[0][:80]!r}")
    # a stage direction ("(Later)", "(In the garage)", "(to camera person)") and a footnote mark ("Phew!*") are
    # not speech, but a turn that is only a direction keeps it ("Marsha: (laughs)"); the page's space before a stop
    # ("windy .", "sunny !") is dropped, an ellipsis (" ...") kept
    return [(parts[i], re.sub(r"\s+([.!?,])(?!\.)", r"\1", " ".join(re.sub(r"\([^)]*\)|\*", " ", parts[i + 1]).split())
                              or " ".join(parts[i + 1].split())))
            for i in range(1, len(parts), 2)]


# "word - pos. definition"; the plans sometimes drop the stop ("mailroom – n a room") or the space ("sheep -n."),
# capitalize the word ("Metro - n.", "Scrabble - trademark.") or write it with a hyphen or a long form
# ("people-watch - v.", "photo (photograph) - n.", "U.S. Capitol – n."); the dash can lose its first space or be
# doubled ("beef- n.", "shrimp -- n.") and the definition can start after a doubled stop or a dash ("mean - v.. to",
# "code - n. - a set"); the word can give two forms or an optional part ("build / built", "bicycle/bike",
# "cheer(s)", "(air)plane", "um–hum / uh-huh") or end with its stop ("Watch out!", "Guess what?") or a footnote
# mark ("out* – adv."); the part of speech can be short ("inside - p.", "might - modal.") or a kind of phrase
# ("right-side up - noun phrase.", "minding my own business - idiom.", "pay attention - phrase to listen",
# "take chances - phrase. to do"), or an abbreviation ("H.Q. - abbrev. headquarters - n. a place")
_POS = (r"n|v|adj|adv|interjection|prep|pron|conj|phrasal verb|modal verb|proper noun|trademark|expression|modal|"
        r"noun phrase|idiom|phrase|abbrev|p")
_KEY = re.compile(rf"^([A-Za-z(][A-Za-z'’ ().–/-]*?[!?]?)\*? ?[-–]{{1,2}} ?({_POS})(?:\.+\s*|\s+)(?:[-–—]\s+)?(.*)$")
# ... or give no part of speech: "board games - a game", "have a seat - a polite invitation", "be careful! - an
# instruction" (at most three words)
_BARE = re.compile(r"^([a-z][a-z'’-]*(?: [a-z][a-z'’-]*){0,2}[!?]?) [-–] (\S.*)$")
# ... or a phrase on its own line after an entry: "right now = immediately"
_SAME = re.compile(r"^([a-z][a-z'’]*(?: [a-z][a-z'’]*){0,2}) = (\S.*)$")
# ... or another sense of the entry above on its own line: "brake - v. to use the brake\n- n. a device"
_SENSE = re.compile(rf"^[-–] ?({_POS})\.\s*(\S.*)$")
# ... or a longer phrase with the word of the entry above: "memory - n. ...\nin memory of or in someone’s memory - made"
_PHRASE = re.compile(r"^([a-z][a-z'’ ]*?) [-–] (\S.*)$")
_MINOR = {"a", "an", "and", "at", "for", "in", "of", "on", "the", "to"}
# a comparative or superlative form printed in the definition: "lucky - adj. having good luck luckiest - superlative
# adj.", "messy - adj. not clean or tidy messiest superlative adj.", "silly - adj. silliest - superlative adj. playful"
_DEGREE = re.compile(r"\s*\b([a-z]+(?:er|est)) (?:[-–] )?(?:comparative|superlative) adj\.\s*")
# ... or an inflected form in parentheses, before the dash or in the definition: "fall (past tense: fell) - v.",
# "lie - v. (gerund: lying) to be", "freeze - v. to become ... cold (past participle: frozen)"
_INFLECTED = r"\((?:past tense|past participle|gerund): ([a-z][a-z ]*)\)"


def _title_case(line: str) -> bool:
    """Every word capitalized but the small ones, and no closing stop: "Past Tense Verbs", "American Presidents and
    Symbols (Part Two)" (not a definition's last line, "President Abraham Lincoln on April 14, 1865.")."""
    words = re.findall(r"[A-Za-z’']+", line)
    return len(words) >= 2 and all(w[0].isupper() or w in _MINOR for w in words) and not re.search(r"[.,;:]$", line)


def key_words(page_text: str, *more_pages: str) -> list[tuple[str, str, str]]:
    """(word, part of speech, definition) from a plan page's Key Words section (pdftotext -raw), continued on
    `more_pages` (their header line dropped) when the list runs over: an entry starts with "word - pos." (or "word - "
    and no part of speech, given as "") and runs on over the following lines (a word broken with a hyphen is joined:
    "mea- surement"); a line "- pos. definition" is another sense of the same word. A capitalized line that is not an
    entry is a heading after the list ("Times of Day", "Days of the Week:", "Past tense verbs\nstart - started",
    "American Presidents and Symbols (Part Two)") and ends it, but a title-case one before an entry with a part of
    speech heads more key words ("Past Tense Verbs\ncut / cut - v.") and is skipped; any other long one ("... considered
    to start on\nSunday and end on Saturday, while ...") or one before an entry ("... of Anakin\nSkywalker\nstart -
    v.") runs on. A footnote ("* This word is not in the conversation ...") ends the list. A comparative or superlative
    printed in a definition becomes a second form of the word ("lucky / luckiest"), and so does an inflected form in
    parentheses ("fall (past tense: fell) - v." and "lie - v. (gerund: lying)" give "fall / fell", "lie / lying").
    The PDF's zero-width spaces ("... can see them\u200b") are dropped."""
    out: list[list[str]] = []
    on = False
    lines = [x.strip() for x in page_text.split("\n")]
    for page in more_pages:
        head, *rest = page.split("\n")
        if not head.startswith("Let’s Learn English"):
            raise ValueError(f"not a plan page header: {head[:60]!r}")
        lines += [x.strip() for x in rest]
    for i, line in enumerate(lines):
        if line == "Key Words":
            on = True
            continue
        if not on or not line:
            continue
        if line in ("Conversation", "Resources") or line.startswith(("Let’s Learn English", "* ")):
            on = False
            continue
        line = re.sub(rf"^([a-z][a-z ]*) ({_INFLECTED}) ([-–] ?(?:{_POS})\.)", r"\1 \4 \2", line)
        before_entry = i + 1 < len(lines) and _KEY.match(lines[i + 1])
        if m := _KEY.match(line):
            out.append([m.group(1), m.group(2), m.group(3)])
        elif m := _BARE.match(line) or _SAME.match(line):
            out.append([m.group(1), "", m.group(2)])
        elif out and (m := _SENSE.match(line)):
            out.append([out[-1][0], m.group(1), m.group(2)])
        elif out and (m := _PHRASE.match(line)) and out[-1][0].lower() in m.group(1).split():
            out.append([m.group(1), "", m.group(2)])
        elif before_entry and _title_case(line):
            continue
        elif line[0].isupper() and (len(line.split()) <= 4 or _title_case(line)) and not before_entry:
            on = False
        elif out:
            d = out[-1][2]
            out[-1][2] = d[:-1] + line if re.search(r"[a-z]-$", d) else d + " " + line
    if not out:
        raise ValueError("no key words on the page")
    for e in out:
        if m := _DEGREE.search(e[2]) or re.search(rf"\s*{_INFLECTED}\s*", e[2]):
            e[0], e[2] = f"{e[0]} / {m[1]}", e[2][:m.start()] + " " + e[2][m.end():]
    return [(w, pos, " ".join(d.replace("\u200b", " ").split())) for w, pos, d in out]


# the parts of speech the Level 2 key-word tables print (with or without a stop)
POS2 = {"n", "v", "adj", "adv", "prep", "pron", "conj", "interjection", "phrasal verb", "expression", "idiom",
        "informal expression", "noun phrase", "modal verb", "abbreviation"}


def listed_key_words(pages: list[str], entries: list[list[str]], other: list[str]) -> list[tuple[str, str, str]]:
    """(word, part of speech, definition) from the curated `entries` ([word, part of speech, definition] as printed,
    in the table's order; an empty word is another sense of the word above, "tip n ... / v ..."), checked against the
    Level 2 plan's Key Words pages: pdftotext cannot tell the table's columns apart ("crossword\npuzzle\nn. a puzzle
    ..."), so instead of a parser the check is that the pages' text (each page's header line dropped, then each of the
    `other` lines once: headings such as "Key Words", "Expressions", "Prepositions") is exactly the entries' text in
    order, whitespace, ligatures and quote styles aside; every part of speech must be one of POS2, which keeps a word
    from running into its definition. The part of speech loses its stop ("phrasal verb." -> "phrasal verb")."""
    text = ""
    for page in pages:
        head, _, rest = page.partition("\n")
        if not head.startswith("Let’s Learn English Level 2"):
            raise ValueError(f"not a plan page header: {head[:60]!r}")
        text += squash(rest)
    for line in other:
        if (q := squash(line)) not in text:
            raise ValueError(f"key_words_other not on the key words pages: {line!r}")
        text = text.replace(q, "", 1)
    listed = "".join(squash(w + pos + d) for w, pos, d in entries)
    if text != listed:
        i = next((i for i, (a, b) in enumerate(zip(text, listed)) if a != b), min(len(text), len(listed)))
        raise ValueError(f"key words differ from the page at {i}: page {text[max(0, i - 30):i + 30]!r}, "
                         f"curated {listed[max(0, i - 30):i + 30]!r}")
    out: list[tuple[str, str, str]] = []
    for w, pos, d in entries:
        if pos.rstrip(".") not in POS2 or not (w or out) or not d:
            raise ValueError(f"not a key word entry: {[w, pos, d]}")
        out.append((w or out[-1][0], pos.rstrip("."), " ".join(d.split())))
    return out


def word_forms(word: str) -> list[str]:
    """The answers a key word accepts: as printed, then its forms: "build / built", "bicycle/bike", "in memory of
    or in someone’s memory" and "photo (photograph)" (each), "cheer(s)" (cheer, cheers), "(air)plane" (airplane,
    plane), "catch up (with)" (catch up, catch up with), "Watch out!" (without its stop). A word with no such forms has only itself."""
    w = word.rstrip("!?")
    if "/" in w:
        forms = [x.strip() for x in w.split("/")]
    elif " or " in w and "(" not in w:  # "in memory of or in someone’s memory"
        forms = w.split(" or ")
    elif m := re.fullmatch(r"(\w+) \((\w+)\)", w):
        forms = [m[1], m[2]]
    elif m := re.fullmatch(r"(\w+(?: \w+)+) \((\w+)\)", w):
        forms = [m[1], f"{m[1]} {m[2]}"]
    elif m := re.fullmatch(r"(\w+)\((\w+)\)", w):
        forms = [m[1], m[1] + m[2]]
    elif m := re.fullmatch(r"\((\w+)\)(\w+)", w):
        forms = [m[1] + m[2], m[2]]
    else:
        forms = [w]
    return list(dict.fromkeys([word, *forms]))


def gap(sentence: str, word: str) -> tuple[str, str] | None:
    """The sentence with the first whole-word `word` (any case) blanked, and the word as written there; not a part
    of a hyphenated word ("Good-bye")."""
    m = re.search(rf"(?<![\w’'-]){re.escape(word)}(?![\w’'-])", sentence, flags=re.IGNORECASE)
    if not m:
        return None
    return sentence[:m.start()] + "____" + sentence[m.end():], m.group(0)


class Course(LessonPath):
    """Writes the pilot lessons into an open pack (schema.sql), one chapter per lesson."""

    def __init__(self, con: sqlite3.Connection, raw: Path, audio_dir: Path):
        super().__init__(con, "lle")
        self.raw, self.audio_dir = raw, audio_dir
        self.pages: dict[tuple[str, int], str] = {}
        self.squashed: dict[tuple[str, int], tuple[str, str]] = {}

    def page(self, n: int, pdf: str = PLANS) -> str:
        if (pdf, n) not in self.pages:
            self.pages[pdf, n] = pdf_page(self.raw / pdf, n)
        return self.pages[pdf, n]

    def found(self, lesson: dict, quote: str) -> int:
        """The plan page (within the lesson's pages) that holds `quote` (lesson_path.quote_on); raises if none does."""
        first, last = lesson["plan"]
        pdf = book_of(lesson).plan(lesson["n"])[0]
        for n in range(first, last + 1):
            if (pdf, n) not in self.squashed:
                self.squashed[pdf, n] = squashed(self.page(n, pdf))
            if quote_on(quote, self.squashed[pdf, n]):
                return n
        raise ValueError(f"lesson {lesson['n']}: not on plan pages {first}-{last}: {quote[:80]!r}")

    def reading(self, lesson: dict, nid: str, title: str, sections: list[dict]) -> None:
        pages = [self.found(lesson, line) for sec in sections for line in sec["lines"]]
        book = book_of(lesson)
        self.note(nid, book.tag(lesson["n"]), title, f"{book.plan(lesson['n'])[1]}#page={pages[0]}", book.source,
                  [(sec["heading"], "\n".join(sec["lines"])) for sec in sections])

    def checked_turns(self, lesson: dict) -> list[tuple[str, str]]:
        """The page's transcript, every sentence checked against the plan's copy of the conversation. The known
        differences (curated, both sides quoted) are checked too, and each must be used; so are the sentences the
        plan's copy leaves out (`page_only`, "speaker: sentence"; each must be on the page and not in the plan)."""
        turns = conversation(read_page(self.raw / book_of(lesson).page_rel(lesson["n"])), lesson["speakers"],
                             lesson["conversation_end"], lesson.get("transcript_fixes", []),
                             lesson.get("conversation_start", "Pop-out player"))
        unused = set(range(len(lesson["plan_differs"])))
        page_only, only_used = lesson.get("page_only", []), set()
        for speaker, text in turns:
            rest = text
            for i, (on_page, in_plan) in enumerate(lesson["plan_differs"]):
                bare = on_page.removeprefix(f"{speaker}: ")
                if bare in rest:
                    self.found(lesson, in_plan)
                    try:
                        self.found(lesson, bare)
                    except ValueError:
                        pass
                    else:
                        raise ValueError(f"lesson {lesson['n']}: plan_differs {i} is in the plan as written")
                    rest = rest.replace(bare, " ")
                    unused.discard(i)
            for sent in sentences(rest):
                if (line := f"{speaker}: {sent}") in page_only:
                    try:
                        self.found(lesson, sent)
                    except ValueError:
                        only_used.add(line)
                        continue
                    raise ValueError(f"lesson {lesson['n']}: page_only is in the plan: {line!r}")
                self.found(lesson, sent)
        if unused:
            raise ValueError(f"lesson {lesson['n']}: plan_differs not on the page: {sorted(unused)}")
        if stale := [x for x in page_only if x not in only_used]:
            raise ValueError(f"lesson {lesson['n']}: page_only not on the page: {stale}")
        turns = fix_typos(turns, lesson.get("page_typos", []), lesson["n"])
        return fix_speakers(turns, lesson.get("speaker_typos", []), lesson["n"])

    def build(self) -> None:
        if PD_STATEMENT not in visible_text(read_page(self.raw / TERMS)):
            raise ValueError("the pinned reuse page no longer states the public-domain terms")
        for ord_, lesson in enumerate([x for b in BOOKS for x in curated(b)], start=1):
            self.lesson(ord_, lesson)

    def lesson(self, ord_: int, lesson: dict) -> None:
        book = book_of(lesson)
        n, unit = lesson["n"], book.tag(lesson["n"])
        pdf, plans_url = book.plan(n)
        self.source = book.source
        self.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)",
                         (unit, ord_, lesson["level"], f"{book.name(n)}: {lesson['title']} (preview)", book.source))
        page_url = book.pages[n]
        audio = self.recording(f"{unit}-conversation", self.raw / book.audio_rel(n), self.audio_dir,
                               book.m4a(n), inputs.pinned(INPUTS)[book.audio_rel(n)]["url"])
        turns = self.checked_turns(lesson)
        k = lesson["key_words_page"]
        if "key_words" in lesson:  # Level 2: curated, checked against the pages
            words = listed_key_words([self.page(p, pdf) for p in lesson["key_words_pages"]], lesson["key_words"],
                                     lesson.get("key_words_other", []))
        else:
            words = key_words(self.page(k), *([self.page(k + 1)] if lesson.get("key_words_continue") else []))
        words = fix_key_word_typos(words, lesson.get("key_words_typos", []), n)
        more = lesson.get("key_word_answers", {})  # answers a printed word does not give ("give someone the boot")
        if stale := [w for w in more if w not in {x for x, _, _ in words}]:
            raise ValueError(f"lesson {n}: key_word_answers not a key word: {stale}")

        def forms(w: str) -> list[str]:
            return list(dict.fromkeys(word_forms(w) + more.get(w, [])))
        self.con.executemany("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,?)",
                             [(unit, i, "Key Words", w, d, book.source) for i, (w, _, d) in enumerate(words)])
        role = lesson["role"]
        sents = [(sp, s) for sp, t in turns for s in sentences(t)]
        quiz: list[dict] = []

        self.reading(lesson, f"{unit}-goals", f"{book.name(n)}: {lesson['title']}", lesson["goals"])

        # 1. listen, then type the key word each line is missing (the text has not been shown yet). A sentence is
        # used once: a second item on it would show the first item's answer. Two items never look the same
        # ("I am in the ____!" for kitchen and bathroom). A key word left without a sentence is practised in the
        # key words step. A word with forms is looked for by its forms ("built" for "build / built"). A sentence in
        # `listen_skip` is not used: its word is another word spelled the same ("D.C. can be really windy" for the
        # noun "can", a container).
        skip = lesson.get("listen_skip", [])
        if stale := [x for x in skip if x not in {s for _, s in sents}]:
            raise ValueError(f"lesson {n}: listen_skip is not a sentence of the page: {stale}")
        items, used, shown = [], set(skip), set()
        for w, _, d in words:
            hit = next(((sp, s, g) for sp, s in sents if s not in used for f in (forms(w)[1:] or [w])
                        if (g := gap(s, f)) and (sp, g[0]) not in shown), None)
            if hit:
                sp, s, g = hit
                used.add(s)
                shown.add((sp, g[0]))
                items.append({"prompt": f"{sp}: {g[0]}", "answers": [g[1]], "reference": f"{sp}: {s}", "cues": d})
        self.activity(f"{unit}-listen", unit, "listening", "Listen: the missing word",
                      "Listen to the conversation (the recording above). Type the word missing from each line. "
                      + BUILT_BY_IBETO, "exact", items, page_url, audio=audio)
        quiz += items[:2]

        # 2. the transcript, after the learner has listened
        self.note(f"{unit}-conversation", unit, f"Conversation: {lesson['title']}", page_url, book.source,
                  [("Conversation", "\n".join(f"{sp}: {t}" for sp, t in turns))])

        # 3. key words: the word for its definition
        items = [{"prompt": f"({pos}) {d}" if pos else d, "answers": forms(w), "reference": w}
                 for w, pos, d in words]
        self.activity(f"{unit}-words", unit, "vocabulary", "Key words",
                      "Type the key word for each definition. (Definitions: VOA.)", "exact", items,
                      f"{plans_url}#page={k}")
        quiz += items[-2:]

        # 4. grammar notes, the publisher's exercise if the lesson has one, then the grammar words
        self.reading(lesson, f"{unit}-grammar-notes", f"Grammar and pronunciation: {lesson['title']}",
                     lesson["notes"])
        if c := lesson.get("contractions"):
            at = self.found(lesson, c["answers_line"])
            items = []
            for k, it in enumerate(c["items"], start=1):
                for q in (it["sentence"], f"Use {it['use']}", it["rest"], f"{k}. {it['answer']}"):
                    self.found(lesson, q)
                items.append({"prompt": f"{it['sentence']} (use {it['use']}) → ____ {it['rest']}",
                              "answers": [it["answer"]], "reference": f"{it['answer']} {it['rest']}"})
            self.activity(f"{unit}-contractions", unit, "grammar", "Contractions with BE",
                          "Write the short form (contraction) of the pronoun and BE.", "exact", items,
                          f"{plans_url}#page={at}")
            quiz += items[:2]
        items, seen, times = [], set(), dict.fromkeys(lesson["grammar"]["blanks"], 0)
        skip = grammar_skip(lesson, sents)
        for sp, s in sents:  # not the narrator's lines: they explain the grammar point and give the answer away
            for w in lesson["grammar"]["blanks"] if sp != book.narrator and s not in skip else ():  # not in a sentence that is the word alone ("Great …")
                if times[w] < GRAMMAR_REPEATS and (g := gap(s, w)) and g[0] not in seen and re.search(
                        r"\w", g[0].replace("____", "")):
                    seen.add(g[0])
                    times[w] += 1
                    items.append({"prompt": f"{sp}: {g[0]}", "answers": [g[1]], "reference": f"{sp}: {s}"})
                    break
        self.activity(f"{unit}-grammar", unit, "grammar", lesson["grammar"]["title"],
                      "Type the missing word. You can listen to the conversation again. " + BUILT_BY_IBETO, "exact",
                      items, page_url, audio=audio)
        quiz += items[:2]

        # 5. reply as the learner's character (not to lines the character says to herself: `reply_skip`; not to
        # the narrator, who talks to the viewer)
        skip = lesson.get("reply_skip", [])
        if stale := [t for t in skip if (role, t) not in turns]:
            raise ValueError(f"lesson {n}: reply_skip is not a line of {role}: {stale}")
        items = [{"prompt": f"{turns[i - 1][0]}: {turns[i - 1][1]}\nYou are {role}. Reply.",
                  "reference": f"{role}: {t}", "cues": f"Compare with what {role} says in the conversation."}
                 for i, (sp, t) in enumerate(turns)
                 if i and sp == role and turns[i - 1][0] not in (role, book.narrator) and t not in skip]
        self.activity(f"{unit}-reply", unit, "communication", f"Your turn: you are {role}",
                      f"Reply to each line as {role} would, in your own words. Then compare with the conversation. "
                      + BUILT_BY_IBETO, "self", items, page_url)

        # 6. writing
        w = lesson["writing"]
        at = min(self.found(lesson, cue) for cue in w["cues"])  # every cue checked; the link opens the first
        self.activity(f"{unit}-writing", unit, "writing", "Writing", w["prompt"], "self",
                      [{"prompt": w["prompt"], "cues": " ".join(w["cues"])}], f"{plans_url}#page={at}")

        self.activity(f"{unit}-quiz", unit, "quiz", f"Quiz: lesson {n}" if book.level == 1 else f"Quiz: {book.name(n)}",
                      "A short check: words and sentences from this lesson.", "exact", [dict(i) for i in quiz],
                      page_url)


def add_english_course(con: sqlite3.Connection, raw: Path, audio_dir: Path) -> dict:
    """The Let's Learn English pilot into `con` (inputs verified against the pins first). Returns counts."""
    verify(raw)
    con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", SOURCE)
    if curated(LEVEL2):
        con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", SOURCE2)
    con.execute("INSERT INTO meta VALUES ('source_sha256', ?)", (sha256(INPUTS),))
    con.execute("INSERT INTO meta VALUES ('preview', '1')")
    Course(con, raw, audio_dir).build()
    count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return {"units": count("unit"), "words": count("unit_vocab"), "activities": count("activity"),
            "items": count("activity_item"), "notes": count("note"), "audio": count("audio"), "problems": []}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["fetch", "pin", "verify"])
    ap.add_argument("--raw", type=Path, default=Path("~/ibeto-data/raw/lle"))
    args = ap.parse_args()
    raw = args.raw.expanduser()
    if args.action == "fetch":
        print(f"downloaded {fetch(raw)} files")
    if args.action == "pin":
        n = inputs.write_pins(raw, input_urls(raw), INPUTS, "Let's Learn English, Levels 1 and 2 (VOA Learning English)")
        print(f"pinned {n} files in {INPUTS}")
        return
    verify(raw)
    print("all inputs match their pins")


if __name__ == "__main__":
    main()
