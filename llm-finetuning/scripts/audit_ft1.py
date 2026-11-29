"""Audit replay of the ft1 study from its saved artefacts (no inference, no full pack).

    uv run python llm-finetuning/scripts/audit_ft1.py [--out llm-finetuning/data/audit_ft1.json]
        [--local-artifacts ~/ibeto-data/ft/de] [--check-anchors]

Prints a summary and writes a machine-readable artefact with source paths and sha256. The
analysis is the REGISTERED one (PREREGISTRATION.md): question-level paired mean, normal
interval with z = 1.96. Nothing here regrades or replaces the historical results.
--check-anchors exits 1 if a replayed quantity differs from the review's anchors.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

from ibeto.eval import audit as AU
from ibeto.eval.runs import DATA, FT_DATA, REPO, load_bench, sha256
from ibeto.finetune.sft_data import leakage

A_ID, B_ID = "granite-h-micro-base-q4km", "ibeto-de-ft1-q4km"
N_SAMPLES = 3
RUN = str(DATA / "ft1_{}_2026-11-28.json")
REGRESSION_SETS = ["traps", "heldout_de", "heldout_de2", "heldout_de3"]
LABELS = FT_DATA / "labels_expert_ft1.csv"     # original filename preserved; provenance below
LABEL_PROVENANCE = ("AI-assistant annotations: blind second labels made by the AI coding assistant "
                    "that ran the study (Claude), not by a human German expert")
# What RUNS.md records as selected and as parity-checked (written before set 4 was run).
SELECTED = {"variant": "lr 5e-5", "iteration": 850,
            "adapter_sha256": "a3dcef34bfa1b81a152e0446bab96d54d34abf45925b793c6534f2f64d0268cc",
            "gguf_q4_sha256": "938de4d8ec928d138f49e4af457b81b4f249c2b740e4ccc069ac53c19bbf0a76"}
PARITY = FT_DATA / "export_parity_lr1e-5_it550.json"
PARITY_RECORDED_FOR = {"variant": "lr 1e-5", "iteration": 550}   # RUNS.md + the filename
# PREREGISTRATION.md: the judge must reproduce 16/16 controls or the run is void; temperature 0.3.
REGISTERED_RUN = {"judge_controls": "16/16", "judge_model": "llama-3.3-70b-instruct", "temperature": 0.3}
IDENTITY_KEYS = ("adapter_sha256", "gguf_sha256", "base_sha256", "prompt_set_sha256")

ANCHORS = {
    "train_n": 1879, "valid_n": 215, "train_sentence_n": 447,
    "train_sentence_error": 241, "train_sentence_correct": 206,
    "train_noun_acc": 260, "train_noun_nom": 187, "train_verb_sentence": 0, "valid_verb_sentence": 0,
    "train_de": 818, "train_en": 1061, "train_aux_premise_de": 17, "train_aux_premise_en": 124,
    "A": 0.616071, "B": 0.601190, "B_minus_A": -0.014881, "se": 0.049012,
    "ci_lo": -0.110945, "ci_hi": 0.081183, "sd_diff": 0.518696, "required_n": 212,
    "A_tp": 23, "A_fn": 0, "A_tn": 17, "A_fp": 0, "B_tp": 23, "B_fn": 1, "B_tn": 12, "B_fp": 4,
    "A_unique_q": 35, "B_unique_q": 35,
}


def heldout():
    spec = importlib.util.spec_from_file_location("mk", REPO / "scripts" / "make_sft_data.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    words, prompts, _ = mk.heldout()
    return words, prompts


def file_sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def parity_status(local: Path | None) -> dict:
    art = AU.load_json_strict(PARITY)
    has_ids = {k: art.get(k) for k in IDENTITY_KEYS}
    out = {"artifact": str(PARITY.relative_to(REPO)), "recorded_for": PARITY_RECORDED_FOR,
           "selected": SELECTED, "identity_fields_in_artifact": has_ids,
           "status": "not verified",
           "reason": ("the stored parity check was run on lr 1e-5 / it 550, not on the selected "
                      "lr 5e-5 / it 850, and the artefact records no model identities; absence of "
                      "metadata does not count as a match")}
    if local:
        loc = {}
        for name, rel in (("selected_adapter", "final/adapters.safetensors"),
                          ("parity_candidate_adapter", "pick_lr1e-5_it550/adapters.safetensors"),
                          ("selected_gguf_q4", "gguf/ibeto-de-ft1-Q4_K_M.gguf")):
            p = local / rel
            loc[name] = {"path": str(p).replace(str(Path.home()), "~", 1),   # local paths stay local
                         "sha256": file_sha(p) if p.exists() else None}
        loc["selected_adapter_matches_RUNS"] = loc["selected_adapter"]["sha256"] == SELECTED["adapter_sha256"]
        loc["selected_gguf_matches_RUNS"] = loc["selected_gguf_q4"]["sha256"] == SELECTED["gguf_q4_sha256"]
        loc["parity_candidate_is_selected"] = (loc["parity_candidate_adapter"]["sha256"] is not None
                                               and loc["parity_candidate_adapter"]["sha256"]
                                               == loc["selected_adapter"]["sha256"])
        out["local_artifacts"] = loc
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(FT_DATA / "audit_ft1.json"))
    ap.add_argument("--local-artifacts", help="local run folder (e.g. ~/ibeto-data/ft/de) to hash")
    ap.add_argument("--check-anchors", action="store_true")
    args = ap.parse_args()

    sources = {}

    def src(p: Path) -> Path:
        sources[str(p.relative_to(REPO))] = sha256(p)
        return p

    train = AU.load_jsonl_gz(src(FT_DATA / "sft_train.jsonl.gz"))
    valid = AU.load_jsonl_gz(src(FT_DATA / "sft_valid.jsonl.gz"))
    words, prompts = heldout()
    bench = load_bench()
    src(REPO / "scripts" / "heldout_de4.json")
    src(REPO / "scripts" / "bench_correctness.py")

    cov_t, cov_v = AU.coverage(train), AU.coverage(valid)
    data = {"train": cov_t, "valid": cov_v,
            "overlap": AU.overlap(train, valid, words, prompts, leakage),
            "suspect_accusatives_train": AU.suspect_accusatives(train),
            "suspect_accusatives_valid": AU.suspect_accusatives(valid),
            "grammatical_wrong_sentences_train": AU.grammatical_wrong_sentences(train),
            "grammatical_wrong_sentences_valid": AU.grammatical_wrong_sentences(valid)}

    ids4 = [x["id"] for x in bench.HELDOUT_DE4_ITEMS]
    run4 = AU.load_json_strict(src(Path(RUN.format("heldout_de4"))))
    conditions = {"heldout_de4": {s: AU.run_conditions(run4, s, REGISTERED_RUN) for s in (A_ID, B_ID)}}
    s4 = {s: AU.question_scores(run4, s, ids4, N_SAMPLES) for s in (A_ID, B_ID)}
    primary = AU.paired(s4[A_ID], s4[B_ID], ids4)
    strata = {}
    for st in ("quoted", "unquoted", "german", "sentence"):
        ids = [x["id"] for x in bench.HELDOUT_DE4_ITEMS if x["stratum"] == st]
        strata[st] = AU.paired(s4[A_ID], s4[B_ID], ids)
    regression = {}
    for name in REGRESSION_SETS:
        ids = [t[0] for t in bench.SETS[name]]
        run = AU.load_json_strict(src(Path(RUN.format(name))))
        conditions[name] = {s: AU.run_conditions(run, s, REGISTERED_RUN) for s in (A_ID, B_ID)}
        sc = {s: AU.question_scores(run, s, ids, N_SAMPLES) for s in (A_ID, B_ID)}
        r = AU.paired(sc[A_ID], sc[B_ID], ids)
        r["registered_regression_rule_fires"] = bool(r["B_minus_A"] < -0.05 and r["ci"][1] < 0)
        regression[name] = r
    ann = AU.annotation_tables(src(LABELS), {A_ID: run4, B_ID: run4}, s4, LABEL_PROVENANCE)

    result = {
        "sources_sha256": sources,
        "registered_run_conditions": conditions,
        "data_v1": data,
        "primary_registered": primary | {"verdict_registered": "works" if primary["ci"][0] > 0
                                         else "does not work (failed the registered success criterion)"},
        "strata_registered": strata,
        "regression_registered": regression,
        "annotations": ann,
        "planning": AU.planning(primary["sd_diff"], primary["n"]),
        "parity": parity_status(Path(args.local_artifacts).expanduser() if args.local_artifacts else None),
    }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    st, sv = cov_t["sentence"], cov_v["sentence"]
    got = {
        "train_n": cov_t["n"], "valid_n": cov_v["n"], "train_sentence_n": st["n"],
        "train_sentence_error": st["by_status"].get("error", 0),
        "train_sentence_correct": st["by_status"].get("correct", 0),
        "train_noun_acc": st["by_family"].get("noun_article_acc", 0),
        "train_noun_nom": st["by_family"].get("noun_article_nom", 0),
        "train_verb_sentence": st["by_family"].get("verb_aux", 0),
        "valid_verb_sentence": sv["by_family"].get("verb_aux", 0),
        "train_de": cov_t["by_lang"]["de"], "train_en": cov_t["by_lang"]["en"],
        "train_aux_premise_de": cov_t["by_kind_lang"].get("aux_premise|de", 0),
        "train_aux_premise_en": cov_t["by_kind_lang"].get("aux_premise|en", 0),
        "A": primary["A"], "B": primary["B"], "B_minus_A": primary["B_minus_A"], "se": primary["se"],
        "ci_lo": primary["ci"][0], "ci_hi": primary["ci"][1], "sd_diff": primary["sd_diff"],
        "required_n": result["planning"]["required_n_80pct"],
    }
    for tag, sid in (("A", A_ID), ("B", B_ID)):
        a = ann["systems"][sid]
        got |= {f"{tag}_tp": a["tp"], f"{tag}_fn": a["fn"], f"{tag}_tn": a["tn"], f"{tag}_fp": a["fp"],
                f"{tag}_unique_q": a["unique_questions"]}

    print(f"audit -> {args.out}")
    print(f"data v1: train {cov_t['n']} / valid {cov_v['n']}; train by language {cov_t['by_lang']}")
    print(f"  train sentences {st['n']}: {st['by_status']} | families {st['by_family']}")
    print(f"  valid sentences {sv['n']}: {sv['by_status']} | families {sv['by_family']}")
    print(f"  aux_premise train: de {got['train_aux_premise_de']} / en {got['train_aux_premise_en']}")
    print(f"  screened 'den <weak noun>' answers: train {len(data['suspect_accusatives_train'])}, "
          f"valid {len(data['suspect_accusatives_valid'])} (screen, needs German review)")
    print(f"  'wrong' sentences that are grammatical plurals: train "
          f"{len(data['grammatical_wrong_sentences_train'])}, valid {len(data['grammatical_wrong_sentences_valid'])}")
    ov = data["overlap"]
    print(f"  split-word overlap {len(ov['split_word_overlap'])}; registered leakage train/valid "
          f"{ov['registered_leakage_train']}/{ov['registered_leakage_valid']}; examples with a held-out "
          f"word in the (exempt) system context {ov['system_context_examples_with_heldout_word']}; "
          f"valid prompts sharing a train template {ov['valid_prompts_with_a_train_template']}/{ov['valid_n']}")
    p = primary
    print(f"registered run conditions met on all {len(conditions)} sets x 2 systems: {REGISTERED_RUN}")
    print(f"primary (registered, {p['method']}): A {p['A']:.6f} B {p['B']:.6f} B-A {p['B_minus_A']:+.6f} "
          f"SE {p['se']:.6f} CI [{p['ci'][0]:+.6f}, {p['ci'][1]:+.6f}] -> "
          f"{result['primary_registered']['verdict_registered']}")
    for k, r in strata.items():
        print(f"  stratum {k:9} n={r['n']} B-A {r['B_minus_A']:+.3f} [{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}]")
    for k, r in regression.items():
        print(f"  regression {k:11} n={r['n']} B-A {r['B_minus_A']:+.3f} [{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}] "
              f"rule fires: {r['registered_regression_rule_fires']}")
    for sid, a in ann["systems"].items():
        print(f"annotations {sid}: TP {a['tp']} FN {a['fn']} TN {a['tn']} FP {a['fp']} "
              f"({a['unique_questions']} questions); TPR {a['tpr']:.4f}/{a['tpr_denominator']} "
              f"TNR {a['tnr']:.4f}/{a['tnr_denominator']}; agreement exact 95% lower "
              f"{a['agreement_exact_95'][0]:.3f}; RG exploratory {a['rogan_gladen_exploratory']:.4f}")
    print(f"  provenance: {ann['provenance']}")
    pl = result["planning"]
    print(f"planning (future design, not observed power): SD {pl['sd_diff_observed']:.6f}, n for 10 points "
          f"{pl['required_n_80pct']}, MDD at n=112 {pl['min_detectable_difference_at_n112']:.4f}")
    print(f"parity: {result['parity']['status']} — {result['parity']['reason']}")
    if "local_artifacts" in result["parity"]:
        la = result["parity"]["local_artifacts"]
        print(f"  local: selected adapter matches RUNS.md {la['selected_adapter_matches_RUNS']}, selected Q4 "
              f"matches {la['selected_gguf_matches_RUNS']}, parity candidate is selected "
              f"{la['parity_candidate_is_selected']}")

    if args.check_anchors:
        bad = {k: (v, got[k]) for k, v in ANCHORS.items()
               if (abs(got[k] - v) > 5e-7 if isinstance(v, float) else got[k] != v)}
        print(f"anchors: {len(ANCHORS) - len(bad)}/{len(ANCHORS)} reproduced")
        for k, (want, have) in bad.items():
            print(f"  MISMATCH {k}: expected {want}, replayed {have}")
        if bad:
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AU.AuditError as e:
        print(f"AUDIT INPUT INVALID: {e}", file=sys.stderr)
        sys.exit(2)
