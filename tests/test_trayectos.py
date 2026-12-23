"""Trayectos importer (ibeto/packs/trayectos.py) and the shared H5P parsers (ibeto/packs/h5p.py), on small pages
written like the publisher's; the pinned inputs are checked by `python -m ibeto.packs.trayectos verify`."""

import json
import os
import sqlite3
from pathlib import Path

import pytest

from ibeto.packs import h5p, trayectos
from ibeto.packs.trayectos import (
    MODULES,
    UPLOADS,
    curated,
    events,
    heading_topic,
    kept,
    practica_rel,
    section_rel,
    stem,
)

PAGE = f"""<div class="entry-content">
<h4><source src="{UPLOADS}/Trayectos_Mod0_Audio0.2.1-1.mp3" type="audio/mpeg"> <strong>¡Hola!</strong></h4>
<p>Saludamos (We greet people)</p>
<table><tr><td><p>Buenos días.</p></td><td><p>Good morning.</p></td></tr><tr><td></td><td></td></tr></table>
<figure><img src="x.jpg"><figcaption>Attribution: Public domain</figcaption></figure>
<div class='bubble_wrap'><div class='bubble_left'><div class='speaker'><p><strong>Rosy: </div><div class='dialogue_text'></strong> ¡<strong>Hola</strong>, mamá!</p></div></div></div>
<table><tr><td>a<source src="{UPLOADS}/Trayectos_Mod0_LetraA.mp3"></td><td>armadillo</td></tr></table>
<p>See <a href="https://grammar.spanishintexas.org/pronouns/subject-pronouns/">Spanish Grammar in Context</a>.</p>
</div><div class="navigation bottom">"""


def test_events_keep_page_order_and_drop_figures_and_empty_rows():
    ev = events(PAGE)
    assert ev == [
        ("heading", "¡Hola!"), ("audio", "Trayectos_Mod0_Audio0.2.1-1.mp3"), ("text", "Saludamos (We greet people)"),
        ("row", ["Buenos días.", "Good morning."], []), ("line", "Rosy", "¡Hola, mamá!"),
        ("row", ["a", "armadillo"], ["Trayectos_Mod0_LetraA.mp3"]), ("sgic", "See Spanish Grammar in Context."),
    ]
    assert not any("Attribution" in str(e) for e in ev)


def test_paths():
    assert section_rel(0, "hablemos-mas") == "v1/mod0/hablemos-mas.html"
    assert practica_rel(1552) == "practica/1552.html"


def test_question_set_true_false_and_multi_choice():
    qs = {"questions": [
        {"library": "H5P.TrueFalse 1.5", "params": {"question": "<p>Hola is formal.</p>", "correct": "false"}},
        {"library": "H5P.MultiChoice 1.13", "params": {"question": "<p>¿___ es tu nombre?</p>", "answers": [
            {"text": "<div>Cuál</div>", "correct": True}, {"text": "<div>Qué</div>", "correct": False}]}}]}
    tf, mc = h5p.question_set(qs)
    assert tf == {"prompt": "Hola is formal.", "answers": ["Falso"], "key": "false", "options": ["Verdadero", "Falso"]}
    assert mc == {"prompt": "¿___ es tu nombre?", "answers": ["Cuál"], "key": "Cuál", "options": ["Cuál", "Qué"]}


def test_question_set_blanks_are_fill_in_items():
    qs = {"questions": [{"library": "H5P.Blanks 1.12", "params": {
        "text": "<p>1</p>", "questions": ["<p>$890 *ochocientos noventa*</p>"]}}]}
    (it,) = h5p.question_set(qs)
    assert it["prompt"] == "$890 ____" and it["answers"] == ["ochocientos noventa"] and "options" not in it


def test_drag_question_keys_text_draggables_and_reports_images():
    el = lambda lib, text="", zones=(): {"type": {"library": lib, "params": {"text": text}}, "dropZones": list(zones)}
    params = {"question": {"task": {
        "elements": [el("H5P.AdvancedText 1.1", "Drag the greeting"), el("H5P.AdvancedText 1.1", "Buenos días", ["0"]),
                     el("H5P.Image 1.1", zones=["1"])],
        "dropZones": [{"label": "<div>6:30 a.m.</div>", "correctElements": ["1"]},
                      {"label": "<div>photo</div>", "correctElements": ["2"]}]}}}
    board = h5p.drag_question(params)
    assert board["labels"] == ["Drag the greeting"] and board["draggables"] == ["Buenos días"]
    assert board["zones"] == [{"label": "6:30 a.m.", "correct": ["Buenos días"]}, {"label": "photo", "correct": ["<image 2>"]}]
    assert board["images"] == ["2"]


