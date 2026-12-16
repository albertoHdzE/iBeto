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

> **Erratum (2026-12-15, checkpoint 8):** the ledger written here missed textbook chapter 4 *Exercice 11. Le monde
> de Tex* (p. 95; the PDF text reads "Exercice11." and the inventory pattern required a space), so its "every
> textbook exercise" claim was wrong by one row (1161 rows, not 1162). Found by an independent reviewer, confirmed
> by Codex; corrected in checkpoint 8, where ch04 rows after c04-025 move up by one id.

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

## 2026-12-15 — handoff plan for M3 (app) and M4 (Japanese), written before starting them

App state read (unchanged so far): `mobile/App.tsx` (Tutor: Course modal lists units/notes/words, lesson bar
Quiz/Leave, chat), `src/tutor.ts` (`turn` → `frenchTurn`: vocabulary quiz from `unit_vocab` via `quizItems`,
`quizCheckFrench`), `src/pack.ts` (`Target = 'de'|'fr'`, `packMatches`, `packCoverage`, `units/unitVocab/
unitNotes/noteSections`), `src/packStore.ts` (`TARGET_PACKS`, bundled install `.part`→`.old`, `recoverPacks`),
`src/settings.ts` (`{language, unit, target}`), `src/courseStrings.ts` (per-language wording), recipe
`assets/packs.json` (still the pilot: sha 62a5e1c4…). Shipped pack must be rebuilt by `ibeto/packs/bundled.py`
(still calls the old `build_french(page, out, built)`: update it to `build_french(raw, out, audio_dir, built)`
and record pack + audio hashes in the recipe).

M3 plan:
1. Bundle: pack (~1 MB) + `mobile/assets/audio/fr/*.m4a` (136 files, ~11 MB; iOS folder reference in the pbxproj
   like `fr.pack.sqlite` A1BE70F2…, Android `assets.srcDirs` already includes `../../assets`). Recipe lists each
   audio file's sha (from pack table `audio`). Install copies audio next to the pack (same `.part` rule) or plays
   from the bundle directly (simpler: play from bundle path / Android asset).
2. Native audio module (no library present): iOS `AVAudioPlayer` (Swift/ObjC, play/stop, file path), Android
   `MediaPlayer` with `AssetFileDescriptor` from assets. JS wrapper `src/audio.ts`.
