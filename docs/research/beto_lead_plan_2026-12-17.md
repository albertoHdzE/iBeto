# Beto leads the lesson: plan (2026-12-17)

Decisions from `handoff_2026-12-17b.md`. Order: class screen, rename, Beto-led practice, "how do I say" from the packs.

## Facts checked before planning
- Answer verdicts already have one owner per course: `pack.quizChecker(lang)` (de `quizCheck`: case/article;
  fr `quizCheckFrench`: accent; ja `quizCheckJapanese`: script/small/voicing). The cloze reuses it for the blank.
- Starter words (`cards.starterWords`) are the quiz's items in course order: de `dib-01` "Hallo!", "Guten Morgen!",
  …; fr `fi-c01` "Monsieur", "Bonjour, Monsieur", …; ja `jpn-01` single kana words ("あい", "いえ").
- Glosses for "where are you from": de `dib-01` "Where do you come from?(informal)" / "(formal)"; fr `fi-c01`
  "And you? Where are you from? (formal|informal)", `fi-c02` "Where are you from?". The German gloss says
  "come from", so an exact match alone misses "where are you from?".
- "iBeto" shown to the learner: Info.plist / strings.xml display name, the message box, Credits, the French and
  other-course notices (5 languages), the haben/sein verdict lines ("Checked by iBeto", shared with
  `ibeto/packs/lookup.py` and its golden fixture), and the tutor prompt ("You are iBeto").

## Design
1. **Class screen** (`src/ClassView.tsx`, a modal like WordsView): tapping the chat header opens it. Shows the
   robot, course name, open chapter and its progress (starter words learned n/10, path steps if any, chapters
   completed). Rows: Practice, Words (N to review), Chapters, Lesson steps (courses with a path), Leave chapter,
   Reply language (the same picker as Profile, moved to one component), Credits (this course's pack). The chat
   keeps header + messages; while practising a slim bar shows the score and Stop. Lesson-bar chips and the
   header Words/Lessons buttons go.
2. **Rename to Beto**: display names, app texts, verdict lines (TS + Python + golden fixture together, the
   code-only line filter accepts both), tutor prompt via its owner + sync script. Bundle ids, repo, folders and
   the native module names stay.
3. **Beto-led practice** (`src/practice.ts`, new: nothing makes clozes or letter diffs today; the verdict is
   `quizChecker`'s):
   - `cloze(word)`: a phrase blanks its longest word ("Guten Morgen!" → "Guten ____!"); a single word keeps its
     first letter, the rest one `_` per letter ("Hallo!" → "H _ _ _ _ !"; 1–2 letter words: all blanks). Parentheses
     and alternatives after the first are not shown.
   - `letterDiff(said, want)`: Levenshtein alignment by letter (graphemes after NFC); marks the learner's wrong or
     extra letters and the expected letters they missed. Shown as coloured letters in the bubble.
   - Round = the chapter's 10 starter words, shuffled; a wrong item goes back to the end (at most twice, then the
     answer is shown and it moves on). The quiz state in `tutor.ts` gains a `practice` part; `turn` checks it first.
   - Flow: Words → "Start the lesson" → Beto starts the round in the chat at once (also when the words were
     already learned). At the end: score, the chapter's first grammar note (a short code-written excerpt,
     credited), then the chapter's word quiz starts by itself.
4. **Questions mid-practice**: a message that does not look like an answer (a '?', several more words than the
   blank, or a "how do I say" form) goes to the normal turn; then Beto re-asks the open item.
