# Claude implementation handoff

## Objective and scope

Repair the fine-tuning data and evaluation infrastructure identified in
[REVIEW_RESPONSE.md](REVIEW_RESPONSE.md), and implement the first retrieval improvement. Make
the changes reviewable and reproducible. This assignment is implementation and development
validation; it is not authorization to declare a successful fine-tune or ship the old adapter.

Read, in order:

1. The applicable project instructions, including `CLAUDE.md` and the user's knowledge-graph
   instructions. Prefer the MCP graph for code discovery when available; record its absence if
   you must fall back to file search.
2. `llm-finetuning/REVIEW_RESPONSE.md` — the reasoning and proposed experiment.
3. `llm-finetuning/REVIEW_BRIEF.md`, `PREREGISTRATION.md`, and `RUNS.md` — the historical claims.
4. The concrete implementation and acceptance requirements below.

Do the technical work autonomously through implementation, tests, and a completion report.
Resolve routine design choices yourself. Record material deviations with evidence. Continue
independent tasks when a model artifact or external dependency is unavailable; do not silently
mark the dependent task complete.

## Preserve the experiment and unrelated work

- Preserve the original `PREREGISTRATION.md`, archived training files, annotation CSV,
  `ft1_*.json` evaluation files, and original parity artifact. Do not overwrite or silently
  regrade historical evidence. Give every new artifact a distinct filename and provenance.
- `REVIEW_RESPONSE.md` and this handoff contain the reviewer's decisions. Add your completion
  report separately; propose factual corrections to the review explicitly with supporting evidence.
- At the initial review, `mobile/ios/IBeto.xcodeproj/project.pbxproj` had an unrelated local
  modification, and `llm-finetuning/REVIEW_BRIEF.md` was untracked user content. Recheck git status
  and preserve all unrelated changes. Do not reset, clean, or stage everything indiscriminately.
- Change notebook builders, then regenerate affected notebooks. Do not hand-edit notebook JSON.
- Do not introduce a cloud inference dependency, a large language-processing runtime, or a new
  teaching source without complying with `docs/content/SOURCES.md`.
- Do not launch training, DPO, a new confirmatory held-out evaluation, model downloads, or
  deployment as part of this assignment. Local unit/integration tests and replay of saved data
  are required. Selected-checkpoint development parity may run if all needed artifacts/runtime
  are already available; otherwise implement the check and report exactly what is missing.

## Task 1: create a reproducible audit of the saved study

Implement a small reusable audit module and CLI, using the existing evaluation helpers where
appropriate. It must run without inference services or the full external pack. Emit a readable
summary and a machine-readable artifact with source paths and hashes.

Required audit outputs:

- Training/validation counts by kind, language, sentence family, and error/correct status.
  Classify legacy sentence examples using their actual target-entry/context or frame evidence;
  do not infer that a category exists just because the generator has a branch for it. Explicitly
  report unknown classification if evidence is insufficient.
- Word overlap between train and validation, and existing leakage checks against the held-out
  sets. Report system-context overlap separately because the registered exemption permits it.
  Distinguish literal overlap from evidence of evaluation contamination.
- Per-question A/B scores aligned by question ID; primary result, stratum intervals, and
  regression-set results under the *original* analysis. Identify the method as a normal
  approximation with z = 1.96. Do not replace the registered estimator retrospectively.
- Completeness checks: duplicate/missing IDs, expected generation counts, missing judgments,
  invalid labels, and unequal A/B coverage. Do not silently drop rows or treat missing labels
  as passing. Invalid confirmatory inputs must fail clearly.
- The annotation confusion tables, denominators, unique-question counts, and honest provenance
  (“AI-assistant annotations”). Any Rogan–Gladen estimate must be marked exploratory, with
  unrounded TPR/TNR used in the calculation.
- Observed SD and the planning sensitivity calculation; label them as future planning, not
  retrospective observed power or a revision of the pre-registration.
- The mismatch between selected checkpoint and stored parity checkpoint. Report “not verified”
  if artifact identity cannot be established; absence of metadata must not count as a match.

Expected replay anchors, independently verify them:

| Quantity | Expected |
|---|---:|
| Train / validation examples | 1,879 / 215 |
| Train sentence examples | 447 |
| Train wrong / correct sentence examples | 241 / 206 |
| Train accusative / nominative noun frames | 260 / 187 |
| Verb-sentence examples, train / validation | 0 / 0 |
| German / English train examples | 818 / 1,061 |
| German / English auxiliary-premise train examples | 17 / 124 |
| A / B primary pass rate | 0.616071 / 0.601190 |
| Paired B − A | −0.014881 |
| Paired SE | 0.049012 |
| Original interval | [−0.110945, +0.081183] |
| Question-difference SD | 0.518696 |
| Approximate n for 10-point gain under existing formula | 212 |
| A TP / FN / TN / FP | 23 / 0 / 17 / 0 |
| B TP / FN / TN / FP | 23 / 1 / 12 / 4 |
| Unique annotated questions per system | 35 |