3. Lesson path from table `step` (ord, kind, note_id|activity_id): `src/course.ts` with `lessonSteps(db, unit)`,
   `activityItems(db, id)`; runner state {unit, step, item, right, done}; grading `exact` → `quizCheckFrench`
   over item answers (accent verdict kept), `choice` → buttons, `self` → show reference/cues + "I said it /
   compare" self-mark. Reading steps open the note. Progress persisted in settings (`progress: {unitId:
   {step, done[]}}`), completion = all required steps done. Works without the model (code only).
4. Pilot migration: settings.unit `fi-01|fi-02|fi-03` → `unit_alias` lookup → `fi-c01` (+ topic to open the
   right vocabulary step). German settings/pack untouched; test with an old settings.json fixture.
5. Fix wording: "lessons" vs "chapters" in TargetPicker, header "vocabulary only", hint text; `lessonStarted`
   double punctuation ("!.").
6. Jest: course.ts (steps, grading incl. diacritics, multiple answers, self items), migration, packStore with
   audio; then tsc, eslint.

M4 plan (Japanese): sources verified and pinned (`jpn101_inputs.json`, SOURCES.md row). Starter = kana
worksheets #1 (あ～お), #2 (か～こ), #4 (た～と: っ, long vowel), #8 (や～よ: ゃゅょ), #10 (わ～ん & other: long
vowels, particles は/を, sentences) — each worksheet pairs Q1 hiragana words with Q2 "romaji (gloss)", which is
the source-backed key; notes from worksheets pp. 5-9 (charts, small letters, long vowels, particles, spaces,
「。」, 私は田中です。 = kanji with reading). Romaji per textbook 2-17: long vowels "oo" or "ō" both accepted.
Grading `jaNorm`: NFKC (width variants, combining dakuten U+3099 composed), spaces removed, final 。/．/. optional;
small kana, long vowels, voicing stay distinct; katakana for a hiragana item → verdict "script". Registry:
replace `Target` union + `TARGET_PACKS`/`TARGETS` + `packMatches` + `activeTarget` + `normalizeSettings` +
`courseStrings` target names with a manifest (`assets/packs.json` entries carry lang, name, endonym, features
{chat, grounding, quiz}, script); Japanese chat off (`features.chat=false`). Recipe doc `docs/content/ADD_A_COURSE.md`.

## 2026-12-15 — checkpoint 4 (M3 app, M4 registry + Japanese starter; build 4 on the iPhone)

- `90d90ca` bundled French pack (14 ch., 266 activities, 2,921 items) + 136 recordings (`mobile/assets/audio/fr`,
  30 MB AAC); recipe pins inputs, pack sha and an audio digest; `python -m ibeto.packs.bundled` reproduces both
  packs byte-identically. Native players: `ios/IBeto/IBetoAudio.m`, `android/.../AudioModule.kt`; JS `src/audio.ts`.
- `8c03368` lesson path: `src/course.ts` (steps, items, `checkItem`, progress, `resolveAlias`), `src/LessonView.tsx`
  (Path screen: readings, exact/choice/self items, recordings, score), progress in settings (atomic .part save),
  pilot fi-01/02/03 → fi-c01 at its topic; French wording no longer "pilot".
- `b12f37c` registry `mobile/assets/packs.json` (de/fr/ja: lang, names, script, chat grounded|practice|none,
  preview) → `src/courses.ts`; `Target` is any registry id; iOS ships `assets/packs` as a folder (no per-pack
  Xcode entry). Japanese: `ibeto/packs/jpn101.py` + `data/jpn101_course.json` (worksheets #1 #2 #4 #8 #10, 41 words,
  sentences incl. 私は田中です。; every quote checked on its PDF page, every pair against the romaji chart),
  `quizCheckJapanese` (NFKC, spaces, final 。; verdicts script/small/voicing), chat 'none'. Shared row writers in
  `ibeto/packs/lesson_path.py`. Build number 4 (iOS + Android).
- Checks: pytest 141 passed / 2 skipped; Jest 3,882; tsc, eslint clean. Release build 4 installed on Espinosa phone
  over build 3 (devicectl: app.ibeto.tutor 1.0 (4)); user testing pending.
- Remaining: `docs/content/ADD_A_COURSE.md` recipe; simulator/Pixel runs and screenshots; on-device checks of the
  pilot upgrade and offline audio; 173 missing French ledger rows (communication, culture, readings); native-speaker
  review (all keys reviewed by Claude only); final report.

## 2026-12-15 — checkpoint 5 (M4 recipe, M5 device evidence): report

Branch `beta/fr-full-ja-prep`; app 1.0 (build 4) on iOS and Android. Evidence (screenshots, logs, plan, reports)
in `~/ibeto-data/fr-ja-1/` (outside the repo).

**Packs** (`mobile/assets/packs.json`; `python -m ibeto.packs.bundled` reproduces both byte-identically):
- French `fr.pack.sqlite` sha256 `50eb6a0960bab2695f68cb4bd4e0bb86d12178ef139ffae84f943fe170e3cbab` (1,220,608 B;
  14 chapters, 1,571 words, 266 activities, 2,921 items); 136 recordings, digest
  `392a86d804100ed7bbeb7d576e935e6a6d0bd8b8b76303bf1dad93523dace0c0` (30,121,663 B; ffmpeg 8.1.1).
- Japanese `ja.pack.sqlite` sha256 `08dae26a9f7f6a2eeb6c97cfcb8acf3c2ad2611f912ee2b6e89a923d53ba00df` (163,840 B;
  1 chapter, labelled preview; 41 words, 7 activities, 99 items).
- German: unchanged, downloaded (released v2, sha256 `2eb6c07b…`).

**Recipe:** `docs/content/ADD_A_COURSE.md` (executable steps + the remaining work for a full Japanese course);
`tests/test_course_registry.py` checks every registry entry's wiring (a planted defect — `ja.preview=false` —
fails it).

**Checks** (code at `d764992`): pytest 147 passed / 2 skipped; Jest 3,882 passed (11 suites; every French chapter
and the Japanese chapter traversed and completed by code, every key accepted by its checker); tsc and eslint clean.
Release builds: iOS (simulator and device), Android APK (`assembleRelease`).

**On screen**, one plan for both platforms (`scripts/phone/course_plan.py`; its 47 planned verdicts were first
checked against the app's checker):
- iOS simulator (iPhone 17, iOS 27.2, Release, XCUITest): `test3CoursePaths` PASS — French ch. 00 (vocabulary:
  right, accent, wrong; phonetics reading; recording played), ch. 07 (grammar explanation 07.1, Testez-vous 10
  items 8/10, dictogloss recording played), ch. 13 (listening recording played, chapter quiz 7/9 with accent and
  wrong answers); Japanese preview (reading, worksheet #4 16 items 12/16 with script, voicing and small-kana
  verdicts, sentences 2/6 incl. 私は田中です。); German quiz (right + wrong); relaunch keeps course and ticks.
  `test4PilotUpgrade` PASS — build 3's pilot pack + settings on lesson fi-02 (Spanish replies) → chapter 1 opens at
  "Vocabulaire: la salle de classe", Spanish and French kept.
- Pixel 8 emulator (Android 16, Release APK, airplane mode on): the same plan PASS. Japanese typed through
  Gboard's Japanese keyboard (romaji keystrokes composed by the IME, F7 for katakana, Enter to commit). adb types
  ASCII only, so French answers with accents were typed unaccented (accent verdict expected and shown); ch. 07
  Testez-vous stopped after 2 items (an answer with no ASCII form). Real upgrade: build 3 (on the emulator since the
  beta run) had lesson fi-02 opened in its own UI, then build 4 installed over it (`adb install -r`): chapter 1
  opened at the classroom topic, Español and the German pack kept.
- iPhone (Espinosa phone): release build 1.0 (4) installed over build 3 and launched (devicectl). Read back from
  the app container: settings (English, German) and the German pack and model from 2026-12-14 kept; installed
  French and Japanese packs hash to the recipe values. No on-phone tapping was possible from here (iPhone
  Mirroring did not open a window): the offline lesson, audio and Japanese keyboard checks on the phone are the
  user's.

**French: partial.** Ledger `docs/content/fi_coverage.csv` (1,161 rows): 326 implemented, 267 covered, 395
excluded (videos, songs, third-party images, web tasks, worksheets), 173 missing (119 pair/class communication
tasks, 39 culture notes, 9 readings, 2 vocabulary lists, 2 listening, 2 practice). Per chapter, implemented +
covered of in-scope rows: 00 88%, 01 95%, 02 86%, 03 74%, 04 76%, 05 77%, 06 78%, 07 67%, 08 83%, 09 68%, 10 70%,
11 68%, 12 81%, 13 83%.

**Japanese: preview only** (one chapter of hiragana, JPN101 worksheets #1 #2 #4 #8 #10); chat off. Remaining work
for a full curriculum: `docs/content/ADD_A_COURSE.md` § Remaining work.

**Outstanding review:** every French and Japanese key and instruction was checked by Claude only; listening keys
come from machine transcripts (Whisper). A native French speaker and a Japanese teacher need to review them.
Known source typo kept as quoted: Tex 07.1 "un cadeauà Tex" (publisher HTML `cadeau&agrave;`). The
`independent-review` gate (fresh reviewer) has not been run on this branch.

## 2026-12-15 — checkpoint 6: follow-up brief (`french_beta_completion_followup.md`), batch B1 in progress

Baseline `cc94c82` (build 4). Scope: the committed brief. Work items: B1 build-4 defects · B2 stable progress ·
B3 inventory reconciliation · B4 missing rows · B5 coverage tests · B6 release, devices, review, iPhone build 5.

**Reproduced on the shipped build-4 packs** (`mobile/__tests__/answerRegressions.test.ts` +
`fixtures/answer_regressions.json`, learner answers with intended verdicts, run through `course.checkItem`; build-4
verdicts recorded in `docs/research/data/fr_beta5/regressions_build4.json`): 60 of 71 cases failed, e.g.
`les mathématiques` → wrong, `une fonctionnaire` → wrong (practice and ch12 quiz), `elle est mort` → **right**
(wrong French accepted), `私は田中です。` → right for "Write in hiragana"; paired prompts ("on your right/left",
"half-time/full-time position", "retired man/woman") did not exist.

**Done in this batch (not yet in the shipped packs):**
- `francais_interactif.py`: `accepted_forms`/`row_items` replace the old slash rule: parallel forms/glosses become one
  item each; bracketed endings give both forms (`algérien(ne)`); restating brackets are alternatives; short
  complements optional; `+ infinitif` asks for the expression; footnote rows give no item; holiday rows accept the
  name with or without the date; in-word slashes only for a whitelisted word pair (`IN_WORD_PAIRS`); anything the
  rules cannot read raises and needs a curated entry. 19 curated rows in `data/fi_course/chNN.json`
  `vocabulary_items` (ch00.json is new), incl. three publisher exceptions fixed from the textbook and quote-checked:
  ch05 *apprendre* rows have swapped glosses on the site (textbook p. 112), ch06 `lhôtel de ville` (p. 138).
- Japanese: "Write in hiragana" no longer accepts the kanji form (reference shows it); `quizCheckJapanese` gives
  `script` for kanji where kana is asked.
- With a fresh build (`$CLAUDE_JOB_DIR/tmp/b5`, PACKS_DIR=...) 64/72 cases pass; the 8 left are the phonetics tasks.

**Next (B1 rest), in order:**
1. Phonetics: replace `phonetics()` with the event parser prototyped in the job dir (HTMLParser: AUDIO/ROW/TEXT/
   HEAD events; skip `<script>` = the nine `var myPlayer = videojs(...)` prompts in ch07/ch09; a clip = rows after
   its audio, cue = the rule text before it). Pin the publisher answer pages `pho/01|08|11|13_lprof_ans.html`
   (`https://www.laits.utexas.edu/fi/html/pho/NN_lprof_ans.html`, CC BY 3.0 footer) and `aud/pho/075.mp3`
   (publisher exception: pho/12 links 074 twice; 075 = "Un client honnête.", checked with Whisper large-v3).
   Curated tasks: `fi-01-pho-accents` (exact, key 01_lprof_ans), `fi-08-pho-lprof` (choice [e]/[ɛ] etc., 18 words in 3
   recordings 046-048, key from 08_lprof_ans, word in the first or second column: 1 café [e], 2 chaise [ɛ], 3 buffet [e],
   4 cuisinière [ɛ], 5 pièce [ɛ], 6 rez-de-chaussée [e], 7 banlieue [ø], 8 ordinateur [œ], 9 traiteur [œ], 10 deux [ø],
   11 immeuble [œ], 12 fleuve [œ], 13 hôtel [o], 14 bureau [o], 15 école [ɔ], 16 métro [o], 17 téléphone [ɔ], 18 propre [ɔ]), `fi-10-pho-lprof` (choose the word with the nasal
   vowel, 10 pairs on pho/10 itself), `fi-11-pho-lprof` (self, reference = deleted e in brackets from 11_lprof_ans),
   `fi-13-pho-groupes` (self, reference with slashes from 13_lprof_ans). Ledger rows for these tasks.
