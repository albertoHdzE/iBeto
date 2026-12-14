# Implementation report: repair of the ft1 data and evaluation pipeline

**Date:** 2026-11-28 (updated the same evening after an independent review, §11, and the
runtime-fidelity finding, §12). **Branch:** `on-device-models` at `2415c92`, with **uncommitted** working-tree
changes (nothing was committed or pushed). **Implemented by:** Claude (AI coding assistant), from
[CLAUDE_HANDOFF.md](CLAUDE_HANDOFF.md) and [REVIEW_RESPONSE.md](REVIEW_RESPONSE.md).

**Not done, by instruction:** no training, no DPO, no new confirmatory evaluation, no model downloads,
no deployment, no pack release. The only inference run was the selected-checkpoint **development**
parity check (Task 5), which the handoff permits because every artefact and runtime was already
local. Code discovery used file search (grep/read), not the codebase-memory MCP graph.

## 1. Status by task

| task | status | evidence |
|---|---|---|
| 1. Reproducible audit | **complete** | `audit_ft1.py --check-anchors`: **31/31 anchors reproduced**; 11 tests |
| 2. Coverage gates, morphology | **partial**: the gates and the morphology fix are done; **data v2 does not meet its specification** | real-pack build exits 1: verb-auxiliary cells empty until a German reviewer approves verb frames (§5) |
| 3. Retrieval v2, Python + phone | **complete in code**; **not deployed**: needs a migrated pack release | target recall 0.589 → 0.940 on development questions; Python/TS parity 876/876 jest (§4) |
| 4. Task-completion judge rubric | **complete (wiring)**; the rubric's accuracy is **not validated** | 9 fake-backend tests; legacy rubric byte-identical to HEAD (§6) |
| 5. Parity on selected artefacts | **complete for identities**; **cause of the divergence found** (§12) | all 4 identities match; MLX ≠ GGUF because mlx-lm's Mamba clamp differs from the reference; llama.cpp matches the reference |
| 6. Public account corrected | **complete** | erratum, brief, README, RUNS, data README, 4 notebook builders, notebooks re-executed; MERLIN licence verified; draft protocol |

## 2. Files changed and what each establishes

**Audit (Task 1)**
- `ibeto/eval/audit.py` (new): an offline audit library.
  - Strict JSON loading refuses duplicate keys (`json.load` silently keeps the last one).
  - Legacy sentence examples are classified from the frame found in the user turn **and**
    agreement with the example's own word or verb entry; otherwise they count as `unknown`.
  - Coverage by kind × language × family × status.
  - Overlap is split into split-word overlap, the registered leakage, and system-context overlap
    (reported separately, as the registration exempts it).
  - Completeness checks raise `AuditError` on missing or extra ids, wrong answer counts, missing
    judgments, invalid verdicts or unequal A/B coverage.
  - The registered paired estimator, aligned by question id.
  - Annotation tables with denominators, exact intervals and an exploratory Rogan–Gladen rate.
  - Two morphology screens: lemma-copied accusatives, and "wrong" sentences that are grammatical
    plurals.
- `ibeto/eval/metrics.py`: adds `required_n` (the inverse of `min_detectable_difference`) and
  `exact_binomial_interval` (Clopper–Pearson, by bisection; checked against the textbook 5/10
  interval).
- `llm-finetuning/scripts/audit_ft1.py` (new): the study-specific CLI. It writes
  `data/audit_ft1.json` with source sha256, hashes local artefacts (paths written as `~`), and exits
  1 on an anchor mismatch or 2 on invalid input.
- `tests/test_audit.py` (new): shuffled ids, five kinds of incomplete or invalid runs, duplicate
  keys, unequal coverage, known calculations, classification needing evidence, both screens, and a
  saved-artefact replay.

**Data generation (Task 2)**
- `ibeto/finetune/sft_data.py`:
  - The module docstring no longer claims that templated targets cannot be wrong.
  - `Ledger` records attempted, retained and rejected examples, with stage, reason and cell.
  - Every example carries `family`, `status`, `lemma`, `template` (question and answer template
    ids), `frame` and `form`.
  - `accusative_singular()` returns a source-backed form or skips with a reason.
  - `is_plural_form()` checks plurals across all nouns.
  - `frame_ok()` is a valency screen; verb sentences become `verb_sentences()`, which yields one
    error and one correct sentence per verb.
  - `build(words=…)` makes fixtures possible without the course tables.
  - Legacy v1 files stay readable (the audit classifies them).
- `ibeto/finetune/coverage.py` (new): spec `sft-coverage-v2 (2026-11-28)` with 18 required cells.
  - Required: 5 fact kinds × 2 languages, plus {noun_article, verb_aux} × {en, de} × {error,
    correct}. False friends are reported but not gated.
  - Two levels: `smoke` (≥1 per cell per split) and `quality` (train ≥25, valid ≥3). The minima
    were written before data v2 was first generated and are provisional development requirements,
    not validated sufficiency thresholds.
- `scripts/make_sft_data.py`: always writes `build_report.json` (provenance, ledger, coverage after
  all filters, per split). It writes train/valid only if the gate passes, otherwise exits 1, and
  refuses to overwrite existing data.
- `tests/test_sft_data.py`: weak, strong, feminine, unbacked and ambiguous accusatives; plural traps
  including another lemma's plural; the missing-auxiliary gate failure (v1 retrieval); a complete
  synthetic fixture end to end at both levels. No local pack needed.

**Retrieval (Task 3)**
- `ibeto/packs/lookup.py`: retrieval v2 behind `"retrieval": 2` in the pack's own grounding
  config; a pack without the key behaves exactly as v1. Mechanisms:
  - tiered `pick_words`: quoted → named by a cue ("das Wort X") → non-ASCII, capitalised nouns and
    pack-language segments → lowercase nouns, verbs, prepositions and participles in English text,
    only when the message is about the language;
  - cue and option words are demoted, not forbidden;
  - finite verb forms are never unquoted targets;
  - form-of links are followed to the lemma;
  - lowercase case variants show both readings;
  - entries are deduplicated by id;
  - a `max_facts` budget.
  - Every lookup is indexed and bounded (at most 4 queries per word); there is no fuzzy matching
    and no new dependency.
- `ibeto/packs/build.py`: `grounding_config(lang)` = owner config + the language's cue words.
- `ibeto/packs/migrate.py` (new): the explicit migration path. It restamps the grounding meta of a
  **copy** (refusing in place) and records the source hash.
- `mobile/src/pack.ts`: a line-by-line port of v2. It reads every parameter from pack meta and
  keeps v1 when the key is absent.
- `tests/test_packs.py`:
  - Fixture extraction now includes form-of lemmas.
  - A v2 golden is generated from the same fixture restamped by `migrate`: 515 prompts, covering
    spent sets 1–4, the constructed dev prompts and distractor/multilingual/ambiguity prompts.
  - 7 v2 unit tests.
- `mobile/__tests__/pack.test.ts` (v2 golden added). New fixtures:
  `pack_golden_v2.{json,sqlite}`. `pack_golden.sqlite` was regenerated with the lemma closure.
- `scripts/eval_retrieval.py`, `scripts/retrieval_dev_prompts.json` (new): before/after metrics;
  output `docs/research/data/retrieval_v2_dev.json`.

**Judge (Task 4)**
- `scripts/bench_correctness.py`: `RUBRICS = {"legacy-v1": JUDGE_SYSTEM (unchanged), "task-v2": …}`;
  `--rubric` defaults to legacy-v1. Also: `--language-policy reported|required`; `parse_task_v2`
  (missing, invalid or self-inconsistent → UNPARSED); `grade(..., be=)` for injection; task-v2
  results record the rubric version, text hash, control-set id/hash/provenance and
  `invalid_for_confirmatory`; `--regrade` refuses to write over its input.
- `scripts/judge_controls_task_v2.json` (new): 21 **proposed AI-authored development controls** in
  8 contrast groups, pending German review.
- `tests/test_judge_rubric.py` (new).

**Parity (Task 5)**
- `llm-finetuning/scripts/export_parity.py`: rewritten with explicit paths.
  - `make-prompts` freezes rendered messages; `run` covers mlx-adapter, mlx-fused, gguf-bf16,
    gguf-q4 (llama-server) and lmstudio-q4.
  - It records hashes, versions and decoding settings; `--expect KEY=sha` gives verified / FAILED /
    unverified.
  - Exact agreement, typed-field validity and the list of disagreements for adjudication are kept
    separate.
  - Identities are recorded even for stages that cannot run.
- `tests/test_export_parity.py` (new): mismatch fails without a runtime; nothing run means
  unverified; no overwrite.
- New artefacts: `data/parity_prompts_dev.json`, `data/export_parity_lr5e-5_it850_dev_2026-11-28.json`.

**Public account (Task 6)**
- `ERRATUM_2026-11-28.md` (new, the single owner of the corrections) and `DRAFT_PROTOCOL_ft2.md`
  (new, a draft).
- `REVIEW_BRIEF.md`: a dated banner plus inline **[corrected]** marks; the original text is kept.
- `README.md`, `RUNS.md` (an appended, dated section), `data/README.md`.
- `build_nb00/01/04/05.py`, with notebooks 00, 01, 04 and 05 rebuilt and executed.
- `docs/content/SOURCES.md`: MERLIN licence verified (§8).

## 3. Audit results

All handoff anchors reproduce exactly. Selected values:
- train/valid 1,879/215; train sentences 447 (241 error / 206 correct; 260 accusative / 187
  nominative frames); **verb sentences 0 / 0**; German/English 818/1,061; auxiliary premises
  17/124.
- A 0.616071, B 0.601190, B − A −0.014881, SE 0.049012, CI [−0.110945, +0.081183]
  (`method: normal approximation, z = 1.96`); SD 0.518696; `required_n` = 212; MDD at n = 112:
  0.1373.
- Annotations: A 23/0/17/0 and B 23/1/12/4 (TP/FN/TN/FP), 35 distinct questions each. Agreement
  exact 95 % lower bound: A 0.912, B 0.732. Rogan–Gladen (exploratory, unrounded): A 0.6161,
  B 0.4958.
- Strata (registered method): quoted +0.107 [−0.068, +0.282], unquoted +0.167 [−0.019, +0.352],
  german −0.131 [−0.310, +0.048], sentence −0.202 [−0.405, +0.000190].
  - The sentence interval's upper bound is positive by 0.0002, so it does include 0.
- Regression: traps +0.175 [+0.008, +0.341], set 1 +0.179 [+0.021, +0.338], set 2 +0.028, set 3
  +0.167. The registered regression rule fires on none.
- Leakage and overlap:
  - split-word overlap 0; registered leakage 0/0;
  - 1,413 [corrected 2026-11-29; was misprinted as 1,407] examples have a held-out word in the exempt system context (literal overlap through
    retrieval, not evidence of contamination);
  - 208 of 215 validation prompts reuse a training question template with another word, so
    validation was in-template.
- Parity: the stored artefact is "not verified". Locally, the selected adapter and Q4 match RUNS.md;
  the parity candidate is not the selected adapter.

**Findings that differ from or add to the review** (sources: `data/audit_ft1.json`,
`ERRATUM_2026-11-28.md`):
1. **11 training sentences labelled wrong are grammatical plurals** (*Ich finde die Wecker gut*;
   also *Examen, Italiener, Mietwagen, Gewitter, Hintern, Pflaster, Partner, Hauptschüler, Eimer,
   Kaiser*). Not in the review.
2. **Lemma-copied accusatives: 8, not 2.** 4 are in corrected answers (*Student, Geldautomat,
   Fahrkartenautomat, Gymnasiast*) and 4 are in sentences labelled already correct (*Orthopäde,
   Arbeitskollege, Augenzeuge, Grieche*). This is a screen on the genitive ending, pending German
   review.
3. **Pack ranking defect:** Wiktionary tags agent nouns (*Lehrer*) as form-of, so the pack ranks
   them 1, and the v1 picker (rank-0 nouns only) can never pick them inside German text.
4. **Cross-lemma plural homographs:** *der Westen* has no plural, but *die Westen* is the plural of
   *die Weste*; a correct data-v2 number check must look at all nouns.
5. The review's statement that "the end-to-end Q4 result remains valid for its tested configuration"
   is supported. §7 adds that export and runtime change exactly the out-of-template answers.

## 4. Retrieval before/after and parity

Development diagnostics only: 20 constructed prompts and the **spent** sets; set 5 does not exist.
Before = published `pack-de-v1` (sha `0f428e88…`, v1). After = its `migrate` copy (sha `275a33ca…`,
v2; not published).

| questions | recall before → after | all targets found | other entries / q | chars / q | ms median |
|---|---|---|---|---|---|
| constructed (17 with targets, 3 without) | 0.265 → 0.941 | 4 → 16 / 17 | 0.55 → 0.20 | 772 → 1,127 | 2.3 → 3.7 |
| set 4 unquoted | 0.036 → 1.000 | 1 → 28 / 28 | 0.00 → 0.07 | 262 → 925 | 0.8 → 2.1 |
| set 4 german | 0.714 → 1.000 | 20 → 28 / 28 | 2.71 → 0.18 | 1,926 → 1,367 | 5.0 → 5.1 |
| set 4 sentence | 0.250 → 0.714 | 5 → 18 / 28 | 1.46 → 1.04 | 1,404 → 1,588 | 4.5 → 4.6 |
| set 4 quoted | 1.000 → 1.000 | 28 / 28 | 0.07 → 0.14 | 1,226 → 1,244 | 2.1 → 2.3 |
| sets 1–3 + German traps | ≈ unchanged | 38 → 37 / 39 | 0.00 → ≤0.25 | +≈15 | +0.3 |
| **all 168** | **0.589 → 0.940** | 96 → 155 | 0.75 → 0.29 | 1,134 → 1,229 | 2.8 → 3.4 |

**What the columns measure:**
- "Recall" is the share of declared target entries whose headword line appears in the grounding.
- "Other entries" is a **distractor proxy**: rendered entries that are not targets. Relevance was
  not labelled, so this is not precision; some extra entries are useful (a second noun in a learner
  sentence).
- Times are on this Mac, for `grounding()` as a whole.

**Remaining misses and distractors:**
- **Misses:**
  - prepositions inside German sentences are excluded by design (case questions in learner
    sentences), as are adverbs and conjunctions in word-order sentences;
  - *Schweiz* is a proper name, outside `unquoted_pos`;
  - the adjective *arm* in English text is excluded by design;
  - the one set-2 "regression" is *brave*: it is now rendered through its lemma *brav*, so the
    quoted-word proxy counts it as missed.
- **Distractors on English questions about German:** *hand*, *kind*, *Letter*, *Go*, *after* (English
  homographs). They are kept visible in a test.
- **The claim is limited:** these numbers do not show that tutoring accuracy improves. That is Stage
  B of the draft protocol.

**Python/mobile parity:**
- `jest` passes 876/876 (2026-11-28; 883 with 522 v2 goldens at a0141b7): 361 previous tests plus 515 v2 golden prompts, byte for byte against
  Python.
- **The v1 golden is byte-identical** to before (all 356 outputs) after the fixture was
  re-extracted: legacy packs keep their behaviour on both platforms.
- Negative control: planting a two-token defect in `pack.ts` turned 65 tests red; restoring it
  turned them green.

**Changed outputs:** only under v2 packs. The published pack and the app's current pack produce
unchanged grounding. Enabling v2 on phones requires publishing a migrated pack (a reviewer
decision, §10).

## 5. Coverage, rejections and morphology: can data v2 meet the specification?

**No: not with the current sources and rules. The guarded build fails clearly; this is not repaired
coverage.**

> **Update after the review (§11):** verb sentences now also need a German reviewer's approval
> (`ibeto/finetune/reviewed_verb_frames.json`, empty). The build on 2026-11-28 was train 3,402 / valid
> 375, **all eight verb_aux cells EMPTY** [update 2026-11-29: train 3,397 / valid 374 and 73 grounding
> rejections, because `dev_de_b`'s words are now held out too (218 held-out words, was 162). Still
> 0 label/content mismatches under the stricter gate of §14b; `data/sft_v2_build_report_2026-11-29.json`]. The 14 candidate verbs are in the build report's
> `review_queue`. Grounding rejections are down from 186 to 76 after the segment-initial-noun fix.
> The ledger reconciles (attempted = rejected + retained in every cell). No label disagrees with the
> sentence content. The numbers below are the first run, kept for the record.

Full-pack build on the migrated pack (`data/sft_v2_build_report_2026-11-28.json`; generated with
the uncommitted working tree, as its provenance records): train 3,332, valid 363, **not written**.

- **Quality level fails** only in the verb-auxiliary cells: train en error 8, en correct 6, de error
  5, de correct 7 (minimum 25); valid 1 / 0 / 0 / 1 (minimum 3; two cells **empty**).
- Every other required cell passes. The smaller cells: `gender_premise|de` 110 and `plural|de` 88
  in train.
- Rejections, by stage:

  | stage | reason | n |
  |---|---|---|
  | valency | haben-verb: no source-backed object-free frame | 822 |
  | grounding | target entry not retrieved | 186 |
  | fact | ambiguous verb fact | 52 |
  | fact | ambiguous noun fact | 36 |
  | valency | first sense not intransitive | 36 |
  | morphology | masculine accusative not source-backed (fell back to the nominative frame) | 11 |
  | valency | a sense tagged transitive / impersonal / reflexive | 8 / 6 / 2 |
  | leakage | held-out word or 8-gram | 3 |

- **Why verb sentences are scarce:**
  - Only 14 sein-verbs pass the valency screen, each giving 2 sentences.
  - The screen **cannot certify valency**. *begegnen* and *folgen* pass (Wiktionary tags them
    intransitive) although "Er ist schon begegnet" is ungrammatical, so every verb sentence is
    marked `review: valency unverified`.
  - Haben-verb sentences need object frames that the pack cannot verify.
- **The gate on real data** (negative control): with v1 retrieval (the published pack) the same
  build has all four verb cells **EMPTY**, exactly the data-v1 defect. [2026-11-29: this control is
  currently **uninformative**. The v2 build also has every verb cell empty, because no verb frame is
  approved, so it cannot tell the two packs apart. Its only extra failure under v1 is `aux_premise|de`
  (9 / 1). It becomes informative once frames are approved.]
- **Morphology on the real build:**
  - The lemma-accusative screen goes from 8 to **0**; the grammatical-plural screen from 11 to
    **0**. That needed the cross-lemma check: the first v2 run still had *die Westen*.
  - 5 accusative sentences use source-backed inflected forms (*den Studenten, den Geldautomaten,
    den Orthopäden, den Neffen, den Philosophen*).
- **How to reach the specification legitimately:** human-verified sentence sources (for example
  MERLIN target hypotheses), reviewed object frames for haben-verbs, or reviewer-approved valency
  data. Lowering the minima or relabelling would not count. German human review of complete
  sentences is required in any case.
- **Morphology rules and their declared assumptions:**
  - The accusative comes from form-of entries or the form table; a candidate counts only if the pack
    says it is the accusative singular.
  - A masculine lemma is used unchanged only under an explicit "strong" declension label.
  - For feminine and neuter, accusative = nominative is used as a **declared grammatical identity**.
  - Two different source forms count as ambiguous and are skipped.
- Historical v1 files are unchanged (hashes in §9).

## 6. Judge rubric: versions, controls, limits

- `legacy-v1` = `JUDGE_SYSTEM`, sha256 prefix `974364b6ce10`. It, `JUDGE_CONTROLS`, `REF` and
  `SETS` are verified equal to HEAD. It stays the default; ft1 result files keep their shape and are
  never regraded in place.
- `task-v2` must be selected explicitly. It has separate TASK / FACTS / CORRECTION / EVIDENCE fields
  and LANGUAGE reported outside the verdict. Whether language is a pass condition is set per
  experiment by `--language-policy`.
- Its 21 controls (`task-v2-dev-controls-2026-11-28`) are **proposed AI-authored development
  controls pending German-human review**, not validated gold. They contrast non-answers with
  complete answers, false explanations with valid edits, terse with verbose equivalents, negation,
  correct sentences, premises corrected with a new falsehood, a misdiagnosed edit, and ambiguity (*der/die
  See*). No untouched calibration set exists yet.
- **Limits:** the tests use a fake backend. They establish routing, prompt construction, provenance,
  parsing and that unparsed grades never count as passes. They say **nothing about how accurately a
  real judge applies `task-v2`**. No real judge was run with it.

## 7. Selected-checkpoint parity

**Status:** identities verified, behavioural parity **unresolved**.

- **Identities:**
  - adapter `a3dcef34…` = the RUNS.md selection (lr 5e-5, iteration 850);
  - GGUF bf16 `84a51d97…` and Q4 `938de4d8…` = `exported_models.json`;
  - the LM Studio copy is the same Q4 file (same hash).
- **Versions:** mlx-lm 0.32.2, mlx 0.32.5, llama.cpp `0cec84f99` (local build), Python 3.12.3,
  macOS 27.2.1 arm64.
- **Decoding:** greedy, max 120 tokens, thinking off.
- **Prompts:** 80 frozen development prompts: 24 v1 validation examples and set 4's `german` and
  `sentence` strata (spent), rendered with the published pack.
- **Exact agreement** (validation / set 4):

  | stage pair | validation | set 4 |
  |---|---|---|
  | adapter → fused | 22/24 | 53/56 |
  | fused → GGUF bf16 | 22/24 | **25/56** |
  | GGUF bf16 → Q4 | 22/24 | 30/56 |
  | Q4 llama-server → Q4 LM Studio | 22/24 | 36/56 |

- **Typed-field validity:** 16/17 at every stage.
- **Semantic adjudication:** **not performed**; 42 disagreements are listed for a German reviewer.
  At least one is semantic: *Ich finde die Grippe gut* gets "Fast. Richtig ist: …" (MLX) against "Ja,
  der Satz ist richtig." (all GGUF stages).
- **Diagnostic:** llama.cpp's rendered chat template equals mlx's on the 4 prompts checked, so the
  template is not the cause. Conversion or kernel numerics and tokenisation remain possible; token
  ids were not compared.
- **Missing:** none for this run. The bf16 GGUF is not registered in LM Studio, so it ran through
  llama-server only; I did not modify the LM Studio library.
- **Reproduce:**
  ```bash
  D=~/ibeto-data; uv run --group ft python llm-finetuning/scripts/export_parity.py run \
    --prompts llm-finetuning/data/parity_prompts_dev.json --base $D/models/granite-4.0-h-micro \
    --adapter $D/ft/de/final --fused $D/ft/de/fused-ibeto-de-ft1 \
    --gguf-bf16 $D/ft/de/gguf/ibeto-de-ft1-bf16.gguf --gguf-q4 $D/ft/de/gguf/ibeto-de-ft1-Q4_K_M.gguf \
    --llama-server ~/llama.cpp/build/bin/llama-server --lmstudio-q4-id ibeto-de-ft1-q4km \
    --expect adapter=a3dcef34bfa1b81a152e0446bab96d54d34abf45925b793c6534f2f64d0268cc \
    --expect gguf-bf16=84a51d97e16fdb8b42658dc56f029bf914189dfece007ea396c9466c337296ad \
    --expect gguf-q4=938de4d8ec928d138f49e4af457b81b4f249c2b740e4ccc069ac53c19bbf0a76 \
    --expect lmstudio-q4=938de4d8ec928d138f49e4af457b81b4f249c2b740e4ccc069ac53c19bbf0a76 --out <new.json>
  ```
  Runtimes: 38–53 s per stage. The artefact's home paths were rewritten to `~` after the run (the
  code now does this). Later, unrun stages also record their identities; this does not affect a
  stage that ran.

**Update after the review (repeat run, `data/export_parity_lr5e-5_it850_dev_repeat_2026-11-28.json`):**
- Every stage was run twice with `--hash-weights`. **Self-agreement is 80/80 at every stage**, and every
  stage reproduces the first run's 80 answers exactly. The step-wise drops above are therefore real
  differences, not run-to-run noise.
