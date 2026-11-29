# llm-finetuning/data

The run artefacts the notebooks read. `scripts/collect.py` copies them from the local run folder.

| file | what it is | licence |
|---|---|---|
| `sft_train.jsonl.gz`, `sft_valid.jsonl.gz` | the training data, v1 (`RUNS.md`). It is generated from the German pack `pack-de-v1`: Wiktionary via kaikki.org, plus Grimm Grammar notes in the facts blocks | CC BY-SA 4.0, like the pack (see `docs/content/SOURCES.md`) |
| `training_curves.csv` | train and validation loss of both variants, parsed from the mlx-lm logs | CC BY-SA 4.0 |
| `adapter_shapes.json`, `adapter_config.json` | the selected adapter's tensor shapes and training configuration (local paths removed) | CC BY-SA 4.0 |
| `granite_config.json` | `config.json` of `ibm-granite/granite-4.0-h-micro` | Apache 2.0 (IBM) |
| `exported_models.json` | sizes and sha256 of the exported GGUF files (the files stay local) | — |
| `export_parity_lr1e-5_it550.json` | trained model vs exported phone model, on 40 validation prompts. **Not the selected adapter** (lr 1e-5 / it 550, not lr 5e-5 / it 850); no identities recorded | CC BY-SA 4.0 |
| `labels_expert_ft1.csv` | blind second labels of 80 set-4 answers. Despite the filename: **AI-assistant annotations** (Claude), not a human expert (name kept for provenance) | CC BY-SA 4.0 |
| `audit_ft1.json` | replay audit of the saved study (`scripts/audit_ft1.py`), with source sha256 | CC BY-SA 4.0 |
| `parity_prompts_dev.json` | 80 rendered development prompts for export parity (24 validation examples + set 4 `german`/`sentence`, spent) | CC BY-SA 4.0 |
| `export_parity_lr5e-5_it850_dev_2026-11-28.json` | selected-checkpoint development parity, every stage identified by sha256 | CC BY-SA 4.0 |
| `sft_v2_build_report_2026-11-28.json` | data v2 build ledger (reconciled), coverage check, review queue of verb frames. The data itself was NOT written: the gate fails (no verb frame approved by a German reviewer) | CC BY-SA 4.0 |
| `export_parity_lr5e-5_it850_dev_repeat_2026-11-28.json` | the same parity run with every stage repeated (repeatability baseline) and base/fused weights hashed | CC BY-SA 4.0 |
| `runtime_fidelity_base_2026-11-28.json` | base model next-token log-probs: mlx-lm (bf16, float32, corrected clamp) and llama.cpp against the transformers reference (float32) | CC BY-SA 4.0 |
