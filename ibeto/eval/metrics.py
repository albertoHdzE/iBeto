"""Evaluation metrics for iBeto (used by scripts/ and the llm-evaluation/ notebooks).

Theory owner: the learning project's EVA lap, Shankar & Husain, *Evals for AI Engineers*
(EVA n = chapter n), whose reference implementation is
learning/llm/eva/practice/_solutions/evalkit.py. That repository is private, so iBeto
(public) carries the same functions here; tests/test_eval_metrics.py checks them against
the reference whenever it is present, so the two cannot drift. Papers: Chen et al. 2021
(arXiv 2107.03374, pass@k), Yao et al. 2024 (arXiv 2406.12045, pass^k), Zheng et al. 2023
(arXiv 2306.05685, judge biases), Miller 2024 (arXiv 2411.00640, error bars).

Additions particular to iBeto (not in the reference): clustered_mean_se and
min_detectable_difference (Miller 2024, recommendations 2 and 5).
Convention everywhere: 1 = Pass, 0 = Fail.
"""
import math
from collections import Counter
from math import comb

import numpy as np


# ----------------------------------------------------------------- EVA 4: do two annotators agree?
def percent_agreement(a: list, b: list) -> float:
    """Share of items on which the two annotators gave the same label."""
    if len(a) != len(b) or not a:
        raise ValueError("need two label lists of the same, non-zero length")
    return sum(x == y for x, y in zip(a, b)) / len(a)


def cohen_kappa(a: list, b: list) -> float:
    """Cohen's kappa = (Po - Pe) / (1 - Pe): agreement above what chance alone would give.
    Returns nan when both annotators used one and the same label for everything (Pe = 1: kappa is undefined)."""
    n = len(a)
    po = percent_agreement(a, b)
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in set(ca) | set(cb))
    if pe == 1:
        return math.nan
    return (po - pe) / (1 - pe)


# ----------------------------------------------------------------- EVA 5: how good is the judge?
def confusion(labels: list, preds: list) -> dict:
    """Counts of the 2 x 2 table: human label (1 Pass / 0 Fail) against the judge's prediction."""
    if len(labels) != len(preds):
        raise ValueError("labels and preds differ in length")
    pairs = list(zip(labels, preds))
    return {"tp": pairs.count((1, 1)), "fn": pairs.count((1, 0)), "tn": pairs.count((0, 0)), "fp": pairs.count((0, 1))}


def tpr_tnr(labels: list, preds: list) -> tuple:
    """TPR = share of real Passes the judge calls Pass; TNR = share of real Fails the judge calls Fail."""
    c = confusion(labels, preds)
    if not (c["tp"] + c["fn"]) or not (c["tn"] + c["fp"]):
        raise ValueError("the test set needs both Pass and Fail examples")
    return c["tp"] / (c["tp"] + c["fn"]), c["tn"] / (c["tn"] + c["fp"])


def corrected_success_rate(p_obs: float, tpr: float, tnr: float, min_denom: float = 0.05) -> float:
    """Rogan-Gladen correction (EVA 5): the true pass rate behind a judge's raw pass rate p_obs, clipped to [0, 1]."""
    denom = tpr + tnr - 1
    if denom < min_denom:
        raise ValueError("judge is no better than chance (TPR + TNR - 1 near 0): the correction is unreliable")
    theta = (p_obs + tnr - 1) / denom
    return min(1.0, max(0.0, theta))


def judged_rate(theta: float, tpr: float, tnr: float) -> float:
    """The forward model that corrected_success_rate inverts: the raw pass rate an imperfect judge reports when the
    true rate is theta (true passes caught with tpr, true fails wrongly passed with 1 - tnr)."""
    return theta * tpr + (1 - theta) * (1 - tnr)


