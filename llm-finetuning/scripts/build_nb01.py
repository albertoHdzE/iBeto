"""Build notebooks/01-instruction-data.ipynb (edit here, not the notebook)."""

from _ft import SETUP, Notebook, closing, header

nb = Notebook("01-instruction-data.ipynb")
header(nb, "01", "Instruction data you can trust",
       "We need about two thousand examples of a tutor using the facts it is given. Where do they come "
       "from, how do we know none of them teaches a wrong fact, and how do we know none of them leaks "
       "the test?",
       "Lesson 3 (BLD 7: templates, masking) + Lesson 7 (synthetic data: generate, filter, check)",
       "25 min", "build_nb01.py")
nb.code(SETUP + '''
import gzip, runpy
from ibeto.finetune import sft_data as S
def read_gz(p):
    return [json.loads(x) for x in gzip.open(p, "rt", encoding="utf-8")]
train, valid = read_gz(FT_DATA / "sft_train.jsonl.gz"), read_gz(FT_DATA / "sft_valid.jsonl.gz")
for p in (FT_DATA / "sft_train.jsonl.gz", FT_DATA / "sft_valid.jsonl.gz"): artefact(p)
print(len(train), "training and", len(valid), "validation examples")
''')

nb.md("""
## 1. One example, whole

An instruction example is one chat with three turns (BLD 7, PRA 12):

1. the **system** prompt, exactly as the app sends it: the tutor prompt plus the pack's facts for
   this question;
2. the learner's **question**;
3. the **answer** we want.
""")
nb.code("""
e = next(x for x in train if x["meta"]["kind"] == "gender_premise" and x["meta"]["lang"] == "en")
system, user, answer = (m["content"] for m in e["messages"])
print("SYSTEM (tutor prompt cut; the facts part):\\n", system[system.index("Verified facts"):][:700], "\\n")
print("USER:     ", user)
print("ASSISTANT:", answer)
""")
nb.md("""
**Where the answer comes from.** No model wrote it. A template filled with one fact read from the
pack wrote it. That is the whole trust argument of this notebook: if the pack is right and the
template is right, the example is right.

The question is a false premise, and the answer corrects it with the fact shown in the facts block.
That is the behaviour we want the model to learn.
""")

nb.md("""
## 2. What the model is trained on: only the answer

During training, the model predicts every next token. But we do not want it to learn to *write* tutor
prompts or questions; we want it to learn to **answer**. So the loss is computed on the answer tokens
only. In BLD 7 this is done by setting the target of every other position to **−100**, the value
PyTorch's `cross_entropy` ignores. mlx-lm does the same with `mask_prompt: true`, which is in our
configs.

How much of each example is masked? We measure it in characters (a rough stand-in for tokens):
""")
nb.code("""
share = [len(x["messages"][2]["content"]) / sum(len(m["content"]) for m in x["messages"]) for x in train]
print(f"answer share of the characters: median {np.median(share):.3f}, max {max(share):.3f}")
fig, ax = plt.subplots(figsize=(6, 2.2))
ax.hist(share, bins=40, color=ACCENT_C); ax.set_xlabel("share of the example the loss sees (characters)")
ax.set_ylabel("examples"); plt.tight_layout(); plt.show()
""")
nb.md("""
About **one character in fifty** carries the loss. Without the mask, almost all the training signal
would go into memorising the tutor prompt and the dictionary layout. That would waste the training,
and it could teach the model to recite facts blocks.
""")

nb.md("""
## 3. What is in the data

Each pack noun gives:
- a gender question;
- a plural question, if the pack's plural is unambiguous;
- a false-premise question;
- a learner sentence, half with a wrong article and half already correct.

Each pack verb gives:
- an auxiliary question;
- a false-premise question;
- for *sein* verbs, a learner sentence. **[Audit correction 2026-11-28]** That is what the generator
  *intended*: none of these sentences survived its filters (section 6).

The false-friend table gives one question per row. About a third of the questions are written in
German, and those are answered in German.
""")
nb.code("""
df = pd.DataFrame([x["meta"] | {"split": "train"} for x in train] + [x["meta"] | {"split": "valid"} for x in valid])
display(pd.crosstab(df.kind, df.lang, margins=True))
""")
nb.md("""
Two kinds of question are **missing on purpose**:

- **Preposition cases.** The pack's key facts do not state them, so no template could fill them from
  a verified fact. The 18 case questions of held-out set 4 therefore test *transfer* only.
- **Meaning questions.** Wiktionary's first sense is sometimes rare or technical, so a meaning
  template would teach odd answers.
""")

nb.md("""
## 4. Filters, and what they caught

A generator is code, and code has bugs. Each bug here would have become a training example teaching
a wrong fact, so three checks run on the data:

| check | what it does | what it caught |
|---|---|---|
| an unambiguous fact | genders like `m/n`, verbs with "haben or sein", homographs with another gender: skipped | *aufstehen*, *passieren* were also removed from set 4 for this reason |
| an independent re-check | every gender, plural and auxiliary in the data is re-read from the pack's entry table by a separate SQL query (`tests/test_sft_data.py`) | **Kenntniss**, an obsolete spelling, and **Zoll**, two entries with different plurals (*Zölle*, *Zoll*): both fixed before training |
| leakage | no held-out word in a question or answer; no 8-word sequence shared with a held-out prompt | 3 examples dropped |

The re-check does not cover everything. Here is a defect it could not see, because the pack itself
says it: the plural of a plural-only noun is stored as "plural: only".
""")
nb.code("""
odd = [x for x in train + valid if x["meta"]["kind"] == "plural"
       and not any(w[:1].isupper() for w in x["messages"][2]["content"].split("die ")[-1].split()[:1])]
for x in odd:
    split = "valid" if x in valid else "train"
    print(f"[{split}] {x['messages'][1]['content']!r} -> {x['messages'][2]['content']!r}")
""")
nb.md("""
One example, in the validation split, teaches "die only". Notebook 04 shows that the trained model
answered "die Shorts" anyway. Data v1 is kept exactly as it was trained, and the generator now refuses
such plurals (`noun_fact`).
""")

