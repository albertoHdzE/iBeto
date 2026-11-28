"""Build notebooks/06-comparing-fairly.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("06-comparing-fairly.ipynb")
header(nb, "06", "Comparing two versions fairly",
       "Does the language pack really improve the tutor, or could the gain be noise? And how many "
       "questions would we need to be sure about a smaller gain?",
       "Lesson 10 (EVA 9) + Miller 2024, Adding Error Bars to Evals", "30 min", "build_nb06.py")
nb.code(SETUP)

nb.md("""
## 1. Same questions, two versions

We ran the tutor **with** and **without** the pack on the *same* questions. Some questions are hard
for both versions, some easy for both. Treating the two scores as independent turns that shared
difficulty into noise; comparing **per-question differences** cancels it (EVA 9, and Miller 2024,
arXiv 2411.00640, recommendation 4).

Per question the score is the share of its 3 answers the judge passed (0, ⅓, ⅔ or 1). We use the
app's setup (its tutor prompt) on held-out sets 2 and 3: 24 questions never used for tuning in that
setup.
""")
nb.code("""
ap = DATA / "de_pack_app_prompt_2026-11-28.json"; artefact(ap)
def scores(key):
    return pd.DataFrame(rows(ap, key)).groupby("qid")["judge"].mean()
without = pd.concat([scores("heldout_de2_app_nopack"), scores("nopack")])
with_ = pd.concat([scores("heldout_de2_app_pack"), scores("v0")])
q = pd.DataFrame({"without pack": without, "with pack": with_}).dropna()
print(len(q), "questions;", q.mean().round(3).to_dict())
""")
nb.code("""
fig, ax = plt.subplots(figsize=(6.4, 3.6))
order = q.assign(d=q["with pack"] - q["without pack"]).sort_values(["d", "without pack"]).index
for i, qid in enumerate(order):
    a, b = q.loc[qid, "without pack"], q.loc[qid, "with pack"]
    col = PASS_C if b > a else FAIL_C if b < a else NEUTRAL_C
    ax.plot([a, b], [i, i], color=col, alpha=0.7); ax.plot(a, i, "o", color=NEUTRAL_C, ms=4); ax.plot(b, i, "o", color=col, ms=5)
ax.set_yticks(range(len(order)), order, fontsize=6); ax.set_xlabel("share of the 3 answers judged PASS")
ax.set_title("each line: one question, without pack (grey) → with pack", fontsize=9, loc="left")
plt.tight_layout(); plt.show()
""")
nb.md("""
Most lines are dots: the question scores the same either way. A few move, and almost all move
right. That picture already says more than two averages.
""")

nb.md("""
## 2. Paired versus unpaired: the same data, two analyses
""")
nb.code("""
m_p, se_p, ci_p = M.paired_difference(q["with pack"].tolist(), q["without pack"].tolist())
m_u, se_u, ci_u = M.unpaired_difference(q["with pack"].tolist(), q["without pack"].tolist())
print(f"paired   : gain {m_p:+.3f}, SE {se_p:.3f}, 95 % CI [{ci_p[0]:+.3f}, {ci_p[1]:+.3f}]")
print(f"unpaired : gain {m_u:+.3f}, SE {se_u:.3f}, 95 % CI [{ci_u[0]:+.3f}, {ci_u[1]:+.3f}]")
""")
nb.code("""
fig, ax = plt.subplots(figsize=(6.4, 1.9))
for i, (name, m, ci, col) in enumerate([("unpaired", m_u, ci_u, NEUTRAL_C), ("paired", m_p, ci_p, PASS_C)]):
    ax.plot(ci, [i, i], color=col, lw=4); ax.plot(m, i, "o", color="black")
ax.axvline(0, color=FAIL_C, ls="--"); ax.set_yticks([0, 1], ["unpaired", "paired"])
ax.set_xlabel("gain from the pack (share of answers passed)"); plt.tight_layout(); plt.show()
display(Markdown(f"**[RECOMPUTED]** Same mean gain ({m_p:+.3f}); the paired interval is "
                 f"{(ci_u[1] - ci_u[0]) / (ci_p[1] - ci_p[0]):.1f}× narrower and "
                 f"{'excludes' if ci_p[0] > 0 else 'includes'} zero; the unpaired one "
                 f"{'excludes' if ci_u[0] > 0 else 'includes'} it."))
""")

nb.md("""
## 3. Three answers per question are not three observations

