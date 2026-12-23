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
1. DONE 2026-12-22: `scripts/pdf_chat_questions_frozen.py`, sha256 20e1b631609862183caa98d085ad1934950bd7ca65a460efc7044697619df739.
   66 questions, 22 unanswerable (guide 36/12, de 15/5, ja 15/5; PDFs in `~/ibeto-data/pdfchat/frozen`), each fact with its
   exact quotes. No model or search has run on them. Do not edit or tune on them. `bench_pdf_chat.py check` verifies them.
   Reviewed by a fresh instance of the same model before the freeze: 17 questions lacked a sufficient quote, 5 quotes were
   too weak, j7 and d10 were unclear, `check` let some defects through. Fixed, except g16 p28 and g20 p33, refused as too weak.
   The fixed version was not reviewed again. Open: no native speaker has read the ja, de, fr, es wording.
2. STARTED, development set only (32 answered + 13 unanswerable; one run each; graded by Claude, settings visible):
   | text for Qwen3-4B | whole answer in the text | right | declined | median prompt tokens |
   |---|---|---|---|---|
   | 900-character chunks, 5 by meaning (earlier) | - | 31 | 13 | 1045 |
   | 300, by meaning, 2000 characters | 28 | 29 (not en9 ni7 ni11) | 13 | 681 |
   | 300, by meaning, 1600 characters | - | 27 (also not en7 es9) | 13 | 578 |
   | 450, by meaning, first 40 reranked by bge-reranker-v2-m3 Q8, 1300 characters | 29 | 29 (not ni7 ni8 ni11) | 13 | 488 |
   In the last row ni11 gives the year without the month, and en9 says "capacidad de trabajo" for working memory (counted right).
   Neighbours mostly lower the count at the same budget. Qwen3-Reranker 0.6B is weaker below 1600 characters.
   (These two rows and the ones above were graded with the settings visible. Japanese pages were never cut at 。; fixed.)

   DONE 2026-12-22 (second session), development set: the missed NIST sentences are now among the 40 candidates, and answered.
   - `chat.spread`: half of each neighbour's vector on the same page is added to a chunk's own (no extra model work). ni7 went
     from rank 210 to 26, ni11 from 43 to under 20; en9 fell from 22 to 43, so 10 of the 40 places are kept for the document's
     first chunks (`Index.candidates`). Both were chosen on these same 32 questions, on 3-4 of them in effect.
   - Titles in the embedded text looked perfect (32 of 32 within 40) with titles typed by hand, but gave 30 with the PDFs' own
     metadata titles and 29-30 with the first page's text: not used. Mixing the search order into the reranker's never helped.
   - Whole answer in the text (of 32), 40 candidates / 10 opening: 30 at 1300 characters (not ni8 ni11), 32 at 2700.
     The opening places add one question (en9). With 20 candidates 28-30, with 10-15 candidates 25-28.
   - Qwen3-4B, three runs each (seeds 1-3), graded BLIND by Claude (15 of 15 planted answers marked as they should be, but the
     planted ones are easy to recognise: verbatim references or refusals in English):
     | characters | median prompt tokens | right of 32, per run | declined of 13 | not right |
     |---|---|---|---|---|
     | 1300 | 483 | 30, 28, 28 | 13, 13, 13 | ni8 ni11 always; es9 twice; en9 ni5 once each ("unsure") |
     | 2700 | 800 | 31, 31, 31 | 13, 13, 13 | en7 always (says 10 s, the time to type, for 30 s) |
     The three runs share most answers word for word, so they are not three independent samples.
   - ON THE IPHONE (one run, 15 questions, three models loaded with mmap, 1300 characters): the reranker loads in 1.1 s and takes
     0.7 / 1.3 / 2.5 s for 10 / 20 / 40 candidates at the start (3 questions), 3.5 s for 40 over the run (2.8-4.6).
     First sentence complete after 8.4 s (6.4-10.4), against 8.2 s for 5 passages without a reranker: NO time gained.
     2700 characters was not timed; at the 115 tokens/s measured, its longer prompt adds about 3 s.
   - llama.rn 0.13.0-rc.12: `context.rerank()` aborts the app (samples a token from a model that has none); the parallel queue
     works (`rerank` in PdfBench.tsx). Not reported upstream.
   DONE 2026-12-22 (third session): the reading slowdown on the iPhone is throttling under steady work (heat of the chip,
   by all signs; its own temperature cannot be read). `scripts/phone_speed.py`, results `out/speed`: Qwen3-4B
   alone, llama.rn's bench() (it waits for the GPU), 1000 tokens read and 32 written per pass, 4 passes back to back, a new app
   process and a rest before each run, ONE thing changed per run. One run each, the baseline three times:
   | run | battery at start, C | read, tokens/s, passes 1-4 | write, tokens/s |
   |---|---|---|---|
   | mapped weights, ubatch 512 (baseline) | 30.3 | 197 178 167 159 | 18.5-18.7 |
   | baseline again | 31.3 | 198 176 165 157 | 18.3-18.6 |
   | baseline, last | 32.0 | 197 173 163 154 | 18.4-18.7 |
   | ubatch 256 | 32.0 | 198 176 165 156 | 18.4-18.8 |
   | ubatch 1024 | 30.5 | 200 181 166 158 | 18.3-18.7 |
   | mapped and locked (mlock) | 30.7 | 196 177 166 158 | 18.5-18.8 |
   | embedding model and reranker also in memory, idle | 31.5 | 198 176 164 155 | 18.6-18.7 |
   - Heat run, same process: 16 passes fall from 199 to 108 tokens/s (writing 18-19 to 16), then 3 minutes of rest with the model still
     loaded, and it reads 199 again, while the battery is still at 35.2 C: battery temperature is only a rough guide. Batch size, locking and the idle models change nothing beyond the spread of the baselines.
   - Not paging, for this model alone: the first pass is the fastest and locking does not help.
   - Copied weights (`use_mmap: false`): the app stopped while loading, even with this model alone (probably memory; not confirmed, one try, app state 'inactive').
   - "Writes 6-10 tokens/s" was a CLOCK ERROR: completion()'s timings start counting the writing while the GPU still reads the
     prompt. From the first token on screen the same three runs write about 12-18 tokens/s. The reading figures were right.
   - So a cold phone reads about 197 tokens/s: 483 prompt tokens take about 2.5 s, before search and the first sentence. No setting tried
     reaches 2 s with Qwen3-4B; what is left is fewer tokens, a smaller model (step 3) or starting while the user speaks (step 4).
   - Cooling: close the bench app between runs (the script does), no case, home screen. Left open it kept the phone at 33 C.

   Blind grading: `scripts/pdf_chat_grading.py` (sheet, part, score), page shared with the voice page (`scripts/blind_page.py`).
   There is still NO independent second grader. The user confirmed 30 marks (`out/grade_dev2_marks_user_confirmed.json`), but 27
   were pre-filled by Claude and only a049, a141 and a155 are the user's own: do not report them as human agreement. The user
   marked a049 (en9) "wrong" where the blind marks above say "right".
   RULE (user, 2026-12-22): "capacidad de trabajo" is WRONG for working memory capacity; right is "capacidad de memoria de
   trabajo". Every en9 answer regraded by it, after the key was opened: `out/grade_dev2_marks_regraded.json` (the blind marks
   stay in `grade_dev2_marks_claude.json`). Regraded: 2700 characters 30, 30, 30 of 32
   (en7 en9); 1300 characters 29, 28, 27. en9 is now wrong in all six runs: a translation error by Qwen3-4B, not a search miss.
   Earlier tables on this page counted that wording as right. The same rule applies in the final run.

   More frozen questions: `scripts/pdf_chat_questions_frozen2.py`, sha256 f5d5c3e760a22d7b4f2d35149193a577d42363f834c696caf750908e1b893b95.
   72 questions, 20 unanswerable, 18 per document: FEMA guide (en, 36 p.), Manual Polyfarming (es, 199 p.), Atlas du plastique
   (fr, 60 p.), Insektenatlas (de, 52 p.); PDFs in `~/ibeto-data/pdfchat/frozen2`. `check` passes on both sets. Together 138
   questions, 96 answerable. Written from some pages only (es: 11 of 199), "not in the document" checked by word search, not by
   reading everything. Reviewed 2026-12-22 by another Claude session with the user, who approved 11 fixes, all applied (r9 r17 p8 p9 p12 p16
   k10 k16 i5 i13 i18: wording and references; quotes and pages unchanged; that file was d64fc650...).
   Then reviewed by a fresh instance of the same model, which read the text of all 347 pages (most figures only as thumbnails):
   no answer found for any of the 20 unanswerable questions, all 79 quotes on their pages. Findings checked against the PDFs and
   the fixes approved by the user: k2 p9 i8 (a right answer could be marked wrong), i11 r4 k13 p3 (weak quotes), r1 p12 p8 k5 i9
   k4 k9 k16 i6 p16 (references), i4 p7 p10 p13 (more pages), i12 (wording). Not taken: k10 quotes, p11 page, r9 wording. Now 84
   quotes, `check` finds 0 problems; the sha256 above is this file. The fixed version was not reviewed again. STILL OPEN before
   the final run: native speakers (Japanese r10 i13 p12 above all). No search or model has run on it. Final run: finalists only, three runs, blind, both graders.
3. Smaller answer models (about 1.5-2B, e.g. Qwen3-1.7B) against Qwen3-4B on the same passages; keep 4B unless the
   smaller one matches it. Then once on the frozen questions.
4. Hide the wait: fixed instructions kept in the prompt cache; a spoken lead-in; start searching while the user speaks.
   Phone, cold against cold.
5. Voice: Supertonic (ONNX) on the phone first, then see if Zonos (only MLX here) can run on iOS. Blind round 2 with several
   speakers per language.
6. SOURCES.md: a rule that a user's PDF stays on the device and never enters a pack. Independent review before "done".
Bars proposed to the user: ≥90 % supported answers, ≥90 % of unanswerable declined, speech within about 2 s.
