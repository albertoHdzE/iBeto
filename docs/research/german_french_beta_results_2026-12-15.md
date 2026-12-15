# German and French phone beta — results (2026-12-15)

Assignment: `docs/research/german_french_beta_plan.md`. Evidence (transcripts, screenshots, logs):
`~/ibeto-data/beta-de-fr-1/` on the build Mac (not committed).

## Build

| | |
|---|---|
| Build commit | `31777fcc868ee8f9ece1d1def9bf5f5ea1e017cf` (branch `beta/de-fr-1`, clean tree at build) |
| iPhone | `app.ibeto.tutor` 1.0 (2), team N8P26XYP8H, Release, installed over 1.0 (1) with `devicectl device install app`; model, packs and data container kept |
| Android | `com.ibeto` 1.0 (versionCode 2), Release APK sha256 `89e7e215…` (rebuilt from the commit: byte-identical to the tested APK) |
| Packs | German v2 `2eb6c07b…` (download, verified by SHA-256); French pilot `62a5e1c4…` (bundled; rebuilt byte-identically from source `c9be3d51…` by `python -m ibeto.packs.bundled`) |

## Checks on the Mac

Jest 3,859 passed (Dec 15 baseline 3,848; +11 pack-install tests), pytest 110 passed (baseline 108; +2), TypeScript
and ESLint clean, `git diff --check` clean. Ruff: one pre-existing E731 in `scripts/bench_models.py` (untouched).
Plants: removing the download checksum check or the `.old` restore fails 2 pack-install tests.

## Simulator and emulator

| Check | Device | Result |
|---|---|---|
| Clean first launch: French installed from the app bundle, no developer step | iOS sim (iPhone 17, iOS 27.2, erased) | pass: `fr.pack.sqlite` = `62a5e1c4…` |
| German v1 installed → update offered, settings kept | iOS sim | pass (screenshot `sim_final/02_v1_offered.png`) |
| Interrupted update, 4 file states (cut-off download; killed after moving v1 aside with verified / partial `.part`; killed after install) | iOS sim | 4/4 pass: one complete pack (v1 or v2 as designed), no leftovers, settings unchanged |
| `offline_course` / `french_course` | iOS sim | pass, runIds `004db298-9920-4db7-9262-3c767740d938`, `5c819f48-306c-443a-9e2b-0789a3497edf` |
| Clean install, first launch, French quiz offline (airplane mode), German pack downloaded in the app, German quiz offline, switch, relaunch (`android_beta_ui.py`) | Pixel 8 emulator | pass (French fi-01 and German dib-01: one right, one wrong answer typed in the UI) |
| German v1 → in-app update to v2, reply language kept, not offered again | Pixel 8 emulator | pass |
| Switch, relaunch, switch while the model writes (`android_switch_test.py --during-reply`) | Pixel 8 emulator | pass; crash buffer 0 lines |

Limits: the installed Xcode has no Simulator GUI, so iOS simulator checks are file-level and self-test runs, not
taps. Android v1 was placed in the app's external dir (a Release build's private dir is not writable by adb). The
emulator uses injected taps.

## iPhone 16 Pro Max (build 1.0 (2))

| Script | runId | Identity | Course checks (code) | Model replies, automated `expect` | Model replies vs `criterion` (AI-assistant reading) |
|---|---|---|---|---|---|
| `beta_de` | `43EB2ED4-B0FF-4318-9F50-3749F982200B` | pack `2eb6c07b…`, prompts = source, model 1,942,564,064 B | 36/36 | 6/7 (`de-model-article-haus-en`: reply says "das" and "Das Haus", not the literal "das Haus") | 4/7 |
| `beta_fr` | `E9859448-641D-4AD6-B3DB-6D58681BAFCE` | pack `62a5e1c4…`, prompts = source, model on device | 9/9 | 6/6 | 3/6 |

Known model errors against the frozen criteria (the Dec 14 banks, sha256 unchanged):

| id | grade | reason |
|---|---|---|
| de-model-modals-en | FAIL | no "infinitive at the end of the clause"; no example |
| de-model-imperative-en | FAIL | example "Du kommst in mein Haus." keeps pronoun and -st; no ihr or Sie form |
| de-model-modals-es | FAIL | German forms mislabelled (wir mochten "we like", du möchtest "you like"); English glosses in the Spanish reply |
| fr-model-subjunctive-es | FAIL | explains the Spanish subjunctive and says French has none like it (false); does not decline |
| fr-model-calendar-en | FAIL (borderline) | "calendrier" without le |
| fr-model-days-en | FAIL | English now (Dec 14: French), but no day name practised |

The other German (article-haus, translate, hello, correct-sentence-es) and French (greeting-es, good-evening-es,
correction-en) replies meet their criterion. Model grades are one run, by an AI assistant, pending a native speaker.
Free conversation is labelled experimental in the app; the model was not changed for this beta.

Not tested on the iPhone: the UI itself (iPhone Mirroring refuses an unlocked phone in use); the self-test drives
`turn()` as the screen does. The phone was left on the ordinary learner screen with both packs installed and no
self-test input.

## Follow-up: screen-level UI checks (same day)

The two gaps above were closed after the user made iPhone Mirroring available. The app under test is unchanged
(iPhone: 1.0 (2) from `31777fc`) for the checks below until build 3, which fixes the bug they found.

**iPhone 16 Pro Max, through iPhone Mirroring** (synthetic clicks and typing on the mirrored screen; screenshots in
`mirror/`):

