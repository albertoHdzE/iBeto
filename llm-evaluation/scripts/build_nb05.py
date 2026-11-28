"""Build notebooks/05-retrieval.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("05-retrieval.ipynb")
header(nb, "05", "Retrieval: was the right fact found, and was it used?",
       "When the tutor is wrong *with* the language pack, is the pack to blame (it did not find "
       "the fact) or the model (it had the fact and ignored it)?",
       "Lesson 8 (EVA 7)", "30 min", "build_nb05.py")
nb.code(SETUP)

nb.md("""
## 1. The pack is a retriever

A RAG system does two jobs: it **retrieves** passages, then it **generates** an answer from them.
Evaluate them separately, or you will not know which one to fix (EVA 7). In iBeto the "passages"
are rows of the German language pack (Wiktionary entries, Grimm Grammar sections, the false-friend
table), chosen for each question by `ibeto/packs/lookup.py` and pasted into the model's prompt.

For each question we have the snapshot of exactly what was retrieved (made from the published pack,
sha256 printed below) and the judge's verdict on each of three answers.
""")
nb.code("""
snap_path = EVAL_DATA / "grounding_snapshot.json"; artefact(snap_path)
snap = load(snap_path); print("pack sha256", snap["pack_sha256"][:16], "…")
ap = DATA / "de_pack_app_prompt_2026-11-28.json"; artefact(ap)
bench = load_bench()
MUST = {t[0]: t[2] for t in bench.HELDOUT_DE + bench.HELDOUT_DE2 + bench.HELDOUT_DE3}
answers = pd.DataFrame(rows(ap, "v0") + rows(ap, "heldout_de2_app_pack"))   # the app's setup, current pack
print(answers.qid.nunique(), "questions,", len(answers), "answers")
""")

nb.md("""
## 2. Three retrieval checks, one per stage

The gold standard per question is the set of keywords a correct answer must contain (`must` in the
benchmark, e.g. `["neuter", "das"]` for *Brot*). Retrieval is right if:

1. **picked**: the word asked about was chosen for lookup;
2. **found**: the pack returned an entry for it;
3. **fact visible**: one of the gold keywords appears in the text the model was shown.
""")
nb.code("""
def target(prompt):
    import re
    q = re.findall(r'"([^"]+)"', prompt)
    return q[0] if q else None
ret = []
for qid in answers.qid.unique():
    s = snap["questions"][qid]; tgt = target(s["prompt"])
    g = s["grounding"].lower()
    ret.append({"qid": qid, "target": tgt,
                "picked": tgt in s["picked"],
                "found": any(e["word"].lower() == (tgt or "").lower() for e in s["entries"]),
                "fact visible": any(k.lower() in g for k in MUST[qid]),
                "note": s["notes"][0]["note_id"] if s["notes"] else "",
                "false friend": bool(s["false_friends"])})
ret = pd.DataFrame(ret).set_index("qid")
display(ret.sort_values("fact visible"))
""")
nb.code("""
print("questions where the fact is NOT visible:", int((~ret["fact visible"]).sum()), "of", len(ret))
""")
nb.md("""
**A perfect column is a reason for suspicion, not celebration.** A keyword check is a cheap code
evaluator (Lesson 5: use code when you can), and it has errors of its own; here it can only be too
*lenient*. Read the case most likely to be a false "visible": *fahren*, where the gold keyword is
*sein*:
""")
nb.code("""
print("\\n".join(snap["questions"]["fahren_aux_de"]["grounding"].splitlines()[2:4]))
""")
nb.md("""
"sein" is present, but as "haben **or** sein": the pack gives both auxiliaries without saying when
each applies (*sein* for travelling, *haben* with a direct object). The check counts the fact as
visible; a learner, and the model, would not know which to pick. Count it as an **ambiguous fact**,
a retrieval-content problem the keyword check hides (`docs/content/PACKS.md` lists it as data work).
""")

nb.md("""
## 3. The four boxes

Cross retrieval (fact visible) with generation (judge PASS), per answer (EVA 7, Figure 7):