2. Quiz items answerable alone: prefix each quiz item with its set's instruction; fill sibling blanks ("…") with
   their keys in the quiz (ch13 item 7 needs "SI + IMPARFAIT → CONDITIONNEL").
3. Instruction corrections recorded as adaptations: cid-18 "definite" → "indefinite" (un/une/des), cid-15 "0R".
4. Credits: split source `fi` into textbook / site / Testez-vous rows; the two CC BY 3.0 sets (cid-2328, cid-70)
   get their own source row; `changes` text generated from what the pack actually adapts (no "pair and class
   tasks rewritten" while none are).
5. Rebuild shipped packs (`python -m ibeto.packs.bundled`), update recipe hashes, full checks, commit B1.
Then B2 (progress keyed by step id, not ord: `normalizeProgress` drops non-numeric keys today; add a
`step_legacy` map from build-4 ords) before any new step is inserted (B4).

## 2026-12-15 — checkpoint 7: B1 done, B2 done (packs rebuilt, not yet on a device)

**B1 rest (commits `bbd5c1b`, `16ddf50`):**
- Phonetics pages are read as an event stream (`_PageEvents`, `phonetics()`): `<script>` skipped (the nine
  `videojs` prompts of ch07/ch09 are gone), struck letters written `[e]`, underlined letters kept (e̲), each recording
  shown with the rule text before it; rows after an "Answers ..." link are an exercise a curated task must take,
  other unplaced rows are prose; a recording with nothing to repeat raises. Five listening-proficiency tasks, built
  from the page and the publisher's answer page (`pho/NN_lprof_ans.html`, now pinned, 293 inputs), each checked
  against the page: `fi-01-pho-accents` (8, exact), `fi-08-pho-lprof` (18, choice, sound = the key's column),
  `fi-10-pho-lprof` (10 pairs, choice; key by iBeto, the publisher shows the pairs only), `fi-11-pho-lprof` (9,
  self, deleted e in brackets), `fi-13-pho-groupes` (example + paragraph, self, key with slashes). Publisher
  exceptions in `chNN.json` `phonetics`: ch12 second 074 player → `075.mp3` (pinned), ch10 title `../../`. Recordings
  141 (build 4: 136; + 062, 067, 075, 079, 083 — 079 and 083 had been dropped by the old parser).
- Quiz: every item is `instruction\nitem`; vocabulary items "Give the French for:"; self-test items carry the
  set's instruction with sibling blanks filled with their keys (ch13 item: "SI + IMPARFAIT --> CONDITIONNEL").
- Instruction corrections (`ch01.json` `testez_vous`, checked against the publisher's wording): cid-18 definite →
  indefinite, cid-15 `0R` → `OR`; recorded in the credits and the ledger notes.
- Credits: sources `fi-book` (textbook), `fi-site` (site + recordings), `fi-tv` (76 sets, CC BY 4.0), `fi-tv-by3`
  (cid-2328, cid-70, CC BY 3.0), `tex`; `changes` written by `credits()` from the built pack's counts and the
  corrections applied (no "pair and class tasks" claim). Ledger notes name each self-test set and its licence.
- Packs rebuilt and reproduced from the recipe. Answer regressions: 79/79 on the shipped packs
  (`docs/research/data/fr_beta5/regressions_b1.json`; build 4: 60 of 71 failed). Coverage tests have negative
  controls against build 4 (phonetics task ids and prompts, quiz context, credits fail there).

**B2 (this commit):** progress is keyed by step key (activity or note id). The rebuild moved 34 French step
positions (new steps after each chapter's phonetics), so build-4 progress keyed by position would land on the
wrong steps. Packs carry `step_legacy` (build-4 positions → step keys, `ibeto/packs/data/step_legacy.json`,
extracted from the `cc94c82` packs; the build raises if a build-4 step is missing); `migrateProgress` moves digit
keys once the course's pack is open (other courses untouched, unplaceable positions dropped, a key saved later
wins). Python 151 passed / 2 skipped, Jest 3962 passed, tsc and eslint clean.

**Next:** B3 inventory reconciliation (ch04 Ex. 11 *Le monde de Tex*, heading check independent of the parser,
dated erratum), then B4 missing rows. Device evidence for B1/B2 (build 5 over build 4 with saved progress) waits
for B6.

## 2026-12-15 — checkpoint 8: B3 (part) — textbook headings reconciled independently of the inventory parser

- Independent check (`tests/test_fi_coverage.py::test_every_textbook_heading_is_in_the_ledger`): every
  `Exercice`/`Dictogloss` heading read from the PDF in **layout** mode with a looser pattern, per chapter, against
  the ledger's textbook rows (set and page). Before the fix the only difference in chapters 00-13 was ch04
  Exercice 11 (p. 95); no numbering gaps, no repeated headings, no page mismatches. Culture-note headings: 39 in
  layout mode = 39 ledger rows.
- Cause: `EXERCISE` required whitespace between "Exercice" and its number; the -raw text has "Exercice11.". Fixed
  (`\s*`). Erratum added under checkpoint 3.
- **Row ids:** the inserted row is c04-025; the ledger's later ch04 rows (old c04-025 … c04-055) shift by one id.
  Ids are positional; references to ch04 rows written before this checkpoint use the old numbering.
- Missing task added: `fi-04-tb11` *Le monde de Tex* (status adapted, textbook p. 95, quote-checked): write a
  physical and moral portrait ending in « Qui est-ce? », then agree or disagree with the model; self-assessed
  against the textbook's two models (its « débroullard » corrected in the reference). Packs rebuilt (fr 272
  activities, 3060 items). Python 153 passed / 2 skipped; Jest 3962 passed; ledger `--check` up to date.

**Next (B3 rest):** replace the "covered" heuristics with reviewed mappings — audit the 267 covered rows (64
wildcard `fi-NN-v*` vocabulary references, 189 exercises mapped to a nearby grammar drill; e.g. ch01 Ex. 24, 27-29)
from the actual exercise instructions, with concrete activity ids and evidence, then the 395 excluded rows.

## 2026-12-15 — checkpoint 9: B3 (part 2) — the 253 heuristic "covered" textbook exercises reviewed

- **Method.** Each exercise's own instructions were read in the pinned PDF (heading to next heading) and compared
  with the pack's actual items. The verdicts live in `docs/content/fi_exercise_review.csv`, one row per
  (chapter, exercise), with: skill, status, concrete pack ids, an evidence item (text of a prompt in one of those
  activities) and the review. `scripts/fi_inventory.py` now takes covered status **only** from that file; the two
  heuristic branches (nearest grammar heading -> its Testez-vous; no heading -> `fi-NN-v*`) are gone. Unreviewed
  exercises are missing. The 14 chapter-PDF rows are now excluded (not a separate objective: the same pages
  as the pinned textbook, inventoried row by row), so the ledger has no non-exercise covered rows.
- **Rules applied.** Covered = a solo task whose language objective an activity makes the learner produce (or, for
  recognition tasks such as vrai/faux, matching, bizarre/normal, produce in the harder direction); the review
  names any part not practised (partner follow-ups, pictures not in the app). Partner, class and survey tasks →
  missing (communication). Personal answers where the grammar is printed and only content is added → missing
  (writing). Narrative ordering, documents and quizzes → missing (reading). Online-only, map-labelling and video
  tasks → excluded with the substitute practice named.
- **Result (253 rows):** 188 covered, 61 missing, 4 excluded. Of the old heuristic pointers: 70 grammar drills
  kept, 75 replaced by a different activity (e.g. ch01 Ex. 14 articles were on the être drill → `fi-01-tv-det2`;
  ch05 Ex. 34 inversion → `fi-05-tv-int3`; ch10 Ex. 31 disjunctive pronouns → `fi-10-tv-pro4`; ch12 Ex. 14-19
  depuis/pendant → `fi-12-tv-prep1`), 27 wildcards made concrete in the same chapter, 16 pointed to another
  chapter's set (e.g. ch02 Ex. 30 information questions → `fi-05-tv-int7`), 61 now missing and 4 excluded. The
  brief's cases: ch01 Ex. 24 (sums with plus/moins/égal) missing; Ex. 27 (holiday dates) covered by
  `fi-01-v010`; Ex. 28-29 (partner questions, birthday survey) missing.
- **Missing by skill (61):** 19 communication, 21 writing, 16 reading, 5 practice (ch01 Ex. 3, 24; ch02 Ex. 20;
  ch04 Ex. 27; ch10 Ex. 5). Per chapter (reviewed / covered / missing / excluded): 00 1/0/1/0, 01 22/11/11/0,
  02 24/17/7/0, 03 20/16/2/2, 04 20/16/4/0, 05 20/15/5/0, 06 23/19/4/0, 07 19/11/7/1, 08 20/17/3/0,
  09 14/10/3/1, 10 17/16/1/0, 11 13/8/5/0, 12 25/18/7/0, 13 15/14/1/0.
- **Publisher defect found and fixed:** in chapter 9 the Testez-vous sets cid-48 and cid-52 carry each other's titles
  (cid-48, "one-word negative sentences", asks for full negative sentences; cid-52, "alternate forms (1)", asks for
  Personne!/Si!/Rien!). `placed_tests` (curated `testez_vous[cid].point` in `ch09.json`, which must be a swap of
  title matches) puts each set after the explanation it drills, keeps the publisher title in `source_ref`, and the
  correction is in the fi-tv credits. Step keys unchanged (`fi-09-tv-neg3` / `-neg5`).
- **Ledger:** 1162 rows {implemented 326, covered 188, adapted 1, missing 234, excluded 413}; no wildcard ids.
  New test `test_covered_exercises_cite_an_item_the_learner_practises`: every covered review row's evidence is
  found in an item of its activities, the ledger agrees with the review, and four negative controls (wrong
  drill, wrong skill set, wrong vocabulary set, a note instead of practice) are rejected.
- Packs rebuilt and reproduced: fr sha256 2859cbbc… (272 activities, 3060 items, 141 recordings, unchanged
  counts), ja 1c755d37… unchanged. Python 154 passed / 2 skipped; Jest 3962 passed; ruff clean on touched files;
  ledger `--check` up to date.

**Next (B3 rest):** the 413 excluded rows (294 videos, 56 worksheet PDFs, 17 internet activities, 14 songs, 14
image rows, 14 chapter PDFs, 4 textbook exercises): group into unique learning objectives (videos by chapter and
topic slug, e.g. one objective for the 7 "je me présente" interviews) and record for each a source-backed offline
substitute, a demonstrable duplicate (activity ids + evidence, as in the exercise review) or an explicit gap;
report per chapter and skill with denominators, keeping row counts and objective counts apart. Then B4 (the 234
missing rows, incl. the 61 found here).

## 2026-12-15 — checkpoint 10: B3 done — the 413 excluded rows reviewed as learning objectives

- **Method.** Every publisher-owned excluded asset was downloaded and read: the 294 video pages, the 54 reachable
  worksheet PDFs (vocabulary preparation, vocabulary-in-context and interview worksheets, the Interlude review),
  the 17 internet-activity pages and their handouts, and the 14 song pages and worksheets. Video pages, worksheets
  and the vocabulary list recordings (103) are pinned as **review inputs**
  (`ibeto/packs/data/fi_review_inputs.json`, 451 files, `python -m ibeto.packs.francais_interactif fetch|pin|verify
  --review`). They are kept apart from the build inputs, so the packs do not change. Songs and internet activities
  are not pinned: their worksheets print third-party lyrics or point at third-party sites. `toc_links` moved from
  `scripts/fi_inventory.py` into the importer, which owns input parsing.
- **What the assets are.** Interview pages (189) each carry the French transcript and an English translation (CC BY
  3.0). Introduction and vocabulary-in-context pages are YouTube embeds with no transcript. The preface and glossary
  links return 404; both texts are in the pinned textbook (the Glossaire is p. 321-345). The Interlude PDF (linked
  from chapter 8) has 16 review exercises for chapters 0-7. Song worksheets print the lyrics.
- **Review file.** `docs/content/fi_excluded_review.csv` has one row per objective: `objective, chapter, skill, rows,
  decision, pack_id, evidence, source, review`. Decisions:
  - *duplicate*: activity ids plus an item as evidence.
  - *substitute*: a source-backed offline alternative, citing pinned inputs, to be built in B4.
  - *gap*: no offline open source.
  - *not-an-objective*: chapter PDFs, image rows, preface, glossary.
  Worksheets join the objectives they serve (a row may serve several). The inventory appends each excluded row's
  objectives to its note and fails if an excluded row has none. Video notes no longer say "not substituted".
- **Row counts and objective counts are kept apart.** The 413 excluded rows make 195 entries: 165 learning
  objectives and 30 not-an-objective entries.

| ch | excluded rows | objectives | duplicate | substitute | gap | not an objective (entries) |
|---|---|---|---|---|---|---|
| 00 | 8 | 3 | 0 | 0 | 3 | 4 |
| 01 | 29 | 12 | 0 | 6 | 6 | 2 |
| 02 | 30 | 13 | 0 | 5 | 8 | 2 |
| 03 | 39 | 15 | 0 | 5 | 10 | 2 |
| 04 | 33 | 12 | 0 | 5 | 7 | 2 |
| 05 | 37 | 15 | 0 | 4 | 11 | 2 |
| 06 | 26 | 9 | 0 | 3 | 6 | 2 |
| 07 | 34 | 11 | 0 | 4 | 7 | 2 |
| 08 | 32 | 30 | 3 | 16 | 11 | 2 |
| 09 | 20 | 9 | 0 | 2 | 7 | 2 |
| 10 | 31 | 8 | 0 | 4 | 4 | 2 |
| 11 | 33 | 10 | 0 | 5 | 5 | 2 |
| 12 | 38 | 9 | 0 | 5 | 4 | 2 |
| 13 | 23 | 9 | 0 | 3 | 6 | 2 |
| all | 413 | 165 | 3 | 67 | 95 | 30 |

  Chapter 8 includes the 16 Interlude objectives (they review chapters 0-7).

| skill | objectives | duplicate | substitute | gap |
|---|---|---|---|---|
| listening | 116 | 0 | 41 | 75 |
| reading | 20 | 0 | 1 | 19 |
| vocabulary | 13 | 0 | 13 | 0 |
| communication | 8 | 0 | 8 | 0 |
| practice | 6 | 3 | 2 | 1 |
| culture | 2 | 0 | 2 | 0 |

- **By kind:**
  - **Interviews.** 35 topic objectives, all substitute: read the transcripts, fill the worksheet table, answer the
    questions about yourself with the transcripts as models. Listening to the speakers stays unsubstituted.
  - **Vocabulary in context.** 52 objectives: 6 substitute, 46 gap. The 6 substitutes are the listen-and-repeat or
    write-the-words tasks (numbers 1-10, days, months, continents, countries, colours); the publisher's list
    recording carries the same words. The 46 gaps ask about the scene itself, and the scene exists only on YouTube.
    Each gap names the list and set holding the words.
  - **Introductions.** 14 gaps.
  - **Vocabulary preparation.** 13 substitutes. The list recordings cover listen, repeat and write. English→French
    recall is already practised: item quoted from `fi-NN-v…`. French→English and the associations made for class
    are noted as not practised.
  - **Interlude.** 16 objectives:
    - 3 duplicates: Ex. 11 → `fi-07-tv-pro5`/`pro8`; Ex. 14 and 15 → `fi-04-tv-adj6`.
    - 13 substitutes: the exercise itself, adapted for one learner.
    - Ex. 4 is not a duplicate: `det5`/`det8` do not drill *de* after negation or the definite article after
      *aimer*.
    - Ex. 16 (superlatives of adjectives) shows the course has no superlative set.
  - **Gaps for third-party or online content.** 14 songs (third-party recording and lyrics), 17 internet
    activities (live third-party sites), and 4 textbook exercises (website, map, video).
- **Test.** `test_excluded_rows_are_reviewed_as_objectives` checks four things:
  - every excluded row belongs to an objective, and only excluded rows do;
  - duplicates and partial pack ids quote an item of their activities;
  - substitutes cite only pinned review inputs;
  - only PDFs, images and 404 worksheets are not-an-objective.
  It also pins the counts. Negative controls are rejected: a song worksheet as a source, a substitute with no
  source, and an item of another set. Planted defects (an unpinned recording, a changed evidence item) both made it
  fail.
- Ledger unchanged in counts: 1162 rows {implemented 326, covered 188, adapted 1, missing 234, excluded 413}.
- Packs not rebuilt (build inputs unchanged); `bundled` reproduces fr 2859cbbc… (141 recordings) and ja 1c755d37…
  = shipped. Python 155 passed / 2 skipped; ruff clean on touched files; ledger `--check` up to date.

**Next (B4):** build, in this order: the 234 missing rows (incl. the 61 from checkpoint 9), the 67 substitutes
(35 interview transcript tasks, 13 vocabulary-preparation and 6 list-recording tasks that need the list recordings
moved from review inputs into the build inputs, 13 Interlude exercises). Gaps stay listed for the reviewers.

## 2026-12-15 — checkpoint 11: B4 (part) — chapters 00-04 missing rows adapted for one learner

- **Format** (owner: `Course.book_activity` in `ibeto/packs/francais_interactif.py`, entries in
  `data/fi_course/chNN.json` `activities`). Each entry names its textbook exercise (`exercise`) or culture note
  (`culture`), quotes its instruction on the page, and gives the one-learner version: a situation per item and a
  model answer (`reference`) plus a self-check (`cues`), or a key (`answers`, typed or choice). Instructions say
  what the class does and what the learner does instead. Culture notes and readings carry their text (`reading`,
  a paragraph list checked on the page) as a note before the questions; publisher typos are fixed as `errata`
  (checked as printed, shown corrected, credited). Quotes now also match with hyphens ignored (the sidebars
  break words with hyphens among real ones). Step keys are the activity ids (`fi-NN-tbNN`, `fi-NN-nc-<slug>`), so
  saved progress is unaffected. The app labels the new `writing` kind.
- **Labels checked against each instruction**, not taken from `kind_of`: an entry's `kind` (or `skill`, e.g.
  practice) is the ledger's activity type. Changed: ch01 Ex. 11 reading → writing (it asks for sentences about
  people, not a text); ch03 Ex. 25 and ch04 Ex. 23, 24, 27, 30 communication/listening → practice; ch04 Ex. 17
  communication → reading. ch04 Ex. 24's listening part (the professor tells the day) is not available: the
  adaptation keeps the ordering and the comparison and says so.
