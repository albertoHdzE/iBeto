"""Reproducible audit of a saved fine-tune study (training data, A/B runs, annotations, parity).

Runs offline: it reads saved artefacts only (no inference service, no full language pack). The
statistics are the owners' (ibeto.eval.metrics); this module adds the checks that make a replay
trustworthy: classification of training examples from their own evidence, completeness checks
that fail loudly instead of dropping rows, and alignment of A/B scores by question id.

CLI: llm-finetuning/scripts/audit_ft1.py (the study-specific inputs live there).
"""

from __future__ import annotations

import csv
import gzip
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

from ibeto.eval import metrics as M
from ibeto.finetune.sft_data import frame_family

VERDICTS = {"PASS": 1, "FAIL": 0}


class AuditError(ValueError):
    """An input that invalidates a confirmatory replay (missing, duplicate or unparsed data)."""


# ------------------------------------------------------------------ loading without silent loss
def _no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    dup = [k for k, n in Counter(keys).items() if n > 1]
    if dup:
        raise AuditError(f"duplicate JSON keys: {dup[:5]}")
    return dict(pairs)


def load_json_strict(path: Path) -> dict:
    """json.load keeps the LAST of two duplicate keys without warning; a duplicated question id
    in a run file would silently replace one result. This loader refuses instead."""
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_no_duplicates)


