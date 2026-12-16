"""The French course pack against the reviewed publisher inventory (docs/content/fi_coverage.csv).

The ledger is generated from the publisher's materials (scripts/fi_inventory.py), not from the pack, and
reviewed; these tests check that the pack contains what the ledger claims and nothing it does not account for.
The pack under test is the shipped one, or FR_PACK=<path> for a fresh build.
"""

import csv
import json
import os
import re
import sqlite3
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/content/fi_coverage.csv"
OBJECTIVES = ROOT / "docs/content/fi_excluded_review.csv"
PACK = Path(os.environ.get("FR_PACK", ROOT / "mobile/assets/packs/fr.pack.sqlite"))
STATUSES = {"implemented", "adapted", "covered", "excluded", "missing"}


def ledger() -> list[dict]:
    return list(csv.DictReader(LEDGER.open(encoding="utf-8")))


@pytest.fixture(scope="module")
def pack():
    con = sqlite3.connect(PACK)
    if con.execute("SELECT value FROM meta WHERE key = 'format'").fetchone()[0] != "2":
        pytest.skip(f"{PACK} is not a format-2 course pack")
    yield con
    con.close()


def ids(con, table: str) -> set[str]:
    return {r[0] for r in con.execute(f"SELECT id FROM {table}")}


def test_ledger_is_well_formed():
    rows = ledger()
    assert {r["status"] for r in rows} <= STATUSES
    assert len({r["row_id"] for r in rows}) == len(rows)
    assert {r["chapter"] for r in rows} == {f"{n:02}" for n in range(14)}
    for r in rows:
        assert r["url"].startswith("https://"), r
        assert r["rights"], r
        if r["status"] in ("implemented", "adapted", "covered"):
            assert r["pack_id"], r
        if r["status"] in ("excluded", "missing"):
            assert r["note"], r


def test_every_claimed_pack_id_exists(pack):
    activities, notes, units = ids(pack, "activity"), ids(pack, "note"), ids(pack, "unit")
    missing = []
    for r in ledger():
        if r["status"] not in ("implemented", "adapted", "covered"):
            continue
        for pid in (p.strip() for p in r["pack_id"].split(";")):
            if not (pid in activities or pid in notes or pid in units):  # no wildcards: every id is concrete
                missing.append((r["row_id"], pid))
    assert not missing, missing[:10]


def test_every_pack_activity_is_accounted_for(pack):
    named = set()
    for r in [*ledger(), *csv.DictReader(OBJECTIVES.open(encoding="utf-8"))]:  # rows, and substitutes for excluded rows
        named |= {p.strip() for p in r["pack_id"].split(";") if p.strip()}
    loose = []
    for (aid,) in pack.execute("SELECT id FROM activity"):
        if aid in named or re.fullmatch(r"fi-\d\d-(v\w+|quiz)", aid):  # vocabulary sets (fi-NN-v*) and the quizzes
            continue
        loose.append(aid)
    assert not loose, loose[:10]


def test_each_chapter_teaches_every_strand(pack):
    kinds = Counter((u, k) for u, k in pack.execute("SELECT unit_id, kind FROM activity"))
    for n in range(14):
        unit = f"fi-c{n:02}"
        assert kinds[(unit, "vocabulary")] >= 1, unit
        assert kinds[(unit, "pronunciation")] >= 1, unit  # the lesson's repeat items, then its listening tasks
        if n:
            assert kinds[(unit, "grammar")] >= 1, unit
            assert kinds[(unit, "listening")] >= 1, unit
            assert kinds[(unit, "quiz")] == 1, unit


def test_listening_rows_match_bundled_recordings(pack):
    rows = [r for r in ledger() if r["source"] == "listening recording"]
    assert len(rows) == 60
    assert all(r["status"] == "implemented" for r in rows), [r["section"] for r in rows if r["status"] != "implemented"]
    for r in rows:
        a = pack.execute("SELECT audio_id FROM activity WHERE id = ?", (r["pack_id"],)).fetchone()
        assert a and a[0], r["pack_id"]