5. **"How do I say X?"** (`src/howSay.ts`): parse the ask (English, Spanish, French, Italian, Portuguese, German
   forms), match X against the open course's glosses: exact (normalised, brackets and "and you?" ignored) first,
   then a near match for 3+ content words (X's content words all in the gloss, at most one extra); single words
   only exact. Reply by code with the targets, their glosses and the chapter; no match → the AI (robot-marked) or
   the course's notice. Also the reverse ("what does X mean" with X a course target).

## Tests
- jest: golden cloze cases (de/fr/ja), letter diff cases (Morgan/Morgen, missing, extra, accents, kana), practice
  flow (wrong back later, cap, end → note → quiz, question mid-round → re-ask), how-do-I-say cases incl. the two
  agreed examples and false-positive guards ("good" must not answer "Guten Morgen"); planted defects caught.
- Devices: Android UI script (class screen, practice round with a wrong answer, a "how do I say" question);
  iPhone install for the user's check.
- Before calling it done: `independent-review` of the practice checker.

## Results (2026-12-17, build 8)
- Built as planned: `src/ClassView.tsx` (header tap; rows Practice, Words, Chapters, Lesson steps, Leave chapter,
  Reply language via the shared `ReplyPicker`, Credits), `src/practice.ts`, `src/howSay.ts`, round + "how do I say"
  in `src/tutor.ts` (`practiceStart`, `practiceTurn`, `sayTurn`), strings in `courseStrings.ts` (PRACTICE, SAY; the
  messages that named Quiz/Lessons/Path now point to the class screen). Chat: header + messages; a Practice/Quiz
  bar with score and Stop only while one runs.
- Rename: display name Beto (iOS, Android), "Message Beto…", Credits, notices (5 languages), verdict lines
  "Checked by Beto" (pack.ts + lookup.py + golden fixture + tests, the code-only filter accepts both names).
  **Not renamed:** the tutor prompt ("You are iBeto", `ibeto/prompts/assistant.md`) and the model-facing grounding
  header: both are frozen research inputs (bench scripts and parity sets use them); left for the user's decision.
- jest 4149/4149 after the review (practice, howSay, class screen tests new); tsc clean, eslint 0 errors; pytest test_packs 23/23.
  Planted defects caught (9): shortest-word cloze, case-blind diff, misses never back, no cap, near +2 words, near
  for single words, hint not prepended, no re-ask after a question, a right answer taken as a question (the last
  two of these only after adding cases: they first survived).
- Routing: over 887 distinct fixture prompts the "how do I say" route fires on 1 ("Wie sagt man good morning?" →
  Guten Morgen!).
- Android emulator, clean install, `scripts/phone/android_practice_test.py` (Chapitre 01): header has no lesson
  buttons and opens the class screen; 10 words, then Beto starts the round (0/0); near miss "Madamx" →
  Madam[x] → Madam[e], "This one comes back later."; "how do I say where are you from?" answered from the course
  (Vous êtes d'où) and the open item asked again; "Round over: 7 of 17 right." (non-ASCII items skipped by the
  script: adb cannot type accents), the first note (subject pronouns, Tex's French Grammar · CC BY 3.0), then the
  word quiz; class screen "Starter words: 10 of 10 learned". Screenshots `~/ibeto-data/beto-lead-1/android/`.
  `android_words_test.py` moved to the class screen; `android_beta_ui.py` still assumes the old start → lesson path
  / Quiz chip flow and needs adapting before the next bank run.
- iPhone (Espinosa phone): build 8 installed and launched; the user's hands-on check is pending.

## Independent review (2026-12-17; same-model, fresh context: shares the author's blind spots)
Reviewer recomputed from the frozen artefacts (hashes matched), planted defects on a /tmp copy. Each finding
verified by running it:
1. CONFIRMED: near match could give the opposite meaning ("How do I say I have time?" → "Ich habe keine Zeit.";
   "I'm feeling well" → "Es geht mir nicht so gut."). Fixed: the one extra gloss word may not be a negation or a
   question word; 4 cases pinned.
2. CONFIRMED: "What's the French word for hello?" in the German chat was answered from the German course. Fixed:
   the language named before the phrase is checked like one named after it.
3. CONFIRMED: the end-of-round note was untested (dropping it passed). Fixed: the round test asserts the excerpt,
   title and credit.
4. CONFIRMED: fr/it/pt skip phrases, the letters threshold and the item-words+2 bound were not pinned. Fixed: a test
   at each boundary; all four plants now fire.
5. CONFIRMED (scope): German was the 10-chapter fixture, Japanese has 1 chapter (8 of 10 words are two kana: "_ _").
   Ran on the real German pack (`~/ibeto-data/packs/de.pack.sqlite`): 10 chapters, 100 items, all right when the
   blank is typed, a note for each. The two-kana Japanese items remain a product question.
6. CONFIRMED: an unsure near answer with '?' ("Margen?") got no verdict; full-width '？' was inconsistent. Fixed:
   a near answer is checked (unless it is a "how do I say"); '？' counts as '?'. Found while fixing: "near" ignored
   the learner's extra letters, so a long sentence could be near a short word; now both sides are bounded.
7. CONFIRMED (wording): the French example's forms are "Et vous? Vous êtes d'où?", "Et toi? Tu es d'où?" (fi-c01)
   and "Vous êtes d'où?" (fi-c02); the German one is a near match ("The closest the German course has"); the
   routing guard shows parse + German-pack hits over the fixture prompts, and "Wie sagt man good morning?" moved
   from the model with grounding to the code answer.
8. Cosmetic, not changed: the learner's row shows the given first letter ("alo" → "Ha_lo"); the diff is against the
   first form; a skipped item also comes back (up to twice).
Open (human/product): whether near matches should be offered at all; the 5-language wording of the new strings and
skip phrases (some, e.g. "passe", "weiter", could be answers; a right answer wins); two-kana Japanese clozes; whether
the note excerpts are good teaching for every chapter.

## Build 9: Beto talks like a person (user feedback on build 8, 2026-12-17)

Feedback: (1) "Course language: German." repeats the chat header; (2) starting German Kapitel 1 put the gap on
screen at once, textbook-like ("that is not how I deal with my friends"): Beto should say hello first, and its
automatic messages should come with a short, human pause; (3, reproduced on the emulator) answering Beto's
lead-in with "Hallo" was judged: "Not quite. The course says: Bis bald!".

Changes:
- A course's empty chat opens with Beto's hello (`targetSwitched`, 5 languages); no legend. French/Japanese keep
  their coverage line after it.
- Starting a chapter: Beto's hello (`practiceStrings.hello`, one wording for all courses; replaces the three
  `lessonStarted` copies), then the words view; after the words, Beto's lead-in ("Nice, you've seen its words!
  Shall we use them? …") and the first gap as separate messages. Verdict and next gap are separate messages; the
  word quiz's lead-in and first question too; "Back to our gap:" then the gap.
- `src/pace.ts` (owner of timing): Beto's own (code-written) messages appear one at a time after "writing…" for
  `paceMs` = 450 ms + 6 ms/character, clamped to [600, 1600] ms; the learner's and the model's (streamed) at once;
  Stop shows the rest at once; a chat left meanwhile shows nothing more. Sending waits until they are shown.
- `practiceIntent` → 'social' for a hello or an "ok" in any reply language (and 👍/😊): Beto answers "😊 Here you
  go:" and the same gap; nothing scored. A right or near answer is checked first ("Hallo" for "Hallo!" is right).

Checks: jest 4155 (pace.test.ts new; social cases incl. words that only start like a hello: "Halloo", "Okapi",
"Hallo Welt"); tsc clean; planted defects caught: social off, social before the right check, no pause, next gap
dropped, legend back. Emulator: `android_practice_test.py` now runs French, Japanese (typed through Gboard romaji)
and German (shipped pack sideloaded); result below.
