# French completion / Japanese preparation — progress log

Assignment: `docs/research/french_completion_japanese_preparation.md`. Branch `beta/fr-full-ja-prep`.
This file is the resume point for a later session. Newest entry last.

## 2026-12-15 — M1/M2 checkpoint 1 (importer works, content keying in progress)

Sources fetched into `~/ibeto-data/raw/fi/` and pinned (288 files, SHA-256) in `ibeto/packs/data/fi_inputs.json`:
`python -m ibeto.packs.francais_interactif fetch|verify|pin --raw ~/ibeto-data/raw/fi`.

| input | what | rights |
|---|---|---|
| `FrancaisInteractif-textbook.pdf` (345 p., 4th ed. 2019) | exercises, culture notes (curated quotes are checked against the page text) | CC BY 4.0 (title page) |
| `toc/NN` | chapter outline: vocabulary sections, phonetics, grammar points (Tex slugs), listening, videos | CC BY 3.0 (footer) |
| `voc/NN` | 1,490 vocabulary rows in 105 sections | CC BY 3.0 |
| `pho/NN` + `aud/pho/*.mp3` (80) | phonetics lessons and recordings | CC BY 3.0 |
| `listening/NN` + `aud/listening/*.mp3` (60) | recordings for the textbook's listening exercises (ch. 01-13; ch. 00 has none: 404) | CC BY 3.0 |
| `tv/NN` "Testez-vous!" (fi-quiz.coerll.utexas.edu, H5P) | 78 grammar self-tests with the **publisher's keys** (713 items) | CC BY 4.0 per H5P metadata (76), 2 unlabelled → site footer CC BY 3.0 |
| `tex/<slug>` (79) | Tex's French Grammar explanations for each grammar point the TOCs assign | CC BY 3.0 (footer) |

Publisher exceptions found so far: the Tex "Check answers" endpoint returns HTTP 500 (Texercises have no
retrievable key); Pressbooks (new Tex/FI) blocks automated fetches (CloudFront 403), so the laits.utexas.edu
mirror is used; vocabulary anchors 066 (ch08) and 090 (ch11) each carry two lists; ch04 has no Exercice 11;
13.4 *si clauses* (tac3) has no Testez-vous set; some H5P keys write in-sentence choices with "/"
("plus/aussi/moins …") — expanded into full sentences; answers with "etc." are graded as open (self) items.

Build: `uv run python -m ibeto.packs.build fr --fi ~/ibeto-data/raw/fi --audio <dir> --out <pack> --built YYYY-MM-DD`
→ 14 units (`fi-c00`..`fi-c13`), 1,490 words, 201 activities, 2,348 items, 93 notes, 76 phonetics clips
(11 MB AAC 32 kbit/s). Pack format 2 adds tables `audio`, `activity`, `activity_item`, `step`, `unit_alias`
(schema.sql); `unit_alias` maps the pilot's fi-01/02/03 to chapter 1 topics.

Open (next steps, in order):
1. Key the 60 listening recordings: transcripts (Whisper large-v3, machine, for key writing only) are in
   `~/ibeto-data/raw/fi/transcripts/`; write `ibeto/packs/data/fi_course/chNN.json` `listening` entries
   (page, quote, instructions, grading, items) and `activities` (culture, communication) per chapter.
2. tac3 (si clauses): keyed items for 13.4.
3. Coverage ledger `docs/content/fi_coverage.csv` (inventory script, independent of the pack) + pytest.
4. Bundled recipe (`mobile/assets/packs.json`, `ibeto/packs/bundled.py`) for pack + audio; ship audio in
   `mobile/assets/audio/fr/` (iOS folder reference, Android assets).
5. App: lesson path (steps), activity runner with accepted forms, audio module (native, iOS AVAudioPlayer /
   Android MediaPlayer), progress, pilot ID migration; then the course registry for Japanese.
6. Japanese: MHCC PDFs could not be downloaded here (mhcc.edu 403 to scripts); the user must save
   `jpn101-textbook.pdf` and `jpn101-worksheets.pdf` into `~/ibeto-data/raw/jpn101/`.

## 2026-12-15 — checkpoint 2 (listening keys ch. 01-07)

`ibeto/packs/data/fi_course/ch01..ch07.json` key 28 of the 60 recordings (from Whisper large-v3 transcripts,
checked by Claude against the textbook exercise and French phonology, e.g. croit/croient = "impossible à
distinguer"). Items whose recording is unclear are left out and named in the instructions. Build now:
229 activities, 2,529 items, 104 recordings. Not keyable from the transcripts: 01_ex25 (numbers lost),
02_ex06 and 06_ex21 (transcript incomplete): re-transcribe or key by ear.
Next: keys for ch. 08-13 (`uv run python $CLAUDE_JOB_DIR/tmp/digest.py N` printed exercise + transcript;
recreate it from this log if the job dir is gone), then items 2-6 of the list above.

## 2026-12-15 — checkpoint 3 (all 60 recordings keyed; publisher coverage ledger)

- Listening keys for ch. 08-13 and the four earlier gaps (01_ex25, 02_ex06, 06_ex21, 08_ex28): Whisper skipped
  30-s windows on some files; re-transcribing silence-delimited chunks (mlx whisper-large-v3) recovered them.
  Items where two transcripts disagree or the forms are homophones are left out and named in the instructions
  (11_ex08 sentences 3-4, 13_ex16 sentence 5). 11_ex11 (mock bac) answers are iBeto's; the recording only asks.
- 13.4 si clauses: no publisher self-test, so `fi-13-tex-tac3` uses Tex's own example sentences (checked
  against the Tex page). Vocabulary: number lists ("21 vingt et un") and the irregular-participle table are
  parsed; pattern rows ("Je m'appelle ...") become self-assessed items; ch03 list 029 is empty on the site, so
  its rows come from the textbook page (quote-checked). Lists still empty: ch00 alphabet (003), ch07 expressions (057).
- Build: 14 units, 1,571 words, 266 activities, 2,921 items, 94 notes, 136 recordings, no importer problems.
- Ledger: `scripts/fi_inventory.py` → `docs/content/fi_coverage.csv` (1,161 rows from outlines, vocabulary
  pages, self-tests, listening pages and every textbook exercise/culture note; not from the pack).
  `tests/test_fi_coverage.py` checks the pack against it (`FR_PACK=<build>` until the shipped pack is replaced).
  Status: 326 implemented, 267 covered (duplicate practice), 395 excluded (294 videos, songs, web tasks,
  worksheets, images), 173 missing: 119 pair/class communication tasks, 39 culture notes, 9 readings, 2 lists,
  4 teacher-read listenings. These are the remaining French content work.