| | answer right | answer wrong |
|---|---|---|
| **fact retrieved** | the system works | **unfaithful generation**: the model had the fact and did not use it → fix the *model* |
| **fact not retrieved** | the model knew it anyway | **retrieval failure** → fix the *retriever* |
""")
nb.code("""
a = answers.join(ret["fact visible"], on="qid")
box = pd.crosstab(a["fact visible"].map({True: "fact retrieved", False: "fact not retrieved"}),
                  a["judge"].map({1: "answer right", 0: "answer wrong"}))
display(box)
wrong = a[a.judge == 0]
unfaithful = int(wrong["fact visible"].sum())
display(Markdown(f"**[RECOMPUTED]** Of {len(wrong)} wrong answers, **{unfaithful}** had the needed "
                 f"fact in front of them (generation failures) and {len(wrong) - unfaithful} did not "
                 "(retrieval failures)."))
""")
nb.code("""
fig, ax = plt.subplots(figsize=(5.6, 3.4)); ax.axis("off"); ax.set_xlim(0, 2); ax.set_ylim(0, 2)
cells = {("fact retrieved", "answer right"): (0, 1, PASS_C, "works"),
         ("fact retrieved", "answer wrong"): (1, 1, FAIL_C, "unfaithful: fix the MODEL"),
         ("fact not retrieved", "answer right"): (0, 0, NEUTRAL_C, "lucky: model knew it"),
         ("fact not retrieved", "answer wrong"): (1, 0, ACCENT_C, "fix the RETRIEVER")}
for (r, c), (x, y, col, txt) in cells.items():
    n = int(box.loc[r, c]) if r in box.index and c in box.columns else 0
    ax.add_patch(plt.Rectangle((x, y), 1, 1, color=col, alpha=0.25 if n else 0.07))
    ax.text(x + 0.5, y + 0.6, str(n), ha="center", fontsize=18); ax.text(x + 0.5, y + 0.3, txt, ha="center", fontsize=8)
ax.text(0.5, 2.05, "answer right", ha="center"); ax.text(1.5, 2.05, "answer wrong", ha="center")
ax.text(-0.05, 1.5, "fact\\nretrieved", ha="right", va="center"); ax.text(-0.05, 0.5, "fact not\\nretrieved", ha="right", va="center")
ax.set_title(f"Figure — {len(a)} answers, the app's setup with the pack", fontsize=9, loc="left", pad=18)
plt.tight_layout(); plt.show()
""")
nb.code("""
display(wrong[wrong["fact visible"]][["qid", "answer"]].drop_duplicates())
""")
nb.md("""
This is the most important diagnostic in the series. "*Fenster* ist maskulin" with *das Fenster* in
the prompt is the worst RAG failure the book names: an answer that **contradicts the retrieved
text** (EVA 7). No retrieval improvement can fix it; it is a property of the model. Notebook 08
follows that thread to fine-tuning.
""")

nb.md("""
## 4. Retrieval metrics, and the trap of easy queries

With one fact per question, the book's first metric is the **hit rate@k** (is a relevant item in
the top k?) and **MRR** (1 / rank of the first relevant item). Here the "ranked list" is the list of
entries the pack returned, and an entry is relevant if it contains a gold keyword.
""")
nb.code("""
GENDER_WORDS = {"m": "masculine der", "f": "feminine die", "n": "neuter das"}  # as the model sees it: "n (das)"
def entry_text(e):
    g = " ".join(GENDER_WORDS.get(x, "") for x in (e["gender"] or "").split("/"))
    return " ".join(e["senses"] + [g, e["grammar"] or ""]).lower()
runs_r = []
for qid in ret.index:
    ents = snap["questions"][qid]["entries"]
    docs = [f"{e['word']}#{i}" for i, e in enumerate(ents)]
    rel = {d for d, e in zip(docs, ents) if any(k.lower() in entry_text(e) for k in MUST[qid])}
    runs_r.append((docs, rel))
