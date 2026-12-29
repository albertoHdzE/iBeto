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
4. **Voice, push-to-talk.** DONE but for the 2 s, see "Results of step 4". Whisper on the GPU (CPU as fallback), streamed voice. Test: 15 spoken development questions, median from
   release to first sound 2 s or less, measured end to end; recognition errors counted, names and numbers above all.
5. **Hands-free and interruption.** Built, see "Step 5"; a real room is still to be tried. Voice detection, echo cancellation. Test: sound stops within 0.3 s; no answer to its own voice
   in 10 minutes on loudspeakers.
6. **Voice choice.** Blind round 2, several speakers per language; licence of each voice's weights checked first.
7. **Check before "done".** New follow-ups written first (the frozen sets have none). Frozen questions once, three runs, blind grading; independent review.

Then: pairing (QR code with a secret, local network only, encrypted), and the phone alone (shorter prompt or smaller model).

## Results of steps 1 and 2 (2026-12-22, development questions only)
Marks: blind, by Claude, 15 of 15 planted answers marked as they should be on each sheet; no independent second grader. The planted answers
are easy (5 references, 5 of other questions, 5 refusals): they do not show that one invented detail in a good answer would be noticed, and one was not (step 1). Data: `~/ibeto-data/pdfchat/out/core`
and `out/follow`. The bench commands are `app`, `followups` and `answer`.

