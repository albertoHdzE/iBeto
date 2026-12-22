import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from pdf_chat_grading import key_file, part, score, sheet


@pytest.fixture
def graded(tmp_path):
    rows = [{"id": f"q{i}", "doc": "d", "question": f"Q{i}?", "language": "English", "gold": [1] if i < 20 else [],
             "ref": f"Fact {i}.", "answer": f"Says {i}."} for i in range(25)]
    for name, bad in (("model-x_s1", ()), ("model-x_s2", (3,))):
        got = [{**r, "answer": "False."} if i in bad else r for i, r in enumerate(rows)]
        (tmp_path / f"{name}.json").write_text(json.dumps({"rows": got}))
    d = tmp_path / "blind"
    sheet(d, [tmp_path / "model-x_s1.json", tmp_path / "model-x_s2.json"], random.Random(1))
    return d


def marks(d, wrong=lambda k: k.get("control") == "wrong" or k["answer"] == "False."):
    f = d.parent / "marks.json"
    f.write_text(json.dumps({c: {"mark": "wrong" if wrong(k) else "right"} for c, k in json.loads(key_file(d).read_text()).items()}))
    return f


def test_a_second_grader_marks_a_part_of_the_same_sheet(graded, capsys):
    part(graded, 10, random.Random(1))
    first, second = json.loads(marks(graded).read_text()), graded.parent / "second.json"
    second.write_text(json.dumps({c: m for c, m in first.items() if f"name={c} " in (graded / "part.html").read_text()}))
    score(graded, marks(graded), second)
    assert "two graders agree on" in capsys.readouterr().out
    assert len(json.loads(second.read_text())) == 10


def test_the_sheet_hides_where_an_answer_comes_from(graded):
    for f in graded.iterdir():
        assert "model-x" not in f.read_text() and "control" not in f.read_text().replace("controls", "")
    assert len(json.loads((graded / "sheet.json").read_text())) == 26 + 15  # repeats once, plus the planted ones


def test_marks_go_back_to_their_runs(graded, capsys):
    score(graded, marks(graded), None)
    out = capsys.readouterr().out
    assert "15/15" in out and "answered right 20/20" in out and "answered right 19/20 (75-100 %) q3" in out


def test_a_careless_grader_is_caught_and_gaps_refused(graded, capsys):
    f = marks(graded, lambda k: False)
    score(graded, f, None)
    assert "10/15" not in (out := capsys.readouterr().out) and "should be: 5/15" in out
    m = json.loads(f.read_text())
    m.pop("a001")
    f.write_text(json.dumps(m))
    with pytest.raises(SystemExit):
        score(graded, f, None)