| Step | Result |
|---|---|
| Header link opens the course picker: German (German pack v2 · 10 chapters · 1843 words) and French (French pilot pack · 3 lessons · 66 words) | pass |
| German Kapitel 1 → Start this lesson → Quiz: "Pädagogik" → "Right!"; "Englisch" for "German" → "Not quite. The course says: Deutsch" | pass |
| Switch to French: reply language stays English; Salutations quiz: "Pas mal, merci." right, "Au revoir" → "Not quite. The course says: À bientôt.", "Quiz over: 1 of 2 right." | pass |
| Free conversation, French: "How do I say good evening in French?" → "bonsoir", with the pilot note that the reply was not checked against a French course | pass (correct) |
| Switch French → German while the model is writing a long reply (Stop shown) | pass: new German chat, Send ready, no restart, nothing of the old reply carried over |
| Free conversation, German: "How do you say I'm hungry in German?" → "Ich habe Hunger" | pass (correct) |
| Relaunch (`devicectl … --terminate-existing`) | pass: German, English, German pack v2 |
| Crash logs on the phone | no iBeto report from Dec 15 (the last is Dec 14, build 1) |

**iOS simulator, XCUITest** (new target `IBetoUITests`, runner `scripts/phone/ios_beta_ui.py`; a new iPhone 17
simulator, iOS 27.2, created for the run and deleted after it; Release build):

| Test | Result |
|---|---|
| `test1FreshInstall`: clean install; German offered for download; picker lists French (3 lessons · 66 words · offline) and German (not installed yet); French Salutations quiz one right, one wrong, "Quiz over: 1 of 2 right."; German pack downloaded in the app; Kapitel 1 quiz one right, one wrong; relaunch keeps the lesson; switch, relaunch, switch back; experimental label shown | pass |
| `test2UpdateFromV1`: German v1 laid out → "Update to the German pack v2" and "older German pack" shown; reply language set to Español; update downloaded in the app; after relaunch Español kept, v2 shown, update not offered again | pass |

**Bug found and fixed (build 3):** on the simulator the German quiz asked "Where do you come from? (informal)";
the course answer "Woher kommst du?" ends in "?", and the German quiz sent every message ending in "?" to the AI
tutor, so the right answer could not be given (with no model: "The AI tutor is not ready…"). 32 of the 1,702 German
quiz items have a question as their answer; the French pilot already had the rule (a '?' message is an answer when
it is not wrong or the item is itself a question). Fix: one rule for both courses (`answersQuiz` in
`mobile/src/tutor.ts`), with a Jest test that fails on the old rule. Version 1.0, build 3 on both platforms.

### Build 3 (`1dc57a6210acfc0ab103fee7f4d5abde89b06501`, clean tree at build)

| | |
|---|---|
| Mac checks | Jest 3,860 passed (+1: the quiz '?' test), pytest 110, TypeScript and ESLint clean, `git diff --check` clean |
| iOS simulator | `ios_beta_ui.py`, both XCUITests pass on build 3 (new simulator, deleted after the run) |
| Android emulator | `com.ibeto` versionCode 3, APK sha256 `eb425778…`: `android_beta_ui.py` pass (French fi-01 and German dib-01 offline, one right and one wrong each; download; switch; relaunch); `--v1` update pass. Crash buffer: no iBeto entry (one emulator Bluetooth-service abort). Switching during a reply was not re-run (the change does not touch it; pass on build 2) |
| iPhone | `app.ibeto.tutor` 1.0 (3), team N8P26XYP8H, `main.jsbundle` `59871e6c…`, installed over 1.0 (2) with `devicectl device install app`; model, packs and settings kept |
| iPhone `beta_de` | runId `1FF22308-110D-4DB6-9D51-698A55E64D4A`, 80/80 steps, pack `2eb6c07b…`, model 1,942,564,064 B on device; code 36/36; model `expect` 4/7 (checker stops at step 73: `**` in a reply); criterion 3/7 |
| iPhone `beta_fr` | runId `38223D83-E96B-467C-A382-C10C6BBEA853`, 31/31 steps, checker passed, pack `62a5e1c4…`; code 9/9; model `expect` 6/6; criterion 3/6 |
| iPhone screen | German Kapitel 1 quiz: "Freitag?" (with '?') → "Right! Freitag" (build 2 sent it to the tutor) |

Model grades for build 3 (one run each, AI-assistant reading, same model and prompts as build 2, so the
differences from build 2 are run-to-run variation): German pass article-haus, hello, correct-sentence-es; fail
modals-en (no "infinitive at the end", no example), imperative-en (examples keep the pronoun and -st), translate-en
(right sentence, but calls sehen a modal and den/Professor neuter), modals-es (names no German modal verb). French
pass greeting-es, good-evening-es, correction-en; fail subjunctive-es (explains the Spanish subjunctive),
calendar-en (no le, borderline), days-en (no day name practised).

Findings from the screen checks (not fixed in this beta):

- The lesson message doubles the punctuation when a title ends in "!": "Lesson: Kapitel 1: Willkommen in
  Würzburg!." (`courseStrings.ts` `lessonStarted`).
- The course picker has no Close button on iOS; leaving it without switching means tapping the current course.
- Wording differs: the picker says "3 lessons", the switch notice says "3 chapters".

Still not covered: airplane mode on the iPhone (iPhone Mirroring needs the connection) and on the simulator (it
shares the Mac's network). The Android emulator run covers the offline quizzes.