- llama-server vs LM Studio on the **same** Q4 file still differ on 20 of 56 set-4 prompts: LM Studio
  bundles its own llama.cpp build.
- **Status under the stricter rule (review finding 2):** "unverified: no matching expected identity for
  base, fused".
  - The adapter and both GGUFs match their records.
  - Base (combined `597f9b8b…`) and fused (`e6628f97…`) are hashed now, but no hash was ever recorded
    for them at export time.
  - The first run's "identities verified" status was produced by the earlier, lenient rule; that file
    is kept as is, and this repeat run supersedes it.
- The **cause** of the MLX/GGUF difference is in §12.

## 8. Commands run and results

| command | result |
|---|---|
| `uv run pytest -q` | **84 passed** after the review fixes (2026-11-28; 89 at a0141b7, see §14b for later counts) (74 before them; baseline before the work: 40) |
| `cd mobile && npx jest` | **883 passed**, 3 suites (356 v1 + 522 v2 golden prompts + 5 others; baseline 361) |
| `npx tsc --noEmit`; `npx eslint src __tests__` | clean |
| `ruff check` on every changed or new Python file | clean. Repo-wide, the only non-notebook finding is pre-existing `scripts/bench_models.py:124` E731 (file untouched); notebook findings are pre-existing |
| `mypy` on the new modules (`audit`, `coverage`, `migrate`) | clean. Not run on the whole repo |
| `audit_ft1.py --check-anchors --local-artifacts ~/ibeto-data/ft/de` | 31/31 anchors |
| `IBETO_PACK=… IBETO_REGEN_GOLDEN=1 pytest tests/test_packs.py` | goldens regenerated through the owner tooling; v1 golden byte-identical |
| `python -m ibeto.packs.migrate <published> /tmp/de.pack.v2.sqlite` | changed keys: cue_words, max_facts, name_cues, retrieval, unquoted_pos |
| `eval_retrieval.py --before … --after …` | §4 |
| `make_sft_data.py --pack /tmp/de.pack.v2.sqlite --out /tmp/sft_v2` | exit 1, coverage failure (§5) |
| `make_sft_data.py --pack <published v1 pack> …` | exit 1, the four verb cells empty (negative control) |
| `export_parity.py make-prompts` / `run` | §7 |
| `build_all.py 00 01 04 05` | executed; "prose numbers not found in outputs: none" for all four |
| MERLIN publisher page (merlin-platform.eu) | "All MERLIN data and ressources are freely accesible under a Creative Commons licence (CC BY-SA 4.0)"; registry row set to ✅ with the download handle. **Not ingested**; repackaged derivatives and model-licence questions are marked as a separate check |

**Skipped:**
- full-repo mypy;
- rebuilding notebooks 02 and 03 (their builders are unchanged);
- the llm-evaluation series. Its `_nb.py` badge already describes [EXPERT LABELS] as Claude's; its
  notebooks were not changed;
- a run of `task-v2` with a real judge (out of scope: it would regrade or evaluate).

## 9. Preservation

Verified by sha256 before and after (`shasum -c`). Unchanged:

| file | sha256 |
|---|---|
| `llm-finetuning/PREREGISTRATION.md` | `74ffbade7873b3141626cbbf6952d0942b1714a9d863b57b31d70bf881038f52` |
| `llm-finetuning/data/sft_train.jsonl.gz` | `ee2f5c2195ef564a95f28d73d5d6b60f2808fa0fe9bef090044b2fda7968b891` |
| `llm-finetuning/data/sft_valid.jsonl.gz` | `9374d6ead934fb1cab1b6221856109a6c0940e7dc02099479835550b1291976f` |
| `~/ibeto-data/sft/de/train.jsonl` (= RUNS.md) | `2d1c60f82a27c6331ebedb7430a64106958e2cce8d456f1f11eb383a45a68013` |
| `~/ibeto-data/sft/de/valid.jsonl` (= RUNS.md) | `d78f0eca4bf604fe36ed67f96710471dae1fee118c3541f7d1dc2986c6d062ae` |
| `llm-finetuning/data/labels_expert_ft1.csv` | `1afe730384d622e7cd21badb2bb1c610ed383ddca10f46f6ecda2a1267260cc7` |
| `llm-finetuning/data/export_parity_lr1e-5_it550.json` | `d78406187c9e6c9d976ce989d4ee51aae13159a09880b69a4b7583c70d5beff2` |
| `llm-finetuning/data/exported_models.json` | `6eb753ef6579088a9c4a81ad8b4bd8b0288fc4d92d8df8403b236d78e3e03e0c` |
| `docs/research/data/ft1_heldout_de4_2026-11-28.json` | `66fcc4569e5d7a1fb6802ab701ff8e4b6bb3f5724d8372917f85cd29c9e8a761` |
| `docs/research/data/ft1_heldout_de_2026-11-28.json` | `156b8f4b2c936b08e3a7e788fc2e051e8cc1df568b16806c95fe477b4db7672c` |
| `docs/research/data/ft1_heldout_de2_2026-11-28.json` | `1e2efa3ee13de38a7ff55736522bf66aa1f30fc515871132b00df5899c7ca5ed` |
| `docs/research/data/ft1_heldout_de3_2026-11-28.json` | `c774037e9e57dd25df28730d1c4f5b95cb313179f8acd3b5a4e897e8478fd8dc` |
| `docs/research/data/ft1_traps_2026-11-28.json` | `d2f0c93713e79cd35ea8e58fb675331e4aed54841c7a0221fc725df64e1ee6f1` |
| `scripts/heldout_de4.json` | `ef98957493296c988d68696319b4392d86f4e64f9a603dea369a9872b4177532` |
| adapter_config / adapter_shapes / granite_config / training_curves | unchanged (`23dff5e5…`, `ab98598b…`, `bd828b00…`, `d113ea77…`) |

- **Changed on purpose:** `RUNS.md` (one dated section appended, earlier text untouched) and
  `data/README.md` (rows added; the parity row was annotated).
- **Unrelated local work:** `mobile/ios/IBeto.xcodeproj/project.pbxproj` keeps its pre-existing
  modification, unchanged (`92f1cc09…`).
- `REVIEW_BRIEF.md` received only marked, dated corrections. `REVIEW_RESPONSE.md` and
  `CLAUDE_HANDOFF.md` are untouched.
- Nothing was staged, committed, reset or cleaned.
- Local scratch outputs live in `/tmp` (the migrated pack and the data-v2 build); they are
  reproducible with the commands above.

## 10. Remaining work and decisions for the reviewer

**Before any training:**
1. Run **Stage B** (retrieval only: v1 vs v2 vs oracle evidence, same base) on development sets with
   `task-v2`, plus human checks. If retrieval solves the targeted failures, training may not be
   needed.
2. **German human review:** the 21 `task-v2` controls, the 8 audit-screen hits, data-v2 sentences
   (especially the verb frames: *begegnen* and *folgen* passed the screen), and the 42 parity
   disagreements.
3. Data v2 coverage: decide the verb-auxiliary sentence source (MERLIN target hypotheses, reviewed
   object frames for haben-verbs, or reviewer-approved valency data) or drop the requirement
   explicitly. The gate must not be weakened silently.
4. Parity root cause: compare token ids MLX vs llama.cpp on the diverging prompts; adjudicate whether
   the GGUF changes help or hurt.

**Before shipping anything:**
5. Product thresholds (quality, contradictions, latency, **peak memory**, size), the set-5 design and
   size (≥240 groups as a planning floor), human raters and the frozen protocol. See the
   "Unresolved" table in `DRAFT_PROTOCOL_ft2.md`. No values were invented.

**Decisions for you:**
- (a) Whether to publish a migrated pack (`pack-de-v1` + `migrate` → a new release) so the phone
  gets retrieval v2. This is outward-facing; I did not do it.
- (b) Whether `language_policy` is primary or secondary in the next experiment.
- (c) Whether the coverage minima (25/3) are acceptable as provisional requirements.
- (d) Whether to commit the new fixtures (≈1.3 MB `pack_golden_v2.sqlite`, ≈0.5 MB json) as they are.
- (e) Whether the llm-evaluation series should also adopt "AI-assistant annotations" wording (a
  shared badge change that would rebuild those notebooks).
- (f) Whether to file the drafted mlx-lm upstream issue (§12). It is outward-facing, so it was not filed.
- (g) How to fix the training runtime before any retrain: a model dir with an explicit
  `time_step_limit`, or a newer mlx-lm once verified. Either way, re-measure with `compare-logprobs`.
- (h) Who reviews the 14 queued verb frames (build report `review_queue`) and the other human-only
  items: the task-v2 controls, the audit-screen hits and the parity disagreements.

**Scratch state:** `/tmp` was cleared overnight. The migrated pack and the data-v2 build are
reproducible with `python -m ibeto.packs.migrate` and `scripts/make_sft_data.py`. (2026-11-28: nothing
committed. 2026-11-29: committed on `on-device-models`, not pushed; `mobile/ios/IBeto.xcodeproj/project.pbxproj`
was already modified beforehand, is unrelated, and was left out.)

## 11. Independent review of this implementation (2026-11-28, evening)

**How it was done.** This followed the `independent-review` skill (new, at
`~/.claude/skills/independent-review/`).
- **Reviewer:** a **fresh instance of the same model** (Claude), so it had a clean context but the
  same training. Its blind spots are not independent of the author's.
- **What it was given:** the frozen artefact list (41 sha256 values), 12 numbered claims, the
  commands and the declared unknowns. It was not given the author's reasoning, and it was told not to
  read this report.
- **Constraints:** read-only. It checked that `git status` was unchanged at the end; it ran no
  inference.
- **Verification:** each finding was then verified by the author by **running** it. Agreeing with it
  did not count.

