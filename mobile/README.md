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

Speed must be measured on a real phone — simulators/emulators run on the host
CPU (the iOS Simulator has no Metal offload for llama.cpp).

## Checks

```bash
npx jest && npx tsc --noEmit && npx eslint App.tsx src __tests__ scripts
```