def load_jsonl_gz(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


# ------------------------------------------------------------------ training-data coverage
def sentence_family(example: dict) -> str:
    """Legacy (data v1) sentence family from the example's evidence, refined by frame (nom/acc for
    nouns). The classifier is the generator's owner (sft_data.frame_family): the generator having
    a branch for a frame is not evidence that any example of it survived the filters."""
    fam = frame_family(example)
    if fam == "noun_article":
        return "noun_article_acc" if " gut." in example["messages"][1]["content"] else "noun_article_nom"
    return fam


def describe(example: dict) -> dict:
    """Semantic cell of an example. New (v2) examples carry it in meta; legacy ones are classified."""
    meta = example["meta"]
    kind = meta["kind"]
    if "family" in meta:            # data v2+: explicit metadata written by the generator
        return {"kind": kind, "lang": meta["lang"], "family": meta["family"],
                "status": meta.get("status", "n/a")}
    if kind.startswith("sentence"):
        return {"kind": "sentence", "lang": meta["lang"], "family": sentence_family(example),
                "status": "error" if kind == "sentence_wrong" else "correct"}
    return {"kind": kind, "lang": meta["lang"], "family": kind, "status": "n/a"}


def coverage(examples: list[dict]) -> dict:
    cells = [describe(e) for e in examples]
    sent = [c for c in cells if c["kind"] == "sentence"]
    return {
        "n": len(cells),
        "by_kind": dict(Counter(c["kind"] for c in cells)),
        "by_lang": dict(Counter(c["lang"] for c in cells)),
        "by_kind_lang": {f"{k}|{lang}": n for (k, lang), n in
                         sorted(Counter((c["kind"], c["lang"]) for c in cells).items())},
        "sentence": {
            "n": len(sent),
            "by_status": dict(Counter(c["status"] for c in sent)),
            "by_family": dict(Counter(c["family"] for c in sent)),
            "by_family_lang_status": {f"{f}|{lang}|{s}": n for (f, lang, s), n in sorted(
                Counter((c["family"], c["lang"], c["status"]) for c in sent).items())},
        },
    }


_GENITIVE = re.compile(r"genitive: ([^;\n]+)")


_PLURAL = re.compile(r"plural: ([^;\n]+)")


def _key_fact(example: dict, rx: re.Pattern) -> list[str]:
    """Values of one key fact of the example's own word, read from its system context."""
    w = example["meta"]["word"]
    block = f"\n{example['messages'][0]['content']}"
    at = block.find(f"\n{w} — noun")
    if at < 0:
        return []
    m = rx.search(block[at:at + 400])
    return [g.strip() for g in re.split(r"\s+or\s+", m.group(1))] if m else []


def suspect_accusatives(examples: list[dict]) -> list[dict]:
    """Sentences taught as correct (in the target answer, or in the user turn of a
    'sentence_right' example) that contain 'den <lemma>' where the word's own system context gives
    a genitive ending in -n without -s (a weak or mixed noun, e.g. Student: genitive Studenten).
    A SCREEN for the lemma-copied-into-the-accusative defect, not a proof: German review decides."""
    out = []
    for e in examples:
        w, kind = e["meta"]["word"], e["meta"]["kind"]
        taught = e["messages"][2]["content"] + (e["messages"][1]["content"] if kind == "sentence_right" else "")
        if f"Ich finde den {w} gut" not in taught:
            continue
        gens = _key_fact(e, _GENITIVE)
        if gens and all(g.endswith("n") and not g.endswith("s") for g in gens):
            out.append({"word": w, "kind": kind, "genitive": " or ".join(gens),
                        "user": e["messages"][1]["content"], "answer": e["messages"][2]["content"]})
    return out


def grammatical_wrong_sentences(examples: list[dict]) -> list[dict]:
    """'sentence_wrong' examples whose supposedly wrong sentence 'Ich finde die <w> gut.' is a
    grammatical PLURAL sentence, because the word's own context lists <w> itself as its plural
    (der Wecker, die Wecker). The generator ignored grammatical number."""
    out = []
    for e in examples:
        w = e["meta"]["word"]
        if e["meta"]["kind"] == "sentence_wrong" and f"Ich finde die {w} gut" in e["messages"][1]["content"] \
                and w in _key_fact(e, _PLURAL):
            out.append({"word": w, "user": e["messages"][1]["content"], "answer": e["messages"][2]["content"]})
    return out


_TOK = re.compile(r"[^\W\d_]+", re.UNICODE)


def overlap(train: list[dict], valid: list[dict], heldout_words: set[str], heldout_prompts: list[str],
            leakage) -> dict:
    """Train/valid overlap and held-out leakage. `leakage` is the registered check
    (ibeto.finetune.sft_data.leakage: user message + target answer). The system context is
    exempt under the registration; its literal overlap is reported separately. Literal overlap is
    not, by itself, evidence of evaluation contamination."""
    tw, vw = {e["meta"]["word"] for e in train}, {e["meta"]["word"] for e in valid}

    def template(e):
        return e["messages"][1]["content"].replace(e["meta"]["word"], "{w}")

    ttemplates = {template(e) for e in train}
    sys_hits: Counter = Counter()
    sys_examples = 0
    for e in train + valid:
        hit = {t.lower() for t in _TOK.findall(e["messages"][0]["content"])} & heldout_words
        sys_examples += bool(hit)
        sys_hits.update(hit)
    return {
        "split_word_overlap": sorted(tw & vw),
        "valid_prompts_with_a_train_template": sum(template(e) in ttemplates for e in valid),
        "valid_n": len(valid),
        "registered_leakage_train": len(leakage(train, heldout_words, heldout_prompts)),
        "registered_leakage_valid": len(leakage(valid, heldout_words, heldout_prompts)),
        "system_context_examples_with_heldout_word": sys_examples,
        "system_context_heldout_words": len(sys_hits),
        "system_context_top": sys_hits.most_common(15),
    }


# ------------------------------------------------------------------ A/B runs
def run_conditions(run: dict, system: str, required: dict) -> dict:
    """The registered void conditions of a run (e.g. judge_controls '16/16', judge_model,
    temperature): any field that is missing or differs raises AuditError."""
    r = run.get(system, {})
    bad = {k: (v, r.get(k)) for k, v in required.items() if r.get(k) != v}
    if bad:
        raise AuditError(f"{system}: registered run conditions not met (want, have): {bad}")
    return {k: r[k] for k in required}


def question_scores(run: dict, system: str, expected_ids: list[str], n: int,
                    verdicts: dict[str, int] = VERDICTS) -> dict[str, float]:
    """Per-question share of passing answers, with every completeness check the registered
    analysis needs. Missing/extra ids, a wrong number of answers, a missing judgment or a verdict
    other than PASS/FAIL raise AuditError: nothing is dropped and nothing missing counts as a pass.
    verdicts: the accepted verdict values (task-v2 analyses pass UNPARSED as 0: never a pass)."""
    if system not in run:
        raise AuditError(f"system {system!r} not in run (have {sorted(run)})")
    traps = run[system].get("traps")
    if not isinstance(traps, dict):
        raise AuditError(f"{system}: no per-question results")
    if len(set(expected_ids)) != len(expected_ids):
        raise AuditError("expected question ids contain duplicates")
    missing, extra = set(expected_ids) - set(traps), set(traps) - set(expected_ids)
    if missing or extra:
        raise AuditError(f"{system}: missing ids {sorted(missing)[:5]}, unexpected ids {sorted(extra)[:5]}")
    out = {}
    for qid in expected_ids:
        t = traps[qid]
        answers, judge = t.get("answers", []), t.get("judge")
        if len(answers) != n:
            raise AuditError(f"{system}/{qid}: {len(answers)} answers, expected {n}")
        if judge is None or len(judge) != n:
            raise AuditError(f"{system}/{qid}: {0 if judge is None else len(judge)} judgments, expected {n}")
        if not all(isinstance(v, list | tuple) and v and isinstance(v[0], str) for v in judge):
            raise AuditError(f"{system}/{qid}: malformed judgment entries")
        bad = [v[0] for v in judge if v[0] not in verdicts]
        if bad:
            raise AuditError(f"{system}/{qid}: invalid verdicts {bad}")
        out[qid] = float(np.mean([verdicts[v[0]] for v in judge]))
    return out


def paired(a: dict[str, float], b: dict[str, float], ids: list[str], bootstrap: int = 0,
           seed: int = 20261130) -> dict:
    """Registered estimator: metrics.paired_difference on B - A, paired by question id; the
    interval is a normal approximation, mean +/- 1.96 * SE (not a bootstrap or t interval).
    bootstrap > 0 (registered from IMPLEMENTATION_REPORT §24 on) adds `bootstrap_ci`: the 2.5/97.5 percentiles
    of the mean difference over `bootstrap` question-level resamples (seeded); the normal result is unchanged."""
    if set(a) != set(b):
        raise AuditError("A and B cover different questions")
    xa, xb = [a[q] for q in ids], [b[q] for q in ids]
    m, se, (lo, hi) = M.paired_difference(xb, xa)
    d = np.asarray(xb) - np.asarray(xa)
    return {"n": len(ids), "A": float(np.mean(xa)), "B": float(np.mean(xb)), "B_minus_A": m, "se": se,
            "ci": [lo, hi], "sd_diff": float(d.std(ddof=1)),
            "method": "normal approximation, z = 1.96 (ibeto.eval.metrics.paired_difference)"} | (
        {"bootstrap_ci": [float(x) for x in np.percentile(
            d[np.random.default_rng(seed).integers(0, len(d), (bootstrap, len(d)))].mean(axis=1), [2.5, 97.5])],
         "bootstrap": {"resamples": bootstrap, "seed": seed}} if bootstrap > 0 else {})


def planning(sd_diff: float, n: int, delta: float = 0.10) -> dict:
    """Future-planning sensitivity (NOT retrospective observed power, NOT a revision of the
    registration): the existing two-sided normal formula with the observed SD plugged in."""
    return {"sd_diff_observed": sd_diff, "delta": delta, "required_n_80pct": M.required_n(sd_diff, delta),
            f"min_detectable_difference_at_n{n}": M.min_detectable_difference(sd_diff, n),
            "label": "planning sensitivity for a future design; not observed power"}


# ------------------------------------------------------------------ annotations
def annotation_tables(csv_path: Path, runs: dict[str, dict], scores: dict[str, dict[str, float]],
                provenance: str) -> dict:
    """Judge vs second-annotator tables per system. `runs[system]` is the run holding that
    system's judge verdicts. Rogan-Gladen corrections use the UNROUNDED TPR/TNR and are labelled
    exploratory: the annotations are not a human gold standard."""
    with open(csv_path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise AuditError("no annotation rows")
    bad = [r["item"] for r in rows if r["label"] not in VERDICTS]
    if bad:
        raise AuditError(f"invalid annotation labels in {bad[:5]}")
    if len({r["item"] for r in rows}) != len(rows):
        raise AuditError("duplicate annotation items")
    out: dict = {"provenance": provenance, "n": len(rows), "systems": {}}
    for system in sorted({r["system"] for r in rows}):
        g = [r for r in rows if r["system"] == system]
        y, p = [], []
        for r in g:
            judgments = runs[system][system]["traps"][r["qid"]]["judge"]
            if not 0 <= int(r["sample"]) < len(judgments):
                raise AuditError(f"{r['item']}: sample {r['sample']} out of range 0..{len(judgments) - 1}")
            judge = judgments[int(r["sample"])][0]
            if judge not in VERDICTS:
                raise AuditError(f"{r['item']}: judge verdict {judge!r} is not PASS/FAIL")
            y.append(VERDICTS[r["label"]])
            p.append(VERDICTS[judge])
        c = M.confusion(y, p)
        tpr, tnr = M.tpr_tnr(y, p)
        agree = c["tp"] + c["tn"]
        p_obs = float(np.mean(list(scores[system].values())))
        out["systems"][system] = {
            "answers": len(g), "unique_questions": len({r["qid"] for r in g}), **c,
            "agreement": agree / len(g), "agreement_exact_95": M.exact_binomial_interval(agree, len(g)),
            "kappa": M.cohen_kappa(y, p),
            "tpr": tpr, "tpr_denominator": c["tp"] + c["fn"], "tpr_exact_95": M.exact_binomial_interval(c["tp"], c["tp"] + c["fn"]),
            "tnr": tnr, "tnr_denominator": c["tn"] + c["fp"], "tnr_exact_95": M.exact_binomial_interval(c["tn"], c["tn"] + c["fp"]),
            "judge_pass_rate": p_obs,
            "rogan_gladen_exploratory": M.corrected_success_rate(p_obs, tpr, tnr),
        }
    return out
