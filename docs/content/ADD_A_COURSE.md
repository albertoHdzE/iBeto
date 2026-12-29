# Add a course

This is how to add a course language to the app, as a pack bundled inside the app with an offline lesson path. The
Japanese starter (`ja`, JPN101 preview) was added by following these steps, and each step names the file it
produced so you can copy from it. Below, `xx` is the course id (an ISO 639-1 code), and it is also the pack's
`meta.lang`.

Before you start you need: `uv`, `ffmpeg` (only if the course has recordings), `npm ci` in `mobile/`, and
`pod install` in `mobile/ios/`.

## 1. Register the source

The project rule (`CLAUDE.md`) is that teaching content comes only from a source registered in
`docs/content/SOURCES.md`. It must be under an open licence (public domain, CC0, CC BY or CC BY-SA; no NC or ND).
Register the source **before** importing anything from it.

- Read the licence where the publisher states it (title page, page footer or metadata), not on a third-party
  page. Write down the date you checked it.
- Add a row to the course table: language, title and author, licence, `✅ checked YYYY-MM-DD`, what is excluded
  (third-party photographs, songs, videos, links) and the URLs. Example: the Japanese row.
- Commercial books are reference only, even if you bought the PDF.

## 2. Pin the inputs

- Put the raw downloads outside the repo, in `~/ibeto-data/raw/<source>/`.
- Pin every input in `ibeto/packs/data/<source>_inputs.json` with its URL, `sha256` and `bytes`. Example:
  `jpn101_inputs.json`. Use `ibeto/packs/inputs.py` (`fetch`, `write_pins`, `verify`, `sha256`); do not write
  your own. A rebuild must refuse inputs that differ from the pins, and `verify` with the list of inputs the
  build reads also refuses unpinned or stale ones.
- If the publisher refuses scripted downloads, the user downloads the file and you pin what they gave you. Do not
  retry a download that was refused.

## 3. Write the importer

Create `ibeto/packs/<source>.py`; the model to copy is `ibeto/packs/jpn101.py`.

- **`SOURCE`** is the pack's `source` row: id, title, author, licence, URL, and *what iBeto changed*. The app's
  credits screen shows this row as it is.
- **Curated data**, if the source cannot be parsed reliably, goes in `ibeto/packs/data/<source>_course.json`.
  Each item records the PDF page it came from. The importer **quote-checks** every word, gloss and quoted line
  against that page (`pdf_page` from `lesson_path.py`) and refuses to build if one is not found.
- **The lesson path** is a subclass of `ibeto.packs.lesson_path.LessonPath`, and it calls
  `super().__init__(con, "<source id>")`:
  - `note()` adds a reading;
  - `activity()` adds an exercise with its items;
  - `step()` places a note or an activity in the chapter's order.

  `activity()` refuses graded items without answers, choice answers that are not among the choices, and
  self-assessed items with neither a reference nor cues.
- **Accepted forms are explicit.** Every form the app accepts is listed in the item's `answers`, for example both
  `tookyoo` and `tōkyō`. Never rely on the checker being lenient.
- **Recordings:** `LessonPath.recording()` encodes a publisher's recording (`encode_audio`) and writes its
  `audio` row. See `francais_interactif.Course.audio`.
- **Labels and meta:**
  - a preview course says `(preview)` in its unit title and sets `meta.preview = 1`;
  - set `meta.source_sha256` to the SHA-256 of the inputs file; see `add_japanese_starter`.

Then add `tests/test_<source>.py`; the model to copy is `tests/test_jpn101.py`. It should test:
- the importer's helpers;
- the curated data against the rules;
- the shipped pack's `meta`;
- a rebuild that is byte-identical to the shipped pack, skipped when the raw inputs are absent.

## 4. Wire the builders

- `ibeto/packs/build.py`:
  - add a `LANGS["xx"]` entry (name, endonym, articles);
  - add a `build_<language>(raw, out, built)` function that calls `build_course(lang, out, add, built)`; it
    stages the pack and renames it only when complete. See `build_japanese`.
  - add a CLI branch with its `--<source>` flag.
- `ibeto/packs/bundled.py`:
  - add a `BUILDERS["xx"]` entry: the inputs file, the default raw dir, and the builder;
  - add a `--<source>` flag in `main` and in the `raws` dict.

## 5. Add the registry entry and build

Add the course to `mobile/assets/packs.json`. Entries are in the order the picker shows them, and German stays
first.

```json
"xx": {"lang": "xx", "delivery": "bundled", "script": "latin", "chat": "none", "preview": true,
       "names": {"English": "…", "Spanish": "…", "French": "…", "Italian": "…", "Portuguese": "…"},
       "file": "xx.pack.sqlite", "name": "<display name>", "built": "YYYY-MM-DD",
       "source": {"inputs": "ibeto/packs/data/<source>_inputs.json", "sha256": "<sha256 of that file>"}}
```

Field values:
- `script`: `latin` or `japanese`.
- `chat`:
  - `none`: lessons and quiz only; chat shows a notice and never calls the model. Use this unless chat in the
    language has been verified separately.
  - `practice`: the scoped practice prompt; currently French only.
  - `grounded`: the German tutor.
