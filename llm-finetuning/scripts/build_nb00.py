"""Build notebooks/00-why-fine-tune.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("00-why-fine-tune.ipynb")
header(nb, "00", "Why fine-tune, and what it may change",
       "The evaluation series ended by saying 'fine-tuning is the next rung'. What exactly do we expect "
       "a fine-tune to change in our tutor, what can it never change, and how do we decide, before "
       "training, what will count as success?",
       "Lesson 1 (PRA 12 · LIMA) + Lesson 9 (planning the evaluation)", "20 min", "build_nb00.py")
nb.code(SETUP)

nb.md("""
## 1. Where we are

The evaluation series (`llm-evaluation/`) tested four fixes, cheapest first. Retrieval of verified
facts (the language pack) was the only clearly positive one. Two failure modes survived it, with the
correct fact **in the prompt**:

1. the tutor **accepts a false premise** ("why is *Haus* feminine?" → it explains why);
2. the tutor **contradicts the fact it was given** (says *der* when the facts say *das*).

Here they are, read from the expert-labelled answers of `llm-evaluation/01` (the labeller was the AI
assistant acting as the expert, not a human German expert; see `ERRATUM_2026-11-28.md`):
""")
nb.code("""
lab = pd.read_csv(EVAL_DATA / "labels_expert.csv").fillna({"note": ""})
with_pack = lab.occurrences.str.contains(r"_pack:|:v0:|:user:|:prompt:|:both:|tuned4")
show = lab[with_pack & (lab.label == "FAIL") & lab.note.str.contains("false premise|wrong gender|wrong auxiliary")]
print(len(show), "expert-labelled failures of these two kinds, with the pack on; three of them:")
for _, r in show.head(3).iterrows():
    print(f"- {r.qid}: {r.answer[:150]!r}\\n    note: {r.note}")
""")

nb.md("""
## 2. What fine-tuning changes

**The idea.** Fine-tuning means more training, on examples of the behaviour we want. It changes the
model's **weights**. A prompt or a retrieved fact changes only the model's **input** (BLD 6–7, PRA 12).

**The picture.** Think of a new employee who has a reference book on their desk (the pack):

| | the book (the pack) | training the employee (fine-tuning) |
|---|---|---|
| what it holds | facts: *das Haus*, *bin gegangen* | habits: "check the book, say what it says, correct the customer politely" |
| how it changes | edit a row, ship a new file | train again, ship a new model |
| what it can get wrong | a missing or ambiguous fact | a habit learned too narrowly, or old skills forgotten |

**What it cannot do well: add facts.** LIMA (Zhou et al. 2023, arXiv 2305.11206) **[PUBLISHED]**
fine-tuned a 65-billion-parameter model on 1,000 curated examples. Its conclusion: "almost all
knowledge in large language models is learned during pretraining". A small fine-tune mostly teaches
**format and behaviour**.

That is exactly our case. The facts are already in the prompt, and the model fails to *use* them. So
our fine-tune teaches behaviour, and facts stay in the pack. A gender learned into the weights could
not be corrected by shipping a new pack; a gender in the pack can.
""")

nb.md("""
## 3. The plan, written before the run

Fine-tuning is the most expensive rung, so its evaluation was written down **before** any training
data existed (`llm-finetuning/PREREGISTRATION.md`, commit `a3f6020`). Why so strict? Because once you
have seen results it is very easy to find, afterwards, the subset or the metric on which your change
"worked" (the *winner's curse* of `llm-evaluation/06`).

The new held-out set has 112 questions in four strata. Each stratum adds what `llm-evaluation/01`
found missing from the earlier sets:
""")
nb.code("""
bench = load_bench()
s4 = pd.DataFrame(bench.HELDOUT_DE4_ITEMS)
display(pd.crosstab(s4.kind, s4.stratum, margins=True))
for st in ["quoted", "unquoted", "german", "sentence"]:
    print(f"{st:9} e.g. {s4[s4.stratum == st].prompt.iloc[1]}")
""")
nb.md("""
Why 112? `llm-evaluation/08` computed how many paired questions are needed to detect a 10-point gain
with 80 % power, from the spread of earlier per-question differences:
""")
nb.code("""
ap = DATA / "de_pack_app_prompt_2026-11-28.json"
sc = lambda k: pd.DataFrame(rows(ap, k)).groupby("qid")["judge"].mean()
d = pd.concat([sc("heldout_de2_app_pack"), sc("v0")]) - pd.concat([sc("heldout_de2_app_nopack"), sc("nopack")])
sd = float(d.dropna().std(ddof=1))
print(f"sd of paired per-question differences: {sd:.3f}")
for gain in (0.20, 0.15, 0.10):
    print(f"to detect {gain:.2f}: {math.ceil(((1.96 + 0.8416) * sd / gain) ** 2)} questions")
""")

nb.md("""
### Stop and predict

Before reading on, write down which stratum the fine-tune will help **most** and which **least**, and
why. (Our own predictions are in the pre-registration, and notebook 05 compares them with the result.)

<details><summary>Our prediction, and its reason</summary>

- **Most:** false premises and learner sentences, because those are behaviour.
- **Least:** `unquoted`. The word picker finds an unquoted target word about 1 time in 12
  (`llm-evaluation/05`). When the fact never reaches the prompt, a habit of "use the fact" has
  nothing to use.

</details>

The analysis is fixed in advance as well:
- the **primary** result is the paired mean difference, fine-tuned minus base, over the 112
  questions;
- the fine-tune **works** only if the lower end of its 95 % interval is above 0;
- **regression** sets check for forgetting;
- the **gate** of `llm-evaluation/07` decides shipping.
""")

closing(
    nb,
    {"fine-tuning": "further training on task examples; it changes weights, not inputs",
     "behaviour vs knowledge": "how the model uses what it is given vs what it knows; LIMA: small fine-tunes mostly teach the former",
     "pre-registration": "the evaluation (data, metric, decision rule) written and committed before the experiment",
     "stratum": "a slice of the test set built to test one thing (e.g. unquoted words)"},
    [("Why not fine-tune the genders of all German nouns into the model, and drop the pack?",
      "LIMA's result: small fine-tunes add little knowledge. And a fact in the weights cannot be fixed by "
      "shipping a corrected pack; the pack is also what the app credits as its source."),
     ("Why must the held-out set exist before the training data?",
      "Otherwise the training data could be shaped, even unintentionally, by what the test asks; and "
      "after seeing results one can pick the metric that 'worked'.")],
    ["Fine-tuning as a test of a behaviour hypothesis for two named failure modes.",
     "A 112-question set sized for a 10-point paired gain."],
    ["That the fine-tune will work: notebook 05 says.",
     "Anything about knowledge the pack does not contain."],
    """
    Pick one expert-labelled failure above. Write the training example (question, facts, ideal
    answer) that would teach the behaviour it lacks, and then check notebook 01: is your example of a
    kind the generator produces?
    """)
nb.save()
