"""Build notebooks/02-lora-by-hand.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("02-lora-by-hand.ipynb")
header(nb, "02", "LoRA by hand, on Granite",
       "The training log said 'Trainable parameters: 0.189 % (6.016M/3191.389M)'. Where does that "
       "number come from, matrix by matrix, and what is the 'scale' in our config?",
       "Lesson 5 (BLD App. E · Hu et al. 2021) + Lesson 6 (why the base can stay frozen)",
       "25 min", "build_nb02.py")
nb.code(SETUP + '''
cfg = load(FT_DATA / "granite_config.json"); shapes = load(FT_DATA / "adapter_shapes.json")
acfg = load(FT_DATA / "adapter_config.json")
for p in ("granite_config.json", "adapter_shapes.json", "adapter_config.json"): artefact(FT_DATA / p)
''')

nb.md("""
## 1. The idea in one picture

A linear layer computes **y = W x**, where W is a `d_out × d_in` matrix. Full fine-tuning changes
every entry of W. LoRA (Hu et al. 2021, arXiv 2106.09685) **[PUBLISHED]** freezes W and learns a
correction that is a product of two thin matrices:

  **y = W x + s · B (A x)**,  A: `r × d_in`,  B: `d_out × r`,  r small (here 8)

| | W (frozen) | A and B (trained) |
|---|---|---|
| entries | d_out · d_in | r · (d_in + d_out) |
| for 2048 → 8192 | 16,777,216 | 81,920 |

**Why it can work.** The paper's hypothesis is that the *change* a task needs has a low "intrinsic
rank": a few directions are enough. A rank-8 update can only push the layer's output in 8 directions,
which is a strong constraint and suits a narrow behaviour like ours.

**Why B starts at zero.** At step 0, B·A = 0, so the fine-tuned model *is* the base model. That is
why our validation loss before training (3.440) is the base model's own loss on our answers.
""")

nb.md("""
## 2. Granite's layers

This Granite model is a **hybrid**: most blocks are Mamba-2 state-space layers, and a few are
attention layers. Every block has an MLP.
""")
nb.code("""
types = cfg["layer_types"]
print("blocks:", cfg["num_hidden_layers"], "| hidden size:", cfg["hidden_size"], "| MLP size:", cfg["intermediate_size"])
print("attention blocks at:", [i for i, t in enumerate(types) if t == "attention"])
fig, ax = plt.subplots(figsize=(8, 0.9))
ax.bar(range(40), 1, color=[ACCENT_C if t == "attention" else NEUTRAL_C for t in types], width=0.9)
ax.axvspan(23.5, 39.5, color=PASS_C, alpha=0.15); ax.set_yticks([]); ax.set_xlabel("block (blue: attention, grey: Mamba-2; green band: the 16 blocks we adapt)")
plt.tight_layout(); plt.show()
""")

nb.md("""
## 3. Count it by hand, then check against the file

Our config adapts the **last 16 blocks** (`num_layers: 16`). The adapter file lists every A and B
matrix that was trained. Group them by the layer they correct:
""")
nb.code("""
rows_ = []
for k, shp in shapes.items():
    if not k.endswith("lora_a"): continue
    layer = int(k.split(".")[2]); mod = ".".join(k.split(".")[3:-1])
    d_in, r = shp; d_out = shapes[k.replace("lora_a", "lora_b")][1]
    rows_.append({"block": layer, "type": types[layer], "module": mod, "d_in": d_in, "d_out": d_out, "r": r,
                  "W entries (frozen)": d_in * d_out, "A+B entries (trained)": r * (d_in + d_out)})
lt = pd.DataFrame(rows_)
per = lt.groupby(["type", "module"]).agg(blocks=("block", "nunique"), d_in=("d_in", "first"), d_out=("d_out", "first"),
                                          trained_each=("A+B entries (trained)", "first"), trained=("A+B entries (trained)", "sum"))