nb.md("""
## 5. Leakage, re-checked here

The leakage rule is re-run on the published data, against all held-out sets, read from their owner:
""")
nb.code("""
mk = runpy.run_path(str(REPO / "scripts" / "make_sft_data.py"))
words, prompts, _ = mk["heldout"]()
problems = S.leakage(train + valid, words, prompts)
print(len(words), "held-out words;", len(prompts), "held-out prompts; problems:", len(problems))
tw = {x["meta"]["word"] for x in train}; vw = {x["meta"]["word"] for x in valid}
print("words in both train and validation:", len(tw & vw))
""")

nb.md("""
### Stop and predict

Twelve examples are drawn at random below. Before reading them, guess how many state a wrong fact.

Then read them as the domain expert, checking each fact against your own knowledge or Wiktionary.
""")
nb.code("""
for x in random.Random(1).sample(train, 12):
    print(f"[{x['meta']['kind']}/{x['meta']['lang']}] {x['messages'][1]['content']}\\n      -> {x['messages'][2]['content']}")
""")
nb.md("""
When this notebook was written, Claude acted as the expert and audited 36 random examples **[EXPERT
LABELS]** (AI-assistant annotations, not a human German expert). All 36 facts were right. Some
sentences were odd but grammatical ("*Ich finde die Scheidung gut*"). The weakness of this data is
not wrong facts but **narrow style**: a few templates, repeated. Notebook 05 checks whether that
narrowness cost the model anything elsewhere.

**[Audit correction 2026-11-28]** "Not wrong facts" was too strong: the facts were right, but some
*sentences* built from them were wrong. Section 6 replays the audit.
""")

nb.md("""
## 6. Audit correction (2026-11-28): what the saved data really contains

Written after the evaluation and an external review (`ERRATUM_2026-11-28.md`). The counts are taken
from the examples themselves (`ibeto.eval.audit`), not from which branches the generator has.
""")
nb.code("""
from ibeto.eval import audit as AU
for name, rows_ in (("train", train), ("valid", valid)):
    c = AU.coverage(rows_)["sentence"]
    print(f"{name}: {c['n']} sentences, {c['by_status']}, families {c['by_family']}")
print("auxiliary false premises in train, by language:",
      {k: v for k, v in AU.coverage(train)["by_kind_lang"].items() if k.startswith("aux_premise")})
for x in AU.suspect_accusatives(train + valid):
    print(f"  lemma copied into the accusative [{x['kind']}]: {x['user']!r} -> {x['answer'][:70]!r}")
for x in AU.grammatical_wrong_sentences(train + valid)[:5]:
    print(f"  'wrong' but a grammatical plural: {x['user']!r}")
print("grammatical plurals labelled wrong:", len(AU.grammatical_wrong_sentences(train + valid)))
""")
nb.md("""
**Reading it.**

- **Zero verb sentences.** Every learner sentence is a noun frame. The *sein*-verb sentences were
  built and then dropped by the grounding filter: the word picker never retrieved a participle
  (*gegangen*), so the verb's entry was never in the facts. Nothing reported the loss. Data v2's
  generator records every rejection and must pass a coverage gate after all filters
  (`ibeto.finetune.coverage`).
- **Correct facts, wrong sentences.** The accusative frame copied the lemma: "den Student" should be
  "den Studenten". And "Ich finde die Wecker gut" was labelled wrong although *die Wecker* is a
  grammatical plural. Checking the gender does not check the sentence. The screen above is a
  screen (on the genitive ending), not a proof: German review decides.
- **Task imbalance.** Auxiliary false premises: 17 German against 124 English. The overall 818/1,061
  language ratio hides it.
""")

closing(
    nb,
    {"instruction example": "system prompt + question + ideal answer; the unit of supervised fine-tuning",
     "prompt masking (−100)": "the loss ignores every position that is not part of the answer",
     "template-generated data": "answers written by filling a template with a verified fact, not by a model",
     "leakage": "test content inside training data; it turns a test of generalisation into a test of memory"},
    [("Why not ask a strong model (say a 70B) to write more natural answers?",
      "Its answers could contain errors the pack does not, and its licence may restrict training on its "
      "outputs. A template answer is only as wrong as the fact, which the pack's source vouches for."),
     ("The leakage check exempts the system prompt. Why is that not cheating?",
      "The facts block is retrieval: at test time the app shows the same facts. What must not leak is "
      "a question or an answer of the test.")],
    ["Training data whose facts are the pack's, checked twice, and that does not contain the held-out sets."],
    ["That the data is varied enough: it is a few templates.",
     "That every pack fact is right: the pack's source (Wiktionary) can be wrong, as the 'plural: only' case shows."],
    """
    Write a new question template for the gender kind in `ibeto/finetune/sft_data.py`
    (`Q["gender"]`), regenerate with `scripts/make_sft_data.py`, and run `pytest tests/test_sft_data.py`.
    Does your template pass the 8-word leakage check against held-out set 4?
    """)
nb.save()
