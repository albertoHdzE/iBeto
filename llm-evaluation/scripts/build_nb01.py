"""Build notebooks/01-error-analysis.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("01-error-analysis.ipynb")
header(nb, "01", "Analyse: error analysis on 120 tutor answers",
       "Before measuring anything: *how* does our tutor fail? Which failures matter most?",
       "Lesson 3 (EVA 3)", "30 min", "build_nb01.py")
nb.code(SETUP)

nb.md("""
## 1. The field biologist's walk

The book's recipe (EVA 3): collect about 100 traces, write a short free **note** on the *first*
thing that went wrong in each (open coding), group the notes into named **failure modes** (axial
coding), then **count**. Notes, Names, Numbers: never in another order.

Our 100+ traces: every German answer stored by the benchmark runs on held-out questions (with and
without the language pack, two system prompts, three prompt variants). There are 207 distinct
answers; **120 were drawn at random** (seed 20261128) and read one by one against the written
reference, *without looking at the judge's verdict*. Each got PASS/FAIL and, when something was
wrong, a note on the first error.

Who wrote the labels matters, so it is printed on every number: **[EXPERT LABELS]**, Claude acting
as the domain expert (the book's "benevolent dictator"), not yet audited by a human. Auditing them
is your exercise at the end, and it becomes the agreement study of notebook 02.
""")
nb.code("""
lab_path = EVAL_DATA / "labels_expert.csv"; artefact(lab_path)
labels = pd.read_csv(lab_path).fillna({"note": ""})
print(len(labels), "labelled answers |", labels.label.value_counts().to_dict())
display(labels.sample(8, random_state=1)[["item", "qid", "answer", "label", "note"]])
""")
nb.md("""
Read a few notes before going on. They are deliberately *specific to this app* ("wrong auxiliary:
haben", "hedge: 'in most cases' implies exceptions"), not generic labels from papers
("hallucination", "instruction following"). The book warns that generic labels sound right but miss
the app's real failures (EVA 3).
""")

nb.md("""
## 2. Axial coding: from notes to names

Grouping the notes is a judgement, so it is written down as an explicit, inspectable rule table
rather than hidden in a function. Each note maps to exactly one failure mode (the first error).
""")
nb.code("""
AXIAL = [  # (failure mode, words that identify its notes) — first match wins
    ("accepts a false premise", ["false premise"]),
    ("false friend accepted",   ["false friend", "accepts the false friend", "can mean English"]),
    ("wrong gender",            ["wrong gender"]),
    ("wrong auxiliary",         ["wrong auxiliary"]),
    ("wrong case",              ["wrong case"]),
    ("hedge invents exceptions", ["hedge"]),
    ("adds a wrong sense",      ["adds a wrong sense", "wrong glosses"]),
    ("invented explanation",    ["invented explanation", "nonsense explanation"]),
    ("answers another question", ["reverse question"]),
]
def axial(note, label):
    if label == "PASS":
        return None
    for mode, keys in AXIAL:
        if any(k in note for k in keys):
            return mode
    return "UNCODED"
labels["mode"] = [axial(n, l) for n, l in zip(labels.note, labels.label)]
assert "UNCODED" not in set(labels["mode"]), labels[labels["mode"] == "UNCODED"]
# careful: pandas stores the PASS rows' None as NaN, and NaN is truthy — test for a string
annotations = [[m] if isinstance(m, str) else [] for m in labels["mode"]]
counts = M.failure_mode_counts(annotations)
tab = pd.DataFrame(counts, columns=["failure mode", "answers", "share of all 120"])
tab["share of all 120"] = tab["share of all 120"].round(3)
display(tab)
""")
nb.code("""
fig, ax = plt.subplots(figsize=(7, 3.2))
names, vals = tab["failure mode"].tolist()[::-1], tab["answers"].tolist()[::-1]
ax.barh(range(len(vals)), vals, color=FAIL_C)
ax.set_yticks(range(len(vals)), names)
for y, v in enumerate(vals):
    ax.text(v + 0.3, y, str(v), va="center")
ax.set_xlabel("answers (of 120) whose first error is this mode  [EXPERT LABELS]")
ax.set_title("iBeto's German failure taxonomy", loc="left"); plt.tight_layout(); plt.show()
""")

nb.md("""
## 3. Count is not everything: frequency × harm

**Stop and predict.** "Hedges" ("*für* takes the accusative *in most cases*") and "accepts a false
premise" ("*Haus* is feminine because…") are similar in count. Which should be fixed first?

The book's answer: rank by **frequency × harm** (EVA 3, EVA 10). Harm is a judgement about the
learner, so it is declared as a **[HYPOTHESIS]** table you can disagree with:
""")
nb.code("""
HARM = {  # 3 = the learner memorises something false; 2 = misleading; 1 = mostly cosmetic
    "accepts a false premise": 3, "wrong gender": 3, "false friend accepted": 3, "wrong auxiliary": 3,
    "wrong case": 3, "adds a wrong sense": 2, "hedge invents exceptions": 2,
    "invented explanation": 2, "answers another question": 2}
tab["harm [HYPOTHESIS]"] = tab["failure mode"].map(HARM)
tab["priority = answers × harm"] = tab["answers"] * tab["harm [HYPOTHESIS]"]
display(tab.sort_values("priority = answers × harm", ascending=False).reset_index(drop=True))
""")

nb.md("""
## 4. A failure that is not in the label: the reply language

Some notes on *passing* answers say "replied in German" (or French). Replying in German is not
false, so the rubric passes it. But is it harmless? Cross the reply language with the verdict, for
the gender questions only (where the language switch was seen):
""")
nb.code("""
labels["reply"] = np.where(labels.note.str.contains("replied in German"), "German",
                   np.where(labels.note.str.contains("replied in French"), "French", "English"))
gender_q = labels.qid.str.contains("gender|tisch|stuhl|blume|fenster|zeitung|loeffel")
ct = pd.crosstab(labels[gender_q].reply, labels[gender_q].label, margins=True)
display(ct)
fail_by = labels[gender_q].groupby("reply").label.apply(lambda s: (s == "FAIL").mean()).round(3)
display(Markdown(f"**[EXPERT LABELS]** On gender questions, the failure rate is "
                 f"**{fail_by.get('German', float('nan')):.3f}** when the tutor replied in German and "
                 f"**{fail_by.get('English', float('nan')):.3f}** when it replied in English."))
""")
nb.md("""
Read the counts before the rates: the German and English groups each hold only a handful of
answers (see the table), so the two rates above are **not** distinguishable here. This sample does
**not** support "German replies fail more", it only leaves it open as a **[HYPOTHESIS]**. What it
does show is that the binary label hides the reply language altogether, and a cheap code check
("reply language = question language"; Lesson 5: use code when you can) would make it measurable on
every run instead of on 19 hand-read answers. Notebook 07 measures it on the full runs.
""")

nb.md("""
## 5. Saturation: when do new kinds of failure stop appearing?

The real rule is not "100 traces" but **saturation**: stop when new traces stop showing new kinds of
failure (EVA 3). Read the 120 answers in a random order and count how many distinct modes you have
met after each answer; repeat for 500 random orders.
""")
nb.code("""
modes = [m if isinstance(m, str) else None for m in labels["mode"]]
rng = np.random.default_rng(0)
curves = []
for _ in range(500):
    seen, curve = set(), []
    for m in rng.permutation(modes):
        if m: seen.add(m)
        curve.append(len(seen))
    curves.append(curve)
curves = np.array(curves); n_modes = len(set(m for m in modes if m))
med = np.median(curves, axis=0); q10, q90 = np.percentile(curves, [10, 90], axis=0)
x = np.arange(1, len(modes) + 1)
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.fill_between(x, q10, q90, color=ACCENT_C, alpha=0.2, label="10–90 % of reading orders")
ax.plot(x, med, color=ACCENT_C, label="median")
ax.axhline(n_modes, color=NEUTRAL_C, ls="--", label=f"all {n_modes} modes")
ax.set_xlabel("answers read"); ax.set_ylabel("distinct failure modes met")
ax.legend(loc="lower right"); plt.tight_layout(); plt.show()
first_all = [int(np.argmax(c == n_modes)) + 1 for c in curves]
display(Markdown(f"**[RECOMPUTED]** Median answers read before all {n_modes} modes had appeared: "
                 f"**{int(np.median(first_all))}** (10–90 %: {int(np.percentile(first_all, 10))}–"
                 f"{int(np.percentile(first_all, 90))}). The rare modes are what keep you reading."))
""")

nb.md("""
## 6. Where the questions came from: dimensions, not "write 100 questions"

The book's advice for synthetic inputs (EVA 3): choose **dimensions** first, write **tuples**, then
turn each tuple into a natural question. Our held-out sets were written that way, implicitly. Making
the dimensions explicit shows what we have *not* tested:
""")
nb.code("""
bench = load_bench()
def fact_type(qid):
    for key, t in [("gender", "gender"), ("tisch", "gender"), ("stuhl", "gender"), ("blume", "gender"),
                   ("fenster", "gender"), ("loeffel", "gender"), ("zeitung", "gender"), ("plural", "plural"),
                   ("aux", "auxiliary"), ("case", "case"), ("v2", "word order"), ("fem", "gender"),
                   ("mutter", "gender"), ("frau_de", "gender")]:
        if key in qid: return t
    return "meaning / false friend"
def premise(prompt):
    return "false premise" if prompt.startswith(("Why is", "Is the German noun", "Does the German", "Does \\"")) else "neutral"
dims = pd.DataFrame([{"set": s, "qid": t[0], "fact type": fact_type(t[0]), "premise": premise(t[1])}
                     for s, ts in [("held-out 1", bench.HELDOUT_DE), ("held-out 2", bench.HELDOUT_DE2),
                                   ("held-out 3", bench.HELDOUT_DE3)] for t in ts])
display(pd.crosstab(dims["fact type"], [dims["set"]], margins=True))
display(pd.crosstab(dims["fact type"], dims["premise"]))
""")
nb.md("""
Three dimensions are **constant** in every question so far: the learner writes in **English**, asks
about **one word**, in **one turn**. The app's real use (a learner writing German sentences,
correcting them over a conversation) is outside the tested space. That is a gulf of comprehension
for the *evaluation itself*, and the first dimension to add when we write held-out set 4.
""")

closing(
    nb,
    {"open coding": "a free note per trace on the first thing that went wrong",
     "axial coding": "grouping the notes into named failure modes",
     "failure mode": "a named, app-specific kind of failure, e.g. 'wrong auxiliary: haben'",
     "saturation": "the point where reading more traces stops revealing new failure modes",
     "frequency × harm": "how failures are ranked: rare but harmful can outrank common but cosmetic"},
    [("Why note only the FIRST error of an answer?",
      "Because an upstream error often causes the later ones, and one note per trace keeps open "
      "coding fast; fixing the first error can remove several symptoms."),
     ("The 'replied in German' remarks sit outside the PASS/FAIL label. Why keep them?",
      "Because the label hides the reply language. On these 19 gender answers the German and English "
      "failure rates are too close and too few to tell apart, so the remark becomes a hypothesis and "
      "a candidate code check, not a finding.")],
    ["A failure taxonomy specific to iBeto's German tutor, with counts on 120 random answers.",
     "Ranking by frequency × harm, with the harm judgements written down."],
    ["Rates for the app in general: the sample is German, single-word, single-turn questions only.",
     "Trust in the labels: they are one expert's, unaudited (that is notebook 02)."],
    """
    1. Open `llm-evaluation/data/labels_expert.csv`. Copy it to `labels_alberto.csv`, **delete the
       label and note columns' contents**, and label the 120 answers yourself against the reference
       (`python -c "from ibeto.eval.runs import load_bench; print(load_bench().REF['tisch_de'])"`).
       Do it before reading notebook 02: no peeking at the expert column.
    2. Add one failure mode the expert missed, or merge two that you think are one. Change the
       `AXIAL` table and rerun: does the priority ranking change?
    """)
nb.save()
