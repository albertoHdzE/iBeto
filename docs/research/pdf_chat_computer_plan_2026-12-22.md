# PDF chat on the computer — plan, 2026-12-22 (proposed, nothing built)

Goal: open a PDF on the Mac, talk about it out loud, get a spoken answer from the document within 2 s, all on this computer.
Order agreed in outline with the user: computer first, then the phone paired with it, then the phone alone.
State, data and rules: `pdf_chat_handoff_2026-12-22.md`. Ideas (no code) from VoiceStudio (AGPL-3.0; its conversation mode is a
"Proposed" spec) and OpenBot (PolyForm Noncommercial): first sentence spoken while the rest is written, stop on interruption,
"this phone / my computer" per task, pairing by QR code.

## What was measured on this Mac (M3 Ultra, 2026-12-22)
| part | time | how |
|---|---|---|
| speech to text, Whisper large-v3-turbo, CPU (today's `ibeto --voice`) | 1.5-1.6 s | 4 s clips, 5 languages, median of 3 |
| the same on the GPU (`device="mps"`, experimental in CTranslate2) | 0.27-0.32 s | the same clips; same words but for final punctuation |
| Parakeet v3 (MLX) | 0.03 s | the same clips; no Japanese, dropped the German "Ah" |
| search + rerank 40 + first whole sentence, Qwen3-4B, 2700 characters | 0.76 s (0.36-0.95) | `bench_pdf_chat.py latency`, 15 development questions, one run |
| first sound, Zonos 3 Mini or Qwen3-TTS | 0.1-0.2 s | earlier voice bench, streamed |

Sum with push-to-talk: about 1.2 s. It is a SUM of parts timed one at a time, not a measured conversation. Hands-free adds the
silence needed to know that the user has finished (about 0.5-0.7 s, to be tuned). The clips are synthetic voices, not a person in a room.

## What exists and is reused
- `ibeto/pdf/chat.py`: pages, chunks, search, prompt. `ibeto/audio/stt.py`: Whisper. `ibeto/audio/tts.py` `SentenceSpeaker`: speaks
  sentence by sentence, can be interrupted. `ibeto/core/session.py`: history. `configs/ibeto.toml`: settings.
- Only in `scripts/bench_pdf_chat.py` today, to be MOVED into `ibeto/pdf` (the bench then imports them): model servers, embedding,
  reranking, `gather`. One owner, so the app answers exactly as the bench measured.

## Shape
One local Python server on 127.0.0.1 and a page in the browser: the PDF on one side, the conversation on the other. Why a page and
not the terminal: it shows the PDF and jumps to the page of the answer, and the browser's microphone has echo cancellation
built in, which interruption needs. The phone later talks to the same server.
Page numbers come from the index, never from the model. The PDF is not copied, uploaded or added to a pack.

## Steps, each with its test
1. **Core.** Move the shared code; `ibeto --pdf FILE`, typed questions. Test: same passages as the bench on all 45 development
   questions; 30 of 32 right and 13 of 13 declined, as today.
2. **Follow-up questions.** "And why?" has nothing to search for; no question so far tests this. Write about 20 development
   follow-ups first, then compare searching with the previous turn added against rewriting the question. Test: the answer is in the text
   as often as for the same question asked in full.
3. **The page.** PDF, conversation, typed questions, click to the source page. Test: driven in a real browser.
4. **Voice, push-to-talk.** Whisper on the GPU (CPU as fallback), streamed voice. Test: 15 spoken development questions, median from
   release to first sound 2 s or less, measured end to end; recognition errors counted, names and numbers above all.
5. **Hands-free and interruption.** Voice detection, echo cancellation. Test: sound stops within 0.3 s; no answer to its own voice
   in 10 minutes on loudspeakers.
6. **Voice choice.** Blind round 2, several speakers per language; licence of each voice's weights checked first.
7. **Check before "done".** Frozen questions once, three runs, blind grading; independent review.

Then: pairing (QR code with a secret, local network only, encrypted), and the phone alone (shorter prompt or smaller model).

## Decisions for the user
- Frozen questions can be spent only once. Proposal: `frozen` (66) for the computer, `frozen2` (72) for the phone alone.
- Answer model: start with Qwen3-4B, the one measured. A larger one is possible here but must beat it on the development set.
- Not in the first version: scanned PDFs (need OCR), several PDFs at once, Windows and Linux.
