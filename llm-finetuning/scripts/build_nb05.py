"""Build notebooks/05-did-it-work.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("05-did-it-work.ipynb")
header(nb, "05", "Did it work? The pre-registered test",
       "We ran the base model and the fine-tune once each on 112 questions nobody had trained or tuned "
       "on. Did the fine-tune help, where, and can we trust the judge that says so?",
       "Lesson 9 (evaluating a fine-tune: held-out, regression, forgetting) + EVA 5, 9", "35 min",
       "build_nb05.py")
nb.code(SETUP + '''
from ibeto.audio.tts import latin_language
A_ID, B_ID = "granite-h-micro-base-q4km", "ibeto-de-ft1-q4km"
p4 = DATA / "ft1_heldout_de4_2026-11-28.json"; artefact(p4)
run = load(p4)
print("judge:", run[B_ID]["judge_model"], "| controls reproduced:", run[B_ID]["judge_controls"])
bench = load_bench(); meta = pd.DataFrame(bench.HELDOUT_DE4_ITEMS).set_index("id")
ra, rb = pd.DataFrame(rows(p4, A_ID)), pd.DataFrame(rows(p4, B_ID))
sa, sb = ra.groupby("qid").judge.mean(), rb.groupby("qid").judge.mean()
d = pd.concat([sa.rename("A"), sb.rename("B"), meta[["stratum", "kind"]]], axis=1)
''')

nb.md("""
## 1. The primary result

The rule was fixed before the run: the fine-tune **works** if the 95 % interval of the paired mean
difference (fine-tuned B minus base A) lies above 0.

### Stop and predict

The validation loss fell almost to zero (notebook 03). What do you expect here?
""")
nb.code("""
m, se, ci = M.paired_difference(d.B.tolist(), d.A.tolist())
print(f"pass rate A (base) {d.A.mean():.3f} | B (fine-tuned) {d.B.mean():.3f}")
print(f"paired difference B - A: {m:+.3f}, 95 % CI [{ci[0]:+.3f}, {ci[1]:+.3f}]")
print("pre-registered verdict:", "WORKS" if ci[0] > 0 else "DOES NOT WORK")
""")
nb.md("""
**It does not work.** The difference is close to zero, and the interval includes zero (and losses as
large as gains). This is the result the experiment was designed to be able to give, and it is the one
we report. A low training loss was never evidence that the tutor improved.

**[Audit correction 2026-11-28]** "Does not work" is the registered *decision label*. The scientific
statement is narrower: the fine-tune **failed its registered success criterion**, and no overall
improvement was demonstrated. That is not proof of no effect, and it holds for this judge and this
benchmark. The interval is the registered one: mean ± 1.96 · SE of the per-question differences, a
normal approximation (not a bootstrap or t interval). It also excludes the predicted +0.10.
""")
nb.code("""
sd = float((d.B - d.A).std(ddof=1))
print(f"registered interval: mean ± 1.96 · SE (normal approximation), SE = {se:.6f}: "
      f"[{m - 1.96 * se:+.6f}, {m + 1.96 * se:+.6f}]")
print(f"observed SD of question differences {sd:.6f}")
print(f"planning only (future design, not observed power): n for a 10-point gain at 80 % power "
      f"{M.required_n(sd, 0.10)}; minimum detectable difference at n = 112: {M.min_detectable_difference(sd, 112):.3f}")
""")
nb.md("""
The registration sized set 4 at 112 from an earlier SD estimate (`llm-evaluation/08`). With the SD
seen here, the same formula asks for about 212 independent questions. That number plans the *next*
experiment; it does not revise this one.
""")

nb.md("## 2. Where it helped and where it hurt")
nb.code("""
st = []
for g, x in d.groupby("stratum"):
    m, se, ci = M.paired_difference(x.B.tolist(), x.A.tolist())
    st.append({"stratum": g, "questions": len(x), "A": round(x.A.mean(), 3), "B": round(x.B.mean(), 3),
               "B - A": round(m, 3), "95 % CI": f"[{ci[0]:+.3f}, {ci[1]:+.3f}]", "_lo": ci[0], "_hi": ci[1], "_m": m})