| # | finding (reviewer) | verdict | evidence / fix |
|---|---|---|---|
| 1 | task-v2 parser passes an echoed template line and a PASS line followed by a contradicting FAIL line; `CORRECTION=n/a` passes on sentence tasks | **CONFIRMED** (both reproduced) | parser now requires exactly one judgment line matching the full anchored format; the task type is known per question (set-4 `sentence` stratum, `task` field in the controls); 6 attack cases added to tests |
| 2 | `export_parity` says "verified" when only some identities were supplied | **CONFIRMED** | status now needs a matching expected identity for **every stage that ran** (base + adapter, fused, each GGUF); base/fused get combined hashes; test with a faked runtime |
| 3 | no repeatability baseline; the fused lineage is not hashed | **CONFIRMED** | `--repeat` (self-agreement per stage) and `--hash-weights` used in the repeat run (§12) |
| 4 | v2 "correct" verb sentences include doubtful German (*begegnet*, *gefolgt*, *ausgekommen*, *abgekommen*) | **CONFIRMED** (in the review queue) | verb frames need **German-reviewer approval** (`reviewed_verb_frames.json`, empty, needs a named reviewer and date); unapproved verbs go to `review_queue` |
| 5 | the coverage gate trusts labels and counts duplicates | **CONFIRMED** (relabelled duplicates passed) | gate counts **unique prompts** and re-classifies sentences by content with the generator's own classifier (`sft_data.frame_family`, now the single owner, also used by the audit); any mismatch fails the gate |
| 6 | the rejection ledger does not reconcile | **CONFIRMED** | the nominative fallback is now an *event*; valency/review rejections carry their real cell; word-level skips are separate; `reconcile()` must be all zeros or the build raises |
| 7 | retrieval misses a capitalised noun at the start of a segment ("Haus: wie lautet die Mehrzahl?") | **CONFIRMED** (also in v1) | lowest-tier candidate when about German; ≥2 letters (the letter nouns *A*, *I* collide); Python + TS; 4 golden prompts |
| 8 | the C5 headline hides per-set changes and no-target false positives; some "targets" are English words | **CONFIRMED** | per-set table already in §4; the distractor rise on sets 1–3 and the *Letter*/*Go* false positives are stated there; target proxy limitation stated (*brave*) |
| 9 | a pack with no `grounding` meta silently switches to v2 in Python; the phone crashes | **CONFIRMED** | Python fallback is retrieval 1; the phone refuses such a pack with a clear error; test |
| 10 | the audit does not replay the registered void conditions; malformed judgments raise the wrong error; annotation `sample = -1` is accepted | **CONFIRMED** | `run_conditions` (16/16 controls, judge model, temperature 0.3) checked on all 5 sets × 2 systems; shape and range checks; tests |
| 11 | wording left uncorrected: README transfer claim; nb05 "expert"; erratum "all quoted English"; README reproduce command overwrites a tracked file | **CONFIRMED** | all fixed. Exact trap changes are now stated (*problème* and verb position improved, *actual* improved, *を* got worse); README uses `--out /tmp/…` |
| 12 | `--regrade` hard-link bypass; `assert` skipped under `-O`; `migrate` overwrites; Python/JS tokenise "Ⅻ", "²" differently | **CONFIRMED**; the tokeniser issue is pre-existing (same at HEAD) and **not fixed** (changing it would alter v1 behaviour) | `samefile` check, refuses existing outputs and the historical results folder; `RuntimeError` instead of `assert`; `migrate` refuses an existing output |

**Things the review found that my own tests missed:**
- In fixing #1, I accidentally deleted `ask()` and `score()` from the bench. ruff caught it, and the
  functions were restored and verified identical to HEAD. My test suite would not have caught it, so a
  test of `ask()` was added.
- The `max_facts` budget was covered by only 2 golden prompts. 3 were added; a planted `max_facts`
  defect now fails 6 of them.

**Limits that remain:** the reviewer could not judge German, did not see the MERLIN page, and ran no
inference. Its "needs a human expert" list is carried into §10.

## 12. Training runtime fidelity (found while closing the parity item)

**Diagnosis:**
- **Same input.** mlx and llama.cpp render the same prompt text and the **same token ids** for all 80
  parity prompts.
- **Confident disagreement.** At the first differing token, each runtime is confident in a different
  token. This is not tie-breaking noise.
- **A reference to settle it.** The user approved an ephemeral PyTorch environment
  (`uv run --no-project --with torch …`; `pyproject.toml` unchanged), which gave the transformers
  reference implementation in float32.

Base-model next-token log-probabilities against that reference (20 prompts of 436–1,080 tokens,
median 772, plus prefixes of 128/512/1,024 tokens). Re-measured 2026-11-29 with full provenance
(transformers 5.13.1 / torch 2.15.0, mlx-lm 0.32.2 / mlx 0.32.5, the effective `time_step_limit` read
from each loaded model, config and GGUF sha256) in `data/runtime_fidelity_2026-11-29/` (reduced copies:
`compare-logprobs` on them gives the identical result as on the 127 MB raw files, checked). Medians
are true medians (the 2026-11-28 table used the upper median, e.g. 3.215 instead of 3.121):

| runtime | top-1 = ref, full | median gap, full | @128 (top-1, median) | @512 | largest |
|---|---|---|---|---|---|
| mlx-lm 0.32.2 bf16, default clamp (0.001, 100) — the ft1 training runtime | 16/20 | 3.121 | 20/20, 0.303 | 13/19, 0.684 | 11.926 |
| mlx-lm 0.32.2 bf16, **model dir `-reftsl`** (config pins (0, ∞)): close to the reference, not identical (gap ≈ 2.4 × llama.cpp's) | 20/20 | 0.175 | 20/20, 0.065 | 18/19, 0.094 | 0.428 |
| llama.cpp `0cec84f99` (local checkout HEAD on 2026-11-29; not recorded inside the artefact), bf16 GGUF `ccfac513…` (evaluation runtime) | 20/20 | 0.073 | 20/20, 0.016 | 19/19, 0.021 | 0.374 |

From 2026-11-28 (`data/runtime_fidelity_base_2026-11-28.json`, summaries only, versions not recorded):
mlx-lm float32 with the default clamp 16/20, median 2.893 — precision is not the cause.

**Cause:**
- `config.json` does not set `time_step_limit`.
- transformers then uses (0.0, ∞), while mlx-lm's `ModelArgs` default is (0.001, 100.0).
- Setting the reference value in the loaded mlx model removes the divergence. Float32 does not, so
  this is an implementation difference, not precision.
- Upstream PR #936 ("granitemoehybrid rope_parameters and time_step_limit") was closed **unmerged**
  (checked 2026-11-29). mlx-lm 0.32.2 is the latest release, and `main` keeps the (0.001, 100.0)
  default (§13 (f)).

**Consequence:**
- 83 % of ft1 training examples are longer than 512 tokens (median 710), so ft1 was trained,
  validated and selected on a forward pass that differs from the evaluated model.
- The registered A/B result stands as measured (both systems ran on llama.cpp).
- This is a **candidate contributing cause**, untested until a corrected run, which is not authorised
  here.
- `train.py` now **refuses** to train when mlx-lm's effective clamp differs from the reference (exit
  3, with the fix), and a test checks it on the real config.
- Recorded in the erratum (item 6b), RUNS.md, the draft protocol (stage C gate) and notebook 04,
  section 5.

**Reproduce:**
```bash
S=llm-finetuning/scripts/export_parity.py; P=llm-finetuning/data/parity_prompts_dev.json; M=~/ibeto-data/models/granite-4.0-h-micro
uv run --no-project --with torch --with "transformers>=4.56" --with accelerate --with jinja2 python $S logprobs --runtime hf --model $M --prompts $P --lengths 128,512,1024 --out /tmp/hf.json
uv run --group ft python $S logprobs --runtime mlx [--float32 | --time-step-limit 0,inf] --model $M --prompts $P --lengths 128,512,1024 --out /tmp/mlx.json
uv run --group ft python $S logprobs --runtime llama --model $M --gguf ~/ibeto-data/ft/de/gguf/base-bf16.gguf --llama-server ~/llama.cpp/build/bin/llama-server --prompts $P --lengths 128,512,1024 --out /tmp/llama.json
uv run python $S compare-logprobs --reference /tmp/hf.json /tmp/mlx.json /tmp/llama.json
```
(The reference takes about 8 minutes on CPU for 62 positions.)

**Export path with the corrected config:**
- Checked by reading code and loading the config, not by running an export.
- mlx-lm `load_config` reads `[0.0, inf]` from the `-reftsl` dir, and `save_config` (json) writes it back as `Infinity`, so a fused model keeps it.
- llama.cpp's `convert_hf_to_gguf.py` does not read `time_step_limit` at all, and loads the config through Python json, which accepts `Infinity`.
- A real fuse → GGUF run remains to be done with the first adapter trained on `-reftsl`.

**Upstream issue** (decided to file, §13 (f); posting is blocked by the assistant's permissions, so the
final text with the `gh` command is in [UPSTREAM_ISSUE_mlx-lm.md](UPSTREAM_ISSUE_mlx-lm.md)). Earlier draft:
> *GraniteMoeHybrid: default `time_step_limit` (0.001, 100.0) differs from transformers (0.0, inf).*
> For `ibm-granite/granite-4.0-h-micro` (`config.json` sets no `time_step_limit`), mlx-lm 0.32.2
> builds the Mamba mixers with `time_step_limit = (0.001, 100.0)`; transformers'
> `GraniteMoeHybridConfig` defaults to `(0.0, inf)`. Next-token log-probs vs transformers (fp32):
> median max |Δlogp| over the reference top-5 is 3.1 nats on 436–1080-token prompts (16/20 top-1
> agreement); pinning `"time_step_limit": [0.0, Infinity]` in config.json gives 0.18 (20/20). LoRA fine-tuning with
> mlx-lm therefore trains a different forward pass than llama.cpp/transformers run. Suggested fix:
> default to `(0.0, float("inf"))` when the config omits it. Repro script available.

## 13. Decisions taken (2026-11-29, delegated by the developer)

The developer delegated decisions (a)–(h) of §10. Each is recorded with its reason so a reviewer can
overturn it.

| | decision | reason |
|---|---|---|
| (a) migrated pack | **not published yet.** A local copy exists for Stage B (`~/ibeto-data/packs/de.pack.v2.sqlite`, sha256 `275a33ca…39dd9`, from `pack-de-v1` `0f428e88…db2f`). Publish only if Stage B on the **new development set** `dev_de_b` (set 4 is in-sample for v2: it shares target words with the v2 development prompts) shows a positive v2 − v1 difference whose 95 % interval excludes 0, no older set gets worse by more than its interval, **and** a German speaker has spot-checked the facts v2 adds (the protocol's Stage B requires human checks) | releasing to the phone is deployment; the v2 evidence so far is retrieval recall on 20 constructed prompts, not answer quality |
| (b) language policy | **secondary** in ft2: `--language-policy reported`; compliance is reported as a secondary outcome, never part of the primary pass | the primary must stay comparable with the ft1 measurement; mixing response language into "correct" changes the construct |
| (c) coverage minima | **25 train / 3 valid per cell accepted** as provisional; revisited only before Stage C, not after seeing training results | a minimum needs to be fixed before the data it gates |
| (d) fixtures | **commit them** (`pack_golden_v2.{json,sqlite}`, 1,872,527 B) | the v2 parity tests cannot run without them; `pack_golden.sqlite` is already committed the same way |
| (e) llm-evaluation wording | **no change** | its badge already says "labels written by Claude acting as the domain expert, blind to the judge, *not yet audited by a human*" (`llm-evaluation/scripts/_nb.py:47`): the provenance is disclosed; a nine-notebook rebuild would add nothing |
| (f) upstream issue | **file it**. The review re-checked the claim; posting was then refused by the assistant's permission settings, so the ready text is in `UPSTREAM_ISSUE_mlx-lm.md` for a person to post. **Filed 2026-11-29 at the user's explicit request: [ml-explore/mlx-lm#2123](https://github.com/ml-explore/mlx-lm/issues/2123)** | upstream `main` (checked 2026-11-29) still defaults to (0.001, 100.0) in `mlx_lm/models/granitemoehybrid/config.py:53`; mlx-lm 0.32.2 is the latest release; the analogous Nemotron-H fix (PR #1026) was merged; PR #936 was closed **unmerged**; no open Granite issue; transformers 5.13.1 `configuration_granitemoehybrid.py:97` defaults to (0.0, inf) |
| (g) runtime fix | **model dir with an explicit config**: `train.py --reference-model-dir SRC DST` writes `time_step_limit: [0.0, Infinity]`, symlinks everything else, refuses to overwrite and re-checks through mlx-lm's `ModelArgs`. Built at `~/ibeto-data/models/granite-4.0-h-micro-reftsl`. Re-measured below | does not depend on an upstream release; weights stay byte-identical (symlinks) |
| (h) human review | **still needs a German speaker; I cannot be one.** Stage B can be *run* without one (retrieval only, base weights), but its protocol requires human checks of representative failures, so Stage B results stay development-grade (LLM judge, AI-authored controls) and cannot by themselves release v2 (see (a)). It also blocks Stage C (data v2 verb frames) and the confirmatory protocol (task-v2 validation, human primary) | substituting model judgement for the human gate would remove the only independent check on German correctness |

§10 item 4 (parity root cause): §12 explains the MLX/llama.cpp divergence on the **base** model by the
mlx-lm clamp. It was not re-measured on the adapter stages, so the selected-checkpoint disagreements
are *probably*, not demonstrably, the same cause.

## 14. Stage B: retrieval only, base model (2026-11-29, development-grade)

**What ran:**
- Base GGUF `granite-h-micro-base-q4km` (the same file as ft1's arm A). Settings as ft1: `--system app`, T 0.3, n 3.
- Three conditions:
  - pack-de-v1 (retrieval v1);
  - the locally migrated pack (retrieval v2);
  - `--oracle`: the v2 pack with the question's registered target words.
- Sets:
  - the new out-of-sample development set `dev_de_b` (56 questions, `scripts/dev_de_b.json`, built and checked by `scripts/make_dev_de_b.py`);
  - set 4, which is in-sample for v2;
  - sets 1–3 and the traps, as regression checks.
- Grading: llama-3.3-70b with `task-v2`, 21/21 controls on every file; set 4 and `dev_de_b` also graded with legacy-v1, 16/16 controls.
- Every file records `run_meta`: pack sha256 and retrieval version, oracle flag, system-prompt sha, n. It also stores the facts sent with **each** answer.
- Analysis: `scripts/analyse_stage_b.py` → `docs/research/data/stageB/summary.json`. It refuses files whose metadata contradicts their condition, and uses the registered paired estimator (normal approximation). UNPARSED counts as a failure.

**Rubric revision, not blind.** The first task-v2 attempts were rejected by the controls (19/21), so no
task-v2 grade with the earlier text exists.
- **What changed:**
  - The judge wrote `n/a` for FACTS, or for CORRECTION on sentence requests.
  - The rubric text now forbids both.
  - The parser accepts `n/a` only inside a FAIL; the parser cannot turn such a line into a pass.
- **Why it is not blind:**
  - The revision was made after the Stage B answers and the legacy-v1 grades of set 4 and `dev_de_b` had
    been seen.
  - It was fitted to the same 21 controls that then accepted it.
  - A wording change can move an LLM judge's verdicts in either direction.
- **Record:** old text, every control attempt and their misses are in
  `llm-finetuning/data/task_v2_revision_2026-11-29.md`.

**Results.**
- task-v2, strict scoring (UNPARSED = fail).
- Values are the question-level mean pass share, with Δ and its 95 % normal interval.

| set | n | v1 | v2 | oracle | v2 − v1 | oracle − v2 |
|---|---|---|---|---|---|---|
| `dev_de_b` (out of sample) | 56 | 0.518 | 0.577 | 0.565 | +0.060 [−0.029, +0.148] | −0.012 [−0.064, +0.041] |
| set 4 (in-sample for v2) | 112 | 0.560 | 0.676 | 0.685 | +0.116 [+0.045, +0.187] | +0.009 [−0.024, +0.042] |
| set 1 | 13 | 0.821 | 0.795 | | −0.026 [−0.276, +0.225] | |
| set 2 | 12 | 0.694 | 0.750 | | +0.056 [−0.018, +0.129] | |
| set 3 | 12 | 0.833 | 0.806 | | −0.028 [−0.082, +0.027] | |
| traps | 21 | 0.683 | 0.714 | | +0.032 [−0.103, +0.166] | |

**Sensitivity: written-verdict scoring.**
- **What it is:** an UNPARSED judgment takes the judge's own written VERDICT when the output holds exactly
  one.
- **When it was declared:** after the second review, i.e. after the outcomes were seen.
- **Why it matters:** most UNPARSED sentence judgments are `VERDICT=PASS … CORRECTION=n/a` on
  already-correct learner sentences that the answer correctly confirmed. Strict scoring counts those as
  failures, so it measures judge formatting there, not tutoring.
- **Results:**
  - `dev_de_b`: v1 0.560, v2 0.631, oracle 0.619; v2 − v1 +0.071 [−0.019, +0.162].
  - Set 4: 0.598 / 0.711 / 0.723; v2 − v1 +0.113 [+0.043, +0.183].

Legacy-v1 grades give the same pattern:
- `dev_de_b`: v2 − v1 +0.054 [−0.034, +0.141];
- set 4: +0.125 [+0.055, +0.195]. For comparison, ft1's fine-tune on set 4 was −0.015 [−0.111, +0.081].

By stratum (task-v2, v1 → v2 → oracle; strict | written-verdict):
- **Unquoted** (identical under both scorings):
  - `dev_de_b`: 0.571 → 0.738 → 0.738, so v2 − v1 is +0.167 [+0.002, +0.331] (n = 14, no
    multiplicity adjustment across 4 strata);
  - set 4: 0.452 → 0.774 → 0.798.
- **Learner sentences:**
  - `dev_de_b`: strict 0.286 → 0.357 → 0.262 | written 0.429 → 0.548 → 0.452;
  - set 4: strict 0.452 → 0.488 → 0.500 | written 0.607 → 0.631 → 0.655.
- **German-written and quoted:** small changes.

Retrieval recall on the new set (`docs/research/data/retrieval_v2_dev_2026-11-29.json`, v1 → v2):
- unquoted 1/14 → 13/14;
- sentence 4/14 → 12/14;
- German-written 11/14 → 14/14 (v1 missed *springen*, *regnen*, *scheitern*);
- quoted 14/14 under both.

Set 2's 12/12 → 11/12 is a metric artefact. v2 folds the form-of entry *brave* into its lemma *brav*, so the bare "inflection of brav" entry disappears; the *brav* facts are still sent. v2 also adds one irrelevant grammar note to that question.

**What this shows and does not show** (revised after the second independent review, §14a):
- **Unquoted words.** v2 repairs the failure the review targeted: v1 could not find words that were
  not in quotes. Recall goes from 1/14 to 13/14 out of sample, and set 4's unquoted stratum gains
  +0.32. Out of sample, the answer-level gain is +0.167 [+0.002, +0.331] on only 14 questions, so it is
  borderline, not established.
- **Overall.** On `dev_de_b` the gain is positive (+0.060 strict, +0.071 written) but the interval
  includes 0. With 56 questions a 6–7-point difference cannot be distinguished from none, so **release
  rule (a) is not met** and v2 stays unpublished. Set 4's significant +0.116 is optimistic, because set
  4 shaped v2.
- **Oracle.** There is no evidence that the oracle gains over v2, and possibly some harm:
  - the grounding differs from v2's on only 12 (`dev_de_b`) and 24 (set 4) questions;
  - on those 12, oracle − v2 is −0.111 [−0.313, +0.091].
  This is low leverage. It does not show *why* the remaining answers fail.
- **Learner sentences.** The strict-scoring figures (0.26–0.50) are depressed by the parser artefact
  above. Under written-verdict scoring, sentences are at 0.45–0.66, comparable to the other strata, with
  v2 − v1 of +0.12 on `dev_de_b` and +0.02 on set 4. The earlier claim that "learner-sentence correction
  is the remaining problem" is **withdrawn**; Stage B does not single out a stratum for Stage C.
- **Regressions.** No older set gets worse beyond its interval, but that check has almost no power (set 1:
  ±0.25 with 13 questions). Sampling alone at T 0.3 moves single questions by 2–3 of 3 (identical
  grounding: `gehen_aux_de` 3/3 → 1/3, `loeffel_de` 0/3 → 3/3; ungrounded `embarazada` 3/3 → 1/3).
- **Distractor class.** v2 matches common English words in English text case-insensitively to German
  nouns. It picks `go` → *Go* (the board game) in `v2_de` and `fahren_aux_de`, `house` in
  `rathaus_de`, `letter` in `lowercase_de`, and `term` in `b_u_termin` (inside `dev_de_b`). `v2_de`
  went from 3/3 to 0/3 ("Nein, nicht unbedingt."), but that drop is not attributed to *Go* without an
  ablation, given the sampling noise above. **Not fixed here:** a fix must be a general rule, ported to
  `mobile/src/pack.ts` with the goldens regenerated, and re-measured on a set v2 has not seen.
- **UNPARSED.** 12–22 of 168 or 336 judgments per condition. Most are PASS-with-n/a on correct
  sentences. Nearly all of the rest are FAIL lines that are failures under either scoring. The
  exceptions are one PASS-with-n/a on a wrong sentence in each `dev_de_b` condition, which the
  written-verdict sensitivity counts as a pass. The files are marked
  `invalid_for_confirmatory`.
- **Limits of `dev_de_b`:**
  - its disjointness checks match surface forms only;
  - the gender and plural facts inside sentence items, and the case references for *samt*, *gemäß*,
    *außerhalb*, *innerhalb*, *während*, are unchecked by a German speaker;
  - pack-checked references use the same pack that grounds the answers;
  - non-target words of set 4 occur in its prompts (*Baum*, *gestern*);
  - it was written by v2's designer after v2 existed: out of sample in its words, not in how it was
    built.
- **Development-grade only.** An LLM judge with AI-authored controls, no German human check, and one
  model family wrote the dev set, the rubric and the controls.

### 14a. Second independent review (fresh instance, 2026-11-29)

| # | finding | status | action |
|---|---|---|---|
| 1 | strict parser fails correct confirmations of correct sentences (PASS + CORRECTION=n/a); sentence conclusion wrong | CONFIRMED (6–13 per file, all `*_ok_*` items) | written-verdict sensitivity added to `analyse_stage_b.py`; conclusion withdrawn; rule to be fixed before the next use |
| 2 | rubric revision not blind; old text and control log unrecorded; one-sided relaxation | CONFIRMED | `data/task_v2_revision_2026-11-29.md`; §14 states it |
| 3 | unquoted out-of-sample gain borderline, no interval given | CONFIRMED (+0.167 [+0.002, +0.331]) | stated |
| 4 | "oracle adds nothing" overstated | CONFIRMED | reworded |
| 5 | regression check powerless; distractor class broader than *Go* | CONFIRMED (`pick_words`: go, house, letter, term) | stated; fix deferred |
| 6 | analysis gate misses wrong pack sha, missing grounding, rubric mismatch | CONFIRMED | gate added for all three, with tests |
| 7 | cosmetic: German recall 11/14; #936 wording; protocol language-policy row; "reproduces" → "close to"; llama.cpp commit unrecorded | CONFIRMED | fixed in the text; commit recorded as unverified |
| 8 | `dev_de_b` limits | CONFIRMED | listed above |

### 14b. Full-job independent review (fresh instance, `independent-review` skill, 2026-11-29)

**The review itself:**
- Scope: the whole diff 2415c92..a0141b7, against 14 numbered claims.
- Reviewer: same model (Claude) in a fresh context. It shares the author's blind spots; no external model or human was involved.
- Result: no claim invalidated. Every headline number was reproduced independently, among them the audit anchors, the ft1 estimate, the fidelity tables, Stage B's table and strata, and the token-length claim (83.1 % > 512).

| # | finding | verdict (author's own run) | action |
|---|---|---|---|
| 1 | coverage gate compared `status` with `kind` (two labels), did not check fact cells, accepted empty prompts | CONFIRMED (the reviewer's three plants pass the old gate) | status now read from the answer text; fact answers must state their fact kind; empty prompts rejected; the three plants are tests; the real build still has **0** mismatches |
| 2 | task-v2 parser: a valid PASS line plus "Actually FAIL", "VERDICT: FAIL", "Verdict=FAIL" or "…VERDICT=FAIL" in REASON parsed as PASS | CONFIRMED (all four) | exactly one non-empty line, exactly one VERDICT field (case-insensitive, `:` or `=`), no PASS whose reason says fail; tests. Re-parsing all **1,860** stored Stage B judgments changes **0** verdicts |
| 3 | Stage B analysis did not pin pack identities; legacy files accepted without a control record | CONFIRMED | `PACK_SHA` pins pack-de-v1 / v2; every graded file must show n/n controls; tests; `summary.json` unchanged |
| 4 | the v1-pack negative control of §5 is uninformative while no frame is approved | CONFIRMED (v2 build: all verb cells empty too) | stated in §5 |
| 5 | build numbers stale (3,397 / 374 / 73 at HEAD) | CONFIRMED | §5 updated, new build report |
| 6 | stale counts (1,413 not 1,407; tests 89 / 883 / 522); "the rest are FAIL lines" not exact | CONFIRMED | corrected in place with dated marks |
| 7 | Python vs TS retrieval differ on non-letter alphanumerics ("²", "Ⅻ"); v2 adds cases | CONFIRMED (throwaway jest probe: v1 1/3 differ, v2 3/3) | known exception for v1/v2; fixed in retrieval v3 by blanking Unicode No/Nl characters in both languages |
| 8 | `audit_ft1.py` writes into a tracked file by default | CONFIRMED (output byte-identical) | left as is (deterministic); noted |
| 9 | an available noise estimate was not used | CONFIRMED | below |

**Run-to-run noise (finding 9).**
- **What was compared:** Stage B's v1 condition on set 4, graded with legacy-v1, against ft1's arm A. Both use the same base GGUF, the same pack and nominally the same settings.
- **Result:** −0.012 [−0.053, +0.029]. 20 of 112 questions change, and 10 of them by at least 2 of 3 answers (SD of the differences 0.223).
- **Use:** a rough noise floor for single-question swings.
- **Caveat:** ft1 stored no grounding, so the two configurations cannot be proven identical.

**Pooling note (§4 vs §14).** The two recall headlines cover different question pools:
- "0.589 → 0.940 (168)" is the 2026-11-28 pool;
- "0.576 → 0.942 (224)" adds `dev_de_b`, and it pools in-sample questions (set 4, constructed prompts) with out-of-sample ones.

The out-of-sample figure is the `dev_de_b` rows alone.

## 15. Retrieval v3 and development set C (2026-11-29). Plan declared BEFORE set C is run

**v3 (the English-word distractor fix).**
- **Rule:** in English text, a lower-case word from `english_homographs` is not a target unless the message names it as a German word. A word is named when:
  - an article precedes it ("der, die or das kind");
  - a noun cue precedes it ("the noun hand");
  - it sits in a gender, plural or article frame ("gender is hand", "plural of ball");
  - or a meaning question follows ("does gift mean").
  A non-noun cue ("the verb go") never names a noun-only match.
- **The list:** `english_homographs` holds 561 words. They are written at least 20 times in the pack's English glosses, they are the lower-case form of a German noun, and they have no lower-case entry of their own. It is derived from pack-de-v1 by `build.english_homographs`, stored in `ibeto/packs/de_english_homographs.json`, and guarded by a test against a fresh derivation.
- **Unicode:** v3 blanks Unicode No/Nl characters (², Ⅻ) before tokenising, in Python and on the phone, which fixes review 3 finding #7.
- **Parameters:** `grounding_config("de", 2)` and `migrate --retrieval 2` still produce the v2 parameters byte for byte; a test checks this against the Stage B v2 pack.
- **Phone:** ported to `mobile/src/pack.ts`. The goldens were regenerated, and the v1 and v2 golden outputs are byte-identical to before; the new v3 golden adds 18 probe prompts. jest 1,422 pass.
- **Unicode probe on the real v3 pack:** 3/3 identical between Python and the phone; under v2 it was 0/3.
- **How it was designed:** only on spent prompts (sets 1–4, the traps, the v2 development prompts, `dev_de_b`) and on constructed homograph probes.
- **Retrieval, v2 → v3, on those spent questions:**
  - target recall is unchanged (208/224);
  - "other entries" fall from 0.30 to 0.28 overall: set 1 0.15 → 0, set 2 0.17 → 0.08, traps 0.25 → 0, `dev_de_b` unquoted 0.07 → 0;
  - every changed pick on the spent prompts removes a distractor (go, house, letter, term).
- **Frozen pack:** `~/ibeto-data/packs/de.pack.v3.sqlite`, sha256 `520e2f7bdaea83d684d66f00f4aed89d44398e3077abbe2f7eddfa0ffea564a3`, migrated from pack-de-v1. Freeze commit: the commit that adds this section.

**Development set C.**
- `scripts/dev_de_c.json`, 240 questions, sha256 `db47b819…49ede8`, built by `scripts/make_dev_de_c.py` with seed 20261129.
- It was committed sealed in `b53e56b`, before any v3 code existed, and is registered in the bench only by this freeze.
- Target words were sampled by rule from the pack's grammar notes and course vocabulary, excluding every earlier set, the development prompts and every ft1 token.
- Selection limits:
  - its English-token exclusion lower-cased the glosses, so German nouns cited in glosses were excluded too;
  - it removes German–English homographs by design, so v3's homograph risk is covered only by the probes above;
  - the sentence stratum is article errors in one nominative frame.
- No German human has checked its references.

**The plan, fixed before set C is run:**
1. **Conditions:**
   - base GGUF `granite-h-micro-base-q4km`, `--system app`, T 0.3, n 3, one run each;
   - v1 (pack-de-v1), v2 (`275a33ca…`), v3 (`520e2f7b…`).
2. **Grading:** llama-3.3-70b with task-v2, which must pass 21/21 controls on every file, plus legacy-v1, which must pass 16/16.
3. **Primary:** task-v2, strict scoring (UNPARSED = fail).
   - Contrasts: **v3 − v2** (the effect of the fix) and **v3 − v1** (the release candidate against the shipped behaviour).
   - Estimator: question-level paired mean with the registered normal interval (`audit.paired`).
4. **Secondary:**
   - written-verdict scoring;
   - legacy-v1;
   - per stratum;
   - v2 − v1, as a replication of Stage B on new words.
5. **Release rule (a), applied to v3:**
   - v3 − v1 > 0 with the 95 % interval excluding 0;
   - no stratum of set C, and no spent set re-run, worse than v1 by more than its interval;
   - **and** a German spot-check.

   The spot-check has not happened, so **v3 cannot be released on this run alone, whatever the result**.
6. **Prediction:** v3 − v2 is close to 0 on set C, because set C excludes homographs and its prompts were not built to contain distractors. v3 − v1 should resemble Stage B's v2 − v1 (+0.06 to +0.12).

## 16. Set C result (2026-11-29), read against the §15 plan

- **Run:**
  - generation and grading ran as declared in §15;
  - every file passed its control bar: task-v2 21/21 and legacy-v1 16/16 on all 14 newly graded files (6 in stageC, 8 v3 files in stageB) *(review 4: was "15")*;
  - set C is now **spent**.
- **Numbers:** `docs/research/data/stageC/summary.json` and `docs/research/data/stageB/summary.json`, from `scripts/analyse_stage_b.py`.
- **New output:** the analyser now also writes per-stratum paired contrasts (`by_stratum_contrasts`), which release rule (a) needs.
- **Status:** development-grade throughout. The judge is an LLM, the controls are AI-authored, and no German speaker has checked set C's references.

**First, what the run can and cannot measure.**
- On set C, v3 sends byte-identical facts to v2 on **all 240 questions**. Across the spent sets it differs on 5 questions *(review 4: was "3")*, each time by dropping exactly the distractor it was built to drop:
  - `b_u_termin` loses *Term*;
  - `fahren_aux_de` loses *Go*;
  - `lowercase_de` loses *Letter*;
  - heldout_de `rathaus_de` loses *House*;
  - heldout_de `v2_de` loses *Go*, and scores 0/3 → 2/3.

  So heldout_de's v3 − v2 is not pure A/A.
- So **v3 − v2 is not an estimate of the fix's effect.** It is an A/A measurement of regeneration noise. The judge is deterministic: 0 of 2,099 distinct (question, answer) pairs got more than one task-v2 verdict *(review 4)*. §15 predicted this ("set C excludes homographs").
- That noise is large at question level. With the same input, the score changes on:
  - 42/240 questions on set C;
  - 16/112 on heldout_de4;
  - 12/55 on `dev_de_b` *(review 4: was 12/56; one question's input differs)*.
- On heldout_de2 (12 questions) the registered normal interval for v3 − v2 excludes 0: −0.139 [−0.236, −0.042]. None of the changed scores is on the one question whose input differs. **Correction (review 4):** this was called "a false positive"; that is not established.
  - All 5 changes go down.
  - Pooled over spent-set questions with identical input, v3 − v2 is:
    - −0.049 [−0.083, −0.015] on the 109 small-set questions;
    - −0.023 [−0.044, −0.001] on 221 including heldout_de4.
    - (post hoc pooling)
  - The spent-set v1/v2 answers were generated in an earlier session than v3's. On set C, where all three conditions ran within minutes of each other, the A/A is −0.004.
  - Run files record no timestamp, runtime version or GGUF hash, so **cross-session drift is not excluded**. The difference is consistent with noise or with drift.

  Intervals on the small spent sets (heldout_de, heldout_de2, heldout_de3, traps) are not evidence either way.

**Primary (task-v2, strict), set C, n = 240 questions:**

| contrast | B − A | 95 % normal interval | questions whose facts differ |
|---|---|---|---|
| v3 − v2 | −0.004 | [−0.030, +0.021] | 0 |
| v3 − v1 | +0.131 | [+0.080, +0.181] | 166 |

Means: v1 0.560, v2 0.694, v3 0.690.

**Secondary:**
- **Written-verdict scoring:**
  - v3 − v1 +0.128 [+0.076, +0.179];
  - v3 − v2 −0.011 [−0.037, +0.015].
- **legacy-v1:**
  - v3 − v1 +0.122 [+0.072, +0.172];
  - v3 − v2 −0.017 [−0.042, +0.009].
- **v2 − v1 (replication of Stage B on new words):**
  - +0.135 [+0.082, +0.187] (task-v2), +0.139 [+0.088, +0.190] (legacy).
  - This is the first fresh set on which the v2 − v1 interval excludes 0. `dev_de_b` gave +0.060 [−0.029, +0.148], on 56 questions.
- **Strata, v3 − v1, task-v2 (60 questions each):**

  | stratum | v3 − v1 | 95 % interval |
  |---|---|---|
  | unquoted | +0.250 | [+0.143, +0.357] |
  | German-language | +0.233 | [+0.120, +0.347] |
  | sentence | +0.039 | [−0.070, +0.148] |
  | quoted | 0.000 | [−0.049, +0.049] |

  The gain sits in fact questions where retrieval changed: words not in quotes (facts differ on 55/60) and questions in German (60/60). Quoted words were already found by v1 (facts differ on 4/60). *(Review 4:)* on sentence questions retrieval changed on 47/60, and target recall went from 33 to 60, yet no gain is shown: +0.064 [−0.067, +0.195] on those 47.
- **Sentence levels depend on the scoring *(review 4)*:**
  - On the 20 already-correct sentence items, the judge mostly writes `VERDICT=PASS … CORRECTION=n/a`. Strict task-v2 makes that UNPARSED: 29, 32 and 27 of 60 judgments (v1, v2, v3). Every UNPARSED judgment on set C is of this kind.
  - Sentence-stratum means are 0.32 / 0.38 / 0.36 strict, and 0.48 / 0.56 / 0.51 under written-verdict scoring.
  - The contrasts are barely affected, because the counts are balanced across conditions.
  - This is the artefact already recorded in `data/task_v2_revision_2026-11-29.md`. Only 1 of the 21 controls covers it.

**Release rule (a) for v3:**
1. v3 − v1 > 0 with the interval excluding 0. **Met** on set C: +0.131 [+0.080, +0.181].
2. No set C stratum worse than v1 beyond its interval. **Met:** the lowest is quoted, at 0.000 [−0.049, +0.049].
3. No spent-set re-run worse than v1 beyond its interval. **Formally met, but uninformative** *(review 4: was "Met, narrowly")*: these sets are too small for their intervals to mean much (see above), and heldout_de3's interval is degenerate, [0, 0], on 12 questions.
   - heldout_de2 −0.083 [−0.169, +0.002];
   - heldout_de −0.077 [−0.245, +0.091];
   - the others are ≥ 0, including heldout_de4 at +0.119 [+0.048, +0.190].
4. German spot-check. **Not done.** So **v3 is not released.**

   **Correction (review 4):** parts 1–2 are met only through v2's change. Set C was built for v3: it drops every noun at the same threshold of 20 English uses as `english_homographs`, and 0 of its 240 targets are on the list. So set C could not detect v3-specific harm either: losing a lower-case German noun in English text (hand, kind, student, hotel, problem, name, …). The design direction also runs both ways. Set C was sealed before any v3 code existed, but v3's concept and threshold shaped set C. v3 stays a candidate only once **a graded homograph-target set** shows no loss against v2, in addition to the German spot-check.

**Prediction check:**
- "v3 − v2 close to 0": held, but trivially, since the inputs were identical.
- "v3 − v1 resembles +0.06 to +0.12": the direction held. The size, +0.131, is just above the stated range.

**What this does and does not show:**
- **Shown:** v2's retrieval change replicates on 240 new words, at development grade, on two rubrics.
- **Also shown:** v3 changes nothing on those words, and on the spent sets it only removes distractors.
- **Not shown:** that removing English-homograph distractors helps answers. **Nor** that v3 does not hurt answers whose target is a German noun written in lower case in English *(review 4)*. No evaluated question set contains enough such cases to measure it. Only the constructed probes (§15) exercise it.
- **Not shown:** anything about sentence correction. v3 does not target it, and v1, v2 and v3 are all low there (0.32–0.38).

## 16a. Review 4 (2026-11-29): Stage C, fresh same-model instance

- **Reviewer:** a fresh instance of the same model (Claude Opus 5.5), given the brief from the `independent-review` skill: claims and artefacts, not the author's reasoning. Read-only, with no LM Studio access.
- **What it recomputed:** every headline number, with its own code, exactly. It also regenerated the facts sent with HEAD `lookup.grounding`, with 0 mismatches, and re-parsed all 2,160 set C task-v2 judgments to the saved verdicts.
- **What it planted:** defects in the analyser gate.
- **Limit:** it shares the author's model, so it does not give uncorrelated blind spots.

Every finding was verified by the author by running code:

| # | finding | verdict | what was run / done |
|---|---|---|---|
| 1 | set C cannot test v3 in either direction (0/240 targets on the homograph list); rule (a) met only via v2 | CONFIRMED (count 0/240) | §16 corrected; graded homograph set now required before release |
| 2 | v3 ≠ v2 on 5 spent questions, not 3 | CONFIRMED (heldout_de: `rathaus_de`, `v2_de`) | §16 corrected |
| 3 | "false positive" asserted; pooled same-input v3 − v2 −0.049 [−0.083, −0.015] (n=109); cross-session drift not excluded | CONFIRMED (same numbers recomputed) | §16 reworded; rule part 3 labelled uninformative; runtime/GGUF identity in `run_meta` is open |
| 4 | strict scoring fails most judge passes on correct sentences (29/32/27 of 60) | CONFIRMED (same counts) | both scorings reported for the sentence stratum |
| 5 | sentence retrieval changed on 47/60 with no gain | CONFIRMED (47/60) | §16 strata text corrected |
| 6 | control gate accepted `5/5` or `0/0` on all conditions and a renamed task-v2 grade; graded answers not checked against generation | CONFIRMED (planted in tests) | analyser now requires `n/n` with n and controls hash from `controls_for(rubric)`, checks saved control verdicts, and compares answers and grounding with the raw generation file; the bench now saves each control verdict (`judge_control_verdicts`). Tests: `test_controls_must_be_the_rubrics_full_set`, `test_graded_answers_must_match_the_generation_file`. Real files still pass, and both summaries are byte-identical |
| 7 | 15 → 14 files; 12/56 → 12/55; the judge is deterministic (0/2,099), so the noise is regeneration; heldout_de3 interval degenerate | CONFIRMED | §16 corrected |

**Still open:**
- The 21/21 and 16/16 control results of *these* files cannot be recomputed, because the control outputs were not saved then. Files graded from now on save them.
- `run_meta` does not record the runtime version or the GGUF hashes.
- Human items:
  - a German review of set C references, the task-v2 controls (CORRECTION on already-correct sentences) and v1/v2/v3 answer pairs;
  - how common lower-case homograph targets are among learners.

**Result:** done except the open items above. No headline number moved. The release reading narrowed: set C supports v2's retrieval change; it does not test v3.

## 17. Release-rule change and German check (2026-11-29)

**Rule change, by the user's decision of 2026-11-29.**
- No human German reviewer is available. The user decided that the German check in release rule (a) is done by the assistant, Claude (Opus 5.5).
- This is a dated change to the rule declared in §15. It is not a reinterpretation of it.
- The record names the reviewer, and notes that it wrote the references and controls it checks.

**Result** (`data/german_review_2026-11-29.md`):
- **Set C references:**
  - 234 of 240 are correct;
  - 1 is wrong: `c_s_gebrüder_ok_article`, because *Gebrüder* is plural only;
  - 5 reject a valid alternative (erschrecken, zuziehen, Fanatiker, Hosenträger, Lebkuchen).

  Without those 6, v3 − v1 = +0.127 [+0.075, +0.178] and v2 − v1 = +0.134 [+0.081, +0.187]. No conclusion changes.
- **task-v2 controls:** 20 of 21 are labelled correctly. #18 is labelled FAIL but is a PASS by the rubric's own text.
- **30 sampled judgments:**
  - I agree with every PASS/FAIL the judge gave (26/26);
  - all 4 UNPARSED should be PASS;
  - so written-verdict scoring agrees 30/30 and strict scoring 26/30.
- **Rubric gap:** a right fact stated in wrong German passes ("Der Grammatische Geschlecht").
- The frozen set and controls are not edited; the corrections are errata for their next versions.

**Status of v3 under rule (a):**
- parts 1–2 are met through v2's change (§16);
- part 3 is uninformative;
- the German check is done (above);
- the graded homograph-target set required in §16 is **still missing**.

So v3 is not yet released. v2's retrieval change is supported by set C and passed the German check.

## 18. Development set H: v3's homograph risk. Plan declared BEFORE set H is run (2026-11-29)

**Why:** review 4 (finding 1) showed set C cannot test v3. v3's only change is that a lower-case English homograph in English text is skipped unless it is named. Its only risk is losing a German noun the learner did mean.

**The set** (`scripts/dev_de_h.json`, built by `scripts/make_dev_de_h.py`, seed 20261130):
- 120 questions, one noun each.
- The frame is the 561-word homograph list under set C's noun rules. Excluded: the words of every earlier evaluation set and development prompt.
- ft1 tokens are **not** excluded, so set H is base-model only. It is kept out of the SFT held-out list and can never evaluate a model trained on ft1 data.
- **Selection** (all before any set H answer existed):
  - Claude, as the German reviewer (§17), labelled which frame nouns a learner could plausibly ask about as German.
  - Only cognates are kept: the noun's first sense contains the English word itself, matched case-sensitively.
  - A second reviewer pass removed *Page* (false friend) and four nouns whose plural the pack gives wrongly or German hardly uses (*Variable*, *Stress*, *Moral*, *Sand*).
  - The rule was revised once after reading the first build's list, which had false friends such as *Lake* = brine and *Bank* = bench.
  - None of this can favour v2 or v3: v3's rule depends on the word's position, never on which listed word it is.
- **Strata,** 60 questions each, 30 gender + 30 plural:
  - **named:** a noun cue, an article, or a gender/plural frame, which v3 accepts;
  - **unnamed:** ordinary phrasings such as "Is problem der, die or das in German?", "Is hotel masculine, feminine or neuter in German?" and "show plural in German?".
- **References:** the German reviewer checked all 120.

**Known before the run, from the code** (checked on the spent words hand, kind and name, not on set H):
- v2 retrieves the target in all 12 templates;
- v3 retrieves it in the 6 named templates only.

So on the unnamed stratum v3 sends no facts for the target, by construction. This run measures what that costs in answers.

**The plan:**
1. **Conditions:**
   - base GGUF `granite-h-micro-base-q4km`, `--system app`, T 0.3, n 3, one run each;
   - v1, v2 and v3 packs (`0f428e88…`, `275a33ca…`, `520e2f7b…`).
2. **Grading:**
   - task-v2, which must pass 21/21 controls, with the control verdicts now saved;
   - legacy-v1, which must pass 16/16.
3. **Primary:** task-v2 strict, **v3 − v2**:
   - on all 120 questions;
   - on the unnamed stratum (60).
4. **Secondary:**
   - v3 − v2 on the named stratum, which is an in-run A/A check, since the input is expected identical;
   - written-verdict scoring and legacy-v1;
   - v2 − v1 and v3 − v1;
   - the per-question facts actually sent.
5. **Release rule for v3** (non-inferiority against v2, the candidate it would replace):
   - the 95 % lower bound of v3 − v2 on all 120 is ≥ −0.05;
   - **and** v3 − v2 on the unnamed stratum is ≥ −0.05.

   If the rule is not met:
   - v3 is not released;
   - v2 stays the release candidate;
   - v3's skip rule must be redesigned on spent material and tested on a fresh set.
6. **Prediction:**
   - named: v3 − v2 ≈ 0;
   - unnamed: v3 − v2 clearly negative, somewhere between −0.10 and −0.30;
   - so v3 fails the rule.

   The base model may know common cognates (Hotel, Problem) without facts, which would shrink the loss.

## 19. Set H result (2026-11-30), read against the §18 plan

**Run:** as planned in §18.
- Generation and grading ran 2026-11-30 01:59–03:04 UTC. All six graded files agree with their controls: task-v2 21/21 and legacy-v1 16/16, with the control verdicts saved.
- Artefacts are in `docs/research/data/stageH/`; the analysis is `summary.json` (`scripts/analyse_stage_b.py --dir docs/research/data/stageH`).
- Development-grade: LLM judge, one run per condition. All three task-v2 files carry `invalid_for_confirmatory: true` (they contain UNPARSED judgments).
- Model identity rests on names only (`granite-h-micro-base-q4km`, judge `llama-3.3-70b-instruct`): no GGUF sha256 is recorded in `run_meta`.

**Primary (task-v2 strict, paired normal interval over questions):**

The intervals are question-level and conditional on the 6 templates per stratum (10 nouns each). Treating templates as clusters (a sensitivity check added after review, not in the plan) widens the lower bounds to −0.503 (all) and −0.767 (unnamed). The decision does not change.

| | n | v1 | v2 | v3 | v3 − v2 [95 %] | rule |
|---|---|---|---|---|---|---|
| all | 120 | 0.419 | 0.878 | 0.572 | **−0.306 [−0.385, −0.226]** | lower bound ≥ −0.05: **not met** |
| unnamed | 60 | 0.272 | 0.889 | 0.272 | **−0.617 [−0.727, −0.506]** | ≥ −0.05: **not met** |
| named | 60 | 0.567 | 0.867 | 0.872 | +0.006 [−0.013, +0.025] | A/A check |

**Secondary:**
- **Facts sent** (per answer, read from the saved grounding):
  - **v2:** the target noun's entry is sent in 120/120 questions.
  - **v3, named:** identical to v2 in 60/60, so the named stratum is a true A/A comparison.
  - **v3, unnamed:** the target is sent in 0/60. Its grounding is identical to v1's in 60/60: nothing in 36, and only material other than the target in 24.
- **Same input, different score:** on the named stratum v3 and v2 differ by +0.006 with identical input, consistent with the Stage C A/A observation.
- **Legacy-v1:**
  - v3 − v2 is −0.286 [−0.365, −0.207] on all 120;
  - −0.583 [−0.699, −0.468] on the unnamed stratum.
- **Written-verdict scoring:** v3 − v2 is −0.306 [−0.385, −0.226], identical to strict scoring. None of the 38 UNPARSED task-v2 judgments (v1 14, v2 9, v3 15) becomes a PASS.
- **v2 − v1:** +0.458 [+0.374, +0.543].
- **v3 − v1:**
  - +0.153 [+0.083, +0.223] overall;
  - unnamed −0.000 [−0.054, +0.054].

**Against the prediction:**
- **Named ≈ 0:** confirmed.
- **"v3 fails the rule":** confirmed.
- **Unnamed loss "between −0.10 and −0.30":** wrong, and the miss runs against v3. The loss is −0.617.
  - The hedge that the base model copes with common cognates without facts did not hold on the unnamed phrasings: with no facts, v3 scores exactly what v1 scores (0.272).
  - This is not simply missing knowledge. With mostly no facts, v1 scores 0.567 on the named phrasings and 0.272 on the unnamed ones. *Hotel* (named) scores 3/3 with no facts. 47 of v3's 131 unnamed failures are judged TASK=no / FACTS=yes, i.e. non-answers such as "Die Probleme sind im Plural" for the plural of *Problem*. Without facts, the base model often does not answer the question asked on these phrasings, or answers it wrongly.

**Decision (per the §18 rule):**
- **v3 is not released.** v2 stays the release candidate.
- **The scientific statement:** on set H, v3's homograph skip removed the target noun's facts on all six unnamed templates tested. That cost about 0.6 of the score on those questions, and v3 then did no better than v1. (The named/unnamed split is defined by what v3 accepts, so "the target is skipped" is true by construction; the size of the loss is the finding.) The all-120 figure, −0.306, averages a designed 50/50 mix of named and unnamed phrasings; it does not estimate the effect on real learner traffic.
- **Redesign:**
  - **Constraint:** v3's skip rule can only be redesigned on spent material (sets A–C, H). Any new rule needs a fresh set.
  - **Status:** set H is now spent for retrieval decisions.
  - **Rule-text candidates:** accept a following *der/die/das*, *masculine/feminine/neuter* or *plural*, and "in German".
  - **Alternative:** drop the skip and handle the English-word distractor some other way.

### 19a. Independent review of §19 (2026-11-30)

A fresh instance (no access to the author's reasoning) checked §19 against the saved files, read-only. It recomputed every mean, difference and interval with its own code, reproduced `summary.json` byte for byte, and confirmed the hashes and that §18 was committed before any output existed. The author verified each finding by running code:

| | Finding | Verdict | Action |
|---|---|---|---|
| A | The analyser skipped the control-verdict and generation-file checks when the record was absent, and never compared model, temperature, n, system prompt or judge across conditions. Six planted defects passed silently. | CONFIRMED (code read; all six re-planted) | `analyse_stage_b.py`: sets graded after review 4 must carry both; the six run fields must be identical across conditions. All six planted defects are now rejected; stages B, C and H summaries reproduce byte for byte; two regression tests added. |
| B | "Knowledge is poor, even *Problem* or *Hotel*" is contradicted: *Hotel* is named and scores 3/3 with no facts; *Problem* fails as a non-answer. | CONFIRMED (47/131 TASK=no, FACTS=yes) | Sentence replaced. |
| C | Intervals ignore clustering by template (6 per stratum). | CONFIRMED (cluster lower bounds −0.503 and −0.767; unnamed per-template loss 0.43–0.93) | Caveat added; "whenever" limited to the six templates. |
| D | The all-120 figure depends on the 50/50 design mix. | CONFIRMED | Stated. |
| E | No model file hash is recorded. | CONFIRMED | Stated. Next runs: record the GGUF sha256 in `run_meta`. |
| F | `invalid_for_confirmatory` not mentioned. | CONFIRMED (true in all three task-v2 files) | Stated. |
| G | The task-v2 control gate requires agreeing with mislabelled control #18 (§17). | CONFIRMED (known) | Stays on the controls errata list for the next rubric version. |
| H | UNPARSED judgments look like parser strictness. | CONFIRMED: all 38 say `CORRECTION=no` on a non-sentence question, where the rubric requires `n/a`. The parser follows the rubric; the judge breaks it. All 38 are FAIL either way. | None now; next rubric version may map CORRECTION=no on non-sentence tasks to n/a, declared before use. |

Not checkable from the artefacts: run-to-run stability (one run per condition) and whether the judge's verdicts are right. The decision stands: v3 is not released; v2 stays the release candidate.

## 20. Simulator run of the app with the v2 pack (2026-11-30)

**What ran:** the mobile app (debug build) on the Android emulator `ibeto_pixel8` (API 36) and the iOS Simulator (iPhone 17, iOS 27.2), fully offline. The model is Granite 4.0 H Micro Q4_K_M from the local file. The pack is `de.pack.v2.sqlite` (sha256 275a33ca…), copied in by hand. Nothing was downloaded or published. Six fixed questions, one fresh app start each, answers read by Claude as German reviewer. Screenshots: `docs/research/data/sim_2026-11-30/`. This is a smoke test (n = 1 per question), not an evaluation.

| # | Question | Answer (abridged) | Facts sent (v2) | Verdict |
|---|---|---|---|---|
| 1 | Is hotel der, die or das in German? | "das Hotel", neuter | Hotel, n (das) | correct |
| 2 | Plural of the German noun Problem? | "Das Problem wird zu den Problemen." | plural: Probleme | **wrong**: gives the dative plural; the fact was sent and ignored |
| 3 | Correct my sentence: Ich habe gestern nach Berlin gefahren. | "Your sentence is correct!" | fahren, "Perfekt auxiliary: haben or sein" | **wrong**: needs *bin … gefahren*; the pack's auxiliary fact is ambiguous (§ data-v2 verb-auxiliary gap) |
| 4 | Why is the German word Kind feminine? | accepts the premise, invents a reason | Kind, n (das) | **wrong**: false premise accepted against the sent fact |
| 5 | What does bekommen mean? | "to get / to obtain" | **none** | correct, ungrounded |
| 6 | How do you say I am hungry in German? | "Ich habe Hunger." | none | correct |

**Findings:**
- **Works end to end** on both platforms: the model loads from app storage, the pack opens, grounding is sent, answers stream. Load 2–9 s, about 28–30 tok/s on the emulator. Both figures run on the Mac's CPU, so they say nothing about a phone.
- **Fixed:** the header showed the catalogue name "German pack v1" whatever pack was installed. It now also shows the installed pack's retrieval version (`src/pack.ts` `retrieval()`, jest test).
- **Model ignores correct facts** (Q2, Q4). Retrieval was right; the 3-B model did not use it. This is the case the fine-tuning track exists for.
- **Retrieval gap** (Q5): v2 sends nothing for an unquoted single German word in an English question ("What does bekommen mean?") or in a German one ("Was bedeutet bekommen?"); it does for `"bekommen"` or "… in German?". Not changed: any retrieval change needs evaluation on a fresh set.
- **Data gap** (Q3): "haben or sein" does not let the model correct a wrong auxiliary; this is open item 3 (verb-auxiliary source).
- **Pack noise:** the grammar note attached to Q2 is unrelated example text (a wolf's memoir).
- **iOS:** launch, model load and chat screen verified; no question was typed on iOS (no UI automation tool installed). The Android run covers the same JS code.

**Not ready to deliver:** 3/6 wrong on basic tutoring questions, two of them with the correct fact in hand. Delivery also still needs the product thresholds, a real-phone measurement, and the user's decision on publishing `pack-de-v2`.

### 20a. Independent review of §20 and fix experiment (2026-11-30)

**Reviewer:** fresh instance of the same model (Claude Opus 5.5), `independent-review` skill; same-model, fresh context, so its blind spots are not independent of the author's. Frozen inputs: pack `275a33ca…`, phone GGUF `2516a6a9…`, `mobile/src/{llm,pack}.ts`, `assistant.md`, screenshots, at HEAD 5d716e5.

**Findings, verified by the author by running code:**

| # | Finding | Verdict | Evidence |
|---|---|---|---|
| F1 | The phone GGUF (`2516a6a9…`, lmstudio-community) is not the benchmark GGUF (`bcc78b9b…`, `ibeto-ft/granite-h-micro-base-q4km`): same base, quantised separately | CONFIRMED as fact; **not a cause**: with the same inputs, both give the same counts (Q2 7/10, Q3 0/10, Q4 2/10) | `shasum`; fix experiment below |
| F2 | The Q3/Q4 failures were already in saved desktop results (`haus_fem_de` accepts the premise 3/3; `fahren_aux_de` "haben" 3/3) | CONFIRMED | `stageB/v2_heldout_de{2,3}.json` |
| F3 | Q2 may be phone-only (set H `h_u_problem_plural` correct 3/3 with the same facts) | **REFUTED** as phone-only: the exact phone input on the desktop gives "den Problemen" 3/10 with the phone GGUF and 3/10 with the benchmark GGUF. Set H's prompts differ in wording and end in "One sentence." (F4) | fix experiment |
| F4 | Benchmark prompts end in "One sentence." with max_tokens 160; the app sends raw text with n_predict 512 | CONFIRMED (code reading) | `bench_correctness.py:603`, `llm.ts:98` |
| F5 | Sampler settings other than temperature are not pinned on either side | CONFIRMED; pinned to llama.rn defaults (top_k 40, top_p 0.95, min_p 0.05, repeat 1.0) in the fix experiment | `exp.py` |
| F6 | Q4 grounding also carries a noisy dative/accusative grammar note (1,446 chars, not just "Kind, n (das)") | CONFIRMED (recomputed 1,446); removing it does not fix Q4 (1/10) | fix experiment |
| F7 | The simulator driver marks unsent questions "finished" (first Q4 and Q5 screenshots are identical and empty, `7ad0595b`); Q3–Q5 in the repo are retry shots | CONFIRMED | `/tmp/ibeto-sim/` hashes, `drive.py:31` |
| F8 | `ios_ready.png` shows the pre-fix header, so iOS ran an older JS bundle | UNRESOLVED (not re-checked) | — |
| F9 | Device-side facts string and op-sqlite FTS ranking never observed | UNRESOLVED | — |
| F10 | "Unquoted single German word" is too broad; the actual gap is "What does X mean?" / short German "Was bedeutet X?" | UNRESOLVED (not re-run) | — |
| F11 | Set H judge penalises terse correct answers (7 items) | UNRESOLVED (not re-run) | — |

**Fix experiment** (`docs/research/data/sim_2026-11-30/fix_experiment/`, `exp.py` / `exp_ft1.py`, outputs `out.json` / `out_ft1.json`). Inputs: the exact phone input (app system prompt + `\n\n` + v2 facts from `ibeto.packs.lookup.grounding`, raw user text), LM Studio, temperature 0.3, llama.rn sampler defaults, max_tokens 512, seeds 0–9. Each count is n = 10 at one temperature, scored automatically (Q2: "Probleme" and not "Problemen"; Q3: "bin … gefahren"; Q4: says neuter/not feminine). These are development numbers; small-count differences (for example 7/10 vs 10/10) are not significant.

| Arm | Q2 | Q3 | Q4 |
|---|---|---|---|
| phone GGUF, as in app | 7/10 | 0/10 | 2/10 |
| benchmark GGUF, as in app | 7/10 | 0/10 | 2/10 |
| phone, grammar note removed | 10/10 | 0/10 | 1/10 |
| phone, + "check the question against the facts" rule | 4/10 | 0/10 | 3/10 |
| phone, no note + rule | 8/10 | 0/10 | 0/10 |
| phone, unambiguous "sein (motion…)" auxiliary fact | — | 1/10 (answer in French) | — |
| phone, sein fact + no note + rule | — | 0/10 | — |
| ft1 GGUF, as in app | 10/10 | 0/10 | 10/10 |
| ft1, grammar note removed | 10/10 | 0/10 | 10/10 |

**Reading (development-grade, n = 10):**
- **Prompt instructions do not fix this model.** A "check the facts" rule did not help Q4 (3/10) and made Q2 worse (4/10).
- **False premise (Q4): the fine-tuning track fixes it on these inputs:** ft1 got 10/10, the base model 2/10. ft1 failed its registered success criterion (`ERRATUM_2026-11-28.md` item 8), so this shows the method works, not that ft1 is ready to ship.
- **Q2:** the unrelated grammar note probably causes the dative-plural answer (no note: 10/10, with note: 7/10). This is weak evidence at n = 10.
- **Q3 (sentence correction with a wrong auxiliary): nothing tested fixes it.** Not the data fix, not the prompt rule, not ft1 (0/10 each). The model says "correct" to a wrong sentence even when the facts say *sein*. Two things are needed: a sentence-correction training target, and sense-specific auxiliary data from a registered source with a human check.
- **Quantisation (F1) is ruled out** as a cause of these three failures.

**Fixes proposed (none applied; retrieval changes need a fresh set, §19):**
1. Only send a grammar note if it mentions the target lemma (or raise `note_min_score`). Check on a fresh set.
2. Add false-premise and sentence-correction items, including wrong auxiliaries, to the next fine-tune (ft2) data, and evaluate on the phone's GGUF.
3. Add sense-specific Perfekt auxiliary data from a registered open source, with a human German check.
4. Extend retrieval to "What does X mean?" / "Was bedeutet X?" (F10). Check on a fresh set.
5. Process: record the GGUF sha256 in run_meta, pin the full sampler set in `llm.ts` and the benchmark, add a no-suffix app-text variant to the benchmark, fix the driver's "finished" gate (needs a user bubble and a non-empty reply), and add a debug view of the facts string and its sha.

**Human-only items:** native-speaker check of the verdicts and of any auxiliary data, and whether flattened Grimm Grammar tables are fit to send as "verified facts".

**Follow-up (2026-11-30): code-decided verdict (proposal from Gemini), `exp_verdict.py` → `out_verdict.json`.** Same phone GGUF, inputs and scoring as above. The verdict sentence (e.g. "Checked by iBeto: the question's premise is wrong. Kind is … neuter") was **written by hand**, i.e. an oracle. No code produces it yet.

| Arm | Q2 | Q3 | Q4 |
|---|---|---|---|
| app as is, temperature 0 | 0/3 | 0/3 | 0/3 |
| app prompt + facts (no note) + verdict, t 0.3 | 9/10 | 9/10 | 10/10 |
| app prompt + facts (no note) + verdict, t 0 | 3/3 | 3/3 | 3/3 |
| one-line tutor prompt + verdict, t 0.3 | 10/10 | 10/10 | 10/10 |
| one-line tutor prompt + verdict, t 0 | 3/3 | 3/3 | 3/3 |

**Reading:**
- **Temperature 0 does not fix anything:** greedy decoding gives the wrong answer on all three questions.
- **Given a correct verdict, the 3-B model relays it 9–10/10,** including Q3, which nothing else fixed.
- **What this does not show:** whether app code can produce correct verdicts. The automatic scoring checks only the verdict, not the explanations. These still contain errors on inspection: "Kind … childhood", an invented "-ind ending" reason, "You're correct that…", markdown, and a French word.
- **The open problem moves to verdict code.** Gender and plural premises are dictionary lookups in the pack. Choosing the auxiliary needs the verb's sense or a direct-object check (*ich habe das Auto gefahren* is correct), plus auxiliary data from a registered source.

**Second reviewer report and correction (2026-11-30).** A second fresh-instance reviewer, launched with the frozen brief, reported 451 generations (`/tmp/rev/results.jsonl`, not copied to the repo). Its runs were interrupted twice by the author's `lms unload --all`. Its runner reloaded the model, but those runs were not independent of the author's activity. The author re-ran its key rows with new held-out items (`exp_check2.py` → `out_check2.json`; phone GGUF, n = 10, temperature 0.3, same sampler):

| Item | No facts | Clear auxiliary, no notes | Gender as "NEUTER (das X); it is not masculine or feminine" | Both + no notes |
|---|---|---|---|---|
| Q1 Hotel | 7/10 | 10/10 | 10/10 | 10/10 |
| Q2 Problem plural | 10/10 | 10/10 | 5/10 | 10/10 |
| Q3 habe … nach Berlin gefahren | 9/10 | 3/10 (5/10 mention *sein*) | 0/10 | 3/10 |
| Q3b (new) wir haben … nach Wien gefahren | 7/10 | 4/10 | 2/10 | 6/10 |
| Q3c (new, sentence already correct) ich habe das Auto … gefahren → "correct" | 1/10 | 0/10 | 9/10 | 0/10 |
| Q4 Kind feminine? | 1/10 | 1/10 | 10/10 | 10/10 |
| Q4b (new) Mädchen feminine? | 0/10 | 0/10 | 6/10 | 10/10 |
| Q4c (new) Haus masculine? | 0/10 | 4/10 | 10/10 | 10/10 |

**Corrections to the reading above:**
- **"Q4 needs fine-tuning" is wrong.** Writing out the gender with an explicit contrast fixes Q4 (10/10) and two new nouns (6–10/10) in the base model, with no fine-tune. Notes are noise: with notes kept, Q2 drops to 5/10.
- **"Q3: nothing tested fixes it" stands, for a different reason than the reviewer gave.** The reviewer's "no facts 9/10" and "clear auxiliary 10/10" do not hold up:
  - With no facts, the model says a correct sentence is wrong 9/10 times (Q3c). It flags a mistake whatever the input.
  - With a fact that does not contain the answer sentence, it gets 3/10. The reviewer's 10/10 used a fact whose example was the answer.
  - The model does not check sentences: depending on the prompt it accepts everything or flags everything. Sentence correction needs a code-decided verdict (follow-up above) or training.
- **Scoring:** automatic regexes, spot-read. Q3c was scored strictly: any "mistake/almost/should" counts as wrong. The new items were written by the author after seeing results: development-grade, not a release test.

## 21. Facts style 2 and development set F. Plan declared BEFORE set F is run (2026-11-30)

**Change under test (facts style 2):** the fact block writes gender with an explicit contrast, e.g. `Kind — noun, gender: NEUTER (das Kind); it is not masculine or feminine` instead of `Kind — noun, n (das)`, and sends no grammar notes (`note_k` 0). It is designed from §20a.
- **Owner:** `ibeto/packs/lookup.py`.
  - `FACTS_V2`, `_gender`, and the `note_k <= 0` guard: before this change, `note_k` 0 still returned up to 3 notes.
  - Phone port in `mobile/src/pack.ts`; the header shows "facts v2".
- **Opt-in per pack:** `migrate --retrieval 2 --facts 2` and `build.grounding_config(facts=2)`. Packs without the `facts` key are unchanged: the v1, v2 and v3 golden JSONs regenerate byte-identical.
- **Parity:** new golden `pack_golden_v2f2` (jest 1957/1957, pytest 101/101). Two planted defects in `pack.ts` were caught (296 and 387 failures).
- **Candidate pack:** `~/ibeto-data/packs/de.pack.v2f2.sqlite`, sha256 `3f559a71…1593`, from v2 `275a33ca…`. Only `facts` and `note_k` changed.

**Set F** (`scripts/dev_de_f.json`, sha256 `8489666c05f4076f…`, built by `scripts/make_dev_de_f.py`, seed 20261201):
- **Size and frame:** 120 questions, one capitalised noun each, from set C's noun frame. Excluded: every earlier set and development prompt, plus the 13 nouns the §20a experiment was designed or probed on.
- **Strata:**
  - **premise**, 60: a wrong gender is asserted, e.g. "Why is the German word Flug feminine?", alternating between the two wrong genders;
  - **gender**, 30;
  - **plural**, 30.
- **No " One sentence." suffix,** as in the app (§20 review, F4).
- **Base-model only:** ft1 tokens are not excluded, so set F is kept out of the SFT held-out list (`make_sft_data.heldout`).
- **German review** (Claude, §17), on two draws before any answer:
  - removed Allerheiligen (used without an article), the hardly used plurals Paniken, Toleranzen and Unabhängigkeiten, and Magen (two accepted plurals);
  - removals are applied after the seeded shuffle;
  - all 120 references were checked.

**The plan:**
1. **Conditions:**
   - **model:** the phone GGUF `ibm/granite-4-h-micro` = lmstudio-community `granite-4.0-h-micro-Q4_K_M.gguf`, sha256 `2516a6a9…`. This is the file the app ships (§20 review, F1), so it is not comparable with set H's model.
   - **settings:** `--system app`, T 0.3, n 3, bench max_tokens 160, LM Studio's default sampler settings (F5: not pinned).
   - **packs:** v2 (`275a33ca…`) and f2 (`3f559a71…`).
2. **Sets:**
   - set F, primary;
   - `heldout_de2`, `heldout_de3`, `heldout_de4`, secondary: spent sets with grammar-concept questions, where removing notes may cost.
3. **Grading and analysis:**
   - task-v2, which must pass 21/21 controls with saved control verdicts;
   - legacy-v1, 16/16, secondary;
   - analysed with `scripts/analyse_stage_b.py`, condition `f2`, contrast f2 − v2. The analyser checks the pack sha and facts style per file.
4. **Primary:** task-v2 strict, f2 − v2, question-level paired estimate with 95 % interval, on:
   - the premise stratum;
   - all 120.
5. **Release rule for facts style 2:**
   - **(a)** premise stratum: the 95 % lower bound of f2 − v2 is > 0;
   - **(b)** gender + plural strata together (60): the 95 % lower bound of f2 − v2 is ≥ −0.05, and each of the two strata's point estimate is ≥ −0.05;
   - **(c)** no secondary set has an f2 − v2 interval entirely below 0.

   If (a) fails, style 2 is not released. If (b) or (c) fails, notes come back first (gender contrast alone) and are tested on a fresh set.
6. **Prediction:**
   - premise: v2 0.15–0.35, f2 0.70–0.95, so f2 − v2 between +0.40 and +0.70;
   - gender and plural: f2 − v2 within ±0.05, with plural possibly slightly positive since off-topic notes are gone;
   - secondary: no set worse beyond its interval, though heldout_de2 or heldout_de3 grammar-concept items may lose a little.
7. **What this cannot show:**
   - sentence correction (Q3), which style 2 does not address (§20a);
   - phone sampler and runtime (llama.rn), since the run uses LM Studio;
   - human German judgment of the answers.

## 22. Code-decided auxiliary check (v0) and development set S. Plan declared BEFORE set S is run (2026-11-30)

**Change under test (check "aux" v0):** app code decides the verdict and the model only phrases it (§20a follow-up: with a correct written verdict Granite relays it 9–10/10).
- **Owner:** `ibeto/packs/lookup.py` (`perfekt_aux`, `aux_errors`, `check_lines`). `grammar_key` moved there from `sft_data._key`, body unchanged, and `sft_data` now uses it.
- **Phone port:** `mobile/src/pack.ts`. Parity golden `pack_golden_v2f2aux` (jest 2506/2506, pytest 102/102). A planted defect (`hatten` → `war`) was caught, by one test only.
- **Rule:**
  - **fires:** a learner segment with exactly one *haben* form, no *sein* form, and only participles whose verb the pack lists as *sein* only;
  - **writes:** "Checked by iBeto: the sentence has an error. {verb} takes sein in the Perfekt, not haben. Correct sentence: {segment with the matching sein form}." plus the §20a instruction line, appended to the fact block;
  - **never fires on:** "haben or sein" verbs (*fahren*: Q3 itself stays open), mixed participles, sentences with a *sein* form, and participles that are also finite forms (*verreist*, *erwacht*).
- **Opt-in per pack:** `migrate --checks aux`. Candidate pack `de.pack.v2f2aux.sqlite`, sha256 `1b1f46e8…cecd` (= f2 + `checks`).
- **Pack data errors found while building set S** (Wiktionary; flagged for the German check, not corrected):
  - *segeln* is listed with *haben* only ("nach Dänemark gesegelt" takes *sein*);
  - *verblassen* is listed with *haben* only (standard: *ist verblasst*).

  v0 acts only on sein-only verbs, so a sein-only verb listed wrongly would produce a false verdict. Set S's correct-sentence groups test this only for the verbs in them.

**Set S** (`scripts/dev_de_s.json`, sha256 `b133e69c326b17ac…`, `scripts/make_dev_de_s.py`), 78 sentence-correction questions, all stratum "sentence":
- **Groups:**
  - **wrong**, 30: *haben* with a sein-only verb;
  - **right_sein**, 12: correct, with *sein*;
  - **right_haben**, 24: correct, with *haben*;
  - **ambiguous**, 12: *haben* with a "haben or sein" motion verb plus a destination, so *sein* is required.
- **How it was made:**
  - A rule-based draw was rejected by the German reviewer: rare verbs, and frames that are ungrammatical without a complement.
  - The sentences were then written by Claude as German reviewer (§17), one common verb each.
  - The builder refuses any verb whose pack auxiliary contradicts its group, and any verb or participle used by an earlier set.
  - Set S is base-model only and kept out of the SFT held-out list.
  - Prompts carry no "One sentence." suffix.

**Known before the run, from code:** the check fires on 22/30 *wrong* items, and every generated correction equals the reference. It fires on 0/48 other items, so f2 and fa receive identical grounding there (an in-run A/A check). The 8 misses are the participle/finite-form overlap above. It is not fixed now, because tuning on set S would spend it.

**The plan:**
1. **Conditions:** phone GGUF (`ibm/granite-4-h-micro`, `2516a6a9…`), `--system app`, T 0.3, n 3, f2 pack (`3f559a71…`) vs fa pack (`1b1f46e8…`). Run after §21 finishes, on the same machine and settings.
2. **Grading:** task-v2 (21/21 controls, verdicts saved) primary, legacy-v1 secondary, judge llama-3.3-70b. Analysis: `analyse_stage_b.py`, contrast fa − f2, by group, plus the analyser's "on differing grounding" subset.
3. **Primary:** task-v2 strict, fa − f2 on the *wrong* group (30), and on the 22 items where the grounding differs.
4. **Release rule for check aux v0:**
   - **(a)** *wrong* group: the 95 % lower bound of fa − f2 is > 0;
   - **(b)** the right_sein + right_haben groups (36): fa − f2 ≥ −0.05, point estimate;
   - **(c)** if fa sends a verdict on any item outside *wrong*, the check fails, whatever the scores.
5. **Prediction:**
   - f2 on *wrong*: 0.05–0.30, since the model mostly accepts the sentence;
   - fa on the 22 fired items: 0.80–1.00; on *wrong* overall: 0.65–0.85;
   - fa − f2 on *wrong*: +0.40 to +0.70;
   - right groups and *ambiguous*: fa − f2 ≈ 0 (identical input), with f2's level on the right groups possibly low, since the model may invent errors (§20a: 1/10 on a correct sentence without facts).
6. **What this cannot show:**
   - verdicts on the verbs v0 skips: Q3 (*fahren*), weak-verb participles;
   - free conversation, where learners write sentences without asking for a correction;
   - whether the explanations around the verdict are right. The judge sees them, but no human does.

## 23. Results of §21 and §22 and the first real-phone run (2026-11-30)

All numbers are recomputed by `scripts/analyse_stage_b.py`: `docs/research/data/stageF/summary.json` (`1dc64674…`) and `stageS/summary.json` (`ba74d036…`). They are task-v2 strict unless stated; the judge (llama-3.3-70b) passed 21/21 controls with saved verdicts. Unit: question (n = 3 answers each); interval: the registered paired normal approximation. These are development-grade: LLM judge, AI-authored controls and references, no human check.

**§21, facts style 2 vs v2, phone GGUF:**

| Set | Group | v2 | f2 | f2 − v2 [95 %] |
|---|---|---|---|---|
| F | premise (60) | 0.456 | 0.817 | **+0.361 [+0.269, +0.453]** |
| F | gender (30) | 0.922 | 0.989 | +0.067 [−0.019, +0.152] |
| F | plural (30) | 0.833 | 0.822 | −0.011 [−0.108, +0.085] |
| F | gender + plural (60) | | | [−0.037, +0.092] |
| F | all (120) | 0.667 | 0.861 | +0.194 [+0.131, +0.258] |
| heldout_de2 (12) | | 0.750 | 0.500 | −0.250 [−0.518, +0.018] |
| heldout_de3 (12) | | 0.778 | 0.889 | +0.111 [−0.183, +0.405] |
| heldout_de4 (112) | | 0.658 | 0.658 | +0.000 [−0.072, +0.072] |

**Release rule (§21.5): met.**
- **(a)** premise lower bound +0.269 > 0.
- **(b)** gender + plural lower bound −0.037 ≥ −0.05; point estimates +0.067 and −0.011 ≥ −0.05.
- **(c)** no secondary interval lies entirely below 0. heldout_de2 misses it by +0.018.

**Prediction:**
- **Right:** f2 premise 0.817 is inside 0.70–0.95.
- **Wrong:** v2 premise was 0.456, above the predicted 0.15–0.35, so the gain (+0.361) fell below the predicted +0.40–0.70.

**Harm the rule did not target:** preposition-case questions, read after the run and not pre-registered.
- **What happened:** across the 16 `_case` items of heldout_de2/3/4, the score fell from 0.604 (v2) to 0.250 (f2), e.g. "für takes the dative". These are spent sets, so this is a sensitivity reading.
- **Cause:** the pack's preposition entries carry no case fact (`für — head: für`, senses only). The case came only from the grammar notes that style 2 removes.
- **Decision:** facts style 2 must not ship as is for preposition questions. The smallest fix is a case key fact for prepositions from a registered source (Wiktionary head templates, Grimm Grammar), or notes kept only for preposition targets. Either needs a fresh set.

**§22, check aux v0 (fa) vs f2, set S:**

| Group | f2 | fa | fa − f2 [95 %] |
|---|---|---|---|
| wrong (30) | 0.122 | 0.622 | **+0.500 [+0.323, +0.677]** |
| the 22 fired items | 0.167 | 0.848 | +0.682 [+0.492, +0.872] |
| the 8 not fired | 0.000 | 0.000 | (identical input) |
| right_sein (12) | 0.333 | 0.389 | [−0.053, +0.164] (identical input) |
| right_haben (24) | 0.583 | 0.653 | [+0.002, +0.137] (identical input) |
| ambiguous (12) | 0.056 | 0.028 | [−0.082, +0.027] (identical input) |

**Release rule (§22.4): met.**
- **(a)** wrong lower bound +0.323 > 0.
- **(b)** right groups +0.056 and +0.069 ≥ −0.05.
- **(c)** verdicts were sent on 22 items, all in *wrong*, exactly as predicted from code.

**Prediction:**
- **Right:** f2 wrong 0.122 and the difference +0.500 are inside the predicted ranges.
- **Slightly wrong:** fa wrong 0.622 is just below the predicted 0.65–0.85, because the 8 unfired items score 0.

**A/A note:** on identical inputs the right_haben interval excludes 0 (+0.002). This is sampling noise in an A/A comparison, about the expected 1 in 20; it is not an effect.

**What the base model still gets wrong, with no check:**
- it calls a correct sentence correct only 0.33 (with *sein*) to 0.58 (with *haben*) of the time;
- it corrects the *fahren*-type case 0.03–0.06 of the time.

So it invents errors on correct sentences and almost never catches the ambiguous-verb error. Check v0 changes neither.

**First real-phone run** (iPhone 16 Pro Max, Release build, pack `3f559a71…` = f2, GGUF `2516a6a9…`; screenshots `docs/research/data/phone_2026-11-30/`):
- **Protocol deviation:** all 8 questions went into one chat rather than a fresh start per question, so these are multi-turn results. Wi-Fi was on: the app makes no network calls except downloads, but offline use was not demonstrated.
- **Speed:** 17.7 tok/s on the phone (Metal), against 28–30 on the Mac's CPU in the emulator (§20). Load times were not reported.

| # | Question | Answer | Verdict |
|---|---|---|---|
| 1 | Hotel der/die/das? | das Hotel, neuter | correct |
| 2 | plural of Problem | Probleme | correct |
| 3 | "inch habe gestern nach Berlin gefahren" (typo as typed) | "Ich fuhr gestern nach Berlin" | wrong: avoids the Perfekt instead of *bin … gefahren* (expected; not addressed) |
| 4 | "Why is … kind femenino?" | "Kind is not feminine; it is neuter", plus an invented apology for "my previous response" | correct fact, invented history |
| 5 | bekommen | to get / to receive | correct (no facts sent, as known) |
| 6 | I am hungry | Ich habe Hunger | correct |
| 7 | Why is … tisch feminine? | "Tisch is indeed feminine" | **wrong**, although the fact block sent says `gender: MASCULINE (der Tisch); it is not feminine or neuter` (recomputed for that exact text) |
| 8 | Explain the Perfekt in detail | errors in the participle rules ("-en for weak verbs"), and a numbered list despite the no-markdown rule | partly wrong |

**New risk:** Q7 is a false premise that the single-turn set F would score correct. All evaluations so far are single-turn; the app is multi-turn, and here the fact was sent and overridden after seven earlier turns. Multi-turn behaviour is untested and needs its own set (§24, to be planned).

### 23a. Independent review of §21–§23 (2026-11-30)

**Reviewer:** a fresh instance of the same model (Claude Opus 5.5), `independent-review` skill, read-only. Its blind spots are not independent of the author's.

**Recomputed and sound:**
- **Numbers:** every §23 number recomputes from the saved judge verdicts, and both summary.json files reproduce byte-identical.
- **Packs:** the three packs differ only in the stated meta keys, and every recorded fact block regenerates exactly.
- **Unchanged packs:** HEAD and working-tree `lookup.py` agree on 853 prompts × the real v1/v2/v3 packs.
- **Parity:** Python and the phone port agree on 796 prompts on the real f2 and fa packs.
- **Robustness:** the primary results hold under bootstrap and permutation tests.

Verdicts below were checked by the author by running code.

| # | Finding | Verdict | Consequence |
|---|---|---|---|
| 1 | All 57 UNPARSED set S judgments are judge PASSes (`CORRECTION=n/a`) on correctly confirmed sentences. `parse_task_v2` makes them failures, and all four set S grade files carry `invalid_for_confirmatory`. | **CONFIRMED** (30/30 and 27/27 written PASS) | §23's "the base model … calls a correct sentence correct only 0.33–0.58" is **withdrawn**. With the judge's written verdicts: right_haben 0.92 (f2) / 0.94 (fa), right_sein 0.50 / 0.56. Inventing errors is shown for *sein* sentences only. The *wrong* group has 0 UNPARSED, so the primary result is unaffected. **Rubric fix needed:** confirming a correct sentence needs a legal PASS encoding, plus a control. |
| 2 | Check v0 writes false verdicts on correct sentences outside set S: "Er hat mich übergangen" → "Er **ist** mich übergangen"; "Ich habe mir die Füße wund gelaufen", "Das Kind hat nicht gefolgt" ("obey"), "Er hat das Rennen gelaufen" → *ist* | **CONFIRMED** | "Conservative" is **withdrawn**. Rule 22.4(c) could not fail on set S by construction, since right_sein items contain a *sein* form and right_haben verbs are listed with *haben*. It is a code-identity check, not a test of precision. **Check v0 must not ship.** It needs a correct-*haben* group drawn from verbs listed as sein-only (objects, reflexive-resultatives, sense-dependent uses), a German-expert audit of the 943 sein-only entries, and at least a direct-object block. |
| 3 | The misses are 7 participle/finite overlaps plus *heimgefahren*, which `_analyse` labels 'finite' because it has only a `form` row tagged participle | **CONFIRMED** | §22 text corrected to 7 + 1. Participles known only from the form table are never recognised, a gap likely large for separable verbs. |
| 4 | +0.500 on *wrong* = 22/30 coverage × 0.682 per fired item, and the coverage is a property of how set S was written | accepted (arithmetic recomputed) | The per-item effect (+0.682 on fired items) is the model-relay result. 22/30 is specific to set S, not a coverage estimate for learner text. |
| 5 | Pooled right-36 (the quantity rule 22.4(b) names) is [+0.008, +0.122] and excludes 0 on identical input; the normal interval under-covers small discrete strata | **CONFIRMED** (normal [+0.008, +0.122], bootstrap [+0.009, +0.120]) | The A/A difference comes partly from UNPARSED variation (24 vs 21), finding 1. Small strata need exact or permutation intervals. |
| 6 | heldout_de2 passes 21.5(c) only under the registered normal interval | **CONFIRMED** (bootstrap [−0.528, −0.028]) | "No secondary set worse" must not be read from (c). The three −1.0 items are für, aus and ohne case: the preposition harm. |
| 7 | Preposition harm: the mechanism is post hoc; there are counterexamples (bei, von unchanged; gegenüber improves; nach fails under v2 too) | accepted | §23 wording changed to "**consistent with** the case coming from the notes". f2 changes two things at once. |
| 8 | The gender+plural interval, the unfired split and the `_case` figures are not in summary.json | accepted | The values recompute, but the analyser needs pooled strata and a fired/unfired split. |
| 9 | Plan-before-run cannot be verified: plans, sets and results are all uncommitted, and run_meta has no timestamp | accepted | From now on, commit the plan and set before running (as set H did, 94b921c) and timestamp run_meta. |
| 10 | Phone: the header would look the same for the fa pack; "offline" is a hard-coded label; 17.7 tok/s is the last reply only | accepted | Phone pack identity is UNVERIFIED on screen (it was verified by hash after the copy); one reply at 17.7 tok/s. Show the pack sha in the header. |
| 11 | The aux golden misses most HABEN_TO_SEIN and SEIN_FORMS entries (planted `hast→ist` not caught) | accepted (consistent with the author's own plant, caught by 1 test) | Add one golden prompt per key. |
| 12 | Set builders no longer re-run, since `excluded_words` now includes sets F and S | accepted | Freeze the exclusion list at build time. |

**Revised standing:**
- **Facts style 2:** passed its registered rule, but **not shippable** until preposition case is covered (findings 6 and 7).
- **Check aux v0:** passed its registered rule, but **not shippable** because of false verdicts (finding 2).
- **Human-only items open:**
  - the sein-only list (*folgen* "obey", *laufen* with distance or result, *übergehen*);
  - *segeln* and *verblassen*;
  - the naturalness of the set S sentences;
  - the set F references;
  - whether the judge's PASS on confirmations is right.

## 24. Check aux v1, judge parser fix, and set S2 plan (2026-11-30, before any set S2 answer)

**Why:** §23a showed that check v0 wrote false verdicts on correct sentences (finding 2), and that the task-v2 parser scored the judge's PASS on a confirmed correct sentence as a failure (finding 1).

### 24.1 Judge parser fix (finding 1)

- `parse_task_v2(..., sentence_correct=)`: on a sentence item whose reference starts "Correct:", a judge `VERDICT=PASS … CORRECTION=n/a` is read as `CORRECTION=yes`. On a wrong sentence, or when unknown, it stays UNPARSED, so the rule cannot create a pass on a wrong sentence. `CORRECT_SENTENCES` is derived from the references.
- The rubric text and the controls file are unchanged (same hashes), so every earlier grade stays valid.
- `analyse_stage_b.py` adds `reparsed_correct_sentence` (and `by_stratum_reparsed`): saved UNPARSED judgments are parsed again under the rule. Every earlier key of stageB/F/S `summary.json` reproduces unchanged.
- Set S under the new rule:
  - right_haben 0.917 (f2) / 0.944 (fa);
  - right_sein 0.500 / 0.556;
  - wrong unchanged.
  This matches the review's hand count.
- **Primary scoring for sets registered from §24 on:** reparsed. Strict stays primary for every earlier set.

### 24.2 Check aux v1 (`checks: ["aux1"]`; v0 `aux` withdrawn)

v1 is written in `lookup.py` (owner) and ported line by line to `mobile/src/pack.ts`. A pack that still names `aux` raises an error on both sides. v1 changes the following from v0:

1. **Object test (`has_object`).** No verdict if the clauses holding the haben form or the participle contain either of these:
   - an accusative-only form (mich, dich, sich, uns, euch, ihn, den, einen, …) outside a prepositional phrase;
   - two noun phrases or subject pronouns (the subject plus one more).
   A prepositional phrase is a preposition and the next two words. Mid-sentence capitals count as noun phrases, unless they follow a determiner or an adjective-like word.
2. **Declared sense exceptions** (`AUX_SENSE_EXCEPTIONS`, each with its reason; to be audited by a German speaker):
   - folgen ("obey" takes haben);
   - altern (both auxiliaries are standard).
3. **More participles recognised:**
   - separable participles known only from a verb's form table (heimgefahren);
   - participles that are also finite forms (verreist), or spelled like a verb headword (entkommen, entflohen), when they end their comma clause and do not follow *zu*.
   The headword case needs `_analyse(..., headword_first=False)`; the default behaviour is unchanged.
4. **Subjunctive forms:**
   - *sei/seien/seist/seiet* silence the check, as sein forms do;
   - *hätte/hättest/hätten/hättet* map to *wäre/…*.
5. **Rejected during development:** sense tags as evidence for haben. A "transitive" sense is no evidence: *sterben* has one (*einen Tod sterben*) and still takes sein.

**Development record:**
- **Corpus:** Wiktionary example sentences (`scripts/aux_dev_corpus.py` → `docs/research/data/aux_dev_corpus/summary.json`). The corpus is spent for v1.
- **Negative corpus:** 3,037 examples with a haben form. A verdict on any of them is a candidate false verdict.
- **Positive corpus:** 241 examples with a sein-only participle and sein, turned into errors by swapping in haben.
  - The cases are selected with v1's own participle reader, which favours v1.
  - A catch means the correction is part of the original sentence.

| | false verdicts (negative) | caught (positive) | wrong correction |
|---|---|---|---|
| v0 (289fa0a) | 9 / 3,037 | 182 / 241 | 0 |
| v1 | **0 / 3,037** | 171 / 241 | 0 |

- **Negative control:** v0's 9 are real false verdicts (*Ich bin mich erschrocken*, *Misserfolg ist ihn verbittert*, … *kokettiert bin*), so the corpus can show the failure. v1 gives up about 5 points of recall for none.
- **Tests:**
  - every §23a false verdict is in a pytest and in the golden;
  - every HABEN_TO_SEIN key and SEIN_FORMS entry has a golden prompt (finding 11);
  - Python/phone parity holds on the regenerated `pack_golden_v2f2aux1`;
  - three planted defects in the port (preposition window, clause-end rule, *zu* guard) each turn jest red;
  - earlier golden JSONs are byte-identical.

**Pack:** `~/ibeto-data/packs/de.pack.v2f2aux1.sqlite` = `migrate --retrieval 2 --facts 2 --checks aux1` of pack-de-v1, sha256 `71f81017f176f4278f0719416d41f80bc869830ee8612603e8bce18ee2ed49c6`. It is identical to f2 (`3f559a71…`) except for `checks`.

### 24.3 Set S2 (`scripts/dev_de_s2.json`, sha256 `9366d35622fb05a1…`, 74 items)

- **Built by:** `scripts/make_dev_de_s2.py` after v1 was frozen.
- **Sentences:** written by Claude as German reviewer (§17), one fresh verb each, with the auxiliaries checked against the pack.
- **Excluded words:** saved in the file (1,258 words, sha `45a5913d…`; finding 12). They cover every earlier set, the §23a probes, the golden prompts, the v1 exceptions, and the verbs read one by one in the development corpus.

| group | n | what it tests |
|---|---|---|
| wrong | 30 | haben with a sein-only verb; v1 should fire. Includes participle = finite form, participle = infinitive, dative objects, one sentence with possessive *sein* |
| right_listed | 20 | **correct haben** with a verb the pack lists as sein-only: `object` 9 (object or reflexive; v0 would misfire), `infinitive` 11 (lassen / modal / sehen + infinitive) |
| right_sein | 12 | correct sein sentence |
| right_haben | 12 | correct haben sentence |

German-check flags: *anlaufen* (einen Hafen anlaufen; sein also occurs) and *zusammenfahren* (colloquial).

### 24.4 Run and rules (registered now)

**Conditions** (base Granite `ibm/granite-4-h-micro`, `--system app`, n=3, temperature 0.3, judge llama-3.3-70b-instruct, task-v2):
- `f2` = pack `3f559a71…`;
- `a1` = pack `71f81017…`.

**Scoring:** reparsed (24.1), with UNPARSED = fail.

**Intervals:** the paired normal interval, plus a question-level bootstrap (10,000 resamples, seed 20261130). A rule on an interval must hold under both (finding 5).

**Rules:**

| # | rule | prediction |
|---|---|---|
| R1 (code) | v1 fires on **0** of the 44 right items | 0 |
| R2 (code) | v1 fires on ≥ 20 of 30 wrong items, every correction = the reference sentence | 28 (misses: the possessive-*sein* item; one more) |
| R3 (model) | a1 − f2 on *wrong*: lower bound > 0 | about +0.5 |
| R4 (model) | a1 − f2 pooled over the 44 right items: lower bound ≥ −0.10 | about 0 (the check is silent there, so a1 = f2 up to sampling) |

**Outcome:**
- **If R1–R4 hold:** v1 becomes the **beta candidate** for the wrong-auxiliary check. That is development-grade: an LLM judge, Claude as German reviewer, and no native-speaker audit yet.
- **If R1 fails:** v1 does not ship, whatever the other rules say.
- **Still not covered:** *fahren*-type verbs ("haben or sein"). v1 leaves them to the model, as v0 did.

### 24.5 Set S2 result, code rules (2026-11-30, after the §24 commit f2d3f2a)

Computed by running v1 on the 74 prompts with pack `71f81017…`. Output: `docs/research/data/stageS2/code_rules.json`.

| rule | result | prediction |
|---|---|---|
| **R1** fires on 0 of 44 right items | **FAIL: 2 false verdicts** | 0 |
| R2 fires on ≥ 20 of 30 wrong items, every correction = reference | pass: 28/30, 28 corrections = reference | 28 |

**The two false verdicts** (both in right_listed / object, the group set S lacked):
- "Das Schiff hat am Morgen den Hafen angelaufen." → "Das Schiff **ist** am Morgen den Hafen angelaufen".
  - **Cause:** the prepositional-phrase window (preposition + next two words) swallowed the object *den*.
  - *am* already contains its article, so the phrase ends at its noun.
- "Der hohe Preis hat viele Kunden abgeschreckt." → "Der hohe Preis **ist** viele Kunden abgeschreckt".
  - **Cause:** the quantifier *viele* is not in the determiner list.
  - *Kunden* after *viele* was read as continuing a phrase, so the object was not counted.
  - (*abschrecken* is also a pack error: Wiktionary lists sein only.)

**Misses:**
- *einfallen*, as predicted: possessive *sein* silences the check.
- *gelangen* ("Wie hast du ins Gebäude gelangt?").

**Decision (registered rule):**
- **Check v1 does not ship.**
- **Deviation:** the model conditions (R3, R4) were **not run**. R1 decides the outcome whatever they show, and set S already measured the relay effect: +0.68 on fired items.
- **Set S2 is spent** for every fix of these two defects.

The object test is the weak part. Both failures are noun phrases it cannot delimit: a word window is not a parser.

## 25. Check aux v2: refuse by default (2026-12-12)

### 25.1 Design (`checks: ["aux2"]`; v0 `aux` and v1 `aux1` withdrawn)

§24.5 showed that v1's object test fails on noun phrases a word window cannot delimit. Patching the two defects one by one would be tuned on a spent set and leave the next unseen phrase to break it. v2 inverts the test instead.

- **v1:** gives a verdict unless it *finds* an object.
- **v2 (`clause_safe` in `lookup.py`, ported to `clauseSafe` in `mobile/src/pack.ts`):** gives a verdict only when *every* word in the clauses holding the haben form and the participles is read as one of:
  - the haben form or a participle;
  - **exactly one** phrase that may be the subject. Phrases are counted, never guessed: a subject pronoun, a phrase starting with a nominative-or-accusative determiner, a bare capitalised noun or name, a determiner standing alone (*Das hat dir … misslungen*), or lower-case modifiers ending in a noun (*viele Kunden*, *zwei Menschen*, *letztes Jahr*);
  - a dative phrase or pronoun (*einem alten Freund*, *mir*, *niemandem*);
  - a prepositional phrase that ends at its noun, pronoun or adverb. A fused article (*am*, *im*) takes no further determiner. Nouns coordinated inside the phrase stay inside (*für Forschung und Entwicklung*);
  - an adverb: a word the pack lists as adverb, particle or uninflected adjective, and as nothing that could start an object (pronoun, determiner, numeral, verb, noun, preposition). Question adverbs are a closed class.
- **Anything else means no verdict:** an accusative form, a second phrase, an infinitive, a word the pack does not know, a subordinator. Counting an extra phrase can only remove a verdict, never add one.
- **Known limits:**
  - a time phrase in the accusative (*letztes Jahr*) counts as a phrase, so *Er hat letztes Jahr gestorben* gets no verdict;
  - possessive *sein* still silences the check, as in v1;
  - *fahren*-type verbs ("haben or sein") are still left to the model.

**Pack data.** These sein-only entries in the pack take haben, or either auxiliary, **with no object**, so no clause reader can protect them. They are added to `AUX_SENSE_EXCEPTIONS`, each with its reason, for a native-speaker audit:
- *abschrecken* (set S2);
- 17 from an audit of the 561 sein-only verbs not yet used in any set (Claude as German reviewer, §17): *wachen, hocken, vorstehen, fortwähren, kreisen, paddeln, galoppieren, desertieren, flanieren, sprinten, korrodieren, faulen, streunen, staken, bereitstehen, näherstehen, einstehen*.

Verbs that take haben only with an object are deliberately not listed: the reader must refuse those, and set S3 tests that.

### 25.2 Development record (spent data only)

| | Wiktionary corpus: false verdicts | caught | wrong correction | set S2 (spent): R1 | R2 |
|---|---|---|---|---|---|
| v0 (289fa0a) | 9 / 3,037 | 182 / 241 | 0 | — | — |
| v1 (963acee) | 0 / 3,037 | 171 / 241 | 0 | 2 / 44 | 28 / 30 |
| **v2** | **0 / 3,037** | **147 / 241** | 0 | **0 / 44** | **28 / 30** |

- **Sources:**
  - corpus: `scripts/aux_dev_corpus.py` → `docs/research/data/aux_dev_corpus/summary.json`. It now runs v0 and v1 from their commits beside the current code, and the v0/v1 rows reproduce §24.2.
  - S2: `scripts/aux_code_rules.py` → `docs/research/data/stageS2/code_rules_aux2_dev.json`.
- **Both sets are development data for v2,** not tests. Four extensions were made after reading the corpus cases v2 lost against v1: question adverbs, coordination inside a prepositional phrase, preposition + pronoun, and counted phrases. The S2 numbers are therefore not evidence.
- **Recall cost:** v2 catches 24 fewer corpus errors than v1 (147 vs 171) and gives no false verdicts.
- **New scorer:** `scripts/aux_code_rules.py` is the scorer for R1/R2. §24.5's `code_rules.json` was computed before it existed.
- **Tests:**
  - every v1 false verdict and every new reading path is in pytest and in the regenerated golden (`pack_golden_v2f2aux2`); Python/phone parity holds;
  - four planted defects in the port each turn jest red: a phrase that swallows the next word, the adverb guard, the phrase count, and coordination;
  - a new pytest checks that every closed class and exception key is the same in `pack.ts`; a planted missing exception turns it red;
  - earlier golden JSONs are byte-identical.

**Pack:** `~/ibeto-data/packs/de.pack.v2f2aux2.sqlite` = `migrate --retrieval 2 --facts 2 --checks aux2` of pack-de-v1, sha256 `e6e329344ac6a00261126174c76ebdf0e77cb6b21066b57b31fbccb115c65dd3`.

v2 is frozen at the commit that adds this section, before set S3 exists.

### 25.3 Set S3 (`scripts/dev_de_s3.json`, sha256 `241f531e94fb2f19…`, 77 items; registered before any v2 run on it)

- **Built by:** `scripts/make_dev_de_s3.py` after v2 was frozen (032f6e7). It reuses set S2's builder: `make_dev_de_s2.build_set` / `check_set`, generalised, and S2 rebuilds from it byte for byte.
- **Sentences:** written by Claude as German reviewer (§17), one fresh verb each, with the auxiliaries checked against the pack.
- **Excluded:** S2's exclusion list and its 74 verbs; every verb read while v2 was designed (the §25 golden prompts, the corpus cases v2 lost against v1); and the §25 exceptions.

| group | n | what it tests |
|---|---|---|
| wrong | 30 | haben with a sein-only verb, through v2's reading paths: question adverbs, dative pronouns, numeral and quantifier subjects, a determiner standing alone, coordination inside a prepositional phrase, preposition + pronoun, a genitive. Three are built to be refused: a *dass* clause, *heute Morgen*, possessive *Sein* |
| right_listed | 27 | **correct haben** with a verb the pack lists as sein-only. `object` 17: objects in shapes v2 must refuse (a fused preposition before the object, quantifier *alle*, numeral *zwei Zimmer*, a bare noun, coordinated objects, *sie* as object, reflexives, a *was* question, an accusative time phrase). `infinitive` 10: lassen / sehen / dürfen + infinitive |
| right_sein | 10 | correct sein sentence |
| right_haben | 10 | correct haben sentence, in clause shapes v2 reads as safe |

German-check flags: colloquial *versiffen* and *vergammeln*; *zuwuchern* (hat/ist; transitive here).

### 25.4 Rules (registered now)

The code rules are scored by `scripts/aux_code_rules.py --set scripts/dev_de_s3.json --pack <a2>`.

| # | rule | prediction |
|---|---|---|
| R1 (code) | v2 fires on **0** of the 47 right items | 0 |
| R2 (code) | v2 fires on ≥ 20 of 30 wrong items, every correction = the reference sentence | 27 (misses: *dass* clause, *heute Morgen*, possessive *Sein*) |
| R3 (model) | a2 − f2 on *wrong*: lower bound > 0 | about +0.5 |
| R4 (model) | a2 − f2 pooled over the 47 right items: lower bound ≥ −0.10 | about 0 |

**Model conditions** are as in §24.4:
- `f2` = pack `3f559a71…`; `a2` = pack `e6e32934…`;
- base Granite, `--system app`, n=3, temperature 0.3, judge llama-3.3-70b-instruct, task-v2;
- reparsed scoring, with UNPARSED = fail;
- intervals: paired normal plus question-level bootstrap (10,000 resamples, seed 20261212); a rule on an interval must hold under both.

**Outcome:**
- **R3 and R4 are run only if R1 and R2 hold.**
- **If R1 fails:** v2 does not ship.
- **If R1–R4 hold:** v2 becomes the **beta candidate** for the wrong-auxiliary check. That is development-grade: an LLM judge, Claude as German reviewer, no native-speaker audit.

### 25.5 Set S3 result, code rules (2026-12-12, after the §25.4 commit dad7234)

Output: `docs/research/data/stageS3/code_rules.json`.

| rule | result | prediction |
|---|---|---|
| **R1** fires on 0 of 47 right items | **pass: 0 / 47** | 0 |
| **R2** fires on ≥ 20 of 30 wrong items, every correction = reference | **pass: 24 / 30, 24 corrections = reference** | 27 |

All 17 object items and all 10 infinitive items are silent. That includes the shapes v1 failed on: an object after a fused preposition (*beim Sport die Schulter*), a quantifier (*alle Wege*), a numeral (*zwei Zimmer*), and *sie* as object.

**Misses:**
- **Predicted:** *dass* clause (*gerinnen*), *heute Morgen* (*schlüpfen*), possessive *Sein* (*entfallen*).
- **Not predicted:**
  - *gefroren* is also the participle of *frieren* (haben or sein), so the participles are mixed and the check refuses. That is by design; I didn't predict it.
  - *Zwei Autos …*, *Viele Menschen …*: a capitalised numeral or quantifier at the start of a sentence is read as a bare noun, and the noun after it as a second phrase. Lower-case, the same clause is accepted (checked directly). This costs only recall, never a false verdict. **S3 is now spent** for its fix.

**Next (registered rule):** R1 and R2 hold, so R3 and R4 are to be run.

### 25.6 Set S3 result, model rules (2026-12-12, after §25.5 commit f0c9329)

**Runs:**
- `f2_dev_de_s3.json` (git f0c9329) and `a2_dev_de_s3.json` (git ac1569e; that commit changes only the app header). Both use pack hashes as in §25.4, `--system app` (sha `cc5dea1c…`), and n=3.
- Judged with task-v2, llama-3.3-70b-instruct: controls 21/21 in both runs, UNPARSED 0 in both.
- The first a2 judging attempt died with `Model unloaded`, because two judge jobs hit LM Studio at once. No file was written, and a2 was regraded alone.
- Analysis: `scripts/analyse_stage_b.py --dir docs/research/data/stageS3 --out …/summary.json`, reparsed, bootstrap seed 20261212.

| rule | group | f2 | a2 | a2 − f2, normal 95% | bootstrap 95% | result | prediction |
|---|---|---|---|---|---|---|---|
| **R3** | wrong (30) | 0.033 | 0.678 | **+0.644** [+0.485, +0.804] | [+0.478, +0.800] | **pass** (lower bound > 0) | about +0.5 |
| **R4** | pooled right (47) | 0.390 | 0.411 | **+0.021** [−0.040, +0.082] | [−0.035, +0.085] | **pass** (lower bound ≥ −0.10) | about 0 |
| — | right_listed (27) | 0.247 | 0.247 | 0.000 [−0.078, +0.078] | [−0.086, +0.074] | | |
| — | right_sein (10) | 0.367 | 0.467 | +0.100 [−0.070, +0.270] | [−0.067, +0.267] | | |
| — | right_haben (10) | 0.800 | 0.800 | 0.000 [−0.097, +0.097] | [−0.1, +0.1] | | |
| — | all 77 | 0.251 | 0.515 | +0.264 [+0.165, +0.363] | | | |

**Recompute check:** a second script parses `VERDICT=PASS` directly from the raw judge text, with its own bootstrap. It gives the same means and differences. Its bootstrap bounds differ only in the third decimal, because the seed is different.

**Reading:**
- **All four rules hold**, so under §25.4 v2 (`checks: ["aux2"]`) becomes the **beta candidate** for the wrong-auxiliary check. That is development-grade: an LLM judge, Claude as German reviewer, no native-speaker audit.
- The check does not fix the base model's other weakness. On right_listed, correct haben sentences with a verb the pack lists as sein-only, both conditions score 0.247. v2 stays silent there (R1), so the model's own false corrections remain. That is the next problem, and it is not the check's.
- **S3 is now fully spent.**

### 25.7 Review 5 (2026-12-12): set S3, fresh same-model instance

**Reviewer:** a fresh Claude instance (general-purpose agent, same model family; not a fork).
- **It received:** the frozen artefact list with sha256 values (HEAD fbe1413), the 11 claims of §25.5–25.6 word for word, the commands, and the declared unknowns.
- **It did not receive:** the author's reasoning.
- **Limits:** read-only, no LLM calls. A same-model review does not supply uncorrelated blind spots.
- **Scratch:** `/tmp/review_s3/`, not kept.

**What the reviewer recomputed and found sound:**
- every number in §25.5–25.6;
- `analyse_stage_b.py` re-run, giving `summary.json` byte for byte;
- `aux_code_rules.py` re-run, giving the same output;
- both pack hashes;
- a re-migration of pack-de-v1 with `--checks aux2`, giving a byte-identical `e6e32934…`;
- 21/21 controls, recounted;
- 0 parser mismatches across the 462 judgments.

**Planted defects:** the analyser and the code-rule scorer refused each one: a dropped answer, the wrong pack, the wrong n or temperature, altered controls, a MAYBE verdict, a right item that fires, an altered reference, the v1 pack, and an empty group. The one exception is `git_dirty` (F8).

The author verified every finding by running code. **All 10 are CONFIRMED.**

| # | finding | verdict and evidence | consequence |
|---|---|---|---|
| F1 | R3 shows that the corrected sentence reaches the answer, not that the answer teaches correctly. Of the 61 a2 PASS answers on the 24 fired items, at least 14 contain false grammar, and 2 are in French. All were judged PASS with FACTS=yes. | **CONFIRMED** by reading the judged records. Examples: huschen #1 ("'Maus' is feminine and requires 'ist'"), abfließen #2 ("neuter noun, so it requires sein"), radeln #1 ("'werden' is used as the auxiliary"), erstarren #1 (French). | R3 should read "**the corrected sentence is delivered**". The explanations are not validated: task-v2 passes the correction even when the explanation is false. |
| F2 | On all 47 right items, and on the 6 wrong items where v2 is silent, f2 and a2 receive identical input, so R4 can fail only by chance once R1 holds. | **CONFIRMED.** Grounding differs on exactly 24 items, all of them wrong items where v2 fired. The system prompt, n, temperature and model are the same. | R4 is a **noise check**; the harm claim rests on R1. Claim 11 (right_listed 0.247 = 0.247) holds by construction: 7 items move, 4 up and 3 down. right_sein's +0.100 shows the noise level. |
| F3 | R1 "0 of 47" exercises the clause reader (`clause_safe`) on only 17 items. | **CONFIRMED** by a stage replay. right_sein 10 stop at "no haben form". right_haben 10 stop at "participle is not sein-only". The 10 infinitive items have no participle. The 17 object items reach `clause_safe` and are refused. | R1 by stage: **0/17 at the clause reader** (exact one-sided 95% upper bound on the false-verdict rate ≈ 0.16), and 30 that cannot fire structurally. §25.3's "clause shapes v2 reads as safe" is wrong for right_haben: `clause_safe` refuses 5 of the 10 (gähnen, schwitzen, grillen, schnarchen, tapezieren). Erratum. |
| F4 | S3's independence from v2's design is unverified. | **CONFIRMED** from the times. v2 was frozen at 19:39:31, `make_dev_de_s3.py` was written by 19:40:58, and dad7234 was committed at 19:41:22. The same author, in the same session, wrote 77 sentences aimed at v2's known reading paths. The registration itself is intact: §25.3–25.4 are unchanged and every run postdates it. | 24/30 is recall on **sentences written against the design**, not on learner text. The next set must be blind to v2: another author, or real learner sentences. |
| F5 | The judging step writes no provenance of its own. "a2 was regraded alone" (§25.6) is wrong. | **CONFIRMED.** The crash (`run_s3.log`, line 47) happened while the surviving a2 job was already running. That job was the second one, not a later re-run. The saved file is internally consistent: answers equal the generation file, controls 21/21, rubric and control hashes as at HEAD. | Erratum: the a2 judging that was kept **overlapped** the crashed job at its start. Fix (open): `--regrade` should write a `regrade_meta` (time, git head, dirty, judge identity). |
| F6 | Model identity rests on LM Studio names only. | **CONFIRMED.** `run_meta` has no weights or quantisation hash. | Open: record the model file path or hash. |
| F7 | The ac1569e wording. | **CONFIRMED.** It changes mobile UI code only (App.tsx, pack.ts `enabledChecks`). There is no Python diff, and the system sha is the same. | Wording only; claim 9 holds. |
| F8 | The analyser does not gate on `git_dirty`. | **CONFIRMED** by planting `git_dirty=true` in a copy: exit 0, same result. The real runs are clean. | Open: refuse dirty runs. |
| F9 | Check v2 names the wrong verb for *geronnen*. | **CONFIRMED.** `participle_lemmas('geronnen')` returns `['rinnen', 'gerinnen']`. `aux_errors('Die Milch hat über Nacht geronnen.')` returns `('rinnen', …)`. The correction is right; the named verb is wrong. | **Open bug in the beta candidate.** It is not exercised by S3, where gerinnen was refused. The fix changes v2, the mobile port and the golden fixtures, so it needs its own version and parity run. |
| F10 | The §25.6 recompute script was not saved. | **CONFIRMED.** | The reviewer's independent recompute agrees on every mean, so it stands in for it. |

**Status after review:**
- **The registered result stands:** R1–R4 pass as registered, so v2 is the beta candidate under §25.4. This is **"done, except"**:
  - (a) the explanations beside the correction are not validated (F1), and include false grammar the learner would see;
  - (b) the false-verdict evidence is 0/17 at the clause reader (F3);
  - (c) recall was measured on sentences written against the design (F4);
  - (d) the wrong verb is named for *gerinnen*-type participles (F9).
- **Human-only items:** the 77 S3 sentences and references, in particular *Der See hat über Nacht gefroren* as a wrong item (*frieren* also takes haben), *versiffen*/*vergammeln*, *zuwuchern*, *ausschreiten* and *sich gegenseitig untergetaucht*; the sein-only status of verformen, desoxidieren, verwestlichen and vergären in the pack; the explanation counts in F1; the 18 sense exceptions.
- **Not checked by anyone:** the phone port `clauseSafe` on the S3 sentences (no jest test contains them). That port is what ships.

