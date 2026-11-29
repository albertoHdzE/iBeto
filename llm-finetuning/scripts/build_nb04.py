"""Build notebooks/04-adapter-to-phone.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("04-adapter-to-phone.ipynb")
header(nb, "04", "From adapter to phone",
       "The model was trained in bf16 with mlx on a Mac. The phone runs a 4-bit GGUF with llama.cpp. Is "
       "the model on the phone still the model we trained?",
       "Lesson 10 (merging, quantising, shipping) + Lesson 6 (4-bit weights)", "20 min", "build_nb04.py")
nb.code(SETUP + '''
import re
sizes = load(FT_DATA / "exported_models.json"); par = load(FT_DATA / "export_parity_lr1e-5_it550.json")
for p in ("exported_models.json", "export_parity_lr1e-5_it550.json"): artefact(FT_DATA / p)
''')

nb.md("""
## 1. Three steps, three places to break

| step | tool | what happens | what could go wrong |
|---|---|---|---|
| **fuse** | `mlx_lm fuse` | W ← W + scale · B A, for every adapted layer; the adapter disappears | the wrong scale, or a transposed matrix |
| **convert** | llama.cpp `convert_hf_to_gguf.py` | the weights are written in GGUF, the format llama.cpp reads | Mamba layers are stored differently in mlx and in Hugging Face |
| **quantise** | `llama-quantize … Q4_K_M` | each weight is stored in under 5 bits instead of 16 | a small learned change could be rounded away |

The last row is the subtle one. LoRA's correction to each weight is tiny. Could 4-bit rounding erase
it? Section 3 measures that.
""")

nb.md("## 2. Sizes")
nb.code("""
t = pd.DataFrame([{"file": k, "GB": v["bytes"] / 1e9} for k, v in sizes.items()]).round(3)
display(t)
q4, bf = sizes["ibeto-de-ft1-Q4_K_M.gguf"]["bytes"], sizes["ibeto-de-ft1-bf16.gguf"]["bytes"]
print(f"bits per weight after Q4_K_M: {16 * q4 / bf:.2f} (from 16)")
comm = sizes["community:granite-4.0-h-micro-Q4_K_M.gguf"]["bytes"]
print(f"our base Q4 vs the community GGUF the app ships: {sizes['base-Q4_K_M.gguf']['bytes'] - comm} bytes apart")
""")
nb.md("""
Two checks are in this table:

1. **The format is a bit over 4 bits per weight.** Q4_K_M keeps a scale for every small block of
   weights, and it stores a few sensitive tensors at higher precision. Those overheads take it above
   4 bits.
2. **Our base conversion reproduces the published model to within a few hundred bytes**, which is
   metadata. That is why system A (the base) was built through the same pipeline as system B (the
   fine-tune): the two differ only in their weights.
""")

nb.md("""
## 3. Parity: same questions, both ends of the pipeline

We asked 40 validation questions twice, with greedy decoding (always the most likely token):

1. to the **trained model**: mlx, the bf16 base plus the adapter;
2. to the **phone model**: fused, converted, Q4_K_M, run by llama.cpp in LM Studio.

The model tested here was an early candidate (lr 1e-5, step 550), and the pipeline is the same for
the final one. **[Audit correction 2026-11-28]** A shared pipeline does not make the check carry
over: this section measures the lr 1e-5 / step 550 adapter only, and its artefact records no model
identities. Section 4 repeats the check on the **selected** adapter, with identities.

### Stop and predict

How many of the 40 answers will be **word for word** the same at both ends? How many will state the
**same fact**?
""")
nb.code("""
items = pd.DataFrame(par["items"])
print(f"word for word: trained = target {par['mlx_exact']}/{par['n']}, phone = target {par['gguf_exact']}/{par['n']}, "
      f"trained = phone {par['mlx_gguf_agree']}/{par['n']}")
def fact(row):
    \"\"\"The fact an answer must state, read from the target: an article + noun, an 'ich ...' form,
    a corrected sentence, a meaning, or 'correct'.\"\"\"
    t, k = row.target, row.kind
    if k == "sentence_right": return ("correct", "richtig")
    q = re.findall(r'"([^"]+)"', t)
    if k in ("aux", "aux_premise", "sentence_wrong", "false_friend"): return (q[0] if k != "aux" else q[-1],)
    m = re.findall(r"\\b([Dd](?:er|ie|as) [A-ZÄÖÜ]\\w+)", t)
    return (m[-1],) if m else (t,)          # no article + noun in the target: demand the target itself
