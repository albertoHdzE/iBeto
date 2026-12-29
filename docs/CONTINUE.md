# Continue iBeto from here

For the Claude that takes over on the Mac mini. Written on 2026-12-29 by the Claude that worked on the Mac Studio, from the recorded decisions
of 27 November to 29 December, the code and the handoffs. You have no memory of these weeks and the Studio's memory tool (`recall`) is not
on the mini. **This file replaces it.** Read it to the end, then do section 1. Do not ask the user to explain the project again.

## 1. Do this first

1. `git status -sb`: you should be on branch `mac-mini`, level with origin. If something is not set up, follow `docs/MAC_MINI.md`.
2. `uv run pytest -q`. On a clean clone nothing fails; the skips are tests that need files outside git.
3. Tell the user in three or four sentences where we are and what you start with. Then start section 6 without waiting, unless they say otherwise.

## 2. The user, and how to talk with them

They own iBeto, are an expert with strong ideas of their own, and write in English as a second language. They learn German, French, Japanese and Arabic.

- British English, short sentences, common words. Answer first. Begin from their idea, in their words, and say what is true, partly true or false.
- One small example with real things in it. One new idea at a time. Explain a technical word before using it; no labels from our files.
- If they did not understand, the explanation failed: say it another way. A number comes with what it means.
- Honest above all: what is proven, what is only a sign, what was not tested. They check claims.
- They gave you ownership (2026-12-13): decide and go on, then report. They test what only a person can judge (does it feel like a talk?); you test the rest.

| do without asking | ask first |
|---|---|
| commit; push the branch `mac-mini` | merge to `main`, publish a release or a pack |
| build the app and install it on their iPhone, then say what to try | post anything outside (issues, messages), spend money |
| choose the next technical step inside the agreed plan | start an independent review by a fresh agent; change the plan's order |

**Commits carry the user's name only.** No Claude co-author line, no "Generated with". Never commit keys, passwords or `.env`: the repository is public.

## 3. Why iBeto exists

After about 1000 days in a row of Duolingo the user still cannot hold a simple conversation. The meaning is always on screen, so nothing forces
one to remember or to produce. So every feature is judged by one rule: **if the learner can pass without recalling or producing, it is a defect.**
No translation in view by default; help only at first contact; a hint counts as a miss; spaced review; the learner writes and talks.

The app shows the name **Beto**; project, folder and bundle ids stay iBeto. Beto behaves like a person, not a textbook: it greets, sends one short
message at a time after a small pause, never judges a "hello" back, teaches a little and then lets the learner act, and remembers the shared plan.
A course is for one target language and for speakers of any language; never plan "X speakers learning Y". The reply language is a setting.

## 4. What the experiments taught us (do not repeat them)

- **The app decides right and wrong, never the model.** Quiz answers are checked by code, letter by letter. The phone model (Granite 4.0 H Micro, 1.9 GB)
  accepts false claims and corrects sentences that are right.
- A fact placed in the prompt helps but is often ignored. So the app writes some answers itself (German auxiliary check, chapter questions, "how do I say").
- Fine-tuning Granite in November gave no gain: -0.015, 95 % interval -0.111 to +0.081. It copied its training patterns where they did not fit.
- Longer instructions do not cure invented grammar reasons.
- In the last scored phone run (15 December, build 3, one run, marked by Claude) 3 of 7 German and 3 of 6 French free replies were good. Free chat is the weak part.
- A question set that was used to choose something is spent: it cannot also prove the result.

Reports: `docs/research/on-device-models.md`, `llm-finetuning/IMPLEMENTATION_REPORT.md`.

## 5. Where the app stands

Last release 0.4.0, build 10 (17 December). English and Spanish were added after it and are in `main`, not in a release.