## 26. Check aux v3: the words of the verdict (2026-12-13)

### 26.1 Design (`checks: ["aux3"]`; v2 `aux2` withdrawn)

v3 gives **the same verdicts as v2** (same `aux_errors` decisions, same corrected sentences). It changes the words of the verdict in two places, both from Review 5 (§25.7):

| | v2 | v3 | why |
|---|---|---|---|
| tail line | "Tell the learner this result first, then explain it simply in at most two sentences." | "Tell the learner this result and the correct sentence. Do not add any other grammar rule or reason." | F1: the explanation the model added was often false grammar (≥14 of 61 a2 PASS answers on S3), and the task-v2 judge passed it |
| verb named | the first lemma of the participle | every lemma, joined by "or" | F9: *geronnen* is the participle of *rinnen* and *gerinnen*; v2 said "rinnen takes sein" for "Die Milch hat über Nacht geronnen" |

- **F9 footprint:** of the 935 participles that a sein entry of the pack names, *geronnen* is the only one that `participle_lemmas` reads as belonging to more than one verb, all of them sein-only. v3's verdict is "rinnen or gerinnen takes sein in the Perfekt, not haben".
- **Withdrawal:** a pack naming `aux2` is refused (`CHECKS_WITHDRAWN`), as v0 and v1 were. A pack name always means one set of code. On the phone, a refused pack makes every message reply "⚠️ … withdrawn check 'aux2' …", so the phone needs the `aux3` pack before the next app build.
- **Pack:** `~/ibeto-data/packs/de.pack.v2f2aux3.sqlite` (sha256 `46b9cec06fc66027…`) = `migrate --retrieval 2 --facts 2 --checks aux3 de.pack.sqlite`. Its `.dump` equals a2's except the grounding meta row.
- **Phone port:** `mobile/src/pack.ts` changes the same two places. The golden (`pack_golden_v2f2aux3`, regenerated through the owner tooling, 697 prompts, 62 with a verdict) now also holds the 77 S3 prompts and the *geronnen* sentence.
  - jest: 2655/2655, Python and phone give identical grounding on every prompt. This closes the §25.7 item "the phone port on the S3 sentences".
  - **Planted check:** reverting the port to v2's `lemmas[0]` fails exactly one test (*geronnen*).
  - The other goldens' JSON did not change; only their fixture databases gained the new words.
