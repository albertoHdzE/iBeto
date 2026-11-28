"""Build notebooks/08-improve-cheapest-first.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("08-improve-cheapest-first.ipynb")
header(nb, "08", "Improve: the cheapest fix first",
       "We tried four fixes. Which ones worked, by how much, and what does the evidence say the "
       "next fix must be?",
       "Lesson 12 (EVA 12) + the whole series", "25 min", "build_nb08.py")
nb.code(SETUP)

nb.md("""
## 1. The ladder

The book's table of fixes (EVA 12, Table 12-1) **[PUBLISHED]**, read from the top down, stopping at
the first row that works; each row costs more effort and data than the one above:

| strategy | effort | data needed | best for |
|---|---|---|---|
| prompt refinement | low | a few failing examples | specification failures, format, missing constraints |
| architecture (split the task, retrieval, tools) | medium | understanding of the failure patterns | multi-step errors, missing information |
| automated prompt optimisation | medium | 50+ labelled examples + an eval function | when manual prompt work stops improving |
| LoRA / QLoRA fine-tuning | high | 50–200+ labelled examples | narrow tasks where prompting cannot fix generalisation |
| full fine-tuning / preference tuning (DPO) | high | 500+ examples or preference pairs | style, tone or format across many tasks |
| distillation + cascade | high | a large labelled set + a strong oracle | lower cost on high-volume, well-understood tasks |

And the rule that makes it science rather than tinkering: **every fix is a hypothesis**; the
failure rate on held-out questions must drop, or it was not the fix.
""")

nb.md("""
## 2. What each iBeto fix did, measured the same way

Every comparison below is **paired** (same questions, before and after), per-question score = share
of 3 answers the judge passed, 95 % interval as in notebook 06.
""")
nb.code("""
tp = DATA / "granite_temperature_2026-11-28.json"; gp = DATA / "de_pack_grounding_2026-11-28.json"
ap = DATA / "de_pack_app_prompt_2026-11-28.json"
for f in (tp, gp, ap): artefact(f)
def sc(path, key):
    return pd.DataFrame(rows(path, key)).groupby("qid")["judge"].mean()
def gain(before, after):
    j = pd.concat([before.rename("b"), after.rename("a")], axis=1).dropna()
    m, se, ci = M.paired_difference(j.a.tolist(), j.b.tolist())
    return len(j), m, ci
FIXES = [  # (rung, fix, before, after)
    ("prompt-level", "temperature 0.7 → 0.3 (21 original traps)", sc(tp, "0.7"), sc(tp, "0.3")),
    ("architecture", "language pack, bench prompt (held-out 2)", sc(gp, "heldout_de2_nopack"), sc(gp, "heldout_de2_pack")),
    ("architecture", "language pack, app prompt (held-out 2 + 3)",
     pd.concat([sc(ap, "heldout_de2_app_nopack"), sc(ap, "nopack")]), pd.concat([sc(ap, "heldout_de2_app_pack"), sc(ap, "v0")])),
    ("prompt refinement", "facts in the user turn (held-out 3)", sc(ap, "v0"), sc(ap, "user")),
    ("prompt refinement", "clarified language rule (held-out 3)", sc(ap, "v0"), sc(ap, "prompt")),
]
ladder = pd.DataFrame([{"rung": r, "fix": f, "questions": n, "gain": round(m, 3),
                        "95 % CI": f"[{ci[0]:+.3f}, {ci[1]:+.3f}]", "excludes 0": ci[0] > 0 or ci[1] < 0}
                       for r, f, b, a in FIXES for n, m, ci in [gain(b, a)]])
display(ladder)
""")
nb.code("""
fig, ax = plt.subplots(figsize=(7, 2.8))
for i, (r, f, b, a) in enumerate(FIXES):
    n, m, ci = gain(b, a)
    col = PASS_C if ci[0] > 0 else NEUTRAL_C
    ax.plot(ci, [i, i], color=col, lw=4); ax.plot(m, i, "o", color="black")
ax.axvline(0, color=FAIL_C, ls="--"); ax.set_yticks(range(len(FIXES)), [f for _, f, _, _ in FIXES], fontsize=8)
ax.invert_yaxis(); ax.set_xlabel("paired gain in pass rate (95 % CI)"); plt.tight_layout(); plt.show()
""")
nb.md("""
Read it from the top. The cheap prompt-level change (temperature) moved the score, but its interval
on 21 questions does not exclude zero. The architecture change (retrieval of verified facts) is the
only clearly positive rung. The two prompt refinements tried *after* it found nothing detectable,
which is what the book predicts when the remaining failures are not specification failures.
""")

nb.md("""
## 3. What is left, and which gulf it lives in

