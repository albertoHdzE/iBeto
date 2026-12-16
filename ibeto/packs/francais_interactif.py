"""Français interactif (COERLL, UT Austin), 4th edition 2019: the French first-year course, chapters 00-13.

Sources (registered in docs/content/SOURCES.md), all fetched from the publisher and pinned by SHA-256 in
data/fi_inputs.json:

- the chapter tables of contents (toc/NN): vocabulary sections, phonetics topic, grammar points, listening;
- the vocabulary lists (voc/NN), the phonetics lessons (pho/NN) and their recordings, the listening recordings
  (listening/NN), all CC BY 3.0 (page footers);
- Tex's French Grammar (tex/<slug>), the grammar explanations each chapter links to, CC BY 3.0 (page footers);
- the fourth-edition textbook PDF, CC BY 4.0 (title page): exercises, culture notes; used through the curated
  per-chapter files data/fi_course/chNN.json, whose every quoted passage is checked against the PDF page;
- for the substitutes of the video and worksheet tasks (chNN.json `substitutes`), CC BY 3.0 (page footers): the
  interview video pages (their French transcripts and English translations), the site's worksheets (interview
  and vocabulary-in-context worksheets, vocabulary preparation, the Interlude review exercises) and the
  vocabulary list recordings.

The curated files hold what the source does not: answer keys and accepted forms, English instructions for the
phone, self-assessment cues and reference responses. They are iBeto's adaptation and are labelled as such.

    python -m ibeto.packs.francais_interactif fetch --raw ~/ibeto-data/raw/fi   # download + verify pins
    python -m ibeto.packs.francais_interactif pin --raw ~/ibeto-data/raw/fi     # (re)write the pins

Review inputs (data/fi_review_inputs.json, same commands with --review) are the publisher's assets the build
does not read but the coverage review cites: the introduction and vocabulary-in-context video pages (YouTube
embeds without a transcript). They are pinned apart so that pinning them does not change the packs. Songs and
internet activities are not pinned: their worksheets carry third-party lyrics or point at third-party sites.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import subprocess
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from ibeto.packs.lesson_path import LessonPath
from ibeto.packs.lesson_path import pdf_page as textbook_page
from ibeto.packs.lesson_path import squash as _squash

FI = "https://www.laits.utexas.edu/fi"
TEX = "https://www.laits.utexas.edu/tex/gr"
MEDIA = "https://media.la.utexas.edu:443/fi/aud"
QUIZ = "https://fi-quiz.coerll.utexas.edu/quiz/tv"  # "Testez-vous!" self-tests (H5P, keys by the publisher)
TEXTBOOK_URL = "https://laits.utexas.edu/fi/FrancaisInteractif-textbook.pdf"
DATA = Path(__file__).with_name("data")
INPUTS = DATA / "fi_inputs.json"
REVIEW_INPUTS = DATA / "fi_review_inputs.json"
CURATED = DATA / "fi_course"

# chapter, title, first and last textbook page (4th edition PDF page = printed page)
CHAPTERS = [
    (0, "Bienvenue!", 13, 16), (1, "Bonjour!", 17, 32), (2, "Me voici!", 33, 58),
    (3, "Les vacances en France", 59, 84), (4, "Les gens", 85, 108), (5, "Bon appétit!", 109, 138),
    (6, "La ville", 139, 164), (7, "Les fêtes", 165, 190), (8, "La maison", 191, 210),
    (9, "Médias et communications", 211, 230), (10, "Mode, forme et santé", 231, 254),
    (11, "Les études", 255, 280), (12, "La vie professionnelle", 281, 304),
    (13, "L'amour et l'argent", 305, 320),
]
LISTENING_CHAPTERS = range(1, 14)  # chapter 00 has no listening page (404)

# The pilot's lesson IDs (2026-12-14 build) were three topics of chapter 1; they now open chapter 1.
PILOT_ALIASES = {"fi-01": "salutations", "fi-02": "la salle de classe", "fi-03": "la date"}

BY3, BY4 = "https://creativecommons.org/licenses/by/3.0/", "https://creativecommons.org/licenses/by/4.0/"
FI_AUTHORS = "Karen Kelton, Nancy Guilloteau, Carl Blyth · COERLL, University of Texas at Austin"
# Français interactif comes in parts with different licences; each pack row names the part it came from. The
# `changes` of the first four rows are written from what the build actually adapts (credits()).
SOURCES = {
    "fi-book": ("Français interactif, 4th edition (2019): textbook", FI_AUTHORS, "CC BY 4.0 (title page)",
                TEXTBOOK_URL, ""),
    "fi-site": ("Français interactif website: vocabulary, phonetics and listening pages and their recordings",
                FI_AUTHORS, "CC BY 3.0 (page footer)", f"{FI}/", ""),
    "fi-tv": ("Testez-vous! self-tests for Français interactif", "COERLL, University of Texas at Austin",
              "CC BY 4.0 (H5P metadata of each set)", f"{QUIZ}/01/", ""),
    "fi-tv-by3": ("Testez-vous! self-tests without a licence in their metadata", "COERLL, University of Texas at Austin",
                  "CC BY 3.0 (site footer)", f"{QUIZ}/01/", ""),
    "tex": ("Tex's French Grammar", "COERLL / Department of French and Italian, University of Texas at Austin",
            "CC BY 3.0", "https://www.laits.utexas.edu/tex/",
            ("Grammar explanations and examples for the points each chapter assigns, split into sections; for "
             "si clauses (no publisher self-test) Tex's example sentences are used as fill-in items. Licence: "
             "https://creativecommons.org/licenses/by/3.0/")),
}


def unit_id(chapter: int) -> str:
    return f"fi-c{chapter:02}"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


# --- inputs ------------------------------------------------------------------------------------------------

def toc_grammar(raw: Path, chapter: int) -> list[tuple[str, str]]:
    """(slug, label) of the Tex's French Grammar points the chapter's table of contents assigns, in order."""
    t = read_html(raw / f"toc/{chapter:02}.html")
    return [(slug, clean(label)) for slug, label in re.findall(
        r'href="https://utexas\.pressbooks\.pub/texfrenchgrammar/chapter/([^/"]+)/"[^>]*>(.*?)</a>', t, re.DOTALL)]


def toc_links(raw: Path, n: int) -> list[tuple[str, str]]:
    """(href, label) of the chapter page's links to videos, internet activities, songs and PDF files."""
    t = read_html(raw / f"toc/{n:02}.html")
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", t[t.find("<body"):], flags=re.DOTALL)
    out = []
    for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', body, re.DOTALL):
        label = clean(label)
        if label and ("fivideo/" in href or "/act/" in href or "/chansons/" in href or "files/" in href):
            out.append((html.unescape(href), label))
    return out


def asset_url(href: str) -> str:
    return href if href.startswith("http") else f"{FI}/{href.replace('../../', '')}"


def review_path(url: str) -> str | None:
    """Where a site asset is kept under the raw directory, or None if it is not pinned: video pages and the site's
    worksheet PDFs are; the textbook's own chapter, preface and glossary PDFs (the pinned textbook), songs and
    internet activities are not."""
    if m := re.search(r"/fivideo/([^/]+)/?$", url):
        return f"fivideo/{m.group(1)}.html"
    if (m := re.search(r"/sites/default/files/([^/]+\.pdf)$", url)) and not m.group(1).startswith("Fi_"):
        return f"files/{m.group(1)}"
    return None


def builds_substitute(rel: str) -> bool:
    """Is this site asset read by the build for the substitutes (module docstring)? The interview pages (their
    transcripts), the worksheets and the vocabulary list recordings are; the other video pages are review inputs."""
    return rel.startswith(("files/", "aud/voc/")) or (rel.startswith("fivideo/") and "-interviews-" in rel)


def site_assets(raw: Path) -> dict[str, str]:
    """The pinned site assets (video pages, worksheets, list recordings) and where they come from; the chapter
    outline and vocabulary pages must be present."""
    urls = {}
    for n, *_ in CHAPTERS:
        if (raw / f"toc/{n:02}.html").exists():
            for href, _ in toc_links(raw, n):
                if rel := review_path(asset_url(href)):
                    urls[rel] = asset_url(href)
        if (raw / f"voc/{n:02}.html").exists():
            for u in re.findall(r'https://media\.la\.utexas\.edu:443/fi/aud/(voc/[^"\']+\.mp3)',
                                read_html(raw / f"voc/{n:02}.html")):
                urls[f"aud/{u}"] = f"{MEDIA}/{u}"
    return urls


def review_input_urls(raw: Path) -> dict[str, str]:
    """The review inputs (see the module docstring) and where they come from."""
    return dict(sorted((rel, url) for rel, url in site_assets(raw).items() if not builds_substitute(rel)))


