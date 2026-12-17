// The lesson path of the shipped French course pack (assets/packs/fr.pack.sqlite, opened with node:sqlite as
// op-sqlite opens it on the phone): every chapter can be traversed and completed by code alone, every key is
// accepted by its own checker, every recording it names is shipped, diacritics matter, items with several
// accepted answers and self-assessed items behave, the pilot's lesson ids move to chapter 1, progress survives.
import fs from 'fs';
import path from 'path';

jest.mock('llama.rn', () => ({}));
const mockFiles: Record<string, Buffer> = {};
jest.mock('@dr.pogodin/react-native-fs', () => ({
  DocumentDirectoryPath: '/doc',
  exists: async (p: string) => p in mockFiles,
  readFile: async (p: string) => {
    if (!(p in mockFiles)) {
      throw new Error('ENOENT');
    }
    return mockFiles[p].toString('utf8');
  },
  writeFile: async (p: string, s: string) => {
    mockFiles[p] = Buffer.from(s, 'utf8');
  },
  unlink: async (p: string) => {
    delete mockFiles[p];
  },
  moveFile: async (a: string, b: string) => {
    if (b in mockFiles) {
      throw new Error('destination exists');
    }
    mockFiles[b] = mockFiles[a];
    delete mockFiles[a];
  },
}));

import {
  activity,
  activityItems,
  checkItem,
  hasLessonPath,
  isSelfItem,
  lessonSteps,
  markDone,
  migrateProgress,
  normalizeProgress,
  resolveAlias,
  unitStatus,
  type Progress,
} from '../src/course';
import {noteSections, units, type Db} from '../src/pack';
import {loadSettings, normalizeSettings, saveSettings} from '../src/settings';

const ASSETS = path.join(__dirname, '..', 'assets');
const {DatabaseSync} = require('node:sqlite');
const raw = new DatabaseSync(path.join(ASSETS, 'packs', 'fr.pack.sqlite'), {readOnly: true});
const fr: Db = {all: (sql, params = []) => raw.prepare(sql).all(...params)};

test('the shipped French pack has a lesson path for chapters 0-13', () => {
  expect(hasLessonPath(fr)).toBe(true);
  expect(units(fr).map(u => u.id)).toEqual(Array.from({length: 14}, (_, n) => `fi-c${String(n).padStart(2, '0')}`));
});

test('every chapter can be traversed step by step and completed without the model', () => {
  let progress: Progress = {};
  const report: Record<string, number> = {};
  for (const u of units(fr)) {
    const steps = lessonSteps(fr, u.id);
    expect(steps.length).toBeGreaterThan(3);
    expect(unitStatus(fr, u.id, progress)).toMatchObject({done: 0, complete: false, next: steps[0]});
    for (const st of steps) {
      if (st.noteId) {
        expect(noteSections(fr, st.noteId).length).toBeGreaterThan(0);
        progress = markDone(progress, u.id, st.key);
        continue;
      }
      const act = activity(fr, st.activityId!)!;
      expect(act).not.toBeNull();
      const items = activityItems(fr, act.id);
      expect(items.length).toBeGreaterThan(0);
      let right = 0;
      let total = 0;
      for (const it of items) {
        if (isSelfItem(act, it)) {
          expect(it.reference || it.cues).toBeTruthy(); // the learner has something to compare with
          continue;
        }
        // the course's own key is accepted by the checker the app uses (no key the learner could never match)
        const c = checkItem(fr, act, it, it.answers[0]);
        expect([act.id, it.ord, c.correct]).toEqual([act.id, it.ord, true]);
        right += 1;
        total += 1;
      }
      progress = markDone(progress, u.id, st.key, {right, total});
    }
    const done = unitStatus(fr, u.id, progress);
    expect(done).toMatchObject({complete: true, next: null});
    report[u.id] = done.required;
  }
  expect(Object.keys(report)).toHaveLength(14);
});

test('chapters start with vocabulary and end with the chapter quiz; first, middle and last chapters', () => {
  for (const id of ['fi-c01', 'fi-c07', 'fi-c13']) {
    const steps = lessonSteps(fr, id);
    expect(steps[0].kind).toBe('vocabulary');
    expect(steps[steps.length - 1].kind).toBe('quiz');
    expect(steps.some(x => x.kind === 'grammar')).toBe(true);
    expect(steps.some(x => x.kind === 'listening')).toBe(true);
    expect(steps.some(x => x.kind === 'reading')).toBe(true); // grammar explanations
  }
});

