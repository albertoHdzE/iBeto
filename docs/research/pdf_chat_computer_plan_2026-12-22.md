# PDF chat on the computer — plan, 2026-12-22 (steps 1 to 4 done)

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
- `ibeto/pdf/models.py` (servers, embedding, reranking) and `ibeto/pdf/session.py` (search and conversation), moved out of
  `scripts/bench_pdf_chat.py`, which imports them. One owner, so the app answers exactly as the bench measured.

## Shape
One local Python server on 127.0.0.1 and a page in the browser: the PDF on one side, the conversation on the other. Why a page and
not the terminal: it shows the PDF and jumps to the page of the answer, and the browser's microphone has echo cancellation
built in, which interruption needs. The phone later talks to the same server.
Page numbers come from the index, never from the model. The PDF is not copied, uploaded or added to a pack.

## Steps, each with its test
1. **Core.** DONE, see "Results". Move the shared code; `ibeto --pdf FILE`, typed questions. Test: same passages as the bench on all 45 development
   questions; 30 of 32 right and 13 of 13 declined, as today.
2. **Follow-up questions.** DONE, see "Results". "And why?" has nothing to search for; no question so far tests this. Write about 20 development
   follow-ups first, then compare searching with the previous turn added against rewriting the question. Test: the answer is in the text
   as often as for the same question asked in full.
3. **The page.** DONE, see "Results of step 3". PDF, conversation, typed questions, click to the source page. Test: driven in a real browser.
4. **Voice, push-to-talk.** DONE, see "Results of step 4". Whisper on the GPU (CPU as fallback), streamed voice. Test: 15 spoken development questions, median from
   release to first sound 2 s or less, measured end to end; recognition errors counted, names and numbers above all.
5. **Hands-free and interruption.** Voice detection, echo cancellation. Test: sound stops within 0.3 s; no answer to its own voice
   in 10 minutes on loudspeakers.
6. **Voice choice.** Blind round 2, several speakers per language; licence of each voice's weights checked first.
7. **Check before "done".** New follow-ups written first (the frozen sets have none). Frozen questions once, three runs, blind grading; independent review.

Then: pairing (QR code with a secret, local network only, encrypted), and the phone alone (shorter prompt or smaller model).

## Results of steps 1 and 2 (2026-12-22, development questions only)
Marks: blind, by Claude, 15 of 15 planted answers marked as they should be on each sheet; no independent second grader. Data: `~/ibeto-data/pdfchat/out/core`
and `out/follow`. The bench commands are `app`, `followups` and `answer`.

**Step 1.** `ibeto --pdf FILE`: typed questions, pages of the text used shown after each answer, nothing saved. Same passages as the
old bench on 45 of 45 questions. Three runs: 30 of 32 right and 13 of 13 declined in each (en7 and en9 wrong, as before). First word after 0.64 s
(median, one run). A question's language is now detected: "¿" means Spanish, and a question too short to tell keeps the language before it.

**Step 2.** 24 follow-ups in `scripts/pdf_chat_followups.py`, written before any search saw them: 18 that need the turn before, 3 on a new subject,
3 that the document does not answer. Is the whole answer in the 2700 characters given to the model?
| what is searched | 18 follow-ups | 35 on a new subject (3 + the development questions, each after an unrelated one) |
|---|---|---|
| the words as said | 10 | 35 |
| the question before + the words | 14 | 27 |
| the question before, its answer + the words | 13 | 18 |
| rewritten by Qwen3-4B as a full question (0.16 s) | 15 | 33 |
| **as said and rewritten, best passages of each in turn** (built in) | **17** | **34** |
| the same question asked in full (what one could hope for) | 16 | 35 |

- The 6 follow-ups outside the first column: the 3 on a new subject are in the second, and the 3 that the document does not answer have no
  passage to find. All 24 are in the whole-conversation test below.
- "In turn": two separate searches (as said; rewritten), each with its own 40 candidates and reranking; then the best passage of the first, the
  best of the second, the second best of the first, and so on, without repeats, up to the same 2700 characters.
