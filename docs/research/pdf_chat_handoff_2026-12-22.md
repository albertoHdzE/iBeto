# PDF chat with voice — state on 2026-12-22

Branch `feature/pdf-chat` (from `ui/chats-look` 84dc907), worktree `.claude/worktrees/pdf-chat`. The app is untouched.
User's goal: talk about the content of a PDF, fully on the phone, sounding as close to ChatGPT's voice as possible.

## Design
Find passage (FTS5 + embeddings) → small LLM answers from it → natural TTS. The page shown comes from the index, never
from the model. All-in-one speech models are out as the PDF voice: Haru-4B's card says it is "not a reliable source of
facts"; LFM3-Audio's voice chat is English only. Out by licence: Reverb, Voxtral (CC BY-NC), Breeze (research and
non-commercial), Fish Drama 3 (own community licence, about 24 GB at 4 bits, too large for a phone).

## Measured so far
- Keyword search only, right page in top 5: 17/20 questions in the PDF's language, 5/12 in another language (32
  answerable questions, 3 PDFs). So the embedding model is required. One run, questions written by Claude.
- Mac, not phone: Supertonic 3 RTF 0.15 (CPU) in en/de/fr/es/ja; Kokoro 0.11 en, 0.12 es, 0.44 fr, no de/ja here.
- Nothing has been run on the iPhone yet. No LLM answers yet. No listening test yet.

## Files
- `ibeto/pdf/chat.py` (core, reference for a TS port), `ibeto/prompts/pdf_chat.md`, `tests/test_pdf_chat.py` (5 pass)
- `scripts/pdf_chat_questions.py` (45 questions, 13 unanswerable), `scripts/bench_pdf_chat.py` (retrieve, answer; judge
  step NOT written), `scripts/bench_voice.py` (engines; Kitten not added: package `kittenml`, `m.generate(t, language=…)`)
- Data: `~/ibeto-data/pdfchat/pdfs` — en: MDPI J. Intell. 14:128, CC BY 4.0; es: Culturas Científicas 7(1) 241-249,
  CC BY 4.0; nist: NIST AI 600-1, US Government. GGUF models in `~/ibeto-data/pdfchat/gguf`.
- Voice env `~/ibeto-data/voice-bench/venv`; clips in `~/ibeto-data/voice-bench/out/<engine>/<lang>.wav`.

## Next, in order
1. Downloads: Hugging Face's Xet client stalled; use `HF_HUB_DISABLE_XET=1` (`voice-bench/dl.py`) or `curl -C -`.
2. `bench_voice.py zonos3|ming05|qwen06|qwen17|voxcpm2 ~/ibeto-data/voice-bench/out`, ONE AT A TIME (timings); add
   Kitten 2 Mini; WhisperSTT listen-back; blind listening page for the user (random order, engine names hidden).
3. `bench_pdf_chat.py retrieve` with embeddinggemma-2 and Qwen3-Embedding; then `answer` with Granite 4.0 H Micro (in
   the app), Granite 4.2 3B, Qwen3-4B; read the answers; judge with controls (learning/llm/eva rules: paired
   differences, exact intervals, judge TPR/TNR on hand labels).
4. iPhone 16 Pro Max: speed, memory, heat and first-audio delay of the winners together.
5. SOURCES.md: a rule that a user's PDF stays on the device and never enters a pack. Independent review before "done".
Bars proposed to the user: ≥90 % supported answers, ≥90 % of unanswerable declined, speech within about 2 s.
