// Beto teaches step by step (src/lessonPlan.ts + tutor.ts steps): the chapter's plan from the pack, its status from
// the learner's progress, the note in short pieces of the course's own text, quick replies, "teach me", coming back.
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import fs from 'fs';
import path from 'path';

import {normalizeProgress, markDone, type Progress} from '../src/course';
import {stepStrings} from '../src/courseStrings';
import {chapterAtoms, noteCredit, notePieces, noteKey, PIECE_CHARS, planState} from '../src/lessonPlan';
import {wholeSentences, type ChatMessage} from '../src/llm';
import {noteSections, units, unitNotes, type Db} from '../src/pack';
import {planLine, STEP_QUIZ, stepAsked, teachIntent, turn, welcomeBack, WELCOME_AFTER_MS, type Learner, type Quiz,
  type Turn} from '../src/tutor';
import {aux4Db, nodeDb} from '../test-utils/packDb';

const ASSETS = path.join(__dirname, '..', 'assets', 'packs');
const FIXTURES = path.join(__dirname, 'fixtures');
const de = aux4Db({topics: 1});
const fr = nodeDb(path.join(ASSETS, 'fr.pack.sqlite'));
const ja = nodeDb(path.join(ASSETS, 'ja.pack.sqlite'));
const PACKS: [string, Db][] = [['de', de], ['fr', fr], ['ja', ja]];
const NO_ONE: Learner = {progress: {}, cards: {}};

test.each(PACKS)('%s: every chapter: words, gaps, its notes, quiz; pieces short, the course text unchanged, credited',
  (_l, db) => {
    let notes = 0;
    for (const u of units(db)) {
      const atoms = chapterAtoms(db, u.id);
      const kinds = atoms.map(a => a.kind);
      if (kinds.includes('words')) {
        expect(kinds.slice(0, 2)).toEqual(['words', 'gaps']);
        expect(kinds[kinds.length - 1]).toBe('quiz');
      }
      expect(new Set(atoms.map(a => a.key)).size).toBe(atoms.length);
      for (const a of atoms.filter(x => x.kind === 'note')) {
        notes++;
        const source = noteSections(db, a.noteId!).map(s => String(s.body)).join('\n').replace(/\s+/gu, ' ');
        const pieces = notePieces(db, a.noteId!);
        expect(pieces.length).toBeGreaterThan(0);
        for (const p of pieces) {
          expect(p.length).toBeLessThanOrEqual(Math.min(PIECE_CHARS, 300) + 1); // a chat message, not a page (pinned)
          for (const line of p.split('\n')) {
            expect(source).toContain(line.replace(/…$/u, '').replace(/\s+/gu, ' ').trim()); // nothing added or reworded
          }
        }
        expect(noteCredit(db, a.noteId!)).toMatch(/·/u);
      }
      // a note with text is a step; none is lost
      const withText = unitNotes(db, u.id).filter(n => noteSections(db, String(n.id)).some(s => String(s.body).trim()));
      expect(atoms.filter(a => a.kind === 'note').length).toBe(withText.length);
    }
    expect(notes).toBeGreaterThan(0);
  });

test('status: from progress (done, skipped), words also from their cards; the current step is the first to do', () => {
  const u = units(de)[0].id;
  const atoms = chapterAtoms(de, u);
  const [, , n1, n2] = atoms;
  let p: Progress = markDone({}, u, 'words');
  p = markDone(p, u, 'gaps', {right: 7, total: 10});
  p = markDone(p, u, n1.key, {right: 0, total: 0, skipped: true});
  const s = planState(de, u, normalizeProgress(JSON.parse(JSON.stringify(p))), {}); // saved and read back
  expect(s.atoms.slice(0, 4).map(a => a.status)).toEqual(['done', 'done', 'skipped', 'todo']);
  expect(s.current).toEqual(n2);
  expect(planLine(s, 'English')).toMatch(/^✓ Words · ✓ Gaps · ▸ Grammar 2 of \d+ · · Quiz$/u);
  expect(planState(de, u, {}, {}).current!.kind).toBe('words');
  expect(n1.key).toBe(noteKey(n1.noteId!));
});

