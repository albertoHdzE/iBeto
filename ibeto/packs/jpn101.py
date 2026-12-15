"""First Year Japanese I (JPN101), Yoko Sato, Mt Hood Community College (CC BY 4.0, title pages of both PDFs):
a one-chapter Japanese starter, labelled preview, built from the pinned textbook and worksheets PDFs.

Sources (registered in docs/content/SOURCES.md, pinned by SHA-256 in data/jpn101_inputs.json): the hiragana
worksheets #1, #2, #4, #8 and #10 (each pairs its hiragana words with "romaji (gloss)"), the worksheets' writing
rules (pp. 8-9: small letters, long vowels, particles, spaces, period, 私は田中です。) and the textbook's
roomaji long-sound rule (PDF page 17, printed 2-17). The curated file data/jpn101_course.json holds the pairs and
quotes; every quote, word and romaji is checked against its PDF page, and every pair against the worksheets'
romaji chart (kana_romaji below), before the pack is written. Photographs and illustrations are not used.

    python -m ibeto.packs.build ja --jpn101 ~/ibeto-data/raw/jpn101 --out ja.pack.sqlite --built YYYY-MM-DD
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from ibeto.packs.lesson_path import LessonPath, pdf_page, squash

DATA = Path(__file__).with_name("data")
INPUTS = DATA / "jpn101_inputs.json"
CURATED = DATA / "jpn101_course.json"
PDFS = {"textbook": "jpn101-textbook.pdf", "worksheets": "jpn101-worksheets.pdf"}

SOURCE = ("jpn101", "First Year Japanese I (JPN101): textbook and supplemental worksheets",
          "Yoko Sato · Mt Hood Community College", "CC BY 4.0",
          "https://www.mhcc.edu/_files/student-resources/open-educational-resource-textbook-japanese-jpn101.pdf",
          ("Preview: hiragana words from worksheets #1, #2, #4, #8 and #10 with their romaji and meanings, the "
           "writing rules for small letters, long vowels, particles, spaces and the period, and the roomaji "
           "long-sound rule, quoted from the textbook and worksheets. Adapted by iBeto for phone practice: English "
           "instructions, explicit accepted forms (both long-sound spellings the textbook allows), English "
           "translations of the three example sentences on worksheet page 9, and how to type the answers. "
           "Photographs and illustrations are not used. Licence: https://creativecommons.org/licenses/by/4.0/"))

# iBeto's own guidance (not from the source) on how the app reads Japanese answers: part of the instructions.
TYPING = ("Use the Japanese keyboard and convert to hiragana. Full- and half-width characters are read alike, "
          "spaces are ignored and a final 。 is optional; small letters (っ ゃ ゅ ょ), long vowels and the voicing "
          "marks (゛ ゜) must be as written, and katakana is not accepted where hiragana is asked.")

# The worksheets' Roomaji/Hiragana chart (p. 5), as the checker of the curated pairs.
_ROWS = {
    "": "あいうえお", "k": "かきくけこ", "g": "がぎぐげご", "s": "さしすせそ", "z": "ざじずぜぞ", "t": "たちつてと",
    "d": "だぢづでど", "n": "なにぬねの", "h": "はひふへほ", "b": "ばびぶべぼ", "p": "ぱぴぷぺぽ", "m": "まみむめも",
    "r": "らりるれろ",
}
KANA: dict[str, str] = {}
for c, row in _ROWS.items():
    for v, k in zip("aiueo", row, strict=True):
        KANA[k] = c + v
KANA.update({"し": "shi", "ち": "chi", "つ": "tsu", "じ": "ji", "ぢ": "ji", "づ": "zu", "ふ": "hu",
             "や": "ya", "ゆ": "yu", "よ": "yo", "わ": "wa", "を": "o", "ん": "n"})
_SMALL = {"ゃ": "a", "ゅ": "u", "ょ": "o"}


def kana_romaji(kana: str) -> str:
    """Hiragana word -> roomaji as the worksheets write it: chart spellings (shi, chi, tsu, ji, hu), small
    っ doubles the next consonant, ゃゅょ combine (kyo, sha, cha, ja), long vowels doubled (おう -> oo, えい -> ee)."""
    out: list[str] = []
    i, double = 0, False
    while i < len(kana):
        k = kana[i]
        if k == "っ":
            double = True
            i += 1
            continue
        r = KANA[k]
        if i + 1 < len(kana) and kana[i + 1] in _SMALL:  # き+ょ -> kyo, し+ゃ -> sha, ち+ゃ -> cha, じ+ょ -> jo
            r = (r[:-1] if r in ("shi", "chi", "ji") else r[:-1] + "y") + _SMALL[kana[i + 1]]
            i += 1
        if double:
            r = ("t" if r.startswith("ch") else r[0]) + r
            double = False
        if out and ((k == "う" and out[-1].endswith("o")) or (k == "い" and out[-1].endswith("e"))):
            r = out[-1][-1]
        out.append(r)
        i += 1
    return "".join(out)


def romaji_forms(romaji: str) -> list[str]:
    """The textbook's two spellings of a long sound (2-17): doubled (oo) and macron (ō)."""
    macron = romaji
    for v, m in zip("aiueo", "āīūēō", strict=True):
        macron = macron.replace(v + v, m)
    return [romaji] if macron == romaji else [romaji, macron]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(raw: Path) -> None:
    pinned = json.loads(INPUTS.read_text(encoding="utf-8"))["files"]
    bad = [n for n, p in pinned.items() if not (raw / n).exists() or sha256(raw / n) != p["sha256"]]
    if bad:
        raise SystemExit(f"JPN101 inputs missing or changed since pinned: {bad}. Review before re-pinning.")


