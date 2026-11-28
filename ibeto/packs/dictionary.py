"""Wiktionary (kaikki.org / wiktextract JSONL) -> pack dictionary rows."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

KAIKKI_SOURCE = {
    "id": "wiktionary",
    "title": "Wiktionary (English edition), extracted by kaikki.org / wiktextract",
    "author": "Wiktionary contributors; extraction by Tatu Ylonen",
    "license": "CC BY-SA 4.0",
    "url": "https://kaikki.org/dictionary/rawdata.html",
    "changes": "Selected fields (headword, gender, IPA, glosses, inflected forms); "
               "senses tagged obsolete/archaic/dated/rare are ranked last.",
}

GENDER_TAGS = {"masculine": "m", "feminine": "f", "neuter": "n"}
OLD_TAGS = {"obsolete", "archaic", "dated", "rare", "historical"}
FORM_SKIP_TAGS = {"table-tags", "inflection-template", "class"}
MAX_SENSES = 8
_HEAD_GENDER = re.compile(r"^\s+((?:[mfn])(?:\s+or\s+[mfn])*)\b")
# key grammar in a headword line; label -> how the model is told it
KEY_FACTS = {"plural": "plural", "genitive": "genitive", "auxiliary": "Perfekt auxiliary",
             "past participle": "past participle", "past tense": "past tense"}
_KEY = re.compile(r"\b(plural|genitive|auxiliary|past participle|past tense)\s+([^,()]+)")


@dataclass
class Entry:
    word: str
    pos: str
    gender: str | None
    ipa: str | None
    head: str | None
    rank: int
    grammar: str | None = None
    senses: list[tuple[str, str]] = field(default_factory=list)   # (gloss, tags)
    forms: list[tuple[str, str]] = field(default_factory=list)    # (form, tags)


def _gender(e: dict, head: str | None, senses: list[dict]) -> str | None:
    found: list[str] = []
    # head is "Mädchen n (...)" or, for proper nouns, "die Schweiz f (...)"
    at = head.find(e["word"]) if head else -1
    if at >= 0:
        m = _HEAD_GENDER.match(head[at + len(e["word"]):])
        if m:
            found = re.findall(r"[mfn]", m.group(1))
    if not found:
        for s in senses:
            for t in s.get("tags", []):
                g = GENDER_TAGS.get(t)
                if g and g not in found:
                    found.append(g)
    return "/".join(dict.fromkeys(found)) or None


def key_facts(head: str | None) -> str | None:
    """'gehen (class 7 strong, ..., past participle gegangen, auxiliary sein)' ->
    'past participle: gegangen; Perfekt auxiliary: sein'."""
    if not head:
        return None
    out = []
    for label, value in _KEY.findall(head):
        v = re.sub(r"\s+or\s*$", "", value.strip()).strip()
        if v:
            out.append(f"{KEY_FACTS[label]}: {v}")
    return "; ".join(dict.fromkeys(out)) or None


def parse_entry(e: dict) -> Entry | None:
    senses = [s for s in e.get("senses", []) if s.get("glosses")]
    if not senses:
        return None
    head = next((h.get("expansion") for h in e.get("head_templates", []) if h.get("expansion")),
                None)
    ipa = next((s["ipa"] for s in e.get("sounds", []) if s.get("ipa")), None)
    tags_of = [set(s.get("tags", [])) for s in senses]
    if all(t & OLD_TAGS for t in tags_of):
        rank = 2
    elif all("form-of" in t or s.get("form_of") for t, s in zip(tags_of, senses, strict=True)):
        rank = 1
    else:
        rank = 0
    out = Entry(word=e["word"], pos=e.get("pos", "?"), gender=_gender(e, head, senses),
                ipa=ipa, head=None if rank == 1 else head, rank=rank,  # form-of head = the word
                grammar=key_facts(head))
    # current senses first, old ones after (still kept, labelled by their tags)
    ordered = sorted(zip(tags_of, senses, strict=True), key=lambda ts: bool(ts[0] & OLD_TAGS))
    for tags, s in ordered[:MAX_SENSES]:
        out.senses.append(("; ".join(s["glosses"]), " ".join(sorted(tags))))
    seen = set()
    for f in e.get("forms", []):
        tags = set(f.get("tags", []))
        form = f.get("form", "").strip()
        # single words only: multi-word forms ("hat bekommen") are not lookup keys
        if (not form or " " in form or tags & FORM_SKIP_TAGS or form == e["word"]
                or form in {"-", "—"}):
            continue
        key = (form, " ".join(sorted(tags)))
        if key not in seen:
            seen.add(key)
            out.forms.append(key)
    return out


def read_kaikki(lines: Iterable[str], lang_code: str) -> Iterator[Entry]:
    for line in lines:
        e = json.loads(line)
        if e.get("lang_code") != lang_code or "word" not in e:
            continue
        parsed = parse_entry(e)
        if parsed:
            yield parsed
