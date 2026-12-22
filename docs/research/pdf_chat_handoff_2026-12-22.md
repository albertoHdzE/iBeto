# PDF chat with voice — state on 2026-12-22

Branch `feature/pdf-chat` (from `ui/chats-look` 84dc907), worktree `.claude/worktrees/pdf-chat`. The app is untouched.
User's goal: talk about the content of a PDF, fully on the phone, sounding as close to ChatGPT's voice as possible.

## Design
Find passage (FTS5 + embeddings) → small LLM answers from it → natural TTS. The page shown comes from the index, never
from the model. All-in-one speech models are out as the PDF voice: Haru-4B's card says it is "not a reliable source of
facts"; LFM3-Audio's voice chat is English only. Out by licence: Reverb, Voxtral (CC BY-NC), Breeze (research and
non-commercial), Fish Drama 3 (own community licence, about 24 GB at 4 bits, too large for a phone).

## Measured so far on the Mac (one run each)
The 45 questions are now a DEVELOPMENT set: the prompt, the text reader, the search mode and the passage count were all
chosen on them. Answers were graded by one reader (Claude, model names visible, no second grader). Fresh questions needed.

Search, right page in top 5 (20 questions in the PDF's language / 12 in another), final text reader except Qwen3:
| | words | meaning | both |
|---|---|---|---|
| EmbeddingGemma 2 Q8 (310 MB) | 17 / 5 | 20 / 12 | 20 / 10 |
| Qwen3-Embedding 0.6B Q8 (640 MB), old text reader | 17 / 5 | 19 / 8 | 20 / 8 |

The right page is not always the right passage (en8: "both" found the chunk after the one with the number).
- Text: `pdftotext -raw` glued words ("participantsviewed72testsentences"). PDF chat now uses `pdf_page(raw=False)`;
  Apple's PDFKit reads that line correctly too. The course builders keep -raw.
- llama.cpp of March 2026 does not know EmbeddingGemma 2. Bench build: `~/ibeto-data/pdfchat/llama.cpp` (1e7cca6).
  llama.rn 0.13.0-rc.12 (in the app) and 0.13.0 list the architecture; not yet run there.

Answers right (of 32 answerable); every run below declined all 13 unanswerable questions:
| model | setting | right | wrong |
|---|---|---|---|
| Qwen3-4B Instruct 2507 Q4 (2.5 GB) | final text, meaning, 5 passages | 31 | es8 |
| same | final text, both, 8 passages | 31 | en8 |
| same | final text, meaning, 3 passages | 28 | en8 en9 es11 ni7 (right, but a wrong reason) |
| Granite 4.0 H Micro Q4 (in the app) | old text, both, 8 passages | 29 | en8 en9 es11 |
| same | final text, both, 8 passages | 28 | en1 en8 en9 es8 |
| Granite 4.2 3B Q4 | old text, both, 8 passages | 27 | en1 en8 es4 ni5 ni7 |

31/32 has an exact 95 % interval of about 84-100 %: it does not prove the 90 % bar. Qwen against Granite 4.0 rests on
a few questions, so it is not a proven difference. Style does differ: Granite still writes lists and says "passages".
"You are Beto" in the prompt made models call the PDF's author Beto; removed.

Voices (M3 Ultra; RTF below 1 = faster than speech; first audio in s; letter error = Whisper listen-back, worst language):
| engine | RTF | first audio | worst letter error |
|---|---|---|---|
| Zonos 3 Mini | 0.13-0.15 | 0.1-0.2 streamed | 0.045 ja (misreads a word) |
| Qwen3-TTS 0.6B | 0.21 | 0.1 streamed | 0.006 |
| Qwen3-TTS 1.7B | 0.21 | 0.1 streamed | 0.011 ja |
| Kitten 2 Mini (CPU) | 0.10-0.24 | 1.3-2.8 whole clip | 0.006 |
| Ming 3.0 0.5B | 0.23 | 3-3.3 whole clip | 0.023 ja |
| VoxCPM2 | 0.29 | 3.7-4.7 whole clip, 8.2 GB peak | 0.012 es |
| Supertonic 3 (CPU) | 0.15 | whole clip | 0.006 |
| Kokoro (CPU; no de/ja here) | 0.11 en, 0.12 es, 0.44 fr | whole clip | 0.012 fr |

All are clear enough, so naturalness decides.

Blind marks by the user (1-5, one clip per language and engine, one listener; en de fr es ja, mean):
Zonos 1 5 2 5 4 (3.4) | Supertonic 3 2 1 4 5 (3.0) | Kokoro 4 - 2 1 - (2.3) | Qwen 1.7B 1 1 5 1 3 (2.2) |
Qwen 0.6B 1 3 1 2 4 (2.2) | Ming 5 2 1 1 1 (2.0) | Kitten 2 2 3 1 1 (1.8) | VoxCPM2 2 1 1 1 3 (1.6).
Speaker and engine are mixed up here (one speaker each, chosen by Claude), so this only makes a shortlist.

## Measured on the iPhone 16 Pro Max (2026-12-22; no voice loaded; Qwen3-4B Q4 + EmbeddingGemma 2 Q8 together)
- Copied weights (llama.rn default): app killed while loading. `use_mmap: true, use_mlock: false`: both load (0.5 + 3.1 s)
  and 15 answers in a row work, without the extra-memory entitlement. Memory use itself was not measured.
- Search: 58 ms per chunk to index (NIST, 256 chunks: about 15 s), about 30 ms per question.
- 5 passages: first sentence complete after 8.2 s (median). Nearly all of it is reading the prompt: 192 tokens/s on the
  first answer, 105 on the last (heat). 3 passages, phone already warm: 5.8 s (2.9-11.1). Goal: 2 s. NOT met.
- The app must stay in the foreground; iOS pauses it otherwise.
- Bench app "PDF bench" (app.ibeto.pdfbench, `mobile/bench`), separate from iBeto: `scripts/phone_pdf_bench_build.sh`,
  `phone_pdf_bench.sh`, `make_phone_pdf_bench.py`; results `phone_out_*.json`. Delete it from the phone when finished.

## Files
- `ibeto/pdf/chat.py` (core, reference for a TS port), `ibeto/prompts/pdf_chat.md`, `tests/test_pdf_chat.py` (5 pass)
- `scripts/pdf_chat_questions.py` (45 questions, 13 unanswerable), `scripts/bench_pdf_chat.py` (retrieve, answer; judge
  step NOT written), `scripts/bench_voice.py` (engines), `scripts/voice_listen_back.py` (Whisper check, blind page)
- Data: `~/ibeto-data/pdfchat/pdfs` — en: MDPI J. Intell. 14:128, CC BY 4.0; es: Culturas Científicas 7(1) 241-249,
  CC BY 4.0; nist: NIST AI 600-1, US Government. GGUF models in `~/ibeto-data/pdfchat/gguf`.
- Voice env `~/ibeto-data/voice-bench/venv`; clips in `~/ibeto-data/voice-bench/out/<engine>/<lang>.wav`.
- Results: `~/ibeto-data/pdfchat/out`. Listening page: `~/ibeto-data/voice-bench/out/blind/index.html`; its key is
  `out/blind_key.json` (do not open before the marks are in; `page` makes a new order and key each time).

## Trying it by hand
PDF bench opens a question screen (`mobile/bench/Ask.tsx`) when no timed run is waiting; documents come from the Mac:
`scripts/make_phone_docs.py`, then `phone_pdf_bench.sh models docs.json`. Answers are spoken with the iPhone's own voice
(`IBetoAudio.say`, queued). User's verdict (2026-12-22, one question asked): that voice is ugly, the ranked ones were better.
User's rules: Claude tests the questions itself, the user does not; no loss of answer quality for speed; accuracy
must come from very good search (RAG). User's own PDF: /Users/alberto/Documents/projects/learning/mind/generated/m01_Guide.pdf (33 pages).

## Next, in order
Decision proposed: search first, no fine-tuning now. Given the right passage Qwen3-4B was nearly always right; its misses
came mostly from the passages. Fine-tune only if a smaller model, with good passages, still fails at declining or style.
1. Fresh questions, written and frozen before any run: about 40 on m01_Guide.pdf plus one or two new PDFs, 1/3 unanswerable,
   several languages, some needing two places in the document. Record the passage, not only the page. The old 45 stay the
   development set.
2. Search on the development set: smaller chunks (300-450 characters) found by meaning, then given with their neighbours or
   heading; a reranker; score by "answer is in the passages", per prompt token. Aim: same answers from about 400 tokens.
3. Smaller answer models (about 1.5-2B, e.g. Qwen3-1.7B) against Qwen3-4B on the same passages; keep 4B unless the
   smaller one matches it. Then once on the frozen questions.
4. Hide the wait: fixed instructions kept in the prompt cache; a spoken lead-in; start searching while the user speaks.
   Phone, cold against cold.
5. Voice: Supertonic (ONNX) on the phone first, then see if Zonos (only MLX here) can run on iOS. Blind round 2 with several
   speakers per language.
6. SOURCES.md: a rule that a user's PDF stays on the device and never enters a pack. Independent review before "done".
Bars proposed to the user: ≥90 % supported answers, ≥90 % of unanswerable declined, speech within about 2 s.
