"""Export parity for a SELECTED adapter: do the same development prompts get the same answers
through each export stage? Stages (each optional, each identified by hashes):

  mlx-adapter   base weights + LoRA adapter, mlx-lm          (--base, --adapter)
  mlx-fused     the fused bf16 model, mlx-lm                 (--fused)
  gguf-bf16     the converted GGUF, llama.cpp llama-server   (--gguf-bf16, --llama-server)
  gguf-q4       the quantised GGUF, llama.cpp llama-server   (--gguf-q4, --llama-server)
  lmstudio-q4   the same Q4 file as registered in LM Studio  (--lmstudio-q4-id), the runtime of
                the ft1 evaluation runs

    # 1. freeze a prompt set (rendered messages, so its hash identifies exactly what is sent)
    uv run python llm-finetuning/scripts/export_parity.py make-prompts --pack <pack.sqlite> \
        --valid <valid.jsonl> --out llm-finetuning/data/parity_prompts_dev.json
    # 2. run
    uv run --group ft python llm-finetuning/scripts/export_parity.py run \
        --prompts llm-finetuning/data/parity_prompts_dev.json --base <hf dir> --adapter <adapter dir> \
        --fused <fused dir> --gguf-bf16 <file> --gguf-q4 <file> --llama-server <bin> \
        [--lmstudio-q4-id <id>] --expect adapter=<sha256> --expect gguf-q4=<sha256> --out <new.json>

Three different measurements, reported separately: exact text agreement between stages;
validity of a typed target field where the prompt has one (article / plural / auxiliary in a
pack-derived answer); and semantic adjudication, which this script does NOT perform: it lists
the disagreements for a German reviewer. Keyword hits are not semantic parity.
Runtime fidelity (next-token log-probabilities at the end of each prompt, against the
Hugging Face reference implementation in float32; the reference needs PyTorch, run in an
ephemeral environment, e.g. `uv run --no-project --with torch --with "transformers>=4.56"
--with accelerate --with jinja2 python ... logprobs --runtime hf`):

    ... logprobs --runtime hf|mlx|llama --model <hf dir> [--gguf <file> --llama-server <bin>] \
        --prompts <prompt set> [--every 4] [--lengths 8,32,128,512,1024] --out <file>
    ... compare-logprobs --reference <hf.json> <mlx.json> <llama.json>

Status: 'verified' needs every expected identity to match; a mismatch is 'FAILED'; an identity
that was not given or could not be computed leaves the claim 'unverified'.
(The legacy artefact data/export_parity_lr1e-5_it550.json came from the earlier positional
version of this script, on the lr 1e-5 / it 550 candidate; it records no identities.)
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DECODING = {"temperature": 0.0, "max_tokens": 120, "enable_thinking": False}
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json",
                   "config.json", "generation_config.json")


def tilde(p) -> str | None:
    """Local paths stay local: the home directory is written as ~ in artefacts."""
    return None if p is None else str(p).replace(str(Path.home()), "~", 1)


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_identity(d: Path, weights: bool) -> dict:
    out = {f: sha_file(d / f) for f in TOKENIZER_FILES if (d / f).exists()}
    if weights:
        out |= {p.name: sha_file(p) for p in sorted(d.glob("*.safetensors"))}
    return out


# ------------------------------------------------------------------ prompt set
def make_prompts(pack: Path, valid: Path, n_valid: int, out: Path) -> None:
    """Development prompts: a fixed sample of validation examples (with typed target fields)
    plus held-out set 4's `german` and `sentence` strata (SPENT: development use only), rendered
    exactly as the bench renders them (app prompt + pack facts in the system prompt)."""
    sys.path.insert(0, str(ROOT))
    from ibeto.eval.runs import load_bench
    from ibeto.packs.lookup import grounding, open_pack
    bench = load_bench()
    con = open_pack(str(pack))
    opener = gzip.open if valid.suffix == ".gz" else open
    with opener(valid, "rt", encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    items = []
    for i, r in enumerate(random.Random(0).sample(rows, min(n_valid, len(rows)))):
        items.append({"id": f"valid_{i:02d}", "source": "sft_valid_v1", "kind": r["meta"]["kind"],
                      "lang": r["meta"]["lang"], "messages": r["messages"][:2], "target": r["messages"][2]["content"],
                      "field": typed_field(r)})
    for x in bench.HELDOUT_DE4_ITEMS:
        if x["stratum"] in ("german", "sentence"):
            facts = grounding(con, x["prompt"])
            system = f"{bench.APP_SYSTEM}\n\n{facts}" if facts else bench.APP_SYSTEM
            items.append({"id": x["id"], "source": "heldout_de4 (spent; development only)", "kind": x["kind"],
                          "lang": "de" if x["stratum"] == "german" else "mixed",
                          "messages": [{"role": "system", "content": system}, {"role": "user", "content": x["prompt"]}],
                          "target": None, "field": None})
    data = {"provenance": {"pack_sha256": sha_file(pack), "valid": valid.name, "valid_sha256": sha_file(valid),
                           "n_valid": n_valid, "seed": 0, "label": "development prompts; not a held-out test"},
            "items": items}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{out}: {len(items)} prompts")


def typed_field(r: dict) -> dict | None:
    """The pack-derived field a validation answer must contain, read from its target answer."""
    kind, t = r["meta"]["kind"], r["messages"][2]["content"]
    w = r["meta"]["word"]
    if kind in ("gender", "gender_premise"):
        m = re.search(rf"\b(der|die|das|Der|Die|Das) {re.escape(w)}\b", t)
        return {"type": "article", "value": m.group(1).lower(), "word": w} if m else None
    if kind == "plural":
        m = re.search(r"\bdie (\S+?)[.:,]", t)
        return {"type": "plural", "value": m.group(1)} if m else None
    if kind in ("aux", "aux_premise"):
        m = re.search(r"\b(haben|sein)\b", t)
        return {"type": "auxiliary", "value": m.group(1)} if m else None
    return None


def field_valid(answer: str, field: dict) -> bool:
    if field["type"] == "article":
        arts = {a.lower() for a in re.findall(rf"\b(der|die|das|Der|Die|Das) {re.escape(field['word'])}\b", answer)}
        return arts == {field["value"]}
    if field["type"] == "plural":
        return re.search(rf"\b{re.escape(field['value'])}\b", answer) is not None
    others = {"haben", "sein"} - {field["value"]}
    return bool(re.search(rf"\b{field['value']}\b", answer)) and not re.search(rf"\btakes? {others.pop()}\b", answer)


# ------------------------------------------------------------------ stages
def run_mlx(model_dir: Path, adapter: Path | None, items: list[dict]) -> list[str]:
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler
    model, tok = load(str(model_dir), adapter_path=str(adapter) if adapter else None)
    greedy = make_sampler(temp=0.0)
    out = [generate(model, tok, tok.apply_chat_template(x["messages"], add_generation_prompt=True),
                    max_tokens=DECODING["max_tokens"], sampler=greedy).strip() for x in items]
    del model
    return out


def run_openai(base_url: str, model: str, items: list[dict]) -> list[str]:
    sys.path.insert(0, str(ROOT))
    from ibeto.llm.lmstudio import LMStudioBackend
    be = LMStudioBackend(model=model, base_url=base_url, temperature=0.0,
                         enable_thinking=DECODING["enable_thinking"], max_tokens=DECODING["max_tokens"])
    return ["".join(be.stream(x["messages"])).strip() for x in items]


def run_llama_server(server: Path, gguf: Path, items: list[dict], port: int) -> list[str]:
    import urllib.request
    proc = subprocess.Popen([str(server), "-m", str(gguf), "--port", str(port), "--jinja", "-c", "8192",
                             "-ngl", "99", "--temp", "0", "--seed", "0", "-np", "1"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            try:
                if urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).status == 200:
                    break
            except Exception:
                time.sleep(1)
        else:
            raise RuntimeError("llama-server did not become healthy")
        return run_openai(f"http://127.0.0.1:{port}/v1", gguf.name, items)
    finally:
        proc.terminate()
        proc.wait(timeout=60)


def logprobs(a) -> int:
    """Next-token log-probabilities at the end of each selected prompt (and of its prefixes of
    the given lengths) for one runtime: hf (reference, float32 on CPU), mlx, or llama (GGUF)."""
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(Path(a.model).expanduser()))
    items = json.loads(Path(a.prompts).read_text(encoding="utf-8"))["items"][:: a.every]
    toks = {x["id"]: tok.encode(tok.apply_chat_template(x["messages"], add_generation_prompt=True, tokenize=False),
                                add_special_tokens=False) for x in items}
    lengths = [int(x) for x in a.lengths.split(",")] if a.lengths else []
    keys = [(q, p) for q, p in toks.items()] + [(f"{q}@{n}", p[:n]) for q, p in toks.items() for n in lengths if n < len(p)]
    out: dict = {"runtime": a.runtime, "model": tilde(a.model), "prompts": tilde(a.prompts), "every": a.every,
                 "model_config_sha256": sha_file(Path(a.model).expanduser() / "config.json"), "lp": {}}
    if a.runtime == "hf":
        import torch
        from transformers import AutoModelForCausalLM
        m = AutoModelForCausalLM.from_pretrained(str(Path(a.model).expanduser()), torch_dtype=torch.float32).eval()
        import transformers
        tsl = [getattr(layer.mamba, "time_step_limit", None) for layer in m.model.layers if hasattr(layer, "mamba")]
        out["versions"] = {"torch": torch.__version__, "transformers": transformers.__version__,
                           "time_step_limit": [float(x) for x in tsl[0]] if tsl and tsl[0] is not None else None}
        with torch.no_grad():
            for k, p in keys:
                lp = torch.log_softmax(m(torch.tensor([p])).logits[0, -1].float(), -1)
                v, i = torch.topk(lp, 20)
                out["lp"][k] = {"top": [[int(x), float(y)] for x, y in zip(i, v, strict=True)], "full": lp.tolist()}
    elif a.runtime == "mlx":
        import mlx.core as mx
        from mlx_lm import load
        m, _ = load(str(Path(a.model).expanduser()))
        if a.float32:
            m.set_dtype(mx.float32)
        tag = "float32" if a.float32 else "bf16"
        if a.time_step_limit:            # diagnostic override of the Mamba dt clamp
            lo, hi = (float(x) for x in a.time_step_limit.split(","))
            n = sum(1 for mod in m.modules() if hasattr(mod, "time_step_limit"))
            for mod in m.modules():
                if hasattr(mod, "time_step_limit"):
                    mod.time_step_limit = (lo, hi)
            tag += f"-tsl({lo},{hi})x{n}"
        eff = {tuple(mod.time_step_limit) for mod in m.modules() if hasattr(mod, "time_step_limit")}
        out["versions"] = versions() | {"dtype": tag, "time_step_limit": [list(x) for x in sorted(eff)]}
        for k, p in keys:
            lg = m(mx.array([p]))[0, -1].astype(mx.float32)
            out["lp"][k] = {"full": (lg - mx.logsumexp(lg)).tolist()}
    else:
        import urllib.request
        gguf = Path(a.gguf).expanduser()
        out["gguf_sha256"] = sha_file(gguf)
        proc = subprocess.Popen([str(Path(a.llama_server).expanduser()), "-m", str(gguf), "--port", "8099", "-c", "8192",
                                 "-ngl", "99"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(240):
                try:
                    urllib.request.urlopen("http://127.0.0.1:8099/health", timeout=2)
                    break
                except Exception:
                    time.sleep(1)
            for k, p in keys:
                req = urllib.request.Request("http://127.0.0.1:8099/completion", headers={"Content-Type": "application/json"},
                                             data=json.dumps({"prompt": p, "n_predict": 1, "n_probs": 20, "temperature": 0,
                                                              "cache_prompt": False}).encode())
                r = json.load(urllib.request.urlopen(req, timeout=600))
                out["lp"][k] = {"top": [[t["id"], t["logprob"]] for t in r["completion_probabilities"][0]["top_logprobs"]]}
        finally:
            proc.terminate()
            proc.wait(timeout=60)
    Path(a.out).write_text(json.dumps(out) + "\n", encoding="utf-8")
    print(f"{a.out}: {len(out['lp'])} positions ({a.runtime})")
    return 0


def compare_logprobs(ref_path: str, others: list[str]) -> dict:
    """Per runtime: top-1 agreement with the reference and max |delta log-prob| over the
    reference's top-5 tokens, per position."""
    paths = [Path(x).resolve() for x in [ref_path, *others]]
    if len(set(paths)) != len(paths):
        raise ValueError("the same file was given twice")
    ref = json.loads(Path(ref_path).read_text())["lp"]
    res: dict = {}
    for path in others:
        o = json.loads(Path(path).read_text())
        rows = {}
        for k, r in ref.items():
            if k not in o["lp"]:
                continue
            top5 = [i for i, _ in r["top"][:5]]
            if "full" in o["lp"][k]:
                lp = o["lp"][k]["full"]
                top1 = max(range(len(lp)), key=lp.__getitem__)
                got = {i: lp[i] for i in top5}
            else:
                d = {int(i): v for i, v in o["lp"][k]["top"]}
                top1, got = o["lp"][k]["top"][0][0], {i: d[i] for i in top5 if i in d}
            rv = dict((int(i), v) for i, v in r["top"])
            rows[k] = {"top1_agrees": top1 == top5[0], "max_dlogp_top5": max(abs(got[i] - rv[i]) for i in got),
                       "missing_top5": 5 - len(got)}
        full = [v for k, v in rows.items() if "@" not in k]
        label = f"{o['runtime']}{'-' + o['versions'].get('dtype', '') if o.get('versions') else ''}"
        if o.get("versions", {}).get("time_step_limit") and "tsl(" not in label:
            label += f"-tsl{o['versions']['time_step_limit']}"
        if label in res:
            label += f"[{Path(o['model']).name}]"
        if label in res:
            raise ValueError(f"two inputs share the label {label!r}; results would overwrite each other")
        res[label] = {
            "file": path, "positions": rows,
            "full_prompts": {"n": len(full), "top1_agree": sum(v["top1_agrees"] for v in full),
                             "median_max_dlogp": statistics.median(v["max_dlogp_top5"] for v in full) if full else None}}
    return res


