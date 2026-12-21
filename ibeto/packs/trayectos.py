"""Trayectos (Zapata; COERLL / Texas A&M), Volume 1 *Mi vida en la universidad*, 2023: the Spanish Level 1 course.

Licence: CC BY-SA 4.0. The Vol. 1 PDF says so on p. iii, and every page of the site has it in its footer
(`rel="license"`): the home page, the online module pages and the Práctica individual pages. The build refuses to
run if the pinned home page or any pinned page no longer carries that statement (`check_licence`). Registered in
docs/content/SOURCES.md; the check is in docs/research/spanish_source_check_2026-12-19.md.

Inputs (data/tr_inputs.json, pinned by SHA-256, the French importer's pattern):

- the Vol. 1 PDF: page ranges per section, and the check that every quoted passage is printed on its page;
- the online module pages (trayectosoer.org/v1/modN/<section>/): dialogues with speakers, the Spanish–English
  vocabulary tables, grammar notes, and the publisher's MP3s they play (the book's "Audio link: bit.ly/AudioNN"
  short links resolve to these pages: SHORT_LINKS);
- the Práctica individual pages (trayectos.coerll.utexas.edu/?p=NNNN, the book's bit.ly/PracticaIndividualNN):
  publisher-keyed H5P sets (ibeto/packs/h5p.py), and the recordings of their Dictation sets.

Not used: images, YouTube and Vimeo videos, H5P sets built on images or video, and the links to *Spanish Grammar
in Context* (CC BY-NC-SA; never followed, and a note paragraph that only points there is dropped). Sections that
are culture readings, pair work without a key, or the module's self-check list are not imported (SKIPPED).

    python -m ibeto.packs.trayectos fetch --raw ~/ibeto-data/raw/tr    # download + verify pins
    python -m ibeto.packs.trayectos pin --raw ~/ibeto-data/raw/tr      # (re)write the pins
    python -m ibeto.packs.trayectos links                               # re-resolve the bit.ly links
    python -m ibeto.packs.trayectos survey --raw ~/ibeto-data/raw/tr   # per-section counts and PDF check
    python -m ibeto.packs.trayectos batch N --raw ~/ibeto-data/raw/tr --out FILE.json   # module N as parsed

The course (Course, Section) is written from the curated files data/tr_course/modN.json, iBeto's adaptation:
    python -m ibeto.packs.build es --tr ~/ibeto-data/raw/tr --audio DIR --out es.pack.sqlite
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sqlite3
import subprocess
import urllib.parse
import urllib.request
from itertools import pairwise
from pathlib import Path

from ibeto.packs import h5p, inputs
from ibeto.packs.francais_interactif import merge_row_items, row_items
from ibeto.packs.inputs import sha256
from ibeto.packs.lesson_path import LessonPath, clean, quote_on, read_html, squashed
from ibeto.packs.lesson_path import pdf_page as _pdf_page

SITE = "https://trayectosoer.org"
UPLOADS = "https://trayectos.coerll.utexas.edu/wp-content/uploads"  # the MP3s and the H5P content stay here
PRACTICA = "https://trayectos.coerll.utexas.edu/?p="
PDF = "Trayectos_Vol1-2023.pdf"
PDF_URL = f"{SITE}/wp-content/uploads/{PDF}"
PDF_OFFSET = 28  # PDF page = printed page + 28 (front matter i-xxviii)
LICENCE = "creativecommons.org/licenses/by-sa/4.0"
SGIC = "spanishintexas.org"  # Spanish Grammar in Context: CC BY-NC-SA, excluded
DATA = Path(__file__).with_name("data")
INPUTS = DATA / "tr_inputs.json"
CURATED = DATA / "tr_course"  # iBeto's adaptation, one file per module (modN.json)
BYSA4 = "https://creativecommons.org/licenses/by-sa/4.0/"
AUTHORS = "Gabriela C. Zapata et al. · COERLL (University of Texas at Austin) / Texas A&M University"
# The parts of Trayectos a pack row can come from; `changes` is written from what the build actually adapts (credits()).
SOURCES = {
    "tr-book": ("Trayectos, Volume 1: Mi vida en la universidad (2023): textbook", AUTHORS, "CC BY-SA 4.0 (p. iii)",
                PDF_URL, ""),
    "tr-site": ("Trayectos online edition: module pages and their recordings", AUTHORS, "CC BY-SA 4.0 (page footer)",
                f"{SITE}/v1/", ""),
    "tr-practica": ("Trayectos Práctica individual: self-correcting sets", AUTHORS,
                    "CC BY-SA 4.0 (page footer; the sets' H5P metadata states no licence)", f"{PRACTICA}1552", ""),
}


# Sections in book order: online slug, title as printed, first and last printed page (a section may start on the
# page the previous one ends), Práctica individual page ids.
MODULES = {
    0: ("Módulo introductorio: Interacciones", [
        ("introduccion-comunicativa", "Introducción comunicativa: A conocernos", 2, 4, [1552]),
        ("hablemos-mas", "Hablemos más: Saludamos", 4, 8, [1565]),
        ("gramatica-estructura-1", "Hablemos de gramática: Subject pronouns and the present tense of the verb ser",
         9, 13, [1637]),
        ("y-despues-uso-forma-y-cultura", "Y después… Uso, forma y cultura: ¡Hola! ¿Cómo estás?", 13, 14, []),
        ("mas-comunicacion", "Más comunicación: “Hay” y los números del 0 al 30", 14, 18, [1641]),
        ("gramatica-estructura-2", "Hablemos de gramática: Question Words", 18, 23, [1646]),
        ("el-alfabeto-espanol", "El alfabeto español", 23, 26, [1648]),
        ("las-expresiones-de-la-clase", "Más comunicación: Las expresiones de la clase", 30, 32, [1650]),
        ("para-terminar-a-escuchar", "Para terminar… ¡A escuchar!", 32, 33, []),
    ]),
    1: ("Módulo 1: Somos estudiantes universitarios", [
        ("introduccion-comunicativa", "Introducción comunicativa: Compañeras de cuarto", 39, 40, [1819]),
        ("hablemos-mas", "Hablemos más: Las clases en la universidad", 40, 46, [1821]),
        ("gramatica-estructura-1",
         "Hablemos de gramática: Gender, Number, and Definite and Indefinite Articles", 46, 53, [1883]),
        ("uso-forma-y-cultura",
         "Y después… Uso, forma y cultura: Los materiales de estudio/Los útiles escolares", 53, 55, []),
        ("hablemos-de-cultura", "Hablemos de cultura: México", 55, 58, [1826]),
        ("hablemos-de-gramatica-estructura-2",
         "Hablemos de gramática: Los verbos en presente (present tense of regular “-ar” verbs)", 58, 66, [1828]),
        ("mas-comunicacion-cuando-la-hora-y-los-dias-de-la-semana",
         "Más comunicación: ¿Cuándo? La hora y los días de la semana", 66, 73, [1885]),
        ("para-terminar-cartelera", "Para terminar… Cartelera", 79, 81, [1887]),
        ("para-terminar-lectura", "Para terminar… Lectura: Cursos de español", 81, 83, [1992]),
    ]),
    2: ("Módulo 2: Mi vida fuera de la universidad: Mi familia", [
        ("modulo-2-mi-vida-fuera-de-la-universidad-mi-familia", "Introducción comunicativa: La familia de Mariana",
         92, 93, []),
        ("hablemos-mas", "Hablemos más: La familia", 94, 98, [2126]),
        ("hablemos-de-gramatica-estructura-1",
         "Hablemos de gramática: Expressing Possession and Using Adjectives", 98, 104, [2131]),
        ("y-despues-uso-forma-y-cultura", "Y después… Uso, forma y cultura: El Día de la Madre", 105, 108, []),
        ("mas-comunicacion", "Más comunicación: Las nacionalidades", 108, 112, [2133]),
        ("hablemos-de-gramatica-estructura-2",
         "Hablemos de gramática: Present tense of “-er” and “-ir” verbs", 112, 117, [2137]),
        ("hablemos-de-cultura-colombia", "Hablemos de cultura: Colombia", 118, 121, [2139]),
        ("mas-comunicacion-los-numeros-30-a-100", "Más comunicación: Los números 30 a 100", 121, 124, [2141]),
        ("para-terminar-cartelera", "Para terminar… Cartelera: La familia perfecta (México)", 132, 134, [2143]),
        ("para-terminar-lectura", "Para terminar… Lectura: Ser indígena, ser mujer", 134, 138, [2145]),
    ]),
    3: ("Módulo 3: Mi vida fuera de la universidad: Mi hogar", [
        ("introduccion-comunicativa", "Introducción comunicativa: Busco un apartamento", 146, 147, [2147]),
        ("hablemos-mas", "Hablemos más: Las casas", 147, 155, [2149]),
        ("y-despues", "Y después… Uso, forma y cultura: Las casas ecológicas", 155, 159, []),
        ("mas-comunicacion", "Más comunicación: Las tareas de la casa", 159, 163, [2154]),
        ("hablemos-de-gramatica-estructura-1",
         "Hablemos de gramática: El verbo “gustar” + infinitive & “gustar” + noun", 163, 169, [2156]),
        ("mas-comunicacion-2", "Más comunicación: Los números de 100 a 1.000.000", 175, 181, [2160]),
        ("hablemos-de-cultura-espana", "Hablemos de cultura: España", 181, 186, [2162]),
        ("hablemos-de-gramatica-estructura-2", "Hablemos de gramática: Irregular verbs in the “yo” form",
         186, 191, [2164]),
        ("mas-comunicacion-3", "Más comunicación: Expresiones con el verbo “tener”", 191, 194, [2166]),
        ("para-terminar", "Para terminar… Cartelera: Una tesis como una casa (Argentina)", 194, 197, []),
    ]),
}
SKIPPED = {
    "mod0/hablemos-de-cultura-el-espanol-y-sus-protagonistas": "culture reading with images and videos",
    "mod0/para-terminar-lectura": "reading built on a third-party text and images",
    "mod0/para-terminar-conversemos": "pair work, no key",
    "mod0/antes-de-partir": "the module's self-check list",
    "mod1/trayectos-hispanos-educadores": "culture task built on Wikipedia pages, videos and third-party books",
    "mod1/para-terminar-conversemos": "pair work, no key",
    "mod1/antes-de-partir-proyecto-digital": "digital project, no key",
    "mod1/antes-de-partir": "the module's self-check list",
    "mod2/trayectos-hispanos-visiones-artisticas-de-la-familia":
        "culture task built on third-party artworks, books, videos and Wikipedia pages",
    "mod2/para-terminar-conversemos": "pair work, no key",
    "mod2/para-proyecto-digital": "digital project, no key",
    "mod2/antes-de-partir": "the module's self-check list",
    "mod3/trayectos-hispanos-el-activismo-en-los-espacios-urbanos":
        "culture task built on third-party murals, videos and Wikipedia pages",
    "mod3/para-terminar-conversemos": "pair work, no key",
    "mod3/para-terminar-proyecto-digital": "digital project, no key",
    "mod3/antes-de-partir": "the module's self-check list",
}
# The book's short links, resolved 2026-12-19 (`links` re-resolves them and fails on any change).
SHORT_LINKS = {
    "Audio01Trayectos": f"{SITE}/v1/mod0/introduccion-comunicativa/",
    "Audio02Trayectos": f"{SITE}/v1/mod0/hablemos-mas/",
    "Audio03Trayectos": f"{SITE}/v1/mod0/mas-comunicacion/#1",
    "Audio04Trayectos": f"{SITE}/v1/mod0/el-alfabeto-espanol/",
    "Audio05Trayectos": f"{SITE}/v1/mod0/las-expresiones-de-la-clase/",
    "Audio06Trayectos": f"{SITE}/v1/mod0/para-terminar-a-escuchar/",
    **{f"PracticaIndividual0{k}": f"{PRACTICA}{p}"
       for k, p in enumerate([1552, 1565, 1637, 1641, 1646, 1648, 1650], 1)},
    # Module 1 numbers its links per module (book p. 39-82).
    "Audio1-1Trayectos": f"{SITE}/v1/mod1/introduccion-comunicativa/",
    "Audio1-2Trayectos": f"{SITE}/v1/mod1/hablemos-mas/",
    "Audio1-3Trayectos": f"{SITE}/v1/mod1/hablemos-de-gramatica-estructura-2/",
    "Audio1-4Trayectos": f"{SITE}/v1/mod1/mas-comunicacion-cuando-la-hora-y-los-dias-de-la-semana/",
    **{f"PracticaIndividual1-{k}": f"{PRACTICA}{p}"
       for k, p in enumerate([1819, 1821, 1883, 1826, 1828, 1885, 1887, 1992], 1)},
    # Module 2 (book p. 92-138); its first section's slug is the module title.
    "Audio2-1Trayectos": f"{SITE}/v1/mod2/modulo-2-mi-vida-fuera-de-la-universidad-mi-familia/",
    "Audio2-2Trayectos": f"{SITE}/v1/mod2/hablemos-mas/",
    "Audio2-3Trayectos": f"{SITE}/v1/mod2/hablemos-de-gramatica-estructura-1/",
    "Audio2-4Trayectos": f"{SITE}/v1/mod2/hablemos-de-gramatica-estructura-2/",
    "Audio2-5Trayectos": f"{SITE}/v1/mod2/mas-comunicacion-los-numeros-30-a-100/",
    **{f"PracticaIndividual2-{k}": f"{PRACTICA}{p}"
       for k, p in enumerate([2126, 2131, 2133, 2137, 2139, 2141, 2143, 2145], 1)},
    # Module 3 (book p. 146-197). Audio3-2Trayectos (p. 150, Actividad 3-3) is a Spanish Proficiency Exercises
    # video on laits.utexas.edu, outside Trayectos; it is not an input (Actividad 3-3 is not shown).
    "Audio3-1Trayectos": f"{SITE}/v1/mod3/hablemos-mas/",
    "Audio3-2Trayectos": "https://www.laits.utexas.edu/spe/vid/adv07d.html",
    "Audio3-3Trayectos": f"{SITE}/v1/mod3/mas-comunicacion/",
    "Audio3-4Trayectos": f"{SITE}/v1/mod3/hablemos-de-gramatica-estructura-1/",
    "Audio3-5Trayectos": f"{SITE}/v1/mod3/mas-comunicacion-2/",
    "Audio3-6Trayectos": f"{SITE}/v1/mod3/mas-comunicacion-3/",
    **{f"PracticaIndividual3-{k}": f"{PRACTICA}{p}"
       for k, p in enumerate([2147, 2149, 2154, 2156, 2160, 2162, 2164, 2166], 1)},
}


def section_rel(module: int, slug: str) -> str:
    return f"v1/mod{module}/{slug}.html"


def practica_rel(pid: int) -> str:
    return f"practica/{pid}.html"


# --- inputs ------------------------------------------------------------------------------------------------

def _mp3s(page: str) -> list[str]:
    """The publisher MP3 names a page plays, in page order (no duplicates)."""
    out = []
    for name in re.findall(r'<source src="' + re.escape(UPLOADS) + r'/([^"/]+\.mp3)"', page):
        if name not in out:
            out.append(name)
    return out


def _h5p_files(page: str) -> list[str]:
    """The recordings of the page's Dictation sets, as content/<id>/<path> (images are never pinned)."""
    out = []
    for c in h5p.contents(page):
        if c["library"] == "H5P.Dictation":
            out += [f"content/{c['id'].removeprefix('cid-')}/{s['sample']}" for s in h5p.dictation(c["params"])]
    return out


