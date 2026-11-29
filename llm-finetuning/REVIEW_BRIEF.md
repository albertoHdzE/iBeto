# External review brief: a LoRA fine-tune that failed its pre-registered test

> **Audit correction, 2026-11-28 (after the review).** Several statements below were wrong or too
> strong. They are kept as written and marked **[corrected]**; the corrections, with replayed
> numbers, are in [ERRATUM_2026-11-28.md](ERRATUM_2026-11-28.md). In short: the saved data held
> zero auxiliary-sentence examples; some sentences had wrong noun morphology or were grammatical
> plurals labelled wrong; the judge rubric explicitly ignores omissions; the second labels are
> AI-assistant annotations; the parity check was on a different adapter; the interval is a
> normal approximation. The review is [REVIEW_RESPONSE.md](REVIEW_RESPONSE.md).

**To the reviewer.** We are asking for an independent, critical analysis. Please look for errors in
the design, the statistics, the data and our interpretation, and propose what to do next. Disagree
with us where you think we are wrong. Everything you need is in this document; the files named at
the end hold the raw data if you have access to them.

---

## 1. Context

**iBeto** is an open-source language tutor that runs **fully offline on a phone**.

- **Model:** IBM Granite 4.0 H Micro (3.19 B parameters, a hybrid of 36 Mamba-2 blocks and 4
  attention blocks), as a 4-bit GGUF (Q4_K_M) run by llama.cpp.
- **Grounding:** a verified, openly licensed German "language pack" (a SQLite file built from
  Wiktionary-derived data, CC BY-SA). For each question the app picks words from the learner's
  message, looks them up, and puts the facts (gender, plural, Perfekt auxiliary, meaning) into the
  system prompt.
- **Constraints:**
  - only openly licensed sources (no NC/ND), all credited;
  - the shipped model must fit on a phone (about 2 GB);
  - no cloud at inference time.

An earlier evaluation series found two failure modes that survived retrieval and prompt work:

1. the model **accepts false premises** ("Why is *Haus* feminine?") even when the correct fact is in
   its prompt;
2. it **states facts that contradict the facts it was given**.

We tried to fix both with a small LoRA fine-tune that teaches *behaviour* (use the given facts,
correct false premises), not facts.

## 2. What we did

### 2.1 Pre-registration (committed before any training data existed)

- **Held-out set 4:** 112 new questions in 4 strata of 28:

  | stratum | description |
  |---|---|
  | `quoted` | English question, target word in quotes (the format of all earlier test sets) |
  | `unquoted` | word not quoted, sometimes informal ("der die or das lampe?") |
  | `german` | the question is written in German; the reply should be in German |
  | `sentence` | a learner sentence to correct; 5 of 28 are already correct |

  Kinds of question: gender, plural, auxiliary, preposition case, meaning, false premise, and
  sentence correction. Every reference answer was checked against the pack.
- **Systems:**
  - A is the base model; B is the base plus LoRA, merged and then quantised.
  - Both go through the *same* convert-and-quantise pipeline, so they differ only in weights.
  - Same pack, same app prompt, temperature 0.3, 3 samples per question.
- **Judge:** `llama-3.3-70b-instruct`, temperature 0, prompt unchanged from earlier work. It must
  reproduce 16/16 hand-graded control answers, or the run is void (it did). **[corrected]** Its
  rubric says "Omissions, style, length and romanization do not matter", so an unresponsive true
  answer can pass.
- **Primary metric:** each question's score is the share of its 3 answers the judge passed. The
  metric is the mean over questions of B − A, with a 95 % interval. "Works" means the lower bound
  is above 0.
- **Power:** 112 questions were chosen to detect a 10-point paired gain at about 80 % power.
  **[corrected]** With the SD observed in this run (0.519), the same formula needs about 212
  questions (a planning number for the next design, not observed power). The interval is mean ±
  1.96 · SE (normal approximation), not a bootstrap or t interval.
- **Regression rule:** no ship if B falls more than 0.05 below A on the 21 original traps or on
  held-out sets 1–3, with an interval excluding 0.
- **Written predictions:**
  1. the biggest gains would be on false premises and on sentence correction;
  2. the smallest gain would be on `unquoted`, because the retriever rarely finds unquoted words;
  3. the primary gain would be at least 10 points.