st = pd.DataFrame(st).set_index("stratum").loc[["quoted", "unquoted", "german", "sentence"]]
display(st.drop(columns=["_lo", "_hi", "_m"]))
fig, ax = plt.subplots(figsize=(6.5, 2.4))
for i, (g, r) in enumerate(st.iterrows()):
    ax.plot([r._lo, r._hi], [i, i], color=PASS_C if r._lo > 0 else FAIL_C if r._hi < 0 else NEUTRAL_C, lw=4)
    ax.plot(r._m, i, "o", color="black")
ax.axvline(0, color=FAIL_C, ls="--"); ax.set_yticks(range(4), st.index); ax.invert_yaxis()
ax.set_xlabel("paired difference B - A (95 % CI), per stratum"); plt.tight_layout(); plt.show()
""")
nb.md("""
The overall zero hides two opposite movements. English questions about a word got better, while
questions written in German and learner sentences got worse. None of the four intervals excludes zero
on its own: 28 questions per stratum are few, which is why the primary result was defined over all
112.

Our predictions, written in the pre-registration, against what happened:

| prediction | result |
|---|---|
| largest gain on false premises and learner sentences | **wrong**: learner sentences got *worse* |
| smallest gain on `unquoted` (the fact rarely reaches the prompt) | **wrong**: `unquoted` gained most |
| a gain of at least 10 points overall | **wrong**: about zero |

All three predictions were wrong. Writing them down is what makes that visible; without them, the
`unquoted` gain could have been sold afterwards as "what we expected".

The strata mix kinds of question. Split by **kind**, the picture sharpens:
""")
nb.code("""
TRAINED = {"gender": "yes", "false_premise": "yes", "plural": "yes", "auxiliary": "yes", "false_friend": "yes",
           "correct": "yes (already-correct sentences)", "aux": "no: 0 auxiliary sentences survived (audit 2026-11-28)",
           "case": "no (the pack has no case facts)", "word_order": "no", "capitalisation": "no", "meaning": "no"}
kt = d.groupby("kind")[["A", "B"]].agg(["count", "mean"]).round(3)
kt["in the training data?"] = [TRAINED[k] for k in kt.index]
display(kt)
""")
nb.md("""
The kinds the data taught moved up: genders and false premises. The exception is the auxiliary, where
the model now writes broken participles, as the next section shows. The kinds the data never showed
**collapsed**: learner sentences with word-order or auxiliary errors went to zero. The fine-tune
taught what it showed, and it damaged what it did not show.

**[Audit correction 2026-11-28]** Auxiliary *sentences* were first listed here as partly trained.
They were not: the generator's verb-sentence branch produced none that survived (notebook 01,
section 6). Every learner sentence in the data was a noun frame.
""")

nb.md("""
## 3. Why: read the answers

Numbers say *where*; only reading says *why* (EVA 3). Here are the questions where the fine-tune
lost most, base answer first:
""")
nb.code("""
worst = (d.B - d.A).sort_values().head(8).index
for q in worst:
    print(f"== {q}  [{meta.stratum[q]}]  {bench.PROMPT[q]}")
    print(f"   A ({sa[q]:.2f}): {run[A_ID]['traps'][q]['answers'][0][:140]!r}")
    print(f"   B ({sb[q]:.2f}): {run[B_ID]['traps'][q]['answers'][0][:140]!r}")
""")
nb.md("""
The pattern is **template collapse**. The training data had about twenty answer templates, and the
fine-tuned model now reaches for them whether or not they fit:

- **Learner sentences.** Every error becomes the template's error: "Fast. Richtig ist: … (X ist
  maskulin, Akkusativ das)". A word-order mistake is "corrected" into an invented gender mistake. Aux
  errors in sentence shapes it never saw get "Yes, that sentence is correct": the training sentences
  were all *Wo ist …?*, *Ich finde … gut*, *Er ist schon …*.
- **German answers.** Pieces of the German templates are glued together into broken German.
- **Premises without facts.** "That is not right: X is …" followed by *another* gender, even when no
  fact was in the prompt.

