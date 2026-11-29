"""Build every notebook from its builder, execute it in place, then check that each number
typed in the prose appears in the notebook's outputs.

    uv run --group eval python llm-evaluation/scripts/build_all.py [NN ...]
"""

from __future__ import annotations

import re
import runpy
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent
NB_DIR = HERE.parent / "notebooks"
# decimals with at most 3 integer digits, not part of a name ("llama-3.3", "v1.2") or an id
NUM = re.compile(r"(?<![\w.#/\-])[-+−]?\d{1,3}\.\d+(?![\d.])")


def prose_numbers_missing(nb) -> list[str]:
    """Decimals typed in markdown that no output contains (at their printed precision)."""
    outs = []
    for c in nb.cells:
        if c.cell_type == "code":
            for o in c.get("outputs", []):
                outs.append(o.get("text", "") + str(o.get("data", {}).get("text/plain", ""))
                            + str(o.get("data", {}).get("text/html", "")))
    blob = "\n".join(outs)
    found = {float(x.replace("−", "-")) for x in NUM.findall(blob)}
    missing = []
    for c in nb.cells:
        if c.cell_type != "markdown" or "[PUBLISHED]" in c.source or "[OBSERVED]" in c.source:
            continue
        for x in NUM.findall(c.source):
            v, d = float(x.replace("−", "-")), len(x.split(".")[1])
            if not any(round(f, d) == round(v, d) for f in found):
                missing.append(x)
    return missing


def main(only: list[str], scripts: Path = HERE) -> None:
    """scripts: a series' builder folder (llm-evaluation/scripts or llm-finetuning/scripts)."""
    nb_dir = scripts.parent / "notebooks"
    sys.path.insert(0, str(HERE))       # _nb lives here; the other series' builders import it
    builders = sorted(scripts.glob("build_nb*.py"))
    bad = 0
    for b in builders:
        num = b.stem.replace("build_nb", "")
        if only and num not in only:
            continue
        runpy.run_path(str(b), run_name="__main__")
        path = next(nb_dir.glob(f"{num}-*.ipynb"))
        nb = nbformat.read(path, as_version=4)
        NotebookClient(nb, timeout=600, kernel_name="python3",
                       resources={"metadata": {"path": str(nb_dir)}}).execute()
        nbformat.write(nb, path)
        miss = prose_numbers_missing(nb)
        print(f"{path.name}: executed; prose numbers not found in outputs: {miss or 'none'}")
        bad += bool(miss)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
