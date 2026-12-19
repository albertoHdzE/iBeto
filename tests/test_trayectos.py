"""Trayectos importer (ibeto/packs/trayectos.py) and the shared H5P parsers (ibeto/packs/h5p.py), on small pages
written like the publisher's; the pinned inputs are checked by `python -m ibeto.packs.trayectos verify`."""

from ibeto.packs import h5p
from ibeto.packs.trayectos import UPLOADS, events, practica_rel, section_rel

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