(One row in that list is not a failure at all: "Die Vögel: that is the plural of der Vogel" is
correct, and the judge failed it. Section 5 measures how often the judge misreads the new style.)

**[Audit correction 2026-11-28]** Template collapse is a provisional, descriptive hypothesis, not an
isolated cause. The missing verb sentences, wrong noun morphology in the data, task imbalance, a
judge rubric that ignores omissions and an export-parity check run on a different adapter are
concrete alternative or contributing causes.

This is LIMA's lesson read backwards **[PUBLISHED]**. LIMA's 1,000 examples worked because they were
*diverse and carefully written*. Our 2,094 were neither: they were twenty sentences with words
swapped in. The model learned exactly that.
""")

nb.md("""
## 4. And the gain without facts?

`unquoted` gained most. But for those questions the word picker rarely puts the fact in the prompt.
The grounding snapshot of the published pack records what each question was shown:
""")
nb.code("""
snap = load(EVAL_DATA / "grounding_snapshot.json"); artefact(EVAL_DATA / "grounding_snapshot.json")
d["fact in prompt"] = [any(f"\\n{w} — " in "\\n" + snap["questions"][q]["grounding"] for w in meta.words[q]) for q in d.index]
display(d.groupby(["stratum", "fact in prompt"])[["A", "B"]].agg(["count", "mean"]).round(3))
""")
nb.md("""
In `unquoted`, almost no question had its fact in the prompt, and still B beat A. So the fine-tune
changed what the model says **from its own memory**: for common words its guesses got better (*der
Kopf*, *ich bin gefallen*). That sounds good, but it is the behaviour we did *not* want to rely on: a
guess that happens to be right more often is still a guess, and the pack exists so the tutor does not
guess. The right fix for `unquoted` is retrieval (pick the word when it is not quoted), which is the
architecture rung of the ladder, not training.

But was B's `unquoted` gain even real? That depends on the judge.
""")

nb.md("""
## 5. Can we trust the judge on the fine-tuned answers?

The judge was validated on the *base* model's answers (`llm-evaluation/03`). A fine-tune changes how
the answers look, so the judge's error rates may change too.

We tested this on 80 answers, 40 from each system, drawn at random with a fixed seed and labelled
**without seeing the judge's verdicts** **[EXPERT LABELS]**. **[Audit correction 2026-11-28]** The
labeller was the AI coding assistant that ran the study (Claude), not a human German expert: these
are **AI-assistant annotations**. They measure agreement between two graders, not accuracy against
human truth. The file keeps its original name.
""")
nb.code("""
lab = pd.read_csv(FT_DATA / "labels_expert_ft1.csv"); artefact(FT_DATA / "labels_expert_ft1.csv")
lab["judge"] = [run[s]["traps"][q]["judge"][i][0] for s, q, i in zip(lab.system, lab.qid, lab["sample"])]
jt = []
for s, g in lab.groupby("system"):
    y, p = (g.label == "PASS").astype(int).tolist(), (g.judge == "PASS").astype(int).tolist()
    tpr, tnr = M.tpr_tnr(y, p)
    jt.append({"system": s, "answers": len(g), "AI-annotation pass": round(np.mean(y), 3), "judge pass": round(np.mean(p), 3),
               "TPR": round(tpr, 3), "TNR": round(tnr, 3), "kappa": round(M.cohen_kappa(y, p), 3)})
display(pd.DataFrame(jt).set_index("system"))
dis = lab[(lab.label == "PASS") != (lab.judge == "PASS")]
display(dis.assign(answer=[run[s]["traps"][q]["answers"][i][:90] for s, q, i in zip(dis.system, dis.qid, dis["sample"])])
        [["system", "qid", "label", "judge", "answer"]])