print("questions with no relevant entry:", [q for q, (_, r) in zip(ret.index, runs_r) if not r])
hit1 = np.mean([M.hit_rate_at_k(d, r, 1) for d, r in runs_r])
print(f"hit rate@1 = {hit1:.3f}   MRR = {M.mrr(runs_r):.3f}   over {len(runs_r)} questions")
""")
nb.md("""
The questions with no relevant *entry* are the preposition-case questions: Wiktionary's entry for
*ohne* or *bei* gives the meaning, not the case. Their "fact visible" came from the **grammar
note** retrieved alongside. Two retrievers, two metrics: for case questions it is the note retriever
whose quality matters, and that one has no gold labels yet (see *Your turn*).

High numbers otherwise, and the book's warning applies at once: **synthetic queries are too easy** (EVA 7).
Every benchmark question puts the word in quotation marks, and the word picker reads quoted words
first. A learner writes *Was ist der Plural von Haus?* or makes a mistake in a full sentence. Remove
the quotes and run the same picker on the fixture pack the phone's tests use (a real excerpt of the
pack, `mobile/__tests__/fixtures/pack_golden.sqlite`):
""")
nb.code("""
from ibeto.packs.lookup import open_pack, pick_words
fixture = REPO / "mobile" / "__tests__" / "fixtures" / "pack_golden.sqlite"; artefact(fixture)
con = open_pack(str(fixture))
cmp = []
for t in bench.HELDOUT_DE + bench.HELDOUT_DE2:
    tgt = target(t[1])
    if tgt is None:          # v2_de asks about word order, not a word
        continue
    plain = t[1].replace('"', "")
    cmp.append({"qid": t[0], "target": tgt, "quoted: picked": tgt in pick_words(con, t[1]),
                "no quotes: picked": tgt in pick_words(con, plain), "no quotes: words picked": pick_words(con, plain)})
cmp = pd.DataFrame(cmp)
print(f"target picked — with quotes: {cmp['quoted: picked'].mean():.3f}   without quotes: {cmp['no quotes: picked'].mean():.3f}")
display(cmp[~cmp["no quotes: picked"]].head(10))
""")
nb.md("""
Without quotation marks the picker only finds words with non-ASCII letters (*Löffel*, *Häuser*).
That is a **retrieval failure the benchmark could never show**, because every benchmark question
quotes its word. The book's rule: add 20–30 real user queries before believing any retrieval metric
built on synthetic ones (EVA 7). Our first real query, typed on the emulator, was quoted (it was
copied from the benchmark); a learner's will not be.
""")

closing(
    nb,
    {"retrieval / generation": "finding the passages / writing the answer from them; evaluate separately",
     "faithfulness": "every claim in the answer follows from the retrieved text",
     "hit rate@k": "is at least one relevant item in the top k?",
     "MRR": "mean of 1 / (rank of the first relevant item)",
     "four-box diagnostic": "retrieval right/wrong × answer right/wrong: four boxes, four different fixes"},
    [("The tutor answers 'Fenster ist maskulin' with 'das Fenster' in its prompt. Which box, which fix?",
      "Fact retrieved, answer wrong: unfaithful generation. The retriever did its job; the fix is in the "
      "model (behaviour fine-tuning), not in retrieval."),
     ("Why is hit rate@1 on the benchmark not a good estimate for real learners?",
      "The benchmark quotes every word, and the picker reads quoted words first; real learners do not "
      "quote, and without quotes the target is often not picked at all.")],
    ["Most wrong answers with the pack are generation failures: the fact was in the prompt.",
     "Word picking is the weak stage for unquoted, real learner messages."],
    ["Grammar-note relevance: no gold labels for which note *should* have been retrieved (your turn).",
     "Retrieval quality for real learner traffic: no real queries yet."],
    """
    1. Label note relevance: for each question in `grounding_snapshot.json`, mark the retrieved note
       *relevant* or *not*. Compute precision@1 of the note retriever.
    2. Write 20 learner-style questions without quotes ("Ist es der oder das Fenster?") and measure
       the picker's hit rate on them. Then improve `pick_words` (e.g. a capitalised word after
       der/die/das) and measure again: one change, one number.
    """)
nb.save()
