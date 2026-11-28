"""Build notebooks/04-many-tries.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("04-many-tries.ipynb")
header(nb, "04", "Many tries: pass@k and pass^k",
       "A learner asks the tutor the same thing on three different days. What is the chance "
       "they get the right fact *every* time, and is that the number we have been reporting?",
       "Lesson 6 (EVA 5, Chen et al. 2021, Yao et al. 2024)", "20 min", "build_nb04.py")
nb.code(SETUP)

nb.md("""
## 1. Two different questions about the same tries

A system that makes several attempts can be asked two very different things (Lesson 6):

* **pass@k** (Chen et al. 2021, arXiv 2107.03374): *at least one* of k tries works. Right for a
  programmer who runs the tests and keeps the good attempt.
* **pass^k** (Yao et al. 2024, τ-bench, arXiv 2406.12045): *all* k tries work. Right when every
  conversation must go well, e.g. a support agent. **[PUBLISHED]** In τ-bench, gpt-4o solved about
  61 % of retail tasks on one try but only about 25 % reliably across 8 tries.

A learner cannot "keep the best answer": they do not know which one is right. **A tutor is a pass^k
system.** Every benchmark question here was asked n = 3 times, so both can be estimated, per
question, without bias:

pass@k = 1 − C(n − c, k) / C(n, k) and pass^k = C(c, k) / C(n, k), where c of the n tries passed.
""")
nb.md("""
**By hand**, one question with c = 2 of n = 3 passing: pass@2 = 1 − C(1,2)/C(3,2) = 1 − 0/3 = 1;
pass^2 = C(2,2)/C(3,2) = 1/3. Pass@1 is simply c/n = 2/3 for both.
""")
nb.code("""
print(M.pass_at_k(3, 2, 2), M.pass_hat_k(3, 2, 2), M.pass_at_k(3, 2, 1))
""")

nb.md("""
## 2. The app's run, with and without the pack
""")
nb.code("""
ap = DATA / "de_pack_app_prompt_2026-11-28.json"; artefact(ap)
def per_question(path, key):
    df = pd.DataFrame(rows(path, key))
    return df.groupby("qid")["judge"].agg(n="count", c="sum")
def curves(pq):
    return {k: (np.mean([M.pass_at_k(n, c, k) for n, c in pq.values]),
                np.mean([M.pass_hat_k(n, c, k) for n, c in pq.values])) for k in (1, 2, 3)}
table = []
for name, key in {"without pack": "nopack", "with pack (the app)": "v0"}.items():
    for k, (at, hat) in curves(per_question(ap, key)).items():
        table.append({"run": name, "k": k, "pass@k": round(at, 3), "pass^k": round(hat, 3)})
table = pd.DataFrame(table); display(table.pivot(index="k", columns="run"))
""")
nb.code("""
fig, ax = plt.subplots(figsize=(6.4, 3.2))
for (name, g), col in zip(table.groupby("run", sort=False), (NEUTRAL_C, ACCENT_C)):
    ax.plot(g.k, g["pass@k"], "o-", color=col, label=f"{name}: pass@k (at least one)")
    ax.plot(g.k, g["pass^k"], "s--", color=col, label=f"{name}: pass^k (every one)")
ax.set_xticks([1, 2, 3]); ax.set_xlabel("k tries"); ax.set_ylabel("rate (judge-scored)")
ax.legend(fontsize=7, loc="lower left"); plt.tight_layout(); plt.show()
""")
nb.code("""
t = table.set_index(["run", "k"])
w, wo = "with pack (the app)", "without pack"
def say(run):
    p1, p3 = t.loc[(run, 1), "pass@k"], t.loc[(run, 3), "pass^k"]
    if p1 == p3:
        return (f"**{run}**: pass@1 = pass^3 = {p1:.3f}. Every question is all-or-nothing (3 of 3 or "
                "0 of 3): the failures are *systematic*, the same wrong answer each time, not random.")
    return (f"**{run}**: one try is right {p1:.3f} of the time, all three only {p3:.3f}: some answers "
            "are *unstable*, right on one try and wrong on another.")