- **Gaps** (2, both reviewed as excluded objectives): ch02 Ex. 10 (a scanned third-party university brochure, text
  only in the image) and ch04 Ex. 1 (a caricature reprinted by permission). Photos whose facts the task needs were
  transcribed, not reproduced: the ch01 Ex. 30 train ticket, the ch02 Ex. 20 cinema times, the ch04 Ex. 27 scene.
- **Vocabulary rows:** ch00 `l'alphabet` (site list empty, no textbook list) → covered by `fi-00-pho` (the
  letters, listen and repeat), evidence in the ledger note, checked by the test; ch07 `expressions` → list from
  textbook p. 164 (`"order": "target"`), with accepted forms for Bon/Joyeux anniversaire and Meilleurs vœux.
- **Counts.** Chapters 00-04 had 68 missing rows: 65 adapted, 2 gaps, 1 covered (alphabet); plus the ch07 list.
  Ledger: 1162 rows {implemented 327, covered 189, adapted 66, missing 165, excluded 415}. Objectives 167 (gap 97,
  substitute 67, duplicate 3) + 30 not-an-objective.
- **Tests.** `test_adapted_rows_are_one_learner_activities`: every adapted row is a textbook activity of its chapter
  citing its page, of a kind the app labels, with keyed or modelled items, and culture notes have their reading.
  Planted defects (an unlabelled kind, a removed culture reading) both fail it. The exercise-review test now lets a
  reviewed-missing row become adapted (same skill). Pack fr 54b77bef… (338 activities, 3397 items, 141
  recordings), ja unchanged 1c755d37…. Python 156 passed / 2 skipped; Jest 3962 passed; tsc clean.

