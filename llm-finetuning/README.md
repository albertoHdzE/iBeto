# llm-finetuning: fine-tuning an LLM application, on a real one

Six notebooks that apply the theory of **fine-tuning LLMs** to iBeto, an offline language tutor
that runs Granite 4.0 H Micro (3.19 B parameters) on a phone and grounds its answers in a verified
language pack. They follow `llm-evaluation/`, which ended with "fine-tuning is the next rung". This is
that rung, planned, run, and evaluated with the same method.

The theory is the FT track of the author's learning project:
- Raschka, *Build a Large Language Model (From Scratch)*, Manning, ch. 6–7 and App. E (book, no link);
- Alammar & Grootendorst, *Hands-On Large Language Models*, O'Reilly, ch. 10–12 (book, no link);
- the papers listed under Sources below.

| notebook | lesson | the question it answers on iBeto |
|---|---|---|
| [00 — Why fine-tune](notebooks/00-why-fine-tune.ipynb) | 1, 9 | what a fine-tune may change (behaviour, not facts), and the test written before training |
| [01 — Instruction data](notebooks/01-instruction-data.ipynb) | 3, 7 | 2,094 examples from pack facts: masking, filters, the defects they caught, leakage |
| [02 — LoRA by hand](notebooks/02-lora-by-hand.ipynb) | 5, 6 | 6,016,000 trained entries counted matrix by matrix; mlx's `scale` vs the paper's α/r |
| [03 — Training curves](notebooks/03-training-curves.ipynb) | 4 | two learning rates, early stopping, why a loss of 0.05 says little |
| [04 — Adapter to phone](notebooks/04-adapter-to-phone.ipynb) | 10, 6 | fuse → GGUF → Q4_K_M: is the phone model still the trained model? |
| [05 — Did it work?](notebooks/05-did-it-work.ipynb) | 9 | the pre-registered test on 112 new questions, the judge re-validated, regression |

## The result

**The fine-tune failed its pre-registered success criterion, and it is not shipped.** ("Does not
work" is the registered decision label; no overall improvement was demonstrated, which is not proof
of no effect.)

> **Audit correction, 2026-11-28.** An external review and a replay audit of the saved artefacts
> changed the diagnosis: see [ERRATUM_2026-11-28.md](ERRATUM_2026-11-28.md) and
> [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md). The training data held **no** auxiliary
> learner sentences, some sentences had wrong noun morphology or were grammatical plurals labelled
> wrong, the judge rubric ignores omissions, the second labels are **AI-assistant annotations**
> (not a human expert), and the stored parity check was on a different adapter.

- **Primary result:** on held-out set 4, the paired difference (fine-tuned − base) is about zero,
  and its 95 % interval includes zero (notebook 05).
- **What it taught:**
  - correcting false premises; on the old traps a few French and Japanese answers also improved
    (*problème*, verb position), one Japanese answer got worse (*を*), and one Spanish one improved
    (*actual*): limited transfer evidence, not established transfer;
  - stating genders.
- **What it broke:** it reproduces its about twenty training templates where they do not fit
  (*template collapse*, a provisional descriptive hypothesis, not an isolated cause):
  - learner sentences with error types the data never showed;
  - fluent German answers;
  - participles.
- **The judge,** validated on the base model, looks **too lenient on the fine-tune's style**.
  AI-assistant annotations (blind, by Claude; not human) agree with it at κ = 0.73 on fine-tuned
  answers, against 1.00 on base answers: disagreement between graders, not measured accuracy.
- **The older test sets all improve** (no regression detected; not proof of no forgetting), because
  they ask only the shape the fine-tune learned (a quoted word in English). Evaluating on them alone
  would have shipped a broken tutor.

**Next** (revised 2026-11-28; the draft plan is [DRAFT_PROTOCOL_ft2.md](DRAFT_PROTOCOL_ft2.md)):

1. retrieval for unquoted words (retrieval v2 is implemented; it needs a migrated pack release);
2. a retrieval-only development experiment before any training;
3. data v2 only if needed: it must pass the coverage gate and German human review (MERLIN's
   licence is verified; it is not ingested);
4. DPO is **deferred** until coverage, correctness, evaluation and selected-artefact parity are repaired;
5. a new sealed held-out set 5, because set 4 is spent.

## Provenance

Every number carries the badges of `llm-evaluation/`: [PUBLISHED], [ARTIFACT REPLAY], [RECOMPUTED],
[EXPERT LABELS], [OBSERVED], [HYPOTHESIS].

| file | what it is |
|---|---|
| `PREREGISTRATION.md` | the test, written and committed before any training data existed |
| `RUNS.md` | data hashes, the variants, the checkpoint chosen and why, the export; written before set 4 was run |
| `configs/` | the two pre-declared LoRA variants (mlx-lm) |
| `data/` | the training data (gzipped), loss curves, adapter shapes, export parity, AI-assistant annotations (`labels_expert_ft1.csv`, original name kept), audit replay (see `data/README.md`) |
| `ERRATUM_2026-11-28.md` | dated corrections after the evaluation and review |
| `REVIEW_BRIEF.md`, `REVIEW_RESPONSE.md`, `CLAUDE_HANDOFF.md`, `IMPLEMENTATION_REPORT.md` | the external review cycle |
| `DRAFT_PROTOCOL_ft2.md` | the next experiment, as a draft (not a pre-registration) |
| `docs/research/data/ft1_*.json` | the evaluation runs: base vs fine-tuned, answers and judge verdicts |

## Reproduce it

```bash
uv sync --group ft --group eval
uv run python llm-finetuning/scripts/audit_ft1.py --check-anchors --out /tmp/audit_ft1.json   # replay (offline)
# data v1 was built at commit 7055083; today's generator is data v2 (gated) and refuses to overwrite:
uv run python scripts/make_sft_data.py --pack <pack> --out <new dir>
uv run --group ft python llm-finetuning/scripts/train.py llm-finetuning/configs/lora_lr5e-5.yaml
llm-finetuning/scripts/export.sh <adapter_dir> <name>    # needs llama.cpp (LLAMA_CPP=...)
uv run --group eval python llm-finetuning/scripts/build_all.py   # rebuild + execute the notebooks
```

Edit `scripts/build_nbNN.py`, never the notebooks. The builders share their helpers with
`llm-evaluation/`; that series' `_nb.py` owns them.

## Sources

- Hu et al. 2021, *LoRA: Low-Rank Adaptation of Large Language Models*: https://arxiv.org/abs/2106.09685
- Dettmers et al. 2023, *QLoRA: Efficient Finetuning of Quantized LLMs*: https://arxiv.org/abs/2305.14314
- Zhou et al. 2023, *LIMA: Less Is More for Alignment*: https://arxiv.org/abs/2305.11206
- Rafailov et al. 2023, *Direct Preference Optimization*: https://arxiv.org/abs/2305.18290
- Ouyang et al. 2022, *Training language models to follow instructions with human feedback*: https://arxiv.org/abs/2203.02155
- Base model: IBM Granite 4.0 H Micro (Apache 2.0): https://huggingface.co/ibm-granite/granite-4.0-h-micro
- Tools: mlx-lm (https://github.com/ml-explore/mlx-lm), llama.cpp (https://github.com/ggml-org/llama.cpp)