The failures that remain *with* the pack, from the expert-labelled answers of notebook 01 (selection
rule: every labelled answer that occurred in a with-pack run):
""")
nb.code("""
lab = pd.read_csv(EVAL_DATA / "labels_expert.csv").fillna({"note": ""})
AXIAL = [("accepts a false premise", ["false premise"]),
         ("false friend accepted", ["false friend", "accepts the false friend", "can mean English"]),
         ("wrong gender", ["wrong gender"]), ("wrong auxiliary", ["wrong auxiliary"]), ("wrong case", ["wrong case"]),
         ("hedge invents exceptions", ["hedge"]), ("adds a wrong sense", ["adds a wrong sense", "wrong glosses"]),
         ("invented explanation", ["invented explanation", "nonsense explanation"]),
         ("answers another question", ["reverse question"])]   # the same table as notebook 01
def mode(note, label):
    return None if label == "PASS" else next(m for m, ks in AXIAL if any(k in note for k in ks))
lab["mode"] = [mode(n, l) for n, l in zip(lab.note, lab.label)]
lab["with pack"] = lab.occurrences.str.contains(r"_pack:|:v0:|:user:|:prompt:|:both:|tuned4")
left = Counter(m for m, w in zip(lab["mode"], lab["with pack"]) if w and isinstance(m, str))
display(pd.DataFrame(left.most_common(), columns=["failure mode (with pack)", "answers"]))
""")
nb.md("""
Each remaining mode, with the evidence from this series about where it lives:

| failure mode | fact in the prompt? (nb 05) | did prompt fixes help? (nb 06) | gulf | next rung |
|---|---|---|---|---|
| accepts a false premise ("*Haus* is feminine because…") | yes | no | generalisation | fine-tuning on premise-correction examples |
| wrong gender / auxiliary / case with the fact shown | yes | no | generalisation | fine-tuning: "state the fact as given" |
| hedges, invented exceptions | partly (no "always" in the data) | not tried | specification *of the pack* | data: say "always dative" in the pack |
| ambiguous fact (*fahren*: haben or sein) | ambiguous | — | specification *of the pack* | data: usage conditions |

Two rows are cheap again: they are fixes to the **pack's content**, the architecture rung, not to
the model. The other two are generalisation failures that survived retrieval and prompt refinement.
That, and only that, is the book's condition for the LoRA rung: *narrow tasks where prompting cannot
fix generalisation*, with 50–200+ labelled examples.
""")

nb.md("""
## 4. The next rung, planned as an experiment before it is run

Fine-tuning is the most expensive rung, so it is planned with this series' tools *before* any
training (the fine-tuning series, `llm-finetuning/`, follows the same method):

1. **Data**: examples generated from the pack's own facts (a fact → a question → the correct
   answer), with false-premise variants; every example checked by the validated judge (notebook
   03) and the pack, so no training example teaches a wrong fact.
2. **A fresh held-out set** (set 4), written before training, sized with notebook 06's power
   calculation, with the dimensions notebook 01 found missing: unquoted words, German-written
   questions, learner sentences to correct.
3. **The gate** of notebook 07, including the multi-turn row that is still empty.
4. **A paired comparison** base model vs fine-tuned model on set 4, clustered by question, with the
   judge's corrected rate and pass^3, not pass@1.
""")
nb.code("""
sd = float((FIXES[2][3] - FIXES[2][2]).dropna().std(ddof=1))
plan = pd.DataFrame([{"smallest gain worth detecting": g,
                      "questions needed (80 % power, paired)": math.ceil(((1.96 + 0.8416) * sd / g) ** 2)}
                     for g in (0.20, 0.15, 0.10)])
display(plan)
""")

closing(
    nb,
    {"fix ladder": "the book's ordered list of fixes, cheapest first; stop at the first that works",
     "every fix is a hypothesis": "a change counts as a fix only if the held-out failure rate drops",
     "generalisation failure": "instructions and facts are clear and present; the model still fails",
     "pre-registered held-out set": "questions written before the change they will evaluate"},
    [("The reworded prompt changed nothing. Was it wasted work?",
      "No: it was the cheapest test of the specification hypothesis. Its null result is what licenses "
      "the expensive rung: the remaining failures are generalisation failures."),
     ("Two remaining failure modes are fixed by data, not by the model. Which, and why?",
      "Hedges and ambiguous facts: the pack does not say 'always dative' or when fahren takes sein; "
      "improving the pack's content (architecture rung) is cheaper than fine-tuning.")],
    ["Retrieval of verified facts as the one clearly effective fix so far.",
     "Fine-tuning as the justified next rung for two named failure modes, with its evaluation planned."],
    ["That fine-tuning will work: it is a hypothesis until held-out set 4 says so.",
     "Anything about other languages, conversations or real learner traffic."],
    """
    Write held-out set 4 now, before reading the fine-tuning series: use the plan table above to pick
    its size, cover the missing dimensions of notebook 01, and register it in
    `scripts/bench_correctness.py` with a commit whose date is earlier than any training run.
    """)
nb.save()