**Next:** chapters 05-13 the same way (165 missing rows), then the 67 substitutes.

## 2026-12-15 — checkpoint 12: B4 textbook rows done — chapters 05-13 adapted for one learner

- **Scope.** Chapters 05-06 (commit a0d728c) and 07-13 (this checkpoint), same format and owner as checkpoint 11
  (`Course.book_activity`, `data/fi_course/chNN.json` `activities`). Ch05-06: 35 activities (7 culture notes),
  3 gaps (ch05 Ex. 9 quiz marked « Adapté du livre ENCORE! », Ex. 36-37 Bocuse menu and bill photos), reviewed as
  gap objectives. Ch07-13: 127 activities, one per missing row (07: 23, 08: 13, 09: 21, 10: 19, 11: 24, 12: 18,
  13: 9), 21 of them culture notes; no new gap.
- **Pictures the task needs were transcribed** (the textbook's own CC BY content, not third-party documents): the
  ch07 Ex. 5 Guilloteau wedding announcement, the ch07 Ex. 8 New Year card, the ch11 Ex. 7 school-system chart,
  the ch11 Ex. 15 report card of Alexandre (two typos on the card corrected and said so), the ch11 Ex. 34 email of
  Gilles. Ch07 Ex. 7's nine card pictures are not needed: the learner matches the printed messages (A-I) to the
  fêtes. Ch08 Ex. 4 (pictures of two houses handed out by the teacher, not in the textbook): iBeto describes two
  houses with seven differences. Time-dependent answers are cued, not keyed (ch10 Ex. 19 sports winners) or dated
  (ch11 Ex. 9 the French president; ch11 Ex. 18 Madonna, Depp/Paradis; the ch12 retirement note says the legal age
  has since risen above 60).
- **Labels checked against each instruction.** Of the 127: communication 60, culture 21, practice 17 (grammaire
  interactive, riddles, transformations, matching: `kind` grammar or vocabulary, `skill` practice), writing 16,
  reading 13. Changed from the inventory heuristic, e.g. ch09 Ex. 3 listening → practice (the riddles are printed),
  ch09 Ex. 5 / ch11 Ex. 34 / ch09 Ex. 32 / ch07 Ex. 30 → writing, ch09 Ex. 24 → reading. The 27 rows reviewed
  missing in B3 keep their reviewed skill (checked by the inventory and the exercise-review test).
- **Errata** credited as before (9 activities in 07-13, 11 corrections): « On ne travaillent jamais » → « travaille », « Paques » →
  « Pâques », « de Austin » → « d’Austin », « chaine » → « chaîne », « Galeries Lafayettes » → « Lafayette », « Polytechniques (X) » →
  « Polytechnique », « font parties » → « font partie », « leurs futurs études » → « futures », « que le ACT » → « que l’ACT », « Société Nationale
  de Chemins de Fer » → « des Chemins de Fer », « de même sexes » → « sexe ».
- **Two build rules met on the way:** an open item inside an exact/choice activity carries `"grading": "self"`
  (the pack builder requires an accepted answer otherwise); instructions cite « textbook p. N » with the
  activity's own page (a « pp. N-M » range failed the adapted-rows test and was rewritten « p. N, continued on
  p. M »).
