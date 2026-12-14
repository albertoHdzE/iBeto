"""Stage B analysis (DRAFT_PROTOCOL_ft2.md): retrieval v1 vs v2 vs oracle on the base model.

    uv run python scripts/analyse_stage_b.py [--dir docs/research/data/stageB] [--out .../summary.json]

Reads the judged files <cond>_<set>.<rubric>.json written by bench_correctness.py --regrade, checks
each one's run metadata (pack retrieval version, oracle flag, n, set), and reports, per set and rubric,
the question-level paired differences with the registered estimator (ibeto.eval.audit.paired: normal
approximation). UNPARSED judgments count as failures. Development-grade: LLM judge, AI-authored
controls, no human check yet.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_correctness as B  # noqa: E402

from ibeto.eval.audit import AuditError, load_json_strict, paired, question_scores  # noqa: E402

EXPECT = {"v1": (1, False), "v2": (2, False), "oracle": (2, True), "v3": (3, False),   # retrieval, oracle
          "f2": (2, False), "fa": (2, False), "a1": (2, False), "a2": (2, False), "a3": (2, False),
          "a4": (2, False)}
FACTS = {"f2": 2, "fa": 2, "a1": 2, "a2": 2, "a3": 2, "a4": 2}       # facts style per condition (absent = 1); IMPLEMENTATION_REPORT §21
CHECKS = {"fa": ["aux"], "a1": ["aux1"], "a2": ["aux2"], "a3": ["aux3"], "a4": ["aux4"], "a5": ["aux5"]}  # code verdicts; §22-§27
# the packs Stage B ran on (IMPLEMENTATION_REPORT §13 (a)): pack-de-v1 and its v2 migration
PACK_SHA = {"v1": "0f428e88e83b61387a77675d6ebb14744fd3bf85f5894436d7713f040594db2f",
            "v2": "275a33ca4d12c823a040896f4f5dd74076895ede77a334be6223843a3e339dd9",
            "oracle": "275a33ca4d12c823a040896f4f5dd74076895ede77a334be6223843a3e339dd9",
            "v3": "520e2f7bdaea83d684d66f00f4aed89d44398e3077abbe2f7eddfa0ffea564a3",
            # v2 migrated with --facts 2 (§21): ~/ibeto-data/packs/de.pack.v2f2.sqlite
            "f2": "3f559a714ace16f830b8afa8fc985cd2f50d2939a713f09eefa401d5c92f1593",
            # f2 + --checks aux (§22): ~/ibeto-data/packs/de.pack.v2f2aux.sqlite
            "fa": "1b1f46e889489d6ddc8b0a6a7d0aefea702913dbf634c6b55c76039cb050cecd",
            # f2 + --checks aux1 (check v1, §24): ~/ibeto-data/packs/de.pack.v2f2aux1.sqlite
            "a1": "71f81017f176f4278f0719416d41f80bc869830ee8612603e8bce18ee2ed49c6",
            # f2 + --checks aux2 (check v2, §25): ~/ibeto-data/packs/de.pack.v2f2aux2.sqlite
            "a2": "e6e329344ac6a00261126174c76ebdf0e77cb6b21066b57b31fbccb115c65dd3",
            # f2 + --checks aux3 (check v3, §26): ~/ibeto-data/packs/de.pack.v2f2aux3.sqlite
            "a3": "46b9cec06fc66027a48cfcbe6b5a7c867d9f4feb3e368db6689710f8bc70d2a3",
            # f2 + --checks aux4 (check v4, §27: the app writes the reply): ~/ibeto-data/packs/de.pack.v2f2aux4.sqlite
            "a4": "72e1c549624a038807acf5aa24687ea2a8cd51ed3e1bf964e23651c3b83a52bc",
            # f2 + --checks aux5 (check v5, §27.4: reply names only the auxiliary): ~/ibeto-data/packs/de.pack.v2f2aux5.sqlite
            "a5": "6c9b6499da4f578be34170e0f80009b17c415a1d70b78edaa1f25b846cc36c50"}
# bootstrap seed registered per set (default: §24's)
BOOT_SEED = {"dev_de_s3": 20261212, "dev_de_s4": 20261213}
CONTRASTS = [("v1", "v2"), ("v2", "oracle"), ("v1", "oracle"), ("v2", "v3"), ("v1", "v3"), ("v2", "f2"), ("f2", "fa"), ("f2", "a1"), ("f2", "a2"), ("f2", "a3"), ("a2", "a3"), ("a3", "a4"), ("a2", "a4")]
WITH_VERDICT = {"PASS": 1, "FAIL": 0, "UNPARSED": 0}
STRATA = {x["id"]: x.get("group") or x["stratum"] for x in B.WORD_ITEMS}   # sets S, S2: their groups (§22, §24)
_WRITTEN = re.compile(r"\bVERDICT=(PASS|FAIL)\b")
# sets graded before review 4 (2026-11-29) carry no saved control verdicts; every later set must carry
# them AND its generation file (set H review A: both checks used to be skipped when the record was absent)
UNRECORDED_SETS = {"traps", "dev_de_b", "heldout_de", "heldout_de2", "heldout_de3", "heldout_de4", "dev_de_c"}
# sets whose runs were made before the git_dirty gate (Review 5 F8, §26): every later run must come from committed
# code, so the code that produced it can be checked out
DIRTY_ALLOWED = UNRECORDED_SETS | {"dev_de_h", "dev_de_f", "dev_de_s", "dev_de_s2", "dev_de_s3"}
# what must be identical across the conditions of one set (set H review A)
SAME_RUN = ("model", "temperature", "n", "system_sha256", "placement", "judge_model")


def written_verdicts(run: dict) -> dict:
    """Sensitivity scoring (declared 2026-11-29 AFTER the second review, i.e. after outcomes were seen):
    an UNPARSED judgment takes the judge's own written VERDICT when the output holds exactly one; otherwise
    it stays a failure. The strict scoring (UNPARSED = fail) remains the primary one."""
    run = copy.deepcopy(run)
    for r in run.values():
        for t in r["traps"].values():
            for j in t["judge"]:
                if j[0] == "UNPARSED":
                    found = _WRITTEN.findall(j[1])
                    j[0] = found[0] if len(found) == 1 else "FAIL"
    return run


def reparsed_verdicts(run: dict) -> dict:
    """Scoring with the 2026-11-30 parser rule (bench_correctness.parse_task_v2, sentence_correct; §23a finding
    1): each saved UNPARSED task-v2 judgment is parsed again knowing whether the item's sentence was already
    correct. It can only turn an UNPARSED into the verdict the judge wrote on an already-correct sentence.
    Primary for sets registered from §24 on; strict scoring stays primary for every earlier set."""
    run = copy.deepcopy(run)
    for r in run.values():
        for tid, t in r["traps"].items():
            for j in t["judge"]:
                if j[0] == "UNPARSED":
                    j[0] = B.parse_task_v2(j[1], tid in B.SENTENCE_TASKS, tid in B.CORRECT_SENTENCES)[0]
    return run


def load(d: Path, cond: str, set_: str, rubric: str, pack_sha: dict = PACK_SHA) -> tuple[dict, dict] | None:
    f = d / f"{cond}_{set_}.{rubric}.json"
    if not f.exists():
        return None
    run = load_json_strict(f)
    (model, r), = run.items()
    meta = r.get("run_meta") or {}
    want_retrieval, want_oracle = EXPECT[cond]
    if (meta.get("set") != set_ or meta.get("oracle") != want_oracle
            or (meta.get("pack") or {}).get("retrieval") != want_retrieval
            or (meta.get("pack") or {}).get("facts", 1) != FACTS.get(cond, 1)
            or (meta.get("pack") or {}).get("checks", []) != CHECKS.get(cond, [])):
        raise AuditError(f"{f.name}: run_meta {meta} does not match condition {cond}")
    if set_ not in DIRTY_ALLOWED and (meta.get("git_dirty") is not False or not meta.get("git_head")):
        raise AuditError(f"{f.name}: run made from uncommitted code (git_dirty {meta.get('git_dirty')!r}); "
                         f"rerun from a commit (Review 5 F8)")
    if pack_sha and meta["pack"].get("sha256") != pack_sha[cond]:
        raise AuditError(f"{f.name}: pack {meta['pack'].get('sha256')} is not the {cond} pack {pack_sha[cond]}")
    missing = [q for q, t in r["traps"].items() if len(t.get("grounding") or []) != len(t["answers"])]
    if missing:
        raise AuditError(f"{f.name}: no per-answer grounding record for {missing[:3]}")
    raw_f = d / f"{cond}_{set_}.json"                 # the generation file the grade was made from
    if set_ not in UNRECORDED_SETS and not raw_f.exists():
        raise AuditError(f"{f.name}: generation file {raw_f.name} is missing")
    if raw_f.exists():                                # review 4 #6: graded answers must be the generated ones
        (raw_r,) = load_json_strict(raw_f).values()
        bad = [q for q in set(raw_r["traps"]) | set(r["traps"])
               if q not in raw_r["traps"] or q not in r["traps"]
               or [raw_r["traps"][q].get(k) for k in ("answers", "grounding")]
               != [r["traps"][q].get(k) for k in ("answers", "grounding")]]
        if bad:
            raise AuditError(f"{f.name}: answers/grounding differ from {raw_f.name} on {sorted(bad)[:3]}")
    rid = r.get("judge_rubric") or {"version": "legacy-v1"}       # legacy grades carry no rubric record
    controls = str(r.get("judge_controls", ""))
    if rid.get("version") != rubric or "judged" not in r:
        raise AuditError(f"{f.name}: graded with {rid.get('version')}, expected {rubric}")
    # the controls must be ALL of this rubric's controls (review 4 #6: '0/0' or '5/5' used to pass)
    _, cid = B.controls_for(rubric)
    if controls != f"{cid['n']}/{cid['n']}":
        raise AuditError(f"{f.name}: judge controls {controls!r}, need {cid['n']}/{cid['n']} for {rubric}")
    if rubric != "legacy-v1" and (rid.get("controls") or {}).get("sha256") != cid["sha256"]:
        raise AuditError(f"{f.name}: graded against controls {(rid.get('controls') or {}).get('sha256')}, "
                         f"not the current {rubric} controls {cid['sha256']}")
    rec = r.get("judge_control_verdicts")             # present on files graded after 2026-11-29
    if rec is None and set_ not in UNRECORDED_SETS:
        raise AuditError(f"{f.name}: no saved control verdicts")
    if rec is not None and (len(rec) != cid["n"] or any(lab != got for lab, got, *_ in rec)):
        raise AuditError(f"{f.name}: saved control verdicts do not support {controls}")
    return run, r


def analyse(d: Path, pack_sha: dict = PACK_SHA) -> dict:
    out: dict = {"note": __doc__.split("\n\n")[1].strip(), "results": {}}
    sets = sorted({f.name.split("_", 1)[1].split(".")[0] for f in d.glob("*_*.*.json")})
    for set_ in sets:
        ids = [t[0] for t in B.SETS[set_]]
        for rubric in ("task-v2", "legacy-v1"):
            scores, info, written, reparsed = {}, {}, {}, {}
            for cond in EXPECT:
                got = load(d, cond, set_, rubric, pack_sha)
                if got is None:
                    continue
                run, r = got
                (model,) = run
                n = r["run_meta"]["n"]
                scores[cond] = question_scores(run, model, ids, n, WITH_VERDICT)
                written[cond] = question_scores(written_verdicts(run), model, ids, n, WITH_VERDICT)
                if rubric == "task-v2":
                    reparsed[cond] = question_scores(reparsed_verdicts(run), model, ids, n, WITH_VERDICT)
                verdicts = Counter(v[0] for t in r["traps"].values() for v in t["judge"])
                info[cond] = {"mean": sum(scores[cond].values()) / len(ids), "verdicts": dict(verdicts),
                              "pack_sha256": r["run_meta"]["pack"]["sha256"], "rubric": r.get("judge_rubric"),
                              "judge_controls": r.get("judge_controls"),
                              "run": dict(zip(SAME_RUN, (model, r.get("temperature"), n,
                                                         r["run_meta"].get("system_sha256"),
                                                         r["run_meta"].get("placement"), r.get("judge_model")))),
                              "grounding": {q: r["traps"][q].get("grounding") for q in ids}}
            if not scores:
                continue
            shas = {c: i["pack_sha256"] for c, i in info.items()}
            if ("v2" in shas and "oracle" in shas and shas["v2"] != shas["oracle"]) or \
                    ("v1" in shas and "v2" in shas and shas["v1"] == shas["v2"]):
                raise AuditError(f"{set_}/{rubric}: inconsistent pack identities {shas}")
            runs = {json.dumps(i["run"], sort_keys=True) for i in info.values()}
            if len(runs) > 1:
                raise AuditError(f"{set_}/{rubric}: conditions differ in model/temperature/n/system/judge: {runs}")
            rubrics = {json.dumps([i["rubric"], i["judge_controls"]], sort_keys=True) for i in info.values()}
            if len(rubrics) > 1:
                raise AuditError(f"{set_}/{rubric}: conditions graded with different rubric texts or controls")
            res: dict = {"n_questions": len(ids), "conditions": {c: {k: v for k, v in i.items() if k not in ("grounding", "run")}
                                                                 for c, i in info.items()}, "contrasts": {}}
            for a, b in CONTRASTS:
                if a in scores and b in scores:
                    res["contrasts"][f"{b}-{a}"] = paired(scores[a], scores[b], ids)
                    # only the questions whose grounding actually differs between the two conditions
                    diff = [q for q in ids if info[a]["grounding"][q] != info[b]["grounding"][q]]
                    res["contrasts"][f"{b}-{a}"]["grounding_differs_on"] = len(diff)
                    if len(diff) >= 2:
                        res["contrasts"][f"{b}-{a}"]["on_differing_grounding"] = paired(
                            {q: scores[a][q] for q in diff}, {q: scores[b][q] for q in diff}, diff)
            res["written_verdict_sensitivity"] = {
                "means": {c: sum(v.values()) / len(ids) for c, v in written.items()},
                "contrasts": {f"{b}-{a}": paired(written[a], written[b], ids)
                              for a, b in CONTRASTS if a in written and b in written}}
            if reparsed:
                res["reparsed_correct_sentence"] = {
                    "means": {c: sum(v.values()) / len(ids) for c, v in reparsed.items()},
                    "contrasts": {f"{b}-{a}": paired(reparsed[a], reparsed[b], ids)
                                  for a, b in CONTRASTS if a in reparsed and b in reparsed}}
            if reparsed and any(q in STRATA for q in ids):
                # §24: per group and pooled over the groups named right_*, both intervals (bootstrap 10,000)
                groups = {st: [q for q in ids if STRATA.get(q) == st]
                          for st in sorted({STRATA[q] for q in ids if q in STRATA})}
                right = [q for q in ids if str(STRATA.get(q, "")).startswith("right")]
                if right:
                    groups["pooled_right"] = right
                res["by_group_reparsed_contrasts"] = {
                    st: {f"{b}-{a}": paired(reparsed[a], reparsed[b], sub, bootstrap=10000,
                                            seed=BOOT_SEED.get(set_, 20261130))
                         for a, b in CONTRASTS if a in reparsed and b in reparsed}
                    for st, sub in groups.items() if len(sub) >= 2}
            if any(q in STRATA for q in ids):
                res["by_stratum"] = {
                    st: {c: sum(scores[c][q] for q in ids if STRATA.get(q) == st)
                         / sum(1 for q in ids if STRATA.get(q) == st) for c in scores}
                    for st in sorted({STRATA[q] for q in ids if q in STRATA})}
                if reparsed:
                    res["by_stratum_reparsed"] = {
                        st: {c: sum(reparsed[c][q] for q in ids if STRATA.get(q) == st)
                             / sum(1 for q in ids if STRATA.get(q) == st) for c in reparsed}
                        for st in sorted({STRATA[q] for q in ids if q in STRATA})}
                res["by_stratum_written_verdict"] = {
                    st: {c: sum(written[c][q] for q in ids if STRATA.get(q) == st)
                         / sum(1 for q in ids if STRATA.get(q) == st) for c in written}
                    for st in sorted({STRATA[q] for q in ids if q in STRATA})}
                # per-stratum paired contrasts (release rule (a): no stratum worse than v1 beyond its interval)
                res["by_stratum_contrasts"] = {
                    st: {f"{b}-{a}": paired(scores[a], scores[b], sub)
                         for a, b in CONTRASTS if a in scores and b in scores}
                    for st in sorted({STRATA[q] for q in ids if q in STRATA})
                    if len(sub := [q for q in ids if STRATA.get(q) == st]) >= 2}
            out["results"][f"{set_}/{rubric}"] = res
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="docs/research/data/stageB")
    ap.add_argument("--out")
    a = ap.parse_args()
    res = analyse(Path(a.dir))
    for k, r in res["results"].items():
        conds = "  ".join(f"{c} {v['mean']:.3f}" for c, v in r["conditions"].items())
        print(f"{k:28} n={r['n_questions']:3}  {conds}")
        for name, c in r["contrasts"].items():
            lo, hi = c["ci"]
            sub = c.get("on_differing_grounding")
            extra = (f"  | on {c['grounding_differs_on']} differing: {sub['B_minus_A']:+.3f} [{sub['ci'][0]:+.3f}, "
                     f"{sub['ci'][1]:+.3f}]" if sub else f"  | grounding differs on {c['grounding_differs_on']}")
            print(f"    {name:10} {c['B_minus_A']:+.3f} [{lo:+.3f}, {hi:+.3f}]{extra}")
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
