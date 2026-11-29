# llm-finetuning/data

The run artefacts the notebooks read. `scripts/collect.py` copies them from the local run folder.

| file | what it is | licence |
|---|---|---|
| `sft_train.jsonl.gz`, `sft_valid.jsonl.gz` | the training data, v1 (`RUNS.md`). It is generated from the German pack `pack-de-v1`: Wiktionary via kaikki.org, plus Grimm Grammar notes in the facts blocks | CC BY-SA 4.0, like the pack (see `docs/content/SOURCES.md`) |
| `training_curves.csv` | train and validation loss of both variants, parsed from the mlx-lm logs | CC BY-SA 4.0 |
| `adapter_shapes.json`, `adapter_config.json` | the selected adapter's tensor shapes and training configuration (local paths removed) | CC BY-SA 4.0 |
| `granite_config.json` | `config.json` of `ibm-granite/granite-4.0-h-micro` | Apache 2.0 (IBM) |
| `exported_models.json` | sizes and sha256 of the exported GGUF files (the files stay local) | — |
| `export_parity_lr1e-5_it550.json` | trained model vs exported phone model, on 40 validation prompts | CC BY-SA 4.0 |
