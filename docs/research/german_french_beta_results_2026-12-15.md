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
