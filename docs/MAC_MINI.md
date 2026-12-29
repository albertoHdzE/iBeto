# Continue iBeto on the Mac mini

Written 2026-12-29 on the Mac Studio (M3 Ultra, 96 GB). This is the current transfer document; `HANDOFF.md` is the older one
(first Mac mini → Mac Studio) and is kept for its history.

## 1. Clone and set up

```bash
brew install uv node cmake poppler ffmpeg gh
gh auth login
git clone https://github.com/albertoHdzE/iBeto.git && cd iBeto
git switch feature/pdf-chat-talk      # the newest work; main does not have it yet
uv sync                               # Python 3.12 and the exact library versions of uv.lock
uv run pytest -q                      # tests that need files outside git skip themselves
./scripts/setup_pdf.sh                # PDF chat: builds llama.cpp's server, downloads three models (3.4 GB)
./scripts/ibeto --pdf FILE --web --voice
```

The first `--voice` start also downloads Whisper and the voices. The plain chat (`./scripts/ibeto`) needs LM Studio with a model;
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

## 4. Where the work stands

- **`main`** (cda6bd5): the phone app with its courses, and PDF chat with hands-free talk, interruption and the Charlotte voice (PR 1, 2, 3).
- **`feature/pdf-chat-talk`**: the first step from "reading" to "a talk". iBeto notices whether one asks the paper, speaks to iBeto, or tells
  something of one's own. Not merged, no independent review, not tried with a real voice.
  Results and weak points: end of `docs/research/pdf_chat_computer_plan_2026-12-22.md`.
- All other branches are older; their work is in `main`, except `s4-a2-baseline`, an experiment that is never merged.

Next for PDF chat: the user tries this step with a real voice; then an independent review and a pull request; then the rest of the talk
("mm-hm", "OK, go ahead", spoken style, tone) or the internet search. Which of these two comes first is the user's decision and is open.
The frozen questions have never been run and can be spent only once.

Next for the app (plan of 2026-12-19, `docs/research/handoff_2026-12-18b.md`): the courses stay as they are, then a check of every course on a
real phone and an Android run, then a release. After that: Japanese writing, voice, images (`docs/research/roadmap_2026-12-17.md`).

## 5. Rules that a new session must know

- Commits carry the user's name only, without a Claude co-author line.
- Teaching content only from sources in `docs/content/SOURCES.md` (`CLAUDE.md`).
- The app must make people remember and produce: no translation in view by default, a hint counts as a miss, spaced review.
- PDF chat: Claude tests the questions, not the user; no loss of answer quality for speed. "Capacidad de trabajo" is wrong for working memory
  capacity; right is "capacidad de memoria de trabajo".
- An independent review by a fresh instance comes before "done"; ask the user before starting one.
- The project is open and may be public, but never keys or passwords.

## 6. Two computers, one project

`git pull` before starting, commit and `git push` before leaving. Work on a branch on one computer at a time.
On the Studio this branch lives in `.claude/worktrees/pdf-natural`; its main folder holds old drafts of 14 December that later versions replaced.