def test_late_chapter_content(pack):
    """Chapter 13 is complete: the si-clause point (no publisher self-test) and the last recordings."""
    for aid in ("fi-13-tex-tac3", "fi-13-l-13_ex25", "fi-13-l-13_Dictogloss1", "fi-12-l-12_ex32"):
        assert pack.execute("SELECT 1 FROM activity WHERE id = ?", (aid,)).fetchone(), aid
    steps = [k for (k,) in pack.execute("SELECT kind FROM step WHERE unit_id = 'fi-c13' ORDER BY ord")]
    assert steps[0] == "vocabulary" and steps[-1] == "quiz"


def test_items_with_several_answers_and_open_items(pack):
    multi = [json.loads(a) for (a,) in pack.execute("SELECT answers FROM activity_item") if len(json.loads(a)) > 1]
    assert len(multi) > 50
    # publisher's alternatives kept, e.g. Testez-vous keys with "/" and dictogloss variants
    assert any("dites-lui" in a for a in multi[0] + [x for m in multi for x in m])
    for prompt, ref, cues in pack.execute(
            "SELECT prompt, reference, cues FROM activity_item i JOIN activity a ON a.id = i.activity_id "
            "WHERE a.grading = 'self' OR i.answers = '[]'"):
        assert ref or cues, prompt
    for answers, choices in pack.execute("SELECT answers, choices FROM activity_item WHERE choices IS NOT NULL"):
        assert set(json.loads(answers)) <= set(json.loads(choices))


def test_pilot_ids_are_mapped(pack):
    rows = dict(pack.execute("SELECT alias, unit_id FROM unit_alias"))
    assert rows == {"fi-01": "fi-c01", "fi-02": "fi-c01", "fi-03": "fi-c01"}


def test_ledger_is_current():
    raw = Path.home() / "ibeto-data/raw/fi"
    if not raw.exists():
        pytest.skip("publisher inputs not present")
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(ROOT / "scripts/fi_inventory.py"), "--raw", str(raw), "--check"],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr or r.stdout


def test_phonetics_items_are_whole_tasks(pack):
    """Build 4 shipped player scripts as prompts and empty numbered lines for chapter 8's discrimination task."""
    bad = [(a, i) for a, i, p in pack.execute("SELECT activity_id, ord, prompt FROM activity_item")
           if re.search(r"videojs|myPlayer", p) or not p.strip() or any(re.fullmatch(r"\d+\.", x.strip()) for x in p.split("\n"))]
    assert not bad
    tasks = {a: n for a, n in pack.execute("SELECT activity_id, count(*) FROM activity_item "
                                           "WHERE activity_id GLOB 'fi-[0-9][0-9]-pho-*' GROUP BY activity_id")}
    assert tasks == {"fi-01-pho-accents": 8, "fi-08-pho-lprof": 18, "fi-10-pho-lprof": 10, "fi-11-pho-lprof": 9,
                     "fi-13-pho-groupes": 2}
    key = dict(pack.execute("SELECT prompt, reference FROM activity_item WHERE activity_id = 'fi-08-pho-lprof'"))
    assert key["Word 5"] == "5. pièce [ɛ]" and key["Word 10"] == "10. deux [ø]" and key["Word 15"] == "15. école [ɔ]"


def test_quiz_items_are_answerable_alone(pack):
    """Build 4's chapter 13 quiz asked for a transformation without saying which; sibling blanks showed '…'."""
    quiz = pack.execute("SELECT activity_id, ord, prompt FROM activity_item WHERE activity_id GLOB 'fi-*-quiz'").fetchall()
    assert quiz
    for aid, i, prompt in quiz:
        instruction, _, item = prompt.rpartition("\n")
        assert instruction and "…" not in item, (aid, i, prompt)
    q13 = [p for a, _, p in quiz if a == "fi-13-quiz" and p.endswith("nous ferons un don. ____")]
    assert len(q13) == 1 and "SI + IMPARFAIT --> CONDITIONNEL" in q13[0]