display(Markdown("**[RECOMPUTED]** " + say(w) + "\\n\\n" + say(wo) +
                 "\\n\\nEvery score reported so far in this project was pass@1."))
""")

nb.md("""
## 3. The trap: tries that are not independent

The estimators assume the n tries are **independent samples** of the system. At temperature 0 the
model is deterministic, so three tries are one try written three times. Look at what that does to
the numbers, on the 21 original traps at three temperatures:
""")
nb.code("""
tp = DATA / "granite_temperature_2026-11-28.json"; artefact(tp)
out = []
for t in ("0.7", "0.3", "0.0"):
    pq = per_question(tp, t); cv = curves(pq)
    distinct = pd.DataFrame(rows(tp, t)).groupby("qid")["answer"].nunique().mean()
    out.append({"temperature": t, "pass@1": round(cv[1][0], 3), "pass@3": round(cv[3][0], 3),
                "pass^3": round(cv[3][1], 3), "mean distinct answers of 3": round(distinct, 2)})
display(pd.DataFrame(out))
""")
nb.md("""
At t = 0.0, pass@1 = pass@3 = pass^3: not because the tutor became perfectly reliable, but because
the "three tries" are copies. **Stop and predict:** does that make t = 0 the most reliable setting
for the learner?
<details><summary>Answer</summary>

Not necessarily. Determinism removes *sampling* variation, but the learner's real variation comes
from how they phrase the question. A fair pass^k for a tutor varies the **phrasing** (same fact,
k different wordings), not just the random seed. That is a test set we have not built yet.
</details>
""")

nb.md("""
That distinction matters for the fix. Instability (pass^3 < pass@1) is a *sampling* problem: lower
the temperature, or vote over several answers. Systematic failure (pass^3 = pass@1) is a *knowledge
or behaviour* problem: no amount of resampling helps, and that is where the pack's run sits.

## 4. Which questions are unreliable rather than wrong?

pass^k separates two kinds of weak question: **always wrong** (c = 0) and **sometimes wrong**
(0 < c < n). They need different fixes: the first is a knowledge gap, the second an unstable answer.
""")
nb.code("""
pq = per_question(ap, "v0").merge(per_question(ap, "nopack"), left_index=True, right_index=True,
                                  suffixes=("_pack", "_nopack"))
pq["kind (with pack)"] = np.select([pq.c_pack == 0, pq.c_pack < pq.n_pack], ["always wrong", "sometimes wrong"], "always right")
display(pq.sort_values("c_pack"))
""")

closing(
    nb,
    {"pass@k": "chance that at least one of k tries is right (Chen et al. 2021)",
     "pass^k": "chance that all k tries are right (Yao et al. 2024); the tutor's metric",
     "unbiased estimator": "computed from n tries with c correct by counting combinations, not 1 − (1 − c/n)^k",
     "independent tries": "the estimators' assumption; violated at temperature 0"},
    [("Why is pass^k, not pass@k, the right metric for a tutor?",
      "Because the learner cannot pick the right answer among several; every answer they receive "
      "must be right."),
     ("At temperature 0, pass^3 equals pass@1. What does that prove about reliability?",
      "Nothing: the three tries are identical copies, so the estimator's independence assumption fails. "
      "A meaningful pass^k for a tutor varies the question's wording.")],
    ["pass^3 for the app's German run, with and without the pack, judge-scored.",
     "Telling 'always wrong' from 'sometimes wrong' questions."],
    ["Reliability across phrasings: all tries used the same wording.",
     "Corrected rates: these are raw judge scores (apply notebook 03's correction to compare with the truth)."],
    """
    Write three phrasings for each of five held-out-3 questions ("What gender is *Fenster*?",
    "Is it der, die or das Fenster?", "*Fenster*: masculine or neuter?"). Run them through
    `scripts/bench_correctness.py` as a new set and compute pass^3 **across phrasings**. Is it
    lower than the pass^3 across seeds above?
    """)
nb.save()
