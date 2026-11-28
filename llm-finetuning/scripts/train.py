"""Run one pre-declared LoRA variant: expands ~ in the config's paths, then calls mlx-lm.

uv run --group ft python llm-finetuning/scripts/train.py llm-finetuning/configs/lora_lr1e-5.yaml
The training log (train/validation loss) is written next to the adapter as train.log.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

cfg = yaml.safe_load(Path(sys.argv[1]).read_text())
for k in ("model", "data", "adapter_path"):
    cfg[k] = str(Path(cfg[k]).expanduser())
out = Path(cfg["adapter_path"])
out.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
    yaml.safe_dump(cfg, f)
with open(out / "train.log", "w") as log:
    p = subprocess.run([sys.executable, "-m", "mlx_lm", "lora", "--config", f.name],
                       stdout=log, stderr=subprocess.STDOUT)
print(f"exit {p.returncode}; log: {out / 'train.log'}")
sys.exit(p.returncode)