- The two misses: f5 also fails when asked in full, so it is the search (the paper writes "gF"), not the rewriting. ni11 is a rewriting error:
  as said it is found, but the wrong rewrite took part of the space.
- Small sample: 17 of 18 has an exact 95 % interval of 73-100 %. "In turn" against rewritten alone is a difference of 3 questions in 53: not proven.
  The frozen sets hold no follow-ups, so new ones, not used for any choice, are needed before step 7.
- Adding the turn before pulls a new subject back to the old one. Rewriting does so less, but sometimes ties the question to the old
  subject ("the original risk framework" became "... for data poisoning") or misses the point ("Can it be reduced?").
- The rewriting prompt and "in turn" were chosen on these same questions, after seeing the first results: expect somewhat less on new ones.
  At 1300 characters "in turn" has no advantage (14 and 32, against 15 and 31 for rewritten alone): to be seen again for the phone.
- Whole conversation, three runs: 19 of 21 follow-ups right, 3 of 3 declined in each. Wrong each time: f5 (the text says "gF", the search does not
  find it) and f16 ("does the opposite also happen?": the passage is there, the model repeats automation bias).
- Development questions after an unrelated one, one run: 30 of 32 right (not en9 ni11), 13 of 13 declined.
- A follow-up costs about half a second more: first word after 1.16 s against 0.64 s (medians, one run each, other questions).
- Not tested: a follow-up to a follow-up, and more than one earlier turn (the app keeps the last three).

