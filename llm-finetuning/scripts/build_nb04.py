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
the final one.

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