def test_corrected_publisher_wording_and_credits(pack):
    instr = dict(pack.execute("SELECT id, instructions FROM activity WHERE id IN ('fi-01-tv-det4', 'fi-01-tv-no3')"))
    assert "indefinite article: un/une/des" in instr["fi-01-tv-det4"] and "0R" not in instr["fi-01-tv-no3"]
    rows = dict(pack.execute("SELECT id, changes FROM source"))
    assert set(rows) == {"fi-book", "fi-site", "fi-tv", "fi-tv-by3", "tex"}
    assert not any("pair and class" in c for c in rows.values())  # no such adaptation in the pack (yet)
    assert "cid-2328" in rows["fi-tv-by3"] and "cid-70" in rows["fi-tv-by3"]
    assert "indefinite" in rows["fi-tv"] and "075" in rows["fi-site"]
    # the credits count what the pack holds: listening exercises apart from the adapted textbook activities, and the
    # substitutes for the video and worksheet tasks
    adapted = sum(1 for r in ledger() if r["status"] == "adapted" and r["source"] == "textbook")
    assert rows["fi-book"].startswith("60 textbook listening exercises"), rows["fi-book"][:80]
    assert f"{adapted} textbook exercises and culture notes adapted" in rows["fi-book"]
    assert "35 interview topics" in rows["fi-site"] and "13 Interlude review exercises" in rows["fi-site"]
    by_source = dict(pack.execute("SELECT source, count(*) FROM activity GROUP BY source"))
    assert by_source["fi-tv-by3"] == 2 and by_source["fi-book"] == by_source.get("fi-book", 0) > 0


REVIEW = ROOT / "docs/content/fi_exercise_review.csv"


def evidence_found(con, pack_ids: str, evidence: str) -> bool:
    """Does one of the activities named in pack_ids have an item whose prompt contains the evidence text?"""
    acts = [p.strip() for p in pack_ids.split(";") if p.strip().startswith("fi-")]
    return any(evidence in prompt for a in acts
               for (prompt,) in con.execute("SELECT prompt FROM activity_item WHERE activity_id = ?", (a,)))


def test_covered_exercises_cite_an_item_the_learner_practises(pack):
    """Every textbook exercise counted as covered names concrete activities and quotes one of their items; the
    ledger takes covered status from the reviewed mapping only (no heuristic: until 2026-12-15 every 'practice'
    exercise was mapped to the drill of the nearest grammar heading, or to fi-NN-v*)."""
    review = list(csv.DictReader(REVIEW.open(encoding="utf-8")))
    covered = [r for r in review if r["status"] == "covered"]
    assert len(covered) == 188
    bad = [(r["chapter"], r["exercise"]) for r in covered if not evidence_found(pack, r["pack_id"], r["evidence"])]
    assert not bad, bad
    led = {(r["chapter"], r["section"].split(".")[0]): r for r in ledger() if r["source"] == "textbook"}
    for r in review:
        row = led[(r["chapter"], r["exercise"])]
        assert row["activity_type"] == r["skill"], row
        if r["status"] == "missing" and row["status"] == "adapted":  # reviewed missing, then adapted (B4)
            assert row["pack_id"].startswith(f"fi-{r['chapter']}-") and not r["pack_id"], row
            continue
        assert (row["status"], row["pack_id"]) == (r["status"], r["pack_id"]), row
    # covered rows outside the exercise review (a vocabulary list the site leaves empty) quote their evidence
    other = [r for r in ledger() if r["status"] == "covered" and r["source"] != "textbook"]
    assert [r["row_id"] for r in other] == ["c00-004"]
    for r in other:
        quoted = re.search(r"\(evidence: item '(.+)'\)$", r["note"])
        assert quoted and evidence_found(pack, r["pack_id"], quoted.group(1)), r
    # negative controls: a mapping to the wrong drill, or to a set of the wrong skill, does not pass
    assert not evidence_found(pack, "fi-01-tv-virr1", "Sur ____ bureau")  # ch01 Ex. 14 (articles) on the être drill
    assert not evidence_found(pack, "fi-10-tv-vim1", "Tex parle avec TAMMY ET BETTE?")  # disjunctive on il faut
    assert not evidence_found(pack, "fi-01-v009", "It's September 1st.")  # dates on the numbers set
    assert not evidence_found(pack, "tex-det2", "Quelle est ____ date?")  # a note is not practice


BUILD_PINS = ROOT / "ibeto/packs/data/fi_inputs.json"
DECISIONS = {"duplicate", "substitute", "gap", "not-an-objective"}


