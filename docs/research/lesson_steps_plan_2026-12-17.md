# Step by step: Beto teaches in small pieces (plan, 2026-12-17)

User feedback on build 9 (iPhone, German Kapitel 1): "Teach me something" got a model monologue (nominative case,
interrogatives, lists) — long, hard to follow, and grammar from the model's memory, not the course. Wanted: teach
something short, interact, then move on; a shared plan both sides can see, split into small pieces (atoms), each
done / next / skipped, adapting; leave for two hours, come back, continue or start something new.

## Design

**The shared context = the chapter's plan** (`src/lessonPlan.ts`, new owner). Derived, not stored: the pack gives
the atoms, the learner's saved progress gives their status. One object that the code steers by, the class screen
shows, and the model is told about (one line: where we are), so its replies follow the plan instead of lecturing.

Atoms of a chapter, in order (every course):
1. `words` — its starter words (done = learned, as today).
2. `gaps` — Beto's fill-the-gap round (done when the round ends; score kept).
3. `note:<id>` — each grammar note of the chapter, one atom each. Beto sends one short piece (≤ ~300 characters,
   from the course text, credited); "Tell me more" sends the next piece of the same note; done when the learner
   says got it / next, or the pieces run out.
4. `quiz` — the word quiz.

Status per atom: done / skipped / to do, saved in the existing progress store (`course.ts` Progress, keyed by
chapter and atom key; `skipped` added). The current atom = the first to do.

**Interaction: quick replies.** Beto's message for an atom carries small buttons under it (like a messenger bot):
"Got it ✓" / "Tell me more" / "Skip". Typing works too: "ok", "next", "got it", "más", "skip"… Code handles all
of them; nothing is judged by the model.

**"Teach me something", "what's next", "continue"** (6 languages) → Beto answers by code: a one-line plan
("Kapitel 1: ✓ words · ✓ gaps · ▸ grammar 1 of 12: nominative case · quiz") and then the current atom. With no
chapter open: the next unfinished chapter is proposed with a button "Start".

**Coming back.** Opening a course chat whose last message is over an hour old, with a chapter in progress: Beto
says "Welcome back! 👋 We were on Kapitel 1, grammar 3 of 12 (…). Continue?" with "Continue" / "Something else".

**The model, when it does answer** (free questions): told to keep to two or three short sentences and end with
one short question or the next step (`ibeto/prompts/assistant.md`, the owner; mobile copy regenerated), and its
length capped (n_predict 512 → 200, cut back to the last full sentence). Note: earlier benchmark numbers were
measured with the old prompt; quote them as such.

**The round's end changes:** score → next atom (the first note's first piece, with its buttons), instead of note +
quiz at once. The quiz comes at the end of the chapter's plan.

## Checks
- jest: plan derivation (every chapter of de/fr/ja: atoms, order, pieces ≤ limit, all text from the pack, credit);
  status transitions (got it / more / skip / round end / quiz end), persistence round trip, "teach me" routing
  (6 languages; does not fire on the 887 fixture prompts), welcome-back rule (age threshold, nothing in progress →
  nothing said), model trim; planted defects.
- Emulator (all 3 courses): teach me → plan + first piece; Tell me more; Skip; Got it → next atom; restart app with
  the clock check bypassed → welcome back → Continue.
- iPhone: install, user tries "Teach me something".

## Built (build 10)

- `src/lessonPlan.ts` (owner): `chapterAtoms`, `planState`, `notePieces` (≤ 300 characters, whole lines, a long
  line cut at sentence ends; nothing added or reworded), `noteCredit`, `planLine`. `practice.ts noteOpening` removed
  (one owner of note excerpts).
- `course.ts`: progress keeps `skipped: true`; plan keys `words`, `gaps`, `note:<id>`, `quiz` (namespaced apart
  from lesson-path step keys).
- `tutor.ts`: `turn(…, learner)`; a grammar step = `Quiz.teach` (no quiz bar); `teachIntent` (labels in 5 languages
  + typed forms; a hello/"ok" counts as got it); "teach me"/"continue"/"something else" (`stepAsked`, guard: fires
  on 0 of the fixture prompts); round end → score + next step (was note + full quiz); quiz step = 10 random words
  (`STEP_QUIZ`); word-quiz end → next step / "That's … done! 🎉"; `Turn.marks` and `Turn.unit` saved by the app;
  `welcomeBack` (> 1 h, chapter under way; chats are not kept between launches, so an empty chat counts as long
  ago and the welcome replaces the hello).
- `llm.ts`: `ChatMessage.replies` (quick replies: Got it ✓ / Tell me more / Skip / Show the words / Continue /
  Something else); `REPLY_TOKENS` 200 (was 512) and `wholeSentences` on a capped reply.
- `ibeto/prompts/assistant.md`: "Keep every reply to two or three short sentences: teach one small thing at a time,
  then ask one short question or suggest the next step… Give more only when asked for it." (benchmarks ran on the
  earlier prompt).
- App: quick-reply chips under Beto's last message; marks → progress; welcome back on opening a chat; class screen
  shows the plan line.

Checks: jest 4163 (lessonPlan.test.ts new: every chapter of de/fr/ja, pieces from the course text, status and
persistence, intents in 5 languages, routing guard, a whole chapter walked by code to "done", welcome-back rule,
trim); tsc, eslint clean. Planted defects caught 7 of 7 (one, "pieces long", only after pinning the limit: the test
had compared against the imported constant). Emulator and iPhone: below.
