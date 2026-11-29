# Independent review and next experiment

The decision to keep this adapter out of the app is correct. The experiment failed its
pre-registered success criterion; it did not establish that fine-tuning cannot help. More
importantly, the saved artifacts reveal defects that change the diagnosis. Fix the data and
measurement pipeline before another training run or DPO experiment.

This review was prepared on 2026-11-28 from `REVIEW_BRIEF.md`, the pre-registration, run log,
generator, benchmark, saved training data, evaluation answers, and annotation CSV. It is an
AI-assisted methodological and artifact review, not independent human German adjudication.
Implementation is delegated separately in [CLAUDE_HANDOFF.md](CLAUDE_HANDOFF.md).

## 1. Most serious problems, ranked

### 1. The training data did not contain the sentence behavior claimed

The compressed files contain **zero verb-sentence examples in both train and validation**.
All 447 training sentence examples are noun frames: 260 use `Ich finde … gut` and 187 use
`Wo ist …?`. There are 241 incorrect and 206 already-correct training sentences. Validation
contains 25 incorrect and 27 correct sentences, again without verb-sentence examples.

`verb_examples()` attempts to construct auxiliary-error examples, but `_example()` discards
an example unless `grounding()` includes the target lemma's entry. These sentence frames
contain inflected forms, while `pick_words()` does not generally retrieve them. An intended
data category disappeared without stopping generation.

Consequently, the brief's “sentence: auxiliary error — trained error type” claim is false for
the saved data. Auxiliary *questions* were trained; auxiliary *sentence correction* was not.
This is a concrete selection defect, in addition to narrow templates. Count coverage after
grounding, leakage filtering, deduplication, and splitting, rather than inferring it from
branches present in the generator.

### 2. Correct dictionary facts produced incorrect sentence targets

The saved training answers include `Ich finde den Student gut` and `Ich finde den Geldautomat
gut`. The accusative forms in these constructions are `den Studenten` and `den Geldautomaten`.
The generator changes the article but always copies the noun's lemma. Gender and plural
validation cannot certify the grammatical correctness of the resulting sentence.

The statement that deriving answers from pack facts prevents wrong answers is therefore
too strong. The generator needs reliable case inflection or must restrict itself to sentence
frames whose morphology it can verify. A German reviewer must also check complete sentences,
including explanations, meaning, and verb valency.

### 3. The judge is explicitly instructed to accept omissions

`scripts/bench_correctness.py` already supplies references. The missing feature is not simply
a reference-anchored judge: its current rubric says **“Omissions, style, length and romanization
do not matter.”** A true but unresponsive answer such as “um is a preposition” can therefore
pass according to the written rubric, despite failing the tutoring task.

Separate task completion, factual correctness, correction validity, and reply language.
Require the requested case or fact, an actual correction when requested, preservation of the
learner's meaning, and no false explanation. A correct replacement sentence with a false
explanation should fail. A bare “incorrect” should fail a request to correct a sentence.
Create a new rubric version; do not silently change the historical measurement.

### 4. The purported expert validation is another AI's judgment

The second annotations came from the assistant running the study. Blinding helps, but does
not make these human or independent expert labels. The saved CSV gives:

| System | TP | FN | TN | FP | Distinct questions among 40 answers |
|---|---:|---:|---:|---:|---:|
| A | 23 | 0 | 17 | 0 | 35 |
| B | 23 | 1 | 12 | 4 | 35 |

These counts reproduce the reported agreement statistics. They establish disagreement between
graders, not either grader's accuracy against human truth. Rename the provenance in prose while
preserving the original CSV and its hash. The corrected B rate near 0.496 is an exploratory
sensitivity calculation, not a validated estimate of true tutoring success.

### 5. Export parity was checked on a different adapter

`RUNS.md` and the parity filename identify **lr 1e-5, step 550**. The evaluated adapter was
**lr 5e-5, step 850**. The 30/40 exact and 40/40 informal semantic agreement result does not
establish parity for the evaluated adapter. Quantization and export remain possible contributors.
The end-to-end Q4 result remains valid for its tested configuration; the causal attribution to
training alone does not follow.

