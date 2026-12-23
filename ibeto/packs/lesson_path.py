"""Writes a course's lesson path into an open pack (schema.sql, format 2): chapter steps in order, readings
(`note`, `note_chunk`, `unit_note`) and activities (`activity`, `activity_item`) checked as they are written.

Shared by every course importer (francais_interactif.py, jpn101.py); the importer adds what is particular to its
source (pages, quotes, recordings).
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
import subprocess
from pathlib import Path

from ibeto.packs.inputs import sha256


def read_html(path: Path) -> str:
    """The page's text in its declared charset (Tex pages are ISO-8859-1, the FI site UTF-8)."""
    raw = path.read_bytes()
    m = re.search(rb'charset=["\']?([-\w]+)', raw[:3000])
    enc = m.group(1).decode().lower() if m else "utf-8"
    return raw.decode("cp1252" if enc in ("iso-8859-1", "latin-1") else enc, errors="strict")


_BLOCK = re.compile(r"<(?:br|/?p|/?div|/?td|/?th|/?tr|/?li|/?ul|/?table|/?h\d|/?center)\b[^>]*>", re.IGNORECASE)


def clean(fragment: str) -> str:
    """Visible text of an HTML fragment, whitespace collapsed. Block tags separate words; inline tags (a stressed
    syllable in <span>, a bold form) do not: "cathé<span>DRALE</span>" stays one word."""
    fragment = _BLOCK.sub(" ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def squash(s: str) -> str:
    """Text as compared with a PDF page: apostrophe, quote and ellipsis styles unified, whitespace dropped,
    lower case (pdftotext splits and joins words unpredictably)."""
    s = s.replace("’", "'").replace("‘", "'").replace("ʼ", "'").replace("«", '"').replace("»", '"')
    s = s.replace("“", '"').replace("”", '"').replace("…", "...").replace("œ", "oe").replace("ﬁ", "fi").replace("ﬂ", "fl")
    s = s.replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    return re.sub(r"\s+", "", s).lower()


def squashed(text: str) -> tuple[str, str]:
    """A PDF page's text for quote_on: squashed as printed, and with its hyphens dropped."""
    t = squash(text)
    return t, t.replace("-", "")


def quote_on(quote: str, page: tuple[str, str]) -> bool:
    """Is `quote` on the page (`squashed(text)`)? PDF text breaks words across lines with a hyphen ("sur-\nprised",
    "ex-\nchange") among real ones ("baby-\nsitter", "Co-Workers"), so a quote that does not match as printed is
    compared with the hyphens dropped from both."""
    q = squash(quote)
    return q in page[0] or q.replace("-", "") in page[1]


def pdf_page(pdf: Path, page: int, raw: bool = True) -> str:
    """The text of one PDF page (page index, from 1), as pdftotext reads it. raw (the course builders' mode) keeps the
    file's own order but can glue the words of a tightly set line together; raw=False does not."""
    return subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), *(["-raw"] if raw else []), str(pdf), "-"],
                          capture_output=True, text=True, check=True).stdout


def pdf_pages(pdf: Path) -> int:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    return int(re.search(r"^Pages:\s+(\d+)", info, re.MULTILINE)[1])


def pdf_page_sizes(pdf: Path) -> list[tuple[float, float]]:
    """(width, height) of every page as it is shown: visible part only, turned pages turned."""
    info = subprocess.run(["pdfinfo", "-f", "1", "-l", str(pdf_pages(pdf)), str(pdf)], capture_output=True, text=True, check=True).stdout
    sizes = re.findall(r"^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+)", info, re.MULTILINE)
    turned = re.findall(r"^Page\s+\d+ rot:\s+(\d+)", info, re.MULTILINE)
    return [(float(h), float(w)) if int(r) % 180 else (float(w), float(h)) for (w, h), r in zip(sizes, turned, strict=True)]


def pdf_page_png(pdf: Path, page: int, long_side: int = 2000) -> bytes:
    """A picture of one page (page index, from 1), `long_side` pixels on its longer side (for a turned page, pdftoppm
    would take a width as its height)."""
    return subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-cropbox", "-scale-to", str(long_side),
                           "-png", str(pdf)], capture_output=True, check=True).stdout