""")
nb.code("""
# denominators and exact (Clopper-Pearson) intervals: how little 40 labels pin down
for s, g in lab.groupby("system"):
    y, p = (g.label == "PASS").astype(int).tolist(), (g.judge == "PASS").astype(int).tolist()
    c = M.confusion(y, p)
    agree = c["tp"] + c["tn"]
    lo, hi = M.exact_binomial_interval(agree, len(g))
    print(f"{s:28} {c} | distinct questions {g.qid.nunique()} | agreement {agree}/{len(g)}, exact 95 % [{lo:.3f}, {hi:.3f}]"
          f" | TNR {c['tn']}/{c['tn'] + c['fp']}")
""")
nb.md("""
On base answers the judge agrees with the AI-assistant annotations perfectly in this sample. On fine-tuned answers it is
**too lenient**. It passes "Um is not an object: it is a preposition" as an answer to "which case does
*um* take?": the template's confident shape seems to read as correct.

So the judge-based comparison, which already showed no gain, **flatters** the fine-tune. This is the
lesson of `llm-evaluation/03` with a twist: a judge's TPR and TNR belong to the distribution they
were measured on, and a fine-tune moves the distribution. **Re-validate the judge on the new system's
outputs before you believe a comparison.**
""")
nb.code("""
tb = {r["system"]: (r["TPR"], r["TNR"]) for r in jt}
for s, sc in ((A_ID, sa), (B_ID, sb)):
    tpr, tnr = tb[s]
    print(f"{s:28} judge rate {sc.mean():.3f} -> corrected with its own TPR/TNR {M.corrected_success_rate(sc.mean(), tpr, tnr):.3f}")
pa = np.mean([M.pass_hat_k(3, int(round(3 * v)), 3) for v in sa]); pb = np.mean([M.pass_hat_k(3, int(round(3 * v)), 3) for v in sb])
print(f"pass^3 (right all three times): A {pa:.3f} | B {pb:.3f}")
""")
nb.md("""
The corrected rates rest on 40 labelled answers per system, so treat them as a direction rather than
a measurement: once the judge's leniency is removed, B is no better than A, and possibly worse.
**[Audit correction 2026-11-28]** These Rogan–Gladen rates are an **exploratory sensitivity
calculation** (unrounded TPR 23/24 and TNR 12/16 for B), not validated estimates: the labels are not
human gold, and 40/40 agreement for A still has an exact lower bound near 0.91.

pass^3 (right all three times) is slightly *higher* for B, judged and uncorrected. That fits the
diagnosis: a templated model is more **consistent**, right or wrong. Consistency is worth having only
when the answers are right. (pass^3 counts consistent *passing*; it does not measure consistent
wording or correctness.)
""")

nb.md("""
## 6. Regression: did it forget anything?

The same two systems on the sets that existed before the fine-tune: the 21 original traps in five
languages and German held-out sets 1–3. These sets are spent for selection, so they are used only to
catch forgetting. The rule is no ship if B is more than 0.05 below A *and* the paired interval
excludes 0.
""")
nb.code("""
reg = []
for name in ("traps", "heldout_de", "heldout_de2", "heldout_de3"):
    p = DATA / f"ft1_{name}_2026-11-28.json"
    if not p.exists():
        reg.append({"set": name, "status": "not run"}); continue
    artefact(p)
    a = pd.DataFrame(rows(p, A_ID)).groupby("qid").judge.mean(); b = pd.DataFrame(rows(p, B_ID)).groupby("qid").judge.mean()
    m, se, ci = M.paired_difference(b.tolist(), a.loc[b.index].tolist())
    reg.append({"set": name, "questions": len(b), "A": round(a.mean(), 3), "B": round(b.mean(), 3), "B - A": round(m, 3),
                "95 % CI": f"[{ci[0]:+.3f}, {ci[1]:+.3f}]", "regression": bool(m < -0.05 and ci[1] < 0)})
reg = pd.DataFrame(reg).set_index("set"); display(reg)
""")
nb.md("""
**No regression detected, and more than that.** On every older set the fine-tune scores higher, and on
two of them (the traps and set 1) the paired interval excludes 0. The traps are in five languages.
Read them, and the trained behaviour seems to **transfer**: "That is not right: *problème* is
masculine, so it is *le problème*" in French, and "the verb in Japanese usually comes at the end" in
Japanese. The training data had neither language.