Tests should exercise shuffled IDs, incomplete runs, invalid verdicts, and known calculations.
Include a saved-artifact replay check where useful. Do not write tests that merely assert prose
strings or mirror implementation internals.

## Task 2: make future data generation fail when intended coverage disappears

Relevant owners: `ibeto/finetune/sft_data.py`, `scripts/make_sft_data.py`, `tests/test_sft_data.py`.

Introduce explicit semantic metadata for new examples: sentence family/error type, language,
correct/error status, target lemma, and template family. Keep legacy data readable. Record counts
of attempted, retained, and rejected examples, with rejection stage/reason, including missing
grounding, leakage, deduplication, and split allocation.

Add a versioned coverage specification with per-cell minima. Enforce it after all filters and
separately on train and validation before either dataset can be published. Required behavior
includes noun-article and verb-auxiliary correction plus already-correct controls in both English
and German. Make minima explicit and distinguish a minimum-presence smoke check from a training
quality requirement. An empty required category must stop the build with an actionable report.

Do not repair the missing verb-sentence category by adding benchmark-specific strings, by
injecting privileged facts that the app could not retrieve, by weakening the gate, or by relabeling
noun sentences as auxiliary sentences. Use the actual runtime retrieval improvements in Task 3
where they support the example. If legitimate coverage still cannot be achieved, fail clearly
and report the remaining limitation instead of producing a purportedly complete data v2.

Fix the noun-inflection defect. The old frame copies a lemma into the accusative, producing
`den Student` and `den Geldautomat`. Use unambiguous, source-backed morphological information
where available; otherwise select a frame whose morphology is supported or skip the example
with a recorded reason. Do not invent weak-noun rules or silently assume every masculine noun
has an unchanged accusative. Check ambiguity and grammatical number. Replace the module's
claim that dictionary-derived targets cannot be wrong with an accurate description of validation.

Tests must cover weak-noun morphology, missing/ambiguous forms, the missing-auxiliary coverage
failure, and a complete controlled fixture. Include end-to-end generation on a fixture without
requiring the author's local full pack. Historical v1 files and hashes must remain unchanged.

## Task 3: improve retrieval conservatively in Python and mobile

Relevant owners: `ibeto/packs/lookup.py`, `mobile/src/pack.ts`, pack configuration/build code,
and the existing Python/TypeScript golden tests. Inspect the mobile architecture before editing.

The target is unquoted headwords, lowercase nouns, and existing inflected-form-to-lemma links.
Use bounded indexed lookups and the pack's data. Preserve explicit target priority, deterministic
ordering, deduplication by entry/lemma where appropriate, sense ambiguity, and the configured
context budget. Avoid broad fuzzy matching or a large new dependency in this first change.

Prevent incidental English/German function words from crowding out the requested target. In
article questions, `der`, `die`, and `das` are usually options rather than the target. Do not
globally forbid short or function words: they may themselves be explicit targets of a grammar
question. Cover distractors, multilingual text, and ambiguous case variants in tests.

Keep configuration ownership in the existing shared pack metadata mechanism. Ensure existing
packs either support the behavior or have an explicit compatible migration/version path. Mirror
the behavior on the phone; a Python-only benchmark improvement is incomplete.

Validate with both fresh constructed fixtures and the spent sets as development diagnostics.
Measure target-fact recall, distractor retrieval/precision, actual prompt length, and lookup cost.
Where relevance is not fully labeled, describe exactly what the proxy measures rather than
calling it full precision. Report before/after results, not a claim that recall alone improves
tutoring accuracy. Do not run set 5 or make dataset-specific exceptions.

Regenerate golden fixtures through the established owner tooling and run Python and mobile
parity tests. Explain any changed outputs. Existing runtime tests should continue to pass.

## Task 4: introduce an explicit task-completion judge rubric

Relevant owner: `scripts/bench_correctness.py`; extract shared rubric code only if useful.

Preserve the original rubric as a named legacy version. Add an explicitly selected new version
for future experiments and exploratory regrading. Do not silently change old reproduction
commands. Record rubric version and text hash in new results, along with control-set identity.

The new rubric must require:

- Answering the requested fact, case, meaning, or correction task.
- Correcting false premises without asserting a new falsehood.
- For corrections, a grammatical replacement preserving intended meaning and no false explanation.
- For already-correct sentences, valid confirmation and no invented error.
- Correct handling of ambiguity or missing evidence, according to an explicit task policy.
- Separate reporting of language compliance; define in the experiment whether it is a primary
  pass condition, rather than changing that decision implicitly.

