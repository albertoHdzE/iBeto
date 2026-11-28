# Pre-registration: the iBeto behaviour fine-tune

Written 2026-11-28, **before** any training example was generated and before any model was trained or
run on the evaluation set below. Its commit date is the evidence. Changing anything here after the
first training run means writing a new held-out set.

## Why fine-tune at all

`llm-evaluation/08` found two failure modes that survive retrieval (the pack) and prompt refinement:

1. the model **accepts a false premise** ("why is *Haus* feminine?") even though the correct fact is in
   its prompt;
2. the model **states a fact that contradicts the fact it was given** (gender, auxiliary, case).

Both are generalisation failures: the facts and instructions are present, and the model still fails.
By the fix ladder (EVA 12) that is the condition for LoRA/QLoRA. LIMA (arXiv 2305.11206) tells us what
to train: **behaviour** (use the given facts; correct false premises), not facts. Facts stay in the pack.

## The evaluation set: held-out set 4

`scripts/heldout_de4.json`, registered in `scripts/bench_correctness.py` as `--set heldout_de4`.

- **112 questions**, in 4 strata of 28. `llm-evaluation/08`'s power table asks for about 107 to detect
  a 10-point paired gain at 80 % power.
- The four strata:

  | stratum | what it adds (`llm-evaluation/01` found these missing) |
  |---|---|
  | `quoted` | English question with the word in quotes: the form of sets 1–3, for continuity |
  | `unquoted` | the word is not quoted, and some questions are informal ("der die or das lampe?") |
  | `german` | the question is written in German, so the app must reply in German |
  | `sentence` | a learner sentence to correct; 5 of the 28 are already correct, to catch invented errors |

- Every gender, plural and auxiliary answer was checked against the published pack (`pack-de-v1`).
  Two verbs were replaced because the pack lists both auxiliaries for them: *aufstehen* became
  *einsteigen*, and *passieren* became *wandern*.
- No word in strata `quoted`, `unquoted` or `german` appears in sets 1–3. Four sentences reuse a
  preposition from those sets (*mit, für, bei, aus*), but inside a sentence, which is a different task.

## Systems compared

| | A: base | B: fine-tuned |
|---|---|---|
| model | Granite 4.0 H Micro, GGUF Q4_K_M | the same model plus the LoRA adapter, merged, then quantised to the same Q4_K_M |

Everything else is identical for A and B:

- the pack (`pack-de-v1`);
- the app prompt (`--system app`), with the facts placed in the system prompt;
- temperature 0.3 and thinking off;
- 3 answers per question.

The only difference is the weights.

**Judge:** `llama-3.3-70b-instruct` at temperature 0, with an unchanged judge prompt. It must reproduce
16/16 controls, or the run is void.

## Analysis plan, fixed now

- **Primary:** the mean over questions of the per-question difference B − A, where each question's
  score is the share of its 3 answers that the judge passed. The 95 % interval comes from
  `ibeto.eval.metrics.paired_difference`.
  - The fine-tune **works** if the lower bound of that interval is above 0.
- **Secondary** (always reported, never used to rescue the primary result):
  - B − A for each stratum, with intervals;
  - pass^3;
  - the judge-corrected pass rate (using the TPR/TNR from `llm-evaluation/03`);
  - whether the reply language matches the question language (`ibeto.audio.tts.latin_language`);
  - for the 5 correct sentences, how many answers invent an error (descriptive only).
- **Regression** (catching forgetting): A and B are also run on the 21 original traps and on held-out
  sets 1–3. Those sets are spent, so they are used for regression only.
  - **No ship** if B's mean is lower than A's by more than 0.05 on any of them and the paired interval
    excludes 0.
- **Ship:** only if the primary result works, no regression is found, and the gate of
  `llm-evaluation/07` passes.

## Leakage and spending rules

1. No training example may contain any word from sets 1–4 (their `words` fields and quoted words), or
   any prompt that shares an 8-word sequence with a held-out prompt. A test enforces this before
   training.
   *Amended 2026-11-28, still before any training run, to make the scope exact.* The check covers
   the user message and the target answer. The retrieved facts in the system prompt are exempt,
   because they are what the app shows the model at test time too. Prompts of set 4 also quote words
   that are not their target (for example "sein" in `q_wohnen_sein`), so set 4 contributes its
   declared `words`, not its quoted words. The training data teaches **no preposition cases**: the
   pack's key facts do not state them. Set 4's 18 case questions therefore measure transfer only.
2. Variants (rank, learning rate, number of epochs, data mix) are chosen on a **validation split of the
   training data**, never on set 4.
3. Set 4 is run **once**, for A and B together, after the final variant is frozen. The base model is
   not run on set 4 before then, so that its results cannot shape the training data.

## Predictions, written before the run

These are hypotheses, recorded so that the result can contradict them:

- The **largest gain** will be on false premises and on the `sentence` stratum (behaviour).
- The **smallest gain** will be on `unquoted`: the word picker finds the target word only about 1 time
  in 12 (`llm-evaluation/05`). If the fact never reaches the prompt, behaviour training cannot help.
  That stratum mostly measures retrieval.
- A gain of at least 10 points on the primary metric. A smaller true gain may go undetected at n = 112.