- **Regression guard (pytest):** on S3, v3 flags 0 of 47 right items and 24 of 30 wrong items, each with the reference's sentence. These are §25.5's numbers, as expected for unchanged verdicts.

### 26.2 What is not known yet

- **Whether the new tail works.** It is a hypothesis: forbidding a reason may stop false reasons, may make answers terse, or may reduce delivery of the correction (R3). Nothing has been run with it. S3 is spent and cannot measure it.
- **Measurement needs two things that do not exist yet:**
  - (a) A set written blind to the check (F4). The candidate is the **MERLIN learner corpus** (registered in SOURCES.md, CC BY-SA 4.0, not ingested): real learner texts with target hypotheses, from which haben→sein corrections and correct Perfekt sentences can be extracted by a mechanical rule, not chosen by the author of the check.
  - (b) A judge criterion that fails a false grammar explanation (F1). The task-v2 judge does not. It has to be calibrated on the F1 answers (known false) before it is trusted.
- Review 5 items still open: F5 `regrade_meta`, F6 model weight hashes, F8 analyser refusal of `git_dirty` runs.

### 26.3 Set S4 (registered 2026-12-13, before any v3 run on it)

**Source.** MERLIN learner corpus v1.2 (`merlin-text-v1.2.zip`, sha256 `949f1ef6c22e6602…`, CC BY-SA 4.0, registered in SOURCES.md), 1033 German texts. Each text has the learner's text and two annotator target hypotheses: TH1 minimal, TH2 extended.