def h5p_base(page: str) -> str:
    """Where the page's H5P content files are served from (H5PIntegration.url, site-relative)."""
    url = h5p.integration(page)["url"].rstrip("/")
    return url if url.startswith("http") else "https://trayectos.coerll.utexas.edu" + url


def input_urls(raw: Path) -> dict[str, str]:
    """Every input file (path under `raw`) and where it comes from. The page list is fixed; the recordings are
    the ones the pages play, so the pages must be present first (fetch does that)."""
    urls = {"home.html": f"{SITE}/", PDF: PDF_URL}
    for m, (_, sections) in MODULES.items():
        for slug, _, _, _, pids in sections:
            urls[section_rel(m, slug)] = f"{SITE}/v1/mod{m}/{slug}/"
            urls |= {practica_rel(p): f"{PRACTICA}{p}" for p in pids}
    for rel in list(urls):
        p = raw / rel
        if not p.exists() or not rel.endswith(".html") or rel == "home.html":
            continue
        page = read_html(p)
        for name in _mp3s(page):
            urls[f"audio/{name}"] = f"{UPLOADS}/{urllib.parse.quote(name)}"
        if rel.startswith("practica/"):
            base = h5p_base(page)
            for f in _h5p_files(page):
                urls[f"h5p/{f}"] = f"{base}/{f}"
    return dict(sorted(urls.items()))


