# English course: sources and build plan (2026-12-18)

Step 1 of the roadmap (`roadmap_2026-12-17.md`). Sources are registered in `docs/content/SOURCES.md` (English rows).

## Sources found

| Role | Source | Licence | Use |
|---|---|---|---|
| Spine (like FI's chapters) | VOA *Let's Learn English* Level 1 (52 lessons), later Level 2 (30) | public domain, publisher statement, credit learningenglish.voanews.com | lessons, conversations, MP3, key words, grammar goals, quizzes, writing tasks |
| Grammar notes (like Tex) | VOA *Everyday Grammar* | public domain (same statement) | notes for each lesson's grammar goal, matched by topic |
| Core vocabulary | VOA word book (*most useful words*, 112 p.) | public domain | definitions in simple English; level check of key words |
| Extra exercises | PCC *Digital Workbook for Beginning ESOL* | CC BY 4.0 (videos excluded) | keyed exercises for grammar points the VOA quizzes do not test |
| Candidate | College of the Canyons *ESL 1A/1B* | CC BY (listings only) | ⚠️ check the book before use |

What is in each Level 1 lesson-plan PDF (checked on Lesson 1, 8 pages): topics, a grammar goal ("Verb BE (I am)
in introductions; BE + location"), a learning strategy, a pronunciation point, the video script with
Listen/Speak turns, a **Resources** section with the conversation and **Key Words** (word, part of speech,
simple-English definition), a 6-item listening **quiz** with its answers, and a writing task. The lesson page adds the
conversation MP3 and the speaking and pronunciation videos. Level 2 adds "Professor Bot" grammar segments.

## Build (same shape as `francais_interactif.py`, on `lesson_path.LessonPath`)

1. **Fetch and pin** (`ibeto/packs/lets_learn_english.py fetch|pin`, `data/lle_inputs.json`): the 52 lesson
   pages, 52 lesson-plan PDFs, conversation MP3s, how-to guide, the reuse-terms page. Pin first: VOA's
   future is uncertain, and the pinned copy is the evidence.
2. **Parse** each plan: conversation lines (checked against the lesson page text), key words, grammar goal,
   pronunciation point, quiz items + answers, writing task. Every quote is checked against its page (as FI's
   `in_textbook`). Photographs and any item with a news-agency credit are dropped.
3. **Curated files** `data/lle_course/lNN.json` (iBeto's adaptation, labelled as such): instructions for the
   phone, accepted answer forms, production tasks.
4. **Steps per lesson**: conversation (audio + text) → key words → grammar note → production → writing → review.
   Force-real-recall rule: glosses hidden by default; the listening multiple-choice quizzes become typed answers
   or dictation (multiple choice only tests recognition); "Speak" turns of the script become "answer Pete" prompts
   the learner types (voice comes later).
5. **Pack**: `en` course pack with credits rows (VOA, PCC if used), CC BY-SA 4.0 overall.
6. **Pilot**: lessons 1-3 first, end-to-end on the phone (self-test + emulator), then all of Level 1; Level 2
   after.
7. **Review**: rule 8 (native reviewer). For German this was done by Claude and recorded as such (decision
   2026-11-29); the same for English unless a human reviewer is available.

## Learner language: none to choose (user, 2026-12-18)
The course does not depend on who learns it. As with French, German and Japanese, the target is the pack and the
learner's language is the reply-language setting (`mobile/src/settings.ts`): Beto explains in it and the app's
own course messages are translated into it (`mobile/src/courseStrings.ts`). Pack content stays in its source's
language; VOA's is simple English throughout (key words are defined in English, not translated), so the
English pack is the same for every learner.

Shared gap, not English-specific (later, all packs): glosses in the learner's own language, e.g. Wiktionary
translations into the reply language, hidden by default (a shown translation is a recall defect).