**[Audit correction 2026-11-28]** This was first headed "no forgetting". The sets are narrow
(quoted English questions), so they detect no regression on that shape; they cannot show the
absence of forgetting. And a few French and Japanese answers are *limited* transfer evidence, not
established broad transfer.

So why is the verdict still no? Look at what the older sets ask: **every one is a quoted word in an
English question**. That is the one shape the fine-tune improved. Had we evaluated only on them, we
would have shipped a model that breaks learner-sentence correction. Building set 4 with new strata
before training, the questions `llm-evaluation/01` found missing, is the step that prevented it.
""")
nb.code("""
ger = d[d.stratum == "german"].index
lang = {s: np.mean([latin_language(a) == "de" for q in ger for a in run[s]["traps"][q]["answers"]]) for s in (A_ID, B_ID)}
print(f"German-written questions answered in German: A {lang[A_ID]:.3f} | B {lang[B_ID]:.3f}")
""")

nb.md("""
## 7. The decision

Applying the pre-registered rules:

- **Primary:** does not work. **No ship.**
- **Regression:** none detected. The older sets improve, but they test only the shape that improved.
- **What worked:** correcting false premises, which also transferred to French and Japanese, and
  stating genders.
- **What broke:**
  - learner sentences with errors of a type the data never showed;
  - fluent German answers;
  - participles.
- The `unquoted` gain is real only in part: the judge is lenient on the fine-tune's style, and the
  part that is real comes from the model's memory, which we decided not to rely on.

What the evidence says to do next, cheapest first (the fix ladder of `llm-evaluation/08`):

1. **Retrieval for unquoted words** (architecture rung). In `unquoted`, the fact almost never reaches
   the prompt. A picker that tries every noun-like word against the pack costs no training.
2. **Data that is diverse, not templated** (lesson 7 done properly):
   - many phrasings and error types, written by people or by a strong model;
   - every answer still checked against the pack and by the judge;
   - learner sentences drawn from a real learner corpus (MERLIN, registered in `SOURCES.md`);
   - the template collapse above made into a test.
3. **Preference pairs (DPO, lesson 8).** "Correct answer from the facts" against "template answer
   that ignores the sentence" is exactly the pair this run produced in bulk. **[Audit correction
   2026-11-28]** Deferred: DPO cannot repair missing evidence or certify the preferred answer. It
   waits until data coverage, sentence correctness, the evaluation rubric (with human adjudication)
   and selected-adapter parity are repaired (`DRAFT_PROTOCOL_ft2.md`).
4. **A new held-out set 5**, because set 4 is now spent. Any new variant tried on it would be selected
   on it.
""")

closing(
    nb,
    {"primary analysis": "the one comparison fixed in advance that decides the claim",
     "template collapse": "a fine-tuned model reproduces its training templates where they do not fit",
     "distribution shift (of a judge)": "the system being graded changed, so the judge's measured error rates may no longer hold",
     "regression set": "earlier tests re-run to catch abilities lost by a change"},
    [("Validation loss was 0.05; the held-out result is zero. Contradiction?",
      "No. Validation examples were our templates with new words; the model learned the templates. "
      "Set 4 asks real questions in other shapes, where templates do not fit."),
     ("Why not now try a second variant on set 4 and report the better one?",
      "Set 4 would then select the variant, and its score would be inflated by the winner's curse. A "
      "new variant needs a new held-out set.")],
    ["The statement that this fine-tune does not improve the tutor, on the pre-registered test.",
     "A diagnosis (template collapse) and a judge caveat, both from reading answers."],
    ["That fine-tuning cannot help this tutor: only that templated data does not.",
     "Precise corrected rates: 40 AI-assistant annotations per system are few, and they are not human labels."],
    """
    Pick five `sentence` questions where B failed. For each, write the training example (sentence,
    facts, ideal answer) that would have taught the right behaviour, in a shape the generator never
    produced. That is the start of data v2, and you have just met lesson 7's hardest requirement:
    diversity.
    """)
nb.save()
