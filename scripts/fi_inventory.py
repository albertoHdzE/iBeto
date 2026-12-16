"""Publisher coverage inventory for Français interactif (4th ed., 2019), chapters 00-13.

Lists what the publisher offers per chapter (outline links, vocabulary lists, grammar points, phonetics,
self-tests, recordings, videos, songs, internet activities, and every textbook exercise and culture note)
from the pinned publisher inputs, NOT from the built pack, and states for each row where the iBeto course
covers it (pack id) or why it does not (status + note). tests/test_fi_coverage.py then checks the pack
against this ledger.

    uv run python scripts/fi_inventory.py --raw ~/ibeto-data/raw/fi            # write docs/content/fi_coverage.csv
    uv run python scripts/fi_inventory.py --raw ~/ibeto-data/raw/fi --check    # fail if the CSV is out of date

Statuses: implemented (the objective is taught and practised in the app), adapted (pair/class task turned
into a one-learner activity), covered (a duplicate practice of an objective implemented elsewhere: pack id
says where), excluded (not usable: rights, online-only or video; the note says why), missing (no activity yet).

Textbook exercises that are neither adapted nor a bundled recording take their status, skill, pack ids and
evidence from the reviewed mapping docs/content/fi_exercise_review.csv (each read against the exercise's own
instructions); an exercise the review does not list is missing. Nothing is marked covered by heuristic.

Excluded rows (videos, worksheets, songs, internet activities, images, chapter PDFs, online/map/video exercises)
are grouped into learning objectives in docs/content/fi_excluded_review.csv: each objective records a duplicate
(activity ids and an item as evidence), a source-backed offline substitute (pinned inputs, built from chNN.json
`substitutes`: activity ids and an item as evidence), a gap, or that the row is not a learning objective. The
row stays excluded (the video or worksheet itself is not in the app); its note names its objectives and the
activities that stand in for them.
"""

import argparse
import csv
import html
import io
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ibeto.packs.francais_interactif import (
    CHAPTERS,
    CURATED,
    FI,
    LISTENING_CHAPTERS,
    TEX,
    TEXTBOOK_URL,
    asset_url,
    builds_substitute,
    clean,
    placed_tests,
    read_html,
    review_path,
    testez_vous,
    toc_grammar,
    toc_links,
)

OUT = ROOT / "docs/content/fi_coverage.csv"
REVIEW = ROOT / "docs/content/fi_exercise_review.csv"
OBJECTIVES = ROOT / "docs/content/fi_excluded_review.csv"
COLUMNS = ["row_id", "chapter", "source", "section", "objective", "activity_type", "url", "anchor", "rights",
           "pack_id", "status", "note"]
SITE = "CC BY 3.0 (site footer)"
BOOK = "CC BY 4.0 (textbook title page)"
# publisher exception: chapter 10's Dictogloss 2 recording is filed as Dictogloss1b
DICTOGLOSS_FILES = {(10, 2): "10_Dictogloss1b"}
PHO_FORMS = {  # how each kind of phonetics exercise is practised (francais_interactif.Course.phonetics_items)
    "rows-key": "typed, graded against the publisher's answer page (pho/NN_lprof_ans)",
    "columns": "choice of the sound for each recorded word, key from the publisher's answer page",
    "pairs": "choice of the word with the sound for each recorded pair (the publisher's pairs, iBeto's key)",
    "struck": "repeat and decide, self-assessed against the publisher's answer page",
    "paragraph": "mark the groups while listening, self-assessed against the publisher's answer page",
}
EXERCISE = re.compile(r"^(Exercice|Dictogloss)\s*(\d+)\s*[.:]\s*(.*)$")


def voc_sections(raw: Path, n: int) -> list[tuple[str, str, bool]]:
    """(anchor, heading, has rows) of each list on the vocabulary page; a repeated anchor gets a 'b' (publisher
    exception)."""
    t = read_html(raw / f"voc/{n:02}.html")
    out: list[tuple[str, str, bool]] = []
    for block in re.split(r'(?=<h2 id="\d+">)', t)[1:]:
        anchor = re.match(r'<h2 id="(\d+)">', block).group(1)
        block = block.split("</table>")[0]
        th = re.search(r"<tr>\s*<th[^>]*>(.*?)</th>", block, re.DOTALL)
        while any(a == anchor for a, *_ in out):
            anchor += "b"
        out.append((anchor, clean(th.group(1)) if th else "", "<td" in block))
    return out


