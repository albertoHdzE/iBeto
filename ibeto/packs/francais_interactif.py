"""Français interactif (COERLL, UT Austin), 4th edition 2019: the French first-year course, chapters 00-13.

Sources (registered in docs/content/SOURCES.md), all fetched from the publisher and pinned by SHA-256 in
data/fi_inputs.json:

- the chapter tables of contents (toc/NN): vocabulary sections, phonetics topic, grammar points, listening;
- the vocabulary lists (voc/NN), the phonetics lessons (pho/NN) and their recordings, the listening recordings
  (listening/NN), all CC BY 3.0 (page footers);
- Tex's French Grammar (tex/<slug>), the grammar explanations each chapter links to, CC BY 3.0 (page footers);
- the fourth-edition textbook PDF, CC BY 4.0 (title page): exercises, culture notes; used through the curated
  per-chapter files data/fi_course/chNN.json, whose every quoted passage is checked against the PDF page.

The curated files hold what the source does not: answer keys and accepted forms, English instructions for the
phone, self-assessment cues and reference responses. They are iBeto's adaptation and are labelled as such.

    python -m ibeto.packs.francais_interactif fetch --raw ~/ibeto-data/raw/fi   # download + verify pins
    python -m ibeto.packs.francais_interactif pin --raw ~/ibeto-data/raw/fi     # (re)write the pins
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import subprocess
import urllib.request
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

SOURCES = {
    "fi": ("Français interactif, 4th edition (2019), with its Testez-vous! self-tests",
           "Karen Kelton, Nancy Guilloteau, Carl Blyth · COERLL, University of Texas at Austin",
           "CC BY 4.0 (textbook, self-tests) / CC BY 3.0 (website, recordings)", f"{FI}/",
           ("Chapters 00-13: vocabulary lists, phonetics lessons and recordings, listening recordings, textbook "
            "exercises and the publisher's Testez-vous! answer keys, adapted by iBeto for individual phone "
            "practice: English instructions, keys for the listening exercises (written by iBeto from the "
            "recordings and checked against the textbook), accepted forms, self-assessment cues and model "
            "answers written by iBeto; pair and class tasks rewritten for one learner; audio re-encoded to "
            "32 kbit/s AAC. Licences: https://creativecommons.org/licenses/by/4.0/ and "
            "https://creativecommons.org/licenses/by/3.0/")),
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
    return dict(sorted(urls.items()))


def fetch(raw: Path) -> int:
    """Download missing inputs (pages first, then what they link to). Returns the number downloaded."""
    n = 0
    for _ in range(2):  # second pass: grammar pages and recordings named by the pages
        for rel, url in input_urls(raw).items():
            p = raw / rel
            if p.exists():
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=120) as r:
                p.write_bytes(r.read())
            n += 1
    return n


def pins() -> dict:
    return json.loads(INPUTS.read_text(encoding="utf-8"))


def verify(raw: Path) -> None:
    """Every pinned input present with its SHA-256, and no input the pages link to left unpinned."""
    pinned = pins()["files"]
    wanted = input_urls(raw)
    if set(wanted) != set(pinned):
        raise SystemExit(f"Inputs differ from the pins: missing pins {sorted(set(wanted) - set(pinned))[:5]}, "
                         f"stale pins {sorted(set(pinned) - set(wanted))[:5]}")
    bad = [rel for rel, p in pinned.items() if not (raw / rel).exists() or sha256(raw / rel) != p["sha256"]]
    if bad:
        raise SystemExit(f"{len(bad)} inputs missing or changed since pinned, e.g. {bad[:5]}. "
                         "Review the change before re-pinning.")


def write_pins(raw: Path) -> None:
    files = {rel: {"url": url, "sha256": sha256(raw / rel), "bytes": (raw / rel).stat().st_size}
             for rel, url in input_urls(raw).items()}
    INPUTS.write_text(json.dumps({"source": "Français interactif / Tex's French Grammar (COERLL)",
                                  "files": files}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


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


def phonetics(raw: Path, chapter: int) -> dict:
    """The chapter's phonetics lesson: title, prose (heading, paragraph) and the recorded examples (heading,
    recording URL, example lines). The page is read as a sequence of lines: a recording starts a clip, the short
    lines after it are its examples, a paragraph of prose ends it."""
    t = read_html(raw / f"pho/{chapter:02}.html")
    title = clean(re.search(r'<h1 class="title">(.*?)</h1>', t, re.DOTALL).group(1))
    body = t[t.index(">", t.index("field--name-body")) + 1:]
    body = " ".join(body[:body.index("</article>")].split())
    body = re.sub(r'<audio.*?src="([^"]+)".*?</audio>', lambda m: f"\n@@AUDIO {m.group(1)}\n", body, flags=re.DOTALL)
    body = re.sub(r"<source[^>]*>", "", body)
    body = re.sub(r"<h2[^>]*>(.*?)</h2>", lambda m: f"\n@@H2 {clean(m.group(1))}\n", body, flags=re.DOTALL)
    body = re.sub(r"<span class=\"phd\">(.*?)</span>", lambda m: f"\n@@H3 {clean(m.group(1))}\n", body, flags=re.DOTALL)
    body = re.sub(r"</t[dh]>", " ", body)
    body = re.sub(r"</tr>|<br\s*/?>|</p>|<p[^>]*>|</?table[^>]*>|</?tbody>", "\n", body)
    prose, clips, heading = [], [], title
    for line in body.split("\n"):
        if line.startswith("@@AUDIO "):
            clips.append({"heading": heading, "audio": line[8:].strip(), "lines": []})
            continue
        if line.startswith(("@@H2 ", "@@H3 ")):
            heading = line[5:].strip() if line.startswith("@@H2 ") else heading
            if line.startswith("@@H3 ") and clips:
                clips[-1]["lines"].append(line[5:].strip())
            continue
        text = clean(line)
        if not text:
            continue
        if clips and len(text) < 120 and not text.endswith(":") and clips[-1]["heading"] == heading:
            clips[-1]["lines"].append(text)
        else:
            prose.append((heading, text))
    return {"title": title, "prose": prose, "clips": clips}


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
                    key = html.unescape(clean(b.group(1)))
                    items.append({"prompt": clean(shown), "answers": _expand(key), "key": key})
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


# --- textbook ----------------------------------------------------------------------------------------------

def in_textbook(pdf: Path, page: int, quote: str, cache: dict) -> bool:
    """Is `quote` on that page of the textbook (whitespace, apostrophe and quote styles ignored)?"""
    if page not in cache:
        cache[page] = _squash(textbook_page(pdf, page))
    return _squash(quote) in cache[page]


# --- the course --------------------------------------------------------------------------------------------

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


def encode_audio(src: Path, dest: Path) -> None:
    """32 kbit/s mono AAC (speech), deterministic for a given ffmpeg build (bitexact, no metadata)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-map_metadata", "-1", "-ac", "1", "-ar", "22050",
                    "-c:a", "aac", "-b:a", "32k", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                    "-movflags", "+faststart", str(dest)], check=True)