def reduce_logprobs(ref_path: str, others: list[str], out_dir: Path, k: int = 20) -> list[Path]:
    """Small, committable copies of logprob files: per position the reference keeps its top-k, and
    every other runtime keeps its own top-1 plus its log-probs at the reference's top-k ids, in the
    'top' format compare_logprobs reads. compare_logprobs gives the same result on the copies."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ref = json.loads(Path(ref_path).read_text())
    written = []
    for path in [ref_path, *others]:
        o = ref if path == ref_path else json.loads(Path(path).read_text())
        red = {key: val for key, val in o.items() if key != "lp"} | {"reduced_from": tilde(path), "lp": {}}
        for pos, r in ref["lp"].items():
            if pos not in o["lp"]:
                continue
            ids = [int(i) for i, _ in r["top"][:k]]
            x = o["lp"][pos]
            if "full" in x:
                own = max(range(len(x["full"])), key=x["full"].__getitem__)
                pairs = {i: x["full"][i] for i in [own, *ids]}
            else:
                pairs = {int(i): v for i, v in x["top"]}
            red["lp"][pos] = {"top": sorted(([i, v] for i, v in pairs.items()), key=lambda t: -t[1])}
        dst = out_dir / f"{Path(path).stem}.reduced.json"
        if dst.exists():
            raise ValueError(f"refusing to overwrite {dst}")
        dst.write_text(json.dumps(red) + "\n", encoding="utf-8")
        written.append(dst)
    return written


def lmstudio_file(model_id: str) -> Path | None:
    hits = list(Path("~/.lmstudio/models").expanduser().glob(f"*/{model_id}/*.gguf"))
    return hits[0] if len(hits) == 1 else None


def versions() -> dict:
    v = {"python": platform.python_version(), "platform": platform.platform()}
    try:
        import mlx.core as mx
        import mlx_lm
        v |= {"mlx_lm": mlx_lm.__version__, "mlx": mx.__version__}
    except ImportError:
        v["mlx_lm"] = None
    return v


def main_run(a) -> int:
    prompts_path = Path(a.prompts)
    data = json.loads(prompts_path.read_text(encoding="utf-8"))
    items = data["items"][: a.limit] if a.limit else data["items"]
    ident: dict = {"prompt_set": {"path": tilde(prompts_path), "sha256": sha_file(prompts_path), "n": len(items)},
                   "decoding": DECODING}
    stages: dict[str, dict] = {}
    exp = dict(e.split("=", 1) for e in a.expect)

    def stage(name, available, why, fn, ids):
        if not available:      # identities are still recorded, so a wrong file fails even unrun
            stages[name] = {"status": f"unavailable: {why}", "identity": ids}
            return
        t0 = time.time()
        try:
            runs = [fn() for _ in range(a.repeat)]
        except Exception as e:      # a stage that cannot run is reported, never treated as agreeing
            stages[name] = {"status": f"failed to run: {e}", "identity": ids}
            return
        stages[name] = {"status": "ran", "identity": ids, "outputs": runs[0], "seconds": round(time.time() - t0, 1),
                        # repeatability baseline: the same stage run again, greedy
                        "self_agreement": [sum(x == y for x, y in zip(runs[0], r, strict=True)) for r in runs[1:]]}

    base, adapter, fused = (Path(x).expanduser() if x else None for x in (a.base, a.adapter, a.fused))
    if base:
        ident["base"] = dir_identity(base, weights=a.hash_weights)
        ident["base"]["combined"] = hashlib.sha256(json.dumps(ident["base"], sort_keys=True).encode()).hexdigest()
    if adapter:
        ident["adapter"] = {"adapters.safetensors": sha_file(adapter / "adapters.safetensors"),
                            "adapter_config.json": sha_file(adapter / "adapter_config.json"),
                            "config": {k: v for k, v in json.loads((adapter / "adapter_config.json").read_text()).items()
                                       if k in ("lora_parameters", "num_layers", "learning_rate", "iters",
                                                "fine_tune_type", "mask_prompt")}}
    stage("mlx-adapter", bool(base and adapter), "needs --base and --adapter",
          lambda: run_mlx(base, adapter, items), {"adapter": ident.get("adapter", {}).get("adapters.safetensors")})
    fused_id = None
    if fused:
        fused_id = dir_identity(fused, weights=a.hash_weights)
        fused_id["combined"] = hashlib.sha256(json.dumps(fused_id, sort_keys=True).encode()).hexdigest()
    stage("mlx-fused", bool(fused), "needs --fused", lambda: run_mlx(fused, None, items), fused_id)
    server = Path(a.llama_server).expanduser() if a.llama_server else None
    for name, f, port in (("gguf-bf16", a.gguf_bf16, 8091), ("gguf-q4", a.gguf_q4, 8092)):
        p = Path(f).expanduser() if f else None
        ok = bool(p and p.exists() and server and server.exists())
        stage(name, ok, f"needs --{name.replace('gguf-', 'gguf-')} file and --llama-server binary",
              lambda p=p, port=port: run_llama_server(server, p, items, port),
              {"file": tilde(p) if p else None, "sha256": sha_file(p) if p and p.exists() else None})
    if a.lmstudio_q4_id:
        f = lmstudio_file(a.lmstudio_q4_id)

        def lms():
            sys.path.insert(0, str(ROOT))
            from ibeto.llm.manager import load_model
            load_model(a.lmstudio_q4_id)
            return run_openai("http://localhost:1234/v1", a.lmstudio_q4_id, items)
        stage("lmstudio-q4", True, "", lms, {"id": a.lmstudio_q4_id, "file": tilde(f) if f else None,
                                             "sha256": sha_file(f) if f else None})

    # identities: expected vs observed
    observed = {"adapter": ident.get("adapter", {}).get("adapters.safetensors"),
                "base": ident.get("base", {}).get("combined"),
                "fused": (fused_id or {}).get("combined"),
                "gguf-bf16": (stages.get("gguf-bf16", {}).get("identity") or {}).get("sha256"),
                "gguf-q4": (stages.get("gguf-q4", {}).get("identity") or {}).get("sha256"),
                "lmstudio-q4": (stages.get("lmstudio-q4", {}).get("identity") or {}).get("sha256")}
    checks = {k: {"expected": exp.get(k), "observed": observed.get(k),
                  "match": None if exp.get(k) is None or observed.get(k) is None else exp[k] == observed[k]}
              for k in set(exp) | set(observed)}
    ran = [s for s, v in stages.items() if v["status"] == "ran"]
    # every stage that produced outputs must be covered by matching expected identities
    needs = {"mlx-adapter": ["base", "adapter"], "mlx-fused": ["fused"], "gguf-bf16": ["gguf-bf16"],
             "gguf-q4": ["gguf-q4"], "lmstudio-q4": ["lmstudio-q4"]}
    uncovered = sorted(k for s in ran for k in needs[s] if (checks.get(k) or {}).get("match") is not True)
    pairs = {}
    for i, s1 in enumerate(ran):
        for s2 in ran[i + 1:]:
            o1, o2 = stages[s1]["outputs"], stages[s2]["outputs"]
            pairs[f"{s1} vs {s2}"] = {"exact_agreement": sum(x == y for x, y in zip(o1, o2, strict=True)), "n": len(items)}
    fielded = [(i, x["field"]) for i, x in enumerate(items) if x.get("field")]
    fields = {s: {"valid": sum(field_valid(stages[s]["outputs"][i], fd) for i, fd in fielded), "n": len(fielded)}
              for s in ran}
    disagreements = [{"id": x["id"], "kind": x["kind"], "user": x["messages"][1]["content"],
                      **{s: stages[s]["outputs"][i] for s in ran}}
                     for i, x in enumerate(items) if len({stages[s]["outputs"][i] for s in ran}) > 1]
    if any(c["match"] is False for c in checks.values()):
        status = "FAILED: identity mismatch"
    elif not ran or uncovered:
        status = "unverified" + (f": no matching expected identity for {', '.join(uncovered)}" if uncovered else "")
    else:
        status = "identities verified; behavioural parity: see exact agreement, field validity and adjudication"
    res = {"status": status, "identity_checks": checks, "identity": ident, "versions": versions(),
           "stages": {s: {k: v for k, v in d.items() if k != "outputs"} for s, d in stages.items()},
           "exact_agreement": pairs, "field_validity": fields,
           "semantic_adjudication": "not performed: requires German human adjudication of the disagreements below",
           "disagreements": disagreements,
           "outputs": {s: stages[s]["outputs"] for s in ran}, "ids": [x["id"] for x in items]}
    out = Path(a.out)
    if out.exists():
        print(f"refusing to overwrite {out}", file=sys.stderr)
        return 2
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"status: {status}")
    for k, c in sorted(checks.items()):
        print(f"  identity {k:12} expected {str(c['expected'])[:12]} observed {str(c['observed'])[:12]} match {c['match']}")
    for s, v in stages.items():
        print(f"  stage {s:12} {v['status']}" + (f" ({v['seconds']} s)" if "seconds" in v else "")
              + (f"; repeat self-agreement {v['self_agreement']}/{len(items)}" if v.get("self_agreement") else ""))
    for p, v in pairs.items():
        print(f"  exact agreement {p}: {v['exact_agreement']}/{v['n']}")
    for s, v in fields.items():
        print(f"  field validity {s}: {v['valid']}/{v['n']}")
    print(f"  disagreements listed for adjudication: {len(disagreements)} -> {out}")
    return 1 if status.startswith("FAILED") else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    mp = sub.add_parser("make-prompts")
    mp.add_argument("--pack", required=True)
    mp.add_argument("--valid", required=True)
    mp.add_argument("--n-valid", type=int, default=24)
    mp.add_argument("--out", required=True)
    rp = sub.add_parser("run")
    rp.add_argument("--prompts", required=True)
    rp.add_argument("--base")
    rp.add_argument("--adapter")
    rp.add_argument("--fused")
    rp.add_argument("--gguf-bf16")
    rp.add_argument("--gguf-q4")
    rp.add_argument("--llama-server")
    rp.add_argument("--lmstudio-q4-id")
    rp.add_argument("--expect", action="append", default=[],
                    help="KEY=sha256; keys: base, adapter, fused (combined identity sha), gguf-bf16, gguf-q4, lmstudio-q4")
    rp.add_argument("--hash-weights", action="store_true", help="also hash the base/fused safetensors (slow)")
    rp.add_argument("--limit", type=int)
    rp.add_argument("--repeat", type=int, default=1, help="run every stage this many times (repeatability baseline)")
    rp.add_argument("--out", required=True)
    lp = sub.add_parser("logprobs")
    lp.add_argument("--runtime", choices=["hf", "mlx", "llama"], required=True)
    lp.add_argument("--model", required=True, help="HF model dir (tokenizer; weights for hf/mlx)")
    lp.add_argument("--gguf")
    lp.add_argument("--llama-server")
    lp.add_argument("--prompts", required=True)
    lp.add_argument("--every", type=int, default=4)
    lp.add_argument("--lengths", default="")
    lp.add_argument("--float32", action="store_true", help="mlx: compute in float32")
    lp.add_argument("--time-step-limit", help="mlx: override the Mamba dt clamp, e.g. 0,inf (diagnostic)")
    lp.add_argument("--out", required=True)
    rd = sub.add_parser("reduce-logprobs")
    rd.add_argument("--reference", required=True)
    rd.add_argument("others", nargs="+")
    rd.add_argument("--out-dir", required=True)
    cp = sub.add_parser("compare-logprobs")
    cp.add_argument("--reference", required=True)
    cp.add_argument("others", nargs="+")
    cp.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "logprobs":
        return logprobs(a)
    if a.cmd == "reduce-logprobs":
        for f in reduce_logprobs(a.reference, a.others, Path(a.out_dir)):
            print(f)
        return 0
    if a.cmd == "compare-logprobs":
        res = compare_logprobs(a.reference, a.others)
        for name, r in res.items():
            f = r["full_prompts"]
            print(f"{name}: full prompts top-1 agree {f['top1_agree']}/{f['n']}, median max|dlogp| {f['median_max_dlogp']:.3f}")
            for k, v in sorted(r["positions"].items()):
                if "@" in k:
                    print(f"   {k:22} top1 {'ok' if v['top1_agrees'] else 'DIFF'}  max|dlogp| {v['max_dlogp_top5']:.3f}")
        if a.out:
            Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        return 0
    if a.cmd == "make-prompts":
        make_prompts(Path(a.pack).expanduser(), Path(a.valid).expanduser(), a.n_valid, Path(a.out))
        return 0
    return main_run(a)


if __name__ == "__main__":
    sys.exit(main())
