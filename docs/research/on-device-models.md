# On-device (phone) model go/no-go — 2026-11-27

Goal: an open iPhone + Android app that tutors languages fully offline. Engine
target is llama.cpp (runs on both), so candidates were tested as **GGUF Q4_K_M**
through LM Studio on the M3 Ultra (same weights a phone would load; speed on a
phone must be measured on-device, not here).

## Method

`scripts/bench_correctness.py`: 21 traps (5 original "core" + 16 tutor traps:
false friends, non-Latin vocabulary, grammar facts, false premises, one
invented word), n=3 at temperature 0.7, `max_tokens=160`, thinking off.

Grading: a judge model scores each answer PASS/FAIL against a written reference
(`REF`). A judge is only used after reproducing 16/16 hand-graded verdicts
(`JUDGE_CONTROLS`, real answers from these runs). Results:

| judge | controls | verdict |
|---|---|---|
| llama-3.3-70b-instruct | 16/16 | **primary** (different family from every candidate) |
| gemma-4-12b-it-mlx | 16/16 | second opinion |
| mistral-small-3.2-24b | 14/16 | rejected (graded the question's premise, not the answer) |
| qwen3.5-27b distill | 0/16 | rejected (ignores output format, reasons instead) |

Inter-judge agreement (llama vs gemma, 5 models × 63 answers): **294/315**.
Gemma is stricter; the disagreements are borderline answers, both directions.

The keyword score is kept only as a hint: it was wrong both ways (passed
"*Gift* = gift or poison", failed a correct "I don't recognize *flurpendo*").

## Results (judge = llama-3.3-70b; max 63, core max 15)

| model (Q4) | file size | keyword | **judged** | judged core | gemma judge |
|---|---|---|---|---|---|
| gemma-4-12b-it (MLX, **ceiling / current desktop**) | 6.8 GB | 63 | **61** | 14 | – |
| gemma-4-e4b | 6.3 GB | 53 | **49** | 12 | 48 |
| ibm/granite-4-h-micro | 1.9 GB | 51 | **48** | 15 | – |
| qwen3.5-4b | 3.4 GB | 59 | **47** | 13 | 43 |
| gemma-3-4b (MLX QAT) | 2.9 GB | 42 | **42** | 12 | 39 |
| llama-3.2-3b | 2.0 GB | 47 | **42** | 12 | – |
| gemma-4-e2b | 4.2 GB | 39 | **39** | 9 | 38 |
| qwen3.5-2b | 1.9 GB | 49 | **25** | 3 | 19 |

Verbatim answers + verdicts: `docs/research/data/phone_models_2026-11-27.json`.

## Findings

1. **No phone-sized model is close to the 12B.** Best phone candidates land at
   47–49/63 vs 61/63. Every one still confirms false friends ("yes, *actual*
   means actual", "*camera* can mean camera") or explains a false premise
   ("*problème* is feminine because…").
2. **Top tier is a three-way tie** within judge noise: gemma-4-e4b (but 6.3 GB —
   too large for a phone app), granite-4-h-micro (1.9 GB, best size/score),
   qwen3.5-4b (3.4 GB). Granite's language coverage for ja/ar/zh conversation
   still needs checking (multilingual probe not yet run).
3. **Below ~3B it collapses**: qwen3.5-2b says *wakaranai* = "no thanks";
   gemma-4-e2b invents "*flurpar* = to lick".
4. The errors are concentrated and repeatable (the same false friends, the
   same false-premise traps), which is the profile that **per-language
   fine-tuning + a verified-content lookup** fix; a bare small model is not a
   trustworthy tutor.

## Infrastructure fix found along the way

LM Studio ignores `chat_template_kwargs: {enable_thinking: false}` for
qwen3.5 / gemma-4 GGUF (measured: 152/160 tokens spent reasoning, empty reply),
but honors `reasoning_effort: "none"` (0 reasoning tokens).
`ibeto/llm/lmstudio.py` now sends both.

## Reproduce

```bash
uv run python scripts/bench_correctness.py --quiet --n 3 \
  --models qwen/qwen3.5-4b,ibm/granite-4-h-micro --judge llama-3.3-70b-instruct
uv run python scripts/bench_correctness.py --regrade old.json --judge gemma-4-12b-it-mlx
```

`lms load` does not accept `model@variant`; to test a non-default variant,
hard-link it as its own model (`lms import -L --user-repo ibeto-bench/<name> <file>`).

## Multilingual chat + correction probe (n=1 per probe — first look, not a measurement)

`scripts/bench_multilingual.py` (es/de/ja/fr: casual chat + gentle correction of
a sentence with known errors). Verbatim: `docs/research/data/multilingual_2026-11-27.json`.

| | granite-4-h-micro | qwen3.5-4b | gemma-4-12b |
|---|---|---|---|
| corrected sentence | right in all 4 | right in all 4 | right in all 4 |
| explanation | almost none (nothing to get wrong) | frequently **wrong**: de misses *habe→bin* and claims "in die Schule gehen" is wrong; ja calls 楽しい a noun/verb; fr "du/de la for liquids" | correct (one な/イ-adjective slip in ja) |
| defects | ja opens with 気違い (offensive) and calls the result "natural English"; one non-word in de | ja chat invents a third-person story about the user; emoji | emoji |

Reading: the differentiator is the *explanation*, not the corrected sentence.
A small model that explains confidently and wrongly is worse for a learner
than one that explains little. **granite-4-h-micro is the better base for the
European languages**; its Japanese is not acceptable, supporting per-language
bases (ja/zh/ar need their own candidates). Explanations should come from a
verified grammar-note store, with the model doing conversation + correction.

## Temperature (granite-4-h-micro, 2026-11-28)

Same 21-trap battery, n=3, judge llama-3.3-70b (16/16 controls each run).
Data: `docs/research/data/granite_temperature_2026-11-28.json`.

| temperature | judged /63 | core /15 | traps not 3/3 |
|---|---|---|---|
| 0.7 | 47 | 15 | actual_es 0/3, camera_it 0/3, maedchen_de 0/3, probleme_fr 0/3, verbfirst_ja 1/3, lowercase_de 1/3 |
| 0.3 | 51 | 15 | camera_it 0/3, maedchen_de 0/3, probleme_fr 0/3, verbfirst_ja 2/3, lowercase_de 1/3 |
| 0.0 | 51 | 15 | camera_it 0/3, maedchen_de 0/3, probleme_fr 0/3, lowercase_de 0/3 |

At 0.0 the three samples are identical, so that row is effectively n=1 per trap.
The gain (+4) comes from *actual* (0/3 → 3/3, the same error seen on the
iPhone) and the Japanese verb-position trap. The four remaining failures are
**temperature-independent knowledge errors**, verbatim at 0.0: "*camera* in
Italian means camera … a room or an image-taking device"; "*Mädchen* is
masculine"; "*problème* is feminine because…"; "German nouns don't start with a
capital unless…". Lower temperature does not fix those; only verified content
or fine-tuning can. The app now samples at 0.3 (`mobile/src/llm.ts`).