def unpinned_sources(objective: dict, rows: dict[str, dict]) -> list[str]:
    """Sources a substitute cites that are not pinned build inputs ('rows': the objective's own row pages)."""
    from ibeto.packs.francais_interactif import review_path
    pinned = set(json.loads(BUILD_PINS.read_text(encoding="utf-8"))["files"])
    cited = []
    for s in filter(None, objective["source"].split(";")):
        cited += [review_path(rows[r]["url"]) or rows[r]["url"] for r in objective["rows"].split(";")
                  if rows[r]["source"] == "video"] if s == "rows" else [s]
    return [s for s in cited if s not in pinned] if cited else ["(no source)"]


def unplayed_recordings(con, objective: dict) -> list[str]:
    """List recordings a substitute cites (aud/voc/...) that none of its activities plays."""
    acts = [p.strip() for p in objective["pack_id"].split(";") if p.strip()]
    marks = ",".join("?" * len(acts))
    played = {u for (u,) in con.execute(
        f"SELECT url FROM audio WHERE id IN (SELECT audio_id FROM activity WHERE id IN ({marks}) UNION "
        f"SELECT audio_id FROM activity_item WHERE activity_id IN ({marks}))", acts + acts)}
    cited = [s for s in objective["source"].split(";") if s.startswith("aud/voc/")]
    return [s for s in cited if not any(u.endswith("/" + s.removeprefix("aud/")) for u in played)]


def test_excluded_rows_are_reviewed_as_objectives(pack):
    """Every excluded row belongs to a reviewed objective; a duplicate quotes an item of the activities it names, a
    substitute cites pinned publisher inputs, and only rows that teach nothing (chapter PDFs, images, preface,
    glossary) are not objectives."""
    rows = {r["row_id"]: r for r in ledger()}
    objs = list(csv.DictReader(OBJECTIVES.open(encoding="utf-8")))
    cited = {rid for o in objs for rid in o["rows"].split(";")}
    assert cited == {r for r, x in rows.items() if x["status"] == "excluded"}
    assert {o["decision"] for o in objs} <= DECISIONS and len({o["objective"] for o in objs}) == len(objs)
    for o in objs:
        kinds = {rows[r]["source"] for r in o["rows"].split(";")}
        if o["decision"] == "duplicate":
            assert evidence_found(pack, o["pack_id"], o["evidence"]), o["objective"]
        if o["pack_id"]:
            assert evidence_found(pack, o["pack_id"], o["evidence"]), o["objective"]
        if o["decision"] == "substitute":  # built: its activities, an item as evidence, the recordings it cites
            assert not unpinned_sources(o, rows), (o["objective"], unpinned_sources(o, rows))
            assert o["pack_id"] and all(p.startswith(f"fi-{o['chapter']}-") for p in o["pack_id"].split(";")), o
            assert not unplayed_recordings(pack, o), (o["objective"], unplayed_recordings(pack, o))
        if o["decision"] == "not-an-objective":
            assert kinds <= {"chapter PDF", "textbook images", "worksheet PDF"}, o["objective"]
            assert kinds != {"worksheet PDF"} or "404" in o["review"], o["objective"]
        if "-int-" in o["objective"]:
            assert all("interviews" in rows[r]["url"] or "vid_int" in rows[r]["url"] for r in o["rows"].split(";"))
        assert o["review"], o["objective"]
    counted = [o for o in objs if o["decision"] != "not-an-objective"]
    assert (len(objs), len(counted)) == (200, 170)
    assert Counter(o["decision"] for o in counted) == {"gap": 100, "substitute": 67, "duplicate": 3}
    # negative controls: a substitute citing a third-party song worksheet or nothing, and a duplicate with an item
    # of another set, do not pass
    song = {"rows": "c05-104", "source": "https://www.laits.utexas.edu/fi/chansons/05/ch_05.pdf"}
    assert unpinned_sources(song, rows)
    assert unpinned_sources({"rows": "c05-104", "source": ""}, rows)
    assert not evidence_found(pack, "fi-04-tv-adj6", "J'obéis A MES PARENTS.")
    # a substitute citing a list recording its activity does not play does not pass
    assert unplayed_recordings(pack, {"pack_id": "fi-01-prep", "source": "aud/voc/011.mp3;files/vocprep_01.pdf"})
    assert not unplayed_recordings(pack, {"pack_id": "fi-01-prep", "source": "aud/voc/009.mp3"})


