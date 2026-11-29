"""Versioned coverage specification for fine-tuning data, enforced AFTER every filter (grounding,
morphology, valency, deduplication, leakage) and separately on train and validation.

Two levels, deliberately distinct:
  smoke   - every required cell is present (>= 1). Says the category survived; nothing more.
  quality - per-cell minima a training set must meet before it may be published. The numbers
            are provisional development requirements written before data v2 was generated
            (2026-11-28), not validated sufficiency thresholds: meeting them does not make a
            dataset diverse or correct, it only rules out a category that is too thin to learn.
A required cell that is empty stops the build with an actionable report.
"""

from __future__ import annotations

from collections import Counter

SPEC_VERSION = "sft-coverage-v2 (2026-11-28)"
LANGS = ("en", "de")
FACT_KINDS = ("gender", "plural", "aux", "gender_premise", "aux_premise")
SENTENCE_FAMILIES = ("noun_article", "verb_aux")
STATUSES = ("error", "correct")

REQUIRED = ([f"{k}|{lang}|n/a" for k in FACT_KINDS for lang in LANGS]
            + [f"{f}|{lang}|{s}" for f in SENTENCE_FAMILIES for lang in LANGS for s in STATUSES])
OPTIONAL = [f"false_friend|{lang}|n/a" for lang in LANGS]     # reported, not gated
LEVELS = {"smoke": {"train": 1, "valid": 1}, "quality": {"train": 25, "valid": 3}}


def _kind_status(e: dict) -> str:
    return {"sentence_wrong": "error", "sentence_right": "correct"}.get(e["meta"]["kind"], "n/a")


def cells(examples: list[dict]) -> tuple[Counter, list[dict]]:
    """Counts of UNIQUE user prompts per cell, after checking each label against the content:
    a sentence example counts only if frame_family() (what the sentence actually is) and its kind
    (sentence_wrong/right) agree with its family/status labels; disagreements are returned, not
    counted. Duplicated prompts count once."""
    from ibeto.finetune.sft_data import frame_family
    seen: dict[str, set] = {}
    mismatched = []
    for e in examples:
        m = e["meta"]
        if m["family"] in SENTENCE_FAMILIES and (frame_family(e) != m["family"] or _kind_status(e) != m["status"]):
            mismatched.append({"user": e["messages"][1]["content"], "label": f"{m['family']}|{m['status']}",
                               "content": f"{frame_family(e)}|{_kind_status(e)}"})
            continue
        seen.setdefault(f"{m['family']}|{m['lang']}|{m['status']}", set()).add(e["messages"][1]["content"])
    return Counter({c: len(u) for c, u in seen.items()}), mismatched


def check(train: list[dict], valid: list[dict], level: str = "quality") -> dict:
    """Coverage report; report['ok'] is False if any required cell is below the level's minimum
    in either split. Legacy examples without 'family' metadata raise KeyError: classify them
    with ibeto.eval.audit instead of guessing."""
    if level not in LEVELS:
        raise ValueError(f"unknown coverage level {level!r} (have {sorted(LEVELS)})")
    mins = LEVELS[level]
    (ct, mt), (cv, mv) = cells(train), cells(valid)
    got = {"train": ct, "valid": cv}
    failures = []
    for split, minimum in mins.items():
        for c in REQUIRED:
            if got[split][c] < minimum:
                failures.append({"split": split, "cell": c, "have": got[split][c], "need": minimum,
                                 "empty": got[split][c] == 0})
    if mt or mv:
        failures.append({"split": "both", "cell": "label/content mismatch", "have": len(mt) + len(mv), "need": 0,
                         "empty": False})
    return {"spec": SPEC_VERSION, "level": level, "minimums": mins, "ok": not failures,
            "label_mismatches": (mt + mv)[:50], "counting": "unique user prompts, labels checked against content",
            "failures": failures,
            "counts": {s: {c: got[s][c] for c in REQUIRED + OPTIONAL} for s in got},
            "unexpected_cells": sorted(set(got["train"]) | set(got["valid"]) - set(REQUIRED) - set(OPTIONAL))}


def explain(report: dict) -> str:
    lines = [f"coverage {report['spec']}, level {report['level']} {report['minimums']}: "
             f"{'OK' if report['ok'] else 'FAILED'}"]
    for f in report["failures"]:
        lines.append(f"  {f['split']:5} {f['cell']:28} {f['have']:>4} {'<' if f['need'] else '>'} {f['need']}"
                     + ("  EMPTY" if f["empty"] else ""))
    return "\n".join(lines)