test('teachIntent: quick-reply labels in every reply language and typed forms', () => {
  for (const l of ['English', 'Spanish', 'French', 'Italian', 'Portuguese']) {
    const r = stepStrings(l).replies;
    expect([r.next, r.more, r.skip].map(teachIntent)).toEqual(['next', 'more', 'skip']);
    expect(stepAsked(r.continue)).toBe('start');
    expect(stepAsked(r.other)).toBe('other');
  }
  expect(['ok', 'got it', 'Hallo', '👍', 'next', 'entendido'].map(teachIntent)).toEqual(Array(6).fill('next'));
  expect(['more', 'tell me more', 'más', 'mehr', 'explain more'].map(teachIntent)).toEqual(Array(5).fill('more'));
  expect(['skip', 'weiter', 'paso'].map(teachIntent)).toEqual(Array(3).fill('skip'));
  expect(['Why is it der?', 'what does Zwerge mean', 'more or less the same?'].map(teachIntent))
    .toEqual(['other', 'other', 'other']);
  expect(['Teach me something', 'teach me', "what's next?", 'Enséñame algo', 'continuar', 'Bring mir was bei']
    .map(stepAsked)).toEqual(Array(6).fill('start'));
  expect(['Teach me how to say hello?'].map(stepAsked)).toEqual(['start']);
  expect(['How do I say teach?', 'I continue to learn', 'Nexting', 'Something'].map(stepAsked))
    .toEqual([null, null, null, null]);
});

test('routing guard: "teach me"/"continue" fires on none of the fixture prompts', () => {
  const texts = new Set<string>();
  const walk = (x: unknown): void => {
    if (Array.isArray(x)) {
      x.forEach(walk);
    } else if (x && typeof x === 'object') {
      for (const [k, v] of Object.entries(x)) {
        if (['text', 'question', 'prompt'].includes(k) && typeof v === 'string') {
          texts.add(v);
        } else {
          walk(v);
        }
      }
    }
  };
  for (const f of fs.readdirSync(FIXTURES).filter(x => x.endsWith('.json'))) {
    walk(JSON.parse(fs.readFileSync(path.join(FIXTURES, f), 'utf8')));
  }
  expect(texts.size).toBeGreaterThan(800);
  expect([...texts].filter(t => stepAsked(t))).toEqual([]);
});

/** The chat as the app runs it: the turn's marks saved into the learner's progress. */
async function chat(db: Db, learner: Learner, unit: string | null, quiz: Quiz | null, messages: ChatMessage[],
  text: string): Promise<Turn & {learner: Learner; unitId: string | null}> {
  const u = units(db).find(x => x.id === unit) ?? null;
  const r = await turn(null, db, 'English', u, quiz, messages, text, () => {}, learner);
  const progress = (r.marks ?? []).reduce((p, m) => markDone(p, m.unit, m.key, m.result), learner.progress);
  return {...r, learner: {...learner, progress}, unitId: r.unit ?? unit};
}

