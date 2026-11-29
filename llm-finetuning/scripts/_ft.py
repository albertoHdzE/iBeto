"""The llm-finetuning builders use the evaluation series' helpers (owner: llm-evaluation/scripts/_nb.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "llm-evaluation" / "scripts"))
import _nb  # noqa: E402

NB_DIR = Path(__file__).resolve().parents[1] / "notebooks"
SETUP, closing = _nb.SETUP, _nb.closing


def Notebook(filename: str):  # noqa: N802 - mirrors the owner's class name
    return _nb.Notebook(filename, NB_DIR)


def header(nb, number, title, question, lessons, minutes, builder):
    _nb.header(nb, number, title, question, lessons, minutes, builder, series="ft")