def test_dictation_and_unshown_kinds():
    d = h5p.dictation({"sentences": [{"text": "flor", "sample": [{"path": "audios/s.mp3", "copyright": {"license": "PD"}}]}]})
    assert d[0]["answers"] == ["flor"] and d[0]["sample"] == "audios/s.mp3"
    assert h5p.kind("H5P.InteractiveVideo 1.20") == "video" and h5p.kind("H5P.Blanks 1.11") is None


def test_blank_items_one_item_per_blank():
    items = h5p.blank_items("<p>Yo *soy* de Texas y tú *eres/sos* de Laredo.</p>")
    assert [(i["prompt"], i["answers"]) for i in items] == [
        ("Yo ____ de Texas y tú … de Laredo.", ["soy"]), ("Yo … de Texas y tú ____ de Laredo.", ["eres", "sos"])]


# --- the course (curated module files -> lesson path) ----------------------------------------------------------

RAW = Path("~/ibeto-data/raw/tr").expanduser()
GOLDEN = Path(__file__).with_name("fixtures") / "tr_golden.json"
KINDS = {"vocabulary", "grammar", "pronunciation", "listening", "culture", "reading", "communication", "quiz"}


def test_recording_names_and_topics():
    assert stem("Trayectos_Mod0_Audio0.1.1-1.mp3") == "audio0.1.1-1"
    assert stem("Trayectos_Mod0_Letrañ.mp3") == "letra-ny" and stem("Trayectos_Mod0_LetraA.mp3") == "letra-a"
    assert heading_topic("Saludamos (We greet people)") == ("Saludamos", "We greet people")
    assert heading_topic("Los estudiantes") == ("Los estudiantes", "")


def test_kept_ranges_follow_each_other_and_fail_loudly():
    texts = ["Intro", "Number | yo", "ellos | they", "One important", "ellos | son", "Click here"]
    assert kept(texts, [["Number", "ellos"], ["One important", "ellos"]], "t") == [1, 2, 3, 4]
    assert kept(texts, [["Intro"], ["Click"]], "t") == [0, 5]
    with pytest.raises(ValueError):
        kept(texts, [["One important"], ["Number"]], "t")  # not after the previous range


@pytest.mark.parametrize("m", sorted(MODULES))
def test_curated_modules_name_every_section_and_set(m):
    cur = curated(m)
    assert cur["about"] and cur["module"] == m
    assert list(cur["sections"]) == [s[0] for s in MODULES[m][1]]
    shown = [s for s in cur["sections"].values() if "skip" not in s]
    assert [s["n"] for s in shown] == list(range(1, len(shown) + 1))
    for s in shown:
        for spec in s.get("practica", {}).values():
            assert spec.get("skip") or (spec["title"] and spec["kind"] in KINDS and spec["instructions"])
        assert all(d["why"] for d in s.get("pdf_differs", []))
        assert all(len(e) == 3 and e[0] != e[1] for e in s.get("errata", []))


def dump(pack: Path) -> dict:
    """The built pack as the golden records it (audio without bytes/sha: those depend on the ffmpeg build)."""
    con = sqlite3.connect(pack)
    try:
        q = lambda sql: [list(r) for r in con.execute(sql)]
        return {"source": q("SELECT * FROM source ORDER BY id"), "unit": q("SELECT * FROM unit ORDER BY ord"),
                "step": q("SELECT * FROM step ORDER BY unit_id, ord"), "activity": q("SELECT * FROM activity ORDER BY id"),
                "item": q("SELECT * FROM activity_item ORDER BY activity_id, ord"),
                "note": q("SELECT * FROM note ORDER BY id"), "chunk": q("SELECT * FROM note_chunk ORDER BY note_id, ord"),
                "vocab": q("SELECT * FROM unit_vocab ORDER BY unit_id, ord"),
                "audio": q("SELECT id, file, url, source FROM audio ORDER BY id")}
    finally:
        con.close()


needs_raw = pytest.mark.skipif(not RAW.exists(), reason="Trayectos inputs not present")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from ibeto.packs.build import build_spanish
    d = tmp_path_factory.mktemp("es")
    counts = build_spanish(RAW, d / "es.pack.sqlite", d / "audio", "2026-12-19")
    return counts, d


