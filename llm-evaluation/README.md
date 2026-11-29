# llm-evaluation — evaluating an LLM application, on a real one

Nine notebooks that apply the theory of **evaluating LLM applications** to iBeto, an offline
language tutor that runs a 3-billion-parameter model (Granite 4.0 H Micro) on a phone and grounds
its answers in a verified language pack.

The theory comes from the EVA track of the author's learning project (Shankar & Husain,
*Evals for AI Engineers*, O'Reilly; book, no link) plus the papers below. Every lesson is applied
to iBeto's own stored runs, so each method is shown on a real question it had to answer.

| notebook | lesson (EVA = book chapter) | the question it answers on iBeto |
|---|---|---|
| [00 — What an eval is](notebooks/00-what-an-eval-is.ipynb) | 1–2 (EVA 1–2) | why one wrong answer on a phone needs more than a unit test; traces; the three gulfs |
| [01 — Error analysis](notebooks/01-error-analysis.ipynb) | 3 (EVA 3) | 120 answers read and coded: the tutor's failure taxonomy, frequency × harm, saturation |
| [02 — Agreement](notebooks/02-agreement-kappa.ipynb) | 4 (EVA 4) | Cohen's kappa: two judges, judge vs expert, you vs the expert |
| [03 — The LLM judge](notebooks/03-the-llm-judge.ipynb) | 5, 5b (EVA 5) | TPR/TNR, the corrected pass rate, the bootstrap, ship or not |
| [04 — Many tries](notebooks/04-many-tries.ipynb) | 6 | pass@k vs pass^k: a tutor must be right every time |
| [05 — Retrieval](notebooks/05-retrieval.ipynb) | 8 (EVA 7) | the pack as a retriever: was the fact found, and was it used? |
| [06 — Comparing fairly](notebooks/06-comparing-fairly.ipynb) | 10 (EVA 9) | paired differences, clustered errors, power, the winner's curse |
| [07 — Every step, every change](notebooks/07-every-step-every-change.ipynb) | 7, 9–11 (EVA 6, 8–11) | stage grading, a validated code check, a confounder, the CI gate |
| [08 — Improve](notebooks/08-improve-cheapest-first.ipynb) | 12 (EVA 12) | which fixes worked, and why fine-tuning is the next rung |

Each notebook follows the same shape: a question → the real object (a trace, a table) → **stop and
predict** → computation → result → a control or caveat → glossary, two self-checks, *your turn*, and
a **what this licenses / what it does not** box.

## Findings the series reached (all reproducible from the stored runs)

- With the language pack, every wrong answer in the app's setup had the needed fact **in its
  prompt** (19 of 19): the remaining errors are the model's, not retrieval's (05).
- The pack's gain is real when compared **paired** (+0.181, CI excludes 0) and invisible unpaired
  (06); prompt placement and wording changes have no detectable effect (06, 08).
- The judge agrees with expert labels at κ = 0.76; its error rates change the reported pass rate in
  *both* directions depending on the true rate (03).
- With 12 questions per set, the tutor's true pass rate is known only within a wide band (03, 06).
- An attractive hypothesis from a few traces, "German replies flip the gender", is **not supported**
  on 414 answers (01 → 07).
- Retrieval looks perfect only because every benchmark question quotes its word; without quotes the
  word picker finds the target in about 1 of 12 questions (05, 07).

## Provenance

Every number carries a badge: **[PUBLISHED]** (book or paper), **[ARTIFACT REPLAY]** (a stored file,
sha256 printed), **[RECOMPUTED]** (derived here), **[EXPERT LABELS]** (Claude acting as the domain
expert, blind to the judge, *not yet audited by a human*), **[OBSERVED]** (seen once in the app),
**[HYPOTHESIS]**.

| data | what it is |
|---|---|
| `docs/research/data/*.json` | benchmark runs (`scripts/bench_correctness.py`): answers + judge verdicts |
| `data/labels_expert.csv` | 120 randomly drawn German answers, labelled PASS/FAIL with open-coding notes |
| `data/labels_expert_judge.csv` | the judge's verdict on those 120 (written by notebook 02) |
| `data/phone_models_judge_gemma.json` | a second judge (gemma-4-12b, 16/16 controls) replayed on the phone-model answers |
| `data/grounding_snapshot.json` | what the published pack (`pack-de-v1`) retrieves for every German question |

## Run it

```bash
uv sync --group eval
uv run --group eval --with jupyterlab jupyter lab llm-evaluation/notebooks
# rebuild + execute every notebook from its builder, and check prose numbers against outputs:
uv run --group eval python llm-evaluation/scripts/build_all.py
```

Edit `scripts/build_nbNN.py`, never the notebooks. The metrics live in `ibeto/eval/metrics.py`;
`tests/test_eval_metrics.py` checks them against the learning project's reference implementation
when it is present.

## Sources

- Shankar, S. & Husain, H. *Evals for AI Engineers*. O'Reilly (book, no link).
- Chen et al. 2021, *Evaluating Large Language Models Trained on Code* — pass@k: https://arxiv.org/abs/2107.03374
- Yao et al. 2024, *τ-bench* — pass^k: https://arxiv.org/abs/2406.12045
- Zheng et al. 2023, *Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena*: https://arxiv.org/abs/2306.05685
- Miller 2024, *Adding Error Bars to Evals*: https://arxiv.org/abs/2411.00640

Next in the same format: [`llm-finetuning/`](../llm-finetuning/README.md), the fine-tuning rung that notebook 08 justifies, run and evaluated (it did not pass its pre-registered test).