def input_urls(raw: Path) -> dict[str, str]:
    """Every input file (path under `raw`) and where it comes from. The page list is fixed; the grammar pages
    and recordings are the ones those pages link to, so the pages must be present first (fetch does that)."""
    urls = {"FrancaisInteractif-textbook.pdf": TEXTBOOK_URL}
    for n, *_ in CHAPTERS:
        urls[f"toc/{n:02}.html"] = f"{FI}/toc/{n:02}/"
        urls[f"voc/{n:02}.html"] = f"{FI}/voc/{n:02}/"
        urls[f"pho/{n:02}.html"] = f"{FI}/html/pho/00/" if n == 0 else f"{FI}/html/pho/{n:02}.html"
        if n in LISTENING_CHAPTERS:
            urls[f"listening/{n:02}.html"] = f"{FI}/listening/{n:02}/index.html"
            urls[f"tv/{n:02}.html"] = f"{QUIZ}/{n:02}/"
    pages = list(urls)
    for rel in pages:
        p = raw / rel
        if rel.startswith("toc/") and p.exists():
            for slug, _ in toc_grammar(raw, int(rel[4:6])):
                urls[f"tex/{slug}.html"] = f"{TEX}/{slug}.html"
        if rel.startswith(("pho/", "listening/")) and p.exists():
            for u in re.findall(r'https://media\.la\.utexas\.edu:443/fi/aud/((?:pho|listening)/[^"\']+\.mp3)',
                                read_html(p)):
                urls[f"aud/{u}"] = f"{MEDIA}/{u}"
        if rel.startswith("pho/") and p.exists():  # the answer page of the listening proficiency exercise
            for name in re.findall(r'href="(\d\d_lprof_ans\.html)"', read_html(p)):
                urls[f"pho/{name}"] = f"{FI}/html/pho/{name}"
    for n, *_ in CHAPTERS:  # recordings the page should link but does not (curated audio fixes)
        for fix in curated(n).get("phonetics", {}).get("audio", []):
            urls[f"aud/pho/{fix['use']}.mp3"] = f"{MEDIA}/pho/{fix['use']}.mp3"
    urls |= {rel: url for rel, url in site_assets(raw).items() if builds_substitute(rel)}
    return dict(sorted(urls.items()))


def _urls(raw: Path, review: bool) -> dict[str, str]:
    return review_input_urls(raw) if review else input_urls(raw)


def fetch(raw: Path, review: bool = False) -> int:
    """Download missing inputs (pages first, then what they link to). Returns the number downloaded."""
    n = 0
    for _ in range(2):  # second pass: grammar pages and recordings named by the pages
        for rel, url in _urls(raw, review).items():
            p = raw / rel
            if p.exists():
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=120) as r:
                p.write_bytes(r.read())
            n += 1
    return n


def pins(review: bool = False) -> dict:
    return json.loads((REVIEW_INPUTS if review else INPUTS).read_text(encoding="utf-8"))


def verify(raw: Path, review: bool = False) -> None:
    """Every pinned input present with its SHA-256, and no input the pages link to left unpinned."""
    pinned = pins(review)["files"]
    wanted = _urls(raw, review)
    if set(wanted) != set(pinned):
        raise SystemExit(f"Inputs differ from the pins: missing pins {sorted(set(wanted) - set(pinned))[:5]}, "
                         f"stale pins {sorted(set(pinned) - set(wanted))[:5]}")
    bad = [rel for rel, p in pinned.items() if not (raw / rel).exists() or sha256(raw / rel) != p["sha256"]]
    if bad:
        raise SystemExit(f"{len(bad)} inputs missing or changed since pinned, e.g. {bad[:5]}. "
                         "Review the change before re-pinning.")