def fetch(raw: Path) -> int:
    """Download missing inputs (pages first, then what they play). Returns the number downloaded."""
    return sum(inputs.fetch(raw, input_urls(raw), {"User-Agent": "Mozilla/5.0"}) for _ in range(2))


def check_licence(raw: Path) -> None:
    """Every pinned page (home, module pages, Práctica individual pages) still states CC BY-SA 4.0."""
    bad = [rel for rel in inputs.pinned(INPUTS) if rel.endswith(".html") and LICENCE not in read_html(raw / rel)]
    if bad:
        raise SystemExit(f"{len(bad)} pinned pages no longer state CC BY-SA 4.0, e.g. {bad[:3]}")


def verify(raw: Path) -> None:
    """Every pinned input present with its SHA-256, no input the pages link to left unpinned, and the licence."""
    inputs.verify(raw, INPUTS, input_urls(raw))
    check_licence(raw)


def write_pins(raw: Path) -> int:
    return inputs.write_pins(raw, input_urls(raw), INPUTS, "Trayectos Vol. 1 (COERLL / Texas A&M), CC BY-SA 4.0")


def resolve_links() -> dict[str, str]:
    """Where each bit.ly short link points now (one hop, not followed)."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    out = {}
    for short in SHORT_LINKS:
        try:
            opener.open(urllib.request.Request(f"https://bit.ly/{short}", headers={"User-Agent": "Mozilla/5.0"}))
            out[short] = ""
        except urllib.error.HTTPError as e:
            out[short] = e.headers.get("Location", "")
    return out


# --- section pages -----------------------------------------------------------------------------------------

_BUBBLE = re.compile(r"<div class='bubble_(?:left|right)'><div class='speaker'>(.*?)</div><div class='dialogue_text'>"
                     r"(.*?)</div></div>", re.DOTALL)
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.DOTALL)
_CELL = re.compile(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", re.DOTALL)
_AUDIO = re.compile(r'<source src="' + re.escape(UPLOADS) + r'/([^"/]+\.mp3)"[^>]*>')


def _content(page: str) -> str:
    a = page.index('<div class="entry-content')
    b = page.find('<div class="navigation bottom', a)
    return page[a:b if b > 0 else len(page)]


def events(page: str) -> list[tuple]:
    """The section's content as (kind, ...) events in page order: ("audio", name), ("line", speaker, text),
    ("row", cells, audio names in the row), ("heading", text), ("text", text), ("sgic", text: a paragraph that
    links to Spanish Grammar in Context). Figures (images and their attribution lines) and embeds are dropped."""
    body = _content(page)
    body = re.sub(r"<figure\b.*?</figure>|<iframe\b.*?</iframe>|<script\b.*?</script>", " ", body, flags=re.DOTALL)
    marks: list[tuple] = []

    def mark(ev: tuple) -> str:
        marks.append(ev)
        return f"\n\x00{len(marks) - 1}\x00\n"

    body = _BUBBLE.sub(lambda m: mark(("line", clean(m.group(1)).rstrip(":").strip(), clean(m.group(2)))), body)

    def row(m: re.Match) -> str:
        cells = _CELL.findall(m.group(1))
        return mark(("row", [clean(_AUDIO.sub(" ", c)) for c in cells], _AUDIO.findall(m.group(1))))
    body = _ROW.sub(row, body)
    body = _AUDIO.sub(lambda m: mark(("audio", m.group(1))), body)

    def heading(m: re.Match) -> str:  # a heading may hold the section's player: the audio follows the heading
        inner = re.findall(r"\x00\d+\x00", m.group(1))
        return mark(("heading", clean(re.sub(r"\x00\d+\x00", " ", m.group(1))))) + "\n".join(inner) + "\n"
    body = re.sub(r"<h\d\b[^>]*>(.*?)</h\d>", heading, body, flags=re.DOTALL)
    out: list[tuple] = []
    for chunk in re.split(r"(?=<(?:p|li|ul|div|hr|br)\b)|\n", body):
        for piece in re.split(r"\x00(\d+)\x00", chunk):
            if piece.isdigit() and int(piece) < len(marks) and f"\x00{piece}\x00" in chunk:
                out.append(marks[int(piece)])
                continue
            text = clean(piece)
            if text:
                out.append(("sgic", text) if SGIC in piece else ("text", text))
    return [e for e in out if not (e[0] == "row" and not any(e[1]) and not e[2])]


def section(raw: Path, module: int, slug: str) -> dict:
    """A section page grouped: recordings (each with what follows it until the next recording or heading:
    caption, dialogue lines, table rows) and notes ({"heading", "text"} or {"heading", "cells"}: text and table
    rows not under a recording)."""
    recs, notes, dropped = [], [], []
    rec = None
    heading = ""
    for ev in events(read_html(raw / section_rel(module, slug))):
        kind = ev[0]
        if kind == "audio":
            rec = {"audio": ev[1], "heading": heading, "caption": [], "lines": [], "rows": []}
            recs.append(rec)
        elif kind == "heading":
            heading, rec = ev[1], None
        elif kind == "sgic":
            dropped.append(ev[1])
        elif kind == "row" and ev[2]:  # a row that plays its own recordings: a letter of the alphabet (one
            # recording, the row is its table row), or several speakers' recordings (each with its own cell)
            cells, names = ev[1], ev[2]
            for k, name in enumerate(names):
                own = [cells] if len(names) == 1 else []
                cap = [cells[len(cells) - len(names) + k]] if len(names) > 1 else []
                recs.append({"audio": name, "heading": heading, "caption": cap, "lines": [], "rows": own})
            rec = None
        elif rec is not None and kind == "line":
            rec["lines"].append(ev[1:])
        elif rec is not None and kind == "row":
            rec["rows"].append(ev[1])
        elif rec is not None and kind == "text" and not rec["lines"] and not rec["rows"]:
            rec["caption"].append(ev[1])
        else:
            rec = None
            if kind == "line":
                notes.append({"heading": heading, "text": f"{ev[1]}: {ev[2]}"})
            elif kind == "row":
                notes.append({"heading": heading, "cells": ev[1]})
            else:
                notes.append({"heading": heading, "text": ev[1]})
    return {"recordings": recs, "notes": notes, "dropped": dropped}


# --- the PDF -----------------------------------------------------------------------------------------------

def pdf_pages(raw: Path, first: int, last: int, cache: dict) -> list[tuple[str, str]]:
    """The squashed text of printed pages first..last."""
    out = []
    for n in range(first, last + 1):
        if n not in cache:
            cache[n] = squashed(_pdf_page(raw / PDF, n + PDF_OFFSET))
        out.append(cache[n])
    return out


def in_pdf(quote: str, pages: list[tuple[str, str]]) -> bool:
    """Is the quote printed on one of the pages (or across two consecutive ones)?"""
    if any(quote_on(quote, p) for p in pages):
        return True
    return any(quote_on(quote, (a[0] + b[0], a[1] + b[1])) for a, b in pairwise(pages))


# --- Práctica individual -----------------------------------------------------------------------------------

def practica(raw: Path, pid: int) -> list[dict]:
    """The page's H5P sets with the publisher's keys: {"id", "title", "library", "instructions", "items",
    "skip" (why the app cannot show it, or "")}. Item kinds by library: Blanks and DragText -> fill-in items;
    QuestionSet -> true/false and multiple-choice items; DragQuestion -> one item per text draggable (the zone it
    belongs in; image draggables make the set "skip" when a zone needs one); Dictation -> write the word heard."""
    out = []
    for c in h5p.contents(read_html(raw / practica_rel(pid))):
        lib, j = c["library"], c["params"]
        skip, items, instructions = h5p.kind(lib) or "", [], ""
        if lib == "H5P.Blanks":
            instructions = clean(j.get("text", ""))
            items = [it for q in j["questions"] for it in h5p.blank_items(q)]
        elif lib == "H5P.DragText":
            instructions = clean(j.get("taskDescription", ""))
            items = h5p.blank_items(j["textField"])
        elif lib == "H5P.QuestionSet":
            instructions = clean(j.get("introPage", {}).get("introduction", ""))
            items = h5p.question_set(j)
        elif lib == "H5P.DragQuestion":
            board = h5p.drag_question(j)
            instructions = " ".join(board["labels"])
            if any(c.startswith("<image") for z in board["zones"] for c in z["correct"]):
                skip = "a drop zone's answer is an image"
            options = [z["label"] for z in board["zones"]]
            for d in board["draggables"]:
                right = [z["label"] for z in board["zones"] if d in z["correct"]]
                if right:
                    items.append({"prompt": d, "answers": right, "key": right[0], "options": options})
            if items and all(len(it["answers"]) == len(options) for it in items):
                skip = "every answer fits every zone (no key)"
        elif lib == "H5P.Dictation":
            instructions = clean(j.get("taskDescription", ""))
            items = h5p.dictation(j)
        elif not skip:
            raise ValueError(f"practica {pid}: unknown H5P library {lib}")
        out.append({"id": c["id"], "title": c["title"], "library": lib, "instructions": instructions,
                    "items": items, "skip": skip,
                    "licence": c["metadata"].get("license") or "U"})
    return out


# --- batch: a module as parsed, with the PDF check ---------------------------------------------------------

def _quotes(sec: dict) -> list[str]:
    """The passages of a parsed section that must be printed in the book."""
    qs = []
    for r in sec["recordings"]:
        qs += [t for _, t in r["lines"]]
        qs += [c for row in r["rows"] for c in row if c]
    qs += [c for n in sec["notes"] for c in (n["cells"] if "cells" in n else [n["text"]]) if c]
    return qs


def batch(raw: Path, module: int) -> dict:
    """Module `module` as parsed: per section its recordings, notes and Práctica sets, and the passages that
    are not found on the section's PDF pages (`not_in_pdf`, for the curated file to account for)."""
    title, sections = MODULES[module]
    cache: dict = {}
    out = []
    for slug, stitle, first, last, pids in sections:
        sec = section(raw, module, slug)
        pages = pdf_pages(raw, first, last, cache)
        sec |= {"slug": slug, "title": stitle, "pages": [first, last],
                "practica": {p: practica(raw, p) for p in pids},
                "not_in_pdf": [q for q in _quotes(sec) if not in_pdf(q, pages)]}
        out.append(sec)
    return {"module": module, "title": title, "sections": out}


