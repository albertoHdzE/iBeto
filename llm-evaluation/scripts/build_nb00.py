"""Build notebooks/00-what-an-eval-is.ipynb (edit here, not the notebook)."""

from _nb import SETUP, Notebook, closing, header

nb = Notebook("00-what-an-eval-is.ipynb")
header(nb, "00", "What an eval is, on a phone tutor",
       "Our tutor gave a learner a wrong answer. How do we find such failures before the "
       "learner does, and how do we say how often they happen?",
       "Lessons 1–2 (EVA 1–2)", "20 min", "build_nb00.py")
nb.code(SETUP)

nb.md("""
## 1. The story

**[OBSERVED]** 27 November 2026, on an iPhone 16 Pro Max, the first chat with the offline tutor
(Granite 4.0 H Micro, 1.9 GB, running fully on the phone). Three questions, three answers:

| learner asked | tutor answered | right? |
|---|---|---|
| what does German *Gift* mean? | "poison" | yes |
| does Spanish *actual* mean "actual"? | "*actual* does not mean actual … it also means actual or current" | no: it contradicts itself |
| correct my Spanish: *Yo soy 25 años y tengo muchos amigo* | fixed *amigos*, kept **"Yo soy 25 años"** | no: the main error (*tengo 25 años*) stayed |

A day later, on the Android emulator, with the verified German pack switched on:
*"What is the grammatical gender of the German noun Brot?"* → **"Das deutsche Wort *Brot* ist
maskulin."** Wrong (it is *das Brot*, neuter), and in German although the question was in English.

The book opens with the same kind of story, an airline chatbot that invented a refund policy
(EVA 1). **That is what an eval is for: finding the failure before the user does.** Everything in
this series is about turning those anecdotes into numbers we can trust.
""")

nb.md("""
## 2. Why a unit test is not enough

A normal function has one right output: `add(2, 2)` must return `4`. An LLM application is
different in three ways (EVA 1):

1. **open-ended**: many correct answers exist ("neuter", "das Brot", "it is neuter, *das*");
2. **non-deterministic**: the same question can get different answers;
3. **judged**: whether an explanation is *good for a learner* is a judgement.

Point 2 is easy to see in our own data. Every benchmark question was asked **3 times**. At
temperature 0.7 (the original app setting), how many *different* answers came back per question?
""")
nb.code("""
path = DATA / "granite_temperature_2026-11-28.json"; artefact(path)
temp = {t: pd.DataFrame(rows(path, t)) for t in ("0.7", "0.3", "0.0")}
distinct = pd.DataFrame({f"t = {t}": d.groupby("qid")["answer"].nunique().value_counts().sort_index()
                         for t, d in temp.items()}).fillna(0).astype(int)
distinct.index.name = "distinct answers out of 3"
display(distinct)
""")
nb.code("""
same3 = {t: int((d.groupby("qid")["answer"].nunique() == 1).sum()) for t, d in temp.items()}
display(Markdown(f"**[RECOMPUTED]** At t = 0.7 only {same3['0.7']} of 21 questions got the same "
                 f"answer three times; at t = 0.0, {same3['0.0']} of 21. A single run is a sample, "
                 "not the system."))
""")

nb.md("""
## 3. A trace: the object we evaluate

A **trace** is the full record of one interaction: every input the model saw and what it produced
(EVA 2). In iBeto one trace is: the tutor prompt, the verified facts the language pack retrieved,
the learner's question, and the answer. Many failures hide in the middle, so we keep the middle.
""")
nb.code("""
snap_path = EVAL_DATA / "grounding_snapshot.json"; artefact(snap_path)
snap = load(snap_path)
q = snap["questions"]["brot_gender_de"]
print("QUESTION :", q["prompt"])
print("PICKED   :", q["picked"], "→ looked up in the pack")
print("RETRIEVED:\\n" + "\\n".join("   " + line for line in q["grounding"].splitlines()[2:6]))
""")
nb.code("""
g_path = DATA / "de_pack_grounding_2026-11-28.json"; artefact(g_path)
def answers(key, qid):
    return [(r["answer"], "PASS" if r["judge"] else "FAIL") for r in rows(g_path, key) if r["qid"] == qid]
for key in ("heldout_de_nopack", "heldout_de_pack"):
    print(f"\\n{key}:")
    for a, v in answers(key, "brot_gender_de"):
        print(f"   [{v}] {a}")
""")
nb.md("""
Same question, same model, same temperature. Without the pack: "masculine", three times. With the
pack: "neuter", three times. One trace would have told us almost nothing; three per condition
already shows a pattern; the later notebooks ask how sure we can be.
""")

nb.md("""
## 4. Three gulfs: where an LLM app breaks

The book's map (EVA 1) has three gaps between **you**, **the data** and **the pipeline**:

| gulf | between | the question | iBeto example (from this project) |
|---|---|---|---|
| **Comprehension** | you ↔ data | do I know what my inputs and outputs really look like? | the first keyword scorer passed "*Gift* = gift or poison"; only *reading* the answers revealed it |
| **Specification** | you ↔ model | did I say what I want? | the tutor prompt says "reply in the language the person speaks … except when they ask you to teach a word in another language" — ambiguous for "what gender is *Brot*?" |
| **Generalisation** | data ↔ model | I said it clearly; does it work on every input? | the pack says *das Fenster*; the model still answers "*Fenster* ist maskulin" |

**Stop and predict.** The tutor prompt was made unambiguous ("an English question about a German
word gets an English answer"), and the facts were placed right next to the question. If the gender
errors were a *specification* failure, the score should rise. Notebook 08 shows what happened.
<details><summary>Answer</summary>

It did not rise (30, 29 and 30 of 36 against 30 of 36). So the remaining gender errors are
**generalisation** failures: the instruction is clear, the facts are there, and the model still
fails on some inputs. The book's ladder (Lesson 12) then points past prompting.
</details>
""")