## Results of step 3 (2026-12-22)
`ibeto --pdf FILE --web` starts the server (`ibeto/pdf/web.py`, Python's own `http.server`, no new dependency) and opens the page
(`ibeto/pdf/page.html`). Below each answer: the pages of the text used, from the index; a click goes to that page.
- **Pages are pictures** made by `pdftoppm`, not the browser's PDF viewer: a jump to a page then does not depend on the viewer of
  each browser. The price: text in the document cannot be selected or searched.
- **Private:** 127.0.0.1 only, the address holds a secret made new at each start, nothing is stored on disk by the server, and the
  browser is told not to store anything.
- One conversation for all tabs, one question at a time. Loading the page again shows what was said; quitting forgets it.
- **Tests.** `scripts/pdf_page_browser_test.py`: the real command and models, Chromium 145 and WebKit 26, one question and one that
  follows it, all 6 page buttons pressed in each browser, a second browser finding the conversation, a narrow window, and the message
  when iBeto has stopped. A planted fault (jump to the page after) is caught. `tests/test_pdf_web.py`: 6 tests with a fake model.
  Same passages as before on 45 of 45 development questions (`bench_pdf_chat.py app --same-as`).
- Not tested: Firefox (Playwright's build does not start on this macOS), Safari itself (WebKit is its engine), a turned page or a
  very long document in the browser.
- The pages shown are those of all the text given to the model, also when it says that it cannot find the answer; they are not
  a claim that the answer is on each of them.

## Results of step 4 (2026-12-22)
`ibeto --pdf FILE --web --voice`: hold the button (mouse, or space/Enter on it), ask, let go. The words heard appear as the question, and
the answer is spoken sentence by sentence while the rest is written. A typed question gets a written answer only. "Stop" ends the sound, not the text.
- The browser records at 16 kHz and plays; nothing is stored. The microphone is open while the page is in view, but only what is said while
  the button is held, and the 0.3 s before, leaves the page. Whisper large-v3-turbo on the GPU, CPU as
  fallback, with silence cut out: without that it wrote "Obrigado." for noise.
- Voice for now: ZONOS3-Mini, the best mark of the first blind round (weights Apache 2.0), in a process of its own
  (`ibeto/audio/zonos_worker.py`); it starts in about 5 s once downloaded. Step 6 may replace it.
- **From letting go to the first sound: median 1.91 s** (1.46-2.42; 4 of 15 above 2 s), 15 spoken development questions, one run,
  `scripts/pdf_voice_browser_test.py`. The goal of 2 s is met with little to spare. About 0.5 s of it is listening. The end is the time at
  which the browser says the sound leaves the computer, not a recording. Each document was one conversation, so 12 of the 15 also paid
  for the rewriting of a follow-up.
- The estimate of 1.2 s above was too low: it left out the rewriting, finding the language of the speech, and the length of real first sentences.
- **Words heard:** 14 of 15 the same but for punctuation; one name wrong ("Menge" for Menger), the answer still right. The voices are synthetic
  (Qwen3-TTS), without room or noise: a person will be understood less well.
- **Answers:** 12 of 12 right and 3 of 3 declined (read by Claude, not blind). One has an English word in a Spanish answer ("el document").
- No gap in the sound in any answer. Whisper listening back to the first sentences: same words, but for "Menge" again. Digits read
  correctly in German, Spanish, French and English (one or two sentences each); **wrong in Japanese** (72), where Zonos has no native voice.
  Arabic has no voice: the page says so and shows the text.
- **First words lost, found by the user, fixed.** The microphone was opened at the press, and what was said until it was on was lost (the
  user's was an iPhone used as microphone, over the air). The test had waited for "Listening…" before it spoke. Now the speaker starts at the
  moment of the press: all first words heard in 15 of 15; with the first 0.6 s dropped on purpose, 5 of 5 questions lose words.
- After the fix, one run: median 2.11 s (1.69-2.64), **above the goal**, through a Bluetooth loudspeaker that adds 0.25 s by itself; without
  the way out of the computer 1.85 s. The way out was not recorded in the first run, so the two cannot be compared exactly.
- Not tested: the fix with a real microphone, the microphone in Safari or Firefox.

## Beta (user, 2026-12-22): finish this version first, then make it natural
Steps 1-4 are the beta: hold to talk, answers from the document only. Steps 5 and 6 (hands-free, interruption, livelier answers, voice) come after.
Checked besides the results above:
- 528 pages (the development PDFs repeated): opens in 36 s, answers in 1.9 s, jumps land on the right page, also on a turned page, in Chromium and WebKit.
- Not a PDF, empty, scanned (no text) or locked with a password: a message and the end, no crash.
- No microphone: the page says so, typed questions still work.
Open: independent review; the frozen questions, not run (proposal: keep them until after the natural version, which changes the prompt).

### Voice models to try for the natural version (model cards read on 2026-12-22, nothing run)
| model | what | licence | on this Mac |
|---|---|---|---|
| AmphionLive-1.0 9B | listens while it speaks, can be interrupted, calls tools (so it could call our search) | Apache 2.0, backbone MIT | has a Mac (MLX) version, 16 GB or more |
| Sophon-Realtime v2 29B | the same; 14 languages; best figures of its own card | Apache 2.0 | no: Linux and a GPU with 80 GB |
| Haru 122B preview | listens and speaks at once | Apache 2.0 | no Mac version named; Haru-4B has one, but is "not a reliable source of facts" |
| Fish Realtime1-Mini-Thinker 35B-A3B | speech in, text out, calls tools | own licence, limits on commercial use | GGUF exists |
| MoshiRAG | listens and speaks at once and looks facts up | CC BY 4.0 | not stated |
| Caramel-2 1.1B | voice only, laughs and hesitates; two voices, English only | Apache 2.0 | made for it |
First to try: AmphionLive with our search as its tool, against our own chain with interruption added. It must keep today's 30 of 32 right and 13 of 13
declined; its languages besides English are not stated on the card.

## Decisions for the user
- Frozen questions can be spent only once. Proposal: `frozen` (66) for the computer, `frozen2` (72) for the phone alone.
- Answer model: start with Qwen3-4B, the one measured. A larger one is possible here but must beat it on the development set.
- Not in the first version: scanned PDFs (need OCR), several PDFs at once, Windows and Linux.
