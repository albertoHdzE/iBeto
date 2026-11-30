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
