"""Build notebooks/03-training-curves.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("03-training-curves.ipynb")
header(nb, "03", "Training, and reading its curves",
       "Two learning rates, 940 steps each. Which checkpoint do we keep, why that one, and what does a "
       "very low loss tell us about the tutor?",
       "Lesson 4 (BLD 5–7: loss, validation, early stopping, overfitting)", "20 min", "build_nb03.py")
nb.code(SETUP + '''
cur = pd.read_csv(FT_DATA / "training_curves.csv"); artefact(FT_DATA / "training_curves.csv")
''')

nb.md("""
## 1. What the loss is

For every answer token, the model gives a probability to the token that is actually there. The loss
is the average of −log(probability), so exp(−loss) is the probability of a typical answer token
(printed below: from a few percent before training to almost certainty at the best checkpoint).

The **validation** loss is the same number on the 215 examples whose *words* were never trained on
(the split is by word, notebook 01). It is the only curve that can show overfitting.
""")
nb.code("""
for v, g in cur.groupby("variant"):
    va = g[g.split == "valid"]
    print(f"lr {v}: validation loss {va.loss.iloc[0]:.3f} at step 1 -> min {va.loss.min():.3f} at step "
          f"{int(va.loc[va.loss.idxmin(), 'iter'])}, last {va.loss.iloc[-1]:.3f}")
print(f"typical answer-token probability: before {math.exp(-3.440):.3f}, at the best checkpoint {math.exp(-0.050):.3f}")
""")
nb.code("""
fig, axes = plt.subplots(1, 2, figsize=(9, 3), sharey=True)
for ax, (v, g) in zip(axes, cur.groupby("variant")):
    tr, va = g[g.split == "train"], g[g.split == "valid"]
    ax.plot(tr.iter, tr.loss, color=NEUTRAL_C, lw=1, label="train (20-step average)")
    ax.plot(va.iter, va.loss, "o-", color=ACCENT_C, ms=3, label="validation")
    best = va.loc[va.loss.idxmin()]; ax.plot(best.iter, best.loss, "*", color=PASS_C, ms=14, label="lowest validation")
    ax.set_yscale("log"); ax.set_title(f"learning rate {v}"); ax.set_xlabel("step (batch of 4)")
axes[0].set_ylabel("loss (log scale)"); axes[0].legend(fontsize=8); plt.tight_layout(); plt.show()
""")

nb.md("""
## 2. Reading the curves

**The first 50 steps do almost everything.** The loss falls from 3.4 to about 0.2. The answers are a
handful of templates, so their *shape* is learned at once. What is left to learn is the content: which
article, which participle, copied from the facts block.

**Then the two curves part.** Training loss keeps falling, while validation loss flattens and turns
up near the end. This is the start of overfitting, the picture BLD 5–7 draw both curves to catch: the
model begins to fit the training words themselves.

**Early stopping** is the rule we fixed in the pre-registration: keep the checkpoint with the lowest
validation loss, across both variants. Here it is:
""")
nb.code("""
va = cur[cur.split == "valid"]
best = va.loc[va.loss.idxmin()]
print(f"selected: lr {best.variant}, step {int(best.iter)}, validation loss {best.loss:.3f}")
mins = va.groupby("variant").loss.min()
print(f"difference between the two variants' minima: {mins.max() - mins.min():.3f}")
display(va.pivot(index="iter", columns="variant", values="loss").loc[[1, 50, 300, 550, 600, 850, 940]])
""")
nb.md("""
### Stop and predict

The two variants' best validation losses differ by the small amount printed below. Is the choice between them
important?

<details><summary>Our reading</summary>

Probably not. With 215 validation examples, a difference this small is within noise. The rule chose
for us, so we did not have to argue. What matters more is **what we did not do**: we did not try both
on held-out set 4 and keep the better one. That would have spent set 4 on a selection, and the
winner's curse (`llm-evaluation/06`) would have inflated the reported gain.

</details>
""")

nb.md("""
## 3. What a loss of 0.05 does *not* tell us

The validation answers are *our templates*. A low loss says the model reproduces our templates for new
words, given the facts. It does **not** say:

- that it answers **other phrasings** well (set 4 uses different wording);
- that it still does **what it did before**: other languages, explanations, conversation (the
  regression sets);
- that it handles questions whose fact is **not** in the prompt (the `unquoted` stratum).

Loss is a training instrument. The tutor's quality is measured in notebook 05.
""")

closing(
    nb,
    {"training / validation loss": "average −log p(correct token) on trained / held-aside examples",
     "overfitting": "training loss keeps falling while validation loss rises",
     "early stopping": "keep the checkpoint where validation loss was lowest",
     "checkpoint": "the adapter weights saved every 50 steps"},
    [("Validation loss at step 1 equals the base model's loss. Why?",
      "LoRA's B matrix starts at zero, so at step 1 the model is the base (notebook 02)."),
     ("Why split train and validation by word rather than by example?",
      "If 'Haus' appeared in both, the validation answer could be recalled rather than read from the facts.")],
    ["The choice of checkpoint, made by a pre-declared rule on validation data only."],
    ["Anything about the tutor's accuracy on real questions (notebook 05)."],
    """
    In `configs/`, write a third variant (e.g. rank 16 or `num_layers: 40`). Before training it, write
    down what you expect its validation curve to look like, then train it and compare. You may *not*
    run it on set 4: that set is spent once notebook 05 is run.
    """)
nb.save()