test('"Teach me something": the plan in one line, then one small step at a time to the end of the chapter', async () => {
  // no chapter open: Beto opens the first one; its words first, with a button
  let r = await chat(de, NO_ONE, null, null, [], 'Teach me something');
  expect(r.route).toBe('step:start:words');
  expect(r.unitId).toBe(units(de)[0].id);
  const last = (x: Turn) => x.messages[x.messages.length - 1];
  expect(last(r).replies).toEqual(['words']);
  expect(r.messages[1].content).toMatch(/^Here's our plan for .*\n▸ Words · · Gaps · · Grammar 0 of \d+ · · Quiz$/u);
  // the words seen (as the app saves them), "continue": the gap round
  const unit = r.unitId!;
  let learner: Learner = {...NO_ONE, progress: markDone({}, unit, 'words')};
  r = await chat(de, learner, unit, null, r.messages, 'continue');
  expect(r.route).toBe('step:start:gaps');
  while (r.quiz?.practice) {
    r = await chat(de, r.learner, unit, r.quiz, r.messages, r.quiz.practice.asked.blank);
  }
  learner = r.learner;
  expect(learner.progress[unit].gaps).toEqual({right: 10, total: 10});
  // the notes: one piece at a time; more, then got it; skip; a question in between keeps the step
  const notes = chapterAtoms(de, unit).filter(a => a.kind === 'note');
  expect(r.quiz?.teach?.note).toBe(notes[0].noteId);
  const many = notePieces(de, notes[0].noteId!).length > 1;
  if (many) {
    r = await chat(de, learner, unit, r.quiz, r.messages, 'Tell me more');
    expect(r.route).toBe('step:more');
    expect(last(r).content).toContain(notePieces(de, notes[0].noteId!)[1]);
  }
  const q = await chat(de, r.learner, unit, r.quiz, r.messages, 'Why is that?');
  expect(q.quiz).toBe(r.quiz);
  expect(last(q).content).toBe('Shall we go on?');
  expect(q.marks).toBeUndefined();
  r = await chat(de, r.learner, unit, r.quiz, r.messages, 'Got it ✓');
  expect(r.learner.progress[unit][notes[0].key]).toEqual({right: 0, total: 0});
  expect(r.quiz?.teach?.note).toBe(notes[1].noteId);
  r = await chat(de, r.learner, unit, r.quiz, r.messages, 'Skip');
  expect(r.learner.progress[unit][notes[1].key]).toEqual({right: 0, total: 0, skipped: true});
  let guard = 0;
  while (r.quiz?.teach && guard++ < 100) {
    r = await chat(de, r.learner, unit, r.quiz, r.messages, 'ok');
  }
  // the word quiz last; its end: the chapter is done
  expect(r.quiz?.asked).toBeTruthy();
  expect(r.quiz!.queue.length).toBe(STEP_QUIZ - 1); // a few words, not the chapter's whole list
  while (r.quiz?.asked && guard++ < 2000) {
    r = await chat(de, r.learner, unit, r.quiz, r.messages, r.quiz.asked[1][0]);
  }
  expect(last(r).content).toMatch(/^That's .* done! 🎉/u);
  expect(planState(de, unit, r.learner.progress, {}).current).toBeNull();
  expect(r.messages.every(m => m.role === 'user' || m.code)).toBe(true); // all by code, no model
});

test('coming back after an hour with a chapter under way: welcome, Continue / Something else; otherwise nothing', () => {
  const u = units(de)[0];
  const now = 10 * WELCOME_AFTER_MS;
  const under = {progress: markDone({}, u.id, 'words'), cards: {}};
  const w = welcomeBack(de, u, under, 'English', now - WELCOME_AFTER_MS - 1, now)!;
  expect(w.content).toBe(`Welcome back! 👋 We were on ${u.title}: Gaps. Shall we continue?`);
  expect(w.replies).toEqual(['continue', 'other']);
  expect(welcomeBack(de, u, under, 'English', now - WELCOME_AFTER_MS + 1000, now)).toBeNull(); // not long enough
  expect(welcomeBack(de, u, NO_ONE, 'English', 0, now)).toBeNull(); // not started
  expect(welcomeBack(de, null, under, 'English', 0, now)).toBeNull(); // no chapter
});

test('a reply cut at the token cap ends at its last full sentence', () => {
  expect(wholeSentences('Sure. The nominative is the subject. For exam')).toBe('Sure. The nominative is the subject.');
  expect(wholeSentences('No sentence end here at all')).toBe('No sentence end here at all');
  expect(wholeSentences('Ja! Das ist gut. Und dann')).toBe('Ja! Das ist gut.');
});