Add development controls contrasting non-answers with complete answers, false explanations with
valid edits, terse/verbose equivalents, negation, and correct sentences. Mark new control labels
as proposed AI-authored controls pending German-human review. Do not describe them as validated
gold. Keep rubric-development controls separate from later untouched calibration examples.

Test CLI routing, preservation of legacy behavior, prompt construction, provenance, and refusal
to treat unparsed grades as valid successes using a fake backend. Such tests establish wiring,
not the accuracy of a real judge. Report that distinction. If exploratory regrading is later
performed, it must write a new artifact and never alter historical results.

## Task 5: make parity claims depend on the actual selected artifacts

Relevant owners: `llm-finetuning/scripts/export_parity.py`, export tooling, and run manifests.

Record selected adapter/checkpoint hash, adapter configuration, base identity, tokenizer/template
identity, exported model hash, runtime versions, prompt-set hash, and decoding settings. Prefer
explicit CLI paths to hardcoded home-directory paths. Fail a claimed parity check when expected
identities disagree; label legacy artifacts without sufficient identity information as unverified.

Support comparing the same development prompts across MLX base+adapter, fused bf16, GGUF bf16,
and Q4 stages where available. Include German and sentence tasks rather than only in-template
fact questions. Exact text agreement, target-field validity, and grammatical/semantic adjudication
are different measurements and must be reported separately. Keyword hits alone are not semantic
parity. A mismatch should produce diagnostic evidence, not automatic equivalence.

Run selected-checkpoint parity only if the necessary local artifacts and runtimes are available.
Do not substitute lr1e-5/550 for lr5e-5/850. If unavailable, supply the exact invocation and missing
inputs in the report and leave the selected-checkpoint status explicitly unresolved.

## Task 6: correct the public account without rewriting history

Update `REVIEW_BRIEF.md`, the fine-tuning README/data documentation, and affected notebook
builders with a dated erratum or clearly marked audit correction. Keep historical results and
predictions identifiable. Append clarifications to the run log if needed; do not pretend they
were known before evaluation. Rebuild and execute affected notebooks using the existing tooling.

Required corrections:

- Zero retained auxiliary-sentence examples; distinguish intended templates from saved data.
- Incorrect noun morphology despite correct dictionary fields.
- The legacy judge explicitly ignores omissions.
- AI-assistant annotation provenance instead of “human/expert labels.” Preserve original filenames.
- Selected-checkpoint parity remains unverified by the older candidate's test.
- The actual interval method and power sensitivity calculation.
- “Failed the registered success criterion,” “no regression detected,” and limited transfer
  evidence instead of claims of no effect, no forgetting, or established broad transfer.
- Treat corrected rates and the template-collapse mechanism as provisional.
- Defer DPO until coverage, correctness, evaluation, and selected-artifact parity are repaired.

Verify MERLIN's publisher license link before changing the source registry status. Do not ingest
the corpus in this assignment. Mark downstream packaging/provenance as a separate concern.

Create a draft next-experiment protocol from section 3 of the review. Name it as a **draft**,
not a completed pre-registration. List unresolved product thresholds, power sizing, human
adjudication, and final artifact identities. Do not invent approvals or fill missing thresholds
with arbitrary passing values. Set 4 can be used for development; set 5 must remain sealed.

## Acceptance and report back

Run the relevant Python tests, mobile parity tests, lint/type checks applicable to changed code,
artifact audit replay, and affected notebook execution. Inspect the final diff for unintended
changes and source/artifact mutation. When a check cannot run, state the exact missing dependency
or failure and the remaining verification; never turn a skipped test into a pass.

Write `llm-finetuning/IMPLEMENTATION_REPORT.md` containing:

1. Each task's status: complete, partial, or blocked, with concrete evidence.
2. Files changed and the behavior each change establishes.
3. Audit results and any findings that differ from the review, with source references.
4. Retrieval before/after metrics and Python/mobile parity results.
5. Coverage rejection reports, morphology tests, and whether a new dataset can actually satisfy
   the declared specification. Do not call a guarded-but-still-failing build repaired coverage.
6. Judge version/control provenance and the limits of automated testing.
7. Exact selected-checkpoint parity status, missing artifacts, and reproducible commands.
8. Commands run, results, skipped checks, and any relevant runtime measurements.
9. Confirmation that historical inputs, the pre-registration, and unrelated local work were
   preserved. Include hashes for the historical artifacts used by the audit.
10. Remaining work before training and before shipping; identify decisions for the reviewer.

Finish with a concise summary and point the user to that report. Do not announce a successful
new fine-tune, validated human grading, or a passed shipping gate unless the corresponding
experiment was actually performed and supports the claim. The next review will assess your
implementation evidence before authorizing the proposed experiment.
