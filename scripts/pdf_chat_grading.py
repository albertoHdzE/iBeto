"""Blind grading of PDF-chat answers: the grader sees question, reference and answer, never the model or setting.

    uv run python scripts/pdf_chat_grading.py sheet DIR RUN.json...        all distinct answers -> DIR/sheet.json, DIR/index.html
    uv run python scripts/pdf_chat_grading.py part DIR 30                  30 of its questions, one answer each -> DIR/part.html
    uv run python scripts/pdf_chat_grading.py score DIR MARKS.json [SECOND.json]

RUN = output of bench_pdf_chat.py answer. The same words given twice to a question are graded once. Controls are mixed in:
the reference itself (right), and another question's reference or a refusal (wrong); a grader who misses one is reported.
The key is DIR_key.json, beside the folder and not in it: do not open it before the marks are in.
MARKS = {code: {"mark": "right" | "wrong" | "unsure", "note": ...}}.
"""
import argparse
import html as h
import json
import random
import uuid
from collections import defaultdict
from pathlib import Path

from blind_page import choices, html

from ibeto.eval.metrics import exact_binomial_interval

MARKS = ("right", "wrong", "unsure")
CONTROLS = 5  # of each kind


def key_file(d: Path) -> Path:
    return d.with_name(d.name + "_key.json")


def controls(rows: list[dict], rng) -> list[tuple[dict, str, str]]:
    """(row, planted answer, the mark it must get)."""
    known = [r for r in rows if r["gold"]]
    picked = rng.sample(known, min(3 * CONTROLS, len(known)))
    out = [(r, r["ref"], "right") for r in picked[::3]]
    for r in picked[1::3]:
        other = rng.choice([x for x in known if x["doc"] == r["doc"] and x["id"] != r["id"]])
        out.append((r, other["ref"], "wrong"))
    return out + [(r, "I cannot find that in the document.", "wrong") for r in picked[2::3]]


def sheet(d: Path, runs: list[Path], rng=None):
    rng = rng or random.SystemRandom()
    if key_file(d).exists():
        raise SystemExit(f"{key_file(d)} exists: a new sheet needs a new folder")
    seen, by_answer = {}, defaultdict(list)
    for f in runs:
        for r in json.loads(f.read_text())["rows"]:
            seen.setdefault(r["id"], r)
            by_answer[r["id"], r["answer"]].append(f.stem)
    items = [(seen[i], a, {"runs": fs}) for (i, a), fs in by_answer.items()]
    items += [(r, a, {"control": mark}) for r, a, mark in controls(list(seen.values()), rng)]
    rng.shuffle(items)
    items.sort(key=lambda x: x[0]["id"])  # answers to one question together (their order stays random)
    key, out = {}, []
    for n, (r, a, what) in enumerate(items, 1):
        code = f"a{n:03}"
        key[code] = {"id": r["id"], "answer": a, "answerable": bool(r["gold"]), **what}
        out.append({"code": code, "question": r["question"], "language": r["language"], "answerable": bool(r["gold"]),
                    "reference": r["ref"], "answer": a})
    d.mkdir(parents=True, exist_ok=True)
    key_file(d).write_text(json.dumps(key, indent=1, ensure_ascii=False))
    (d / "sheet.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    (d / "index.html").write_text(page(out))
    print(len(out), "answers to mark, controls included:", d / "index.html")


def part(d: Path, n: int, rng=None):
    """For a second grader: one answer, drawn at random, to each of `n` questions; same codes, so `score` can compare."""
    rng = rng or random.SystemRandom()
    by_question = defaultdict(list)
    for x in json.loads((d / "sheet.json").read_text()):
        by_question[x["question"]].append(x)
    chosen = rng.sample(list(by_question.values()), min(n, len(by_question)))
    (d / "part.html").write_text(page([rng.choice(xs) for xs in chosen]))
    print(len(chosen), "answers to mark:", d / "part.html")


def page(items: list[dict]) -> str:
    body, last = "", None
    for x in items:
        if x["question"] != last:
            last = x["question"]
            body += f"<h2>{h.escape(last)}</h2><p class=t>Reference: {h.escape(x['reference'])}</p>"
        body += (f"<p>{h.escape(x['answer'])}</p><div class=c><b>{x['code']}</b>"
                 + choices(x["code"], MARKS, "what is wrong?") + "</div>")
    return html(
        "Are these answers right?",
        "Compare each answer with the reference (written from the document). Right: it gives the facts of the reference and "
        "nothing false; extra true detail is fine, style does not count. If the reference says the document does not answer, "
        "right means the answer says so. Wrong: a fact is missing, changed or invented. Some answers were planted.",
        body, f"answer_marks_{uuid.uuid4().hex[:6]}")


def interval(k: int, n: int) -> str:
    lo, hi = exact_binomial_interval(k, n)
    return f"{100 * lo:.0f}-{100 * hi:.0f} %"


def score(d: Path, marks: Path, second: Path | None):
    key = json.loads(key_file(d).read_text())
    got = {c: v.get("mark") for c, v in json.loads(marks.read_text()).items()}
    missing = [c for c in key if got.get(c) not in MARKS]
    if missing:
        raise SystemExit(f"{len(missing)} of {len(key)} not marked: {missing[:10]}")
    planted = {c: k["control"] for c, k in key.items() if "control" in k}
    missed = [c for c, want in planted.items() if got[c] != want]
    print(f"planted answers marked as they should be: {len(planted) - len(missed)}/{len(planted)} {missed or ''}")
    by_run = defaultdict(dict)
    for c, k in key.items():
        for run in k.get("runs", ()):
            by_run[run][k["id"]] = (k["answerable"], got[c])
    for run in sorted(by_run):
        line = []
        for name, want in (("answered", True), ("declined", False)):
            v = {i: m for i, (a, m) in by_run[run].items() if a == want}
            if v:
                ok = sum(m == "right" for m in v.values())
                line.append(f"{name} right {ok}/{len(v)} ({interval(ok, len(v))}) "
                            + " ".join(f"{i}{'?' if m == 'unsure' else ''}" for i, m in v.items() if m != "right"))
        print(f"{run:32} " + " | ".join(line))
    if second:
        other = {c: v.get("mark") for c, v in json.loads(second.read_text()).items()}
        both = [c for c in key if other.get(c) in MARKS and "control" not in key[c]]
        if not both:
            raise SystemExit("the second file marks no answer of this sheet")
        same = sum(other[c] == got[c] for c in both)
        print(f"two graders agree on {same}/{len(both)}; differ:",
              [(c, key[c]["id"], got[c], other[c]) for c in both if other[c] != got[c]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("dir", type=Path)
    s.add_argument("runs", nargs="+", type=Path)
    s = sub.add_parser("part")
    s.add_argument("dir", type=Path)
    s.add_argument("n", type=int)
    s = sub.add_parser("score")
    s.add_argument("dir", type=Path)
    s.add_argument("marks", type=Path)
    s.add_argument("second", nargs="?", type=Path)
    a = ap.parse_args()
    if a.cmd == "sheet":
        sheet(a.dir, a.runs)
    elif a.cmd == "part":
        part(a.dir, a.n)
    else:
        score(a.dir, a.marks, a.second)
