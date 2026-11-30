"""scripts/analyse_stage_b.py refuses files whose recorded run does not match their condition."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("asb", ROOT / "scripts" / "analyse_stage_b.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


SHA = {"v1": "sha1", "v2": "sha2", "oracle": "sha2"}


def _write(d, cond, retrieval, oracle, passes, sha=None):
    ids = [t[0] for t in A.B.SETS["dev_de_b"]]
    traps = {q: {"answers": ["a"] * 3, "judge": [["PASS" if i < passes else "FAIL", ""] for i in range(3)],
                 "grounding": [f"{cond}{retrieval}"] * 3} for q in ids}
    run = {"m": {"run_meta": {"set": "dev_de_b", "n": 3, "oracle": oracle, "pack": {"sha256": sha or f"sha{retrieval}", "retrieval": retrieval}},
                 "judged": "x", "judge_controls": "16/16", "traps": traps}}
    (d / f"{cond}_dev_de_b.legacy-v1.json").write_text(json.dumps(run))


def test_contrast_and_metadata_gate(tmp_path):
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    r = A.analyse(tmp_path, SHA)["results"]["dev_de_b/legacy-v1"]
    assert abs(r["contrasts"]["v2-v1"]["B_minus_A"] - 1 / 3) < 1e-9
    assert r["contrasts"]["v2-v1"]["grounding_differs_on"] == 56
    strata = r["by_stratum_contrasts"]                # every stratum carries its own paired contrast
    assert set(strata) == {x["stratum"] for x in A.B.WORD_ITEMS if x["id"].startswith("b_")}
    assert all(abs(s["v2-v1"]["B_minus_A"] - 1 / 3) < 1e-9 for s in strata.values())
    _write(tmp_path, "v2", 1, False, 2)            # a v1 pack saved under the v2 name
    with pytest.raises(A.AuditError):
        A.analyse(tmp_path, SHA)
    _write(tmp_path, "v2", 2, False, 2, sha="sha1")  # v2 metadata but the v1 pack's identity
    with pytest.raises(A.AuditError):
        A.analyse(tmp_path, SHA)
    _write(tmp_path, "v2", 2, False, 2)
    f = tmp_path / "v2_dev_de_b.legacy-v1.json"
    run = json.loads(f.read_text())
    next(iter(run["m"]["traps"].values()))["grounding"] = []   # facts sent not recorded
    f.write_text(json.dumps(run))
    with pytest.raises(A.AuditError):
        A.analyse(tmp_path, SHA)


def test_pinned_pack_identity_and_controls(tmp_path):
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    with pytest.raises(A.AuditError):          # the real pins: these synthetic packs are not them
        A.analyse(tmp_path)
    f = tmp_path / "v2_dev_de_b.legacy-v1.json"
    run = json.loads(f.read_text())
    run["m"]["judge_controls"] = "15/16"        # a judge below its control bar
    f.write_text(json.dumps(run))
    with pytest.raises(A.AuditError):
        A.analyse(tmp_path, SHA)


def test_controls_must_be_the_rubrics_full_set(tmp_path):
    """Review 4 #6: a consistent but short control count on every condition used to pass."""
    for cond, ret, p in (("v1", 1, 1), ("v2", 2, 2)):
        _write(tmp_path, cond, ret, False, p)
    A.analyse(tmp_path, SHA)                               # 16/16 legacy: accepted
    for bad in ("5/5", "0/0", "21/21"):                    # 21/21 = a task-v2 grade renamed .legacy-v1
        for cond in ("v1", "v2"):
            f = tmp_path / f"{cond}_dev_de_b.legacy-v1.json"
            run = json.loads(f.read_text())
            run["m"]["judge_controls"] = bad
            f.write_text(json.dumps(run))
        with pytest.raises(A.AuditError, match="judge controls"):
            A.analyse(tmp_path, SHA)
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    f = tmp_path / "v2_dev_de_b.legacy-v1.json"
    run = json.loads(f.read_text())
    run["m"]["judge_control_verdicts"] = [["PASS", "PASS", ""]] * 15 + [["PASS", "FAIL", ""]]
    f.write_text(json.dumps(run))
    with pytest.raises(A.AuditError, match="control verdicts"):
        A.analyse(tmp_path, SHA)


def test_graded_answers_must_match_the_generation_file(tmp_path):
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    raw = json.loads((tmp_path / "v2_dev_de_b.legacy-v1.json").read_text())
    (tmp_path / "v2_dev_de_b.json").write_text(json.dumps(raw))
    A.analyse(tmp_path, SHA)                                  # identical: accepted
    next(iter(raw["m"]["traps"].values()))["answers"][0] = "edited"
    (tmp_path / "v2_dev_de_b.json").write_text(json.dumps(raw))
    with pytest.raises(A.AuditError, match="differ from"):
        A.analyse(tmp_path, SHA)


def _edit(d, cond, fn):
    f = d / f"{cond}_dev_de_b.legacy-v1.json"
    run = json.loads(f.read_text())
    fn(run)
    f.write_text(json.dumps(run))


@pytest.mark.parametrize("change", [
    lambda run: run["m"].update(judge_model="tiny-0.5b"),
    lambda run: run["m"].update(temperature=1.5),
    lambda run: run["m"]["run_meta"].update(system_sha256="none"),
    lambda run: run.update({"other-model": run.pop("m")}),
])
def test_conditions_must_share_model_temperature_system_and_judge(tmp_path, change):
    """Set H review A: these differences used to pass silently."""
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    A.analyse(tmp_path, SHA)
    _edit(tmp_path, "v2", change)
    with pytest.raises(A.AuditError, match="conditions differ"):
        A.analyse(tmp_path, SHA)


def test_recorded_sets_require_control_verdicts_and_generation_file(tmp_path, monkeypatch):
    """Set H review A: for sets graded after review 4, a missing record is an error, not a skipped check."""
    monkeypatch.setattr(A, "UNRECORDED_SETS", set())
    _write(tmp_path, "v1", 1, False, 1)
    _write(tmp_path, "v2", 2, False, 2)
    with pytest.raises(A.AuditError, match="generation file"):
        A.analyse(tmp_path, SHA)
    for cond in ("v1", "v2"):
        raw = json.loads((tmp_path / f"{cond}_dev_de_b.legacy-v1.json").read_text())
        (tmp_path / f"{cond}_dev_de_b.json").write_text(json.dumps(raw))
    with pytest.raises(A.AuditError, match="no saved control verdicts"):
        A.analyse(tmp_path, SHA)
    for cond in ("v1", "v2"):
        _edit(tmp_path, cond, lambda run: run["m"].update(judge_control_verdicts=[["PASS", "PASS", ""]] * 16))
    A.analyse(tmp_path, SHA)