**Step 1.** `ibeto --pdf FILE`: typed questions, pages of the text used shown after each answer, nothing saved. Same passages as the
old bench on 45 of 45 questions. Three runs: 30, 29 and 30 of 32 right (en7 and en9 wrong; in run 2 also en5, corrected by the
review: it gives a reason, "social desirability", that is not in the document) and 13 of 13 declined in each. The three runs are not independent:
the passages are the same, and 25 of 45 answers word for word. First word after 0.64 s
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
- Two turns, three runs (the first answer taken from a saved run; 14 of 24 answers the same word for word in all three): 19 of 21 follow-ups right, 3 of 3 declined in each. Wrong each time: f5 (the text says "gF", the search does not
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
  browser is told not to store anything. The three model servers behind it also answer only with a key made new at each start (since the review: before, a web
  site open in the browser could reach them, if it found the port).
- One conversation for all tabs, one question at a time; a tab shows what was asked in another when it comes to the front. Loading the page again shows what was said; quitting forgets it.
- **Tests.** `scripts/pdf_page_browser_test.py`: the real command and models, Chromium 145 and WebKit 26, one question and one that
  follows it, all 6 page buttons pressed in each browser, a second browser finding the conversation, a narrow window, and the message
  when iBeto has stopped. Two planted faults are caught: a jump to the page after, and the picture of
  another page (since the review; before, that one passed). `tests/test_pdf_web.py`: 6 tests with a fake model.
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
- **From letting go to the first sound, before the fix below: median 1.91 s** (1.46-2.42; 4 of 15 above 2 s), 15 spoken development questions, one run,
  `scripts/pdf_voice_browser_test.py`. About 0.5 s of it is listening. The end is the time at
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
  moment of the press: all first words heard in 15 of 15, with the microphone open for 3 s before and the press at the first word.
  Not tested: speaking more than 0.3 s before the press, or pressing as soon as the page has loaded.
- After the fix, one run: median 2.11 s (1.69-2.64; 9 of 15 above 2 s), **the goal is not met** through a Bluetooth loudspeaker that adds 0.25 s by itself; without
  the way out of the computer 1.85 s. The way out was not recorded in the first run, so the two cannot be compared exactly.
- Not tested: the fix with a real microphone, the microphone in Safari or Firefox.

## Beta (user, 2026-12-22): finish this version first, then make it natural
Steps 1-4 are the beta: hold to talk, answers from the document only. Steps 5 and 6 (hands-free, interruption, livelier answers, voice) come after.
Checked besides the results above:
- 528 pages (the development PDFs repeated): opens in 36 s, answers in 1.9 s, jumps land on the right page, also on a turned page, in Chromium and WebKit.
- Not a PDF, empty, scanned (no text) or locked with a password: a message and the end, no crash. A page without a full stop (a large table) did crash
  the start; such text is now cut at 2000 characters.
- No microphone: the page says so, typed questions still work.
Open: the frozen questions, not run (proposal: keep them until after the natural version, which changes the prompt).

### Independent review (2026-12-22, of commit bd0bf48)
By a fresh instance of the same model family, which had the files and the claims but not the author's reasons: it shares blind spots, and is no human grader. It ran
the search again (same passages 45 of 45, same table of follow-ups) and both browsers. Each finding was checked by running or counting:
| finding | verdict | what was done |
|---|---|---|
| model servers open to any site or program on the computer | confirmed | a key, new at each start; without it 401 |
| an invented reason marked right (en5, run 2) | confirmed in the text; a human should look | 29 of 32 for that run |
| page test passes with the wrong pictures | confirmed | pictures compared, in both tests; planted fault caught |
| voice test did not check the words; the planted run was not saved | confirmed | first two words checked; `--lose 0.6` plants the fault |
| a very dense page crashes the start | confirmed | cut at 2000 characters; errors of the model servers give a message |
| microphone stays open if the page goes out of view during a hold | confirmed | closed on letting go |
| other tabs do not show new turns | confirmed | shown when the tab comes to the front |
| step 4 marked done above its goal; easy planted answers; runs not independent | confirmed | said above |
| too long a recording: wrong message; language of a spoken answer could change with a question from another tab | confirmed | fixed |
| times (first word, 528 pages) not saved | confirmed | open: the outputs do not hold them |
Not covered by anyone: a real microphone after the fix, Safari and Firefox, a human grader.
After the fixes: same passages on 45 of 45 questions; Chromium and WebKit pass. Voice, one run through a loudspeaker without Bluetooth (0.02-0.03 s way out): median
**1.95 s** (1.45-2.43; 3 of 15 above 2 s), so the goal is met there, with little to spare. First two words heard in 15 of 15, no gaps. With `--lose 0.6`, 4 of 5
questions lose words and the test notices. Output: `~/ibeto-data/pdfchat/review/beta_2026-12-22`.

## Step 5: hands-free and interruption (2026-12-23)
A button "Hands-free" beside "Hold to talk". `ibeto/audio/vad.py` (Silero, which comes with faster-whisper) says when somebody starts and stops speaking; while
it is on, the page sends iBeto on this computer all that the microphone hears, which is looked at and forgotten. Only one window listens at a time.
- **Speaking over an answer** pauses its sound at once. Then: a question is asked; "stop" (in several languages) ends the sound; a cough lets it go on.
- **Its own voice.** The browser cancels echo; iBeto does not rely on it. It compares the microphone with the sound it is playing (`likeness`): alike = echo, no start.
  Comparing the words instead failed: Whisper makes up words from cut scraps ("Work.", "Jill?").
- If it still hears itself twice in one answer, it speaks that answer to the end without listening, and says so.
- Saying a sentence of the answer again while it is spoken is taken for echo when it is not recognised by its sound.

Results, `scripts/pdf_handsfree_browser_test.py`: the real command and models in Chromium 145, saved synthetic questions played into a virtual microphone, one PDF:
- **First word to silence:** 0.18-0.23 s in 5 interruptions, one run by itself (goal 0.3 s); 0.18-0.28 s in 5 more with echo at a tenth of the loudness.
  The way out of the computer comes on top (0.03 s here, 0.25 s through Bluetooth). Over 35 later interruptions: median 0.21 s, 32 within 0.3 s, the slowest 0.58 s (why is not known).
- **Its own voice:** 610 s in 64 answers, heard at 10 to 100 % of their loudness without echo cancellation: no question made up, no false pause. They are the
  same 4 questions again and again, and the echo is clean, without a room: a real loudspeaker and microphone are still to be tried.
- **Last word to first sound:** median 2.34 s, 10 questions. About 0.7 s of it is waiting to know that the speaker has finished; holding the button has no such wait (1.82 s, 5 questions).
- First two words heard in 10 of 10. "Stop" said aloud ends the sound without a question. Hold-to-talk and page tests still pass.
- When the echo is as loud as the person, only the Stop button or headphones interrupt.

**First try by the user, with a real voice and microphone (2026-12-23, one conversation seen as a picture):** questions understood, follow-ups right. Two faults, both changed:
- "So, can you tell me please what is?" was answered before it was finished. Now what is said before the answer is heard joins the question, and its beginning is
  forgotten; a sentence that ends in an open word ("what is", "of the"; fixed lists in `ibeto/pdf/talk.py`) waits up to 1.5 s more. Test: pauses of 0.7 to 1.9 s
  in two questions (synthetic voice), 21 of 21 became one whole question.
- Page numbers under "I'm doing well". None are shown now when only a courtesy was said (a fixed list, whole sentences). The scores of the search cannot tell:
  "Yeah, yeah, okay" is above some real questions.

**The user's answers (same day):** interrupting worked "like a real interruption", and it did not answer its own voice. The last "Thank you." was never said: Whisper
writes it (or "Amen") for hums, breaths and coughs, as sure as of real words, so hands-free these alone are taken for nothing. Voice: British, female, a little slow is
preferred. After hearing four British voices the user chose **Ming 3.0's "UK_Charlotte", slower** (`ibeto/audio/zonos_worker.py`; MIT licence):
- mlx-audio gives her sound only when a sentence is complete (0.6-1.8 s). Decoded step by step it is the same but for small differences (the difference is under 2 % of the loudness; the largest single one 0.04 where the peak is 0.47, in 4 sentences),
  and starts after 0.10-0.16 s. Her own "slow" setting hardly slows (180 against 190 words a minute), so `ibeto/audio/stretch.py` stretches the time, speed 0.9, same pitch.
- In the app: letting go to first sound 1.88 s median (5 questions, one run), no gaps; no question made up in 96 s of her own voice at 30 and 100 % echo.
  Whisper read back 6 sentences with one slip ("Nest" for NIST), numbers right. Interruptions 0.18-0.30 s (5).
- Joining a question after a pause cut "call" to "all" at 0.7 s; now only quiet pieces are left out: 28 of 28 whole, on a busy computer (one with a question mark inside).
Other languages keep their Zonos voices.

Not tested: these changes with a real voice; a cough; two people; music or television; WebKit hands-free. Then step 6, the voice.

**Second try by the user (2026-12-23): two faults, both changed.**
- "Hi there, how are you doing?" showed page numbers. Now any chain of the listed courtesies counts, with or without commas between them. A bare "Yes." also shows no pages.
- Asked for an opinion and "any other reference", it said that the document has none; the paper cites many. The search had found none of its list, and the model
  took its text for the whole document. Now a question for references (fixed list of words, `ibeto/pdf/talk.py`) gets parts of the document's own list on top of the usual
  text, and a short instruction (`ibeto/prompts/pdf_references.md`). The list alone was not enough: the user's question still failed in 2 of 2.
- `scripts/pdf_chat_references.py`, replies that name an author from the list, two runs of each question or more (much the same words each time). What the change gains is mostly the user's own question:
  | | before | after |
  |---|---|---|
  | the user's own question | 0 of 3 | 2 of 2 |
  | the other questions used while changing it | 53 of 55 (two sets of runs) | 26 of 26 (two wordings more) |
  | questions written before, for checking | 18 of 22 | 20 of 22 (18 in one set of runs) |

  The last two say that no reference is about Marx, which is true. The checking questions were read between the changes, so they are not independent.
  Naming an author is a weak mark, so the replies were read too (by Claude): a version in between gave three titles to wrong authors, because the list was cut inside its
  entries; none seen in the last version, but two replies describe a work (Conway 2005) by the title of another.
- Questions without these words are not touched: same passages on 45 of 45 development questions and, with the change switched off and on, on 24 of 24 follow-ups.
- Not found: a list without a heading or without years; works cited only in footnotes. Then it answers as before.
- Not tested: lists in Japanese, French or Italian documents, or numbered [1], [2].

### Independent review of step 5 (2026-12-23, of commit c6f880e)
By a fresh instance of the same model family, with the files and the claims but not the author's reasons: it shares blind spots, and is no human grader.
Findings 1-6 and 8 were checked by running its scripts again in the app or on the functions, 7 on made-up lists, 9 on two of its four sentences:
| finding | verdict | what was done |
|---|---|---|
| "Who else should work on incident response?" was answered with citations, the answer lost | confirmed, 4 of 4 | fewer words count; the instruction first asks what is wanted. 11 such questions, 2 runs: no answer lost, though 3 of 22 replies add citations |
| the 69 questions with the same passages hold none of these words, so they could not show it | confirmed | said above; `--part content` asks such questions |
| a pause inside a question that interrupts an answer: two questions | confirmed, 4 of 5 | joined, 5 of 5; now in the browser test |
| "Stop please", "Okay, stop", "Wait" did not stop it; "Go on" was taken for echo | confirmed | chains of stop words and "please"; a short list of requests |
| microphone gone or refused: the page still said "Hands-free: on" | confirmed | opens the one that is left, or switches off and says so |
| iBeto slow for 3.5 s: hands-free off, with a wrong message | confirmed | the limit had counted one channel of two; long waits are sent in parts (7 s tried) |
| list of references with its heading on every page, followed by an appendix, or in the first half | confirmed | all three found, on made-up lists |
| "any chain of courtesies" too strong | confirmed | reworded, common ones added |
| "at most 0.011" is exceeded | confirmed | corrected above |
| two interruptions of 0.30-0.31 s not mentioned | confirmed | corrected above, with 35 new ones |

After the changes: 284 tests pass (2 skipped), same passages on 45 of 45, all browser tests pass, no question made up in 42 s of its own voice at full loudness without echo cancellation.
Not covered by anyone: a real room after these changes, other browsers hands-free, a human grader.
Output: `~/ibeto-data/pdfchat/review/natural_2026-12-23`.

## Next: a talk, not a reading (written 2026-12-23, nothing built)
**The user, comparing with ChatGPT's voice:** ours sounds natural but "is like reading, not a talk at all". ChatGPT laughs a little; when both speak at once it says
something like "ok, ok, go ahead, I will listen to you first"; it says "hum hum" while one makes a long comment; and its tone is that of a talk.

Proposed by Claude, **not yet decided by the user** (nor whether this or the internet search comes first):
1. "Mm-hm" at a pause while somebody speaks for long. Risk: it comes when they have finished, or the microphone hears it as speech.
2. "OK, go ahead" when interrupted, only if the person goes on speaking: not after a cough or "stop".
3. Answers written as people speak. This changes the prompt, so the development questions must be marked again: not worse than 30 of 32 right and 13 of 13 declined.
4. Then the tone: Caramel-2 (laughs, hesitates; English only, two voices) heard blind beside Charlotte. AmphionLive only if it keeps the accuracy on documents.

**Internet search, idea of the user:** a switch, off by default; research papers first (OpenAlex, Crossref), web later; the answer separates "the document says" from other sources,
with links; document answers must not get worse. To say on the page: with the switch on, the search words leave the computer.

Also open: why an interruption sometimes takes 0.58 s; the last changes with a real voice and room; the frozen questions (still not run).

**Third try by the user (2026-12-23), a conversation about the garden-path paper.** Run again with the same words, the same faults came back. Two changed:
- "Main purpose, materials and methods?" was answered from a limitation, and with one of the two experiments: 5 of the 6 passages were the paper's bibliography (its titles
  look like the question). The list of references is now searched only when somebody asks for references. Now the purpose is right; the second experiment is still left out.
  Of 77 development questions 18 get other passages; the answer is in the passages for 51 before and after.
