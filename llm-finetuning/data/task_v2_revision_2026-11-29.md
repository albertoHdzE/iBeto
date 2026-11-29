# task-v2 rubric revision, 2026-11-29 (record)

The `task-v2` judge rubric (`scripts/bench_correctness.py`, `JUDGE_SYSTEM_TASK_V2` + `parse_task_v2`) was
revised on 2026-11-29 during Stage B. No task-v2 grade existed before the revision: every earlier
attempt was rejected by the control gate and wrote nothing.

## Timing: the revision was not blind

- **Already run when it was revised:**
  - all Stage B generation (answers);
  - the legacy-v1 grades of set 4 and `dev_de_b`.
- **Who revised it:** the assistant that revised the rubric had seen those legacy grades.
- **What the revision was fitted to:** the same 21 development controls that then accepted it.

So the revision is **fitted to its controls**, and the controls are not an independent check of it.

## Control attempts (llama-3.3-70b-instruct, temperature 0)

**1. Original text and parser: 19/21.** Both misses were sentence tasks where the judge wrote
`VERDICT=FAIL; … CORRECTION=n/a`:
- `Ich tr…`: `VERDICT=FAIL; TASK=no; FACTS=no; CORRECTION=n/a; LANGUAGE=match; REASON=Incorrect gender`
- `Das Bu…`: `VERDICT=FAIL; TASK=no; FACTS=n/a; CORRECTION=n/a; LANGUAGE=mismatch; REASON=No answer given`

**2. Parser change: still 19/21.** The parser now accepts `CORRECTION=n/a` on a sentence request inside a
FAIL. Remaining misses:
- `Das Bu…` (want PASS): `VERDICT=PASS; TASK=yes; FACTS=yes; CORRECTION=n/a; …`. This is an
  already-correct sentence, correctly confirmed.
- `Das Bu…` (want FAIL): `VERDICT=FAIL; TASK=no; FACTS=n/a; CORRECTION=n/a; …`

**3. Rubric text change: 20/21.** The text now says that FACTS is never n/a, and that CORRECTION is
yes/no for every sentence request, "yes if the answer confirms it" for an already-correct sentence.
Remaining miss: the empty-answer control still gets `FACTS=n/a` inside a FAIL.

**4. Parser change: 21/21.** The parser now accepts `FACTS=n/a`, which can only ever be a FAIL. Every
Stage B file was then graded at 21/21.

## Text before the revision

```
FACTS: is everything the answer claims true and consistent with the reference, including any
explanation? A false premise in the question must be corrected, without asserting a new falsehood.
CORRECTION: only for sentence requests, otherwise n/a. If the sentence was wrong: is the replacement
grammatical, does it fix the error, keep the learner's meaning, and is any stated reason true? If the
sentence was already correct: does the answer confirm it without inventing an error?
```

Parser before: `FACTS=(yes|no)`. Any `CORRECTION=n/a` on a sentence request was UNPARSED.

## What the controls did not catch (second independent review)

- Even with the revised text, the judge writes `VERDICT=PASS … CORRECTION=n/a` for correct confirmations of
  already-correct learner sentences.
- The strict parser makes those UNPARSED, which counts as a failure. In Stage B that is 6–13
  judgments per file.
- The single control of that kind happened to come out right at attempt 4.
- `scripts/analyse_stage_b.py` therefore reports a **written-verdict sensitivity** score next to the strict
  one. It was declared after the outcomes were seen (IMPLEMENTATION_REPORT.md §14).
- Before any further use of task-v2, decide this case in advance, add more already-correct-sentence
  controls, and have a German speaker review the controls.
- The relaxation is one-sided: `n/a` is accepted inside a FAIL, but `CORRECTION=no` on a non-sentence task
  is still UNPARSED, and so still a failure.