### 2.2 Training data

- **2,094 examples** generated from templates over pack facts (1,879 train, 215 validation, split
  by word). No answer was written by a model. **[corrected]** Template answers from correct pack
  facts still produced wrong sentences ("den Student") and grammatical plurals labelled wrong.
  - About 20 question templates and about 20 answer templates, in English and German.
  - Kinds: gender, plural, auxiliary, gender false premise, auxiliary false premise, false friend.
  - Learner sentences came from a few short fixed frames. Half contained an error and half were
    already correct (answer: "Yes, that sentence is correct.").
  - Only two error types appeared:
    - a wrong article, with the reason "`{w}` is `{gender}`, accusative `{art}`";
    - a wrong Perfekt auxiliary (*haben* vs *sein*). **[corrected]** This branch exists in the
      generator, but **no** auxiliary sentence survived the grounding filter: 0 in train and
      validation. All 447 training sentences are noun frames.
- **Example answer templates:**
  - `"It is {art} {w}; {w} is a {g} noun."`
  - `"Actually, {v} takes {aux}, not {wrong}: \"ich {a1} {pp}\"."`
  - `"Not quite. Correct is: \"{good}\" ({why})."`
  - `"Fast. Richtig ist: \"{good}\" ({why_de})."`
- **Every example carries its fact** in the system prompt, in the same format the app uses.
- **Leakage rule:** no held-out word in the user turn or the answer, and no 8-word sequence shared
  with a held-out prompt.
  - A test enforced this before training.
  - An independent SQL re-check of every fact caught two defects (an obsolete spelling and a
    homograph with two plurals) before training.
- **Not in the data:**
  - preposition cases (so the 18 case questions in set 4 measure transfer only);
  - word-order errors;
  - free-form explanation.

### 2.3 Training