for side in ("mlx", "gguf"):
    items[f"{side} fact"] = [any(f in a.lower() for f in map(str.lower, fact(r))) for r, a in zip(items.itertuples(), items[side])]
print("same fact as the target:", {s: int(items[f"{s} fact"].sum()) for s in ("mlx", "gguf")})
display(items[~(items["mlx fact"] & items["gguf fact"])][["kind", "user", "target", "mlx", "gguf"]])
""")
nb.md("""
**Reading it.** The two ends often choose a *different template* for the same answer: "Actually, X
takes haben…" against "That is not right: the Perfekt of X uses haben…". Rounding to 4 bits moves the
probabilities a little, and greedy decoding then takes the other branch. That is why word-for-word
agreement is only moderate.

The facts are what matter, and they agree: 39 of 40 at both ends. The one flagged row is *Shorts*,
whose **target** is the defect from notebook 01. Both ends answered "die Shorts", which is better
than the data they were trained on, so in fact all 40 are right.

One phone answer has a small glitch ("…accusative das takes"). A sample of 40 cannot rule out rarer
glitches. The held-out evaluation, run on the phone model itself, does.
""")

nb.md("""
## 4. Audit correction (2026-11-28): the selected adapter, stage by stage

Written after the evaluation. `scripts/export_parity.py run` sent 80 frozen development prompts
(24 validation examples, plus set 4's `german` and `sentence` strata, which are spent) through every
stage of the **selected** adapter (lr 5e-5, step 850), greedy, and recorded the sha256 of what ran.
Three measurements are kept apart: exact text agreement, validity of a typed target field (only the
17 validation prompts that have one), and semantic adjudication, which needs a German reviewer and is
not done here.
""")
nb.code("""
pp = FT_DATA / "export_parity_lr5e-5_it850_dev_repeat_2026-11-28.json"; artefact(pp)
sel = load(pp)
print("status:", sel["status"])
for k, c in sorted(sel["identity_checks"].items()):
    print(f"  {k:12} expected {str(c['expected'])[:12]}… observed {str(c['observed'])[:12]}… match {c['match']}")
ids, out = sel["ids"], sel["outputs"]
groups = {"validation (in-template)": [i for i, x in enumerate(ids) if x.startswith("valid")],
          "set 4 german + sentence": [i for i, x in enumerate(ids) if not x.startswith("valid")]}
chain = ["mlx-adapter", "mlx-fused", "gguf-bf16", "gguf-q4", "lmstudio-q4"]
tab = pd.DataFrame({g: {f"{a} -> {b}": f"{sum(out[a][i] == out[b][i] for i in ix)}/{len(ix)}"
                        for a, b in zip(chain, chain[1:])} for g, ix in groups.items()})
display(tab)
print("typed field valid:", {s: f"{v['valid']}/{v['n']}" for s, v in sel["field_validity"].items()})
print("disagreements listed for German adjudication:", len(sel["disagreements"]))
print("repeatability (each stage run twice, greedy):", {s: f"{v['self_agreement'][0]}/{len(ids)}" for s, v in sel["stages"].items()})
""")
nb.md("""
**Reading it.**

- The identities that were recorded match: the adapter is the one `RUNS.md` selected, and the GGUF
  files are the ones evaluated (the LM Studio copy is the same file). The base and fused weights are
  hashed here for the first time; with no earlier record to compare against, the tool reports them,
  and so the whole run, as **unverified**. (An earlier run of this check printed "verified" under a
  more lenient rule that an independent review rejected.)
- Every stage is deterministic: run twice, it gives the same 80 answers. So the differences below are
  real, not run-to-run noise. Even the same Q4 file differs between llama-server and LM Studio
  (which bundles its own llama.cpp build).
- On in-template validation prompts the stages mostly agree, as in section 3.
- On set 4's German and sentence prompts, exact agreement **drops at the MLX → GGUF step**
  (fused bf16 → GGUF bf16), before any quantisation. The chat template is not the cause: llama.cpp's
  rendered prompt was identical to mlx's on the 4 prompts checked. Kernel numerics, conversion or
  tokenisation remain possible; not resolved.
- At least one disagreement is semantic, not wording: for "Ich finde die Grippe gut." the MLX stages
  answer "Fast. Richtig ist: …" (repeating the same sentence), the GGUF stages "Ja, der Satz ist
  richtig."

So **the end-to-end Q4 result of notebook 05 stands for the configuration that was tested, but its
attribution to training alone does not follow**: export and runtime change behaviour on exactly the
prompts where the fine-tune failed. Whether the changes are better or worse needs the adjudication.
""")

nb.md("""
## 5. Audit correction (2026-11-28): which runtime runs the real model?

The rendered prompts and token ids of mlx and llama.cpp were identical on all 80 prompts, yet the
answers differed. So the forward passes differ. To see which one is right, the **base** model's
next-token log-probabilities at the end of 20 prompts (and of their first 128 / 512 / 1,024 tokens)
were compared against the reference implementation (transformers, float32), with
`scripts/export_parity.py logprobs` and `compare-logprobs`.
""")
nb.code("""
fp = FT_DATA / "runtime_fidelity_base_2026-11-28.json"; artefact(fp)
fid = load(fp)
rows = []
for name, r in fid.items():
    pos = r["positions"]
    row = {"runtime": name, "top-1 = reference (full prompts)": f"{r['full_prompts']['top1_agree']}/{r['full_prompts']['n']}",
           "median gap, full prompt": round(r["full_prompts"]["median_max_dlogp"], 3)}
    for L in ("128", "512"):
        xs = sorted(p["max_dlogp_top5"] for k, p in pos.items() if k.endswith("@" + L))
        row[f"median gap @{L}"] = round(xs[len(xs) // 2], 3)
    row["largest gap"] = round(max(p["max_dlogp_top5"] for p in pos.values()), 3)
    rows.append(row)
display(pd.DataFrame(rows).set_index("runtime"))
import dataclasses
from mlx_lm.models.granitemoehybrid import ModelArgs
mlx_default = next(f.default for f in dataclasses.fields(ModelArgs) if f.name == "time_step_limit")
print("time_step_limit in the model's config.json:", load(FT_DATA / "granite_config.json").get("time_step_limit", "not set"))
print("mlx-lm default when unset:", mlx_default, "| transformers default: (0.0, inf)")
""")
nb.md("""
**Reading it.** llama.cpp, the engine of the phone and of every evaluation, matches the reference.
mlx-lm, the engine that **trained** the adapter, does not once prompts get long, in float32 as well as
bf16. The cause is one parameter: the model's config does not set the Mamba time-step clamp, and
mlx-lm 0.32.2 then uses (0.001, 100) where the reference uses (0, ∞). With the clamp set to (0, ∞)
(the `tsl` row) mlx-lm matches the reference.

83 % of the training examples are longer than 512 tokens. So the adapter was trained, validated and
selected on a forward pass that is not the model it was evaluated as. The A/B comparison stays fair
(both ran on llama.cpp), but this is a concrete candidate cause of the failure, to be tested by a
corrected run; `scripts/train.py` now refuses to train with the mismatched clamp.
""")

closing(
    nb,
    {"fuse / merge": "add scale · B·A into W, so the shipped model has no separate adapter",
     "GGUF": "the single-file model format of llama.cpp, the engine on both phones",
     "Q4_K_M": "llama.cpp's 4-bit scheme with per-block scales and some tensors at higher precision",
     "export parity": "the same inputs to the trained and the shipped model, outputs compared"},
    [("Why evaluate the phone model on set 4, and not the mlx model?",
      "The learner gets the phone model. Any change from fusing, converting or quantising is part of "
      "what is shipped, so it must be inside the measurement."),
     ("Why do greedy answers differ in wording but not in fact?",
      "Quantisation shifts probabilities slightly; where two templates are nearly tied, the argmax "
      "flips. The fact tokens, copied from the facts block, have a large margin.")],
    ["The exported 4-bit model keeps the trained behaviour on a validation sample."],
    ["That no rare defect was introduced: 40 questions cannot show that."],
    """
    Write the parity check for a quantisation that is *more* aggressive (`Q3_K_M` or `Q2_K` with
    `llama-quantize`), and predict first: at which level do the facts start to differ?
    """)
nb.save()