- **Counts.** Ledger 1162 rows {implemented 327, covered 189, adapted 228, missing 0, excluded 418}. Objectives
  170 (gap 100, substitute 67, duplicate 3) + 30 not-an-objective, unchanged by 07-13. Pack fr ce76f70a… (500
  activities, 4405 items, 141 recordings), ja unchanged 1c755d37…. Python 156 passed / 2 skipped; Jest 3962
  passed; tsc clean.

**Next:** build the 67 substitute objectives of `docs/content/fi_excluded_review.csv` (decision `substitute`, each
with a pinned source), then B5 coverage tests.

## 2026-12-15 — checkpoint 13 (part): substitutes, builder done, chapters 01-07 curated (packs not rebuilt)

- **Inputs moved, not changed.** The interview video pages (transcripts), every site worksheet PDF and the list
  recordings are now build inputs (`builds_substitute`, `site_assets` in the importer): 678 build pins, 66 review
  pins (introduction and vocabulary-in-context video pages). The union of the two pin files is byte-identical to
  before (same paths, same SHA-256). The recipe's `fi_inputs.json` hash must be updated at the rebuild.
- **Builder** (`Course.substitute`, chNN.json `substitutes`, each naming its `objective` in
  `fi_excluded_review.csv`). Forms:
  - `interviews`: the topic's transcripts as a note (French and the English translation where the page has one),
    then a reading activity with one item per speaker for the worksheet's table, referenced by lines of that
    speaker's transcript. It also has the worksheet's own questions (`discuss`) and interview questions put to
    the learner (`ask`), each with a speaker's answer as the model.
  - `prep`: one item per list recording (listen, repeat, write), with the list as the reference.
  - `list`: a vocabulary-in-context task played over the list recording; its keys are checked against the list's
    forms.
  - `exercise`: a worksheet exercise through `book_activity` with `document`. It is for the Interlude and is not
    yet used.

  Every quote is checked: worksheet quotes on their page, table columns and discuss quotes in the worksheet,
  `rows` in that speaker's own answers, and `ask` questions in that speaker's transcript. All of these rejected a
  planted defect.
