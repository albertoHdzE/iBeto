"""Build notebooks/03-the-llm-judge.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("03-the-llm-judge.ipynb")
header(nb, "03", "Measure: the LLM judge and the truth behind its pass rate",
       "Our judge says the tutor passes 30 of 36 held-out answers. What is the tutor's *true* "
       "pass rate, how sure are we, and is it good enough to ship?",
       "Lessons 5 and 5b (EVA 5) + Zheng et al. 2023", "30 min", "build_nb03.py")
nb.code(SETUP)

nb.md("""
## 1. The judge is a thermometer

Every score in this project was produced by an **LLM judge**: llama-3.3-70b reads the question, the
written reference and the answer, and says PASS or FAIL. The book's story (EVA 5): a school nurse's
fast thermometer sometimes flags a healthy child and sometimes misses a fever. If she reads "fever"
for 20 % of children, 20 % is not the truth; but if she knows how often each mistake happens, she
can work back to it. Our judge is that thermometer.

The book's recipe for a judge you can trust:

1. one judge per failure mode, PASS/FAIL, a clear definition, a few examples in its prompt;
2. split the labelled answers: **train** (examples for the prompt), **dev** (tune the prompt),
   **test** (used once, at the end);
3. measure on test: **TPR** = share of real PASS it calls PASS, **TNR** = share of real FAIL it
   calls FAIL.

Where iBeto stands on each step:

| step | iBeto | verdict |
|---|---|---|
| definition + examples | one judge prompt (`JUDGE_SYSTEM`) with a written reference per question | one judge for *all* failure modes: the book warns against this |
| dev set | the 16 hand-graded control answers, used to *choose* the judge (llama 16/16 kept, two others rejected) | it is a dev set, so it cannot also be the test |
| test set | the 120 expert labels of notebook 01, never used to choose or tune anything | the real test |
""")

nb.md("""
## 2. What "16/16 controls" actually guarantees

Before every grading run the judge must reproduce 16 hand-graded verdicts (8 PASS, 8 FAIL) or it
is refused. 16/16 sounds perfect. **Stop and predict**: if a judge got all 8 PASS controls right,
how low could its true TPR still plausibly be?
""")
nb.code("""
# Exact one-sided 95 % lower bound (Clopper–Pearson) when k of k are right: 0.05 ** (1/k)
for k in (8, 16, 40):
    print(f"all {k:>2} right → true rate could still be as low as {0.05 ** (1 / k):.3f} (95 % lower bound)")
""")
nb.md("""
So the control gate is a good **smoke alarm** (a judge that ignores the format, like the rejected
qwen3.5-27b at 0/16, is caught at once) but a weak **ruler**: 8 examples per class cannot pin down
the error rates the correction needs. The book's guidance is 30–50 PASS and 30–50 FAIL in the test
set; our 120 expert labels have 68 and 52.
""")

nb.md("""
## 3. The judge's report card on the test set
""")
nb.code("""
lab = pd.read_csv(EVAL_DATA / "labels_expert.csv").merge(
    pd.read_csv(EVAL_DATA / "labels_expert_judge.csv"), on="item")   # judge column from notebook 02
artefact(EVAL_DATA / "labels_expert.csv")
y = (lab.label == "PASS").astype(int).tolist()          # truth  [EXPERT LABELS]
p = (lab.judge == "PASS").astype(int).tolist()          # judge
c = M.confusion(y, p); tpr, tnr = M.tpr_tnr(y, p)
print(c); print(f"TPR = {tpr:.3f}   TNR = {tnr:.3f}   TPR + TNR − 1 = {tpr + tnr - 1:.3f}")
""")
nb.code("""
fig, ax = plt.subplots(figsize=(4.6, 3.4))
mat = np.array([[c["tp"], c["fn"]], [c["fp"], c["tn"]]])
colors = np.array([[PASS_C, NEUTRAL_C], [FAIL_C, PASS_C]])
for i in range(2):
    for j in range(2):
        ax.add_patch(plt.Rectangle((j, 1 - i), 1, 1, color=colors[i, j], alpha=0.25 if colors[i, j] != FAIL_C else 0.45))
        ax.text(j + 0.5, 1.5 - i, str(mat[i, j]), ha="center", va="center", fontsize=16)