def survey(raw: Path, module: int) -> list[str]:
    """One line per section: recordings, dialogue lines, table rows, notes, Práctica sets and items, passages
    not found in the PDF, dropped SGIC paragraphs."""
    lines = []
    for s in batch(raw, module)["sections"]:
        sets = [t for ts in s["practica"].values() for t in ts]
        shown = [t for t in sets if not t["skip"]]
        lines.append(
            f"{s['slug']:<32} p.{s['pages'][0]}-{s['pages'][1]:<3} rec {len(s['recordings']):>2} "
            f"lines {sum(len(r['lines']) for r in s['recordings']):>3} rows {sum(len(r['rows']) for r in s['recordings']):>3} "
            f"notes {len(s['notes']):>3} sets {len(shown)}/{len(sets)} items {sum(len(t['items']) for t in shown):>3} "
            f"not_in_pdf {len(s['not_in_pdf']):>3}/{len(_quotes(s)):<3} sgic {len(s['dropped'])}")
    return lines


# --- the course: curated module files -> lesson path ---------------------------------------------------------

def curated(module: int) -> dict:
    return json.loads((CURATED / f"mod{module}.json").read_text(encoding="utf-8"))


def unit_id(module: int, n: int) -> str:
    return f"tr-{module}-{n:02}"


def stem(name: str) -> str:
    """A publisher recording's short name: 'Trayectos_Mod0_Audio0.1.1-1.mp3' -> 'audio0.1.1-1',
    'Trayectos_Mod0_Letrañ.mp3' -> 'letra-ny' (file names stay ASCII)."""
    s = re.sub(r"^Trayectos_Mod\d+_", "", name.removesuffix(".mp3"))
    s = re.sub(r"^Letra(.)$", lambda m: "letra-" + m.group(1).lower().replace("ñ", "ny"), s)
    return s.lower()


RECORDING_KINDS = {"dialogue", "vocabulary", "numbers", "letter", "self_check", "activity", "skip"}
QUIZ_SIZE, QUIZ_PER_ACTIVITY = 12, 2  # the unit quiz (Section.quiz)
LISTEN_FIRST = re.compile(r"Listen to the \w+ \(the recording above\), then ")  # a list's task, before its recording


def table_rows(rows: list[list[str]], pairs: list[list[int]] | None, where: str) -> list[tuple[str, str]]:
    """A recording's own table as (target, gloss) rows: one-cell rows (the table's subheadings) dropped, then each
    curated column pair read top to bottom, the pairs in order (a four-column list is two lists side by side);
    columns no pair names (example sentences) are not used, so a table wider than two columns must name its pairs.
    A pair left empty in a row is skipped."""
    body = [r for r in rows if len(r) > 1]
    widths = {len(r) for r in body}
    if pairs is None and widths == {2}:
        pairs = [[0, 1]]
    if pairs is None or len(widths) != 1 or max(i for p in pairs for i in p) >= min(widths):
        raise ValueError(f"{where}: table rows of {sorted(widths)} cells do not fit the column pairs {pairs}")
    return [(r[a], r[b]) for a, b in pairs for r in body if r[a] or r[b]]


def recording_kind(name: str, globs: dict[str, str], where: str) -> str:
    """What a recording is (dialogue, vocabulary, numbers, letter, self_check, activity: played by a book activity,
    or skip: not imported, e.g. a recording whose words are only in a photo): exactly one curated glob names it."""
    hits = [k for g, k in globs.items() if fnmatch.fnmatchcase(name, g)]
    if len(hits) != 1:
        raise ValueError(f"{where}: recording {name} matches {len(hits)} curated kinds")
    if hits[0] not in RECORDING_KINDS:
        raise ValueError(f"{where}: recording {name}: unknown kind {hits[0]!r}")
    return hits[0]


