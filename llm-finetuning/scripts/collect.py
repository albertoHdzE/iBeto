"""Copy the run artefacts the notebooks read into llm-finetuning/data/ (they live in ~/ibeto-data):
the training data (gzipped), both variants' loss curves, and the export-parity result."""

import csv
import gzip
import re
import shutil
from pathlib import Path

HOME = Path("~/ibeto-data").expanduser()
OUT = Path(__file__).resolve().parents[1] / "data"
ANSI = re.compile(r"\x1b\[[0-9;]*m")

for f in ("train", "valid"):
    data = (HOME / "sft/de" / f"{f}.jsonl").read_bytes()
    (OUT / f"sft_{f}.jsonl.gz").write_bytes(gzip.compress(data, mtime=0))   # reproducible bytes

with open(OUT / "training_curves.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["variant", "iter", "split", "loss"])
    for v in ("1e-5", "5e-5"):
        for line in ANSI.sub("", (HOME / f"ft/de/lora_lr{v}/train.log").read_text()).splitlines():
            if m := re.match(r"\s+(\d+)\s+val\s+([\d.]+)", line):
                w.writerow([v, m[1], "valid", m[2]])
            elif m := re.match(r"\s+(\d+)\s+([\d.]+)\s+[▲▼=]", line):
                w.writerow([v, m[1], "train", m[2]])

shutil.copy("/tmp/parity_lr1e-5.json", OUT / "export_parity_lr1e-5_it550.json")
print(sorted(p.name for p in OUT.iterdir()))

# the selected adapter's tensor shapes and config, and the base model's config (for counting by hand)
import json  # noqa: E402

from safetensors import safe_open  # noqa: E402

final = HOME / "ft/de/final"
with safe_open(str(final / "adapters.safetensors"), "np") as f:
    shapes = {k: list(f.get_slice(k).get_shape()) for k in f.keys()}
(OUT / "adapter_shapes.json").write_text(json.dumps(shapes, indent=0))
cfg = json.loads((final / "adapter_config.json").read_text())
for k in ("adapter_path", "config", "data", "model"):   # local paths stay local
    cfg[k] = Path(cfg[k]).name
(OUT / "adapter_config.json").write_text(json.dumps(cfg, indent=1))
shutil.copy(HOME / "models/granite-4.0-h-micro/config.json", OUT / "granite_config.json")

# sizes and hashes of the exported models (the files themselves stay local: 2-6 GB each)
import hashlib  # noqa: E402

gg = HOME / "ft/de/gguf"
models = {p.name: {"bytes": p.stat().st_size,
                   "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(gg.glob("*.gguf"))}
lms = Path("~/.lmstudio/models/lmstudio-community/granite-4.0-h-micro-GGUF/granite-4.0-h-micro-Q4_K_M.gguf").expanduser()
if lms.exists():
    models["community:" + lms.name] = {"bytes": lms.stat().st_size}
(OUT / "exported_models.json").write_text(json.dumps(models, indent=1))
