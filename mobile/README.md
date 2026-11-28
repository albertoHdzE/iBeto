# iBeto mobile — offline language tutor (prototype v0)

React Native (iOS + Android) app that runs the tutor **fully on-device** via
llama.cpp ([`llama.rn`](https://github.com/mybigday/llama.rn)). The model is
downloaded once (size-verified), then everything works with no internet.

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

The tutor grounds each reply in the German pack (dictionary + Deutsch im Blick +
Grimm Grammar; build: `docs/content/PACKS.md`, sources: `docs/content/SOURCES.md`).
Without it the app still works, ungrounded (header: "no language pack" and a
"Get the German pack" link that downloads the release asset `pack-de-v1`, size-checked).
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

## Checks

```bash
npx jest && npx tsc --noEmit && npx eslint App.tsx src __tests__ scripts
```
