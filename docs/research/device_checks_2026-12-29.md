# Device checks before the release: the list (29 December 2026)

Written before any run, as `CONTINUE.md` section 6 asks. Every course, on Android and on the iPhone. A check fails on the first
screen that differs from what is written here; the run stops there. Nothing is marked by a model: the screens are read by
the scripts, and by the user where only ears or a real keyboard can judge.

## A. The lesson paths (`scripts/phone/course_plan.py`)

One plan, two drivers: `android_beta_ui.py --paths` (emulator) and `ios_beta_ui.py` (simulator, `test3CoursePaths`).
For each chapter: Chapters → the chapter → Start; its word cards are closed if they open; class screen → Lesson steps.
Then each planned step is opened and, item by item, the planned answer is typed or tapped.

**Expected:** the prompt shown is the planned one; the verdict is the planned one ("Right.", "Not accepted: check the
accents.", the three Japanese refusals, "Not quite."); a finished step shows the planned score and is ticked (✓); after the
app is closed and opened again, the last chapter's finished steps are still ticked.

| course | chapter | steps (✓ = finished) | what it proves |
|---|---|---|---|
| French | 00, 07, 13 | as before (8 steps) | unchanged from the December runs |
| Japanese | JPN101 | reading ✓, vocabulary ✓, grammar ✓ | kana typed; small kana, voicing and katakana refused |
| English | Lesson 1 | reading ✓, listening ✓ (recording), speaking ✓ (self-marked), quiz ✓ | Level 1 end to end |
| English | Level 2, Lesson 14 | vocabulary (3 items), grammar ✓ (recording), writing ✓ | Level 2 opens and works |
| Spanish | 0 · A conocernos | listening ✓ (6 recordings), reading ✓, vocabulary (choices) | no word list: steps open directly |
| Spanish | 0 · Saludamos | vocabulary ✓ (recordings, ¡ ¿ and accents), quiz ✓ | "¿Que tal?" refused for accents |
| Spanish | 0 · El alfabeto | pronunciation (self), pronunciation ✓ | one of the three pronunciation chapters |
| Spanish | 2 · La familia de Mariana | reading ✓ | one of the three chapters without a quiz |
| Spanish | 3 · Expresiones con tener | vocabulary ✓, quiz ✓ | the last module; "tener frio" refused |

Android types with adb, which has no accents, ¿ or ¡: there an accented answer is typed plain and must be refused for its
accents (the plan writes that score separately, e.g. Saludamos 2 of 9 on Android, 7 of 9 on iOS). So the iPhone run is the
only one where the accented answers are typed as a learner types them.

The German quiz that the drivers used to run is gone from the app since build 8 (no Quiz button). German is checked by B.

## B. Beto leads a chapter (`scripts/phone/android_practice_test.py`, Android only)

Clean install of the Release APK; per course: hello, no lesson buttons in the header, a chapter's 10 word cards, Beto's
lead-in and the first gap one at a time; a hello back is not judged; a near miss gets its letters marked; "how do I say …?"
answered from the course, then the same gap again; the round ends with the score and the first note in pieces with buttons;
the class screen shows the plan; after a restart Beto welcomes back.

| course | chapter | hello back | asked | must hold |
|---|---|---|---|---|
| French | chapter 01 | Salut | where are you from? | Vous êtes d'où |
| Japanese | JPN101 | ok | house? | いえ |
| English | Lesson 3 (13 words) | Hi | the main meal of the day? | dinner |
| Spanish | 0 · Saludamos (29 words) | Hola | where are you from? | ¿De dónde eres? |
| German | Kapitel 1 (pack downloaded in the app) | Hallo | where are you from? | Woher kommst du? |

The two new answers were checked on the computer first (jest, `turn`): both come from the course.

## C. What only the user can check, on the unlocked iPhone

1. **Recordings, every course.** One recording per course, by ear: French chapter 00 step 4, Japanese, English Lesson 1
   step 1, Spanish Saludamos step 0 and A conocernos step 0. Pass: it plays, it is the text on screen, it stops on Stop.
   Nobody has heard the Spanish ones in the app.
2. **The phone's own keyboard.** Type with accents (é, ñ, ¿) in Spanish Saludamos and in French; kana in Japanese.
   Pass: the same verdicts as the plan.
3. **Spanish free chat is off:** asked something open, Beto says the course has no free chat, and does not invent.

## D. Known gaps in the scripts (not run, not fixed)

- `android_beta_ui.py` without `--paths` still drives the old German Quiz button: it fails until rewritten. B covers the
  clean install and the German download on Android. (iOS `test1FreshInstall` was rewritten and passes.)
- The emulator (Android) does not test the phone's keyboard; the simulator does not test the speaker.

## E. Where it can run

The mini has Xcode and knows the iPhone, but no Android SDK. Android needs the SDK and an emulator (heavy in 8 GB) or the
Studio. Results go in a new section below, with the date, the build, the device and the screens that failed.

## Results

**29 December, iOS simulator (iPhone 17 Pro, iOS 27.2), Release build from `mac-mini`, A (`test3CoursePaths`): passed.**
One run, 30 minutes, marked by the script; 83 screens saved in `~/ibeto-data/qa/ios_2026-12-29`. All 11 chapters, every
planned verdict and score as written above (read on the screens, e.g. Saludamos "¿Que tal?" → "Not accepted: check the
accents.", 7 of 9 and 10 of 12; Expresiones con tener 5 of 7 and 4 of 6), finished steps still ticked after the restart.
The first run failed on its first typed answer: the new simulator's keyboard dropped "le c" ("lommerce" → "Not quite.").
A keyboard fault, not the app's; the test now waits for the keyboard and checks the field holds what was meant before
the verdict is read. This also showed the check can fail.

**29 December, same simulator, A again on the build with the two chat fixes: passed. `test1FreshInstall`, rewritten:
passed** (clean install, all five chats, German pack downloaded in the app, Kapitel 1 opens on its words, the chapter
kept after two restarts; screens in `~/ibeto-data/qa/ios_fresh2`). The first try failed only because the chat header
reads "German class" to the test; the chapter is now read on the class screen.

**C, the user on the iPhone (29 December):** a quiz with choices works (Buenos días → 6:30 a.m., Right). Two chat faults
found and fixed (see `CONTINUE.md` section 11): "How you say hello in Spanish?" and "How you say my house is beautiful in
Spanish?" both got "free chat not available". Recordings by ear and the phone's keyboard: not yet reported.

Not yet: B (Android only: the Studio); the rest of C; `android_beta_ui.py` without `--paths` still uses the old Quiz.
