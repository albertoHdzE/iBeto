"""ibeto.eval.metrics: parity with the learning project's reference evalkit + iBeto additions."""

import importlib.util
import math
import random
from pathlib import Path

import numpy as np
import pytest

from ibeto.eval import metrics as M

REF = Path.home() / "Documents/projects/learning/llm/eva/practice/_solutions/evalkit.py"


def _ref():
    spec = importlib.util.spec_from_file_location("evalkit_ref", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not REF.exists(), reason="learning repository (private) not present")
def test_parity_with_learning_reference():
    R, rng = _ref(), random.Random(7)
    shared = [n for n in dir(R) if callable(getattr(R, n)) and not n.startswith("_")
              and getattr(R, n).__module__ == R.__name__]
    assert set(shared) <= set(dir(M)), "a reference function is missing from ibeto.eval.metrics"
    for _ in range(200):
        n = rng.randint(4, 40)
        a = [rng.randint(0, 1) for _ in range(n)]
        b = [rng.randint(0, 1) for _ in range(n)]
        if 0 < sum(a) < n:
            assert M.cohen_kappa(a, b) == R.cohen_kappa(a, b) or (
                math.isnan(M.cohen_kappa(a, b)) and math.isnan(R.cohen_kappa(a, b)))
            assert M.tpr_tnr(a, b) == R.tpr_tnr(a, b) if 0 < sum(a) < n else True
        c, k = rng.randint(0, n), rng.randint(1, n)
        assert M.pass_at_k(n, c, k) == R.pass_at_k(n, c, k)
        assert M.pass_hat_k(n, c, k) == R.pass_hat_k(n, c, k)
        docs = [f"d{i}" for i in range(10)]
        ret = rng.sample(docs, 5)
        grades = {d: rng.randint(0, 3) for d in rng.sample(docs, 4)}
        rel = {d for d, g in grades.items() if g}
        assert M.ndcg_at_k(ret, grades, 5) == R.ndcg_at_k(ret, grades, 5)
        if rel:
            assert M.recall_at_k(ret, rel, 3) == R.recall_at_k(ret, rel, 3)
        assert M.reciprocal_rank(ret, rel) == R.reciprocal_rank(ret, rel)
        x = [rng.random() for _ in range(n)]
        y = [rng.random() for _ in range(n)]
        assert M.paired_difference(x, y) == R.paired_difference(x, y)
        assert M.unpaired_difference(x, y) == R.unpaired_difference(x, y)
    labels = [1] * 40 + [0] * 40
    preds = [1] * 36 + [0] * 4 + [0] * 30 + [1] * 10
    assert M.bootstrap_ci(labels, preds, [1] * 78 + [0] * 22, B=300) == \
        R.bootstrap_ci(labels, preds, [1] * 78 + [0] * 22, B=300)


def test_book_numbers():
    # EVA 4: both Pass 75, both Fail 10, A Pass 85 %, B Pass 80 % -> kappa ~0.48
    a = [1] * 75 + [1] * 10 + [0] * 5 + [0] * 10
    b = [1] * 75 + [0] * 10 + [1] * 5 + [0] * 10
    assert round(M.cohen_kappa(a, b), 2) == 0.48
    # EVA 5: TPR 0.90, TNR 0.75, raw 0.783 -> 0.82
    assert round(M.corrected_success_rate(0.783, 0.90, 0.75), 2) == 0.82
    assert M.pass_at_k(5, 2, 2) == pytest.approx(0.70) and M.pass_hat_k(5, 2, 2) == pytest.approx(0.10)


def test_judged_rate_is_undone_by_the_correction():
    assert M.judged_rate(0.82, 0.90, 0.75) == pytest.approx(0.783)
    for theta in (0, 0.3, 1):
        assert M.corrected_success_rate(M.judged_rate(theta, 0.9, 0.75), 0.9, 0.75) == pytest.approx(theta)


def test_clustered_se_reduces_to_naive_for_singletons_and_grows_with_correlation():
    rng = np.random.default_rng(0)
    v = rng.integers(0, 2, 60).tolist()
    m, se = M.clustered_mean_se(v, list(range(60)))
    assert se == pytest.approx(np.std(v, ddof=1) / math.sqrt(60))
    # 20 questions x 3 identical answers: clusters carry 20, not 60, observations
    q = rng.integers(0, 2, 20)
    vals, cl = np.repeat(q, 3).tolist(), np.repeat(np.arange(20), 3).tolist()
    _, se_c = M.clustered_mean_se(vals, cl)
    naive = np.std(vals, ddof=1) / math.sqrt(60)
    assert se_c > 1.5 * naive


def test_min_detectable_difference():
    assert M.min_detectable_difference(0.5, 100) == pytest.approx(2.8016 * 0.05, rel=1e-4)
