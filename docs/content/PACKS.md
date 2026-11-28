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

## Next

- Grammar notes from Grimm Grammar (CC BY), linked per unit as DiB does.
- Word picking for learner sentences written in German (currently: quoted + non-ASCII words).
- Lesson flow in the app: unit → chat with its vocabulary → exercises with answer keys.
- Credits screen in the app from the `source` table.
