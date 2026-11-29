"""Build and execute the llm-finetuning notebooks with the evaluation series' builder
(one owner: llm-evaluation/scripts/build_all.py), and check the prose numbers.

    uv run --group eval python llm-finetuning/scripts/build_all.py [NN ...]
"""

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
owner = runpy.run_path(str(HERE.parents[1] / "llm-evaluation" / "scripts" / "build_all.py"))
owner["main"](sys.argv[1:], HERE)