Near-equal GGUF file sizes also do not prove tensor, tokenizer, template, or behavior parity.
Record identities and compare the selected adapter through each export stage.

### 6. Several conclusions are stronger than the design supports

- The primary calculation reproduces: A = 0.616071, B = 0.601190, B − A = −0.014881,
  SE = 0.049012, interval [−0.110945, +0.081183]. `paired_difference` uses **1.96 × SE**, not
  a bootstrap or Student-t interval.
- “Failed the success criterion; no demonstrated overall improvement” is the scientific
  conclusion. The registered label “does not work” is a decision label, not proof of no effect.
  Under the specified analysis, the interval also excludes the predicted +0.10 gain. Both
  statements remain conditional on the judge and benchmark population.
- “No regression detected on these older sets” is supported. “No forgetting” is not.
- A higher pass^3 alone does not establish consistency of wording or correctness, and a few
  French/Japanese successes do not establish broad cross-language transfer.
- Missing target-entry retrieval strongly suggests an ungrounded answer, but does not prove
  that every useful cue was absent from grammar notes, other entries, or the user prompt.
- The strata confound language, task, wording, and lexical difficulty. Their differences cannot
  by themselves identify a German-specific training failure.

## 2. Direct answers to the eight questions

### 1. Design

Pre-registration, a paired comparison, frozen selection, and newly varied evaluation strata
were good choices. The main weaknesses are the outcome definition, unverified training coverage,
insufficient preservation gates, and a benchmark population that is not explicitly tied to
deployment use.

Keep a balanced stress benchmark, but call its equally weighted average a benchmark score.
Estimate a deployment-weighted score only when usage weights are justified and fixed in advance.
Cross language and task in the next design: English and German questions about the same kinds
of facts, and correction requests in both languages. Cover quotation style, false premises,
already-correct sentences, and retrieval availability within that design. Do not create many
tiny cells and then claim power for each.

Use separate development and sealed confirmation sets. Set 4 is available for diagnosis and
development now; it is no longer suitable for confirming a new improvement selected using its
answers. Group paraphrases, shared source sentences, and lemma families when splitting.

Replace the old negative-significance regression rule with explicit preservation requirements.
An imprecise regression estimate should leave shipping unresolved, rather than count as evidence
of safety. Pre-register absolute quality and device resource limits as well as relative gains.

### 2. Statistics

**The question-level paired mean is appropriate.** Averaging the three generations first already
accounts for the question as the sampling unit; treating 336 generations per system as independent
questions would be wrong. Replicate index is not a meaningful stochastic pairing unless the
sampling design makes it one. Pair A and B by question ID.