def passage(note: dict) -> str:
    """A note paragraph, or a table row as its non-empty cells joined by ' | '."""
    return note["text"] if "text" in note else " | ".join(c for c in note["cells"] if c)


def kept(texts: list[str], keep: list[list[str]], where: str) -> list[int]:
    """The positions of the paragraphs in the curated ranges: [first, last] by the text they start with, or [one];
    each range is looked for after the previous one ends, so a repeated row ("ellos (masc.)/ellas (fem.)") is the
    next one."""
    out, pos = [], 0
    for rng in keep:
        start = next((i for i in range(pos, len(texts)) if texts[i].startswith(rng[0])), None)
        end = None if start is None else next((i for i in range(start, len(texts)) if texts[i].startswith(rng[-1])), None)
        if end is None:
            raise ValueError(f"{where}: no paragraph range {rng!r} after paragraph {pos}")
        out += range(start, end + 1)
        pos = end + 1
    return out


def heading_topic(heading: str) -> tuple[str, str]:
    """'Saludamos (We greet people)' -> ('Saludamos', 'We greet people')."""
    m = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", heading)
    return (m.group(1), m.group(2)) if m else (heading, "")


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out or 0)


def _words(s: str) -> list[str]:
    return re.findall(r"[¿?]|[^\W\d_]+|\d+", s.lower())


class Course(LessonPath):
    """Writes the Spanish course into an open pack (schema.sql): one unit per imported online section."""

    def __init__(self, con: sqlite3.Connection, raw: Path, audio_dir: Path):
        super().__init__(con, "tr-site")
        self.raw, self.audio_dir = raw, audio_dir
        self.pins = inputs.pinned(INPUTS)
        self.pages: dict = {}
        self.adaptations: list[tuple[str, str]] = []  # (source, what iBeto changed), for the credits
        self.sets: dict[str, list[str]] = {"shown": [], "skipped": []}
        self.pd_recordings: set[str] = set()  # authors of the Dictation recordings (public domain, H5P metadata)
        self.problems: list[str] = []

    def audio(self, module: int, unit: str, rel: str, name: str) -> str:
        """A pinned publisher recording, re-encoded to es/<unit>-<name>.m4a; it must have a duration."""
        src = self.raw / rel
        if duration(src) <= 0:
            raise ValueError(f"{rel}: no duration")
        return self.recording(f"tr-{module}-{name}", src, self.audio_dir, f"es/{unit}-{name}.m4a", self.pins[rel]["url"])

    def module(self, m: int) -> None:
        cur = curated(m)
        _, sections = MODULES[m]
        if cur["module"] != m or set(cur["sections"]) != {s[0] for s in sections}:
            raise ValueError(f"mod{m}.json: its sections are not MODULES[{m}]'s")
        ns = [s["n"] for s in cur["sections"].values() if "skip" not in s]
        if ns != list(range(1, len(ns) + 1)):
            raise ValueError(f"mod{m}.json: units are not numbered 1..{len(ns)} in book order")
        for slug, stitle, first, last, pids in sections:
            spec = cur["sections"][slug]
            if "skip" not in spec:
                Section(self, m, slug, stitle, (first, last), pids, spec).write()