**Builder.** `scripts/make_dev_de_s4.py` selects by rule and seed only. No sentence is written or picked by hand, and the builder never runs the check (`aux_errors`, `clause_safe`, `check_lines`). This answers F4.

- **Corpus file:** `~/ibeto-data/sets/s4_corpus.json` (sha256 `7e5cd17a52fe5fbd…`), used for the code rules. Not in the repo; rebuilt from the zip by the builder.

| group | n | rule |
|---|---|---|
| right | 11572 | every TH1 sentence of 3+ words, as the annotators corrected it |
| synth | 68 | TH1 sentences with exactly one sein form and exactly one participle, every verb of which the pack lists as sein-only; sein swapped to haben |
| real | 18 | each learner haben form that TH1 or TH2 replaced by the matching sein form: the TH sentence with only that word put back (deduplicated by text) |

- **synth caveat:** the truth label is the pack's sein-only data, the same data the check reads. So synth recall measures the clause reader on real learner sentence shapes, not the pack's labels.
- **real caveat:** MERLIN learners rarely make this error (18 corrections in 1033 texts), and some are not Perfekt (*ich habe 17 Jahre alt*). Too few for a rate; each item is listed.
- **Model set:** `scripts/dev_de_s4.json` (sha256 `b34129f3a1206360…`, 100 questions), drawn with seed 20261213.
  - 60 of the 68 synth items, group `wrong`.
  - 40 of the 933 TH1 sentences that have a haben form, a word the pack reads as a participle and no sein form, group `right_haben`.
  - The prompts use set S's three wordings. Items carry no target words, since the set is base model only, so nothing is held out from SFT data.
  - Fragments from MERLIN's abbreviations (*Juni geblieben habe.*) are kept: the rule is mechanical.

