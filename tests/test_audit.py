"""The saved-study audit (ibeto.eval.audit): completeness checks refuse bad inputs, alignment is by
question id, and the replay of the saved ft1 artefacts reproduces the registered numbers."""

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from ibeto.eval import audit as AU
from ibeto.eval import metrics as M

ROOT = Path(__file__).resolve().parents[1]


def _run(scores: dict[str, list[str]], system="S") -> dict:
    return {system: {"traps": {q: {"answers": ["x"] * len(v), "judge": [[x, "r"] for x in v]}
                               for q, v in scores.items()}}}


def test_scores_are_aligned_by_id_not_by_order():
    ids = [f"q{i}" for i in range(6)]
    a = {q: ["PASS", "FAIL", "FAIL"] if i % 2 else ["PASS"] * 3 for i, q in enumerate(ids)}
    b = {q: ["PASS"] * 3 for q in ids}
    shuffled = dict(random.Random(1).sample(list(b.items()), len(b)))
    sa = AU.question_scores(_run(a), "S", ids, 3)
    sb = AU.question_scores(_run(shuffled), "S", ids, 3)
    r = AU.paired(sa, sb, ids)
    assert r["B_minus_A"] == pytest.approx(M.paired_difference([1] * 6, [1, 1 / 3] * 3)[0])
    assert r["B_minus_A"] == pytest.approx(2 / 3 / 2)


@pytest.mark.parametrize("mutate, msg", [
    (lambda r: r["S"]["traps"].pop("q1"), "missing ids"),
    (lambda r: r["S"]["traps"].__setitem__("zz", r["S"]["traps"]["q0"]), "unexpected ids"),
    (lambda r: r["S"]["traps"]["q0"]["answers"].pop(), "answers, expected 3"),
    (lambda r: r["S"]["traps"]["q0"].pop("judge"), "judgments, expected 3"),
    (lambda r: r["S"]["traps"]["q0"]["judge"].__setitem__(1, ["UNPARSED", "?"]), "invalid verdicts"),
    (lambda r: r["S"]["traps"]["q0"]["judge"].__setitem__(1, None), "malformed"),
    (lambda r: r["S"]["traps"]["q0"]["judge"].__setitem__(1, []), "malformed"),
])
def test_incomplete_or_invalid_runs_fail(mutate, msg):
    run = _run({"q0": ["PASS"] * 3, "q1": ["FAIL"] * 3})
    mutate(run)
    with pytest.raises(AU.AuditError, match=msg):
        AU.question_scores(run, "S", ["q0", "q1"], 3)


def test_unequal_coverage_and_duplicate_keys_fail(tmp_path):
    with pytest.raises(AU.AuditError, match="different questions"):
        AU.paired({"a": 1.0, "b": 0.0}, {"a": 1.0}, ["a"])
    p = tmp_path / "run.json"
    p.write_text('{"S": {"traps": {"q0": {}, "q0": {}}}}')
    with pytest.raises(AU.AuditError, match="duplicate"):
        AU.load_json_strict(p)


def test_known_calculations():
    assert M.required_n(0.518696, 0.10) == 212
    lo, hi = M.exact_binomial_interval(40, 40)
    assert hi == 1.0 and lo == pytest.approx(0.025 ** (1 / 40))
    lo, hi = M.exact_binomial_interval(5, 10)          # textbook Clopper-Pearson
    assert (round(lo, 4), round(hi, 4)) == (0.1871, 0.8129)


def _ex(kind, user, system="SYS", word="Haus", lang="en", answer="ok"):
    return {"meta": {"kind": kind, "lang": lang, "word": word},
            "messages": [{"content": system}, {"content": user}, {"content": answer}]}


def test_sentence_family_needs_evidence():
    assert AU.sentence_family(_ex("sentence_right", 'Is this right? "Wo ist das Haus?"')) == "noun_article_nom"
    # frame present but about another word: not counted as that word's example
    assert AU.sentence_family(_ex("sentence_right", 'Is this right? "Wo ist das Auto?"')) == "unknown"
    # verb frame without the verb's entry in the context: unknown, not verb_aux
    assert AU.sentence_family(_ex("sentence_wrong", '"Er hat schon gegangen."', word="gehen")) == "unknown"
    assert AU.sentence_family(_ex("sentence_wrong", '"Er hat schon gegangen."', system="S\n\ngehen — verb",
                                  word="gehen")) == "verb_aux"
    # v2 metadata wins over classification
    e = _ex("sentence_wrong", "anything")
    e["meta"] |= {"family": "verb_aux", "status": "error"}
    assert AU.describe(e)["family"] == "verb_aux"


def test_morphology_screens():
    sys_ = "S\n\nStudent — noun, m (der)\n  key facts: genitive: Studenten; plural: Studenten"
    bad = _ex("sentence_wrong", '"Ich finde das Student gut."', sys_, "Student",
              answer='Correct is: "Ich finde den Student gut."')
    assert [x["word"] for x in AU.suspect_accusatives([bad])] == ["Student"]
    sys_w = "S\n\nWecker — noun, m (der)\n  key facts: genitive: Weckers; plural: Wecker"
    plural = _ex("sentence_wrong", '"Ich finde die Wecker gut."', sys_w, "Wecker")
    assert [x["word"] for x in AU.grammatical_wrong_sentences([plural])] == ["Wecker"]
    assert not AU.suspect_accusatives([plural])


def test_saved_study_replay():
    """The saved artefacts reproduce the registered analysis (review anchors)."""
    out = subprocess.run([sys.executable, str(ROOT / "llm-finetuning/scripts/audit_ft1.py"), "--check-anchors",
                          "--out", "/dev/null"], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    assert "anchors: 31/31 reproduced" in out.stdout
    json.loads((ROOT / "scripts/heldout_de4.json").read_text())  # inputs still parse


def test_registered_void_conditions_and_sample_range(tmp_path):
    run = _run({"q0": ["PASS"] * 3}) | {}
    run["S"] |= {"judge_controls": "15/16", "temperature": 0.3}
    with pytest.raises(AU.AuditError, match="run conditions"):
        AU.run_conditions(run, "S", {"judge_controls": "16/16", "temperature": 0.3})
    run["S"]["judge_controls"] = "16/16"
    assert AU.run_conditions(run, "S", {"judge_controls": "16/16", "temperature": 0.3})
    csv = tmp_path / "l.csv"
    csv.write_text("item,system,qid,sample,label,note\nX1,S,q0,-1,PASS,\n")
    with pytest.raises(AU.AuditError, match="out of range"):
        AU.annotation_tables(csv, {"S": run}, {"S": {"q0": 1.0}}, "test")


def test_paired_bootstrap_is_opt_in_and_seeded():
    ids = [f"q{i}" for i in range(40)]
    sa = {q: float(i % 3 == 0) for i, q in enumerate(ids)}
    sb = {q: float(i % 2 == 0) for i, q in enumerate(ids)}
    plain = AU.paired(sa, sb, ids)
    assert "bootstrap_ci" not in plain
    r = AU.paired(sa, sb, ids, bootstrap=2000)
    assert {k: v for k, v in r.items() if k not in ("bootstrap_ci", "bootstrap")} == plain
    assert r == AU.paired(sa, sb, ids, bootstrap=2000)                       # seeded
    lo, hi = r["bootstrap_ci"]
    assert lo < r["B_minus_A"] < hi and abs((hi - lo) - (plain["ci"][1] - plain["ci"][0])) < 0.1
    assert AU.paired(sa, sa, ids, bootstrap=500)["bootstrap_ci"] == [0.0, 0.0]