def bootstrap_ci(test_labels: list, test_preds: list, unlabeled_preds: list, B: int = 2000, seed: int = 0,
                 level: float = 0.95) -> tuple:
    """Point estimate and bootstrap interval for the true success rate (EVA 5).

    1. theta_hat = corrected_success_rate(p_obs, TPR, TNR), with TPR and TNR from the whole test set and
       p_obs = mean(unlabeled_preds).
    2. B times: resample the (label, pred) PAIRS of the test set with replacement (same size), recompute TPR*
       and TNR*, skip the draw if it has no Pass or no Fail or if TPR* + TNR* - 1 < 0.05, else keep the corrected
       rate. p_obs stays fixed (the book's choice: the unlabeled set is usually much larger than the test set).
    3. Return (theta_hat, L, U) with L, U the (1-level)/2 and (1+level)/2 percentiles of the kept values.
    Use np.random.default_rng(seed), so the same seed gives the same interval. Raise RuntimeError if no draw is kept.
    """
    labels, preds = np.asarray(test_labels, dtype=int), np.asarray(test_preds, dtype=int)
    p_obs = float(np.mean(unlabeled_preds))
    tpr, tnr = tpr_tnr(list(labels), list(preds))
    theta_hat = corrected_success_rate(p_obs, tpr, tnr)
    rng, n, kept = np.random.default_rng(seed), len(labels), []
    for _ in range(B):
        i = rng.integers(0, n, n)
        lb, pb = labels[i], preds[i]
        P, F = lb.sum(), n - lb.sum()
        if P == 0 or F == 0:
            continue
        t, s = ((lb == 1) & (pb == 1)).sum() / P, ((lb == 0) & (pb == 0)).sum() / F
        if t + s - 1 < 0.05:
            continue
        kept.append(min(1.0, max(0.0, (p_obs + s - 1) / (t + s - 1))))
    if not kept:
        raise RuntimeError("no valid bootstrap draw; check the inputs")
    lo, hi = np.percentile(kept, [50 * (1 - level), 50 * (1 + level)])
    return theta_hat, float(lo), float(hi)


def ship_decision(lower: float, upper: float, threshold: float) -> str:
    """'ship' if even the worst case (lower bound) meets the bar, 'block' if even the best case misses it,
    otherwise 'more data' (EVA 5: the width of the interval decides whether you have enough evidence)."""
    if lower >= threshold:
        return "ship"
    if upper < threshold:
        return "block"
    return "more data"


def swap_consistency(verdicts_ab: list, verdicts_ba: list) -> float:
    """Position-bias check for a pairwise judge (Zheng et al. 2023).

    verdicts_ab[i]: the judge's verdict when answer X is shown first (as 'A') and Y second (as 'B').
    verdicts_ba[i]: its verdict on the same pair with the order swapped (Y as 'A', X as 'B').
    Each verdict is 'A', 'B' or 'tie'. A pair is consistent if the same ANSWER wins both times (or both are ties).
    Return the share of consistent pairs. Raise ValueError on lists of different or zero length.
    """
    if len(verdicts_ab) != len(verdicts_ba) or not verdicts_ab:
        raise ValueError("need two verdict lists of the same, non-zero length")
    flip = {"A": "B", "B": "A", "tie": "tie"}
    return sum(x == flip[y] for x, y in zip(verdicts_ab, verdicts_ba)) / len(verdicts_ab)


# ----------------------------------------------------------------- EVA 5 + Chen 2021 + Yao 2024: many tries
def pass_at_k(n: int, c: int, k: int) -> float:
    """Chance that at least one of k tries (drawn from n made, c of them correct) is correct. Unbiased (Chen 2021)."""
    if not 0 <= c <= n or not 1 <= k <= n:
        raise ValueError("need 0 <= c <= n and 1 <= k <= n")
    if n - c < k:
        return 1.0
    return 1 - comb(n - c, k) / comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """pass^k (Yao et al. 2024, tau-bench): chance that ALL k tries, drawn without replacement from n tries of
    which c succeeded, succeed. Unbiased estimate: C(c, k) / C(n, k). Raise ValueError unless 0 <= c <= n and
    1 <= k <= n."""
    if not 0 <= c <= n or not 1 <= k <= n:
        raise ValueError("need 0 <= c <= n and 1 <= k <= n")
    return comb(c, k) / comb(n, k)