def test_build4_step_positions_map_to_steps(pack):
    """Saved build-4 progress is keyed by position; every build-4 position names a step of the same chapter."""
    legacy = pack.execute("SELECT unit_id, step_key FROM step_legacy").fetchall()
    assert len(legacy) == 360  # build 4's French steps
    keys = set(pack.execute("SELECT unit_id, coalesce(activity_id, note_id) FROM step"))
    assert set(legacy) <= keys


RAW_PDF = Path(os.environ.get("FI_RAW", Path.home() / "ibeto-data/raw/fi")) / "FrancaisInteractif-textbook.pdf"


@pytest.mark.skipif(not RAW_PDF.exists(), reason="the pinned textbook PDF is not on this machine")
def test_every_textbook_heading_is_in_the_ledger():
    """Exercise and Dictogloss headings read from the PDF in layout mode with a looser pattern than the inventory's
    (which reads -raw text line by line and missed chapter 4's "Exercice11." until 2026-12-15): same set, same page."""
    import subprocess

    from ibeto.packs.francais_interactif import CHAPTERS

    rows = {(r["chapter"], r["section"].split(".")[0]): r["anchor"] for r in ledger() if r["source"] == "textbook"}
    for n, _, first, last in CHAPTERS:
        text = subprocess.run(["pdftotext", "-f", str(first), "-l", str(last), "-layout", str(RAW_PDF), "-"],
                              capture_output=True, text=True, check=True).stdout
        found = {}
        for i, page in enumerate(text.split("\f")):
            for m in re.finditer(r"(Exercice|Dictogloss)\s*(\d+)\s*[.:]\s*\S", page):
                found.setdefault(f"{m.group(1)} {int(m.group(2))}", f"p. {first + i}")
        ours = {s: a for (c, s), a in rows.items() if c == f"{n:02}" and re.fullmatch(r"(Exercice|Dictogloss) \d+", s)}
        assert found == ours, (n, set(found) ^ set(ours))


def app_kind_labels() -> set[str]:
    """The activity kinds the lesson screen labels (mobile/src/LessonView.tsx KIND)."""
    src = (ROOT / "mobile/src/LessonView.tsx").read_text(encoding="utf-8")
    block = re.search(r"const KIND: Record<string, string> = \{(.*?)\};", src, re.DOTALL).group(1)
    return set(re.findall(r"^\s*(\w+):", block, re.MULTILINE))


def test_adapted_rows_are_one_learner_activities(pack):
    """B4: every adapted textbook row is a textbook-sourced activity of its own chapter whose instructions cite the
    page, whose kind the app labels, and whose open items carry a model answer or a self-check; a culture note is
    read (its note) before it is practised."""
    labels = app_kind_labels()
    adapted = [r for r in ledger() if r["status"] == "adapted"]
    assert adapted and all(r["source"] == "textbook" for r in adapted)
    for r in adapted:
        row = pack.execute("SELECT unit_id, kind, instructions, source FROM activity WHERE id = ?",
                           (r["pack_id"],)).fetchone()
        assert row, r
        _, kind, instructions, source = row
        assert source == "fi-book" and r["pack_id"].startswith(f"fi-{r['chapter']}-"), r
        assert f"textbook p. {r['anchor'][3:]}" in instructions or r["activity_type"] == "culture", r
        assert kind in labels, (r["pack_id"], kind)
        for prompt, answers, reference, cues in pack.execute(
                "SELECT prompt, answers, reference, cues FROM activity_item WHERE activity_id = ?", (r["pack_id"],)):
            assert json.loads(answers) or reference or cues, (r["pack_id"], prompt)
        if r["activity_type"] == "culture":
            assert pack.execute("SELECT 1 FROM note WHERE id = ?", (f"{r['pack_id']}-text",)).fetchone(), r
    # negative control: a kind the app does not label is caught
    assert "practice" not in labels and "writing" in labels
