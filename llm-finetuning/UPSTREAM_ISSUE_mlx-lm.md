# Upstream issue for ml-explore/mlx-lm: FILED 2026-11-29 as https://github.com/ml-explore/mlx-lm/issues/2123

Filing was decided (IMPLEMENTATION_REPORT.md §13 (f)) but the assistant's permission settings block
posting to GitHub, so a person files it. Numbers: `data/runtime_fidelity_2026-11-29/` (§12).

```bash
sed '1,/^---$/d' llm-finetuning/UPSTREAM_ISSUE_mlx-lm.md > /tmp/body.md
gh issue create --repo ml-explore/mlx-lm --body-file /tmp/body.md \
  --title 'GraniteMoeHybrid: default time_step_limit (0.001, 100.0) differs from transformers (0.0, inf)'
```

---
For `ibm-granite/granite-4.0-h-micro`, whose `config.json` does not set `time_step_limit`, mlx-lm builds the Mamba mixers with `time_step_limit = (0.001, 100.0)` (the `ModelArgs` default in `mlx_lm/models/granitemoehybrid/config.py`, still the same on `main`). The reference implementation, transformers' `GraniteMoeHybridConfig` (checked in 5.13.1), defaults to `(0.0, inf)`.

The two defaults give measurably different models on longer prompts. I compared next-token log-probs against transformers in float32 on CPU, over 20 chat prompts of 436–1080 tokens:

| runtime | top-1 = transformers | median max \|Δlogp\| over the reference top-5 |
|---|---|---|
| mlx-lm 0.32.2, bf16, default `(0.001, 100.0)` | 16/20 | 3.1 nats (largest 11.9) |
| mlx-lm 0.32.2, bf16, `"time_step_limit": [0.0, Infinity]` in config.json | 20/20 | 0.18 (largest 0.43) |
| llama.cpp, bf16 GGUF | 20/20 | 0.07 |

The gap grows with length. At 128-token prefixes mlx-lm with the default is close (median 0.30); at 512 tokens top-1 disagrees on 6 of 19 prefixes. float32 with the default looks the same (16/20, median 2.9), so this is not a precision issue.

Practical consequence: LoRA fine-tuning with mlx-lm trains and validates a different forward pass than the one llama.cpp or transformers later run.

Suggested fix: default to `(0.0, float("inf"))` when the config omits `time_step_limit`, as was done for Nemotron-H in #1026.

Environment: mlx-lm 0.32.2, mlx 0.32.5, macOS arm64; transformers 5.13.1, torch 2.15.0.