# ----------------------------------------------------------------- EVA 7: retrieval
def precision_at_k(retrieved: list, relevant: set, k: int) -> float:
    """Share of the top-k slots that hold a relevant document (divides by k even if fewer were returned)."""
    return sum(d in relevant for d in retrieved[:k]) / k


def recall_at_k(retrieved: list, relevant: set, k: int) -> float:
    """Share of all the relevant documents that appear in the top k."""
    if not relevant:
        raise ValueError("recall is undefined for a query with no relevant document")
    return sum(d in relevant for d in retrieved[:k]) / len(relevant)


def hit_rate_at_k(retrieved: list, relevant: set, k: int) -> float:
    """1.0 if at least one relevant document is in the top k, else 0.0."""
    return float(any(d in relevant for d in retrieved[:k]))


def reciprocal_rank(retrieved: list, relevant: set, k: int | None = None) -> float:
    """1 / (position of the FIRST relevant document), counting from 1; 0.0 if none in the top k."""
    for i, d in enumerate(retrieved[:k] if k else retrieved, start=1):
        if d in relevant:
            return 1 / i
    return 0.0


def mrr(runs: list, k: int | None = None) -> float:
    """Mean reciprocal rank over runs = [(retrieved, relevant), ...]."""
    return sum(reciprocal_rank(r, rel, k) for r, rel in runs) / len(runs)


def dcg_at_k(gains: list, k: int) -> float:
    """Discounted cumulative gain: gain at position i is divided by log2(i + 1), positions counted from 1."""
    return sum(g / math.log2(i + 1) for i, g in enumerate(gains[:k], start=1))


def ndcg_at_k(retrieved: list, grades: dict, k: int) -> float:
    """NDCG@k = DCG@k of the ranking / DCG@k of the ideal ranking (EVA 7).

    grades maps doc id -> graded relevance (0, 1, 2, ...); a doc not in grades has relevance 0. The IDEAL ranking
    sorts ALL graded documents by relevance, including relevant ones the retriever never returned. Return 0.0
    when no document has positive relevance. Use dcg_at_k.
    """
    ideal = dcg_at_k(sorted(grades.values(), reverse=True), k)
    if ideal == 0:
        return 0.0
    return dcg_at_k([grades.get(d, 0) for d in retrieved], k) / ideal


# ----------------------------------------------------------------- EVA 3 and EVA 8: counting failures
def failure_mode_counts(annotations: list) -> list:
    """annotations[i] = the failure modes found in trace i (empty = the trace passed). Returns
    [(mode, count, share of traces)], most frequent first, ties by name."""
    c = Counter(m for modes in annotations for m in set(modes))
    return [(m, k, k / len(annotations)) for m, k in sorted(c.items(), key=lambda x: (-x[1], x[0]))]


def transition_heatmap(traces: list) -> Counter:
    """Transition failure heatmap (EVA 8) as a Counter of (from_state, in_state) -> number of traces.

    Each trace is {"states": [s0, s1, ...], "failed_at": index or None}. For a failing trace, in_state is
    states[failed_at] (where the FIRST failure happened) and from_state is the last state completed before it,
    states[failed_at - 1], or "START" when failed_at is 0. Traces with failed_at None are skipped.
    """
    return Counter(((t["states"][t["failed_at"] - 1] if t["failed_at"] else "START"), t["states"][t["failed_at"]])
                   for t in traces if t["failed_at"] is not None)


# ----------------------------------------------------------------- EVA 9 + Miller 2024: comparing two versions
def paired_difference(a: list, b: list, z: float = 1.96) -> tuple:
    """Compare version A and version B scored on the SAME questions (Miller 2024, recommendation 4).

    d_i = a_i - b_i. Return (mean of d, standard error of that mean, (mean - z*SE, mean + z*SE)), where
    SE = sample standard deviation of d (divide by n - 1) / sqrt(n). Raise ValueError if n < 2 or the lengths differ.
    """
    if len(a) != len(b) or len(a) < 2:
        raise ValueError("need two score lists of the same length, n >= 2")
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    m, se = float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))
    return m, se, (m - z * se, m + z * se)