display(per)
total = int(lt["A+B entries (trained)"].sum())
print(f"total trained entries: {total:,}  (mlx-lm's log: 6.016M)")
""")
nb.md("""
### Stop and predict

The MLP's `gate_proj` maps 2048 → 8192. How many entries do A and B have for one such layer at r = 8?

<details><summary>Answer</summary>

A: 2048 × 8 and B: 8 × 8192, so 8 × (2048 + 8192) = **81,920**, against 16,777,216 for W: about
half of one percent. The classic slip is to count only one of the two matrices.

</details>

Now the share of the whole model. The base has 3,191,389 thousand parameters (mlx-lm's count):
""")
nb.code("""
print(f"trained share: {total / 3_191_389_000:.5f} = {100 * total / 3_191_389_000:.3f} %")
mem_full = 3_191_389_000 * (2 + 2 + 8)        # bf16 weights + bf16 grads + Adam's two fp32 moments
mem_lora = 3_191_389_000 * 2 + total * (2 + 2 + 8)
print(f"memory for weights+gradients+Adam state: full {mem_full / 1e9:.1f} GB, LoRA {mem_lora / 1e9:.1f} GB")
extra_full, extra_lora = 3_191_389_000 * (2 + 8), total * (2 + 2 + 8)
print(f"memory beyond the frozen weights: {extra_full / extra_lora:.0f}x smaller with LoRA")
""")
nb.md("""
This is the practical reason for LoRA. Gradients and optimiser state are needed only for the trained
entries, so the memory beyond the frozen weights shrinks by the factor printed above (several hundred times). The paper reports
up to 10,000× fewer trainable parameters and 3× less GPU memory for GPT-3 175B **[PUBLISHED]**.

The gain in memory is bounded because the frozen weights must still be held. QLoRA (Dettmers et al.
2023, arXiv 2305.14314) **[PUBLISHED]** stores those frozen weights in 4 bits. On a 96 GB Mac we did
not need that, but on a 16 GB laptop we would.
""")

nb.md("""
## 4. The "scale", and a convention to watch

The paper writes the update as **(α / r) · B A**: α is a constant, and dividing by r keeps the size of
the update roughly the same when you change r **[PUBLISHED]**. mlx-lm writes **scale · B A**, with no
division by r. We verified this in its source, `mlx_lm/tuner/lora.py`:
`y + (self.scale * z)`. So:
""")
nb.code("""
r, s = acfg["lora_parameters"]["rank"], acfg["lora_parameters"]["scale"]
print(f"our config: rank {r}, scale {s}  ->  in the paper's convention alpha = scale * r = {s * r:.0f}")
""")
nb.md("""
The same number means different things in different libraries. Hugging Face PEFT follows the paper
(`lora_alpha / r`); mlx-lm does not. When you copy hyperparameters between tools, convert them.
""")

closing(
    nb,
    {"LoRA": "freeze W; train a low-rank correction B·A added to its output",
     "rank r": "the number of directions the correction can use; here 8",
     "scale / alpha": "the multiplier of B·A; mlx-lm: scale; paper and PEFT: alpha / r",
     "trainable share": "trained entries / all parameters; here 0.189 %"},
    [("Why is the fine-tuned model identical to the base before the first step?",
      "B is initialised to zero, so B·A = 0 and y = W x."),
     ("You move a recipe from PEFT (r = 16, lora_alpha = 32) to mlx-lm. What scale do you set?",
      "alpha / r = 32 / 16 = 2.0.")],
    ["A by-hand count that matches the training log exactly.",
     "Why LoRA needs a fraction of full fine-tuning's memory."],
    ["That rank 8 or these 16 blocks are the best choice: they were not tuned beyond two learning rates."],
    """
    Compute the trained entries if `num_layers` were 40 (all blocks), using `per` above and the block
    types: how many attention blocks would join, and what would the share become?
    """)
nb.save()