ax.set_xlim(0, 2); ax.set_ylim(0, 2); ax.set_xticks([0.5, 1.5], ["judge: PASS", "judge: FAIL"])
ax.set_yticks([1.5, 0.5], ["truth: PASS", "truth: FAIL"]); ax.grid(False)
ax.set_title(f"TPR {tpr:.2f} (top row) · TNR {tnr:.2f} (bottom row)", fontsize=9)
plt.tight_layout(); plt.show()
""")
nb.md("""
The red cell is the dangerous one: real failures the judge **let through**. Read them; they are the
judge's blind spot, and therefore the tutor failures no score in this project could see.
""")
nb.code("""
fn = lab[(lab.label == "FAIL") & (lab.judge == "PASS")]
display(fn[["qid", "answer", "note"]])
""")

nb.md("""
## 4. Back from the reading to the truth (Rogan–Gladen)

The judge reports a pass rate p_obs. With θ the true rate:

p_obs = θ · TPR + (1 − θ) · (1 − TNR), so **θ = (p_obs + TNR − 1) / (TPR + TNR − 1)**, clipped to
[0, 1] (EVA 5). Check with a perfect judge: (p + 1 − 1)/(1 + 1 − 1) = p.

Apply it to the run the app actually ships: Granite with the German pack and the app's tutor
prompt, on held-out set 3 (36 answers).
""")
nb.code("""
ap = DATA / "de_pack_app_prompt_2026-11-28.json"; artefact(ap)
runs = {"without pack": "nopack", "with pack (the app)": "v0"}
for name, key in runs.items():
    v = [r["judge"] for r in rows(ap, key)]
    p_obs = float(np.mean(v)); theta = M.corrected_success_rate(p_obs, tpr, tnr)
    print(f"{name:20} judge says {sum(v)}/{len(v)} = {p_obs:.3f}  →  corrected θ = {theta:.3f}")
""")
nb.code("""
for name, key in runs.items():
    v = [r["judge"] for r in rows(ap, key)]
    th = M.corrected_success_rate(float(np.mean(v)), tpr, tnr)
    up, down = (1 - tnr) * (1 - th), (1 - tpr) * th
    display(Markdown(f"**{name}** (θ = {th:.3f}): false passes push the reading **up** by "
                     f"(1 − TNR)(1 − θ) = {up:.3f}; missed passes pull it **down** by (1 − TPR)θ = "
                     f"{down:.3f} → the raw rate is too **{'high' if up > down else 'low'}**."))
""")
nb.md("""
The book's rule of thumb, "a judge with low TNR makes the raw rate look better than the truth", is
only half the story. Two errors pull in opposite directions, and which one wins depends on the true
rate itself: when failures are common the false passes dominate (the rate is corrected down); when
the tutor is mostly right, the few missed passes dominate (corrected up). Our two runs sit on
opposite sides of that balance. **Proactive nuance:** never guess the direction, compute it.
""")

nb.md("""
## 5. How sure? The bootstrap, and decide with the worst case

TPR and TNR came from one test set of 120 answers. The bootstrap imitates "another test set": draw
120 (label, judge) **pairs** with replacement, recompute TPR, TNR and θ, repeat thousands of times;
the middle 95 % is the interval (EVA 5). Then decide with the interval, not the point.

The bar is a product decision. For a tutor that a learner trusts to be right, we declare
**0.90** as the bar **[HYPOTHESIS]**: one wrong fact in ten answers.
""")
nb.code("""
BAR = 0.90; print("bar:", f"{BAR:.2f}")
res = {}
for name, key in runs.items():
    v = [r["judge"] for r in rows(ap, key)]
    th, lo, hi = M.bootstrap_ci(y, p, v, B=4000, seed=0)
    res[name] = (th, lo, hi, M.ship_decision(lo, hi, BAR))
    print(f"{name:20} θ = {th:.3f}  95 % interval [{lo:.3f}, {hi:.3f}]  →  {res[name][3]}")
""")
nb.code("""
fig, ax = plt.subplots(figsize=(6.4, 2.4))
for i, (name, (th, lo, hi, dec)) in enumerate(res.items()):
    ax.plot([lo, hi], [i, i], color=ACCENT_C, lw=3); ax.plot(th, i, "o", color=ACCENT_C)
    ax.text(hi + 0.01, i, dec, va="center")
ax.axvline(BAR, color=FAIL_C, ls="--"); ax.text(BAR, len(res) - 0.4, f" bar {BAR}", color=FAIL_C)
ax.set_yticks(range(len(res)), list(res)); ax.set_xlim(0.3, 1.05); ax.set_ylim(-0.6, len(res) - 0.2)
ax.set_xlabel("true pass rate θ (corrected), test-set bootstrap"); plt.tight_layout(); plt.show()
""")

nb.md("""
### Beyond the book: the interval is still too narrow

