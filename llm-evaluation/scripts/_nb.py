"""Builder helpers for the llm-evaluation notebooks (edit the build_nbNN.py scripts, never
the notebooks). Each builder writes notebooks/NN-*.ipynb; build_all.py executes them."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"


class Notebook:
    def __init__(self, filename: str, nb_dir: Path = NB_DIR):
        self.path = nb_dir / filename
        self.cells: list[dict] = []

    def md(self, text: str) -> None:
        self.cells.append({"cell_type": "markdown", "metadata": {}, "id": f"c{len(self.cells):03d}",
                           "source": textwrap.dedent(text).strip("\n")})

    def code(self, text: str) -> None:
        self.cells.append({"cell_type": "code", "metadata": {}, "execution_count": None,
                           "id": f"c{len(self.cells):03d}",
                           "outputs": [], "source": textwrap.dedent(text).strip("\n")})

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        nb = {"cells": self.cells, "nbformat": 4, "nbformat_minor": 5,
              "metadata": {"kernelspec": {"display_name": "Python 3 (iBeto eval)",
                                          "language": "python", "name": "python3"},
                           "language_info": {"name": "python"}}}
        self.path.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
        return self.path


BADGES = """
**Provenance badges** on every number in this series:

| badge | meaning |
|---|---|
| **[PUBLISHED]** | printed in the book or a paper; cited, not re-derived |
| **[ARTIFACT REPLAY]** | read from a stored run of this repository (file + sha256 printed below it) |
| **[RECOMPUTED]** | derived here from those stored rows |
| **[EXPERT LABELS]** | labels written by Claude acting as the domain expert, blind to the judge, *not yet audited by a human* |
| **[OBSERVED]** | seen once in the running app (a screenshot): an anecdote, not a measurement |
| **[HYPOTHESIS]** | a claim to test, not a result |
"""


# the two series that share these helpers: (theory row, builder folder)
SERIES = {
    "eva": ("learning project, EVA track: {lessons} (Shankar & Husain, *Evals for AI Engineers*)",
            "llm-evaluation/scripts"),
    "ft": ("learning project, FT track: {lessons} (Raschka, *Build a LLM (From Scratch)*; Alammar & "
           "Grootendorst, *Hands-On LLMs*; papers cited inline)", "llm-finetuning/scripts"),
}


def header(nb: Notebook, number: str, title: str, question: str, lessons: str, minutes: str,
           builder: str, series: str = "eva") -> None:
    theory, folder = SERIES[series]
    nb.md(textwrap.dedent(f"""
    # {number} — {title}

    **Question.** {question}

    | | |
    |---|---|
    | theory | {theory.format(lessons=lessons)} |
    | the app | iBeto, an offline language tutor running a 3-billion-parameter model on a phone |
    | builder (edit this, not the notebook) | `{folder}/{builder}` |
    | reading time | {minutes} |
    """) + BADGES)


SETUP = r'''
# --- Setup (identical in every notebook) --------------------------------------
import json, math, random
from collections import Counter
import numpy as np, pandas as pd, matplotlib.pyplot as plt
from IPython.display import display, Markdown
from ibeto.eval import metrics as M
from ibeto.eval.runs import DATA, EVAL_DATA, FT_DATA, REPO, load, load_bench, rows, sha256

plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "font.size": 10})
pd.set_option("display.max_colwidth", 110); pd.set_option("display.width", 140)
PASS_C, FAIL_C, NEUTRAL_C, ACCENT_C = "#2e7d32", "#c62828", "#78909c", "#1565c0"

def artefact(path):
    """Print the provenance line for a stored file."""
    print(f"[ARTIFACT REPLAY] {path.relative_to(REPO)}  sha256 {sha256(path)[:16]}…")
'''


def closing(nb: Notebook, glossary: dict, questions: list[tuple[str, str]],
            licensed: list[str], not_licensed: list[str], your_turn: str) -> None:
    g = "\n".join(f"| **{k}** | {v} |" for k, v in glossary.items())
    nb.md("## Glossary\n\n| term | meaning |\n|---|---|\n" + g)
    q = "\n\n".join(f"**Q{i + 1}.** {a}\n\n<details><summary>Answer</summary>\n\n{b}\n\n</details>"
                    for i, (a, b) in enumerate(questions))
    nb.md("## Check yourself\n\n" + q)
    nb.md("## Your turn\n\n" + textwrap.dedent(your_turn).strip())
    lic = "\n".join(f"- {x}" for x in licensed)
    nol = "\n".join(f"- {x}" for x in not_licensed)
    nb.md(f"""
> **What this licenses**
>
{textwrap.indent(lic, '> ')}
>
> **What it does not**
>
{textwrap.indent(nol, '> ')}
""")