nb.code("""
from matplotlib.patches import FancyBboxPatch
fig, ax = plt.subplots(figsize=(8, 3.3)); ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 4.2)
def box(x, y, w, h, text, col):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=col, ec="none", alpha=0.18))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=9)
def arrow(x0, y0, x1, y1):
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="->", color="#455a64"))
box(0.1, 2.6, 1.8, 1.0, "learner's\\nquestion", NEUTRAL_C)
box(2.5, 2.6, 2.0, 1.0, "language pack\\n(verified facts)", PASS_C)
box(5.1, 2.6, 2.1, 1.0, "Granite on the\\nphone + tutor prompt", ACCENT_C)
box(7.8, 2.6, 2.0, 1.0, "answer", NEUTRAL_C)
for a, b in [(1.9, 2.5), (4.5, 5.1), (7.2, 7.8)]:
    arrow(a, 3.1, b, 3.1)
ax.text(0.1, 2.15, "one trace = everything inside this row", fontsize=8, color="#455a64")
for x, name, col, txt in [(0.1, "Comprehension", "#6a1b9a", "you ↔ data: do I know\\nwhat answers look like?"),
                          (3.4, "Specification", FAIL_C, "you ↔ model: did I\\nsay what I want?"),
                          (6.7, "Generalisation", NEUTRAL_C, "data ↔ model: does it\\nwork on every input?")]:
    box(x, 0.2, 3.1, 1.5, f"gulf of {name}\\n{txt}", col)
ax.set_title("Figure 1 — what we evaluate (top) and the three places it breaks (bottom)", fontsize=9, loc="left")
plt.tight_layout(); plt.show()
""")

nb.md("""
## 5. Two choices behind every eval

| choice | option 1 | option 2 | what our benchmark uses |
|---|---|---|---|
| what do we ask? | **absolute**: is this answer good enough? | **comparative**: which of two versions is better? | absolute per answer; comparative when we compare *with pack* vs *without* (notebook 06) |
| compared with what? | **reference-based**: a written gold answer | **reference-free**: criteria only | reference-based: every question has a written reference (`REF`), because a word's gender has one right answer |

The book recommends reference-based checks only when there is truly one right answer (EVA 2).
Grammar facts qualify; "was this explanation helpful for a beginner?" would not.
""")
nb.code("""
bench = load_bench()
sets = {"original traps (21)": bench.TRAPS, "held-out 1 (13)": bench.HELDOUT_DE,
        "held-out 2 (12)": bench.HELDOUT_DE2, "held-out 3 (12)": bench.HELDOUT_DE3}
display(pd.DataFrame([{"set": s, "question id": t[0], "question": t[1], "reference (REF)": bench.REF[t[0]]}
                      for s, ts in sets.items() for t in ts[:2]]))
""")

nb.md("""
## 6. The lifecycle, and the map of this series

The book's method is a loop: **Analyse** (read traces, name failures) → **Measure** (count them,
automate the counting) → **Improve** (cheapest fix first) → again. Each notebook is one station,
on iBeto's real data:

| notebook | station | book | on iBeto |
|---|---|---|---|
| 00 | what an eval is | EVA 1–2 | this notebook |
| 01 | Analyse: error analysis | EVA 3 | 120 answers read and coded; the failure taxonomy |
| 02 | Agree: are labels reliable? | EVA 4 | Cohen's kappa between two judges, and between you and Claude |
| 03 | Measure: the LLM judge | EVA 5 | the judge's TPR/TNR, the corrected pass rate, the bootstrap, ship or not |
| 04 | Many tries | EVA 5 + papers | pass@k and pass^k: a tutor must be right *every* time |
| 05 | Retrieval | EVA 7 | the language pack is a retriever: was the fact found, and was it used? |
| 06 | Comparing fairly | EVA 9 + Miller 2024 | pack vs no pack: paired differences, clustered errors, power |
| 07 | Every step, every change | EVA 6, 8–11 | the four-stage trace, the failure heatmap, the CI gate |
| 08 | Improve | EVA 12 | temperature → retrieval → prompt → fine-tuning |
""")

closing(
    nb,
    {"trace": "the full record of one interaction: prompt, retrieved facts, question, answer",
     "eval": "a measuring instrument for an LLM application: how it fails and how often",
     "gulf": "a gap between you, the data and the pipeline (comprehension, specification, generalisation)",
     "reference-based": "graded against a written gold answer (our REF per question)",
     "absolute / comparative": "is this good enough? / which of two versions is better?"},
    [("Why did we ask every question three times?",
      "Because the model is non-deterministic: at t = 0.7 most questions got more than one distinct "
      "answer, so one run is a sample of the system, not the system."),
     ("The prompt said 'answer in English' and the model still answered in German for some "
      "questions only. Which gulf?",
      "Generalisation: the instruction was explicit (the reworded prompt changed nothing), yet the "
      "model fails on some inputs. Measure how often, then use stronger tools.")],
    ["Our failures are real and repeatable (the same question fails the same way).",
     "Grammar facts are a fair place for reference-based grading."],
    ["Any rate yet: three anecdotes are not a measurement (that starts in notebook 01).",
     "That the judge is right: it is an instrument too (notebooks 02–03)."],
    """
    Open the app (or reread the table in section 1). For each of the three iPhone answers, name the
    gulf, and write one sentence on what you would *change* first. Then compare with Lesson 1's
    rule: "Did I say it? If no → specification; if yes → generalisation, measure first."
    """)
nb.save()
