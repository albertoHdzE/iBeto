"""export_parity.py run: identity bookkeeping without any model runtime. A wrong file fails the
claim, a missing expectation leaves it unverified, and nothing counts as agreement unless run."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "llm-finetuning" / "scripts" / "export_parity.py"


def _run(tmp_path, *extra):
    prompts = tmp_path / "p.json"
    prompts.write_text(json.dumps({"items": [{"id": "a", "kind": "gender", "messages": [{}, {"content": "q"}],
                                              "field": None}]}))
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"not a model")
    out = tmp_path / f"out{len(list(tmp_path.glob('out*')))}.json"
    r = subprocess.run([sys.executable, str(SCRIPT), "run", "--prompts", str(prompts), "--gguf-q4", str(gguf),
                        "--out", str(out), *extra], capture_output=True, text=True, cwd=ROOT)
    return r, (json.loads(out.read_text()) if out.exists() else None), gguf


def test_identity_mismatch_fails_even_without_a_runtime(tmp_path):
    r, res, _ = _run(tmp_path, "--expect", "gguf-q4=" + "0" * 64)
    assert r.returncode == 1 and res["status"] == "FAILED: identity mismatch"
    assert res["stages"]["gguf-q4"]["status"].startswith("unavailable")
    assert res["exact_agreement"] == {}


def test_matching_identity_but_nothing_run_is_unverified(tmp_path):
    import hashlib
    r, res, gguf = _run(tmp_path)
    sha = hashlib.sha256(gguf.read_bytes()).hexdigest()
    r2, res2, _ = _run(tmp_path, "--expect", f"gguf-q4={sha}")
    assert res["status"] == "unverified" and res2["status"] == "unverified"      # no stage ran
    assert res2["identity_checks"]["gguf-q4"]["match"] is True


def test_refuses_to_overwrite(tmp_path):
    r, _, _ = _run(tmp_path)
    out = next(tmp_path.glob("out*.json"))
    r2 = subprocess.run([sys.executable, str(SCRIPT), "run", "--prompts", str(tmp_path / "p.json"),
                         "--out", str(out)], capture_output=True, text=True, cwd=ROOT)
    assert r2.returncode == 2


def test_a_stage_that_ran_without_its_identity_is_not_verified(tmp_path, monkeypatch):
    """Review finding: a correct adapter hash must not certify outputs from an unchecked GGUF."""
    import hashlib
    import importlib.util
    spec = importlib.util.spec_from_file_location("ep", SCRIPT)
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)
    monkeypatch.setattr(ep, "run_llama_server", lambda server, gguf, items, port: ["same"] * len(items))
    prompts = tmp_path / "p.json"
    prompts.write_text(json.dumps({"items": [{"id": "a", "kind": "gender", "messages": [{}, {"content": "q"}],
                                              "field": None}]}))
    gguf, server = tmp_path / "m.gguf", tmp_path / "llama-server"
    gguf.write_bytes(b"x")
    server.write_bytes(b"")
    sha = hashlib.sha256(b"x").hexdigest()

    def go(*extra):
        out = tmp_path / f"o{len(list(tmp_path.glob('o*.json')))}.json"
        monkeypatch.setattr(sys, "argv", ["ep", "run", "--prompts", str(prompts), "--gguf-q4", str(gguf),
                                          "--llama-server", str(server), "--repeat", "2", "--out", str(out), *extra])
        rc = ep.main()
        return rc, json.loads(out.read_text())
    rc, res = go("--expect", "adapter=" + "a" * 64)          # irrelevant identity only
    assert rc == 0 and res["status"].startswith("unverified") and "gguf-q4" in res["status"]
    rc, res = go("--expect", f"gguf-q4={sha}")
    assert res["status"].startswith("identities verified")
    assert res["stages"]["gguf-q4"]["self_agreement"] == [1]


def test_train_refuses_a_forward_pass_that_differs_from_the_reference(tmp_path):
    """mlx-lm's default Mamba time_step_limit differs from the reference (2026-11-28 finding)."""
    import importlib.util

    import pytest
    pytest.importorskip("mlx_lm")
    spec = importlib.util.spec_from_file_location("train", ROOT / "llm-finetuning" / "scripts" / "train.py")
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    real = Path("~/ibeto-data/models/granite-4.0-h-micro").expanduser()
    cfg = json.loads((real / "config.json").read_text()) if (real / "config.json").exists() else {
        "model_type": "granitemoehybrid"}
    if (real / "config.json").exists():
        (tmp_path / "config.json").write_text(json.dumps(cfg))
        assert "time_step_limit" in tr.fidelity_problem(tmp_path)
        cfg["time_step_limit"] = [0.0, float("inf")]
        (tmp_path / "config.json").write_text(json.dumps(cfg))
        assert tr.fidelity_problem(tmp_path) is None
    (tmp_path / "config.json").write_text(json.dumps({"model_type": "llama"}))
    assert tr.fidelity_problem(tmp_path) is None