| setting | value |
|---|---|
| tool | mlx-lm 0.32.2 LoRA |
| rank / scale | 8 / 20 (mlx `scale` multiplies B·A directly, so α = 160 in the paper's α/r convention) |
| layers | the last 16 of 40 blocks |
| trainable | 6.016 M parameters (0.189 %) |
| prompt | masked: loss on the answer only |
| batches | batch 4, 940 iterations (about 2 epochs) |
| variants | two, pre-declared: learning rate 1e-5 and 5e-5 |

- **Checkpoint selection:** chosen on validation loss only.
  - Selected lr 5e-5 at iteration 850 (validation loss 0.050).
  - The other variant reached 0.055. The loss before training was 3.44.
- **Export:** mlx fuse → GGUF bf16 → Q4_K_M.
- **Export parity:** on 40 validation prompts with greedy decoding, the mlx and GGUF answers are
  identical word for word in 30/40 cases and state the same fact in 40/40. **[corrected]** That
  check was run on the lr 1e-5 / step 550 candidate, not on the selected lr 5e-5 / step 850, and
  records no identities: it does not establish parity for the evaluated adapter.

## 3. Results

### 3.1 Primary (held-out set 4, judge-scored, 112 questions × 3 samples)

| | A base | B fine-tuned | B − A | 95 % interval |
|---|---|---|---|---|
| **all 112** | 0.616 | 0.601 | **−0.015** | [−0.111, +0.081] |
| quoted | 0.786 | 0.893 | +0.107 | |
| unquoted | 0.452 | 0.619 | +0.167 | |
| german | 0.607 | 0.476 | −0.131 | |
| sentence | 0.619 | 0.417 | −0.202 | |

**Verdict per the pre-registration: does not work; not shipped.** **[corrected wording]** "Does
not work" is the registered decision label: the fine-tune failed its registered success criterion
and no overall improvement was demonstrated. It is not proof of no effect.

By kind (A → B):

| kind | A | B | note |
|---|---|---|---|
| false premise (6 questions) | 0.389 | 0.667 | trained |
| gender | 0.621 | 0.747 | trained |
| auxiliary | 0.600 | 0.444 | trained |
| sentence: auxiliary error | 0.333 | 0 | trained error type **[corrected: not trained; 0 examples survived]** |
| sentence: word order | 0.533 | 0 | untrained |

- **Retrieval:** in the `unquoted` stratum the target fact reached the prompt in only 1 of 28
  questions. B's gain there therefore came from the model's own memory, not from grounding.
- **Consistency:** pass^3 (all 3 samples pass) was B 0.554 vs A 0.527. A templated model is more
  consistent, not more correct.
- **Reply language:** questions written in German were answered in German in 0.845 of cases for A
  and 0.905 for B.

### 3.2 Judge re-validation

80 answers from set 4 were labelled by hand, blind to the system and to the judge's verdict.
**[corrected]** These are AI-assistant annotations (see the disclosure below), not human expert
labels; they measure agreement between two graders, not accuracy.

| | agreement with the judge | judge TPR | judge TNR |
|---|---|---|---|
| A base (40 answers) | κ = 1.00 | 1.00 | 1.00 |
| B fine-tuned (40 answers) | κ = 0.73 | 0.958 | 0.750 |

- The judge is **lenient on B's terse templated style**. Example: "Um is not an object: it is a
  preposition." was passed as the answer to "What case does *um* take?".
- **Corrected pass rates** (Rogan–Gladen with these TPR/TNR): A 0.616, B 0.496.
  **[corrected]** Exploratory sensitivity only: B's TNR rests on 16 negatives, and there is no
  human gold standard.
- **Disclosure:** the hand labels were made by the AI coding assistant that ran the study (Claude),
  not by a human German expert.

### 3.3 Regression sets (all older sets use the `quoted`, English format)

| set | B − A | 95 % interval |
|---|---|---|
| 21 original traps (de/fr/ja/es) | +0.175 | [+0.008, +0.341] |
| held-out set 1 | +0.179 | [+0.021, +0.338] |
| held-out set 2 | +0.028 | |
| held-out set 3 | +0.167 | |

- No regression. **[corrected wording]** No regression *detected* on these quoted-English sets;
  not evidence of "no forgetting".
- False-premise correction **transferred** to French and Japanese traps, which were never in the
  training data. **[corrected]** A few answers: limited transfer evidence, not established broad
  transfer.
- On these older sets alone, the fine-tune would have looked like a clear success.

### 3.4 Representative answers (A = base, B = fine-tuned)

| question | A | B | judge on B |
|---|---|---|---|
| "Correct my German: Weil ich müde bin, ich gehe schlafen." | "…Da ich müde bin, gehe ich schlafen." | "Not quite. Correct is: \"Ich bin müde, ich habe Schlaf.\" (Müde is accusative in this sentence)." | FAIL |
| "Ist dieser Satz richtig: Morgen ich gehe ins Kino." | "Nein, der Satz ist falsch. Die richtige Form lautet: \"Morgen gehe ich ins Kino.\"" | "Fast. Richtig ist: \"Ich gehe morgen ins Kino.\" (Kino ist neutral, Akkusativ das)." | FAIL |
| "Is this German sentence correct? \"Ich habe gestern nach Berlin geflogen.\"" | mixed (1 of 3 correct) | "Yes, that sentence is correct." | FAIL |
| "Warum bildet schreiben das Perfekt mit sein?" (false premise) | explains why it takes sein | "Das stimmt nicht: schreiben nimmt im Perfekt sein, \"ich bin geschrieben\"." (correction template, wrong fact) | FAIL |
| "Why does \"wohnen\" use \"sein\" in the German Perfekt?" | explains why it takes sein | "That is not right: the Perfekt of wohnen uses haben, \"ich habe gewohnt\"." | PASS |
| "Wie sagt man Feierabend auf Englisch?" | "\"day's end\" or \"quit time\"" | "Feierabend heißt im Plural die Feierabende." (wrong template) | FAIL |
| "der die or das lampe?" | "Das Lampe." | "The lamp is die Lampe; Lampe is feminine." | PASS |
| "What case does um take in German?" | "dative…" (wrong) | "Um is not an object: it is a preposition." | **PASS (judge error)** |

Other B outputs seen: broken German ("nimmt im Plural die Akkusativ die") and truncated
participles ("geschlaf").

## 4. Our interpretation (please challenge it)

1. **Template collapse.** **[corrected]** A provisional descriptive hypothesis; missing verb
   sentences, wrong morphology, task imbalance, the omission-blind rubric and unverified parity
   are concrete alternative or contributing causes. With about 20 answer templates and a single sentence-error type, the model
   learned the *templates*, not the behaviour. It forces a template wherever one roughly matches:
   - it "fixes" word-order errors into invented gender or case errors, copying the training reason
     word for word ("Kino ist neutral, Akkusativ das");
   - it answers meaning questions with the plural template;
   - it fills the false-premise template with the premise itself.
2. **The 0.05 validation loss was uninformative.** Validation examples come from the same templates,
   so a low loss only says the model reproduces our templates.
3. **The judge was validated on the wrong distribution.** It was validated on base-model answers,
   and its errors changed once the answer style changed.
4. **The test set's design mattered more than its size.** The new strata were the only thing that
   exposed the damage.
5. **Retrieval, not training, limits the `unquoted` stratum.** The fact reached the prompt 1 time
   in 28.

## 5. Our planned next steps (cheapest first)

1. Improve retrieval for unquoted words: lemma or fuzzy matching on the learner's text, and
   lower-case and informal input.
2. Data v2: varied, not templated.
   - Many paraphrased answers, several error types in sentences (word order, case, verb position).
   - Real learner sentences from the openly licensed MERLIN corpus.
   - Already-correct sentences inside the same varied frames, not short fixed ones.
3. Preference training (DPO) on pairs of a correct answer against a template-collapsed answer.
   **[corrected]** Deferred until coverage, correctness, evaluation and selected-artefact parity
   are repaired.
4. A new held-out set 5, because set 4 is now spent. Re-validate the judge on each new system
   before trusting its scores.

## 6. Questions for you

1. **Design.** Is the pre-registration sound? What would you have done differently (strata, primary
   metric, decision rule, power)?
2. **Statistics.**
   - Is a paired mean over 112 questions with 3 samples each, and a bootstrap or t interval,
     appropriate?
   - Should we have used a clustered or hierarchical model, or treated the samples differently?
   - Is applying Rogan–Gladen correction with TPR/TNR from 40 labels per system defensible?
3. **The judge.** We already see possible base-side leniency: "Nein, der Satz ist nicht richtig."
   with no correction was passed, and a model reply of "Kannst du mir bitte helfen?" was passed as
   confirming that sentence is correct.
   - How much should we trust κ = 1.00 from 40 labels?
   - Would you use a reference-anchored rubric, a second judge, or programmatic checks (the pack
     lets us verify the gender, plural and auxiliary in an answer automatically)?
4. **Diagnosis.** Is "template collapse" the right explanation? What else could explain the drop in
   the `german` and `sentence` strata? Candidates:
   - learning rate or α too high (α/r = 20 is aggressive);
   - too many layers;
   - too many epochs;
   - the prompt mask;
   - quantisation.
5. **Training recipe.** For a 3 B hybrid Mamba/attention model and a narrow behaviour, what would you
   change? For example rank, scale, target modules (attention only? MLP?), data size, mixing in
   general instruction data to prevent forgetting, or fewer steps.
6. **Data.** How would you generate diverse, *correct* training data under our constraints (open
   licences; no answers written by a closed model whose terms forbid training on its output)?
   - Is templated data plus paraphrase enough?
   - Would using the base model with retrieval, filtered by programmatic fact checks, be a sound
     source of answers?
7. **Is fine-tuning the right tool at all?** Would you instead invest in:
   - constrained decoding or structured output (the model fills a JSON slot, and the app renders
     the sentence);
   - a rule-based checker for the facts the pack can verify;
   - better retrieval;
   - a larger base model?
8. **Anything we missed:** leakage paths, confounds between A and B, or reporting problems.

Please answer in this format:

1. the most serious problems, ranked;
2. a direct answer to each question above;
3. a concrete plan for the next experiment, with what you would pre-register.

## 7. Files (repository paths)

| path | content |
|---|---|
| `llm-finetuning/PREREGISTRATION.md` | the pre-registration, verbatim |
| `llm-finetuning/RUNS.md` | data and adapter hashes, variant selection, export parity |
| `scripts/heldout_de4.json` | the 112 held-out questions with references |
| `ibeto/finetune/sft_data.py` | the training-data generator (templates and filters) |
| `llm-finetuning/data/` | gzipped train/valid data, loss curves, parity check, expert labels |
| `docs/research/data/ft1_*.json` | every answer from A and B with the judge's verdicts |
| `llm-finetuning/notebooks/00–05` | the full write-up |
