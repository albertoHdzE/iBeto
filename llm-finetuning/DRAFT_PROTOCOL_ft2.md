# DRAFT protocol for the next experiment (ft2) — not a pre-registration

**Status: DRAFT, 2026-11-28.** Derived from section 3 of [REVIEW_RESPONSE.md](REVIEW_RESPONSE.md).
It is not frozen, not approved, and nothing in it has been run. It becomes a pre-registration only
when every item under "Unresolved" is decided, the file is copied to a new
`PREREGISTRATION_ft2.md`, and that file is committed before set 5 exists in any run. Set 4 is spent
(development and diagnosis only); **set 5 must stay sealed** and does not exist yet.

## Stages before any confirmation

- **A — repair, no training** (this assignment; see [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md)):
  audit replay, coverage gates, morphology checks, rubric `task-v2`, retrieval v2 (Python + phone),
  selected-artefact parity with identities.
- **B — retrieval only, development sets** (spent sets + the new development set `dev_de_b`,
  `scripts/dev_de_b.json`: 56 questions in set 4's strata, target words disjoint from every earlier set,
  the v2 development prompts and the ft1 training data; set 4 is in-sample for v2), same base weights:

  | condition | purpose |
  |---|---|
  | original retriever (v1) + base | reproduce the development baseline |
  | improved retriever (v2) + base | the retrieval intervention |
  | verified target evidence + base | oracle diagnostic (`--oracle`): v2's lookup, budget and rendering with a *perfect word picker* (the question's registered target words); not deployable, and not an upper bound for retrieval in general |

  Record the facts actually sent. Grade with `task-v2`, with human checks of representative failures
  and disagreements. **If retrieval solves the targeted problems, stop before training.**
- **C — development-only SFT, only if needed:** first, the training runtime must reproduce the
  reference forward pass (fix chosen: a model dir from `train.py --reference-model-dir`, verified
  2026-11-29: 20/20 top-1, median gap 0.175) (`export_parity.py logprobs` + `compare-logprobs` against transformers;
  `train.py` refuses mlx-lm's mismatched Mamba `time_step_limit`, ERRATUM item 6b). Data v2 must
  pass `sft-coverage-v2` at the *quality* level and German human review (verb frames need entries in
  `ibeto/finetune/reviewed_verb_frames.json`, which approves nothing yet); its provenance, coverage report and family-separated
  validation split are frozen. Small comparison: rank 8, lr 1e-5, MLX scale 2 vs 20 (everything else
  fixed), checkpoints at 0.25 / 0.5 / 1 effective epoch, the unchanged base included; repeat a
  promising configuration across seeds. Select on behaviour + preservation (loss as diagnostic).
  Audit the selected adapter MLX → fused → GGUF bf16 → Q4 with `export_parity.py run`.
  Set 5 is never used for selection.

## Stage D — the confirmatory protocol (to be frozen)

1. **Claim and comparator** — choose ONE before freezing:
   (a) LoRA increment: A = base + retrieval v2, B = selected adapter + identical retrieval/rendering; or
   (b) retrieval: A = base + retrieval v1, B = base + retrieval v2.
2. **Population and sampling:** sealed balanced set 5 crossing question language × task, with
   quotation style, premise status and correct/incorrect sentences; fixed independent source groups,
   weights and cell counts. Plus multilingual and general-instruction preservation sets.
3. **Size:** planning floor 240 independent question groups for a 10-point gain under the observed
   SD (0.519; the existing formula gives 212). Size the whole decision rule (including preservation
   bounds) by simulation on development variance. Paraphrases and extra generations do not add groups.
4. **Generation:** 3 answers per question, temperature 0.3, identical inference settings, fixed
   order/seed scheme where supported, all artefact hashes frozen, actual prompts recorded, no best-of.
5. **Primary outcome:** question-level mean difference in complete, correct tutoring answers, from
   blinded qualified-human labels (two independent raters, adjudicated disagreements). Automated
   labels only if a separately frozen validation protocol supports the substitution; the ft1
   AI-assistant annotations do not. Component labels are secondary outcomes.
6. **Estimator:** fixed-weight paired mean; 10,000 paired bootstrap resamples at the independent-group
   level, preserving strata; seed, percentile interval and incomplete-data handling fixed in advance.
   The normal approximation is reported as a sensitivity analysis, never a second success path.
7. **Success and shipping:** primary 95 % lower bound > 0 **and** observed gain ≥ 5 points (a
   practical threshold; it does not show the true gain exceeds 5 points). Simultaneous one-sided
   preservation lower bounds > −0.05 for pre-specified critical groups, with a fixed multiplicity
   allocation. An unresolved gate blocks shipping.
8. **Measurement gate:** frozen rubric and control set; judge-control failure or incomplete
   inference invalidates automated scoring; human primary kept separate from exploratory LLM grades.
9. **Secondary reporting:** task/language breakdowns, edits to already-correct sentences, retrieval
   precision/recall, contradictions, pass^3, response language, device costs. Unplanned subgroups are
   exploratory and cannot rescue a failed primary.
10. **Stopping and release:** one frozen candidate, one confirmation run; technical retry conditions
    defined independently of scores; failures and deviations published.

## Unresolved — must be decided before freezing (no values are filled in here)

| item | why it is open |
|---|---|
| primary claim (1a vs 1b) | depends on stage B |
| product thresholds: absolute task quality, contradiction rate, latency, **peak memory**, model size | product requirements not yet written; a 2 GB file is not a 2 GB peak-memory budget |
| critical preservation groups and the multiplicity allocation | not chosen |
| set 5: cells, weights, number of independent groups (≥ 240 floor), source grouping | not built; sizing needs development variance and simulation |
| human adjudication: who rates, qualification, blinding, adjudication rule | no qualified German rater engaged yet |
| rubric `task-v2` validation (revised 2026-11-29 against its own controls, `data/task_v2_revision_2026-11-29.md`; the PASS + CORRECTION=n/a rule for already-correct sentences must be fixed in advance) | its controls are proposed AI-authored development controls pending German review; no untouched calibration set exists |
| language compliance as a primary pass condition or secondary | decided 2026-11-29: **secondary** (`--language-policy reported`; IMPLEMENTATION_REPORT §13 (b)); listed here until the protocol is frozen |
| final artefact identities (adapter, fused, GGUF bf16, Q4, base, tokenizer/template, pack, prompt set) | depend on the selected candidate |
| data v2 | the coverage gate currently fails at the quality level (verb-auxiliary sentences); German review not done |
| training-runtime fidelity | route decided and verified on the base model (`-reftsl` model dir, IMPLEMENTATION_REPORT §12–13); still open: re-measure on the trained adapter's stages, and a real fuse → GGUF run with `Infinity` in config.json (code reading says both accept it); upstream issue ready in UPSTREAM_ISSUE_mlx-lm.md, not yet posted |
| retrieval v2 pack release | not published; release rule in IMPLEMENTATION_REPORT §13 (a): positive v2 − v1 on `dev_de_b` with the interval excluding 0, no regression beyond the interval, and a German spot-check |