- **Credits fixed.** The fi-book credit claimed "288 textbook listening exercises". It now counts the 60
  listening exercises apart from the adapted activities. fi-site credits the substitutes. The credits test pins
  both.
- **Done (31 of 67).** Built and checked chapter by chapter:
  - ch01: interviews ×2, prep, and the vocabulary-in-context tasks 1-10, days and months.
  - ch02: interviews ×2, prep, continents and countries.
  - ch03: interviews ×4 and prep.
  - ch04: interviews ×3, prep and colours.
  - ch05: interviews ×3 and prep.
  - ch06: interviews ×2 and prep.
  - ch07: interviews ×3 and prep.

  The vocprep step C quote is English in ch01-03 and French from ch04 on (« écrivez les mots pendant qu'on les
  prononce. »).
- **Left (36).**
  - ch08: interviews `chez-vous` and `les-taches-domestiques`, prep, and the 13 Interlude exercises (form
    `exercise`, `document: files/Interlude-Review-exercises-Ch0-7.pdf`, 10 pages, ids `lude-NN`).
  - ch09-13: their interviews and prep (see the CSV).
- **Then:**
  1. Fill each substitute's `pack_id` and an evidence item in `fi_excluded_review.csv`.
  2. Regenerate the ledger. Interview rows' notes still say "pinned for review", so fix that wording in
     `fi_inventory.py`.
  3. Rebuild with `bundled --write` and update the recipe. The list recordings add about 108 min, roughly 26 MB.
  4. Run pytest, Jest and tsc.