def unpaired_difference(a: list, b: list, z: float = 1.96) -> tuple:
    """The same comparison ignoring that the questions are shared: SE = sqrt(var(a)/n + var(b)/n)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    m = float(a.mean() - b.mean())
    se = float(math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    return m, se, (m - z * se, m + z * se)


def ci_gate(rates: dict, minimums: dict) -> tuple:
    """CI deploy gate (EVA 9): every metric in `minimums` must reach its minimum. A metric with no result fails
    (a gate that passes on missing data is a gate that tests nothing). Returns (passed, sorted failing names)."""
    failing = sorted(m for m, lo in minimums.items() if m not in rates or rates[m] < lo)
    return not failing, failing


# ----------------------------------------------------------------- Miller 2024: clusters and power
def clustered_mean_se(values: list, clusters: list) -> tuple:
    """Mean of `values` and its cluster-robust standard error (Miller 2024, recommendation 2).

    Use when observations come in related groups, e.g. 3 sampled answers to the same question:
    they are not independent, so the naive SE (sd / sqrt(N)) is too small. With cluster means
    m_c, sizes n_c and grand mean m: SE^2 = sum_c n_c^2 (m_c - m)^2 / N^2 * C / (C - 1).
    """
    v, g = np.asarray(values, dtype=float), np.asarray(clusters)
    if len(v) != len(g) or len(v) < 2:
        raise ValueError("need values and clusters of the same length, n >= 2")
    m, n = float(v.mean()), len(v)
    keys = list(dict.fromkeys(g.tolist()))
    if len(keys) < 2:
        raise ValueError("need at least two clusters")
    s = sum((len(v[g == c]) * (v[g == c].mean() - m)) ** 2 for c in keys)
    return m, float(math.sqrt(s / n**2 * len(keys) / (len(keys) - 1)))


def min_detectable_difference(sd_diff: float, n: int, z_alpha: float = 1.96,
                              z_power: float = 0.8416) -> float:
    """Smallest true mean paired difference a test of n questions detects with 80 % power at
    a two-sided 5 % level (Miller 2024, recommendation 5): (z_alpha + z_power) * sd / sqrt(n)."""
    if n < 2 or sd_diff < 0:
        raise ValueError("need n >= 2 and sd_diff >= 0")
    return (z_alpha + z_power) * sd_diff / math.sqrt(n)


def required_n(sd_diff: float, delta: float, z_alpha: float = 1.96, z_power: float = 0.8416) -> int:
    """Inverse of min_detectable_difference: the number of independent questions (rounded up) for
    which a true mean paired difference `delta` is detected with the given power under the same
    two-sided normal approximation. A planning number, not retrospective 'observed power'."""
    if delta <= 0 or sd_diff < 0:
        raise ValueError("need delta > 0 and sd_diff >= 0")
    return math.ceil(((z_alpha + z_power) * sd_diff / delta) ** 2)


def exact_binomial_interval(k: int, n: int, level: float = 0.95) -> tuple:
    """Clopper-Pearson (exact) two-sided interval for a binomial proportion k/n, assuming n
    independent Bernoulli trials. For k = n the lower bound is ((1 - level) / 2) ** (1 / n):
    40/40 agreements give about 0.912, not 1. Solved by bisection on the binomial tail."""
    if not 0 <= k <= n or n < 1:
        raise ValueError("need 0 <= k <= n and n >= 1")
    a = (1 - level) / 2

    def tail_ge(p):   # P(X >= k | p)
        return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))

    def tail_le(p):   # P(X <= k | p)
        return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(0, k + 1))

    def solve(f, target, increasing):
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if (f(mid) < target) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else solve(tail_ge, a, True)
    upper = 1.0 if k == n else solve(tail_le, a, False)
    return lower, upper