- `names`: the course language's name in each of the five reply languages (`CourseLocale` in
  `mobile/src/courseStrings.ts`).

Then build it and record the results:

```bash
uv run python -m ibeto.packs.bundled --only xx --write   # writes mobile/assets/packs/xx.pack.sqlite (+ audio/xx/)
# copy the printed bytes, sha256, units, words, activities, items (and audio) into the packs.json entry
uv run python -m ibeto.packs.bundled                      # every bundled course must say "reproduced"
```

Nothing else in the app or the native projects needs editing:
- iOS bundles the `packs/` and `audio/` folders as folder references;
- Android bundles `../../assets`;
- the app installs every bundled pack on launch after checking its size and SHA-256 (`installBundledPacks`).

## 6. App behaviour that may need code

- **The answer checker.** `quizChecker` in `mobile/src/pack.ts` picks the checker by language: French, English and
  Spanish share `quizCheckFrench` (accents count), Japanese has its own, and any other language gets German's
  `quizCheck`, which has German rules such as noun capitalisation. A language with its own rules needs its own checker there, with its verdicts added to the
  `SAYS` texts in `mobile/src/LessonView.tsx` and to `otherCourseStrings().says` in `courseStrings.ts`. The model
  to copy is `quizCheckJapanese` and its tests.
- **Strings.** `otherCourseStrings` in `courseStrings.ts` serves every course other than German and French in the
  five reply languages; it takes the course name from `names`. Add strings only for behaviour the course really
  has.
- **Chat.** Keep `"chat": "none"` until chat in that language has been evaluated on the device model, the same way
  German was (`docs/research/`). The test `japanese.test.ts` › "never reaches the model" is the guard to copy.

## 7. Tests

- `mobile/__tests__/<language>.test.ts`; the model to copy is `japanese.test.ts`. It should:
  - complete every chapter through `lessonSteps` and `checkItem` alone;
  - check that every listed answer is accepted;
  - check that the meaningful wrong forms are refused with their reason;
  - check that the chat stays off.
- Update the hard-coded course list in `japanese.test.ts` (registry test, `TARGETS`) and the bundled-install
  expectations in `packInstall.test.ts`.
- `tests/test_course_registry.py` checks the wiring for every registry entry. You don't edit it; it must pass.

```bash
uv run pytest -q --tb=no && uv run ruff check --output-format=concise ibeto tests
cd mobile && npx jest && npx tsc --noEmit && npx eslint .
```

## 8. Release

1. Raise the build number in two places: `CURRENT_PROJECT_VERSION` in `mobile/ios/IBeto.xcodeproj/project.pbxproj`
   and `versionCode` in `mobile/android/app/build.gradle`.
2. Build release versions for iOS and Android.
3. On a device, try one lesson. Do a right answer and a wrong answer, switch courses, restart the app, and do one
   offline run.
4. Record the pack's SHA-256 and the remote commit in the progress log.

## Remaining work for a full Japanese course

The starter covers one chapter: hiragana words from worksheets #1, #2, #4, #8 and #10, the worksheets' writing
rules, and the textbook's roomaji long-sound rule. A full JPN101 year still needs the following.

1. **Content: the 24 textbook slide sets.** The topics are:
   - names, writing systems, kana and kanji, greetings, classroom manners, self-introduction, weather, name cards,
     classroom Japanese, food;
   - numbers, *when*, basic verbs, frequency, more verbs, time and commute, interrogatives, connecting sentences;
   - adjectives and この・その・あの・どの, more self-introduction, past tense, existence, *shall we*, *I want*.

   The worksheets add katakana (#11 onwards), particles, interrogatives, verb and adjective charts, and eight
   outcome checks (slide sets 1–22). They are curated as with the starter: page-quoted, with explicit accepted
   forms. Photographs and illustrations stay excluded because they are credited to third parties.
2. **Katakana and kanji answers.** The checker already distinguishes script (hiragana, katakana, roman letters),
   small kana and voicing. Still needed:
   - katakana words with ー;
   - per-item kanji forms with their kana reading. The kanji form is accepted when it is listed, e.g.
     私は田中です。
   - a reading (furigana) field on items, if the course shows kanji above the learner's level.
3. **Audio.** The PDFs have no recordings. The textbook mentions mp4 files for the slide sets; their licence and
   availability have not been checked. Listening exercises need a registered open-licence audio source.
4. **Dictionary.** JMdict/KANJIDIC2 (EDRDG) is listed in SOURCES.md as ⚠️; confirm its licence before building a
   Japanese dictionary.
5. **Teaching design.** The textbook says the slide sets are "not for self-study without teachers". A
   self-study course needs iBeto's own explanations around them, and these must be labelled as iBeto's in the
   instructions, as `TYPING` is.
6. **Device checks.** Test input with the iOS and Android Japanese keyboards (kana and romaji input), including
   combining marks and half-width katakana from hardware keyboards.
7. **Review.** A native or teacher review of every key and instruction. So far only Claude has reviewed them.
8. **Chat.** Japanese chat stays `none` until a Japanese evaluation of the device model passes.
9. **Keyboard hint.** `script` is in the registry, but the app does not yet use it to suggest the Japanese
   keyboard.
