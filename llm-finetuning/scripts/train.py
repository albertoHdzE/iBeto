"""Run one pre-declared LoRA variant: expands ~ in the config's paths, then calls mlx-lm.

uv run --group ft python llm-finetuning/scripts/train.py llm-finetuning/configs/lora_lr1e-5.yaml
The training log (train/validation loss) is written next to the adapter as train.log.

Before any (re)training on Granite 4.0 H, build a model dir whose config pins the reference Mamba clamp
(weights and tokenizer are symlinked, only config.json differs) and point the config's `model:` at it:

uv run --group ft python llm-finetuning/scripts/train.py --reference-model-dir \
    ~/ibeto-data/models/granite-4.0-h-micro ~/ibeto-data/models/granite-4.0-h-micro-reftsl
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

# The reference implementation (transformers GraniteMoeHybrid) uses time_step_limit (0.0, inf)
# when the config does not set it; mlx-lm 0.32.2 defaults to (0.001, 100.0). Measured
# 2026-11-28 (llm-finetuning/data/runtime_fidelity_base_2026-11-28.json): with the mlx default,
# next-token log-probs diverge from the reference (median 3.2 nats, up to 11.9, growing with length);
# with (0.0, inf) top-1 agrees 20/20, median gap 0.18, max 0.43. ft1 was trained with the mlx default.
REFERENCE_TIME_STEP_LIMIT = (0.0, float("inf"))


def fidelity_problem(model_dir: Path) -> str | None:
    """None if mlx-lm builds this model like the reference; else what differs and how to fix it."""
    import json

    config = json.loads((model_dir / "config.json").read_text())
    if config.get("model_type") != "granitemoehybrid":
        return None
    from mlx_lm.models.granitemoehybrid import ModelArgs
    tsl = tuple(ModelArgs.from_dict(config).time_step_limit)
    if tsl != REFERENCE_TIME_STEP_LIMIT:
        return (f"mlx-lm would use time_step_limit {tsl}, the reference uses {REFERENCE_TIME_STEP_LIMIT}: training "
                f"would optimise a different forward pass than the one evaluated. Fix: a model dir whose config.json "
                f"sets \"time_step_limit\": [0.0, Infinity] (symlink the weights), or an mlx-lm with the reference "
                f"default; then re-run export_parity.py logprobs/compare-logprobs to confirm.")
    return None


def reference_model_dir(src: Path, dst: Path) -> Path:
    """dst = src with config.json setting the reference time_step_limit; every other file is a symlink.
    Refuses to overwrite. The written value is checked through mlx-lm's own ModelArgs (fidelity_problem)."""
    import json

    src, dst = Path(src).expanduser().resolve(), Path(dst).expanduser()
    if dst.exists():
        raise ValueError(f"refusing to overwrite {dst}")
    dst.mkdir(parents=True)
    for f in src.iterdir():
        if f.name != "config.json" and not f.name.startswith("."):
            (dst / f.name).symlink_to(f)
    config = json.loads((src / "config.json").read_text())
    config["time_step_limit"] = list(REFERENCE_TIME_STEP_LIMIT)   # json writes inf as Infinity
    (dst / "config.json").write_text(json.dumps(config, indent=2))
    if problem := fidelity_problem(dst):
        raise RuntimeError(problem)
    return dst


def main() -> int:
    if sys.argv[1] == "--reference-model-dir":
        print(reference_model_dir(Path(sys.argv[2]), Path(sys.argv[3])))
        return 0
    cfg = yaml.safe_load(Path(sys.argv[1]).read_text())
    for k in ("model", "data", "adapter_path"):
        cfg[k] = str(Path(cfg[k]).expanduser())
    if problem := fidelity_problem(Path(cfg["model"])):
        print(f"REFUSING TO TRAIN: {problem}", file=sys.stderr)
        return 3
    out = Path(cfg["adapter_path"])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        yaml.safe_dump(cfg, f)
    with open(out / "train.log", "w") as log:
        p = subprocess.run([sys.executable, "-m", "mlx_lm", "lora", "--config", f.name],
                           stdout=log, stderr=subprocess.STDOUT)
    print(f"exit {p.returncode}; log: {out / 'train.log'}")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