Miller's recommendation 2: when observations come in related groups, use **clustered standard
errors**. Our 3 answers to one question share the question's difficulty (and at low temperature
are often identical), so counting 72 answers as 72 independent observations overstates our
certainty. Compare the naive and the clustered standard error of the with-pack pass rate:
""")
nb.code("""
ans = pd.DataFrame(rows(ap, "heldout_de2_app_pack") + rows(ap, "v0"))
v, g = ans["judge"].tolist(), ans["qid"].tolist()
naive = np.std(v, ddof=1) / math.sqrt(len(v))
m, se_c = M.clustered_mean_se(v, g)
print(f"pass rate {m:.3f} | naive SE (72 independent answers) {naive:.3f} | clustered SE (24 questions) {se_c:.3f}")
display(Markdown(f"**[RECOMPUTED]** The honest standard error is {se_c / naive:.2f}× the naive one: "
                 f"our 72 answers carry roughly the information of {len(v) * (naive / se_c) ** 2:.0f} independent ones."))
""")

nb.md("""
## 4. Power: how big a gain could this test even detect?

Miller's recommendation 5: know *before* running whether the eval is big enough. With the spread of
per-question differences we observed, the smallest true gain a paired test on n questions detects
80 % of the time (two-sided 5 %):
""")
nb.code("""
sd_d = float((q["with pack"] - q["without pack"]).std(ddof=1))
for n in (24, 50, 100, 200, 400):
    print(f"n = {n:>3} questions → detectable gain ≥ {M.min_detectable_difference(sd_d, n):.3f}")
need = math.ceil(((1.96 + 0.8416) * sd_d / 0.05) ** 2)
display(Markdown(f"**[RECOMPUTED]** To detect a 5-point gain (0.05) reliably we would need about "
                 f"**{need}** questions. The pack's gain ({m_p:+.3f}) is close to the limit for 24 "
                 f"questions ({M.min_detectable_difference(sd_d, 24):.3f}): it was detected, but a test "
                 "this size would have missed it a fair share of the time, and the next, smaller "
                 "improvements it will miss."))
""")

nb.md("""
## 5. The winner's curse: choosing among variants on the same test

On held-out set 3 we tried five variants (no pack; pack in the system prompt; pack in the user turn;
a reworded prompt; both changes) and kept the one the app already had. Picking the best of several
on one test set inflates the winner's score. Were the variants even distinguishable?
""")
nb.code("""
var = {k: scores(k) for k in ("v0", "user", "prompt", "both")}
for k in ("user", "prompt", "both"):
    m_k, se_k, ci_k = M.paired_difference(var[k].tolist(), var["v0"].tolist())
    print(f"{k:>6} vs app (v0): {m_k:+.3f}  95 % CI [{ci_k[0]:+.3f}, {ci_k[1]:+.3f}]")
""")
nb.md("""
Every interval contains zero, and two are exactly [0, 0]: those variants got the *same* score on
every one of the 12 questions, so the per-question differences have no spread at all. A standard
error of 0 is not certainty; it is a sign the test cannot see differences of this kind (12 mostly
all-or-nothing questions). "No effect" here means *no detectable effect at this size*, not *proven
equal*. Keeping the existing setup was
the right call (it costs nothing), but none of these numbers may be reported as "the best variant".
And held-out set 3 is now spent for choosing: the next comparison needs fresh questions. That is
the same rule as the book's leakage warning (EVA 9): once a test set has influenced a choice, it is
no longer a test set.
""")

closing(
    nb,
    {"paired difference": "per-question score B − A; shared difficulty cancels, so the interval is narrower",
     "clustered standard error": "SE that treats related observations (answers to one question) as one group",
     "power / minimum detectable difference": "the smallest true gain a test of a given size reliably detects",
     "winner's curse": "the best of several variants on one test set looks better than it is"},
    [("Why is the paired interval narrower than the unpaired one on the same data?",
      "Because most of the variation between questions is shared by both versions; the paired analysis "
      "subtracts it question by question."),
     ("The four pack variants scored 30, 30, 29 and 30 of 36. Can we say placement does not matter?",
      "Only that no difference is detectable with 12 questions: every paired interval straddles zero. "
      "A small effect could still exist.")],
    ["A paired, clustered estimate of the pack's gain in the app's setup.",
     "The number of questions needed to detect smaller gains."],
    ["That prompt placement or wording has no effect at all (only none detectable).",
     "Generalisation beyond German single-word questions."],
    """
    Use `M.min_detectable_difference` to plan held-out set 4: decide the smallest gain worth knowing
    about for the fine-tuned model (notebook 08), and write that many questions *before* training.
    """)
nb.save()