@needs_raw
def test_golden(built):
    counts, d = built
    assert counts["problems"] == [] and counts["units"] == 31  # module 0: 8, module 1: 6, module 2: 8, module 3: 9
    got = dump(d / "es.pack.sqlite")
    if os.environ.get("IBETO_REGEN_GOLDEN"):
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == got, "regenerate with IBETO_REGEN_GOLDEN=1 and review the diff"
    chunks = " ".join(r[3] for r in got["chunk"])
    assert trayectos.SGIC not in chunks and "Click on the following button" not in chunks
    assert all((d / "audio" / f).stat().st_size > 0 for _, f, _, _ in got["audio"])
    assert {r[0] for r in got["source"]} == set(trayectos.SOURCES) and all("N" + "C" not in r[3] for r in got["source"])


def _plant(monkeypatch, module, edit):
    cur = curated(module)
    edit(cur["sections"])
    monkeypatch.setattr(trayectos, "curated", lambda m, real=curated: cur if m == module else real(m))


@needs_raw
@pytest.mark.parametrize("module, edit, message", [(0, *c) for c in [
    (lambda s: s["hablemos-mas"]["errata"].append(["Nunca dicho", "x", "planted"]), "match nothing"),
    (lambda s: s["gramatica-estructura-1"]["pdf_differs"].pop(0), "not on PDF"),
    (lambda s: s["hablemos-mas"]["notes"][0]["sections"][0]["keep"].append(["No such paragraph"]), "no paragraph range"),
    (lambda s: s["las-expresiones-de-la-clase"]["practica"].pop("cid-41"), "Práctica sets"),
    (lambda s: s["hablemos-mas"]["vocabulary_items"].pop("Encantado/a."), "curated entry"),
    (lambda s: s["gramatica-estructura-2"]["practica"]["cid-35"]["rebuild"][0]["answers"].__setitem__(0, "¿Qué son tus amigos?"),
     "not among the set's words"),
]] + [(1, *c) for c in [
    (lambda s: s["hablemos-mas"]["vocabulary"][3]["glosses"]["rows"].pop("el mapa"), "no gloss for"),
    (lambda s: s["hablemos-mas"]["vocabulary"][3]["glosses"]["rows"].__setitem__("el mapamundi", "x"), "glosses for no row"),
    (lambda s: s["hablemos-de-gramatica-estructura-2"]["vocabulary"][1].pop("columns"), "do not fit the column pairs"),
    (lambda s: s["mas-comunicacion-cuando-la-hora-y-los-dias-de-la-semana"]["practica"]["cid-61"]["prompts"].pop(),
     "prompts for"),
    (lambda s: s["hablemos-mas"]["recordings"].__setitem__("Trayectos_Mod1_Audio1.2.[12].mp3", "photo"), "unknown kind"),
    (lambda s: s["hablemos-de-cultura"]["pdf_differs"].pop(1), "not on PDF"),
]] + [(2, *c) for c in [
    (lambda s: s["hablemos-mas"]["vocabulary"][1].pop("rows"), "no recording and no page rows"),
    (lambda s: s["hablemos-de-gramatica-estructura-2"]["errata"][1].__setitem__(0, "vivís | you eat"), "match nothing"),
    (lambda s: s["hablemos-de-cultura-colombia"].pop("strip"), "not on PDF"),
]] + [(3, *c) for c in [
    (lambda s: s["mas-comunicacion-2"]["numbers_items"].__setitem__("doscientas", ["doscientas"]), "numbers_items for no row"),
    (lambda s: s["mas-comunicacion"]["vocabulary"].append({"rows_of": "Trayectos_Mod3_Audio3.3.mp3", "topic": "x",
                                                            "gloss_topic": "x"}), "not a skipped recording"),
    (lambda s: s["hablemos-de-gramatica-estructura-1"]["activities"][0].pop("audio"), "that none plays"),
    (lambda s: s["y-despues"]["activities"][0]["items"][0].__setitem__("answers", ["Tal vez"]), "include the key"),
    (lambda s: s["y-despues"]["activities"][0].pop("last_page"), "not on PDF"),
    (lambda s: s["hablemos-de-cultura-espana"]["practica"]["cid-109"].__setitem__("keep_text", "La Casa Batlló"),
     "keep_text not in"),
    (lambda s: s["mas-comunicacion"]["vocabulary_items"].pop("tirar/sacar la basura"), "curated entry"),
]])
def test_planted_curation_defects_fail_the_build(tmp_path, monkeypatch, module, edit, message):
    from ibeto.packs.build import build_spanish
    _plant(monkeypatch, module, edit)
    with pytest.raises(ValueError, match=message):
        build_spanish(RAW, tmp_path / "es.pack.sqlite", tmp_path / "audio", "2026-12-19")