class Section:
    """One online section as one unit: its recordings' activities, the dialogue transcripts, the kept notes, the
    book activities and the Práctica individual sets, in that order."""

    def __init__(self, course: Course, m: int, slug: str, title: str, pages: tuple[int, int], pids: list[int],
                 spec: dict):
        self.c, self.m, self.slug, self.title, self.pids, self.spec = course, m, slug, title, pids, spec
        self.unit = unit_id(m, spec["n"])
        self.where = f"mod{m} {slug}"
        self.url = f"{SITE}/v1/mod{m}/{slug}/"
        self.first, self.last = pages
        self.pdf = pdf_pages(course.raw, *pages, course.pages)
        self.sec = section(course.raw, m, slug)
        self.differs = {d["text"]: d["why"] for d in spec.get("pdf_differs", [])}
        self.errata = {p: (f, why) for p, f, why in spec.get("errata", [])}
        self.used: set[str] = set()
        self.numbers: dict[str, str] = {}  # number word -> digit (the section's numbers table)

    def checked(self, text: str) -> str:
        """A passage as shown: web-only suffixes stripped, then checked on the section's PDF pages (or accepted as
        a curated difference), then the curated errata applied."""
        for s in self.spec.get("strip", []):
            text = text.removesuffix(s)
        if SGIC in text:
            raise ValueError(f"{self.where}: a Spanish Grammar in Context link reached the pack: {text[:80]!r}")
        if not in_pdf(text, self.pdf):
            hit = next((k for k in self.differs if text.startswith(k)), None)
            if hit is None:
                raise ValueError(f"{self.where}: not on PDF p. {self.first}-{self.last}: {text[:90]!r}")
            self.used.add(f"differs:{hit}")
        return self.fixed(text)

    def fixed(self, text: str) -> str:
        """The curated errata applied (a table-row erratum, “vivís | you (informal) eat”, matches the joined row)."""
        for printed, (fixed, why) in self.errata.items():
            if printed in text:
                text = text.replace(printed, fixed)
                if f"erratum:{printed}" not in self.used:
                    self.used.add(f"erratum:{printed}")
                    self.c.adaptations.append(("tr-site", (f"mod{self.m} “{self.spec['title']}”: {why} corrected to "
                                                           f"“{fixed}”")))
        return text

    def write(self) -> None:
        spec = self.spec
        self.c.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)", (
            self.unit, self.m * 100 + spec["n"], "Level 1", f"{MODULES[self.m][0].split(':')[0]} · {spec['title']}",
            "tr-site"))
        self.recordings()
        for k, n in enumerate(spec.get("notes", []), 1):
            self.note(f"{self.unit}-n{k}", n)
        for a in spec.get("activities", []):
            self.book_activity(a)
        self.practica()
        self.quiz()
        curated_entries = {f"differs:{k}" for k in self.differs} | {f"erratum:{k}" for k in self.errata}
        if stale := curated_entries - self.used:
            raise ValueError(f"{self.where}: curated entries that match nothing: {sorted(stale)}")

    def quiz(self) -> None:
        """The unit quiz: a fixed sample of the unit's own graded items (round robin over its activities in path
        order, at most QUIZ_PER_ACTIVITY each, QUIZ_SIZE in all; open items without a key are not graded items), each
        with its activity's instructions. A task that
        asks to listen to the activity's recording first keeps the task without the listening (“Give the Spanish
        for…”); any other activity with a recording is left out: its items need it. Units without graded items have
        no quiz."""
        con = self.c.con
        acts = []
        for aid, ins, audio in con.execute(
                "SELECT a.id, a.instructions, a.audio_id FROM step s JOIN activity a ON a.id = s.activity_id "
                "WHERE s.unit_id = ? AND a.grading IN ('exact', 'choice') ORDER BY s.ord", (self.unit,)):
            if audio:
                if not (m := LISTEN_FIRST.match(ins)):
                    continue
                ins = ins[m.end():][:1].upper() + ins[m.end() + 1:]
            rows = con.execute("SELECT prompt, answers, choices, audio_id FROM activity_item WHERE activity_id = ? "
                               "AND answers != '[]' ORDER BY ord LIMIT ?", (aid, QUIZ_PER_ACTIVITY)).fetchall()
            acts.append([{"prompt": f"{ins}\n{p}", "answers": json.loads(a), "choices": json.loads(c) if c else None,
                          "audio": au} for p, a, c, au in rows])
        items = [a[k] for k in range(QUIZ_PER_ACTIVITY) for a in acts if k < len(a)][:QUIZ_SIZE]
        if items:
            order = {id(it): (i, k) for i, a in enumerate(acts) for k, it in enumerate(a)}
            self.c.activity(f"{self.unit}-quiz", self.unit, "quiz", f"Quiz: {self.spec['title']}",
                            "A short check on the unit: items from its activities, each with its activity's "
                            "instructions.", "exact", sorted(items, key=lambda it: order[id(it)]), self.url)

    # recordings
    def recordings(self) -> None:
        globs = self.spec.get("recordings", {})
        recs = self.sec["recordings"]
        kinds = [recording_kind(r["audio"], globs, self.where) for r in recs]
        if unused := [g for g in globs if not any(fnmatch.fnmatchcase(r["audio"], g) for r in recs)]:
            raise ValueError(f"{self.where}: curated recordings that match nothing: {unused}")
        dialogues = [r for r, k in zip(recs, kinds) if k == "dialogue"]
        for k, r in enumerate(dialogues, 1):
            self.dialogue(k, r)
        if dialogues:
            self.c.note(f"{self.unit}-dialogues", self.unit, f"Conversaciones: {self.spec['title']}", self.url, "tr-site",
                        [(r["caption"][0].split(".")[0],
                          "\n".join([*map(self.checked, r["caption"]),
                                     *(f"{sp}: {self.checked(t)}" for sp, t in r["lines"])])) for r in dialogues])
        self.vocabulary([r for r, k in zip(recs, kinds) if k == "vocabulary"])
        numbers = [r for r, k in zip(recs, kinds) if k == "numbers"]
        if numbers:
            self.numbers_list(numbers)
        letters = [r for r, k in zip(recs, kinds) if k == "letter"]
        if letters:
            self.letters(letters)
        for k, r in enumerate((r for r, k in zip(recs, kinds) if k == "self_check"), 1):
            self.self_check(k, r)
        self.for_activities = {r["audio"] for r, k in zip(recs, kinds) if k == "activity"}
        if unused := self.for_activities - {a["audio"] for a in self.spec.get("activities", []) if "audio" in a}:
            raise ValueError(f"{self.where}: recordings for a book activity that none plays: {sorted(unused)}")

    def rec(self, name: str) -> str:
        return self.c.audio(self.m, self.unit, f"audio/{name}", stem(name))

    def dialogue(self, k: int, r: dict) -> None:
        caption = " ".join(self.checked(c) for c in r["caption"])
        title = self.checked(r["caption"][0]).split(".")[0]
        items = [{"prompt": f"{sp}: {self.checked(t)}", "reference": f"{sp}: {self.checked(t)}",
                  "cues": "Read the line aloud, then compare with the speaker in the recording."} for sp, t in r["lines"]]
        self.c.activity(f"{self.unit}-d{k}", self.unit, "listening", title,
                        f"{caption} Listen to the conversation (the recording above), then read each line aloud and "
                        "compare with the recording.", "self", items, self.url, audio=self.rec(r["audio"]))

    def vocabulary(self, recs: list[dict]) -> None:
        """Each list: rows (target, gloss) as unit vocabulary and one typed-recall activity with the list's recording.
        Lists come from the recordings' own rows, or (curated `vocabulary`) from a range of the page's table rows;
        a curated list without `audio` (a table the publisher did not record) must name its rows: a range of the
        page's rows, or `rows_of` a skipped recording whose table the page prints but which reads something else."""
        lists = []
        if "vocabulary" in self.spec:
            cells = [n.get("cells") for n in self.sec["notes"]]
            texts = [c[0] if c else "" for c in cells]
            names = {r["audio"] for r in recs}
            for v in self.spec["vocabulary"]:
                audio = v.get("audio")
                if audio is not None and audio not in names:
                    raise ValueError(f"{self.where}: {audio} is not a vocabulary recording of the page")
                if "rows" in v:  # a range of the page's table rows
                    rows = [(cells[i][0], cells[i][1]) for i in kept(texts, [v["rows"]], self.where)]
                elif "rows_of" in v:  # a table the parser joined to a recording that reads something else
                    if audio is not None:
                        raise ValueError(f"{self.where}: list “{v['topic']}” has both a recording and rows_of")
                    (r,) = [r for r in self.sec["recordings"] if r["audio"] == v["rows_of"]] or [None]
                    if r is None or names & {v["rows_of"]}:
                        raise ValueError(f"{self.where}: rows_of {v['rows_of']} is not a skipped recording of the page")
                    rows = table_rows(r["rows"], v.get("columns"), self.where)
                elif audio is None:
                    raise ValueError(f"{self.where}: list “{v['topic']}” has no recording and no page rows")
                else:  # the recording's own table
                    (r,) = [r for r in recs if r["audio"] == audio]
                    rows = table_rows(r["rows"], v.get("columns"), self.where)
                lists.append((audio, v["topic"], v["gloss_topic"], rows, v.get("book_rows"), v.get("glosses")))
            if (recorded := sum(1 for x in lists if x[0])) != len(recs):
                raise ValueError(f"{self.where}: {len(recs)} vocabulary recordings, {recorded} curated lists with one")
        else:
            for r in recs:
                topic, gloss_topic = heading_topic(r["heading"])
                lists.append((r["audio"], topic, gloss_topic, table_rows(r["rows"], None, self.where), None, None))
        fixes = self.spec.get("vocabulary_items", {})
        used = set()
        ord_ = self.c.con.execute("SELECT count(*) FROM unit_vocab WHERE unit_id = ?", (self.unit,)).fetchone()[0]
        for k, (audio, topic, gloss_topic, rows, book, glosses) in enumerate(lists, 1):
            if glosses:  # English by iBeto: cells the page leaves empty (to fill in) or misprints
                if missing := [t for t, g in rows if not g and t not in glosses["rows"]]:
                    raise ValueError(f"{self.where}: list “{topic}”: no gloss for {missing}")
                if stale := set(glosses["rows"]) - {t for t, _ in rows}:
                    raise ValueError(f"{self.where}: list “{topic}”: curated glosses for no row: {sorted(stale)}")
                self.c.adaptations.append(("tr-site", (f"mod{self.m} list “{topic}”: {len(glosses['rows'])} English "
                                                       f"gloss{'es' * (len(glosses['rows']) > 1)} by iBeto ({glosses['why']})")))
            elif missing := [t for t, g in rows if not g]:
                raise ValueError(f"{self.where}: list “{topic}”: no gloss for {missing}")
            gl = (glosses or {}).get("rows", {})
            rows = [(self.checked(t), gl[t] if t in gl else self.checked(g), "tr-site") for t, g in rows]
            if book:
                pages = pdf_pages(self.c.raw, book["pages"][0], book["pages"][-1], self.c.pages)
                for t, g in book["rows"]:
                    if not in_pdf(t, pages):
                        raise ValueError(f"{self.where}: book row not on PDF p. {book['pages']}: {t!r}")
                rows += [(t, g, "tr-book") for t, g in book["rows"]]
                self.c.adaptations.append(("tr-book", (f"mod{self.m} list “{topic}”: {len(book['rows'])} rows from "
                                                       f"{book['why']}")))
            self.c.con.executemany("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,?)",
                                   [(self.unit, ord_ + i, topic, t, g, src) for i, (t, g, src) in enumerate(rows)])
            ord_ += len(rows)
            pairs = []
            for t, g, _ in rows:
                if t in fixes:
                    used.add(t)
                    pairs.append((t, fixes[t]))
                else:
                    pairs.append((t, row_items(t, g)))
            self.c.activity(f"{self.unit}-v{k}", self.unit, "vocabulary",
                            f"Vocabulario: {topic}" + (f" ({gloss_topic})" if gloss_topic else ""),
                            ("Listen to the list (the recording above), then give" if audio else "Give")
                            + " the Spanish for each English expression, as the list has it.", "exact",
                            merge_row_items(pairs), self.url, audio=self.rec(audio) if audio else None)
        if stale := set(fixes) - used:
            raise ValueError(f"{self.where}: curated vocabulary rows not in a list: {sorted(stale)}")

    def numbers_list(self, recs: list[dict]) -> None:
        """The numbers table as one list, the word for the digit: digit and word cells side by side (module 0), or
        one cell per number written “30 – treinta” (module 2; the PDF prints the dash apart, so the word is checked)
        or “1.000 mil” (module 3). Curated `numbers_items` give the answers for a cell that is not one plain word
        (“doscientos(as)”, “cien (ciento + número)”)."""
        (r,) = recs
        rows = []
        for row in r["rows"]:
            for d, w in zip(row[::2], row[1::2]):
                if d.isdigit() and w:
                    rows.append((self.checked(w), d))
            for cell in row:
                if m := re.fullmatch(r"(\d{1,3}(?:\.\d{3})*)\s*(?:[–-]\s*)?([^\d\s–-].*)", cell):
                    rows.append((self.checked(m.group(2)), m.group(1)))
        rows.sort(key=lambda x: int(x[1].replace(".", "")))
        fixes = self.spec.get("numbers_items", {})
        if stale := set(fixes) - {w for w, _ in rows}:
            raise ValueError(f"{self.where}: curated numbers_items for no row: {sorted(stale)}")
        self.numbers = {w: d for w, d in rows}
        topic = self.spec["numbers_topic"]
        if not in_pdf(topic, self.pdf):
            raise ValueError(f"{self.where}: numbers topic not in the PDF: {topic!r}")
        self.c.con.executemany("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,?)",
                               [(self.unit, i, topic, w, d, "tr-site") for i, (w, d) in enumerate(rows)])
        self.c.activity(f"{self.unit}-v1", self.unit, "vocabulary", f"Vocabulario: {topic}",
                        "Listen to the numbers (the recording above), then write each number in Spanish words.",
                        "exact", [{"prompt": d, "answers": fixes.get(w, [w])} for w, d in rows], self.url,
                        audio=self.rec(r["audio"]))

    def letters(self, recs: list[dict]) -> None:
        """The alphabet: per letter, its name and example words, with the letter's own recording."""
        items = []
        for r in recs:
            (row,) = r["rows"]
            letter, name, *examples = [self.checked(c) for c in row]
            items.append({"prompt": f"{letter}: say the letter's name and the examples, then listen.",
                          "reference": f"{letter} — {name}: {', '.join(examples)}",
                          "cues": "Compare with the recording: Spanish vowels are short and clear.",
                          "audio": self.rec(r["audio"])})
        self.c.activity(f"{self.unit}-letters", self.unit, "pronunciation", "El alfabeto: las letras",
                        "For each letter, say its name and the three example words aloud, then play the recording and "
                        "compare.", "self", items, self.url)

    def self_check(self, k: int, r: dict) -> None:
        sc = self.spec["self_check"]
        texts = [passage(n) for n in self.sec["notes"]]
        questions = [self.shown(self.sec["notes"][i]) for i in kept(texts, [sc["questions"]], self.where)]
        speaker = " ".join(r["caption"])
        self.c.activity(f"{self.unit}-s{k}", self.unit, "listening", f"Los hispanos hablan: {speaker}",
                        sc["instructions"].format(speaker=speaker) + " (Task adapted by iBeto for one learner.)", "self",
                        [{"prompt": q, "cues": sc["cues"]} for q in questions], self.url, audio=self.rec(r["audio"]))
        if k == 1:
            self.c.adaptations.append(("tr-site", (f"mod{self.m} “{self.spec['title']}”: the questions of the book's "
                                                   "table as a self-check listening task per speaker")))

    # notes and book activities
    def shown(self, note: dict) -> str:
        """A note paragraph checked, or a table row with each cell checked (the PDF prints cells apart)."""
        if "text" in note:
            return self.checked(note["text"])
        return self.fixed(" | ".join(self.checked(c) for c in note["cells"] if c))

    def note(self, nid: str, spec: dict) -> None:
        notes = self.sec["notes"]
        texts = [passage(n) for n in notes]
        sections = []
        for s in spec["sections"]:
            body = "\n".join(self.shown(notes[i]) for i in kept(texts, s["keep"], self.where))
            sections.append((s["heading"], body))
        self.c.note(nid, self.unit, spec["title"], self.url, "tr-site", sections)

    def book_activity(self, a: dict) -> None:
        """A textbook exercise with iBeto's key: typed items, or choice items (every item has `choices`); `audio`
        names the section recording it plays (kind `activity`); `last_page` when the items run onto the next page."""
        last = a.get("last_page", a["page"])
        at = f"p. {a['page']}" + (f"-{last}" if last != a["page"] else "")
        pages = pdf_pages(self.c.raw, a["page"], last, self.c.pages)
        for q in [a["quote"], *(it["quote"] for it in a["items"])]:
            if not in_pdf(q, pages):
                raise ValueError(f"{self.where} {a['id']}: not on PDF {at}: {q!r}")
        choice = ["choices" in it for it in a["items"]]
        if any(choice) != all(choice) or any(it["answers"][0] not in it["choices"] for it in a["items"] if "choices" in it):
            raise ValueError(f"{self.where} {a['id']}: choice items must all have choices that include the key")
        if "audio" in a and a["audio"] not in self.for_activities:
            raise ValueError(f"{self.where} {a['id']}: {a['audio']} is not a recording for a book activity")
        keys = ("prompt", "answers", "choices")
        self.c.activity(f"{self.unit}-{a['id']}", self.unit, a["kind"], a["title"], a["instructions"],
                        "choice" if all(choice) else "exact",
                        [{k: it[k] for k in keys if k in it} for it in a["items"]],
                        f"textbook {at}, {a['quote'].split('.')[0]}", source="tr-book",
                        audio=self.rec(a["audio"]) if "audio" in a else None)
        self.c.adaptations.append(("tr-book", (f"mod{self.m} {a['quote'].split('.')[0]} ({at}): answer key "
                                               "written by iBeto" + (" from the recording" if "audio" in a else ""))))

    # Práctica individual
    def practica(self) -> None:
        cur = self.spec.get("practica", {})
        sets = [(pid, t) for pid in self.pids for t in practica(self.c.raw, pid)]
        if {t["id"] for _, t in sets} != set(cur):
            raise ValueError(f"{self.where}: Práctica sets {sorted(t['id'] for _, t in sets)} vs curated {sorted(cur)}")
        for pid, t in sets:
            spec = cur[t["id"]]
            if "skip" in spec:
                self.c.sets["skipped"].append(f"{t['title']} ({spec['skip']})")
                continue
            if t["skip"]:
                raise ValueError(f"{self.where} {t['id']}: shown, but the parser says {t['skip']!r}")
            items, grading, audio = self.set_items(pid, t, spec)
            instructions = spec["instructions"]
            if "keep_text" in spec:  # the set's own reading passage, from the words it starts with to the end
                if spec["keep_text"] not in t["instructions"]:
                    raise ValueError(f"{self.where} {t['id']}: keep_text not in the set's text: {spec['keep_text']!r}")
                text = t["instructions"][t["instructions"].index(spec["keep_text"]):].replace("\u200b", "")
                instructions += "\n\n" + " ".join(text.split())
            self.c.activity(f"{self.unit}-p{t['id'].removeprefix('cid-')}", self.unit, spec["kind"],
                            f"Práctica: {spec['title']}", instructions, grading, items,
                            f"{PRACTICA}{pid} ({t['title']})", source="tr-practica", audio=audio)
            self.c.sets["shown"].append(t["title"])

    def set_items(self, pid: int, t: dict, spec: dict) -> tuple[list[dict], str, str | None]:
        lib = t["library"]
        if isinstance(spec.get("prompts"), list):  # the publisher's cue is a picture: iBeto's words instead
            if len(spec["prompts"]) != len(t["items"]):
                raise ValueError(f"{self.where} {t['id']}: {len(spec['prompts'])} prompts for {len(t['items'])} items")
            self.c.adaptations.append(("tr-practica", f"“{t['title']}”: {spec['prompts_why']}"))
            t = t | {"items": [it | {"prompt": p} for p, it in zip(spec["prompts"], t["items"])]}
        if "rebuild" in spec:  # a word-order board: the answer shown, the question typed
            bank = {w.lower() for it in t["items"] for w in _words(it["prompt"])}
            labels = re.sub(r"\W", "", t["instructions"].lower())
            for it in spec["rebuild"]:
                if missing := [w for a in it["answers"] for w in _words(a) if w not in bank]:
                    raise ValueError(f"{self.where} {t['id']}: {missing} not among the set's words")
                if re.sub(r"\W", "", it["prompt"].lower()) not in labels:
                    raise ValueError(f"{self.where} {t['id']}: {it['prompt']!r} is not one of the set's answers")
            self.c.adaptations.append(("tr-practica", f"“{t['title']}”: the word-order board as typed questions"))
            return spec["rebuild"], "exact", None
        if lib == "H5P.Dictation":
            items = []
            for k, it in enumerate(t["items"], 1):
                lic = it["sample_licence"]
                if lic.get("license") != "PD":
                    raise ValueError(f"{self.where} {t['id']}: recording {k} is not public domain: {lic}")
                self.c.pd_recordings.add(f"{lic.get('author', 'author not stated')}, {lic.get('version') or 'PD'}")
                rel = f"h5p/content/{t['id'].removeprefix('cid-')}/{it['sample']}"
                a = self.c.audio(self.m, self.unit, rel, f"p{t['id'].removeprefix('cid-')}-{k}")
                items.append({"prompt": f"Word {k}", "answers": it["answers"], "audio": a})
            return items, "exact", None
        choice = ["options" in it for it in t["items"]]
        if lib == "H5P.QuestionSet" and any(choice) != all(choice):
            raise ValueError(f"{self.where} {t['id']}: a question set mixing choice and fill-in items")
        if lib == "H5P.DragQuestion" or (lib == "H5P.QuestionSet" and all(choice)):
            prefix = spec.get("prompt_prefix", "")
            return [{"prompt": it["prompt"].removeprefix(prefix), "answers": it["answers"], "choices": it["options"]}
                    for it in t["items"]], "choice", None
        if spec.get("prompts") == "numbers":  # blanks whose cue is a picture: the digit instead
            if missing := [a for it in t["items"] for a in it["answers"] if a not in self.numbers]:
                raise ValueError(f"{self.where} {t['id']}: {missing} not in the numbers list")
            self.c.adaptations.append(("tr-practica", f"“{t['title']}”: the digits instead of the calendar picture"))
            return [{"prompt": self.numbers[it["answers"][0]], "answers": it["answers"]} for it in t["items"]], "exact", None
        return [{"prompt": it["prompt"], "answers": it["answers"]} for it in t["items"]], "exact", None