test('every recording the pack names is shipped in assets/audio with its size', () => {
  const rows = fr.all('SELECT file, bytes FROM audio');
  expect(rows.length).toBe(236); // build 4: 136; + phonetics 062, 067, 075, 079, 083; + 95 list recordings (substitutes)
  for (const r of rows) {
    expect(fs.statSync(path.join(ASSETS, 'audio', r.file)).size).toBe(r.bytes);
  }
  const listening = fr.all("SELECT id FROM activity WHERE kind = 'listening' AND audio_id IS NULL");
  expect(listening).toEqual([]);
});

test('diacritics are meaningful: a missing accent is its own verdict, not accepted', () => {
  const act = activity(fr, 'fi-01-v005')!;
  const it = {...activityItems(fr, act.id)[0], answers: ['le café']};
  expect(checkItem(fr, act, it, 'le café')).toMatchObject({verdict: 'right', correct: true});
  expect(checkItem(fr, act, it, 'Le café.')).toMatchObject({verdict: 'right', correct: true});
  expect(checkItem(fr, act, it, 'le cafe')).toMatchObject({verdict: 'accent', correct: false});
  expect(checkItem(fr, act, it, 'le cafè')).toMatchObject({verdict: 'accent', correct: false});
  expect(checkItem(fr, act, it, 'le thé')).toMatchObject({verdict: 'wrong', correct: false});
  expect(checkItem(fr, act, it, 'LE CAFÉ')).toMatchObject({verdict: 'case', correct: true});
});

test('items with several accepted answers accept each of them and only them', () => {
  const rows = fr.all(
    "SELECT i.activity_id, i.ord FROM activity_item i JOIN activity a ON a.id = i.activity_id " +
      "WHERE a.grading = 'exact' AND json_array_length(i.answers) > 1",
  );
  expect(rows.length).toBeGreaterThan(50);
  for (const r of rows) {
    const act = activity(fr, r.activity_id)!;
    const it = activityItems(fr, act.id).find(x => x.ord === r.ord)!;
    for (const a of it.answers) {
      expect(checkItem(fr, act, it, a).correct).toBe(true);
    }
    expect(checkItem(fr, act, it, 'xyz').correct).toBe(false);
  }
});

test('choice items: the accepted choice only; self items are never graded by code', () => {
  const act = activity(fr, 'fi-01-l-01_ex07')!;
  expect(act.grading).toBe('choice');
  expect(act.audioFile).toBe('fr/l01_ex07.m4a');
  const it = activityItems(fr, act.id)[0];
  expect(it.choices).toEqual(['singulier', 'pluriel']);
  expect(checkItem(fr, act, it, 'singulier').correct).toBe(true);
  expect(checkItem(fr, act, it, 'pluriel').correct).toBe(false);
  expect(checkItem(fr, act, it, 'Singulier').correct).toBe(false); // a button press is exact
  const pho = activity(fr, 'fi-01-pho')!;
  const p = activityItems(fr, pho.id)[0];
  expect(isSelfItem(pho, p)).toBe(true);
  expect(p.audioFile).toMatch(/^fr\/p\d+\.m4a$/);
  expect(checkItem(fr, pho, p, 'anything')).toMatchObject({verdict: 'self', correct: false});
});

test("the pilot's lesson ids move to chapter 1, opened at the same topic", () => {
  const steps = lessonSteps(fr, 'fi-c01');
  const title = (ord: number | null) => steps.find(x => x.ord === ord)?.title;
  expect(title(resolveAlias(fr, 'fi-01')!.ord)).toBe('Vocabulaire: salutations (greetings)');
  expect(title(resolveAlias(fr, 'fi-02')!.ord)).toBe('Vocabulaire: la salle de classe (the classroom)');
  expect(title(resolveAlias(fr, 'fi-03')!.ord)).toBe('Vocabulaire: la date (the date)');
  expect(resolveAlias(fr, 'fi-02')!.unit).toBe('fi-c01');
  expect(resolveAlias(fr, 'fi-c05')).toBeNull(); // a current chapter
  expect(resolveAlias(fr, 'dib-01')).toBeNull(); // unknown here
});

