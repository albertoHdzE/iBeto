# Continue iBeto on the Mac mini

Written 2026-12-29 on the Mac Studio (M3 Ultra, 96 GB). This page is the setup. Where the work stands, how we work and what comes next is in
[CONTINUE.md](CONTINUE.md). `HANDOFF.md` is the older move (first Mac mini → Mac Studio), kept for its history.

## 1. Clone and set up

```bash
brew install uv node cmake poppler ffmpeg gh
gh auth login
git clone -b mac-mini https://github.com/albertoHdzE/iBeto.git && cd iBeto      # the mini's own branch
uv sync                               # Python 3.12 and the exact library versions of uv.lock
uv run pytest -q                      # tests that need files outside git skip themselves
```

Only to try PDF chat with typed questions:

```bash
./scripts/setup_pdf.sh                # builds llama.cpp's server, downloads three models (3.4 GB)
./scripts/ibeto --pdf FILE
```

The plain chat (`./scripts/ibeto`) needs LM Studio with a model;
`./scripts/setup.sh` checks that.

**Memory: the mini is an M2 with 8 GB.** Measured on the Studio on 2026-12-29, one run, the garden-path paper open, one question asked:

| part of PDF chat | memory |
|---|---|
| typed questions: three model servers and the program (model files counted) | about 5 GB |
| Whisper large-v3-turbo on the GPU, on top | about 2.6 GB |
| the voices, Charlotte and Zonos, on top | about 4.7 GB |
| all with voice | about 12 GB |

- **With voice it does not fit** as it is. Work on the voice stays on the Studio, or needs a smaller Whisper and one voice first.
- **Typed questions may just fit**, with LM Studio, browser and Xcode closed. Not tried on the mini.
- The default chat model, `gemma-4-12b-it-mlx`, is too large. `google/gemma-3-4b` ran on this mini before (`HANDOFF.md`, section 4); choose it
  with `/model` in the chat. It invents meanings, so do not judge the tutor by it.
- Good work for the mini: the courses, the phone app, the code and its tests, documents. No large model is needed for these.

## 2. What is not in git

| what | needed for | how to get it |
|---|---|---|
| `.env` | Telegram only | copy it by hand between the two Macs; never commit it, the repository is public |
| `~/ibeto-data/raw` (1.7 GB) | rebuilding courses and packs | copy, or the `fetch` command of each importer (`docs/content/PACKS.md`) |
| `~/ibeto-data/packs/de.pack.sqlite`, `de.pack.v2f2aux5t1.sqlite` (150 MB each) | German pack work; the second is release `pack-de-v2` | copy |
| `~/ibeto-data/sets`, `sft` (7 MB) | some German scripts and tests | copy |
| `~/ibeto-data/pdfchat/{pdfs,frozen,frozen2,out,spoken,text}` (about 80 MB) | PDF chat measurements, earlier answers and marks | copy |
| `~/ibeto-data/ft`, `models` (37 GB) | the fine-tuning of November | leave on the Studio |

The finished courses (English, Spanish, French, Japanese) are inside the repository; the app downloads the German pack itself.
To copy, with Remote Login on in the Studio's Sharing settings, run on the mini:

```bash
S=USER@STUDIO.local      # the Studio's user and name
mkdir -p ~/ibeto-data/packs ~/ibeto-data/pdfchat
rsync -a --progress "$S:ibeto-data/raw" "$S:ibeto-data/sets" "$S:ibeto-data/sft" ~/ibeto-data/
rsync -a --progress "$S:ibeto-data/packs/de.pack.sqlite" "$S:ibeto-data/packs/de.pack.v2f2aux5t1.sqlite" ~/ibeto-data/packs/
for d in pdfs frozen frozen2 out spoken text; do rsync -a "$S:ibeto-data/pdfchat/$d" ~/ibeto-data/pdfchat/; done
```

## 3. The phone app (only when it is worked on)

`cd mobile && npm ci && npx jest`, then `mobile/README.md`. Building needs Xcode and CocoaPods (`cd ios && pod install`) with the same Apple
account signed in, or Android Studio with `ANDROID_HOME=$HOME/Library/Android/sdk`. Used on the Studio: Node 25.8, CocoaPods 1.17, Xcode 27.2.

## 4. Two computers, one project

| computer | work | branch |
|---|---|---|
| Mac mini | the app and its courses | `mac-mini` (from `main`) |
| Mac Studio | PDF chat with voice | `feature/pdf-chat-talk` |

`git pull` before starting, commit and `git push` before leaving. Each computer stays on its own branch; both go to `main` by pull request.
All other branches are older and their work is in `main`, except `s4-a2-baseline`, an experiment that is never merged.
