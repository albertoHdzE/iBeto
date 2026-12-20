"""H5P sets as the publishers' pages embed them (`H5PIntegration` JSON): their keyed items, as the publisher keyed
them. The single owner of H5P parsing for every importer (francais_interactif: Testez-vous!; trayectos:
Práctica individual). Guard: tests/test_pack_owners.py.

Item dicts: {"prompt", "answers" (accepted, first = the key as printed), "key", ...}; a choice item also has
"options". Types the app cannot show without images or video (InteractiveVideo, MemoryGame, an image draggable)
are left to the caller to skip: `kind()` names them.
"""

from __future__ import annotations

import html
import json
import re

from ibeto.packs.lesson_path import clean


def integration(page: str) -> dict:
    """The page's `H5PIntegration` object."""
    d, _ = json.JSONDecoder().raw_decode(page[page.index("{", page.index("H5PIntegration")):])
    return d


def contents(page: str) -> list[dict]:
    """The page's H5P sets in page order: {"id", "title", "library", "params", "metadata"}."""
    return [{"id": cid, "title": clean(v["title"]), "library": v["library"].split()[0],
             "params": json.loads(v["jsonContent"]), "metadata": v.get("metadata") or {}}
            for cid, v in integration(page)["contents"].items()]


def expand(answer: str) -> list[str]:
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


def segments(para: str, blanks: list) -> list:
    """The paragraph as text pieces and blank matches, in order, with a running blank index."""
    out, pos = [], 0
    for i, b in enumerate(blanks):
        out.append((None, para[pos:b.start()]))
        out.append((i, b))
        pos = b.end()
    out.append((None, para[pos:]))
    return [(i if i is not None else -1, seg) for i, seg in out]


def blank_items(text: str) -> list[dict]:
    """The `*key*` blanks of an H5P Blanks question or DragText text. Each paragraph (or line) is one item; a
    paragraph with several blanks gives one item per blank (the others shown as …). "alone" is the item with the
    other blanks filled with their keys."""
    items = []
    for para in re.split(r"</p>\s*<p>|<br\s*/?>|\n", text):
        blanks = list(re.finditer(r"\*([^*]+)\*", para))
        for k, b in enumerate(blanks):
            shown = "".join(
                ("____" if i == k else "…") if isinstance(seg, re.Match) else seg
                for i, seg in segments(para, blanks))
            filled = "".join(
                ("____" if i == k else html.unescape(expand(seg.group(1))[0])) if isinstance(seg, re.Match)
                else seg for i, seg in segments(para, blanks))
            key = html.unescape(clean(b.group(1)))
            items.append({"prompt": clean(shown), "answers": expand(key), "key": key, "alone": clean(filled)})
    return items


# --- the other question types (Trayectos' Práctica individual) ----------------------------------------------

UNSHOWN = {"H5P.InteractiveVideo": "video", "H5P.MemoryGame": "image cards"}


def kind(library: str) -> str | None:
    """Why a set of this library cannot be shown in the app (None if it can)."""
    return UNSHOWN.get(library.split()[0])


def true_false(params: dict) -> dict:
    return {"prompt": clean(params["question"]), "answers": ["Verdadero" if params["correct"] == "true" else "Falso"],
            "key": params["correct"], "options": ["Verdadero", "Falso"]}


def multi_choice(params: dict) -> dict:
    options = [clean(a["text"]) for a in params["answers"]]
    right = [clean(a["text"]) for a in params["answers"] if a.get("correct")]
    return {"prompt": clean(params["question"]), "answers": right, "key": right[0], "options": options}


def question_set(params: dict) -> list[dict]:
    """A QuestionSet's TrueFalse and MultiChoice questions (choice items) and Blanks questions (fill-in items, no
    "options"); other kinds raise: none is known to the importers."""
    out = []
    for q in params["questions"]:
        lib = q["library"].split()[0]
        if lib == "H5P.TrueFalse":
            out.append(true_false(q["params"]))
        elif lib == "H5P.MultiChoice":
            out.append(multi_choice(q["params"]))
        elif lib == "H5P.Blanks":
            out += [it for b in q["params"]["questions"] for it in blank_items(b)]
        else:
            raise ValueError(f"QuestionSet question of an unknown kind: {lib}")
    return out


def drag_question(params: dict) -> dict:
    """A DragQuestion board: its text draggables, drop zones (label -> the draggables that are right there) and
    any image draggable (the caller decides whether the set still makes sense without it)."""
    task = params["question"]["task"]
    elements = task["elements"]
    texts = {str(i): clean(e["type"]["params"].get("text", "")) for i, e in enumerate(elements)
             if e["type"]["library"].startswith("H5P.AdvancedText")}
    images = [str(i) for i, e in enumerate(elements) if e["type"]["library"].startswith("H5P.Image")]
    droppable = {str(i) for i, e in enumerate(elements) if e.get("dropZones")}
    zones = [{"label": clean(z.get("label", "")), "correct": [texts.get(c, f"<image {c}>") for c in z.get("correctElements", [])]}
             for z in task["dropZones"]]
    return {"zones": zones, "draggables": [texts[k] for k in texts if k in droppable],
            "labels": [texts[k] for k in texts if k not in droppable], "images": images}


def dictation(params: dict) -> list[dict]:
    """Dictation sentences: the text to write and the recording's path inside the set (content/<id>/...)."""
    return [{"prompt": "", "answers": [clean(s["text"])], "key": clean(s["text"]),
             "sample": s["sample"][0]["path"], "sample_licence": s["sample"][0].get("copyright", {})}
            for s in params["sentences"]]