class Course(LessonPath):
    """Writes the French course into an open pack (schema.sql), chapter by chapter."""

    def __init__(self, con: sqlite3.Connection, raw: Path, audio_dir: Path):
        super().__init__(con, "fi")
        self.raw, self.audio_dir = raw, audio_dir
        self.pdf = raw / "FrancaisInteractif-textbook.pdf"
        self.pages: dict = {}
        self.problems: list[str] = []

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
                         (aid, file, out.stat().st_size, sha256(out), url.replace(":443", ""), "fi"))
        return aid

    def quoted(self, page: int, quote: str, where: str) -> None:
        if not in_textbook(self.pdf, page, quote, self.pages):
            raise ValueError(f"{where}: not on textbook page {page}: {quote[:80]!r}")

    # chapter
    def chapter(self, n: int, title: str) -> None:
        unit = unit_id(n)
        cur = curated(n)
        self.con.execute("INSERT INTO unit VALUES (?,?,?,?,?)", (unit, n, "First year", f"Chapitre {n:02} · {title}",
                                                                 "fi"))
        quiz_vocab, quiz_grammar = [], []
        # vocabulary: the lists, then one practice set per section
        vocab = vocabulary(self.raw, n)
        for anchor, spec in cur.get("vocabulary", {}).items():  # lists the site leaves empty, from the textbook
            for target, number in spec["rows"]:
                self.quoted(spec["page"], f"{number} {target}", f"ch{n:02} vocabulary {anchor}")
            vocab.append({"anchor": anchor, "topic": spec["topic"], "gloss_topic": spec["gloss_topic"], "audio": None,
                          "rows": [tuple(r) for r in spec["rows"]]})
        # rows whose accepted forms the rules cannot read (shared words, ambiguous slashes, publisher typos), keyed
        # by the row as the site writes it; a "fix" replaces the listed row, quoted from the textbook page
        fixes = {(a, f["row"]): f for a, lst in cur.get("vocabulary_items", {}).items() for f in lst}
        used = set()
        ord_ = 0
        for sec in vocab:
            for i, (target, gloss) in enumerate(sec["rows"]):
                if f := fixes.get((sec["anchor"], target)):
                    used.add((sec["anchor"], target))
                    if "fix" in f:
                        self.quoted(f["page"], f["quote"], f"ch{n:02} vocabulary fix {target!r}")
                        sec["rows"][i] = target, gloss = tuple(f["fix"])
                self.con.execute("INSERT INTO unit_vocab VALUES (?,?,?,?,?,NULL,'fi')",
                                 (unit, ord_, sec["topic"], target, gloss))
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
                quiz_vocab += graded[:: max(1, len(graded) // 2)][:2]
        # grammar: Tex's explanation, then the publisher's self-test for that point
        points = toc_grammar(self.raw, n)
        tests = match_tests(points, testez_vous(self.raw, n)) if points else {}
        for slug, label in points:
            page = tex_page(self.raw, slug)
            self.note(f"tex-{slug}", unit, label.rstrip("."), f"{TEX}/{slug}.html", "tex", page["sections"])
            test = tests.get(slug)
            if test:
                items = []
                for it in test["items"]:
                    if re.search(r"\betc\b|there are", it["key"]):
                        items.append({"prompt": it["prompt"], "grading": "self", "reference": it["key"],
                                      "cues": "Open answer: compare yours with the model answer."})
                    else:
                        items.append({"prompt": it["prompt"], "answers": it["answers"]})
                self.activity(f"fi-{n:02}-tv-{slug}", unit, "grammar", f"Testez-vous: {test['title']}",
                              test["instructions"], "exact", items, f"{QUIZ}/{n:02}/ ({test['title']})")
                quiz_grammar += [i for i in items if i.get("answers")][:1]
            elif slug in cur.get("grammar", {}):  # no publisher self-test: items made from the explanation's examples
                g = cur["grammar"][slug]
                text = _squash(" ".join(b for _, b in page["sections"]))
                for it in g["items"]:
                    if _squash(it["reference"]) not in text:
                        raise ValueError(f"ch{n:02} {slug}: reference not in Tex's page: {it['reference']!r}")
                self.activity(f"fi-{n:02}-tex-{slug}", unit, "grammar", g["title"], g["instructions"], "exact",
                              g["items"], f"{TEX}/{slug}.html", source="tex")
                quiz_grammar += g["items"][:1]
            else:
                self.problems.append(f"ch{n:02} {slug}: no Testez-vous set (explanation only)")
        # pronunciation
        ph = phonetics(self.raw, n)
        self.note(f"pho-{n:02}", unit, f"Phonétique: {ph['title']}",
                  f"{FI}/html/pho/{n:02}.html" if n else f"{FI}/html/pho/00/", "fi", ph["prose"])
        clips = [c for c in ph["clips"] if c["lines"]]
        self.activity(f"fi-{n:02}-pho", unit, "pronunciation", f"Phonétique: {ph['title']}",
                      "Play each recording, then say the lines aloud yourself. Compare with the recording.", "self",
                      [{"prompt": "\n".join(c["lines"]), "audio": self.audio(c["audio"]), "reference": None,
                        "cues": f"Did you follow the pattern of “{c['heading']}” as the recording does?"}
                       for c in clips], f"{FI}/html/pho/{n:02}.html")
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
                self.note(f"fi-{n:02}-l-{stem}-text", unit, f"Texte: {ltitle}", f"{FI}/listening/{n:02}/", "fi",
                          [(ltitle, spec["reading"])])
            self.activity(f"fi-{n:02}-l-{stem}", unit, "listening", ltitle, spec["instructions"], spec["grading"],
                          spec["items"], f"{FI}/listening/{n:02}/ · textbook p. {spec['page']}",
                          audio=self.audio(url))
        # textbook activities adapted for one learner: culture notes, readings, practice, communication
        for a in cur.get("activities", []):
            self.quoted(a["page"], a["quote"], f"ch{n:02} {a['id']}")
            if a.get("reading"):
                self.note(f"fi-{n:02}-{a['id']}-text", unit, a["title"], f"{FI}/toc/{n:02}/", "fi",
                          [(a["title"], a["reading"])])
                self.quoted(a["page"], a["reading"], f"ch{n:02} {a['id']} reading")
            self.activity(f"fi-{n:02}-{a['id']}", unit, a["kind"], a["title"], a["instructions"], a["grading"],
                          a["items"], f"textbook p. {a['page']}" + (f", {a['exercise']}" if a.get("exercise") else ""))
        # chapter quiz: a fixed sample of the chapter's own items
        quiz = quiz_vocab[:6] + quiz_grammar[:6]
        if quiz:
            self.activity(f"fi-{n:02}-quiz", unit, "quiz", f"Quiz: chapitre {n:02}",
                          "A short check on the chapter: vocabulary and grammar items from its practice sets.",
                          "exact", [dict(i) for i in quiz], f"{FI}/toc/{n:02}/")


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
    count = lambda t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return {"units": count("unit"), "words": count("unit_vocab"), "activities": count("activity"),
            "items": count("activity_item"), "notes": count("note"), "audio": count("audio"),
            "problems": course.problems}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["fetch", "pin", "verify"])
    ap.add_argument("--raw", type=Path, default=Path("~/ibeto-data/raw/fi"))
    args = ap.parse_args()
    raw = args.raw.expanduser()
    if args.action == "fetch":
        print(f"downloaded {fetch(raw)} files")
        verify(raw)
        print("all inputs match their pins")
    elif args.action == "pin":
        write_pins(raw)
        print(f"pinned {len(pins()['files'])} files in {INPUTS}")
    else:
        verify(raw)
        print("all inputs match their pins")


if __name__ == "__main__":
    main()
