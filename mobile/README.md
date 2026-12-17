# iBeto mobile — offline language tutor

React Native (iOS + Android) app that runs the tutor **fully on-device** via
llama.cpp ([`llama.rn`](https://github.com/mybigday/llama.rn)). An installed
course opens without loading or downloading the AI model. The model is a
separate one-time download for open-ended conversation.

| Installed course | Learning features |
|---|---|
| German | Chapter vocabulary, local grammar reader, quizzes, dictionary-grounded chat and selected grammar answers taken from the course. General questions about the dative, accusative and Perfekt formation have fixed explanations and an example-specific “why?” follow-up. |
| French pilot (built in) | Three beginner vocabulary lessons, 66 course entries, local quizzes and model-based conversation practice. The French pack has no grammar notes or dictionary. |

The app is laid out like a messaging app, with three tabs at the bottom:
**Chats** (one chat per course language: German, French, the Japanese
preview), **Courses** (every course, its chapters and progress) and
**Profile** (reply language, AI model, language packs, credits). Each chat has
its own conversation, chapter and quiz; its **Lessons** button opens that
course's material. The French course ships inside the app and is installed on
first launch; the German pack is a one-time download offered in the German
chat, its course card and Profile. The reply language (English, Spanish,
French, Italian or Portuguese) is chosen in Profile, independently of the
course. Opening another course's chat keeps each chat's chapter (back when it
is reopened); a reply still being written in the chat left is stopped.
Relaunching restores the chapters, progress and reply language (conversations
are not yet kept across launches). The readings and vocabulary glosses retain the source languages.

- Model catalog: `src/models.ts` — the exact GGUF files benchmarked in
  `../docs/research/on-device-models.md` (default: Granite 4.0 H Micro Q4_K_M, 1.9 GB).
- System prompt: generated from the single owner `../ibeto/prompts/assistant.md`
  by `scripts/sync-prompt.js` (runs on `npm install` / `npm start`);
  `__tests__/prompt.test.ts` fails if they drift.
- Thinking is forced off (`enable_thinking: false`), as on the desktop.

## Run

```bash
npm install
npm start                      # Metro
npm run android                # emulator or device (ANDROID_HOME, JAVA_HOME set)
cd ios && pod install && cd .. && npm run ios
```

Dev shortcut (Android emulator): skip the 1.9 GB in-app download by pushing the
local file into the app sandbox:

```bash
adb push <file>.gguf /data/local/tmp/ && \
adb shell "run-as com.ibeto mkdir -p files/models && run-as com.ibeto cp /data/local/tmp/<file>.gguf files/models/"
```

### Language pack (verified facts)

The German tutor retrieves dictionary and course material from the installed
SQLite pack. See `docs/content/PACKS.md` for its build and `docs/content/SOURCES.md`
for source credits. Open-ended model replies can introduce errors or drift
from the selected reply language.
Without it the app still works, ungrounded ("German pack not installed" in
Profile and a "Get the German pack" link that downloads the release asset `pack-de-v2`).
The download goes to `de.pack.sqlite.part` and replaces the installed pack only
after its size and SHA-256 match `src/models.ts`. An installed older pack (e.g.
`pack-de-v1`, same size, other checksum) is detected on launch and an update is
offered; it keeps the settings, and a replacement interrupted at any point is
finished or undone on the next launch (`src/packStore.ts`).
To install a locally built pack by hand instead:

```bash
P=~/ibeto-data/packs/de.pack.sqlite
# Android (any build): app-specific external dir
adb shell mkdir -p /sdcard/Android/data/com.ibeto/files/packs && \
adb push $P /sdcard/Android/data/com.ibeto/files/packs/
# iOS simulator
cp $P "$(xcrun simctl get_app_container booted app.ibeto.tutor data)/Documents/packs/"
# iPhone
xcrun devicectl device copy to --device <UDID> --domain-type appDataContainer \
  --domain-identifier app.ibeto.tutor --source $P --destination Documents/packs/de.pack.sqlite
```

`src/pack.ts` is a port of `ibeto/packs/lookup.py`; `__tests__/pack.test.ts` replays
the golden file Python generates (`tests/test_packs.py`), so the two cannot drift.

Speed must be measured on a real phone — simulators/emulators run on the host
CPU (the iOS Simulator has no Metal offload for llama.cpp).

### The French pilot pack (bundled)

`assets/packs/fr.pack.sqlite` is an app resource on both platforms (Xcode
Resources phase; Android `assets.srcDirs`). On launch the app copies it to
`Documents/packs/` unless the installed file already has the SHA-256 in
`assets/packs.json`; no developer step is needed. The importer selects
bilingual vocabulary from the CC BY 3.0 chapter page and records the source
revision by SHA-256 and the credits inside the database. Rebuild and compare
from the repository root (byte-identical; `--write` replaces the shipped file):

```bash
.venv/bin/python -m ibeto.packs.bundled
```

Public distribution of another pack requires the source registration and
native-speaker review described in the content register.

### Device regression checks

From the repository root, run the same script on the simulator and wired phone.
A script with `courseOnly` exercises the course without invoking the model.
Each run has a unique ID. The checker (`scripts/phone/check_transcript.py`)
rejects a transcript from another run, a pack other than the expected one,
prompts that differ from `ibeto/prompts/`, and a model file of the wrong size.
It then checks expected routes, reply text, quiz answers and readings, reading
the app's replies only.

```bash
python3 scripts/phone/simulator_selftest.py <simulator-id> scripts/phone/offline_course.json /tmp/de-sim.json
python3 scripts/phone/simulator_selftest.py <simulator-id> scripts/phone/french_course.json /tmp/fr-sim.json
bash scripts/phone_selftest.sh scripts/phone/offline_course.json /tmp/de-phone.json
bash scripts/phone_selftest.sh scripts/phone/french_course.json /tmp/fr-phone.json
```

The beta question banks give every question a stable ID and its pass criteria
before any run (`expect` is checked by code, `criterion` guides the grader of
model replies). Regenerate them when a pack changes:

```bash
.venv/bin/python -m scripts.phone.make_beta_bank ~/ibeto-data/packs/de.pack.v2f2aux5t1.sqlite mobile/assets/packs/fr.pack.sqlite
bash scripts/phone_selftest.sh scripts/phone/beta_de.json /tmp/beta-de.json
bash scripts/phone_selftest.sh scripts/phone/beta_fr.json /tmp/beta-fr.json
```

UI checks drive the real screens: Android through adb, the iPhone through
macOS iPhone Mirroring (the phone must be locked for Mirroring to connect).

```bash
python3 scripts/phone/android_switch_test.py --serial emulator-5554 --during-reply
python3 scripts/phone/iphone_mirror.py shot /tmp/iphone.png   # also: tap X Y, type TEXT, clear
```

## Checks

```bash
npx jest && npx tsc --noEmit && npx eslint App.tsx src __tests__ scripts
```

## Beta install (`beta/de-fr-1`, version 1.0 build 3)

Direct install on a wired, trusted iPhone (bundle `app.ibeto.tutor`, existing
signing team); installing over an existing iBeto keeps its model, packs and
settings:

```bash
cd mobile && npm install && (cd ios && pod install)
npx react-native run-ios --mode Release --device "<device name>" --extra-params -allowProvisioningUpdates
```

Android (`com.ibeto`, versionCode 6): `cd android && ./gradlew assembleRelease`,
then `adb install -r app/build/outputs/apk/release/app-release.apk`.

In the app, open a course's chat from **Chats**, then **Lessons** → a chapter →
**Start this chapter** → **Quiz**. French
is built in; German offers its pack download (0.16 GB) on first use. Lessons and
quizzes work offline and without the AI model; free conversation needs the
model and is marked experimental.

UI checks on throwaway devices (each one taps the Release app; answers come
from the packs):

```bash
# iOS: new simulator, XCUITest target IBetoUITests (no Simulator window needed)
.venv/bin/python -m scripts.phone.ios_beta_ui --de DE_V2_PACK --fr mobile/assets/packs/fr.pack.sqlite --v1 DE_V1_PACK --shots DIR
# Android: QA emulator
.venv/bin/python -m scripts.phone.android_beta_ui --apk APK --de DE_V2_PACK --fr mobile/assets/packs/fr.pack.sqlite --shots DIR
# Android: starter flashcards (clean install; French chapter words, review count on the chat row)
.venv/bin/python -m scripts.phone.android_words_test --apk APK --shots DIR
```