def credits(con: sqlite3.Connection, course: Course) -> dict[str, str]:
    """What iBeto made of each part of Trayectos, written from the built pack and the adaptations the build applied."""
    one = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    done = lambda sid: "; ".join(t for s, t in course.adaptations if s == sid)
    act = lambda sid, kind=None: one("SELECT count(*) FROM activity WHERE source = ?" + (" AND kind = ?" if kind else ""),
                                     sid, *([kind] if kind else []))
    site = (f"{act('tr-site', 'vocabulary')} vocabulary lists ({one('SELECT count(*) FROM unit_vocab WHERE source = ?', 'tr-site')} "
            f"rows) as typed recall with accepted forms written by iBeto; dialogues as listen-and-read tasks with their "
            f"transcripts; the alphabet as a listen-and-compare task; {one('SELECT count(*) FROM note')} notes of the "
            f"grammar and usage explanations, every passage checked against the textbook PDF; "
            f"{one('SELECT count(*) FROM audio')} recordings re-encoded to 32 kbit/s AAC; English instructions by iBeto; "
            f"pair work, images and videos left out; {act('tr-site', 'quiz')} unit quizzes chosen by iBeto from the "
            f"unit's own graded items (at most {QUIZ_PER_ACTIVITY} per activity, {QUIZ_SIZE} in all). "
            f"{done('tr-site')}. Licence: {BYSA4}")
    book = (f"{act('tr-book')} textbook exercises adapted for one learner and "
            f"{one('SELECT count(*) FROM unit_vocab WHERE source = ?', 'tr-book')} vocabulary rows from the textbook: "
            f"{done('tr-book')}. Licence: {BYSA4}")
    practica_ = (f"{len(course.sets['shown'])} sets with the publisher's keys and English instructions by iBeto; not shown "
                 f"(pictures, videos, no key): {', '.join(course.sets['skipped'])}. {done('tr-practica')}."
                 + (f" The Dictation sets' recordings are public domain ({'; '.join(sorted(course.pd_recordings))}, "
                    "H5P metadata)." if course.pd_recordings else "") + f" Licence: {BYSA4}")
    return {"tr-site": site, "tr-book": book, "tr-practica": practica_}