def write_pins(raw: Path, review: bool = False) -> None:
    files = {rel: {"url": url, "sha256": sha256(raw / rel), "bytes": (raw / rel).stat().st_size}
             for rel, url in _urls(raw, review).items()}
    source = "Français interactif (COERLL): review inputs, not read by the build" if review else \
        "Français interactif / Tex's French Grammar (COERLL)"
    (REVIEW_INPUTS if review else INPUTS).write_text(json.dumps({"source": source, "files": files},
                                                                ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# --- parsers -----------------------------------------------------------------------------------------------

def vocabulary(raw: Path, chapter: int) -> list[dict]:
    """The chapter's vocabulary sections: anchor, French topic, English topic, recording URL and rows."""
    t = read_html(raw / f"voc/{chapter:02}.html")
    out = []
    for block in re.split(r'(?=<h2 id="\d+">)', t)[1:]:
        anchor = re.match(r'<h2 id="(\d+)">', block).group(1)
        audio = re.search(r'src="(https://media[^"]+\.mp3)"', block)
        rows, topic, gloss_topic = [], "", ""
        for tr in re.findall(r"<tr>(.*?)</tr>", block, re.DOTALL):
            cells = re.findall(r"<t([hd])[^>]*>(.*?)</t[hd]>", tr, re.DOTALL)
            if len(cells) != 2:
                continue
            (kind, a), (_, b) = cells
            a, b = clean(a), clean(b)
            if kind == "h":
                topic, gloss_topic = a, b
            elif gloss_topic in ("...", "…"):  # two French columns "infinitive: form ..." (irregular participles)
                for cell in (a, b):
                    if m := re.fullmatch(r"([^:]+):\s*(.+?)\s*(?:\.\.\.|…)?", cell):
                        rows.append((m.group(2), f"{m.group(1)} (passé composé)"))
            elif a and not b and (m := re.fullmatch(r"(\d+)\s+(.+)", a)):  # number lists: "21 vingt et un"
                rows.append((m.group(2).replace(", ", " / "), m.group(1)))
            elif a and b:
                rows.append((a, b))
        if rows:
            while any(s["anchor"] == anchor for s in out):  # publisher exception: two lists under one id
                anchor += "b"
            out.append({"anchor": anchor, "topic": topic, "gloss_topic": gloss_topic,
                        "audio": audio.group(1) if audio else None, "rows": rows})
    return out


ALT = re.compile(r"\s+/\s+")  # "A / B"; "A/B" with one-sided spacing is an in-word slash (_in_word)
# notes that are not part of an answer: gender/number marks, [slang], a footnote star
NOTE_MARK = re.compile(r"\s*\((?:f|m|f pl|m pl|pl|invariable)\)|\s*\[[^\]]*\]|\s+\*$")
# a bracketed ending: "algérien(ne)", "africain (e)", "Prénom(s)": the form with and without it
SUFFIX = re.compile(r"(?<=\w)\s?\((e|ne|le|se|s|es|x)\)")
DATE = r"le (?:premier|1er|\d+) \w+"
IN_WORD = re.compile(r"(?<=\S)\s?/(?=\S)|(?<=\S)/\s?(?=\S)")  # "il/elle", "un/une", "right/left"


def _brackets(form: str) -> list[str]:
    """The answers one written form stands for. A bracketed ending gives both forms; a bracket that restates the
    form ("du vin blanc (du blanc)", "Comment tu t'appelles? (Comment t'appelles-tu?)") is an alternative; a short
    complement ("un tableau (noir)", "à côté (de)") is optional; a longer bracket is a note ("une école (6 ans à 11
    ans)", "une quiche (lorraine, au saumon, etc.)")."""
    form = NOTE_MARK.sub("", form).strip()
    m = SUFFIX.search(form)
    if m:
        return [*_brackets(form[:m.start()] + form[m.end():]), *_brackets(form[:m.start()] + m.group(1) + form[m.end():])]
    m = re.search(r"\s*\(([^()]*)\)", form)
    if not m:
        return [form] if form else []
    inner, bare = m.group(1).strip(), " ".join((form[:m.start()] + " " + form[m.end():]).split())
    bare = re.sub(r"\s+([?!.])", r"\1", bare)
    if not bare:  # the whole row is bracketed: a proverb or an example ("(Qui cherche, trouve!)")
        return _brackets(inner)
    shared = {w for w in re.findall(r"\w{4,}", inner.lower())} & {w for w in re.findall(r"\w{4,}", bare.lower())}
    if inner.split()[0].lower() == bare.split()[0].lower() or shared:
        return [*_brackets(bare), *_brackets(inner)]
    if len(inner.split()) <= 3 and not re.search(r"[,\d?]|etc", inner) and not any(w[0].isupper() for w in inner.split()):
        full = " ".join((form[:m.start()] + " " + inner + " " + form[m.end():]).split())
        return [*_brackets(bare), *_brackets(re.sub(r"\s+([?!.])", r"\1", full))]
    return _brackets(bare)


# word pairs a slash may join inside a phrase ("il/elle", "un/une", "his/her"); any other in-word slash ("une/de
# la laitue", "à mi-temps/à plein temps") is ambiguous and needs a curated entry in data/fi_course/chNN.json
IN_WORD_PAIRS = {("il", "elle"), ("ils", "elles"), ("un", "une"), ("le", "la"), ("his", "her"), ("he", "she"),
                 ("man", "woman"), ("right", "left"), ("droite", "gauche"), ("well", "poorly")}


def _in_word(form: str) -> list[str]:
    """'Comment s'appelle-t-il/elle?' -> both sentences: a slash inside a phrase joins two single words (split at
    spaces, hyphens and apostrophes) of a known pair (IN_WORD_PAIRS)."""
    form = re.sub(r"(?<=\w)/ (?=\w)", "/", form)  # "un/ une comptable"
    m = IN_WORD.search(form)
    if not m:
        return [form]
    left = re.search(r"[^\s'’/-]+$", form[:m.start()])
    right = re.match(r"[^\s'’/?!.,;:()-]+", form[m.end():])
    if not left or not right or (left.group(0).lower(), right.group(0).lower()) not in IN_WORD_PAIRS:
        raise ValueError(f"in-word slash needs a curated entry: {form!r}")
    head, tail = form[:left.start()], form[m.end() + right.end():]
    if IN_WORD.search(tail):
        raise ValueError(f"in-word slash needs a curated entry: {form!r}")
    return [head + left.group(0) + tail, head + right.group(0) + tail]


def accepted_forms(target: str) -> list[str] | None:
    """The answers a vocabulary row accepts, or None if it is a cue rather than a complete form (an ellipsis to
    complete, a slot such as 'quelqu'un'). 'A / B' accepts either; see _brackets and _in_word for the rest."""
    if any(m in target for m in ("...", "…", "_")):
        return None
    out: list[str] = []
    for alt in ALT.split(target.strip().rstrip("/").strip()):
        for f in _brackets(alt):
            for g in _in_word(f):
                if re.search(r"\betc\b", g):  # an open list ("avoir mal à la tête, au dos, etc"): a cue
                    return None
                if g and g not in out:
                    out.append(g)
    return out or None


def row_items(target: str, gloss: str) -> list[dict]:
    """The practice items for one vocabulary row (prompt = the English, answers = the accepted French). A row that
    pairs several forms with as many glosses ("le printemps / au printemps" = "spring / in the spring", "sur votre
    droite/gauche" = "on your right/left") gives one item per pair; otherwise one item accepts every form. A pattern
    to complete is self-assessed; a row ending "+ infinitif" asks for the expression; a footnote gives no item."""
    target, gloss = target.strip(), re.sub(r"\s+\*$", "", gloss.strip())
    if target.startswith("*"):
        return []
    if m := re.fullmatch(r"(.+?)\s*\+\s*infinitif", target):
        return [{"prompt": gloss, "answers": [m.group(1)], "reference": target}]
    if m := re.fullmatch(rf"(.+?), ({DATE})|({DATE}), (.+)", NOTE_MARK.sub("", target)):  # a holiday and its date
        name = m.group(1) or m.group(4)
        return [{"prompt": gloss, "answers": [*accepted_forms(name), NOTE_MARK.sub("", target)], "reference": target}]
    forms = accepted_forms(target)
    if forms is None:
        return [{"prompt": gloss, "grading": "self", "reference": target,
                 "cues": "Complete the pattern about yourself, then compare."}]
    t_alts = [a for a in ALT.split(target.rstrip("/").strip()) if a]
    words = [len(NOTE_MARK.sub("", a).split()) for a in t_alts]
    if len(t_alts) > 1 and (
            (words[0] >= 3 and max(words[1:]) == 1)  # "un lecteur DVD / MP3": the pieces share a head
            or (words[0] == 1 and words[-1] >= 2 and "'" not in t_alts[0])  # "avec / sans sous-titres": a tail
            or any(re.search(r"\b(le|la|les|un|une|des|de|du|à|au|aux|en)$", a) for a in t_alts[:-1])):
        raise ValueError(f"the forms share words; needs a curated entry: {target!r}")
    g_alts = [a for a in ALT.split(gloss.rstrip("/").strip()) if a]
    try:
        if len(t_alts) == 1 and IN_WORD.search(NOTE_MARK.sub("", target)):
            t_alts = _in_word(NOTE_MARK.sub("", target))
        if len(g_alts) == 1 and IN_WORD.search(gloss):
            g_alts = _in_word(gloss)
    except ValueError:
        pass
    if 1 < len(t_alts) != len(g_alts) > 1:
        raise ValueError(f"forms and glosses do not pair up; needs a curated entry: {target!r} = {gloss!r}")
    if 1 < len(t_alts) == len(g_alts) and len(set(g_alts)) == len(g_alts):
        return [{"prompt": g, "answers": accepted_forms(t) or [], "reference": t} for t, g in zip(t_alts, g_alts)]
    return [{"prompt": gloss, "answers": forms, "reference": target}]


def tex_page(raw: Path, slug: str) -> dict:
    """One Tex's French Grammar page: title, explanation sections (heading, body) and the fill-in Texercise."""
    t = read_html(raw / f"tex/{slug}.html")
    title = clean(re.search(r"<title>(.*?)</title>", t, re.DOTALL).group(1))
    content = t[t.index("<!-- content -->"):t.index("<!-- END content -->")]
    content = re.sub(r'<table border=0 cellpadding=1 cellspacing=1>.*?</table>', "", content, count=1, flags=re.DOTALL)
    sections, heading = [], title.split(":", 1)[-1].strip()
    for part in re.split(r'(<a name="[^"]+"><span class="tb_blk">.*?</span></a>)', content):
        m = re.match(r'<a name="[^"]+"><span class="tb_blk">(.*?)</span></a>', part)
        if m:
            heading = clean(m.group(1))
            continue
        # one line per table row, so conjugation tables and dialogues keep their shape
        part = re.sub(r"</tr>", "\n", part, flags=re.IGNORECASE)
        lines = [clean(x) for x in re.split(r"\n|<br\s*/?>\s*<img[^>]*>\s*<br\s*/?>", part)]
        body = "\n".join(x for x in lines if x)
        if body:
            sections.append((heading, body))
    ex = None
    if "<!-- texercises -->" in t:
        tx = t[t.index("<!-- texercises -->"):t.index("<!-- END texercises -->")]
        instr = re.search(r"<td align=left colspan=2>(.*?)</td>", tx, re.DOTALL)
        items = [clean(x) for x in re.findall(
            r"<td width=\d+ align=left valign=top[^>]*>(.*?)<(?:br|input)", tx, re.DOTALL)]
        radio = 'type="radio"' in tx
        ex = {"instructions": clean(instr.group(1)) if instr else "", "items": items,
              "kind": "listening-choice" if radio else "fill-in"}
    return {"slug": slug, "title": title, "sections": sections, "texercise": ex}


class _PageEvents(HTMLParser):
    """A publisher page body as a flat stream of events: ("AUDIO", url), ("HEAD", text) for a heading, ("ROW",
    text) for a table row or list item, ("TEXT", text) for any other block of text. Table rows also keep their
    cells (`cells`, by event index). Scripts are skipped (chapters 07 and 09 initialise their players inline);
    struck-through letters (the answer key of chapter 11) are written in [brackets], underlined letters (the e
    muet of chapter 11) with a combining low line."""

    BLOCK = frozenset({"p", "div", "br", "h1", "h2", "h3", "h4", "center"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events: list[tuple[str, str]] = []
        self.cells: dict[int, list[str]] = {}
        self.buf: list[str] = []
        self.row: list[str] | None = None
        self.skip = self.table = self.lists = 0
        self.in_audio = False
        self.head: str | None = None
        self.spans: list[str | None] = []
        self.under = 0

    def flush(self) -> None:
        text = " ".join("".join(self.buf).split())
        self.buf = []
        if self.row is not None:
            if text:
                if not self.row:
                    self.row.append("")
                self.row[-1] = f"{self.row[-1]} {text}".strip()
            return
        if re.search(r"\w", text):  # a stray ";" after a player (chapter 11) is no text
            kind = "HEAD" if self.head else "ROW" if (self.table or self.lists) else "TEXT"
            self.events.append((kind, text))

    def end_row(self) -> None:
        self.flush()
        if self.row is not None:
            cells, self.row = self.row, None
            if any(cells):
                self.cells[len(self.events)] = cells
                self.events.append(("ROW", " ".join(c for c in cells if c)))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "audio":
            self.flush()
            self.in_audio = True
        elif tag == "source" and self.in_audio:
            self.events.append(("AUDIO", a.get("src") or ""))
        elif tag == "table":
            self.end_row()
            self.table += 1
        elif tag in ("ol", "ul"):
            self.flush()
            self.lists += 1
        elif tag == "tr":
            self.end_row()
            self.row = []
        elif tag in ("td", "th"):
            if self.row is not None:
                self.flush()
                self.row.append("")  # the cell's position, kept when it is empty
        elif tag == "li":
            self.flush()
        elif tag == "h2" or (tag == "span" and "phd" in (a.get("class") or "")):
            self.flush()
            self.head = tag
        elif tag in ("span", "u"):
            style = f"{a.get('class') or ''} {a.get('style') or ''}"
            mark = ("struck" if "strikethrough" in style or "line-through" in style
                    else "under" if tag == "u" or "underline" in style else None)
            self.spans.append(mark)
            if mark == "struck":
                self.buf.append("[")
            elif mark == "under":
                self.under = len(self.buf)
        elif tag in self.BLOCK:
            self.flush()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        elif tag == "audio":
            self.in_audio = False
        elif self.head == tag:
            self.flush()
            self.head = None
        elif tag in ("span", "u"):
            mark = self.spans.pop() if self.spans else None
            if mark == "struck":
                self.buf.append("]")
            elif mark == "under":  # an underlined letter keeps its mark: e̲
                self.buf[self.under:] = ["".join(c + "\u0332" if c.strip() else c for c in "".join(self.buf[self.under:]))]
        elif tag == "table":
            self.end_row()
            self.table -= 1
        elif tag in ("ol", "ul"):
            self.flush()
            self.lists -= 1
        elif tag == "tr":
            self.end_row()
        elif tag in ("td", "th") or tag == "li" or tag in self.BLOCK:
            self.flush()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag == "audio":
            self.in_audio = False

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def page_events(path: Path) -> tuple[list[tuple[str, str]], dict[int, list[str]]]:
    """The events of a publisher page's body (_PageEvents) and the cells of its table rows."""
    t = read_html(path)
    start = t.index(">", t.index("field--name-body")) + 1
    p = _PageEvents()
    p.feed(t[start:t.index("</article>", start)])
    p.flush()
    p.end_row()
    return p.events, p.cells


def _stem(url: str) -> str:
    return url.rsplit("/", 1)[1].removesuffix(".mp3")


_EXAMPLE_END = re.compile(r"^(\d+\.\s+\D|[A-D]\.\s)|:$")  # a numbered rule, a new part, or text introducing one


def phonetics(raw: Path, chapter: int) -> dict:
    """The chapter's phonetics lesson: title, prose (heading, paragraph), the recorded examples and the rows no
    recording precedes. A clip is a recording, the rows after it (or, without rows, the short example lines
    after it) and the rule it illustrates (`cue`: the last line of text before it). Rows without a recording
    are prose, except after an "Answers ..." link: those are an exercise (chapter 01's accents) that a curated
    task must take (Course.phonetics)."""
    path = raw / f"pho/{chapter:02}.html"
    title = clean(re.search(r'<h1 class="title">(.*?)</h1>', read_html(path), re.DOTALL).group(1))
    ev, _ = page_events(path)
    prose, clips, loose, heading, last_text, exercise = [], [], [], title, "", False
    i = 0
    while i < len(ev):
        kind, value = ev[i]
        if kind == "AUDIO":
            clip = {"audio": value, "stem": _stem(value), "heading": heading, "cue": last_text, "lines": []}
            j = i + 1
            if j + 1 < len(ev) and ev[j][0] == "HEAD" and ev[j + 1][0] == "ROW":  # a table headed by its sound
                clip["lines"].append(ev[j][1])
                j += 1
            while j < len(ev) and ev[j][0] == "ROW":
                clip["lines"].append(ev[j][1])
                j += 1
            if j == i + 1:  # no rows: the example lines that follow, up to the next rule
                while j < len(ev) and ev[j][0] == "TEXT" and (ev[j][1] == "example:" or len(ev[j][1]) <= 100
                                                              and not _EXAMPLE_END.search(ev[j][1])):
                    if ev[j][1] != "example:":
                        clip["lines"].append(re.sub(r"^example:\s*", "", ev[j][1]))
                    j += 1
            if j < len(ev) and ev[j][0] == "TEXT":  # a passage read on the recording (chapter 13)
                clip["after"] = ev[j][1].removesuffix("Answers ...").strip()
            clips.append(clip)
            last_text, exercise, i = "", False, j
            continue
        if kind == "HEAD":
            heading, last_text, exercise = value, "", False
        elif kind == "TEXT" and value.endswith("Answers ..."):
            exercise = True
            if value != "Answers ...":
                prose.append((heading, value.removesuffix("Answers ...").strip()))
        elif kind == "TEXT":
            prose.append((heading, value))
            last_text, exercise = value, False
        elif kind == "ROW" and exercise:
            loose.append({"heading": heading, "cue": last_text, "row": value})
        elif kind == "ROW":
            prose.append((heading, value))
        i += 1
    return {"title": title, "prose": prose, "clips": clips, "rows": loose}


def answer_key(raw: Path, chapter: int) -> list[list[str]]:
    """The publisher's answer page for the chapter's listening proficiency exercise (pho/NN_lprof_ans.html): its
    rows, as cells (a list item or a text block is one cell). Deleted letters are in [brackets]."""
    ev, cells = page_events(raw / f"pho/{chapter:02}_lprof_ans.html")
    return [cells.get(k, [v]) for k, (kind, v) in enumerate(ev) if kind in ("ROW", "TEXT")]


def _expand(answer: str) -> list[str]:
    """One H5P blank's accepted answers. '/' separates alternatives (H5P syntax), but the publisher also wrote
    word choices inside one sentence ("Les hommes sont plus/aussi/moins intelligents que les femmes."): when a
    piece is not a complete alternative (only the outer pieces carry the rest of the sentence) it is expanded
    into full sentences. "un(e) bon(ne)" and "allé(e)" accept the form with and without the bracketed letters."""
    answer = " ".join(answer.split())
    if ":" in answer and not re.search(r"\d:\d", answer):  # "answer:tip" (H5P tip)
        answer = answer.split(":", 1)[0].strip()
    if " / " in answer:
        forms = [f.strip() for f in answer.split(" / ")]
    elif "/" in answer and len(answer.split()) > 2 and len(answer.split("/")) > 2:
        # head + first choice / middle choices / last choice + tail: the choices have the middle's length
        pieces = [p.strip() for p in answer.split("/")]
        k = len(pieces[1].split())
        head, first = pieces[0].rsplit(" ", 1)
        last_words = pieces[-1].split()
        choices = [first, *pieces[1:-1], " ".join(last_words[:k])]
        tail = " ".join(last_words[k:])
        forms = [" ".join(f"{head} {c} {tail}".split()) for c in choices]
    else:
        forms = [f.strip() for f in answer.split("/")]
    out = []
    for f in forms:
        for g in ([f, re.sub(r"\((\w{1,3})\)", r"\1", f), re.sub(r"\(\w{1,3}\)", "", f)] if re.search(r"\(\w{1,3}\)", f)
                  else [f]):
            g = " ".join(g.split())
            if g and g not in out:
                out.append(g)
    return out


def testez_vous(raw: Path, chapter: int) -> list[dict]:
    """The chapter's "Testez-vous!" self-tests: one per grammar point, with the publisher's keys. Each
    paragraph is one item; a paragraph with several blanks gives one item per blank (the others shown as …)."""
    p = raw / f"tv/{chapter:02}.html"
    if not p.exists():
        return []
    t = read_html(p)
    d, _ = json.JSONDecoder().raw_decode(t[t.index("{", t.index("H5PIntegration")):])
    out = []
    for cid, v in d["contents"].items():
        j = json.loads(v["jsonContent"])
        md = v.get("metadata") or {}
        items = []
        for q in j["questions"]:
            for para in re.split(r"</p>\s*<p>|<br\s*/?>|\n", q):
                blanks = list(re.finditer(r"\*([^*]+)\*", para))
                for k, b in enumerate(blanks):
                    shown = "".join(
                        ("____" if i == k else "…") if isinstance(seg, re.Match) else seg
                        for i, seg in _segments(para, blanks))
                    filled = "".join(  # the other blanks with their keys: the item alone, for the chapter quiz
                        ("____" if i == k else html.unescape(_expand(seg.group(1))[0])) if isinstance(seg, re.Match)
                        else seg for i, seg in _segments(para, blanks))
                    key = html.unescape(clean(b.group(1)))
                    items.append({"prompt": clean(shown), "answers": _expand(key), "key": key, "alone": clean(filled)})
        lic = md.get("license"), md.get("licenseVersion")
        out.append({"id": cid, "title": clean(v["title"]), "instructions": clean(j.get("text", "")),
                     "license": f"{lic[0]} {lic[1]}" if lic[0] == "CC BY" and lic[1] else "CC BY 3.0 (page footer)",
                     "items": items})
    return out


def _segments(para: str, blanks: list) -> list:
    """The paragraph as text pieces and blank matches, in order, with a running blank index."""
    out, pos = [], 0
    for i, b in enumerate(blanks):
        out.append((None, para[pos:b.start()]))
        out.append((i, b))
        pos = b.end()
    out.append((None, para[pos:]))
    return [(i if i is not None else -1, seg) for i, seg in out]


def listening(raw: Path, chapter: int) -> list[tuple[str, str]]:
    """(exercise title, recording URL) for the chapter's listening page, in page order."""
    if chapter not in LISTENING_CHAPTERS:
        return []
    t = read_html(raw / f"listening/{chapter:02}.html")
    out = []
    for m in re.finditer(r"(?:<h\d[^>]*>|<p[^>]*>|<strong>|<b>)\s*((?:Exercice|Dictogloss)[^<]{1,80})<.*?"
                         r'src="(https://media[^"]+\.mp3)"', t, re.DOTALL):
        out.append((clean(m.group(1)), m.group(2)))
    return out


def _transcript(block: str) -> list[tuple[str, str]]:
    """(who, line) pairs of one transcript view: who is "" for the interviewer (span "ti") and the speaker's name
    for their lines (span "ts", written "Name: line"). Some pages leave spans unclosed, so a line runs to the next
    span; empty spans are dropped."""
    parts = re.split(r'<span class="(ti|ts)">', block)
    out = []
    for cls, s in zip(parts[1::2], parts[2::2]):
        s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()
        if not s:
            continue
        m = re.match(r"([^:]{1,30}):\s*(.*)", s) if cls == "ts" else None
        out.append((m.group(1).strip(), m.group(2)) if m else ("", s) if cls == "ti" else ("?", s))
    return out


def interview_pages(raw: Path, n: int, topic: str) -> list[tuple[str, str]]:
    """The chapter's interview video pages on one topic, in the outline's order: (speaker label, path under raw).
    `topic` is the slug the pages end with, unaccented ("je-me-presente")."""
    out = []
    for href, label in toc_links(raw, n):
        url = asset_url(href)
        rel = review_path(url)
        slug = _unaccent(urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[1]))
        if rel and "-interviews-" in slug and slug.endswith(f"-{topic}"):
            out.append((label, rel))
    return out


def interview(path: Path) -> dict[str, list[tuple[str, str]]]:
    """An interview video page's transcript, French ("fr") and the English translation ("en", empty on some
    pages), as (who, line) pairs (see _transcript)."""
    page = read_html(path)
    out = {}
    for key, view in (("fr", "transcript_view"), ("en", "translation_view")):
        blocks = re.findall(rf'<div class="{view}"><p class="trans">(.*?)</p>\s*</div>', page, re.DOTALL)
        if len(blocks) != 1:
            raise ValueError(f"{path.name}: {len(blocks)} {view} blocks")
        out[key] = _transcript(blocks[0])
    if not out["fr"] or {w for w, _ in out["fr"]} - {""} == set():
        raise ValueError(f"{path.name}: no speaker lines in the French transcript")
    return out


# --- textbook ----------------------------------------------------------------------------------------------

def in_textbook(pdf: Path, page: int, quote: str, cache: dict) -> bool:
    """Is `quote` on that page of the textbook (whitespace, apostrophe and quote styles ignored)? The narrow
    sidebar columns break words across lines with a hyphen ("ex-\\nchange") among real ones ("baby-\\nsitter"),
    so a quote that does not match as printed is compared with the hyphens dropped from both."""
    if page not in cache:
        text = _squash(textbook_page(pdf, page))
        cache[page] = (text, text.replace("-", ""))
    q = _squash(quote)
    return q in cache[page][0] or q.replace("-", "") in cache[page][1]


# --- the course --------------------------------------------------------------------------------------------

def _unaccent(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", _squash(s)) if not unicodedata.combining(c))


def curated(chapter: int) -> dict:
    p = CURATED / f"ch{chapter:02}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _key(s: str) -> str:
    return re.sub(r"[^a-zà-ÿ]+", "", s.lower().split(". ", 1)[-1] if re.match(r"\d+\.\d+\.", s) else s.lower())


def match_tests(points: list[tuple[str, str]], tests: list[dict]) -> dict[str, dict]:
    """Testez-vous set for each grammar point (slug), matched by title. A set matches the point whose label
    shares the longest common prefix with it (titles are the Tex page titles, sometimes cut short)."""
    from difflib import SequenceMatcher
    out: dict[str, dict] = {}
    for test in tests:
        tk = _key(test["title"])
        best = max(points, key=lambda p: SequenceMatcher(None, tk, _key(p[1])).ratio())
        if SequenceMatcher(None, tk, _key(best[1])).ratio() < 0.6 or best[0] in out:
            raise ValueError(f"Testez-vous set {test['title']!r} has no unique grammar point")
        out[best[0]] = test
    return out


def placed_tests(n: int, by_point: dict[str, dict]) -> dict[str, dict]:
    """The self-tests by grammar point after the curated moves (chNN.json `testez_vous[cid].point`): a set whose
    items drill another point than its title names is placed under that point and takes the title of the set it
    replaces there (the publisher's title is kept as `published_title`). Moves must be a permutation of the
    title matches, so no point loses or gains a set."""
    moves = {cid: fix["point"] for cid, fix in curated(n).get("testez_vous", {}).items() if "point" in fix}
    if not moves:
        return by_point
    by_id = {t["id"]: (slug, t) for slug, t in by_point.items()}
    if set(moves) - set(by_id) or sorted(moves.values()) != sorted(by_id[c][0] for c in moves):
        raise ValueError(f"ch{n:02}: testez_vous moves must swap matched sets among their points: {moves}")
    out = dict(by_point)
    for cid, point in moves.items():
        out[point] = {**by_id[cid][1], "title": by_point[point]["title"], "published_title": by_id[cid][1]["title"]}
    return out


def encode_audio(src: Path, dest: Path) -> None:
    """32 kbit/s mono AAC (speech), deterministic for a given ffmpeg build (bitexact, no metadata)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-map_metadata", "-1", "-ac", "1", "-ar", "22050",
                    "-c:a", "aac", "-b:a", "32k", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                    "-movflags", "+faststart", str(dest)], check=True)


class Course(LessonPath):
    """Writes the French course into an open pack (schema.sql), chapter by chapter."""

    def __init__(self, con: sqlite3.Connection, raw: Path, audio_dir: Path):
        super().__init__(con, "fi-site")
        self.raw, self.audio_dir = raw, audio_dir
        self.pdf = raw / "FrancaisInteractif-textbook.pdf"
        self.pages: dict = {}
        self.docs: dict[str, dict] = {}  # page caches of the site's PDFs (worksheets)
        self.problems: list[str] = []
        self.adaptations: list[tuple[str, str]] = []  # (source, what iBeto changed): corrections, for the credits
        self.tv_sets: dict[str, list[str]] = {"fi-tv": [], "fi-tv-by3": []}
        self.pho_tasks: list[tuple[int, dict]] = []

    # rows
    def audio(self, url: str) -> str:
        rel = url.split("/fi/aud/", 1)[1]
        kind, name = rel.split("/", 1)
        aid = f"fi-{kind[0]}-{name[:-4]}"
        if self.con.execute("SELECT 1 FROM audio WHERE id = ?", (aid,)).fetchone():
            return aid
        file = f"fr/{kind[0]}{name[:-4]}.m4a"
        out = self.audio_dir / file
        encode_audio(self.raw / "aud" / rel, out)
        self.con.execute("INSERT INTO audio VALUES (?,?,?,?,?,?)",
                         (aid, file, out.stat().st_size, sha256(out), url.replace(":443", ""), "fi-site"))
        return aid

    @staticmethod
    def tv_source(test: dict) -> str:
        return "fi-tv-by3" if test["license"].startswith("CC BY 3.0") else "fi-tv"

    def corrected(self, n: int, test: dict) -> str:
        """A self-test's instruction, with the curated correction of the publisher's wording (chNN.json
        `testez_vous`), recorded as an adaptation for the credits."""
        fix = curated(n).get("testez_vous", {}).get(test["id"], {}).get("instructions")
        if not fix:
            return test["instructions"]
        if fix["page"] != test["instructions"]:
            raise ValueError(f"ch{n:02} {test['id']}: the publisher's instruction is {test['instructions']!r}")
        self.adaptations.append((self.tv_source(test), f"ch{n:02} “{test['title']}”: {fix['note']}"))
        return fix["use"]

    def quoted(self, page: int, quote: str, where: str, document: str | None = None) -> None:
        """`quote` is on that page of the textbook or of `document` (a pinned site PDF, path under raw)."""
        pdf, cache = (self.raw / document, self.docs.setdefault(document, {})) if document else (self.pdf, self.pages)
        if not in_textbook(pdf, page, quote, cache):
            raise ValueError(f"{where}: not on {document or 'textbook'} page {page}: {quote[:80]!r}")

    def whole(self, document: str) -> str:
        """A pinned site PDF's whole text, squashed, hyphens dropped (for quotes whose page does not matter)."""
        cache = self.docs.setdefault(document, {})
        if "all" not in cache:
            cache["all"] = _squash(subprocess.run(["pdftotext", "-raw", str(self.raw / document), "-"],
                                                  capture_output=True, text=True, check=True).stdout).replace("-", "")
        return cache["all"]

    def book_activity(self, n: int, unit: str, a: dict) -> None:
        """A textbook exercise or culture note adapted for one learner (chNN.json `activities`), or an exercise of
        a site worksheet (`document`, a pinned PDF: chNN.json `substitutes` of form "exercise").

        `quote` (the exercise's instruction or the note's heading) is checked on `page`. `reading` is the text
        the learner reads first, a string or a list of paragraphs, each checked on `page` or on one of
        `reading_pages`; it becomes a note before the activity. `errata` are [as printed, corrected] pairs: the
        reading is checked as printed, shown corrected, and each correction is credited."""
        where, doc = f"ch{n:02} {a['id']}", a.get("document")
        source, name = ("fi-site", f"{FI}/sites/default/files/{doc.rsplit('/', 1)[1]}") if doc else ("fi-book", "textbook")
        self.quoted(a["page"], a["quote"], where, doc)
        if a.get("reading"):
            paras = [a["reading"]] if isinstance(a["reading"], str) else a["reading"]
            pages = a.get("reading_pages", [a["page"]])
            for p in paras:
                if not any(in_textbook(self.raw / doc if doc else self.pdf, pg, p,
                                       self.docs.setdefault(doc, {}) if doc else self.pages) for pg in pages):
                    raise ValueError(f"{where} reading: not on {name} pages {pages}: {p[:80]!r}")
            text = "\n\n".join(paras)
            for printed, fixed in a.get("errata", []):
                if printed not in text:
                    raise ValueError(f"{where}: erratum {printed!r} is not in the reading")
                text = text.replace(printed, fixed)
                self.adaptations.append((source, (f"ch{n:02} “{a['title']}”: « {printed} » corrected to "
                                                  f"« {fixed} » ({name} p. {a['page']})")))
            self.note(f"fi-{n:02}-{a['id']}-text", unit, a["title"], name if doc else f"{FI}/toc/{n:02}/", source,
                      [(a["title"], text)])
        elif a.get("errata"):
            raise ValueError(f"{where}: errata without a reading")
        self.activity(f"fi-{n:02}-{a['id']}", unit, a["kind"], a["title"], a["instructions"], a["grading"],
                      a["items"], f"{name} p. {a['page']}" + (f", {a['exercise']}" if a.get("exercise") else ""),
                      source=source)

    # substitutes for the video and worksheet tasks (reviewed in docs/content/fi_excluded_review.csv)
    def substitute(self, n: int, unit: str, s: dict, vocab: list[dict]) -> None:
        """One reviewed substitute (chNN.json `substitutes`; `objective` names its row of the review). Forms:
        "exercise", a worksheet exercise adapted like a textbook one (book_activity); "prep", the vocabulary
        preparation: each list recording to listen to, repeat and write; "list", a vocabulary-in-context task
        done with the list recording instead of the video, its keys checked against the list; "interviews",
        the transcripts of one interview topic, then the worksheet's table and questions."""
        where = f"ch{n:02} {s['objective']}"
        if not s["objective"].startswith(f"x{n:02}-"):
            raise ValueError(f"{where}: not an objective of chapter {n:02}")
        for w in s.get("worksheet", []):
            self.quoted(w["page"], w["quote"], where, w["file"])
        ref = " · ".join(f"{FI}/sites/default/files/{w['file'].rsplit('/', 1)[1]}" for w in s.get("worksheet", []))
        form = s["form"]
        if form == "exercise":
            self.book_activity(n, unit, s)
        elif form == "prep":
            items = [{"prompt": f"« {sec['topic']} »" + (f" ({sec['gloss_topic']})" if sec["gloss_topic"] else "")
                      + "\nPlay the list and repeat each word aloud after the speaker. Then play it again and write "
                        "the words as they are spoken.",
                      "audio": self.audio(sec["audio"]), "reference": "\n".join(t for t, _ in sec["rows"]),
                      "cues": "Check each word you wrote against the list: spelling, accents, the article."}
                     for sec in vocab if sec.get("audio")]
            self.activity(f"fi-{n:02}-prep", unit, "vocabulary", s["title"], s["instructions"], "self", items,
                          f"{ref} · recordings: {FI}/voc/{n:02}/", source="fi-site")
        elif form == "list":
            (sec,) = [v for v in vocab if v["anchor"] == s["list"]]
            listed = {_squash(re.sub(r"\(.*?\)", "", f)).rstrip(".?!") for t, _ in sec["rows"] for f in t.split("/")}
            for i, it in enumerate(s["items"]):
                words = it.get("answers") or re.split(r"[,;\n]\s*", it["reference"])
                if stray := [w for w in words if _squash(w).rstrip(".?!") not in listed]:
                    raise ValueError(f"{where} item {i}: not in the list « {sec['topic']} »: {stray}")
            self.activity(f"fi-{n:02}-{s['id']}", unit, "listening", s["title"], s["instructions"], s["grading"],
                          s["items"], f"{ref} · recording: {FI}/voc/{n:02}/#{sec['anchor']}",
                          source="fi-site", audio=self.audio(sec["audio"]))
        elif form == "interviews":
            self.interviews(n, unit, s, where, ref)
        else:
            raise ValueError(f"{where}: unknown form {form!r}")

    def interviews(self, n: int, unit: str, s: dict, where: str, ref: str) -> None:
        """The topic's transcripts as a note, then: one item per speaker for the worksheet's table (`table`: its
        columns for the French speakers, "fr", and the UT students, "usa"), referenced by lines of that
        speaker's transcript (`rows`, each checked in it); the worksheet's own questions (`discuss`, checked in
        the worksheet); and interview questions put to the learner (`ask`: [question, speaker], the speaker's
        answer as the model; an optional third element is the prompt, when the question is not to be put as
        it stands). A worksheet without a table (true/false statements) has keyed `discuss` items instead
        (`choices`, `answers`), each with the line of the speaker's that decides it (`says`: [speaker, line],
        checked in his or her answers); every speaker is in `rows` or in a `says`. Publisher exception: `relabel` names a page's line whose speaker label was swapped with the
        next line's (in the transcript and its translation); the labels are swapped back and the fix credited."""
        pages = interview_pages(self.raw, n, s["interviews"])
        if not pages:
            raise ValueError(f"{where}: no interview pages for {s['interviews']!r}")
        labels, rows = {label for label, _ in pages}, s.get("rows", {})
        if (covered := set(rows) | {d["says"][0] for d in s.get("discuss", []) if "says" in d}) != labels:
            raise ValueError(f"{where}: speakers {sorted(covered)}, pages of {sorted(labels)}")
        if stray := {f["page"] for f in s.get("relabel", [])} - labels:
            raise ValueError(f"{where}: relabel for pages it does not have: {sorted(stray)}")
        sheets = [w["file"] for w in s["worksheet"]]
        if bool(rows) != ("table" in s):
            raise ValueError(f"{where}: `rows` and `table` go together")
        for cols in s.get("table", {}).values():
            if bad := [c for c in cols.split(" · ") if not any(_squash(c).replace("-", "") in self.whole(f) for f in sheets)]:
                raise ValueError(f"{where}: table columns not in the worksheets: {bad}")
        sections, items, said = [], [], {}
        own = lambda label: _squash(" ".join(x for w, x in said[label] if w))
        for label, rel in pages:
            t = interview(self.raw / rel)
            for fix in (f for f in s.get("relabel", []) if f["page"] == label):
                k = next((k for k, (_, x) in enumerate(t["fr"][:-1]) if _squash(x) == _squash(fix["line"])), None)
                if k is None or t["fr"][k][0] == t["fr"][k + 1][0]:
                    raise ValueError(f"{where}: {label} has no line {fix['line']!r} before another speaker's")
                swapped = (t["fr"][k][0], t["fr"][k + 1][0])
                for lines in (t["fr"], t["en"]):
                    if len(lines) > k + 1 and (lines[k][0], lines[k + 1][0]) == swapped:
                        lines[k], lines[k + 1] = (swapped[1], lines[k][1]), (swapped[0], lines[k + 1][1])
                self.adaptations.append(("fi-site", f"ch{n:02} “{s['title']}”, {label}: {fix['note']}"))
            said[label] = t["fr"]
            line = lambda w, x: f"{w}: {x}" if w else f"Interviewer: {x}"
            sections.append((label, "\n".join(line(w, x) for w, x in t["fr"])))
            if t["en"]:
                sections.append((f"{label} (English translation)", "\n".join(line(w, x) for w, x in t["en"])))
            if label not in rows:
                continue
            if bad := [q for q in rows[label] if _squash(q) not in own(label)]:
                raise ValueError(f"{where}: not in {label}'s answers: {bad}")
            cols = s["table"]["fr" if "-les-fran" in rel else "usa"]
            items.append({"prompt": f"{label}: {cols}", "reference": " … ".join(f"« {q} »" for q in rows[label]),
                          "cues": f"Compare your answers with what {label} says."})
        for d in s.get("discuss", []):
            if not any(_squash(d["quote"]).replace("-", "") in self.whole(f) for f in sheets):
                raise ValueError(f"{where}: not in the worksheets: {d['quote'][:80]!r}")
            if "says" in d and _squash(d["says"][1]) not in own(d["says"][0]):
                raise ValueError(f"{where}: not in {d['says'][0]}'s answers: {d['says'][1]!r}")
            items.append({k: d[k] for k in ("prompt", "reference", "cues", "grading", "choices", "answers") if k in d})
        for question, label, *prompt in s.get("ask", []):
            lines = said[label]
            at = next((k for k, (w, x) in enumerate(lines) if not w and _squash(question) in _squash(x)), None)
            if at is None:
                raise ValueError(f"{where}: {label} is not asked {question!r}")
            answer = []
            for w, x in lines[at + 1:]:
                if not w:
                    break
                answer.append(x)
            items.append({"prompt": prompt[0] if prompt else f"Et vous? {question}",
                          "reference": f"{label}: {' '.join(answer)}",
                          "cues": f"Answer about yourself in French, in a full sentence; {label}'s answer is a model."})
        self.note(f"fi-{n:02}-{s['id']}-text", unit, s["title"], ref, "fi-site", sections)
        self.activity(f"fi-{n:02}-{s['id']}", unit, "reading", s["title"], s["instructions"], "self", items,
                      ref, source="fi-site")

    # pronunciation
    def phonetics(self, n: int, unit: str, spec: dict) -> None:
        """The phonetics lesson (a reading), its recordings as repeat-and-compare items, then the curated tasks
        (`spec["tasks"]`) that take the page's listening exercises, keyed from the publisher's answer page."""
        ph = phonetics(self.raw, n)
        for fix in spec.get("audio", []):  # publisher exception: a player linking the wrong recording
            clip = next(c for c in ph["clips"] if c["stem"] == fix["page"] and c["lines"][:1] == [fix["line"]])
            clip["audio"], clip["stem"] = f"{MEDIA}/pho/{fix['use']}.mp3", fix["use"]
            self.adaptations.append(("fi-site", f"ch{n:02} phonetics: {fix['note']}"))
        title = spec.get("title", {}).get("use", ph["title"])
        if "title" in spec and spec["title"]["page"] != ph["title"]:
            raise ValueError(f"ch{n:02} phonetics: the page title is {ph['title']!r}")
        if "title" in spec:
            self.adaptations.append(("fi-site", f"ch{n:02} phonetics title: {spec['title']['note']}"))
        self.note(f"pho-{n:02}", unit, f"Phonétique: {title}",
                  f"{FI}/html/pho/{n:02}.html" if n else f"{FI}/html/pho/00/", "fi-site",
                  [(title if h == ph["title"] else h, t) for h, t in ph["prose"]])
        taken = {stem for task in spec.get("tasks", []) for stem in task.get("clips", [])}
        if ph["rows"] and not any(t["form"] == "rows-key" for t in spec.get("tasks", [])):
            raise ValueError(f"ch{n:02} phonetics: an exercise no task takes: {ph['rows'][0]['row']!r}")
        repeat = [c for c in ph["clips"] if c["stem"] not in taken]
        if empty := [c["stem"] for c in repeat if not c["lines"]]:
            raise ValueError(f"ch{n:02} phonetics: recordings with nothing to repeat: {empty}")
        self.activity(f"fi-{n:02}-pho", unit, "pronunciation", f"Phonétique: {title}",
                      "Read the rule, play the recording, then say the lines aloud yourself. Compare with the "
                      "recording.", "self",
                      [{"prompt": "\n".join(([c["cue"]] if c["cue"] else []) + c["lines"]), "audio": self.audio(c["audio"]),
                        "reference": None,
                        "cues": f"Did you follow the pattern of “{title if c['heading'] == ph['title'] else c['heading']}” "
                                "as the recording does?"}
                       for c in repeat], f"{FI}/html/pho/{n:02}.html")
        for task in spec.get("tasks", []):
            self.pho_tasks.append((n, task))
            items = self.phonetics_items(n, ph, task)
            self.activity(f"fi-{n:02}-{task['id']}", unit, "pronunciation", task["title"], task["instructions"],
                          task["grading"], items, f"{FI}/html/pho/{n:02}.html · key: {FI}/html/pho/{n:02}_lprof_ans.html"
                          if task["form"] != "pairs" else f"{FI}/html/pho/{n:02}.html")

    def phonetics_items(self, n: int, ph: dict, task: dict) -> list[dict]:
        """A listening exercise's items, built from the page and its answer key (forms: rows-key, columns, pairs,
        struck, paragraph). Every check compares the page with the key; a mismatch raises."""
        clips = {c["stem"]: c for c in ph["clips"]}
        missing = [s for s in task.get("clips", []) if s not in clips]
        if missing:
            raise ValueError(f"ch{n:02} {task['id']}: no recording {missing} on the page")
        form, cues = task["form"], task.get("cues")
        if form == "rows-key":  # rows to correct, the key's rows in the same order
            key = [cells[-1] for cells in answer_key(self.raw, n)]
            rows = [r["row"] for r in ph["rows"]]
            if len(key) != len(rows) or any(_unaccent(k) != _unaccent(r) for k, r in zip(key, rows)):
                raise ValueError(f"ch{n:02} {task['id']}: the key does not match the page's rows")
            return [{"prompt": r, "answers": [k], "reference": k} for r, k in zip(rows, key)]
        if form == "columns":  # numbered words; the column the key writes a word in is its sound
            items, symbols, clip_of = [], None, {}
            for stem in task["clips"]:
                head, *numbers = clips[stem]["lines"]
                clip_of |= {int(x.rstrip(".")): (stem, head) for x in numbers}
            for cells in answer_key(self.raw, n):
                if not cells[0]:
                    symbols = [c for c in cells if c]
                    continue
                num = int(cells[0].rstrip("."))
                filled = [(i, c) for i, c in enumerate(cells[1:]) if c]
                if len(filled) != 1 or len(symbols) != 2:
                    raise ValueError(f"ch{n:02} {task['id']}: key row {cells} has no single answer")
                stem, head = clip_of[num]
                if head.split() != symbols:
                    raise ValueError(f"ch{n:02} {task['id']}: recording {stem} is {head!r}, key says {symbols}")
                word = filled[0][1]
                sym = symbols[0] if filled[0][0] < len(cells) // 2 else symbols[1]
                items.append({"prompt": f"Word {num}", "choices": symbols, "answers": [sym],
                              "reference": f"{num}. {word} {sym}", "audio": self.audio(clips[stem]["audio"])})
            if sorted(i["prompt"] for i in items) != sorted(f"Word {k}" for k in clip_of):
                raise ValueError(f"ch{n:02} {task['id']}: key and page number different words")
            return items
        if form == "pairs":  # the page's pairs; iBeto's key (the publisher shows the pairs only)
            (stem,) = task["clips"]
            pairs = [line.split("/") for line in clips[stem]["lines"]]
            if len(pairs) != len(task["answers"]) or any(a not in p for a, p in zip(task["answers"], pairs)):
                raise ValueError(f"ch{n:02} {task['id']}: answers do not match the page's pairs")
            return [{"prompt": f"Pair {k}", "choices": p, "answers": [a], "audio": self.audio(clips[stem]["audio"]),
                     "reference": f"{' / '.join(p)}: {a} has the nasal vowel"}
                    for k, (p, a) in enumerate(zip(pairs, task["answers"]), 1)]
        if form == "struck":  # sentences; the key strikes the deleted letters
            (stem,) = task["clips"]
            key = [cells[-1] for cells in answer_key(self.raw, n)]
            lines = clips[stem]["lines"]
            if len(key) != len(lines) or any(_squash(re.sub(r"[\[\]]", "", k)).rstrip(".") != _squash(s).rstrip(".")
                                             for k, s in zip(key, lines)):
                raise ValueError(f"ch{n:02} {task['id']}: the key does not match the page's sentences")
            return [{"prompt": s, "reference": k, "cues": cues, "audio": self.audio(clips[stem]["audio"])}
                    for s, k in zip(lines, key)]
        if form == "paragraph":  # a passage read aloud; the key marks its breaks with slashes
            *_, stem = task["clips"]
            text = clips[stem].get("after", "")
            (key,) = [cells[-1] for cells in answer_key(self.raw, n)]
            if _squash(key.replace("/", "")) != _squash(text):
                raise ValueError(f"ch{n:02} {task['id']}: the key is not the page's passage")
            examples = [{"prompt": "Example:\n" + "\n".join(clips[e]["lines"]), "audio": self.audio(clips[e]["audio"]),
                         "reference": "\n".join(clips[e]["lines"]), "cues": "Listen for the breaks marked |."}
                        for e in task["clips"][:-1]]
            return examples + [{"prompt": text, "reference": key, "cues": cues, "audio": self.audio(clips[stem]["audio"])}]
        raise ValueError(f"ch{n:02} {task['id']}: unknown form {form!r}")

    # chapter
    def chapter(self, n: int, title: str) -> None:
        unit = unit_id(n)
        cur = curated(n)
        self.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)", (unit, n, "First year", f"Chapitre {n:02} · {title}",
                                                                 "fi-site"))
        quiz_vocab, quiz_grammar = [], []
        # vocabulary: the lists, then one practice set per section
        vocab = vocabulary(self.raw, n)
        for anchor, spec in cur.get("vocabulary", {}).items():  # lists the site leaves empty, from the textbook
            for target, gloss in spec["rows"]:  # printed "70 soixante-dix" or, `"order": "target"`, "Bonne Année! Happy…"
                self.quoted(spec["page"], f"{target} {gloss}" if spec.get("order") == "target" else f"{gloss} {target}",
                            f"ch{n:02} vocabulary {anchor}")
            vocab.append({"anchor": anchor, "topic": spec["topic"], "gloss_topic": spec["gloss_topic"], "audio": None,
                          "rows": [tuple(r) for r in spec["rows"]], "book": spec["page"]})
            self.adaptations.append(("fi-book", (f"ch{n:02} list “{spec['topic']}”: the site's list is empty; "
                                                 f"{len(spec['rows'])} rows from textbook p. {spec['page']}")))
        # rows whose accepted forms the rules cannot read (shared words, ambiguous slashes, publisher typos), keyed
        # by the row as the site writes it; a "fix" replaces the listed row, quoted from the textbook page
        fixes = {(a, f["row"]): f for a, lst in cur.get("vocabulary_items", {}).items() for f in lst}
        used = set()
        ord_ = 0
        for sec in vocab:
            for i, (target, gloss) in enumerate(sec["rows"]):
                src = "fi-book" if sec.get("book") else "fi-site"
                if f := fixes.get((sec["anchor"], target)):
                    used.add((sec["anchor"], target))
                    if "fix" in f:
                        self.quoted(f["page"], f["quote"], f"ch{n:02} vocabulary fix {target!r}")
                        self.adaptations.append(("fi-site", (f"ch{n:02} vocabulary “{f['fix'][0]}”: {f['why']} "
                                                             f"(textbook p. {f['page']})")))
                        sec["rows"][i] = target, gloss = tuple(f["fix"])
                        src = "fi-book"
                self.con.execute("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,?)",
                                 (unit, ord_, sec["topic"], target, gloss, src))
                ord_ += 1
        if set(fixes) - used:
            raise ValueError(f"ch{n:02}: curated vocabulary rows not on the page: {sorted(set(fixes) - used)}")
        by_fixed = {tuple(f.get("fix", (f["row"],))): f for f in fixes.values()}
        for sec in vocab:
            by_gloss: dict[str, dict] = {}
            for target, gloss in sec["rows"]:
                f = next((v for k, v in by_fixed.items() if k[0] == target), None)
                for it in (f["items"] if f else row_items(target, gloss)):
                    prev = by_gloss.get(it["prompt"])
                    if prev and prev.get("answers") and it.get("answers"):  # same English, another French form
                        prev["answers"] += [a for a in it["answers"] if a not in prev["answers"]]
                        prev["reference"] = f"{prev.get('reference') or ''} / {it.get('reference') or target}"
                    elif not prev:
                        by_gloss[it["prompt"]] = {"reference": target, **it}
            items = list(by_gloss.values())
            if items:
                self.activity(f"fi-{n:02}-v{sec['anchor']}", unit, "vocabulary",
                              f"Vocabulaire: {sec['topic']}" + (f" ({sec['gloss_topic']})" if sec["gloss_topic"] else ""),
                              "Give the French for each English expression, as the chapter's vocabulary list has it.",
                              "exact", items, f"{FI}/voc/{n:02}/#{sec['anchor']}")
                graded = [i for i in items if i.get("answers")]
                quiz_vocab += [{**i, "prompt": f"Give the French for:\n{i['prompt']}"}
                               for i in graded[:: max(1, len(graded) // 2)][:2]]
        # grammar: Tex's explanation, then the publisher's self-test for that point
        points = toc_grammar(self.raw, n)
        tests = placed_tests(n, match_tests(points, testez_vous(self.raw, n))) if points else {}
        if stray := set(cur.get("testez_vous", {})) - {t["id"] for t in tests.values()}:
            raise ValueError(f"ch{n:02}: curated corrections for self-tests the chapter does not have: {sorted(stray)}")
        for slug, label in points:
            page = tex_page(self.raw, slug)
            self.note(f"tex-{slug}", unit, label.rstrip("."), f"{TEX}/{slug}.html", "tex", page["sections"])
            test = tests.get(slug)
            if test:
                instructions = self.corrected(n, test)
                items = []
                for it in test["items"]:
                    if re.search(r"\betc\b|there are", it["key"]):
                        items.append({"prompt": it["prompt"], "grading": "self", "reference": it["key"],
                                      "cues": "Open answer: compare yours with the model answer."})
                    else:
                        items.append({"prompt": it["prompt"], "answers": it["answers"]})
                published = test.get("published_title", test["title"])
                if published != test["title"]:  # one credits note per swapped pair
                    moved = (self.tv_source(test), f"ch{n:02}: {cur['testez_vous'][test['id']]['note']}")
                    if moved not in self.adaptations:
                        self.adaptations.append(moved)
                self.activity(f"fi-{n:02}-tv-{slug}", unit, "grammar", f"Testez-vous: {test['title']}",
                              instructions, "exact", items, f"{QUIZ}/{n:02}/ ({published})",
                              source=self.tv_source(test))
                self.tv_sets[self.tv_source(test)].append(f"{test['id']} “{published}” (chapter {n:02})")
                first = next((k for k, i in enumerate(items) if i.get("answers")), None)
                if first is not None:  # with the set's instruction and its other blanks filled in
                    quiz_grammar.append({**items[first], "prompt": f"{instructions}\n{test['items'][first]['alone']}"})
            elif slug in cur.get("grammar", {}):  # no publisher self-test: items made from the explanation's examples
                g = cur["grammar"][slug]
                text = _squash(" ".join(b for _, b in page["sections"]))
                for it in g["items"]:
                    if _squash(it["reference"]) not in text:
                        raise ValueError(f"ch{n:02} {slug}: reference not in Tex's page: {it['reference']!r}")
                self.activity(f"fi-{n:02}-tex-{slug}", unit, "grammar", g["title"], g["instructions"], "exact",
                              g["items"], f"{TEX}/{slug}.html", source="tex")
                quiz_grammar += [{**i, "prompt": f"{g['instructions']}\n{i['prompt']}"} for i in g["items"][:1]]
            else:
                self.problems.append(f"ch{n:02} {slug}: no Testez-vous set (explanation only)")
        self.phonetics(n, unit, cur.get("phonetics", {}))
        # listening: the publisher's recordings, keyed by iBeto
        for ltitle, url in listening(self.raw, n):
            stem = url.rsplit("/", 1)[1][:-4]
            spec = cur.get("listening", {}).get(stem)
            if not spec:
                self.problems.append(f"ch{n:02} listening {stem}: not keyed")
                continue
            self.quoted(spec["page"], spec["quote"], f"ch{n:02} {stem}")
            if spec.get("reading"):  # the text the exercise is about, as a reading step before it
                self.quoted(spec["page"], spec["reading"], f"ch{n:02} {stem} reading")
                self.note(f"fi-{n:02}-l-{stem}-text", unit, f"Texte: {ltitle}", f"{FI}/listening/{n:02}/", "fi-book",
                          [(ltitle, spec["reading"])])
            self.activity(f"fi-{n:02}-l-{stem}", unit, "listening", ltitle, spec["instructions"], spec["grading"],
                          spec["items"], f"{FI}/listening/{n:02}/ · textbook p. {spec['page']}",
                          audio=self.audio(url), source="fi-book")
        # textbook activities adapted for one learner: culture notes, readings, practice, communication
        for a in cur.get("activities", []):
            self.book_activity(n, unit, a)
        for sub in cur.get("substitutes", []):
            self.substitute(n, unit, sub, vocab)
        # chapter quiz: a fixed sample of the chapter's own items
        quiz = quiz_vocab[:6] + quiz_grammar[:6]
        if quiz:
            self.activity(f"fi-{n:02}-quiz", unit, "quiz", f"Quiz: chapitre {n:02}",
                          "A short check on the chapter: vocabulary and grammar items from its practice sets, each "
                          "with its set's instruction.",
                          "exact", [dict(i) for i in quiz], f"{FI}/toc/{n:02}/")


def credits(con: sqlite3.Connection, course: Course) -> dict[str, str]:
    """What iBeto made of each part of Français interactif, written from the built pack (counts) and the
    corrections the build applied, so the credits claim no adaptation the pack does not contain."""
    one = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    fixed = {sid: [t for s, t in course.adaptations if s == sid] for sid in SOURCES}
    errors = lambda sid: (f" Corrections and substitutions by iBeto: {'; '.join(fixed[sid])}." if fixed[sid] else "")
    own_keys = [f"chapter {n:02} {t['title']}" for n, t in course.pho_tasks if t["form"] == "pairs"]
    pho_tasks = len(course.pho_tasks)
    glob = lambda pattern: one("SELECT count(*) FROM activity WHERE id GLOB ?", pattern)
    site = (f"{one('SELECT count(*) FROM activity WHERE kind = ? AND source = ?', 'vocabulary', 'fi-site')} vocabulary "
            f"lists ({one('SELECT count(*) FROM unit_vocab WHERE source = ?', 'fi-site')} rows) as typed recall, with "
            f"accepted forms written by iBeto; {one('SELECT count(*) FROM note WHERE id GLOB ?', 'pho-*')} phonetics "
            f"lessons as readings, their recordings as repeat-and-compare items with the rule each illustrates, and "
            f"{pho_tasks} listening exercises keyed from the publisher's answer pages"
            + (f" (key written by iBeto: {', '.join(own_keys)})" if own_keys else "")
            + f"; substitutes for the video and worksheet tasks: {glob('fi-??-int-*')} interview topics as readings of "
            f"the video pages' transcripts with the worksheet's table and questions, {glob('fi-??-prep')} vocabulary "
            f"preparations and {glob('fi-??-vc-*')} vocabulary-in-context tasks done with the list recordings, "
            f"{glob('fi-??-lude-*')} Interlude review exercises adapted for one learner"
            + f"; {one('SELECT count(*) FROM audio WHERE source = ?', 'fi-site')} recordings re-encoded to 32 kbit/s "
            f"AAC; English instructions and self-assessment cues written by iBeto." + errors("fi-site") + f" Licence: {BY3}")
    book = (f"{glob('fi-??-l-*')} textbook listening exercises with the site's recordings: English instructions "
            f"and answer keys written by iBeto from the recordings, the exercise checked against its textbook page; "
            f"{one('SELECT count(*) FROM activity WHERE source = ? AND id NOT GLOB ?', 'fi-book', 'fi-??-l-*')} "
            f"textbook exercises and culture notes adapted for one learner (a situation per item with a model answer "
            f"and self-check cues, or a key; culture notes as readings), each checked against its textbook page; "
            f"{one('SELECT count(*) FROM unit_vocab WHERE source = ?', 'fi-book')} vocabulary rows taken from the "
            f"textbook where the site's list is empty or misprinted." + errors("fi-book") + f" Licence: {BY4}")
    tv = lambda sid, lic: (
        f"{len(course.tv_sets[sid])} sets with the publisher's keys"
        + (f" ({', '.join(course.tv_sets[sid])})" if sid == "fi-tv-by3" else "")
        + ": accepted forms expanded from the keys (alternatives, optional letters), open answers shown with the key "
        "as a model answer, and each chapter quiz repeats one item per set with the set's instruction and its "
        "other blanks filled in." + errors(sid) + f" Licence: {lic}")
    return {"fi-site": site, "fi-book": book, "fi-tv": tv("fi-tv", BY4), "fi-tv-by3": tv("fi-tv-by3", BY3)}


def add_french_course(con: sqlite3.Connection, raw: Path, audio_dir: Path) -> dict:
    """The whole course (chapters 00-13) into `con`; recordings encoded into `audio_dir`. Inputs are verified
    against the pins first. Returns counts and the list of problems (objectives left without practice)."""
    verify(raw)
    for sid, row in SOURCES.items():
        con.execute("INSERT INTO source VALUES (?,?,?,?,?,?)", (sid, *row))
    con.execute("INSERT INTO meta VALUES ('source_sha256', ?)", (sha256(INPUTS),))
    course = Course(con, raw, audio_dir)
    for n, title, *_ in CHAPTERS:
        course.chapter(n, title)
    for alias, topic in PILOT_ALIASES.items():
        con.execute("INSERT INTO unit_alias VALUES (?,?,?)", (alias, unit_id(1), topic))
    for sid, text in credits(con, course).items():
        con.execute("UPDATE source SET changes = ? WHERE id = ?", (text, sid))
    count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return {"units": count("unit"), "words": count("unit_vocab"), "activities": count("activity"),
            "items": count("activity_item"), "notes": count("note"), "audio": count("audio"),
            "problems": course.problems}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["fetch", "pin", "verify"])
    ap.add_argument("--raw", type=Path, default=Path("~/ibeto-data/raw/fi"))
    ap.add_argument("--review", action="store_true", help="the review inputs (fi_review_inputs.json) instead")
    args = ap.parse_args()
    raw, review = args.raw.expanduser(), args.review
    if args.action == "fetch":
        print(f"downloaded {fetch(raw, review)} files")
        verify(raw, review)
        print("all inputs match their pins")
    elif args.action == "pin":
        write_pins(raw, review)
        print(f"pinned {len(pins(review)['files'])} files in {REVIEW_INPUTS if review else INPUTS}")
    else:
        verify(raw, review)
        print("all inputs match their pins")


if __name__ == "__main__":
    main()
