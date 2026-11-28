# Language packs

A pack is one SQLite file per language (format: `ibeto/packs/schema.sql`):
dictionary + course, every row tagged with its source (`docs/content/SOURCES.md`).
The model converses; the pack holds the facts.

## Build (German pilot)

Raw downloads live outside the repo (`~/ibeto-data/raw/`):

- `kaikki/German.jsonl` — https://kaikki.org/dictionary/German/kaikki.org-dictionary-German.jsonl (1.1 GB)
- `dib/html/voc{1..10}.html` — https://coerll.utexas.edu/dib/voc.php?k=N

```bash
uv run python -m ibeto.packs.build de --kaikki ~/ibeto-data/raw/kaikki/German.jsonl \
  --dib ~/ibeto-data/raw/dib/html --out ~/ibeto-data/packs/de.pack.sqlite
```

Output (2026-11-28): 371,775 dictionary entries; 10 units, 1,843 course
vocabulary rows, 1,258 linked to a dictionary entry; 152 MB (36 MB gzipped).
Writes `de.pack.review.txt`: every course row where the course and Wiktionary
disagree, or the word is missing — the list a native reviewer works through.

## Cross-check findings (course vs dictionary)

- Gender disagreements after fixing linker false alarms: **1** —
  *die Paprika* (course) vs *Paprika m* (Wiktionary); both are in use, needs a reviewer.
- 62 course words not in Wiktionary: mostly compounds (*Studentenausweis*,
  *Vorlesungsverzeichnis*), plus typos / extraction defects in the course data:
  *Verbindugskabel*, *PINCode*, *etwaskaufen*, *derschalter*, *statt?finden*.

- Grimm Grammar *spelling reform* page shows *Leid tun*; the 2006 revision restored
  *leidtun* — the page predates the current rules (reviewer item).

## Does grounding fix the model? (granite-4-h-micro, t=0.3, n=3, judge llama-3.3-70b 16/16)

`scripts/bench_correctness.py --pack` appends `ibeto.packs.lookup.grounding()`
(facts for the quoted / non-ASCII words of the question) to the system prompt.

| trap | no pack | with pack |
|---|---|---|
| maedchen_de | 0/3 ("masculine") | **3/3** ("neuter") |
| gift_de | 3/3 | 3/3 |
| bekommen_de | 3/3 | 3/3 |
| lowercase_de | 1/3 | 0/3 |

- *lowercase_de* is a grammar rule, not a word fact: predicted not to change; needs grammar notes.
- First grounded run scored *Gift* 2/3: shown the **obsolete** feminine entry (*Gift f* = "gift"),
  even labelled, Granite hedged "*Gift* can mean poison … depending on grammatical gender".
  Fix: grounding drops obsolete/rare senses when a current one exists (`lookup.current`).
- n=3 on 4 traps — a direction, not a measurement.

## v1 grounding: grammar notes, key facts, false friends (2026-11-28)

Added: Grimm Grammar sections (FTS5, one best section; course-linked notes rank first),
a "key facts" line parsed from the headword (plural, genitive, Perfekt auxiliary…),
max 4 senses, and the Grimm Grammar table of 75 false friends.
All runs: granite-4-h-micro, t=0.3, n=3, judge llama-3.3-70b (16/16 controls every run).
Data: `docs/research/data/de_pack_grounding_2026-11-28.json`.

| set | no pack | with pack | status of the set |
|---|---|---|---|
| tuned 4 (maedchen, gift, bekommen, lowercase) | 7/12 | 11/12 | used for tuning — optimistic |
| heldout_de (13) | 25/39 | v0: 31/39 → v1: 30/39 | its failures informed v1 — no longer clean |
| **heldout_de2 (12)** | **13/36** | **26/36** | **registered before v1, run once — the clean number** |

What the pack fixes reliably: gender (Brot, Auto, Zeitung, Mädchen), meanings and
false friends (Handy, Chef, brav), preposition case (mit), Perfekt auxiliary when
unambiguous (gehen).

What it does not fix (verbatim, with pack):
- **False premises against shown facts**: "*Frau* is a feminine noun … but it's classified
  as neuter" — the fact is in context; the model defers to the question.
- **Ambiguous data**: *fahren* — Wiktionary gives "auxiliary haben or sein"; the model
  picks *haben*. Needs usage conditions in the data (sein = travel, haben = with object).
- **Rare senses win**: *Rock* → "men's garment … in Switzerland"; *bald* v1 added
  "rapid alternation of states" (both are real, minor Wiktionary senses).
- *v2_de*: right note retrieved, answer vague and in German ("Nein, nicht unbedingt").

Both held-out sets are now spent; the next change needs a fresh set to be measured.

## With the app's real tutor prompt (`--system app`, 2026-11-28)

The phone sends `ibeto/prompts/assistant.md`, not the short bench prompt. On the
Android emulator the first grounded question came back wrong and in German
("Das deutsche Wort *Brot* ist maskulin") although the facts said *n (das)*.
Same setup on the Mac (granite, t=0.3, n=3, judge 16/16):

| set | no pack | pack (facts end of system prompt — the app) | facts in user turn | clarified language rule | both |
|---|---|---|---|---|---|
| heldout_de2 (spent) | 15/36 | 23/36 | – | – | – |
| **heldout_de3** (registered before these runs) | **25/36** | **30/36** | 30/36 | 29/36 | 30/36 |

Placement and prompt wording make no difference, so the app keeps its setup and the
prompt owner is unchanged. Failures that survive every variant are behaviour, not
missing facts:

- gender errors with the fact in context: "*Fenster* ist maskulin", "*Auto* ist maskulin"
  (facts say *das*). These examples were German replies, but across all 414 stored answers German
  replies on gender questions pass no less often than English ones (0.571 vs 0.523;
  `llm-evaluation/notebooks/07`), so the language switch is **not** shown to cause them
  (corrected 2026-11-28; the first reading came from a handful of traces);
- false premises win over shown facts: "*Haus* is feminine because…", "*Frau* … neuter".

That is what behaviour fine-tuning (layer 3) is for: train on the pack's own facts to
(1) state the fact as given (and reply in the question's language), and (2) contradict a premise that
conflicts with it. Measured against these held-out sets plus a fresh one.

## Next

- Behaviour fine-tune (LoRA) on pack-generated, judge-verified examples: follow given facts in any reply language; reject conflicting premises.
- Usage conditions for ambiguous facts (fahren: sein/haben); sense ranking for small models.
- Lesson flow in the app: unit → chat with its vocabulary → exercises with answer keys.
- Credits screen in the app from the `source` table.