def textbook(raw: Path, first: int, last: int) -> list[tuple[int, str]]:
    pdf = raw / "FrancaisInteractif-textbook.pdf"
    txt = subprocess.run(["pdftotext", "-f", str(first), "-l", str(last), "-raw", str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    return [(first + i, page) for i, page in enumerate(txt.split("\f"))]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", html.unescape(s).lower().rstrip("."))
    s = re.sub(r"[^a-z0-9]", "", s.replace("exlamative", "exclamative").replace("intro ", "introduction "))
    return s.replace("and", "").replace("presenttense", "").replace("togo", "").replace("future", "futur")


def tv_titles(raw: Path, n: int) -> dict[str, dict]:
    """The chapter's Testez-vous sets by normalised title (the publisher titles each set by its grammar point)."""
    return {_norm(t["title"]): t for t in testez_vous(raw, n)} \
        if n in LISTENING_CHAPTERS else {}


def kind_of(head: str, body: str) -> str:
    if head == "Dictogloss" or re.search(r"\b(Ecoutez|Écoutez|écoutez|ecoutez|Listen)\b", body):
        return "listening"
    if re.search(r"partenaire|camarade|groupes? de|Interviewez|interviewez|Posez|posez|en classe|In class", body):
        return "communication"
    if re.search(r"\b(Lisez|lisez|Read)\b", body):
        return "reading"
    return "practice"


def curated(n: int) -> dict:
    p = CURATED / f"ch{n:02}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def curated_map(n: int) -> dict[str, tuple[str, str]]:
    """Textbook exercise or culture note -> (curated activity id, skill) of its one-learner adaptation, from the
    chNN.json files. The skill is the activity's kind unless the entry names another (`skill`, e.g. practice);
    it was checked against the exercise's own instructions when the adaptation was written."""
    acts = curated(n).get("activities", [])
    return {a.get("exercise") or a["culture"]: (f"fi-{n:02}-{a['id']}", a.get("skill", a["kind"])) for a in acts}


def review() -> dict[tuple[str, str], dict]:
    """(chapter, 'Exercice N') -> the reviewed mapping of a textbook exercise (status, skill, pack ids, evidence)."""
    return {(r["chapter"], r["exercise"]): r for r in csv.DictReader(REVIEW.open(encoding="utf-8"))}


def objectives() -> list[dict]:
    """The reviewed learning objectives of the excluded rows (docs/content/fi_excluded_review.csv)."""
    return list(csv.DictReader(OBJECTIVES.open(encoding="utf-8")))


def pinned(rel: str) -> str:
    """How a site asset is pinned: as a build input (it builds a substitute) or for review only."""
    return "as a build input" if builds_substitute(rel) else "for review"


def keyed(n: int) -> set[str]:
    return set(curated(n).get("listening", {}))


def rows(raw: Path) -> list[dict]:
    out: list[dict] = []
    reviewed = review()
    used: set[tuple[str, str]] = set()

    def add(n, source, section, objective, kind, url, anchor, rights, pack, status, note=""):
        out.append({"row_id": f"c{n:02}-{len([r for r in out if r['chapter'] == f'{n:02}']) + 1:03}",
                    "chapter": f"{n:02}", "source": source, "section": section, "objective": objective,
                    "activity_type": kind, "url": url, "anchor": anchor, "rights": rights, "pack_id": pack,
                    "status": status, "note": note})

    for n, title, first, last in CHAPTERS:
        unit = f"fi-c{n:02}"
        add(n, "outline", f"Chapitre {n:02} · {title}", "chapter in sequence", "structure", f"{FI}/toc/{n:02}/", "",
            SITE, unit, "implemented", "one course unit per chapter, in the publisher's order")
        # vocabulary
        from_book = curated(n).get("vocabulary", {})
        for anchor, head, has_rows in voc_sections(raw, n):
            if not has_rows and (cov := curated(n).get("vocabulary_covered", {}).get(anchor)):
                add(n, "vocabulary", head, f"vocabulary: {head}", "vocabulary", f"{FI}/voc/{n:02}/", f"#{anchor}", SITE,
                    cov["pack_id"], "covered", f"publisher exception: the site's list is empty (recording only); "
                    f"{cov['review']} (evidence: item '{cov['evidence']}')")
                continue
            if not has_rows and anchor not in from_book:
                add(n, "vocabulary", head, f"vocabulary: {head}", "vocabulary", f"{FI}/voc/{n:02}/", f"#{anchor}", SITE,
                    "", "missing", "publisher exception: the site's list is empty (recording only); not yet taken "
                    "from the textbook")
                continue
            add(n, "vocabulary", head, f"vocabulary: {head}", "vocabulary", f"{FI}/voc/{n:02}/", f"#{anchor}", SITE,
                f"fi-{n:02}-v{anchor}", "implemented",
                ("publisher exception: the site's list is empty; rows from the textbook. " if not has_rows else "")
                + "list + typed recall with the publisher's accepted forms; word recordings not bundled (substitution: "
                "the chapter's phonetics and listening recordings are bundled)")
        # phonetics
        pho = curated(n).get("phonetics", {})
        tasks = pho.get("tasks", [])
        add(n, "phonetics", "Phonétique", "pronunciation", "pronunciation",
            f"{FI}/html/pho/{n:02}.html" if n else f"{FI}/html/pho/00/", "", SITE,
            "; ".join([f"pho-{n:02}", f"fi-{n:02}-pho"] + [f"fi-{n:02}-{t['id']}" for t in tasks]), "implemented",
            "explanation + bundled recordings, repeat-and-compare (self-assessed), each with the rule it illustrates"
            + "".join(f"; {t['title']}: {PHO_FORMS[t['form']]}" for t in tasks)
            + "".join(f"; {f['note']}" for f in pho.get("audio", []))
            + (f"; {pho['title']['note']}" if "title" in pho else ""))
        # grammar points and the publisher's self-tests
        points = toc_grammar(raw, n)
        tv = tv_titles(raw, n)
        by_point = placed_tests(n, {slug: t for slug, label in points
                                    if (t := tv.get(_norm(re.sub(r"^\d+\.\d+\.\s*", "", label))))})
        own = curated(n).get("grammar", {})
        for i, (slug, label) in enumerate(points, 1):
            if slug in own:
                add(n, "grammar", label, f"grammar {n:02}.{i}", "grammar", f"{TEX}/{slug}.html", "", SITE,
                    f"tex-{slug}; fi-{n:02}-tex-{slug}", "implemented",
                    "publisher exception: no Testez-vous set; items made from Tex's own example sentences")
                continue
            test = by_point.get(slug)
            has_tv = test is not None
            fix = curated(n).get("testez_vous", {}).get(test["id"], {}).get("instructions") if test else None
            add(n, "grammar", label, f"grammar {n:02}.{i}", "grammar", f"{TEX}/{slug}.html", "", SITE,
                f"tex-{slug}" + (f"; fi-{n:02}-tv-{slug}" if has_tv else ""),
                "implemented" if has_tv else "missing",
                (f"Tex's explanation + the publisher's Testez-vous items (publisher's keys; set {test['id']}, "
                 f"{test['license']})" + (f"; instruction corrected: {fix['note']}" if fix else "")
                 + (f"; placed by content, published as “{test['published_title']}”"
                    if "published_title" in test else "")) if has_tv else
                "explanation only: the publisher has no Testez-vous set for this point")
        # listening recordings
        stems = keyed(n)
        if n in LISTENING_CHAPTERS:
            page = read_html(raw / f"listening/{n:02}.html")
            for m in re.finditer(r'(?:Exercice|Dictogloss)[^<]{0,80}<.*?src="https://media[^"]+/listening/(\d+_\w+)\.mp3"',
                                 page, re.DOTALL):
                stem = m.group(1)
                add(n, "listening recording", stem, "listening comprehension", "listening",
                    f"{FI}/listening/{n:02}/index.html", stem, SITE, f"fi-{n:02}-l-{stem}" if stem in stems else "",
                    "implemented" if stem in stems else "missing",
                    "bundled recording, keyed by iBeto from the textbook exercise" if stem in stems else "not keyed yet")
        # textbook: exercises and culture notes
        cur = curated_map(n)
        seen: set[str] = set()
        grammar_at = None
        for pno, text in textbook(raw, first, last):
            lines = text.splitlines()
            for li, line in enumerate(lines):
                g = re.match(rf"^{n}\.(\d)\b", line.strip())
                if g and n:
                    grammar_at = int(g.group(1))
                m = EXERCISE.match(line.strip())
                if m:
                    head, num, ex_title = m.group(1), int(m.group(2)), m.group(3).strip()
                    body = " ".join(lines[li:li + 8])
                    kind = kind_of(head, body)
                    name = f"{head} {num}"
                    seen.add(name)
                    stem = f"{n:02}_{'ex' if head == 'Exercice' else 'Dictogloss'}{num:02}" if head == "Exercice" \
                        else f"{n:02}_Dictogloss{num}"
                    stem_alt = DICTOGLOSS_FILES.get((n, num), f"{n:02}_Dictogloss{num}a") if head == "Dictogloss" \
                        else f"{n:02}_ex{num}"
                    obj = f"grammar {n:02}.{grammar_at}" if grammar_at else "vocabulary / chapter opener"
                    pack, status, note = "", "missing", ""
                    hit = next((s for s in (stem, stem_alt) if s in stems), None)
                    rev = reviewed.get((f"{n:02}", name))
                    if rev and (hit or (name in cur and rev["status"] != "missing")):
                        raise SystemExit(f"{REVIEW}: {n:02} {name} is reviewed {rev['status']} but also adapted "
                                         "or recorded")
                    if name in cur:
                        if rev:
                            used.add((f"{n:02}", name))
                        (pack, kind), status = cur[name], "adapted"
                        note = "one-learner adaptation with a model answer or self-check" + (
                            f" (reviewed missing: {rev['review']})" if rev else "")
                    elif hit:
                        pack, status, note = f"fi-{n:02}-l-{hit}", "implemented", "listening activity with the recording"
                    elif rev:
                        used.add((f"{n:02}", name))
                        pack, status, kind = rev["pack_id"], rev["status"], rev["skill"]
                        note = "reviewed: " + rev["review"] + (f" (evidence: item '{rev['evidence']}')"
                                                                if rev["evidence"] else "")
                    elif kind == "listening":
                        note = "teacher-read or class listening: no publisher recording"
                    elif kind == "communication":
                        note = "pair/class task not yet adapted"
                    else:
                        note = "no activity yet"
                    add(n, "textbook", f"{name}. {ex_title}"[:90], obj, kind, TEXTBOOK_URL, f"p. {pno}", BOOK, pack,
                        status, note)
                if line.strip() == "NOTE CULTURELLE" and li + 1 < len(lines):
                    topic = lines[li + 1].strip()
                    seen.add(f"NOTE CULTURELLE {topic}")
                    pack = cur.get(f"NOTE CULTURELLE {topic}", ("",))[0]
                    add(n, "textbook", f"Note culturelle: {topic}", "culture", "culture", TEXTBOOK_URL, f"p. {pno}",
                        BOOK, pack, "adapted" if pack else "missing",
                        "reading + comprehension check" if pack else "culture note not yet turned into an activity")
        if stray := set(cur) - seen:
            raise SystemExit(f"ch{n:02}.json: adapted activities name no textbook exercise or note: {sorted(stray)}")
        # site assets: videos, worksheets, songs, internet activities
        for href, label in toc_links(raw, n):
            url = asset_url(href)
            if "fivideo/" in href:
                rel = review_path(url)
                add(n, "video", label, "video: vocabulary in context / interviews", "video", url, "", SITE, "",
                    "excluded", f"YouTube embed, not bundled; page pinned {pinned(rel)} ({rel})")
            elif "/chansons/" in href:
                add(n, "song", label, "culture: song", "culture", url, "", "third party (artist's recording and lyrics)", "",
                    "excluded", "third-party song: not covered by the publisher's licence")
            elif "/act/" in href:
                add(n, "internet activity", label, "culture: web task", "culture", url, "", SITE, "", "excluded",
                    "online task on third-party websites")
            elif href.endswith(".pdf") and "Fi_chapter" in href:
                add(n, "chapter PDF", label, "chapter text", "structure", url, "", BOOK, "", "excluded",
                    "not a separate objective: the same pages as the pinned textbook PDF, whose exercises and "
                    "culture notes are inventoried row by row")
            elif href.endswith(".pdf"):
                rel = review_path(url)
                add(n, "worksheet PDF", label, "video worksheet / vocabulary preparation", "practice", url, "", SITE, "",
                    "excluded", f"worksheet for a video or for class preparation, pinned {pinned(rel)} ({rel})" if rel
                    else "the link returns 404 (checked 2026-12-15); the same pages are in the pinned textbook")
        add(n, "textbook images", "photographs and illustrations", "-", "image", TEXTBOOK_URL, f"pp. {first}-{last}",
            "per image, mostly unattributed", "", "excluded", "no image is used in the app")
    if set(reviewed) - used:
        raise SystemExit(f"{REVIEW}: reviewed exercises not in the textbook inventory: {sorted(set(reviewed) - used)}")
    by_row: dict[str, list[str]] = {}
    for o in objectives():
        for rid in o["rows"].split(";"):
            by_row.setdefault(rid, []).append(f"{o['objective']} ({o['decision']}"
                                              + (f": {o['pack_id']})" if o["pack_id"] else ")"))
    excluded = {r["row_id"] for r in out if r["status"] == "excluded"}
    if set(by_row) != excluded:
        raise SystemExit(f"{OBJECTIVES}: rows not excluded {sorted(set(by_row) - excluded)[:5]}, "
                         f"excluded rows without an objective {sorted(excluded - set(by_row))[:5]}")
    for r in out:
        if r["row_id"] in by_row:
            ids = by_row[r["row_id"]]
            r["note"] += f"; objective{'s' if len(ids) > 1 else ''}: " + ", ".join(ids)
    return out


def render(raw: Path) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows(raw))
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render(a.raw.expanduser())
    if a.check:
        if OUT.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{OUT} is out of date: rerun without --check and review the diff")
        print("up to date")
        return
    OUT.write_text(text, encoding="utf-8")
    counts: dict[str, int] = {}
    for r in csv.DictReader(io.StringIO(text)):
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"{OUT}: {sum(counts.values())} rows {counts}")


if __name__ == "__main__":
    main()