| course | in the app | free chat | seen on the user's iPhone |
|---|---|---|---|
| German (Deutsch im Blick) | downloaded, release `pack-de-v2` | yes, with dictionary | yes |
| French (Français interactif, chapters 0-13) | built in, 14 units | practice | yes |
| Japanese (JPN101, hiragana starter) | built in, 1 unit, preview | no | installed; its lessons were checked only on simulator and emulator |
| English (Let's Learn English, Level 1 and Level 2 lessons 1-14) | built in, 66 units, preview | practice | in part; Level 2 not confirmed |
| Spanish (Trayectos Vol. 1) | built in, 31 units | no | yes, 20 December, but not its recordings |

**The user's plan (19 December):** keep the courses as they are (English is frozen) → check every course on a real device, plus Android → release.
After the release: **first** "the model understands, the code answers" (below) → Japanese writing (kana, then kanji) → voice → images. Reasons and later ideas: `docs/research/roadmap_2026-12-17.md`.

## 6. Your work on the mini: every course checked, then the release

The user agreed on 29 December that the mini takes the app and its courses and the Studio keeps the PDF voice.

1. **Done 2026-12-29** (see section 11). **Teach the screen checks English and Spanish.** `scripts/phone/course_plan.py`, `COURSE_IDS` in `scripts/phone/android_ui.py` and
   `android_practice_test.py` know only German, French and Japanese. Add `en` and `es` to these owners; do not write new drivers. Mind that 18 of the
   31 Spanish units have no word list, that three have no quiz, and that Spanish has no free chat. No phone is needed for this step.
2. **Done 2026-12-29: `docs/research/device_checks_2026-12-29.md`.** **Write the check list before running it:** for each course what is opened, typed and expected, and what counts as a failure.
3. **Run it.** Android: a real phone if the user has one; the emulator will be tight in 8 GB. iPhone: ask which Mac it is connected to. If building on
   the mini is too heavy, the user can build on the Studio.
4. **Recordings of every course on the unlocked iPhone.** They never play through iPhone Mirroring, so nobody has heard the Spanish ones in the app.
   The user's ears are needed here.
5. Fix, repeat the failed checks, then propose the independent review and the release to the user.

Small things seen on the way: `mobile/README.md` still describes the French pilot and leaves out English and Spanish; English is marked "preview".

## 7. PDF chat: the Studio's work, so that you can talk about it

`ibeto --pdf FILE --web --voice`: one opens a PDF, asks out loud and hears an answer taken from the document only. `main` has hands-free talk,
interruption, and "Charlotte", the British voice the user chose. The page numbers come from the search, never from the model.
On the development questions it gets 30 of 32 right and declines all 13 that the document cannot answer.

The user's verdict: natural, but "like reading, not a talk at all". They want small laughs, "hum hum" while they speak for long, "ok, ok, go ahead" when
both speak at once. The first step is built on branch `feature/pdf-chat-talk`: iBeto notices whether one asks the paper, speaks to iBeto, or tells
something of one's own. It is not reviewed, not merged, and not tried with a real voice.
With voice it needs about 12 GB: do not start that on the mini. Typed questions need about 5 GB and may just fit.

Rules: no loss of answer quality for speed. "Capacidad de trabajo" is wrong for working memory capacity; right is "capacidad de memoria de trabajo".
Two sets of frozen questions have never been run and can be used only once: do not run them, tune on them or edit them.
Details: `docs/research/pdf_chat_computer_plan_2026-12-22.md`.

## 8. How we work

- **One concept, one owner.** Find the existing owner before writing anything and enrich it; never a second copy. `tests/test_pack_owners.py` guards this.
- **Teaching content** only from sources in `docs/content/SOURCES.md`, open licences only (no NC, no ND). Commercial books are for reference.
  Register a source before using it. How to add a course: `docs/content/ADD_A_COURSE.md`.
- **A check must be able to fail.** Plant a defect and see it caught. Read the real answers and screens, not only the score.
- **Numbers:** say how many cases, how many runs and who marked them. Write the pass rule before the run.
- **"Done" needs an independent review:** a fresh agent gets the files and the claims, not your reasons. Confirm each finding by running it.
- Keep it simple, one step at a time, and the project must run after each commit.
- One batch per session. At about 60 % of the context: commit, update section 11, push.

## 9. Traps already paid for

- A free Apple account signs the app for 7 days; the last profile ended on 27 December. The app on the iPhone must be built again, and the user must
  sign in to Xcode and trust it on the phone (Settings, VPN & Device Management). Installing over the old app keeps its data; deleting it does not.
- `npx react-native run-ios --mode Release --device "Espinosa phone" --extra-params -allowProvisioningUpdates` (from `mobile`).
- iPhone Mirroring (`scripts/phone/iphone_mirror.py`): the phone must be locked. After typing, the first tap only wakes the window. The picture can
  be old: reopen Mirroring. It types with the Mac's keyboard, so it cannot show faults of the phone's own keyboard.
- `scripts/phone_selftest.sh` fails on the first wrong answer; do not put it in a retry loop.
- Android: `ANDROID_HOME=$HOME/Library/Android/sdk ./gradlew assembleRelease` in `mobile/android`; `adb` is in `$ANDROID_HOME/platform-tools`. A German pack
  pushed to the emulator by hand is not picked up after a clean install; let the app download it.
- The built-in packs must rebuild byte for byte (`python -m ibeto.packs.bundled`; needs `~/ibeto-data/raw` and ffmpeg 8.1.1). Never edit a pack by hand.
- A restart empties `/tmp`: long logs go to `~/ibeto-data`. Hugging Face downloads that hang: `HF_HUB_DISABLE_XET=1`.
- 8 GB: one heavy thing at a time (Xcode, or an emulator, or a model).

## 10. Open, for the user to decide

- PDF chat: the rest of the talk first, or internet search first?
- The prompt still says "You are iBeto" while the app says Beto. Change it?
- When to file the bug found in mlx-lm (text ready: `llm-finetuning/UPSTREAM_ISSUE_mlx-lm.md`); the user would post it.

## 11. Memory from now on

Write here, one dated line each, every decision of the user, correction, or fact that cost time to find. Do it when it happens. Change what is no
longer true in the sections above. This file is edited on branch `mac-mini` only; the Studio reads it from there.

- 2026-12-29: the user moves the app work to the Mac mini (M2, 8 GB). Mini: app and courses, branch `mac-mini`. Studio: PDF voice, branch `feature/pdf-chat-talk`.
- 2026-12-29: the screen checks were stale since build 8 (17 December): "Start this chapter" opens the word cards, and the
  Quiz and Lessons buttons are gone. The path drivers now go class screen → Lesson steps; the old German quiz is out of the
  path run. `android_beta_ui.py` without `--paths` and iOS `test1FreshInstall` still use the old Quiz: rewrite before use.
- 2026-12-29: chat ids come from `mobile/assets/packs.json` (`android_ui.COURSE_IDS`, passed to iOS in the plan's `chats`).
- 2026-12-29: the mini has Xcode 27.2 and knows "Espinosa phone", but no Android SDK. The released German pack is in
  `~/ibeto-data/packs/de.pack.sqlite` (sha256 checked against `models.ts`). `npm ci` was run in `mobile`.
- 2026-12-29: iPhone build from the mini: `npx react-native run-ios --device` fails here ("No simulator available with udid
  undefined": xctrace lists the phone offline). Works: `xcodebuild -workspace IBeto.xcworkspace -scheme IBeto -configuration
  Release -destination id=00008140-001C65E23C69801C -derivedDataPath build/device -allowProvisioningUpdates build`, then
  `xcrun devicectl device install app --device 00008140-001C65E23C69801C build/device/Build/Products/Release-iphoneos/IBeto.app`.
  Installed 0.4.0 (10) from `mac-mini` on 29 Dec, trusted by the user: the profile ends about 5 January. CocoaPods 1.17 via brew.
- 2026-12-29: iOS simulator run A passed (11 chapters, all courses); details in `docs/research/device_checks_2026-12-29.md`.
  The mini needed the iOS 27.2 simulator (`xcodebuild -downloadPlatform iOS`, 8.3 GB); there is no "iPhone 17", use
  `--device-type "iPhone 17 Pro"`.
- 2026-12-29: user on the iPhone: "How you say hello in Spanish?" got "chat not available" although Beto's hello invites
  that question and the course has ¡Hola!. The helper verb is now optional in `howSay.ts` ("how you/I say X"); jest test
  with the user's words failed before the fix.
- 2026-12-29, the user's decision: no more case-by-case patterns for what a learner means. Right after the release: the
  phone model only reads the message and returns the phrase asked about (or "not that kind of question"); the code looks
  it up in the course and answers, or says the course does not have it; the model never writes the answer. Before
  building: about 50 real learner wordings in several languages, written before any run; pass rule set first (beats the
  pattern list in `howSay.ts`, never turns an ordinary message into a lookup); measure the wait on the phone.
- 2026-12-29: user on the iPhone: "How you say my house is beautiful in Spanish?" got "free chat not available". A course
  without chat now says the course does not have «X» yet and Beto won't make it up (route `say:none`, 5 reply languages,
  `SayStrings.missing`); ordinary messages still get the notice. Test failed before, passes after; jest 4179.
