"""Read the first chapter's bilingual vocabulary tables from Français interactif."""

import hashlib
import sqlite3
from html.parser import HTMLParser
from pathlib import Path

PAGE = "https://laits.utexas.edu/fi/voc/01/"
TOPICS = ("salutations", "la salle de classe", "la date")


class VocabularyTables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.topic = ""
        self.cells = []
        self.cell = None
        self.is_header = False
        self.rows = {topic: [] for topic in TOPICS}
        self.has_license = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "a" and attr.get("rel") == "license":
            if attr.get("href", "").rstrip("/") in (
                "http://creativecommons.org/licenses/by/3.0",
                "https://creativecommons.org/licenses/by/3.0",
            ):
                self.has_license = True
        if tag == "table":
            self.topic = ""
        elif tag == "tr":
            self.cells = []
            self.is_header = False
        elif tag in ("th", "td"):
            self.cell = []
            self.is_header = self.is_header or tag == "th"
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.cells.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and len(self.cells) == 2:
            target, gloss = self.cells
            if self.is_header:
                self.topic = target
            elif self.topic in self.rows and target and gloss:
                # Start with complete forms. Alternants and fill-in-the-blank cues
                # need different quiz grading from a single course answer.
                if not any(mark in target for mark in ("...", "…", "(", "/", "?")):
                    self.rows[self.topic].append((target, gloss))
        elif tag == "table":
            self.topic = ""


def add_french_pilot(con: sqlite3.Connection, page: Path) -> int:
    raw = page.read_bytes()
    tables = VocabularyTables()
    tables.feed(raw.decode("utf-8"))
    tables.close()
    if not tables.has_license or not all(tables.rows.values()):
        raise ValueError("Expected the CC BY 3.0 chapter 1 page and its three vocabulary tables")
    con.execute(
        "INSERT INTO source VALUES (?,?,?,?,?,?)",
        ("fi", "Français interactif", "Karen Kelton, Nancy Guilloteau, Carl Blyth · "
         "COERLL, University of Texas at Austin", "CC BY 3.0", PAGE,
         "Selected chapter 1 vocabulary and its English glosses, grouped into three practice "
         "lessons. Licence: https://creativecommons.org/licenses/by/3.0/"),
    )
    con.execute("INSERT INTO meta VALUES ('source_sha256', ?)", (hashlib.sha256(raw).hexdigest(),))
    for index, topic in enumerate(TOPICS, start=1):
        unit = f"fi-{index:02}"
        con.execute("INSERT INTO unit VALUES (?, ?, 'Beginner', ?, 'fi')",
                    (unit, index, topic.capitalize()))
        con.executemany(
            "INSERT INTO unit_vocab VALUES (?, ?, ?, ?, ?, NULL, 'fi')",
            [(unit, i, topic, word, gloss) for i, (word, gloss) in enumerate(tables.rows[topic])],
        )
    return sum(map(len, tables.rows.values()))