The book's bootstrap resamples only the judge's test set and keeps p_obs fixed, which is fine when
the production set has thousands of answers (EVA 5). Ours has **36 answers on 12 questions**, and
answers to the same question are not independent. Resampling *questions* as well (all 3 answers of
a drawn question together) shows the honest width:
""")
nb.code("""
def bootstrap_both(y, p, run_rows, B=4000, seed=0):
    rng = np.random.default_rng(seed); y, p = np.asarray(y), np.asarray(p)
    by_q = pd.DataFrame(run_rows).groupby("qid")["judge"].apply(list)
    qs, kept = by_q.index.to_numpy(), []
    for _ in range(B):
        i = rng.integers(0, len(y), len(y)); yb, pb = y[i], p[i]
        P, F = yb.sum(), len(yb) - yb.sum()
        if not P or not F: continue
        t, s = ((yb == 1) & (pb == 1)).sum() / P, ((yb == 0) & (pb == 0)).sum() / F
        if t + s - 1 < 0.05: continue
        drawn = rng.choice(qs, len(qs))
        p_obs = np.mean([v for q in drawn for v in by_q[q]])
        kept.append(min(1, max(0, (p_obs + s - 1) / (t + s - 1))))
    return np.percentile(kept, [2.5, 97.5])
for name, key in runs.items():
    lo, hi = bootstrap_both(y, p, rows(ap, key))
    print(f"{name:20} resampling judge AND questions: [{lo:.3f}, {hi:.3f}]  →  {M.ship_decision(lo, hi, BAR)}")
""")
nb.md("""
Twelve questions are simply too few to say how good the tutor is to within a few points. The
honest report is: *with the pack the tutor is clearly better (notebook 06), but its true pass rate
on this kind of question is only known to lie in a wide band*. More questions, not more decimals.
""")

nb.md("""
## 6. Two traps to check in our own setup

**Leakage.** If a test answer were also a judge control (a few-shot example), the judge would look
better than it is (EVA 5). The controls are real answers from earlier runs, so this must be checked,
not assumed:
""")
nb.code("""
controls = {a.strip() for _, a, _ in load_bench().JUDGE_CONTROLS}
overlap = set(lab.answer.str.strip()) & controls
print(f"test answers that are also judge controls: {len(overlap)}")
""")
nb.md("""
**Verbosity bias** (Zheng et al. 2023, arXiv 2306.05685): judges tend to prefer longer answers. A
cheap probe on our test set: among answers the expert failed, are the ones the judge *passed* longer
than the ones it caught?
""")
nb.code("""
lab["words"] = lab.answer.str.split().str.len()
fails = lab[lab.label == "FAIL"]
print(fails.groupby("judge").words.describe()[["count", "mean", "50%"]])
""")
nb.md("""
Read the counts column before the means: with this few missed failures, a difference in length is
a **[HYPOTHESIS]** at most. The probe is cheap enough to rerun every time the test set grows.
""")

closing(
    nb,
    {"TPR / TNR": "share of real PASS the judge calls PASS / of real FAIL it calls FAIL",
     "Rogan–Gladen correction": "θ = (p_obs + TNR − 1)/(TPR + TNR − 1): the true rate behind a raw rate",
     "bootstrap": "resample (label, prediction) pairs to imitate another test set; read the middle 95 %",
     "dev vs test": "dev is used to choose/tune the judge; test is used once, to report it",
     "ship decision": "ship if the lower bound clears the bar, block if the upper bound misses it, else more data"},
    [("Why can the 16 control answers not serve as the judge's test set?",
      "They were used to choose the judge (a dev set), and 8 per class is far too few: all 8 right is "
      "compatible with a true rate well below 0.9."),
     ("The judge's TNR is lower than its TPR. Is the raw pass rate too high or too low?",
      "It depends on the true rate: false passes push the reading up by (1 − TNR)(1 − θ), missed passes "
      "pull it down by (1 − TPR)θ. Here the no-pack run is corrected down and the with-pack run up.")],
    ["The judge's error rates on 120 expert-labelled answers, and the corrected pass rates of the app.",
     "That with 12 questions the app's true pass rate is known only within a wide band."],
    ["A ship decision for all of German: one fact type mix, single-word questions, one model.",
     "TPR/TNR for other languages or failure modes: the judge was only tested here."],
    """
    1. Grow the test set: label 40 more answers from `docs/research/data/` (aim for FAIL cases the
       judge passed). Rerun this notebook: does the interval shrink, and does TNR move?
    2. Split the judge by failure mode (one prompt for "gender", one for "false premise"). Lesson 5
       says one judge per mode; measure whether TNR on false-premise answers improves.
    """)
nb.save()
