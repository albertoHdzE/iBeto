# Starter flashcards: plan (2026-12-17)

Goal: a complete beginner learns ~10 words of a chapter before its lesson, and the app brings them back for review
on the days a spaced-repetition scheduler picks. Works offline, for every course (German, French, Japanese).

## Facts checked before planning
- Scheduler: `ts-fsrs` 6.0.1, MIT; its one dependency `@open-spaced-repetition/srs-kit` 1.0.1, BSD-3-Clause.
  Both credited in the app's licences list. No Anki code (AGPL).
- Words: each chapter's `unit_vocab` (course order, already credited sources). Per chapter: German 144-249,
  French 32-178, Japanese 41.
- Audio: the packs have **no per-word recordings**. French has 95 vocabulary recordings, but each is a whole topic
  list (~30 s); German and Japanese have none. So the card's Listen button uses the phone's own offline voice
  (iOS AVSpeechSynthesizer, Android TextToSpeech), added to the existing audio module (IBetoAudio), not a new one.
  Not course content, so SOURCES.md is unaffected.

## Design
1. `src/cards.ts` (new owner of the concept; nothing in the repo does spaced repetition):
   - `starterWords(db, unit, n=10)`: the chapter's words in course order, skipping templates (`...`, `…`, `/`),
     entries longer than 4 words, duplicates (casefold), and words already a card from an earlier chapter.
   - Card key `lang|target`; stored: unit, target, gloss, FSRS card fields (dates as ISO strings).
   - `rate(card, rating, now)` via ts-fsrs (default parameters, retention 0.9, fuzz on); `dueCards`, `dueCount`.
   - `normalizeCards(raw)` drops malformed entries (same pattern as settings).
   - Chapter words "learned" = each starter card answered Good or Easy at least once.
2. Storage: `cards.json` next to `settings.json`, written with the same atomic write (the writer in
   `settings.ts` is made generic and shared, not copied).
3. UI (`src/WordsView.tsx`): a card shows the word (big) and Listen; tap shows the meaning; then
   Again / Hard / Good / Easy, each with the next interval ("1 min", "10 min", "3 days"). A session = due reviews
   of that course first, then the chapter's new starter cards. End screen: "10 words learned. Next: lesson".
4. Entry points:
   - Chat lesson bar: a **Words** chip (shows the due count) for the open chapter.
   - Starting a chapter whose words are not learned yet: the app's message suggests the words first, with a
     "Learn the 10 words" button. Soft gate: the lesson is not locked (a learner who knows the words can skip).
   - French lesson path: a "Words" row at the top of the chapter's steps.
   - Chat list: "N words to review" under the course's name when cards are due (refreshed on focus and after
     a session).
5. Not in this build: Export to Anki (.apkg), typing the answer, reverse cards (meaning -> word).

## Tests
- jest: every chapter of de/fr/ja yields 10 starter words with no templates and no duplicates; ratings move
  `due` the right way (Again: minutes, Good on a review card: days); store round-trip and malformed input;
  due count; planted defect caught.
- Devices: iPhone (Espinosa phone) and Android emulator: open a chapter, learn 10 words, see the review count
  on the chat row, Listen speaks; screenshots in `~/ibeto-data/flashcards-1/`.

## Results (2026-12-17)
- Built as planned. jest 4030/4030 (38 new in `__tests__/cards.test.ts`; planted defects caught: a second
  ts-fsrs import, a due count mixing courses, long phrases let through), tsc and eslint clean.
- Android emulator, clean install, `scripts/phone/android_words_test.py`: Chapitre 01 opens its 10 words first
  (Monsieur … À demain.), intervals on a new card Again 1 min / Hard 6 min / Good 10 min / Easy 6 days, Again is
  asked again last, then "Start the lesson" opens the lesson path; a word left on Again is "1 word to review" on the
  chat row a minute later, kept after a relaunch, counted on the Words button, and is the card reviewed.
  Screenshots `~/ibeto-data/flashcards-1/android/`. The spoken word was not heard (emulator, no audio check).
- iPhone (user's hands-on check): French Chapitre 00 and German Kapitel 1 cards shown with their intervals; Listen
  speaks the word (user: "sound works perfectly"). The German/French phone banks were not re-run for this build.