For a future balanced design, bootstrap paired question records within fixed strata and combine
them using fixed weights. If related questions share a source sentence, lemma, or template family,
resample the relevant larger independent groups and preserve their A/B records. A hierarchical
model is useful as a secondary analysis when there are enough groups, but is not automatically
better than a transparent paired analysis. Hand-authored benchmark intervals describe a
hypothetical population of comparable questions, not a probability sample of all app use.
These recommendations are consistent with the question-level analysis framework in
[Miller's evaluation statistics paper](https://arxiv.org/html/2411.00640v1).

The observed question-difference SD is **0.518696**. Plugging it into the existing two-sided
normal-approximation formula gives about **212 independent questions** for a 10-point gain at
80% power, or a minimum detectable difference of about **13.7 points at n = 112**. This is a
planning sensitivity calculation, not retrospective “observed power,” and is not a reason to
rewrite the original registration. A fixed-stratum design can have different variance; estimate
the future design's variance on development data and simulate its actual decision rules.

**Rogan–Gladen is not defensible here as a definitive correction.** It requires relevant and
reliable estimates of sensitivity and specificity, stable enough across the target population.
Here there are 16 negative B labels, only 12 of which the judge rejects, and no human gold standard.
Per-system calibration is sensible, but task/style mixtures can change the error rates further.

If reporting a future correction, propagate uncertainty in both the calibration and evaluation
samples, preserve question clusters and any overlap, and report uncorrected results alongside it.
Do not bootstrap the existing perfect A agreement and conclude there is zero calibration
uncertainty: resampling an all-agreement sample cannot reveal unseen errors. A binomial/Beta
model or suitable confidence bounds makes that uncertainty visible. Boundary clipping is not
evidence that a corrected rate is exactly zero or one.

### 3. Judge

Trust κ = 1.00 only as a description of these 40 labels. Even 40/40 agreements from independent
Bernoulli observations have a two-sided exact 95% lower agreement bound of about 91.2%; this is
not a confidence bound on κ or true accuracy, and repeated questions weaken the independence
assumption. TPR and TNR have smaller denominators still.

Use qualified German human adjudication for the next confirmatory outcome. The automated judge
can screen development data and expose disagreement, but a second LLM is a diagnostic tool, not
an automatic substitute for human truth. Blind system identity, presentation order, and other
graders' verdicts. Develop the rubric on separate controls; test it on untouched calibration data.

Add paired controls for complete/omitted answers, false explanations attached to correct edits,
negation, ambiguous facts, correct sentences, malformed German, and terse/verbose equivalents.
Programmatic checks should validate typed fields and contradictions where possible. Substring
presence of `haben`, `sein`, or an article cannot certify a free-form answer: the same token can
appear in a quotation, a rejected premise, or a contradictory claim. Use an “unresolved” path for
unsupported parsing instead of awarding a pass.

### 4. Diagnosis

“Template overgeneralization” is a well-supported descriptive hypothesis. It is not yet an
isolated causal explanation. The missing verb sentences, wrong morphology, task imbalance,
rubric omissions, and unmatched parity test provide concrete alternative or contributing causes.

The training data contain 818 German and 1,061 English examples overall. However, auxiliary
false-premise examples are 17 German versus 124 English. Overall language proportions therefore
hide important task imbalances. Inspect coverage by task × language × error status after all
filters, not only the aggregate language ratio.

Scale, learning rate, adapted layers, and training duration may amplify specialization. The
number α/r = 20 alone cannot diagnose excessive updates; measure adapter update norms and
behavior across checkpoints. Prompt masking is normally appropriate for instruction SFT, but
inspect actual token masks, chat-template boundaries, EOS handling, and truncation before
assuming the implementation matches that intention.

Validation loss was informative about the template distribution, but not sufficient to choose a
tutor. Add validation held out by template family and task composition. A loss of 0.05 is not
by itself proof of data leakage or faulty masking.

### 5. Training recipe

Do not begin with DPO or a large hyperparameter search. Repair data and evaluation first, then
run a small development-only SFT experiment.

Keep rank 8 initially to isolate other changes. A reasonable pilot, explicitly a hypothesis,
is learning rate 1e-5, MLX scale 2, and checkpoints at 0.25, 0.5, and 1 effective epoch. Compare
scale 2 with scale 20 while holding data, modules, seed, schedule, and checkpoint budget fixed.
Include the unchanged base. Select using behavior and preservation criteria, with loss used as
a diagnostic or tie-breaker. Repeat promising configurations across seeds before freezing one.

The saved adapter includes **Mamba input/output projections, MLP projections, and attention
projections** in the last 16 blocks. “Attention only” is a meaningful development ablation, not
an established best recipe for this model. Do not change modules, rank, scale, and data together
and then attribute the result to one of them. Log actual trainable names/counts and update norms.
MLX implements a direct LoRA multiplier, so α/r conventions must be translated explicitly;
see [MLX's implementation](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/tuner/lora.py).

Try a fixed, licensed general-instruction preservation mix only after the corrected SFT baseline
is understood; 20–30% is a development hypothesis, not a guaranteed optimum. Match the token
budget when comparing mixes. More examples help only if they add valid tasks and contexts.

[LIMA](https://arxiv.org/abs/2305.11206) studied a 65B model with 1,000 curated examples. It does
not prove that a 3B hybrid model can learn the same behavior from repetitive data, or that
fine-tuning changes behavior without changing factual recall. Treat that distinction as an
engineering objective to test.

### 6. Data

Start from structured, licensed facts and human-verified sentence transformations. Attach
source IDs, license/version, task, language, lemma family, grammatical features, error status,
and validation results to each example. Record rejected examples and reasons. Enforce coverage
after every transformation, and require enough examples per cell in both training and validation.
Minimum presence is only a smoke check; it does not establish sufficient diversity.

Paraphrasing is useful after correctness and task diversity exist. Twenty paraphrases of the
same wrong correction are still wrong. Vary syntax, intent, context, correction type, and
explanation, not merely surface wording. Include already-correct sentences in comparable frames,
missing or ambiguous evidence, and cases requiring clarification. Keep explanations within what
the source actually establishes.

MERLIN is a plausible source: its publisher explicitly lists the corpus and resources under
[CC BY-SA 4.0](https://www.merlin-platform.eu/). Use its actual annotations and target hypotheses,
preserve attribution and source grouping, and have a qualified reviewer assess transformations
into tutoring answers. This verifies the upstream corpus; it does not establish the provenance
of every repackaged GEC dataset or settle every downstream model-license question.

Base-model generation with retrieval is acceptable as a **candidate proposal mechanism** if
the chosen model and dataset terms permit the intended use. Programmatic fact checks can screen
it; they cannot certify grammar, task completion, explanation validity, or absence of all extra
false claims. Retain only independently validated answers, and audit rejection bias. Do not use
this review's generated German examples as unreviewed training data.

### 7. Is fine-tuning the right tool?

Invest first in retrieval and typed fact delivery. For gender/plural/auxiliary lookups, a
deterministic renderer can guarantee that the displayed stored fact matches the selected entry.
It cannot guarantee that the selected entry or sense was the right one, and it is not a general
German sentence corrector. Handle ambiguity explicitly.

JSON or constrained decoding enforces structure, not truth. It becomes useful when the app
validates selected entry IDs and requested fields against the pack before rendering. Free-form
sentence correction remains a separate capability requiring broader grammatical evidence.

A larger base is a later device-budget comparison. A 2 GB file budget is not a 2 GB peak-memory
budget: assess runtime state, context, latency, and sustained behavior on the target phone.
Fine-tuning becomes justified when residual errors survive reliable retrieval and a valid
scoring rubric. [DPO](https://arxiv.org/abs/2305.18290) can optimize genuine preference pairs,
but it cannot repair missing evidence or certify the preferred answer; defer it until those
prerequisites hold.

### 8. Other omissions and confounds

- The leakage rule exempts system facts. This may be appropriate for retrieval, but inspect
  whether those facts or grammar notes contain held-out targets. Do not claim strict lexical
  novelty for the entire training context. Eight-gram checks do not detect paraphrase, lemma,
  inflection, or source-family overlap. Audit rather than automatically banning common words.
- The published sources and base pretraining may already contain evaluation words. That is
  different from contamination through fine-tuning selection.
- Store rendered messages, pack and prompt hashes, actual model/checkpoint hashes, decoding
  settings, context/token limits, stop behavior, seeds when supported, and runtime versions.
  Same command-line settings are not a complete execution record.
- Keep judge failures, missing generations, and unparsed verdicts visible. Silent removal changes
  the estimand. Align by question IDs and reject incomplete runs in confirmatory analysis.
- The retrieval snapshot is a reconstruction unless exact prompts were captured during the run.
  Label it accordingly.
- Preserve the original pre-registration and outcomes. Correct interpretations with a dated
  erratum; regrading with a new rubric is a separately labeled exploratory analysis.

## 3. Concrete plan and proposed pre-registration

### Stage A: repair and audit without training

Claude should implement the bounded tasks in the handoff: reproducible artifact audit,
post-filter coverage gates, conservative morphology handling, versioned judge rubric,
retrieval improvements with Python/mobile parity, and export identity tracking. Preserve the
historical data and registration. Correct the brief, README, and notebook builders with a
dated audit note, then rebuild affected notebooks.

For retrieval, start with indexed exact headwords, normalized case variants, and existing
inflected-form links. Rank explicit targets ahead of incidental words and respect context
limits. Do not begin with broad fuzzy matching: a confidently retrieved wrong lemma can make
grounding worse. Measure precision, recall, ambiguity, and prompt size, not recall alone.

### Stage B: development experiment that isolates retrieval

On spent sets and a new development set, compare these conditions using identical base weights:

| Condition | Purpose |
|---|---|
| Original retriever + base | Reproduce the development baseline |
| Improved retriever + base | Measure the retrieval intervention |
| Verified target evidence + base | Diagnostic upper bound on what retrieval alone can address |

The verified-evidence condition is an oracle diagnostic, not a deployable result. Record facts
actually sent to the model. Grade using the corrected rubric, with human checks on representative
failures and disagreements. If retrieval solves the targeted problems, stop before training.

### Stage C: development-only training, if needed

Build and review data v2; freeze its provenance, coverage report, and family-separated validation
split. Run the small SFT comparison described above. Choose a candidate using task completion,
factual correctness, correction quality, language matching, and preservation checks. Audit the
selected adapter through MLX → fused bf16 → GGUF bf16 → Q4 on the same development prompts,
including German, sentence, and missing-evidence cases. Do not use set 5 for checkpoint selection.

### Stage D: freeze a confirmatory protocol before running set 5

The following is a proposed protocol, not an already executed or committed pre-registration:

1. **Claim and comparator.** If testing LoRA, A is base + improved retrieval and B is the selected
   adapter + exactly the same retrieval and rendering. This estimates the incremental value of
   training. A retrieval-only claim instead compares original and improved retrieval with the
   same base weights. Choose one primary claim before freezing.
2. **Population and sampling.** Use a sealed balanced benchmark spanning question language,
   task, quotation style, premise status, and correct/incorrect sentences. Fix independent
   source groups, weighting, and cell counts. Also retain multilingual and general-instruction
   preservation sets; do not imply that the old narrow sets cover all abilities.
3. **Size.** Start budgeting at 240 independent question groups for a 10-point gain under the
   observed SD; this is a planning floor, not a guaranteed sufficient sample. Use development
   variance and simulation to size the *entire* decision rule, especially subgroup preservation
   bounds. Increase the group count before sealing if needed; extra paraphrases or generations
   cannot substitute for independent groups.
4. **Generation.** Three answers per question, temperature 0.3, identical inference settings,
   fixed generation/order randomization scheme and seeds where supported. Freeze all artifact
   hashes and record actual prompts. No best-of selection.
5. **Primary outcome.** Question-level mean difference in complete, correct tutoring answers,
   based on blinded qualified-human labels. Use two independent ratings and adjudicate
   disagreements. Automate labels only if a separately frozen validation protocol supports that
   substitution; the current AI annotations do not. Log component labels as secondary outcomes.
6. **Estimator.** Fixed-weight paired mean; 10,000 paired bootstrap resamples at the independent
   group level, preserving fixed strata where the grouping permits. Define cross-stratum groups
   and their weighting before running. Specify the seed, percentile interval, and handling of
   incomplete data. Report the old normal approximation as sensitivity, not a second success path.
7. **Success and shipping.** Require the primary 95% lower bound above zero and an observed gain
   of at least five percentage points as a practical threshold. This does **not** establish that
   the true gain exceeds five points; that stronger claim would require a lower bound above 0.05.
   Require simultaneous one-sided preservation lower bounds above −0.05 for the pre-specified
   critical groups. Pre-specify a Bonferroni allocation across those gates or another fixed method.
   An unresolved gate blocks shipping. Freeze absolute task-quality, contradiction, latency,
   peak-memory, and model-size limits from product requirements before the run.
8. **Measurement gate.** Freeze the revised rubric and control set. Judge-control failures or
   incomplete inference invalidate automated scoring under the declared rule. A human-rated
   primary remains separate from exploratory LLM judgments. Report calibration denominators,
   uncertainty, and source of labels.
9. **Secondary reporting.** Publish task/language breakdowns, already-correct sentence edits,
   retrieval precision and recall, contradictions, pass^3, response language, and device costs.
   Label unplanned subgroup analyses exploratory. Do not rescue a failed primary with them.
10. **Stopping and release.** One frozen candidate and one confirmation run. Predefine technical
    retry conditions independently of scores. A failed result triggers diagnosis and a newly
    sealed confirmation set for a subsequently selected candidate. Publish failures and protocol
    deviations alongside successes.

Human adjudication, product thresholds, and selected-checkpoint parity are real remaining work.
Neither a repaired pipeline nor another low validation loss should be described as a successful
tutor until the new experiment supplies that evidence.
