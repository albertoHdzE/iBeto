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
    python -m ibeto.packs.trayectos batch 0 --raw ~/ibeto-data/raw/tr --out FILE.json   # module 0 as parsed
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from itertools import pairwise
from pathlib import Path

from ibeto.packs import h5p, inputs
from ibeto.packs.lesson_path import clean, quote_on, read_html, squashed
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
}
SKIPPED = {
    "mod0/hablemos-de-cultura-el-espanol-y-sus-protagonistas": "culture reading with images and videos",
    "mod0/para-terminar-lectura": "reading built on a third-party text and images",
    "mod0/para-terminar-conversemos": "pair work, no key",
    "mod0/antes-de-partir": "the module's self-check list",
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