- "Any other similar source in order to compare?" was not taken for a question for references. Now it is, and works from the list are named.
- Development questions, three runs, marked blind by Claude: see `~/ibeto-data/pdfchat/out/talk`; 30 of 32 right and 13 of 13 declined in each (en7 and en9 wrong, as before), follow-ups 19 of 21 and 3 of 3 (one run).

**First step of the talk (agreed by the user, 2026-12-23): what kind of thing is said?** Until now every sentence was a question to the document, so "I mean you" and the
user's own study got "the document does not...". Now `PdfSession.kind_of` says one of three:
| kind | answer | pages |
|---|---|---|
| a question to the paper; also whenever in doubt | as before, same prompt | yes |
| a word to iBeto itself, a courtesy, "may I ask you something?" | `pdf_itself.md`, without the document | no |
| something of the speaker's own, or "what do you think?" | `pdf_own.md`: reacts, links it to the paper, says which ideas are its own | of the parts it was given |
Fixed rules first (`ibeto/pdf/talk.py`): asking for references, or a sentence without "I", "you" and the like, is always for the paper; a plain statement in a talk about
one's own things goes on with it. Only then Qwen3-4B decides (`pdf_kind.md`), about 0.08 s.
- `scripts/pdf_chat_talk.py`, sentences written before the code: development 21 of 22, checking set 18 of 20; the three misses went to the paper, the safe side.
  105 of 105 development questions, follow-ups and requests for references stay with the paper; 45 of 45 and 24 of 24 get the same passages as before this step.
  The fixed rule for statements came after the checking set was read, from a replay of the user's conversation; the numbers did not change.
- **Weak:** in one's-own talk the 4B model sometimes misreads the paper (1 of 3 replies to "I just try everything" said that the "shared" process is between two people) and
  often stresses the difference first. Gemma 4 E4B with the same prompts: duller, no more reliable. A larger model has not been tried.
- A sentence misheard ("student" for "study") is still taken as heard.
- Not tested: a real voice; Japanese, Chinese and Arabic, where only the model decides.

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