def add_spanish_course(con: sqlite3.Connection, raw: Path, audio_dir: Path,
                       modules: tuple[int, ...] = tuple(MODULES)) -> dict:
    """The imported modules into `con`; recordings encoded into `audio_dir`. Inputs are verified against the pins
    first. Returns counts and the list of problems."""
    verify(raw)
    for sid, row in SOURCES.items():
        con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", (sid, *row))
    con.execute("INSERT INTO meta VALUES ('source_sha256', ?)", (sha256(INPUTS),))
    course = Course(con, raw, audio_dir)
    for m in modules:
        course.module(m)
    for sid, text in credits(con, course).items():
        con.execute("UPDATE source SET changes = ? WHERE id = ?", (text, sid))
    count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return {"units": count("unit"), "words": count("unit_vocab"), "activities": count("activity"),
            "items": count("activity_item"), "notes": count("note"), "audio": count("audio"),
            "problems": course.problems}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["fetch", "pin", "verify", "links", "survey", "batch"])
    ap.add_argument("module", type=int, nargs="?", default=0)
    ap.add_argument("--raw", type=Path, default=Path("~/ibeto-data/raw/tr"))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    raw = args.raw.expanduser()
    if args.action == "fetch":
        print(f"downloaded {fetch(raw)} files")
        verify(raw)
        print("all inputs match their pins; licence stated on every pinned page")
    elif args.action == "pin":
        print(f"pinned {write_pins(raw)} files in {INPUTS}")
    elif args.action == "verify":
        verify(raw)
        print("all inputs match their pins; licence stated on every pinned page")
    elif args.action == "links":
        now = resolve_links()
        changed = {k: v for k, v in now.items() if v != SHORT_LINKS[k]}
        if changed:
            raise SystemExit(f"short links changed: {changed}")
        print(f"{len(now)} short links point where SHORT_LINKS says")
    elif args.action == "survey":
        verify(raw)
        print("\n".join(survey(raw, args.module)))
    else:
        verify(raw)
        data = json.dumps(batch(raw, args.module), ensure_ascii=False, indent=1)
        if args.out:
            args.out.write_text(data + "\n", encoding="utf-8")
        else:
            print(data)


if __name__ == "__main__":
    main()
