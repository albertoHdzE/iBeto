"""Does the phone model (fused, GGUF, Q4_K_M, run by llama.cpp in LM Studio) behave like the
model that was trained (mlx, bf16 base + adapter)? Greedy answers to validation prompts from both;
reports how often each reproduces the target answer exactly, and how often the two agree.

uv run --group ft python llm-finetuning/scripts/export_parity.py <adapter_dir> <lmstudio_id> [n] [out.json]
"""

import json
import random
import sys
from pathlib import Path

from mlx_lm import generate, load
from mlx_lm.sample_utils import make_sampler

from ibeto.llm.lmstudio import LMStudioBackend
from ibeto.llm.manager import load_model

adapter, lms_id = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 40
out = Path(sys.argv[4]) if len(sys.argv) > 4 else None
rows = [json.loads(x) for x in open(Path("~/ibeto-data/sft/de/valid.jsonl").expanduser(), encoding="utf-8")]
rows = random.Random(0).sample(rows, min(n, len(rows)))

model, tok = load(str(Path("~/ibeto-data/models/granite-4.0-h-micro").expanduser()), adapter_path=adapter)
greedy = make_sampler(temp=0.0)
mlx_out = [generate(model, tok, tok.apply_chat_template(r["messages"][:2], add_generation_prompt=True),
                    max_tokens=120, sampler=greedy).strip() for r in rows]
del model

load_model(lms_id)
be = LMStudioBackend(model=lms_id, temperature=0.0, enable_thinking=False, max_tokens=120)
gguf_out = ["".join(be.stream(r["messages"][:2])).strip() for r in rows]

target = [r["messages"][2]["content"] for r in rows]
res = {"n": len(rows),
       "mlx_exact": sum(a == t for a, t in zip(mlx_out, target)),
       "gguf_exact": sum(a == t for a, t in zip(gguf_out, target)),
       "mlx_gguf_agree": sum(a == b for a, b in zip(mlx_out, gguf_out)),
       "items": [{"kind": r["meta"]["kind"], "user": r["messages"][1]["content"], "target": t, "mlx": a, "gguf": b}
                 for r, t, a, b in zip(rows, target, mlx_out, gguf_out)]}
print({k: v for k, v in res.items() if k != "items"})
for it in res["items"]:
    if not (it["mlx"] == it["gguf"] == it["target"]):
        print(f'- [{it["kind"]}] {it["user"]}\n    target {it["target"]}\n    mlx    {it["mlx"]}\n    gguf   {it["gguf"]}')
if out:
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