def test_reference_model_dir_pins_the_clamp_and_symlinks_the_rest(tmp_path):
    import importlib.util

    import pytest
    pytest.importorskip("mlx_lm")
    spec = importlib.util.spec_from_file_location("train", ROOT / "llm-finetuning" / "scripts" / "train.py")
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    real = Path("~/ibeto-data/models/granite-4.0-h-micro").expanduser()
    if not (real / "config.json").exists():
        pytest.skip("base model not downloaded")
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.json").write_text((real / "config.json").read_text())
    (src / "tokenizer.json").write_text("{}")
    assert tr.fidelity_problem(src) is not None
    dst = tr.reference_model_dir(src, tmp_path / "dst")
    assert tr.fidelity_problem(dst) is None
    assert (dst / "tokenizer.json").is_symlink() and not (dst / "config.json").is_symlink()
    assert json.loads((src / "config.json").read_text()).get("time_step_limit") is None   # source untouched
    with pytest.raises(ValueError):
        tr.reference_model_dir(src, dst)


def test_reduced_logprob_files_give_the_same_comparison(tmp_path):
    import importlib.util
    import random

    spec = importlib.util.spec_from_file_location("ep2", SCRIPT)
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)
    rng = random.Random(0)
    V = 300

    def full():
        return [rng.uniform(-20, 0) for _ in range(V)]

    def top(lp, k=20):
        return [[i, lp[i]] for i in sorted(range(V), key=lambda i: -lp[i])[:k]]

    ref = {"runtime": "hf", "model": "~/m", "lp": {}}
    a = {"runtime": "mlx", "model": "~/m-ref", "versions": {"dtype": "bf16"}, "lp": {}}
    b = {"runtime": "mlx", "model": "~/m", "versions": {"dtype": "bf16"}, "lp": {}}
    c = {"runtime": "llama", "model": "~/m", "lp": {}}
    for q in ("p1", "p2", "p2@128"):
        r = full()
        ref["lp"][q] = {"top": top(r), "full": r}
        a["lp"][q] = {"full": [x + rng.gauss(0, 0.01) for x in r]}
        b["lp"][q] = {"full": full()}                     # disagrees
        c["lp"][q] = {"top": top([x + rng.gauss(0, 0.01) for x in r])}
    paths = []
    for name, d in (("hf", ref), ("a", a), ("b", b), ("c", c)):
        (tmp_path / f"{name}.json").write_text(json.dumps(d))
        paths.append(str(tmp_path / f"{name}.json"))
    raw = ep.compare_logprobs(paths[0], paths[1:])
    red = ep.reduce_logprobs(paths[0], paths[1:], tmp_path / "red")
    again = ep.compare_logprobs(str(red[0]), [str(p) for p in red[1:]])
    strip = lambda res: {k: {kk: vv for kk, vv in v.items() if kk != "file"} for k, v in res.items()}  # noqa: E731
    assert strip(raw) == strip(again)
    assert len(raw) == 3                                  # same runtime+dtype twice: labels kept apart
    with pytest.raises(ValueError):
        ep.reduce_logprobs(paths[0], paths[1:], tmp_path / "red")