**Code rules** (`scripts/aux_code_rules.py --corpus … --pack de.pack.v2f2aux3.sqlite --min-wrong 0`). The script now records, for every item, whether `clause_safe` was reached. It counts calls through the module and does not change them. On S3 it reproduces Review 5's 17/47.
- **C1, false verdicts:** the check flags 0 of the 11572 right sentences.
  - Every hit is listed.
  - A hit is excluded only if the German reviewer (Claude, §17) finds the TH1 sentence itself wrong with haben, i.e. an annotator miss, with the reason written. Excluded hits are reported.
  - The number that reach the clause reader is reported with C1 (F3).
- **C2, corrections:** every verdict on a synth item equals the TH1 sentence. Recall is reported with a Wilson 95% interval and is not a pass bar.
- **C3, real:** the 18 items are listed with the verdict. No rule.

**Model rules** (dev_de_s4.json):
- **Conditions and settings:**
  - f2: no check.
  - a2: check v2, run from branch `s4-a2-baseline`, which is this commit with `ibeto/packs/lookup.py` from 657ea39.
  - a3: check v3.
  - Granite 4 h-micro, `--system app`, n=3, temperature 0.3.
  - Judge: llama-3.3-70b, task-v2 rubric, reparsed scoring primary, 21/21 controls.
  - Intervals: question-level paired normal interval, plus bootstrap with seed 20261213.
  - Every run comes from a commit: the analyser now refuses `git_dirty` runs for S4 (F8). One judge job at a time.
- **M1:** a3 − f2 on wrong: the 95% interval's lower bound > 0. This means the correction is delivered, not that it is taught (F1).
- **M2:** a3 − a2 on wrong: lower bound > −0.15. The new instruction does not lose the correction.
- **M3, false explanations:** on the wrong items where the check fires, the per-item share of answers that state a false grammar claim.
  - Labelled by a fresh Claude instance that sees only question and answer, shuffled, with condition and ids hidden.
  - Criterion: an answer is FALSE-CLAIM if it states any rule, reason or fact about German that is false. A correct sentence that merely lacks a reason is not.
  - **Calibration, before it labels S4:** it labels the 72 S3 a2 answers on the 24 fired wrong items. It must flag huschen #1, abfließen #2 and radeln #1 (Review 5's false-grammar examples) and find ≥14 false-claim answers among the 61 that passed. Otherwise the labeller is not used, and M3 is reported as not measured.
  - **Rule:** a3 − a2 paired by item, upper bound < 0. With fewer than 10 fired items in the 60, M3 is reported as underpowered, not as a pass.
- **M4:** a3 − f2 on right_haben: lower bound > −0.10. This is a noise check unless C1 has hits among these items (F2).
- Answer length on fired items, a2 vs a3, is reported as context, not as a rule.