test('a pack without a lesson path (the German pack) keeps the old behaviour', () => {
  const de = new DatabaseSync(path.join(__dirname, 'fixtures', 'pack_golden_v3.sqlite'), {readOnly: true});
  const db: Db = {all: (sql, params = []) => de.prepare(sql).all(...params)};
  expect(hasLessonPath(db)).toBe(false);
  expect(lessonSteps(db, 'dib-01')).toEqual([]);
  expect(resolveAlias(db, 'fi-01')).toBeNull();
});

test('progress: malformed entries are dropped, the rest kept; a later attempt replaces the earlier', () => {
  expect(
    normalizeProgress({
      'fi-c01': {'0': {right: 3, total: 4}, 'fi-01-pho': {right: 1, total: 1}, 'not a key': {right: 1, total: 1}, '2': {right: 5, total: 1}},
      bad: 7,
    }),
  ).toEqual({'fi-c01': {'0': {right: 3, total: 4}, 'fi-01-pho': {right: 1, total: 1}}});
  expect(normalizeProgress('nope')).toEqual({});
  const p = markDone(markDone({}, 'fi-c01', 'fi-01-quiz', {right: 1, total: 4}), 'fi-c01', 'fi-01-quiz', {right: 4, total: 4});
  expect(p).toEqual({'fi-c01': {'fi-01-quiz': {right: 4, total: 4}}});
});

test("an old pilot settings file keeps its reply language, course and lesson; progress starts empty", async () => {
  const old = {language: 'Spanish', unit: 'fi-02', target: 'fr'};
  expect(normalizeSettings(old)).toEqual({...old, progress: {}, chapters: {}});
  mockFiles['/doc/settings.json'] = Buffer.from(JSON.stringify(old));
  expect(await loadSettings()).toEqual({...old, progress: {}, chapters: {}});
});

test('settings are saved whole: an interrupted save leaves either the old or the new file', async () => {
  const a = {language: 'French', unit: 'fi-c02', target: 'fr' as const, progress: {'fi-c02': {'0': {right: 1, total: 2}}}, chapters: {de: 'dib-03'}};
  await saveSettings(a);
  expect(Object.keys(mockFiles).filter(f => f.startsWith('/doc/settings'))).toEqual(['/doc/settings.json']);
  expect(await loadSettings()).toEqual(a);
  // killed after the old file was removed, before the move: the complete .part is read
  mockFiles['/doc/settings.json.part'] = mockFiles['/doc/settings.json'];
  delete mockFiles['/doc/settings.json'];
  expect(await loadSettings()).toEqual(a);
  // killed while writing the .part: the old file is read
  mockFiles['/doc/settings.json'] = Buffer.from(JSON.stringify({...a, language: 'Italian'}));
  mockFiles['/doc/settings.json.part'] = Buffer.from('{"language": "Fr');
  expect((await loadSettings()).language).toBe('Italian');
  await saveSettings(a);
  expect(await loadSettings()).toEqual(a);
});

test('build-4 progress (keyed by step position) moves onto step keys through step_legacy', () => {
  // build 4's chapter 8: the quiz was the last step; this build inserts the phonetics listening task before it
  const legacy = fr.all("SELECT ord, step_key FROM step_legacy WHERE unit_id = 'fi-c08' ORDER BY ord");
  const steps = lessonSteps(fr, 'fi-c08');
  const quizThen = legacy.find(r => r.step_key === 'fi-08-quiz')!.ord;
  const quizNow = steps.find(s => s.key === 'fi-08-quiz')!.ord;
  expect(quizNow).not.toBe(quizThen); // positions moved: keying by position would misplace this result
  const saved: Progress = {
    'fi-c08': {[String(quizThen)]: {right: 9, total: 12}, '0': {right: 0, total: 0}, '999': {right: 1, total: 1}},
    'fi-c09': {'fi-09-quiz': {right: 3, total: 4}},
    'de-01': {'0': {right: 1, total: 1}}, // another course's chapter: left alone
  };
  const moved = migrateProgress(fr, saved);
  expect(moved['fi-c08']).toEqual({'fi-08-quiz': {right: 9, total: 12}, [legacy[0].step_key]: {right: 0, total: 0}});
  expect(moved['fi-c09']).toBe(saved['fi-c09']);
  expect(moved['de-01']).toEqual({'0': {right: 1, total: 1}});
  expect(migrateProgress(fr, moved)).toBe(moved); // nothing left to move: same object, no save
  expect(unitStatus(fr, 'fi-c08', moved).done).toBe(2);
});