def encode_audio(src: Path, dest: Path) -> None:
    """32 kbit/s mono AAC (speech), deterministic for a given ffmpeg build (bitexact, no metadata)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-map_metadata", "-1", "-ac", "1", "-ar", "22050",
                    "-c:a", "aac", "-b:a", "32k", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                    "-movflags", "+faststart", str(dest)], check=True)


class LessonPath:
    def __init__(self, con: sqlite3.Connection, source: str):
        self.con, self.source = con, source
        self.steps: dict[str, int] = {}

    def step(self, unit: str, kind: str, note: str | None = None, activity: str | None = None) -> None:
        n = self.steps.get(unit, 0)
        self.steps[unit] = n + 1
        self.con.execute("INSERT INTO step VALUES (?,?,?,?,?,1)", (unit, n, kind, note, activity))

    def activity(self, aid: str, unit: str, kind: str, title: str, instructions: str, grading: str,
                 items: list[dict], source_ref: str, source: str | None = None, audio: str | None = None) -> str:
        """An activity and its items, then its step. Every graded item needs an accepted answer (choice: one of
        its choices); every open item a reference response or cues."""
        if not items:
            raise ValueError(f"{aid}: no items")
        self.con.execute("INSERT INTO activity VALUES (?,?,?,?,?,?,?,?,?)",
                         (aid, unit, kind, title, instructions, grading, audio, source_ref, source or self.source))
        for i, it in enumerate(items):
            g = it.get("grading", grading)
            answers = it.get("answers", [])
            if g in ("exact", "choice") and not answers:
                raise ValueError(f"{aid} item {i}: no accepted answer")
            if g == "choice" and not set(answers) <= set(it["choices"]):
                raise ValueError(f"{aid} item {i}: answer not among the choices")
            if g == "self" and not (it.get("reference") or it.get("cues")):
                raise ValueError(f"{aid} item {i}: an open item needs a reference response or cues")
            self.con.execute("INSERT INTO activity_item VALUES (?,?,?,?,?,?,?,?)", (
                aid, i, it["prompt"], json.dumps(answers, ensure_ascii=False),
                json.dumps(it["choices"], ensure_ascii=False) if it.get("choices") else None,
                it.get("reference"), it.get("cues"), it.get("audio")))
        self.step(unit, kind, activity=aid)
        return aid

    def recording(self, aid: str, src: Path, audio_dir: Path, file: str, url: str, source: str | None = None) -> str:
        """A publisher's recording `src`, encoded to `audio_dir/file` (shipped next to the pack), as an `audio`
        row; once per id."""
        if self.con.execute("SELECT 1 FROM audio WHERE id = ?", (aid,)).fetchone():
            return aid
        out = audio_dir / file
        encode_audio(src, out)
        self.con.execute("INSERT INTO audio VALUES (?,?,?,?,?,?)",
                         (aid, file, out.stat().st_size, sha256(out), url, source or self.source))
        return aid

    def note(self, nid: str, unit: str, title: str, url: str, source: str, sections: list[tuple[str, str]]) -> None:
        """A reading (split into headed sections) linked to the chapter, then its step."""
        self.con.execute("INSERT INTO note VALUES (?,?,?,?)", (nid, title, url, source))
        self.con.executemany("INSERT INTO note_chunk VALUES (?,?,?,?)",
                             [(nid, i, h, b) for i, (h, b) in enumerate(sections)])
        self.con.execute("INSERT INTO unit_note VALUES (?,?)", (unit, nid))
        self.step(unit, "reading", note=nid)


LEGACY = Path(__file__).with_name("data") / "step_legacy.json"


def add_step_legacy(con: sqlite3.Connection, course: str) -> int:
    """The step positions of the last build that keyed progress by position (data/step_legacy.json) for
    `course`, as step_legacy rows. Every legacy step must still be a step of the same chapter in this pack: a
    removed step would silently lose the learner's progress, so it raises instead."""
    data = json.loads(LEGACY.read_text(encoding="utf-8"))
    keys = {(u, k) for u, k in con.execute("SELECT unit_id, coalesce(activity_id, note_id) FROM step")}
    rows = [(unit, data["build"], ord_, key) for unit, steps in data.get(course, {}).items()
            for ord_, key in enumerate(steps)]
    if gone := [(u, k) for u, _, _, k in rows if (u, k) not in keys]:
        raise ValueError(f"{course}: steps of {data['build']} missing from this pack: {gone[:5]}")
    con.executemany("INSERT INTO step_legacy VALUES (?,?,?,?)", rows)
    return len(rows)