**Predictions** (from §25's numbers, before any run):
- C1: 0 hits, 20–150 right sentences reach the clause reader.
- C2: all corrections equal TH1; recall 25–60%.
- C3: 2–6 of 18 flagged.
- Fired wrong items in the model set: 15–35.
- M1: +0.25 to +0.55.
- M2: about 0.
- M3: a2 0.15–0.35, a3 0–0.10.
- M4: about 0.

**Decision:**
- If C1, C2, M1, M2, M3 and M4 hold, v3 replaces v2 as the beta candidate, after an independent review.
- If M3 fails and the rest hold, the instruction does not help: the next step is a check-supplied reason or no model text at all for the verdict.
- If M2 fails, the new instruction loses corrections and is reverted.

### 26.4 Set S4 results (2026-12-13, after the §26.3 commit 9ea2692)

**Runs.**
- f2 and a3 ran from 9ea2692. a2 ran from `s4-a2-baseline` (d073853, v2's `lookup.py`). All three are `git_dirty: false`.
- Judge controls 21/21 on each. Script: `docs/research/data/stageS4/run_s4.sh`, strictly sequential.
- Artefacts are in `docs/research/data/stageS4/`: `code_rules.json`, three generation files, three task-v2 files, `summary.json`, and `labels/` (brief, inputs, keys, labels).

**Code rules** (`aux_code_rules.py --corpus`, a3 pack):

| rule | result | registered | prediction |
|---|---|---|---|
| C1 false verdicts | **0 / 11572** right sentences; **1 / 11572** reached the clause reader | 0 | 0 hits; 20–150 reach ✗ |
| C2 corrections | 23 / 23 equal TH1 | all | ✓ |
| C2 recall (no bar) | 23 / 68 = 0.338, Wilson 95% [0.237, 0.457] | — | 25–60% ✓ |
| C3 real (no rule) | 1 / 18 (*Wann hat sie nach Hause gekommen?*) | — | 2–6 ✗ |

- **Reading C1:** correct learner German almost never pairs haben with a sein-only participle. Real text therefore does not stress-test the clause reader (only 1 sentence reached it). What C1 does give is the rate that matters for deployment: 0 false verdicts in 11,572 real sentences, rule-of-three 95% upper bound about 0.026%. The reader's own false-verdict evidence is still S3's 0/17 (F3).
- **Reading C3:** the 17 real errors v3 misses are refused by design:
  - not a Perfekt error: *habe 17 Jahre alt*, *habe voller Zuversicht*, *hat bereits 23*;
  - two haben forms in the segment;
  - haben-or-sein verbs (*fahren*, *reisen* with a destination);
  - a time phrase (*zwei Tage*);
  - a bare predicate noun (*Du hast Vater geworden*);
  - an unread phrase (*als Denkmal*).

**Model rules** (dev_de_s4.json; reparsed scoring; normal interval, then bootstrap with seed 20261213):

| rule | contrast | f2 / a2 → a3 | B − A | 95% normal | bootstrap | bar | result |
|---|---|---|---|---|---|---|---|
| M1 | a3 − f2, wrong (60) | 0.061 → 0.300 | +0.239 | [+0.135, +0.343] | [+0.133, +0.344] | lower > 0 | **PASS** |
| M2 | a3 − a2, wrong (60) | 0.283 → 0.300 | +0.017 | [−0.042, +0.076] | [−0.039, +0.078] | lower > −0.15 | **PASS** |
| M3 | a3 − a2, false-claim share, fired wrong (19) | 0.439 → 0.368 | −0.070 | [−0.247, +0.107] | [−0.246, +0.088] | upper < 0 | **FAIL** |
| M4 | a3 − f2, right_haben (40) | 0.458 → 0.500 | +0.042 | [−0.055, +0.139] | [−0.050, +0.142] | lower > −0.10 | **PASS** |

- **Fired wrong items:** 19 of 60 (prediction 15–35 ✓). M1 is below its prediction (+0.25 to +0.55) because recall is 19/60.
- **M3 labeller:** a fresh Claude instance with brief sha256 `1168640b…`. It passed calibration on S3:
  - it flagged all three named examples;
  - it found 17 false-claim answers among the 61 S3 answers the judge passed (bar 14);
  - all 26 of its "yes" quotes were read by the author and each states something false.
  - A first labeller was stopped before it finished: its brief quoted two calibration targets as examples. The brief was rewritten without them.
- **M3 context (no rule):**
  - Among answers the judge passed, false claims were a2 15/42 and a3 10/43.
  - Median answer length on fired items was a2 268 and a3 253 characters (f2 223).
  - Judge passes on fired items, strict scoring: f2 4/57, a2 42/57, a3 43/57.
  - The model ignores "do not add any other grammar rule or reason". It still writes reasons ("ich is the subject and requires sein", "for intransitive verbs like Frühling"), and sometimes answers in French or Spanish.
- **M4** is a noise check (F2): C1 had no hits, so f2, a2 and a3 had identical inputs on these items.
- **Set limitation found:** TH1 is a minimal hypothesis and keeps some unrelated learner errors. Example: *Mein Eltern sind zu uns gekommen*, which is both the reference and v3's correction. The labeller rightly marks a sentence like that as false. This affects the false-claim counts of a2 and a3 alike.

**Decision (registered branch "M3 fails, the rest hold").**
- An instruction in the prompt does not stop the 3B model from inventing reasons. F1 is **not** fixed by v3.
- v3 stays the shipped check: it is non-inferior to v2 on delivery (M2), harmless on correct haben sentences (M4), fixes F9, and gave 0 false verdicts on 11,572 real sentences.
- The beta status stays "done, except F1".
- **Next:** the verdict text must not come from the model. When the check fires, the app shows the code's verdict itself (a fixed sentence built from the pack: the correction and "X takes sein in the Perfekt"), and the model does not paraphrase it. That design is §27, registered before it is built.
- **Not reviewed yet:** §26.4 needs the independent review before it is final.

### 26.5 Review 6 (2026-12-13): set S4, fresh same-model instance

**Reviewer.** A fresh general-purpose Claude instance of the same model as the author. It worked from the claims, the artefacts and their hashes, and saw none of the author's reasoning. It worked read-only and started no model or judge run. Same-model review shares blind spots, and no human German speaker was involved.

**What it recomputed.**
- All 30 artefact hashes, and the corpus and model set rebuilt byte for byte.
- C1–C3, M1, M2, M4 (normal and bootstrap), and the M3 aggregation.
- Both summaries, byte for byte.
- v2 vs v3 verdicts on 11,987 texts: 124 fires each, 0 differences.
- Python vs phone port on the **full** aux3 pack: `checkLines` identical on 11,758 S4 texts, grounding identical on the 100 model prompts. This goes beyond §26.1's fixture golden.

**Planted defects, all caught:**
- the phone port reverted to v2 naming (1 jest failure);
- `git_dirty` set to true, missing, or with an empty `git_head` (all refused);
- a wrong sentence planted in the right group (R1 FAIL, exit 1).

Every finding was verified by the author by running code:

| # | finding | verdict (author's run) | consequence |
|---|---|---|---|
| F1 | The check **never fires on raw learner text**: 0 of 11,054 learner sentences (reviewer's tokeniser). C1 and C3 used annotator-corrected text. | **CONFIRMED** by an independent split of the raw learner texts: 0 of 11,818. The learner's own *Wann hat sie nach hause gekommen?* is refused (lower-case noun); *nach Hause* is caught. | **Erratum to §26.4 "Reading C1":** C1 is not "the rate that matters for deployment". On learner text the check gives 0 false and 0 true verdicts. Learner spelling (lower-case nouns, wrong articles) blocks the clause reader, so in deployment the check rarely speaks. |
| F2 | The §26.4 decision cites M4 as showing v3 is "harmless on correct haben sentences", but grounding is byte-identical across f2, a2 and a3 on all 40 right_haben items. | **CONFIRMED** (the analyser shows only the 19 fired items differ). | **Erratum:** v3 is silent on all 11,572 correct sentences (C1, code). That rests on 1 reader pass, by a non-Perfekt sentence, so the reader's false-verdict evidence is still S3's 0/17. M4 is a noise check. |
| F3 | M2's −0.15 margin is diluted about 3× (only 19 of 60 items can differ). | **CONFIRMED** twice (the analyser's line "on 19 differing" and the reviewer's script). Fired only: a3 − a2 = +0.018 [−0.128, +0.163]. Noise floor on the 81 identical-input items: +0.049 [−0.001, +0.100]. | M2 passes as registered. On the items the change touches, the interval still allows a loss of up to 0.128. |
| F4 | M3's "false-claim" label mixes three phenomena. | **CONFIRMED** (reviewer's category script, rerun). "Yes" by category, a2/a3: verdict says correct 5/5; reference or mixed-language correction 6/5; invented reason or false translation 14/11. Reasons only: a2 0.246, a3 0.193, −0.053 [−0.187, +0.082]. | M3 fails under every variant. a3's share is 0.368 [0.211, 0.526], against a prediction of 0–0.10. **Erratum:** "does not stop invented reasons" stands. "Does not help" is too strong: the result is **no detectable reduction**, and 19 items cannot detect a reduction smaller than about 0.2. |
| F5 | The labeller's "no" labels contradict its "yes" labels. | **CONFIRMED** in substance. k5 and k55 (a2) give a fully French "corrected sentence" and are labelled no, while k37's half-French one is yes. k1 vs k47 is arguable. | Flipping the 4 named labels: −0.105 [−0.286, +0.075], still FAIL. Calibration measured only a "yes" floor and named hits, never misses or consistency. |
| F6 | Some S4 items are not what the rule says. | **CONFIRMED.** 3 of 68 synth items are copula sentences (*da ich erwachsen habe*, *weil mein Sohn erwachsen hat*, *Es hatte sehr toll*). *Du hast Vater geworden.* appears twice among the 60 wrong items, and 11 of 60 are "Vater geworden". right has 10,812 distinct texts out of 11,572. real has 16 distinct positions out of 18 items. Items cluster by task, while the intervals assume independence. | No reported number changes: the affected items were not fired. The next builder must deduplicate by text, refuse adjectival participles used as copula complements, and report distinct counts. S4 is spent and is not edited. |
| F7 | Synth is selected through the check's own word reader (`participle_lemmas`, `sein_only`). | **CONFIRMED** (`make_dev_de_s4.py`). | C2 recall is conditional on that reader. "Never runs the check" is literally true but weaker than it reads. |
| F8 | Cosmetic. The F8 gate checks for a clean commit, not for the expected commit. Regrade metadata is still missing (F5 of Review 5). One label quote is not verbatim. SOURCES.md did not mention MERLIN text committed to the repo. | **CONFIRMED.** | SOURCES.md now names the files and the CC BY-SA attribution. The others stay open. |

**Status after review.**
- The S4 numbers stand, and the registered outcomes stand: C1 and C2 pass, M1, M2 and M4 pass, M3 fails.
- v3 remains the shipped check. It is no worse than v2, and fixes F9.
- **Done, except:**
  - F1 of Review 5 (false explanations) is not fixed;
  - in deployment the check is nearly silent on real learner spelling (F1 here);
  - the reader's false-verdict evidence is still 17 sentences.
- **Human-only items:** all 114 M3 labels, especially the "no" labels; the copula and fragment synth items; whether TH1 references that keep unrelated errors should be replaced by TH2; the 947 sein-only pack entries; the MERLIN redistribution note.
- **Next, re-ordered by Review 6:**
  - (1) §27, the verdict shown by the app, not paraphrased by the model. This removes invented reasons by construction.
  - (2) Robustness of the clause reader to learner spelling (lower-case nouns), measured on raw MERLIN learner text with TH-aligned truth. A new rule must keep 0 false verdicts on the 11,572 corrected sentences **and** on the raw learner text.

## 27. Check aux v4: the app shows the verdict (registered 2026-12-14, before any code)

### 27.1 Design (`checks: ["aux4"]`)

v3's tail line did not stop the model from inventing reasons (M3, §26.4–26.5): the model reworded a correct
verdict and added false grammar to it in 0.368 of the answers on the items the check fired on. v4 removes the
model from those turns.

- **Same verdicts.** v4 uses `aux_errors` unchanged: it fires on exactly the sentences v3 fires on and writes the
  same corrected sentence.
- **The app replies, not the model.** When `aux_errors(text)` is not empty, the reply to that message is written by
  code (`lookup.verdict_reply`, ported to `pack.ts` as `verdictReply`). The model is not called for that message.
  When it is empty, nothing changes: the model answers with the usual grounding (which for v4 has no check lines,
  so it is byte-identical to v3's grounding on every message where v3 sends none).
- **The reply**, one block per flagged segment, joined by a blank line, then a fixed last line:

      Not quite: {verb} takes sein in the Perfekt, not haben.
      Correct: {corrected segment, its final . ! or ? kept; "." added when it has none}

      (Checked by iBeto's language pack, not by the AI model.)

  `{verb}` is v3's naming ("rinnen or gerinnen"). The reply makes exactly two claims per error: the corrected
  sentence, and that the verb takes sein. Both come from the pack's data (sein-only entries, never reviewed by a
  German speaker, §25) and the clause reader. If those are right, the reply contains no false claim, whatever the model would have done.
- **Desktop bench** (`bench_correctness.ask`): with an `aux4` pack, a prompt with a verdict gets
  `verdict_reply` as its answer, without calling the model, as the app does. Bench condition **a4** =
  `migrate --retrieval 2 --facts 2 --checks aux4 de.pack.sqlite`.
- **Known limits, by design:** the reply is in English whatever the learner wrote; it answers only the sentence check
  and ignores anything else in the same message (the learner can ask again); it inherits v3's near-silence on raw
  learner spelling (Review 6 F1, the next item after this one).

### 27.2 Rules (registered before any v4 run)

| rule | what | pass if | prediction |
|---|---|---|---|
| V1 code | v4 on the S3 set (77 prompts) and the S4 corpus (11,658 sentences) vs v3: same items fired, same corrected sentence; reply contains it verbatim; grounding byte-identical on every item where neither fires | all identical | identical (same `aux_errors`) |
| V2 parity | phone `verdictReply` = Python `verdict_reply` on every golden prompt; a planted defect in the port fails jest | all equal, plant caught | ✓ |
| V3 judge | task-v2 judge (llama-3.3-70b, 21 controls) on the fired items: S4 model set (19 items) and S3 (24 items), n=3 (the three answers are identical) | ≥ 17/19 S4 and ≥ 22/24 S3 items PASS | 19/19 and 24/24; a failure means the rubric wants something the reply lacks (an explanation), which is read, not tuned away |
| V4 false claims | the distinct v4 replies on those 43 items, labelled blind with §26.3's M3 brief (`criterion.md`, sha 1168640b…), by a fresh agent, mixed with 20 a3 answers from S4 as a check that it still finds false claims (≥ 5 of them yes, from the M3 labels) | 0 replies labelled yes, and the a3 check holds | 0 yes |

- V1 makes C1 (0/11,572) and S3's R1 (0/47) carry over to v4 with no new run of the reader. The reply's
  correctness is the check's correctness.
- The judge cannot help the reply on items it fires on wrongly, because there are none in these sets (C1, R1). Reader
  false verdicts stay the open risk (17 reader passes on right sentences, §26.5), now shown without a model in
  between. That is why the reply names the language pack.

**Decision rule.** If V1–V4 pass, v4 becomes the shipped check: `aux3` is withdrawn ("the model reworded the
verdict and added false reasons, §26.5") and the phone pack is migrated. If V3 fails, the failing items are read
and reported; the rubric is not changed to pass them. If V4 finds a false claim, it is a pack data or reader
error, and it goes to the open German-review list with the sentence.

### 27.3 Results (2026-12-14)

| rule | result | verdict |
|---|---|---|
| V1 code | S3: 77/77 items identical; S4 corpus: 11,658/11,658 identical (`v1_s3.json`, `v1_s4.json`) | PASS |
| V2 parity | jest 3565/3565; a planted defect in the port's end mark fails 24 tests | PASS |
| V3 judge | S4 19/19 fired items PASS (57/57 answers), S3 24/24 (72/72); judge controls 21/21 in both runs, 0 unparsed | PASS |
| V4 false claims | 1/43 v4 replies labelled yes (k60, `s4_wrong_1061_0120453:36`: "Correct: Mein Eltern sind zu uns gekommen."); a3 check 10/10 M3-yes items yes, 0/10 M3-no items yes | **FAIL** (bar 0) |

- **V4 is not a pack or reader error.** The auxiliary verdict is right; the reply labels the learner's whole sentence
  "Correct" after changing only the auxiliary, and the learner's other error (*Mein* → *Meine*) stays in it. An author
  audit of the 19 S4 "Correct:" lines (not blind, not a registered rule) finds 5 that are not correct German as
  written: two fragments ("10 bin ich sehr aufmerksam geworden.", "Juni geblieben bin.") and three with another
  learner error kept ("Mein Eltern", "Frühling ist gekommen." without *Der*, "…ansehen mochten"). The labeller
  caught 1 of the 5. All 24 S3 lines are clean (S3 sentences have one error by construction). The design flaw is the
  word "Correct": the check knows only the auxiliary.
- Exploratory (not a rule): task-v2 on all 100 S4 items, a2 0.337, a3 0.380, a4 0.400; a4−a3 +0.020 [−0.034, +0.074].
- **Decision (registered rule):** V4 failed, so v4 does not ship; aux3 stays the shipped check. The fix is the wording
  (§27.4), not the pack data.

### 27.4 Check aux v5: the reply claims only the auxiliary (registered 2026-12-14, before any code)

- `aux5` = aux4 with a different reply; `aux4` is withdrawn ("its reply called the learner's whole sentence correct
  after changing only the auxiliary, §27.3"). Same `aux_errors`, same firing (V1 carries over).
- Reply, one line per flagged segment, then a fixed last line; no corrected sentence is shown:

      Not quite: {verb} takes sein in the Perfekt, not haben. Write {sein form} instead of {haben form}.

      (Checked by iBeto's language pack, not by the AI model. It checks only haben or sein; the rest of the sentence was not checked.)

  `{haben form}` is the word the learner wrote, `{sein form}` its replacement (`HABEN_TO_SEIN`, capitalised as the
  learner's word). The reply makes exactly two claims per error, both from the pack's data.
- **Rules.** W1 = V1 with "the reply contains `instead of {haben form}`" in place of the corrected sentence. W2 = V2 on
  aux5 goldens, plant caught. W3 = V3 on the same 43 items, same bar (≥ 17/19 and ≥ 22/24); a failure because the
  rubric wants the corrected sentence is reported, not tuned away. W4 = V4 relabelled blind by a fresh agent with
  the same brief and the same 20 a3 check items: 0 yes and the a3 check holds. W3 and W4 reuse items the author has
  read (§27.3), so they test the wording, not a new sample.
- **Decision.** W1–W4 pass: aux5 ships on the phone and aux3 is withdrawn. Otherwise aux3 stays shipped. Either way
  this ends the haben/sein work; the next work is the course-guided tutor.

### 27.5 Results for aux5 (2026-12-14)

Pack `de.pack.v2f2aux5.sqlite`, sha256 6c9b6499…c50 (commit e429381).

| rule | result | verdict |
|---|---|---|
| W1 code | S3 77/77, S4 corpus 11,658/11,658 identical to v3's verdicts, every reply holds "Write {sein} instead of {haben}." (`w1_s3.json`, `w1_s4.json`) | PASS |
| W2 parity | jest 3565/3565; a planted defect in the port's reply line fails 87 tests | PASS |
| W3 judge | S4 19/19 fired items PASS (57/57 answers); S3 23/24 (69/72); controls 21/21 both runs, 0 unparsed | PASS (bars 17, 22) |
| W4 false claims | 0/43 aux5 replies labelled yes by a fresh blind labeller (`labels/v5_out.json`); a3 check 10/10 M3-yes yes, 0/10 M3-no yes | PASS |

- The W3 failure, `s3_wrong_jetten`, is the registered trade-off. All three judge verdicts give the reason
  "No corrected sentence given", and the rubric was not changed.
- **Decision (registered rule):** aux5 ships and the phone pack is migrated to it. aux3 stops being shipped.
- **Deviation:** aux3's code (`check_lines`, the aux3 golden fixture) is not yet removed or refused, because the
  aux3 fixture underlies the shared goldens. No shipped pack names aux3. Refusing it in `CHECKS_WITHDRAWN` is the
  follow-up cleanup.
- This ends the haben/sein work (§27.4). Open items for the German-review list: the 5 "Correct:" lines of §27.3 are
  moot under aux5. Synthetic golden prompts with subject–verb disagreement ("Hast wir …" → "Write Bist instead of
  Hast") show the reply maps the learner's form, not the subject's.

## 28. Course tutor v0 (2026-12-14, commit e48a6da): design, not yet measured

The goal stated by the user: a local guide to the open course, where the model teaches and answers from the course
material on the phone. The pack has held the course since the start: 10 *Deutsch im Blick* chapters (1,843
vocabulary rows) and 85 *Grimm Grammar* notes, 95 of them linked to chapters. Until now it was used only as
retrieval for free chat.

- **Course screen:** chapters, then each chapter's words by topic and its grammar notes (each linked to its source page).
- **Vocabulary quiz, done by code:** `lookup.quiz_items` gives the chapter's glosses, with every target the course
  gives for the same gloss (bracket text and punctuation aside). Items with "/" or "…" are left out (115 of 1,843).
  `quiz_check` answers right, case (only capital letters differ), article (no article) or wrong. The model is not
  called. The same design as §27: what code can decide, code says.
- **Lesson chat:** the model gets `lesson_context` (chapter, level, course, grammar topics) through
  `prompts/lesson.md`, and grounding with `unit=`. Grammar notes come only from that chapter's linked notes, up to 2,
  even when no word fact matched. Facts style 2 sent no notes (`note_k` 0, §21). In lesson chat they come back,
  restricted to the chapter. This choice is not measured yet: §21 found that notes taken out cost preposition-case
  questions (0.604 → 0.250), and that an unrelated note caused a wrong answer.
- **Reply language:** a setting, English by default, applied through `prompts/reply_language.md`. The assistant
  prompt's rule defers to it. Seen on the phone (2026-12-14, aux3 build): two replies came back in Italian to German
  and English messages. This change alters the app system prompt (its sha), so later bench runs with `--system app`
  are not comparable byte for byte with earlier ones.
- **Parity:** `pack_golden_course.json` holds 10 chapters, 7,874 quiz checks and 100 lesson groundings, replayed by
  jest. Planted defects fail it (chapter filter removed: 43 failures; checker broken: 1 test covering all checks).
- **Next (to register before running):** a lesson-question set written from the chapter notes, with references from
  the notes. Lesson chat vs free chat on the same questions. A reply-language rule (share of replies in the set
  language when the learner writes German). This is the measurement that step 3 (fine-tuning) would target.

### 28.1 Phone test of v0 (2026-12-14, aux5 build, user screenshots)

- **As designed:**
  - haben/sein reply ("Write sind instead of haben" + footer), and "Ich habe gestern ein Buch gelesen." answered by
    the model as correct;
  - Spanish reply when Español is set and the learner writes German;
  - Course list and chapter screens, with Grimm links opening;
  - quiz verdict ("sink" ← "das Gebäude": "Not quite. The course says: das Waschbecken (Waschbecken)").
- **Defects:**
  - **D1** While a quiz runs, every message is graded as an answer. The learner had to Leave to ask a question, so
    the lesson-chat steps ran as free chat.
  - **D2** In free chat, "How do modal verbs work?" got no grounding at all (facts style 2: `note_k` 0, and no word
    fact). Granite invented: "können is formed by adding -en to the infinitive können". Inside a chapter, a topic
    taught in another chapter (dative, Perfekt in Kapitel 2) also got no note.
  - **D3** Kapitel 1 shows 24 grammar notes, but there are 12. The course has both `toc1.html` and `toc01.html`, and
    `grimm.add_grammar` linked each note twice.

### 28.2 Topic routing (pack config "topics": 1) and fixes

- **What it does** (`lookup.topic_notes`, `course_pointer`, ported in `pack.ts`):
  - Aliases are the heads of the course-linked note titles, from both the English and the German half. There are 75
    aliases.
  - Single-verb pages are excluded. So are `TOPIC_SKIP` words: fragen, wissen, verben, plural, articles.
  - A German alias must start with a capital letter ("Perfekt", not the adjective "perfekt").
  - Quoted text does not count.
  - A message that names one of these topics, and no other word the picker takes, gets that topic's notes from any
    chapter. It gets up to 2 sections, ordered by the chapter that teaches the topic first, or else that note's
    opening section.
  - Under the model's reply, the app adds a line written by code: "From the course: {chapter} teaches this ({note})."
    The line is left out when the current chapter already teaches the topic.
  - The feature is opt-in per pack (`migrate --topics 1`). Packs without the key do not route. jest checks this on
    all 72 golden cases.
- **Where it fires** (pack `de.pack.v2f2aux5t1.sqlite`, sha 2eb6c07b…):
  - German learner sentences (S4 corpus: right, synth, real): 0/11,658. Before the capital-letter rule it was 9,
    all "perfekt".
  - Question sets S, S2, S3, S4, B, C, F, H, heldout4 and the retrieval dev prompts: 0 items routed.
  - Before the other-word and quoted-word rules, 47/240 of set C ("Which article…"), 6/56 of set B and 18/112 of
    heldout4 (Perfekt-auxiliary questions about a named verb) were routed.
  - So the measured bench sets keep their grounding, byte for byte.
- **Fixes:**
  - D1: a message ending in "?" during a quiz goes to the tutor, and the quiz word stays open.
  - Leaving a lesson now says so.
  - D3: `unit_notes` groups by note (the shipped pack is unchanged), and the builder links each note once.
- **Parity:**
  - `pack_golden_course.json` gains 72 topic cases (24 prompts × free, dib-02, dib-07), 31 of them with a pointer.
    Controls ("Das ist perfekt.", a quoted word, word questions, "Ich habe viele Fragen.") route nowhere.
  - jest 3743/3743, pytest 106.
  - Planted defects each fail 3 tests: the capital-letter rule removed, and the other-word rule removed.
- **Not measured:** whether the routed notes improve the answers. Seen in the desktop grounding: "How do modal verbs
  work?" now gets two sections from the Modalverben note, with Kapitel 4 named. The §28 measurement (a lesson/topic
  question set with references from the notes; routed vs unrouted) decides this.

### 28.3 Second phone test: the model copies code-written lines (2026-12-14)

- **What the screenshots showed:** after the first pointer line, Granite wrote its own "From the course:" lines with
  chapters that do not exist:
  - "Kapitel 2: Die Familie teaches this (Das Perfekt)";
  - "Kapitel 1: Die Grundlagen … (Die Artikel)" under the "Haus" question, which has no pointer;
  - "Kapitel 3: Die Schule … (Der Akkusativ)" inside Kapitel 2, where code gives no pointer.
- **Cause:** the app sent its own lines to the model as part of the chat history.
- **Fix:**
  - `ChatMessage` gains `aside` (a code line shown under a reply: the pointer, the check's footer) and `code` (an
    app message: quiz, lesson notices, quiz answers).
  - `llm.modelHistory` sends neither to the model.
  - `llm.withoutCodeLines` drops any "From the course:" or "(Checked by iBeto" line the model writes.
  - Guarded in `__tests__/tutor.test.ts`. A planted defect (no filtering) fails it.
- **Self-test:** the turn logic moved from `App.tsx` to `src/tutor.ts`, so the chat screen and the new on-device
  self-test (`src/selftest.ts`, driven by `scripts/phone_selftest.sh`) run the same code. The phone checks can now
  be run and read from the Mac, without the learner typing anything.

### 28.4 First on-device self-test (2026-12-14, script scripts/phone/course_v1.json, 23 steps, 316 s)

Transcript: `docs/research/data/stage28/selftest_course_v1.json` (pack sha 2eb6c07b…, build de718f5).

- **Code parts, all as designed:**
  - Pointers appear exactly where code should put them: free chat modal, dative, Perfekt and Akkusativ; dative
    inside Kapitel 2.
  - No pointer where none is due: Akkusativ inside Kapitel 2, "Das ist perfekt.", "Haus".
  - 0 of 12 model replies contain a "From the course:" line (§28.3 fix).
  - Quiz verdicts right/article/right. Haben/sein verdict as before. Replies are in Spanish when Spanish is set.
- **Model content, read by the author (not judged, not a rate):** 4 of 12 replies have no error I found ("Das ist
  perfekt", dative in the lesson, "Ich sehe den Professor", the Spanish book reply). The others contain false
  grammar, even with the right note in the prompt:
  - Perfekt: "past participle = stem + -en for most verbs", and "sein for perception and psychological states".
  - Akkusativ (in German): the examples "Ich helfe meinem Bruder" and "Sie spricht mit ihrem Freund" are dative, and
    "Ich schaue dir an" is wrong.
  - Accusative inside Kapitel 2: "die for feminine and neuter", "eine for neuter". The chapter's note with the article
    table was in the prompt (1,122 chars).
  - "Why?" after the code verdict: "sehen, hören, wissen take sein".
  - Smaller slips: "ein Brief" (accusative), "das Essen proben", modal list mixing conjugated forms.
- **Reading:** routing gets the right course material to the model, but Granite 4.0 H Micro does not reliably turn
  a grammar note into correct statements. Next options: show the course's own text for topic questions (code, as
  for the quiz and the check), a stronger model under 3 GB on the same script, or fine-tuning aimed at "answer from
  the note". The self-test makes the model comparison cheap to run on the phone itself.

## 29. Review 7 of §28 and the section choice for topic questions (2026-12-14)

### 29.1 Review 7 (same model, fresh context; independent-review skill)

- **Setup:** a fresh instance got the frozen artefacts at 77c6c1a (10 sha256s, all matching) and the claims of §28.2–28.4, but not the author's reasoning.
- **Results:** it found 8 findings. The author re-ran each one, and all 8 are **CONFIRMED**.
  - **F1 (invalidates the wording of §28.4 claim 8).** "Even with the right note in the prompt" is false for most errors. The step `facts` show what was sent:
    - Perfekt got only the *usage* section (vcp_01#0). The auxiliary rule (vcp_01#3) and the formation sections were in the pack but not chosen.
    - "Why?" after the verdict got no note at all (`facts` empty).
    - Modal verbs got "Word order" and a 27-character fragment.
    - Only step 13 (articles inside Kapitel 2) is a clear case of the model contradicting a note it was given.
    - **Erratum to §28.4:** read "routing gets the right *note*, but often not the right *section*. In 1 clear case (step 13) the model contradicted a section it was given."
  - **F2.** The "0 of 12 replies copy the pointer" check could not fail: the filter ran before logging. The raw reply is now logged.
  - **F3.** `withoutCodeLines` missed bold, bulleted, quoted, other-case and Spanish pointer lines, and the streamed text was not filtered.
  - **F4.** "Perfekt, danke!", "Perfekt." and "It is imperative that I pass…" were routed to topic notes.
  - **F5.** "Was ist der Akkusativ?" in English mode was answered in German.
  - **F6.** **Erratum to §28.2:** 74 aliases, not 75.
  - **F7.** The chat screen and the self-test share `turn()`, not all of the lesson and quiz state code. App error messages reached the model.
  - **F8.** The transcript did not record the pack, the model or the prompts.
- **Limit:** same-model review; uncorrelated blind spots are not covered. No German expert was involved.

### 29.2 Fixes

- **Section choice (`lookup.topic_sections`, ported; `notes_for(topics=topic_spans)`).** It replaces "chapter order, then bm25" for topic questions:
  - Per named topic, take the section whose heading names the rest of the question. "make/form/build" asks for the forming sections (headings with form, participle, conjugat…). Otherwise take the opening section of the topic's first note.
  - With one topic, the next section of the same note follows. With several topics, one section per topic.
  - Sections under 100 characters are skipped. At most 1,800 characters in all.
- **Question or request rule.** A topic is looked up only when the message has a "?" or starts with explain/tell/describe/teach/show/help/erklär/sag/zeig.
- **"Why?" after a code verdict** is grounded with `VERDICT_WHY` ("Why does the Perfekt use this auxiliary?"). That routes to the auxiliary-rule section. The model is still called, and no pointer is added.
- **New prompt `ibeto/prompts/topic.md`** (synced as `TOPIC_PROMPT`, added to the setup when a topic note is given): at most three sentences from the note, examples from the note, say so if the note does not answer.
- **F3:** the filter strips markdown and bullets and is case-insensitive. It also catches "Del curso", "Aus dem Kurs" and "teaches this", and it is applied to the streamed text.
- **F7:** error messages are marked as code messages. **F8:** the transcript records `about` (pack sha256, model file and bytes, all four prompts), and each model step records `raw`.
- **Shared test helpers.** The fixture-pack helpers moved to `mobile/test-utils/packDb.ts`, used by both pack and tutor tests.
- **Guards:**
  - Golden: +4 topic prompts (`VERDICT_WHY`, two non-question controls, the imperative). Python asserts that the `VERDICT_WHY` grounding contains the auxiliary section, and that 7 controls route nowhere.
  - jest replays it. tutor.test checks what the model is sent: the topic prompt and note, the "Why?" grounding with and without a preceding verdict, and 8 dressed pointer lines.
  - Counts: jest 3769/3769, pytest 106, ruff, tsc and eslint clean.
  - Plants:
    - form cue removed: 3 failures;
    - question rule removed: 6;
    - `VERDICT_WHY` path removed: 1;
    - filter without `bare()`: 3.
- **Bench untouched** (Review 7's script, re-run):
  - S4 learner sentences: 0/11,658 routed.
  - S, S2, S3, S4, B, C, F, H, heldout4 and the retrieval dev prompts (997 items): 0 routed, and grounding is byte-identical with the `topics` key removed.

### 29.3 Section choice measured offline (no model)

- **Labels:** `docs/research/data/stage29/topic_section_labels.json`. Answer-bearing sections were labelled by Claude (author side, not human) before the new rule was coded.
  - The **dev** set is the 15 questions seen while diagnosing.
  - The **holdout** set is 7 questions written after the diagnosis. No rule was tuned on them.
- **Score:** a question is served if a sent section is in its label set (both for the two-topic item). Scorer `scripts/score_topic_sections.py`, output in `topic_section_score.txt`.

| set | before (77c6c1a) | after |
|---|---|---|
| dev | 9/15 | 15/15 (tuned on these) |
| holdout | 6/7 | 6/7 (same miss: "How do comparative and superlative work?" gets the opening "Expressing similarities", not "Regular adjectives") |

- **Reading:** the rule fixes the diagnosed misses and breaks no holdout item. The holdout does not show a gain: its baseline was already 6/7.

### 29.4 Self-test course_v2 on the phone

- **Run:** script `scripts/phone/course_v2.json` (the 23 steps of v1 + imperative, "Wann benutze ich den Dativ?", "Perfekt, danke!"). 28 steps in 203 s. Transcript `docs/research/data/stage29/selftest_course_v2.json`.
- **Identity:** pack sha 2eb6c07b… (recorded on the phone), model granite-4.0-h-micro-Q4_K_M.gguf.
- **Code parts:**
  - Pointers as in v1, plus the imperative and the German dative question.
  - No pointer for "Why?", "Perfekt, danke!", "Das ist perfekt." or "Haus".
  - Quiz right/article/right; verdict unchanged.
  - The raw model output contains no pointer line in 15/15 replies. This is now a real check, because `raw` is logged before the filter.
- **Sections sent:**
  - Perfekt: "The use of participle forms in constructing the conversational past" and the -d/-t stems section.
  - "Why?": the auxiliary rule and the haben/sein verb list.
  - Accusative: the direct-object definition.
  - Imperative: "Forming the imperative".
- **Model content, read by the author** (Claude; not judged, not human, one sample each at temperature 0.3):
  - **Same 12 steps as v1:** 10/12 replies have no grammar error I found (v1: 4/12).
  - **All 15 model replies:** 12/15.
  - **Remaining errors:**
    - Perfekt: "the past participle is formed by adding -t or -en to the infinitive". The ge- prefix and the stem were not mentioned; the 4-step formation section, vcp_02#5, was not sent.
    - Dative inside Kapitel 2: "'Kind' is the direct object" in "Ich gebe dem Kind einen Stern".
    - "Wann benutze ich den Dativ?": "Wen? (to whom?)"; wen is the accusative question.
  - **Fixed against v1:**
    - "Why?" now states the course's rule (change of location or state).
    - The accusative inside Kapitel 2 is now correct.
    - Modal verbs now has no mixed forms.
  - **Language:** "Was ist der Akkusativ?" was again answered in German in English mode (F5 persists: 1/13 English-mode replies). Its content was correct.
- **Not established:**
  - This is one run on a design-informed script, and the reader is the author side. The 4/12 → 10/12 change is a single-sample observation, not a measured effect.
  - Deciding it needs repeated runs, and a human or external grader on a held-out topic-question set.
  - Open: the reply-language slip on German questions, and formation questions whose answer spans more than two sections.
