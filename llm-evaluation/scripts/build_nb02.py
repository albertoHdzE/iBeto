"""Build notebooks/02-agreement-kappa.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("02-agreement-kappa.ipynb")
header(nb, "02", "Agree: are our labels reliable?",
       "Two graders say PASS together 92 % of the time. Is that good agreement?",
       "Lesson 4 (EVA 4)", "25 min", "build_nb02.py")
nb.code(SETUP)

nb.md("""
## 1. The ruler must not be soft

Every later number (pass rates, the judge's accuracy, "the pack helps") is measured *against
labels*. If two careful graders would label the same answer differently, the ruler is soft, and
everything measured with it inherits that softness (EVA 4). So before trusting a label, measure
agreement.

iBeto has three pairs of graders to compare:

| pair | on what | status |
|---|---|---|
| judge A (llama-3.3-70b) vs judge B (gemma-4-12b) | 504 answers of 8 phone models | both passed the 16/16 control gate |
| judge A vs the expert labels | the 120 answers of notebook 01 | the judge's real test (continued in 03) |
| **you** vs the expert labels | the same 120 | your exercise from notebook 01 |
""")

nb.md("""
## 2. Two judges: the raw agreement looks excellent
""")
nb.code("""
pa, pb = DATA / "phone_models_2026-11-27.json", EVAL_DATA / "phone_models_judge_gemma.json"
artefact(pa); artefact(pb)
A, B = [], []
for model in load(pa):
    if "traps" not in load(pa)[model]:
        continue
    for x, y in zip(rows(pa, model), rows(pb, model), strict=True):
        assert x["answer"] == y["answer"]          # same answers, two graders
        if x["judge"] is not None and y["judge"] is not None:
            A.append(x["judge"]); B.append(y["judge"])
po = M.percent_agreement(A, B)
print(f"answers graded by both: {len(A)} | percent agreement Po = {po:.3f}")
print(f"judge A says PASS on {np.mean(A):.3f} of them, judge B on {np.mean(B):.3f}")
""")

nb.md("""
**Stop and predict.** Both judges say PASS on most answers. If each one simply said PASS at random
with its own pass rate, how often would they agree *by luck*?
""")
nb.code("""
pA, pB = np.mean(A), np.mean(B)
pe = pA * pB + (1 - pA) * (1 - pB)          # both PASS by luck + both FAIL by luck
kappa = (po - pe) / (1 - pe)
print(f"chance agreement Pe = {pA:.3f}×{pB:.3f} + {1-pA:.3f}×{1-pB:.3f} = {pe:.3f}")
print(f"kappa = (Po − Pe) / (1 − Pe) = ({po:.3f} − {pe:.3f}) / (1 − {pe:.3f}) = {kappa:.3f}")
assert abs(kappa - M.cohen_kappa(A, B)) < 1e-12   # the library agrees with the hand computation
""")
nb.md("""
Read kappa as: *of the agreement that chance left for us to earn, how much did we earn?* The book's
scale (EVA 4, after Landis & Koch 1977) **[PUBLISHED]**:

| kappa | name | good enough for… |
|---|---|---|
| below 0 | poor | something is broken (or labels swapped) |
| 0.41–0.60 | moderate | about 0.5: splitting and merging failure categories |
| 0.61–0.80 | substantial | ≥ 0.6: validating an LLM judge |
| 0.81–1.00 | almost perfect | ≥ 0.7: labels for training or regulatory reports |
""")

nb.md("""
## 3. Why the same percent agreement can mean very little

The book's Figure 2, redrawn with our own point: hold percent agreement fixed and let the share of
PASS grow. Chance agreement rises towards it, and kappa falls.
""")
nb.code("""
share = np.linspace(0.5, 0.97, 200)
pe_curve = share**2 + (1 - share)**2           # two graders with the same pass share
fig, ax = plt.subplots(figsize=(7, 3.4))
ax.plot(share, pe_curve, color=NEUTRAL_C, label="chance agreement Pe")
ax.axhline(po, color=ACCENT_C, ls="--", label=f"our percent agreement {po:.3f}")
k_curve = (po - pe_curve) / (1 - pe_curve)
ax.plot(share, k_curve, color=FAIL_C, label="kappa at that pass share")
ax.axhspan(0.6, 1.0, color=PASS_C, alpha=0.08)
ax.scatter([(pA + pB) / 2], [kappa], color=FAIL_C, zorder=5, s=40)
ax.annotate(f"two judges: κ = {kappa:.2f}", ((pA + pB) / 2, kappa), xytext=(10, -18),
            textcoords="offset points")
ax.set_xlabel("share of answers labelled PASS"); ax.set_ylim(-0.1, 1.02)
ax.legend(loc="lower left", fontsize=8); plt.tight_layout(); plt.show()
""")

nb.md("""
## 4. Read the disagreements: argue about the rubric, not the label

The book's rule: when graders disagree, ask *what change to the rubric would have made us agree on
this case?* (EVA 4). Here are the first disagreements in question order (selection rule: sorted by
question id, first 6):
""")
nb.code("""
dis = []
bench = load_bench()
for model in load(pa):
    if "traps" not in load(pa)[model]:
        continue
    for x, y in zip(rows(pa, model), rows(pb, model), strict=True):
        if None not in (x["judge"], y["judge"]) and x["judge"] != y["judge"]:
            dis.append({"qid": x["qid"], "model": model.split("/")[-1], "answer": x["answer"][:150],
                        "llama": "PASS" if x["judge"] else "FAIL", "gemma": "PASS" if y["judge"] else "FAIL"})
dis = pd.DataFrame(dis).sort_values(["qid", "model"])
print(len(dis), "disagreements; which judge is stricter:", Counter(zip(dis.llama, dis.gemma)).most_common())
display(dis.head(6))
print("REF camera_it:", bench.REF["camera_it"])
""")
nb.md("""
Count first, then read. In most disagreements gemma is the stricter judge (the tally above), and
reading them shows two different causes:

1. **The reference is too narrow.** "*camera* means room … the English camera is *fotocamera*" is a
   correct answer (*fotocamera* is good Italian), but the written reference names only *macchina
   fotografica*; a judge that follows the reference too literally fails it. That is Lesson 2's trap,
   "similar to the reference is not correct", on our own data. Fix: the reference lists accepted
   alternatives, or says "for example".
2. **A wrong secondary sense.** "*camera* translates to room or *house*": the main meaning is right,
   the extra one is wrong. The rubric says "FAIL if it states anything false"; one judge applies that
   strictly, the other forgives it. Fix: the rubric says explicitly that a wrong extra sense fails.

Neither fix is in a judge: both are in the rubric and the references.
""")

nb.md("""
## 5. The trap: two LLMs agreeing is not two experts agreeing

High agreement between two LLM judges can measure the LLMs' *shared habits* rather than a clear
rubric: the book calls the human version **synthetic-annotator collusion** (two people both using
the same LLM to help them, EVA 4). Our two judges are different families (Meta and Google) and
both reproduced 16/16 hand-graded controls, which helps, but agreement with each other is
*reliability*, not *validity*. Validity needs a human reference. The next cell is the first one.
""")
nb.code("""
lab = pd.read_csv(EVAL_DATA / "labels_expert.csv").fillna({"note": ""})
def judge_verdict(occurrences):
    vs = []
    for occ in occurrences.split(";"):
        stem, run, i = occ.split(":")
        f = DATA / f"{stem}_2026-11-28.json"
        qid = None
        traps = load(f)[run]["traps"]
        for q, t in traps.items():
            if int(i) < len(t["answers"]) and t["answers"][int(i)].strip() == answer_text:
                vs.append(t["judge"][int(i)][0])
    return vs
verdicts = []
for _, r in lab.iterrows():
    answer_text = r.answer
    vs = judge_verdict(r.occurrences)
    verdicts.append(Counter(vs).most_common(1)[0][0])
lab["judge"] = verdicts
expert = (lab.label == "PASS").astype(int).tolist(); judge = (lab.judge == "PASS").astype(int).tolist()
print(f"expert vs judge on {len(lab)} answers: Po = {M.percent_agreement(expert, judge):.3f}, "
      f"kappa = {M.cohen_kappa(expert, judge):.3f}")
display(pd.crosstab(lab.label.rename("expert"), lab.judge.rename("judge (llama-3.3-70b)"), margins=True))
lab[["item", "judge"]].to_csv(EVAL_DATA / "labels_expert_judge.csv", index=False)  # used by notebook 03
""")
nb.code("""
k_ej = M.cohen_kappa(expert, judge)
band = ("almost perfect" if k_ej > 0.8 else "substantial" if k_ej > 0.6 else
        "moderate" if k_ej > 0.4 else "fair or worse")
display(Markdown(f"**[EXPERT LABELS]** The judge agrees with the expert at κ = **{k_ej:.3f}** "
                 f"(*{band}*). The book's bar to *validate* a judge is 0.6. Remember the ceiling: a "
                 "judge cannot be expected to match humans better than humans match each other "
                 "(EVA 4), and we do not yet know the human–human kappa. That is your exercise."))
""")

nb.md("""
## 6. When kappa is undefined, and the anchor set

Two cases from the book worth checking on our own data:

* **κ undefined.** If both graders used one label for everything, Pe = 1 and κ = 0/0. The library
  returns `nan`, which is a signal to collect harder cases, not a score. The strongest model's
  answers come close (next cell): on an almost-all-PASS set, kappa says little.
* **Drift and anchors.** After hundreds of labels graders become stricter or softer; relabel 10–15
  early items now and then (EVA 4). Our benchmark already does this for the *judges*: the 16
  hand-graded controls are re-graded before every grading run, and a judge that misses any of them
  is refused (`scripts/bench_correctness.py`, exit code 3).
""")
nb.code("""
print("kappa when both say PASS on everything:", M.cohen_kappa([1, 1, 1, 1], [1, 1, 1, 1]))
g12a = [r["judge"] for r in rows(pa, "gemma-4-12b-it-mlx")]; g12b = [r["judge"] for r in rows(pb, "gemma-4-12b-it-mlx")]
print(f"strongest model (gemma-4-12b): judge A passes {np.mean(g12a):.3f}, judge B {np.mean(g12b):.3f}, "
      f"Po = {M.percent_agreement(g12a, g12b):.3f}, kappa = {M.cohen_kappa(g12a, g12b):.3f}")
ctrl = load_bench().JUDGE_CONTROLS
print(len(ctrl), "anchor (control) answers:", Counter(v for _, _, v in ctrl))
""")

closing(
    nb,
    {"percent agreement (Po)": "share of items with the same label from both graders",
     "chance agreement (Pe)": "agreement two graders would reach by guessing with their own pass rates",
     "Cohen's kappa": "(Po − Pe)/(1 − Pe): agreement left after removing chance",
     "reliability / validity": "same reading twice / measures what we care about",
     "anchor set": "items relabelled from time to time to detect drift (our 16 judge controls)"},
    [("The two judges agree on most answers. Why is kappa much lower than that?",
      "Because most answers pass, chance alone would make two graders agree on a large share: kappa "
      "only credits the agreement above that."),
     ("Two LLM judges agree at a high kappa. Does that validate them?",
      "No: it shows they are consistent with each other (reliability). Validity needs a human "
      "reference; two LLMs can share the same blind spots.")],
    ["The two judges' and the judge–expert agreement, chance-corrected, on real iBeto answers.",
     "Specific rubric changes suggested by reading the disagreements."],
    ["A human–human kappa: we do not have one yet (your exercise).",
     "That the expert labels are right: one expert, unaudited."],
    """
    If you labelled the 120 answers (notebook 01, *Your turn*), save them as
    `llm-evaluation/data/labels_alberto.csv` with columns `item,label` and run:

    ```python
    me = pd.read_csv(EVAL_DATA / "labels_alberto.csv").merge(lab[["item", "label"]], on="item",
                                                              suffixes=("_alberto", "_expert"))
    print(M.cohen_kappa(list(me.label_alberto == "PASS"), list(me.label_expert == "PASS")))
    ```

    Then pick the three disagreements you find most interesting and write the rubric sentence that
    would have made you agree. That sentence goes into the judge prompt (`JUDGE_SYSTEM`).
    """)
nb.save()
