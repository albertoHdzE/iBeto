"""Let's Learn English, Level 1 (VOA Learning English, Voice of America): the English course, lessons 1-52 (all of Level 1).

Licence: public domain. The publisher's reuse page (TERMS_URL) says: "Learning English texts, MP3s, photos and videos
are in the public domain. You are allowed to reprint them for educational and commercial purposes, with credit to
learningenglish.voanews.com." News-agency material (AP, Reuters, AFP) is excluded on the same page; none is used.
The build reads that sentence from the pinned copy of the page and refuses to run without it.

Sources (registered in docs/content/SOURCES.md), pinned by SHA-256 in data/lle_inputs.json:
- the Level 1 lesson plans, one PDF for all 52 lessons (topics, goals, teaching notes, the conversation, key words
  with definitions, writing task), read page by page;
- each lesson's page (the conversation's text, a second copy the plan's text is checked against, and the link to
  the conversation's MP3);
- the conversation recordings.

The curated file data/lle_course.json holds what the source does not say outright: which plan pages hold which part,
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
from pathlib import Path

from ibeto.packs import inputs
from ibeto.packs.inputs import sha256
from ibeto.packs.lesson_path import LessonPath, pdf_page, quote_on, squashed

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
_MP3 = re.compile(r'https://voa-audio[^"\'\s]*\.voanews\.eu/[^"\'\s]+\.mp3')


def page_rel(n: int) -> str:
    return f"pages/l{n:02}.html"


def audio_rel(n: int) -> str:
    return f"aud/l{n:02}.mp3"


def read_page(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def conversation_mp3(page: str) -> str:
    """The lesson page's conversation recording: the page links exactly one MP3 (some pages also link its
    high-quality copy, <name>_hq.mp3; the standard one is taken, as the app re-encodes it to 32 kbit/s anyway)."""
    found = sorted({u.replace("_hq.mp3", ".mp3") for u in _MP3.findall(page)})
    if len(found) != 1:
        raise ValueError(f"expected one MP3 on the lesson page, found {found}")
    return found[0]


def input_urls(raw: Path) -> dict[str, str]:
    """Every input (path under `raw`) and where it comes from; the recordings are the ones the lesson pages link,
    so the pages must be present first (fetch does that)."""
    urls = {TERMS: TERMS_URL, PLANS: PLANS_URL}
    for n, url in LESSON_PAGES.items():
        urls[page_rel(n)] = url
        if (raw / page_rel(n)).exists():
            urls[audio_rel(n)] = conversation_mp3(read_page(raw / page_rel(n)))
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
GRAMMAR_REPEATS = 2  # a grammar word is blanked in at most this many sentences
BUILT_BY_IBETO = "(Exercise made by iBeto from the VOA conversation.)"


def curated() -> list[dict]:
    return json.loads(CURATED.read_text(encoding="utf-8"))["lessons"]


def unit_id(n: int) -> str:
    return f"lle-l{n:02}"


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


def fix_speakers(turns: list[tuple[str, str]], typos: list[list[str]], n: int) -> list[tuple[str, str]]:
    """The turns with whole speaker labels corrected ([as printed, corrected]): the page's short labels that a text
    replacement would also change elsewhere ("C" for Ms. Weaver, "A VO" for Anna's voice-over); each must be used."""
    names = dict(typos)
    if stale := [x for x in names if not any(sp == x for sp, _ in turns)]:
        raise ValueError(f"lesson {n}: speaker_typos not a speaker on the page: {stale}")
    return [(names.get(sp, sp), text) for sp, text in turns]


def conversation(page: str, speakers: list[str], end: str) -> list[tuple[str, str]]:
    """The lesson page's transcript of the recording as (speaker, text) turns: the text between the player and
    `end`, split on "<speaker>:" (or "<speaker>*:", a footnote mark, or "<speaker> (a stage direction):", which is
    dropped) for the lesson's speakers."""
    text = visible_text(page)
    start = text.index("Pop-out player") + len("Pop-out player")
    text = text[start:text.index(end, start)]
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
        self.pages: dict[int, str] = {}
        self.squashed: dict[int, tuple[str, str]] = {}

    def page(self, n: int) -> str:
        if n not in self.pages:
            self.pages[n] = pdf_page(self.raw / PLANS, n)
        return self.pages[n]

    def found(self, lesson: dict, quote: str) -> int:
        """The plan page (within the lesson's pages) that holds `quote` (lesson_path.quote_on); raises if none does."""
        first, last = lesson["plan"]
        for n in range(first, last + 1):
            if n not in self.squashed:
                self.squashed[n] = squashed(self.page(n))
            if quote_on(quote, self.squashed[n]):
                return n
        raise ValueError(f"lesson {lesson['n']}: not on plan pages {first}-{last}: {quote[:80]!r}")

    def reading(self, lesson: dict, nid: str, title: str, sections: list[dict]) -> None:
        pages = [self.found(lesson, line) for sec in sections for line in sec["lines"]]
        self.note(nid, unit_id(lesson["n"]), title, f"{PLANS_URL}#page={pages[0]}", "lle",
                  [(sec["heading"], "\n".join(sec["lines"])) for sec in sections])

    def checked_turns(self, lesson: dict) -> list[tuple[str, str]]:
        """The page's transcript, every sentence checked against the plan's copy of the conversation. The known
        differences (curated, both sides quoted) are checked too, and each must be used; so are the sentences the
        plan's copy leaves out (`page_only`, "speaker: sentence"; each must be on the page and not in the plan)."""
        turns = conversation(read_page(self.raw / page_rel(lesson["n"])), lesson["speakers"],
                             lesson["conversation_end"])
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
        for ord_, lesson in enumerate(curated(), start=1):
            self.lesson(ord_, lesson)

    def lesson(self, ord_: int, lesson: dict) -> None:
        n, unit = lesson["n"], unit_id(lesson["n"])
        self.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)",
                         (unit, ord_, lesson["level"], f"Lesson {n}: {lesson['title']} (preview)", "lle"))
        page_url = LESSON_PAGES[n]
        audio = self.recording(f"lle-l{n:02}-conversation", self.raw / audio_rel(n), self.audio_dir,
                               f"en/l{n:02}-conversation.m4a", inputs.pinned(INPUTS)[audio_rel(n)]["url"])
        turns = self.checked_turns(lesson)
        k = lesson["key_words_page"]
        words = key_words(self.page(k), *([self.page(k + 1)] if lesson.get("key_words_continue") else []))
        words = fix_key_word_typos(words, lesson.get("key_words_typos", []), n)
        self.con.executemany("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,'lle')",
                             [(unit, i, "Key Words", w, d) for i, (w, _, d) in enumerate(words)])
        role = lesson["role"]
        sents = [(sp, s) for sp, t in turns for s in sentences(t)]
        quiz: list[dict] = []

        self.reading(lesson, f"lle-l{n:02}-goals", f"Lesson {n}: {lesson['title']}", lesson["goals"])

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
            forms = word_forms(w)[1:] or [w]
            hit = next(((sp, s, g) for sp, s in sents if s not in used for f in forms
                        if (g := gap(s, f)) and (sp, g[0]) not in shown), None)
            if hit:
                sp, s, g = hit
                used.add(s)
                shown.add((sp, g[0]))
                items.append({"prompt": f"{sp}: {g[0]}", "answers": [g[1]], "reference": f"{sp}: {s}", "cues": d})
        self.activity(f"lle-l{n:02}-listen", unit, "listening", "Listen: the missing word",
                      "Listen to the conversation (the recording above). Type the word missing from each line. "
                      + BUILT_BY_IBETO, "exact", items, page_url, audio=audio)
        quiz += items[:2]

        # 2. the transcript, after the learner has listened
        self.note(f"lle-l{n:02}-conversation", unit, f"Conversation: {lesson['title']}", page_url, "lle",
                  [("Conversation", "\n".join(f"{sp}: {t}" for sp, t in turns))])

        # 3. key words: the word for its definition
        items = [{"prompt": f"({pos}) {d}" if pos else d, "answers": word_forms(w), "reference": w}
                 for w, pos, d in words]
        self.activity(f"lle-l{n:02}-words", unit, "vocabulary", "Key words",
                      "Type the key word for each definition. (Definitions: VOA.)", "exact", items,
                      f"{PLANS_URL}#page={lesson['key_words_page']}")
        quiz += items[-2:]

        # 4. grammar notes, the publisher's exercise if the lesson has one, then the grammar words
        self.reading(lesson, f"lle-l{n:02}-grammar-notes", f"Grammar and pronunciation: {lesson['title']}",
                     lesson["notes"])
        if c := lesson.get("contractions"):
            at = self.found(lesson, c["answers_line"])
            items = []
            for k, it in enumerate(c["items"], start=1):
                for q in (it["sentence"], f"Use {it['use']}", it["rest"], f"{k}. {it['answer']}"):
                    self.found(lesson, q)
                items.append({"prompt": f"{it['sentence']} (use {it['use']}) → ____ {it['rest']}",
                              "answers": [it["answer"]], "reference": f"{it['answer']} {it['rest']}"})
            self.activity(f"lle-l{n:02}-contractions", unit, "grammar", "Contractions with BE",
                          "Write the short form (contraction) of the pronoun and BE.", "exact", items,
                          f"{PLANS_URL}#page={at}")
            quiz += items[:2]
        items, seen, times = [], set(), dict.fromkeys(lesson["grammar"]["blanks"], 0)
        for sp, s in sents:
            for w in lesson["grammar"]["blanks"]:  # not in a sentence that is the word alone ("Great …")
                if times[w] < GRAMMAR_REPEATS and (g := gap(s, w)) and g[0] not in seen and re.search(
                        r"\w", g[0].replace("____", "")):
                    seen.add(g[0])
                    times[w] += 1
                    items.append({"prompt": f"{sp}: {g[0]}", "answers": [g[1]], "reference": f"{sp}: {s}"})
                    break
        self.activity(f"lle-l{n:02}-grammar", unit, "grammar", lesson["grammar"]["title"],
                      "Type the missing word. You can listen to the conversation again. " + BUILT_BY_IBETO, "exact",
                      items, page_url, audio=audio)
        quiz += items[:2]

        # 5. reply as the learner's character (not to lines the character says to herself: `reply_skip`)
        skip = lesson.get("reply_skip", [])
        if stale := [t for t in skip if (role, t) not in turns]:
            raise ValueError(f"lesson {n}: reply_skip is not a line of {role}: {stale}")
        items = [{"prompt": f"{turns[i - 1][0]}: {turns[i - 1][1]}\nYou are {role}. Reply.",
                  "reference": f"{role}: {t}", "cues": f"Compare with what {role} says in the conversation."}
                 for i, (sp, t) in enumerate(turns) if i and sp == role and turns[i - 1][0] != role and t not in skip]
        self.activity(f"lle-l{n:02}-reply", unit, "communication", f"Your turn: you are {role}",
                      f"Reply to each line as {role} would, in your own words. Then compare with the conversation. "
                      + BUILT_BY_IBETO, "self", items, page_url)

        # 6. writing
        w = lesson["writing"]
        at = min(self.found(lesson, cue) for cue in w["cues"])  # every cue checked; the link opens the first
        self.activity(f"lle-l{n:02}-writing", unit, "writing", "Writing", w["prompt"], "self",
                      [{"prompt": w["prompt"], "cues": " ".join(w["cues"])}], f"{PLANS_URL}#page={at}")

        self.activity(f"lle-l{n:02}-quiz", unit, "quiz", f"Quiz: lesson {n}",
                      "A short check: words and sentences from this lesson.", "exact", [dict(i) for i in quiz],
                      page_url)


def add_english_course(con: sqlite3.Connection, raw: Path, audio_dir: Path) -> dict:
    """The Let's Learn English pilot into `con` (inputs verified against the pins first). Returns counts."""
    verify(raw)
    con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", SOURCE)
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
        n = inputs.write_pins(raw, input_urls(raw), INPUTS, "Let's Learn English, Level 1 (VOA Learning English)")
        print(f"pinned {n} files in {INPUTS}")
        return
    verify(raw)
    print("all inputs match their pins")


if __name__ == "__main__":
    main()