class Starter(LessonPath):
    def __init__(self, con: sqlite3.Connection, raw: Path):
        super().__init__(con, "jpn101")
        self.raw = raw
        self.pages: dict[tuple[str, int], str] = {}

    def quoted(self, pdf: str, page: int, quote: str, where: str) -> None:
        key = (pdf, page)
        if key not in self.pages:
            self.pages[key] = squash(pdf_page(self.raw / PDFS[pdf], page))
        if squash(quote) not in self.pages[key]:
            raise ValueError(f"{where}: not on {pdf} page {page}: {quote[:80]!r}")

    def build(self) -> None:
        cur = json.loads(CURATED.read_text(encoding="utf-8"))
        u = cur["unit"]
        unit = u["id"]
        self.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)", (unit, 1, u["level"], u["title"], "jpn101"))
        url = SOURCE[4]
        ws_url = json.loads(INPUTS.read_text(encoding="utf-8"))["files"][PDFS["worksheets"]]["url"]
        for n in cur["notes"]:
            secs = []
            for sec in n["sections"]:
                for line in sec["lines"]:
                    self.quoted(n["pdf"], sec["page"], line, n["id"])
                secs.append((sec["heading"], "\n".join(sec["lines"])))
            self.note(n["id"], unit, n["title"], (ws_url if n["pdf"] == "worksheets" else url) + f"#page={n['sections'][0]['page']}",
                      "jpn101", secs)
        quiz: list[dict] = []
        ord_ = 0
        for ws in cur["words"]:
            reads, writes = [], []
            for kana, romaji, gloss in ws["pairs"]:
                where = f"{ws['worksheet']} {kana}"
                if kana_romaji(kana) != romaji:
                    raise ValueError(f"{where}: {kana} reads {kana_romaji(kana)!r}, the curated romaji is {romaji!r}")
                self.quoted("worksheets", ws["page"], f"{romaji} ({gloss})", where)
                self.con.execute("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,'jpn101')",
                                 (unit, ord_, ws["worksheet"], kana, gloss))
                ord_ += 1
                writes.append({"prompt": f"Hiragana for: {romaji} ({gloss})", "answers": [kana],
                               "reference": f"{kana} · {romaji} ({gloss})"})
                # Q1's words are on the page in hiragana (the single-letter e (drawing) only in Q2)
                if len(kana) > 1:
                    self.quoted("worksheets", ws["page"], kana, where)
                    reads.append({"prompt": f"Romaji for: {kana}", "answers": romaji_forms(romaji),
                                  "reference": f"{romaji} ({gloss})"})
            self.activity(f"jpn-01-ws{ws['worksheet'][1:].split('.')[0]}", unit, "vocabulary",
                          f"{ws['worksheet']}: read and write",
                          "First read each hiragana word: type it in romaji (a long sound doubled, oo, or with a "
                          "macron, ō). Then write each romaji word in hiragana. " + TYPING,
                          "exact", reads + writes, f"worksheets p. {ws['page']}, {ws['worksheet']}, questions 1-2")
            quiz += [reads[0], writes[-1]]
        items = []
        for s in cur["sentences"]:
            self.quoted("worksheets", s["page"], s["kana"], "sentence")
            self.quoted("worksheets", s["page"], s.get("quote", s["romaji"]), "sentence")
            # hiragana only: the kanji form is the reading item's prompt, never an accepted answer here (the
            # build-4 pack accepted 私は田中です。 for "Write in hiragana"; the checker now says 'script')
            ref = s["kana"] + (f" (with kanji: {s['kanji']})" if s.get("kanji") else "")
            items.append({"prompt": f"Write in hiragana: {s['romaji']} ({s['english']})",
                          "answers": [s["kana"].replace(" ", "")], "reference": ref})
            if s.get("kanji"):  # kanji with its reading (worksheets p. 9 gives both forms of the sentence)
                items.append({"prompt": f"Read the kanji: {s['kanji']} Type the sentence in hiragana.",
                              "answers": [s["kana"].replace(" ", "")], "reference": f"{s['kana']} ({s['romaji']})"})
        self.activity("jpn-01-sentences", unit, "grammar", "Particles は, へ, を and the period",
                      "Write each sentence in hiragana. The particles wa, e, o are written は, へ, を. A space after a "
                      "particle and the final 。 are optional. (English translations of the page 9 examples: iBeto.)",
                      "exact", items, "worksheets pp. 9 and 55")
        quiz += items[:2]
        self.activity("jpn-01-quiz", unit, "quiz", "Quiz: hiragana preview",
                      "A short check: words and sentences from this chapter.", "exact", [dict(i) for i in quiz],
                      "worksheets pp. 37-55")


def add_japanese_starter(con: sqlite3.Connection, raw: Path) -> dict:
    """The JPN101 starter into `con` (inputs verified against the pins first). Returns counts."""
    verify(raw)
    con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", SOURCE)
    con.execute("INSERT INTO meta VALUES ('source_sha256', ?)", (sha256(INPUTS),))
    con.execute("INSERT INTO meta VALUES ('preview', '1')")
    Starter(con, raw).build()
    count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return {"units": count("unit"), "words": count("unit_vocab"), "activities": count("activity"),
            "items": count("activity_item"), "notes": count("note"), "problems": []}