- **State:** pytest 153 passed, 3 failed, as expected until the rebuild:
  - `test_ledger_is_current`;
  - credits: the shipped pack is old;
  - objectives: substitutes are not built yet.

## 2026-12-15 — checkpoint 13: all 67 substitutes built, packs rebuilt

- **Done (67 of 67).** Chapters 08-13 added to the 32 of part 1. The new ones:
  - ch08: interviews `chez-vous`, `les-taches-domestiques`, prep, and the 13 Interlude exercises (form
    `exercise`, `document: files/Interlude-Review-exercises-Ch0-7.pdf`, ids `lude-NN`, adapted for one learner;
    keyed where the exercise has one answer: Ex. 5, 8, 12A).
  - ch09: `les-medias`, prep. ch10: `la-forme-et-la-sante`, `les-passe-temps`, `votre-look`, prep.
  - ch11: `a-luniversite`, `au-lycee`, `les-universites` (Stéphanie only), `villes-et-langues`, prep.
  - ch12: `depuis-quand`, `le-metier-pour-vous`, `les-metiers`, `les-vacances`, prep. ch13: `dans-5-ans`, `si`, prep.
- **Builder additions** (`Course.interviews`), each rejecting a planted defect:
  - keyed `discuss` items (`choices`, `answers`) with `says` (the speaker's line that decides the key, checked in
    that speaker's answers); `table`/`rows` optional together; every speaker must be in `rows` or a `says`.
    Used for ch13 « Si… », whose worksheet is 16 vrai/faux statements, not a table; the corrections are the
    references, which the app shows after checking.
  - `relabel` (publisher exception, credited): ch12 « Les métiers », Stéphanie's page labels the first question as
    hers and her answer as the interviewer's, in the transcript and the translation; swapped back.
- **Errata credited:** Interlude Ex. 3 prints "1 point per 'oui'" for both the odd and the even questions, so the
  score cannot separate herbivores from carnivores; read as 'non' for the even (vegetarian) questions.
- Planted defects (scratch run, all rejected): exercise quote on the wrong page, erratum not in the reading, altered
  reading, relabel line absent / on a missing page / omitted, `says` not in the speaker's answers, statement not on
  the worksheet, a speaker left out, table without rows, rows without table.
- **Review CSV:** every substitute has `pack_id` (its activity) and `evidence` (its first item's prompt).
- **Ledger:** interview pages and worksheets now read "pinned as a build input"; the vocabulary-in-context video
  pages stay "for review" (their substitutes use the list recordings). 1162 rows, unchanged statuses.
- **Rebuild:** recipe source pin updated after checking the re-pin (293+451 → 678+66 pins, no overlap, union
  identical to 5401b5b, `verify` and `verify --review` OK). fr pack: 500 → 567 activities, 4405 → 4956 items,
  141 → 236 recordings (31.5 → 56.1 MB): the 95 added are all list recordings. 8 pinned list recordings are not
  bundled and no substitute cites them (001-004: chapter 00 has no vocabulary preparation; 015, 029, 040, 057 were
  left out of their prep sources in B3). `bundled` reproduces fr and ja byte-identically.
- **State:** pytest 156 passed, 2 skipped; Jest 3962 passed (recording count pin 141 → 236); tsc clean; ruff clean.
- **Next:** B4 is complete. The app grew by about 25 MB of list audio; check install size on the phone.
