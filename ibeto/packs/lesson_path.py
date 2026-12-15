"""Writes a course's lesson path into an open pack (schema.sql, format 2): chapter steps in order, readings
(`note`, `note_chunk`, `unit_note`) and activities (`activity`, `activity_item`) checked as they are written.

Shared by every course importer (francais_interactif.py, jpn101.py); the importer adds what is particular to its
source (pages, quotes, recordings).
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path


def squash(s: str) -> str:
    """Text as compared with a PDF page: apostrophe, quote and ellipsis styles unified, whitespace dropped,
    lower case (pdftotext splits and joins words unpredictably)."""
    s = s.replace("’", "'").replace("‘", "'").replace("ʼ", "'").replace("«", '"').replace("»", '"')
    s = s.replace("“", '"').replace("”", '"').replace("…", "...").replace("œ", "oe").replace("ﬁ", "fi")
    return re.sub(r"\s+", "", s).lower()


def pdf_page(pdf: Path, page: int) -> str:
    """The text of one PDF page (page index, from 1), as pdftotext -raw reads it."""
    return subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-raw", str(pdf), "-"],
                          capture_output=True, text=True, check=True).stdout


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

    def note(self, nid: str, unit: str, title: str, url: str, source: str, sections: list[tuple[str, str]]) -> None:
        """A reading (split into headed sections) linked to the chapter, then its step."""
        self.con.execute("INSERT INTO note VALUES (?,?,?,?)", (nid, title, url, source))
        self.con.executemany("INSERT INTO note_chunk VALUES (?,?,?,?)",
                             [(nid, i, h, b) for i, (h, b) in enumerate(sections)])
        self.con.execute("INSERT INTO unit_note VALUES (?,?)", (unit, nid))
        self.step(unit, "reading", note=nid)
