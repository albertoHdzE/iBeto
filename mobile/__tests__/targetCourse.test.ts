// The French pilot pack next to the German course (internal, sideloaded; same schema, vocabulary only):
// target detection and pack opening from both dirs, the persisted course choice, the French quiz grading, the
// French wording in all five reply languages, and that no German grounding, rule, verdict or prompt reaches French.
import path from 'path';
import os from 'os';
import {mkdtempSync, readFileSync} from 'fs';

// FS: which pack files "exist"; op-sqlite: opens them with node:sqlite (read-only, as on the phone)
const mockPresent = new Set<string>();
const mockFiles: Record<string, string> = {};
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({
  DocumentDirectoryPath: '/doc',
  ExternalDirectoryPath: '/ext',
  exists: async (p: string) => mockPresent.has(p),
}));
jest.mock('@op-engineering/op-sqlite', () => ({
  open: ({name, location}: {name: string; location: string}) => {
    const {DatabaseSync: Sync} = require('node:sqlite');
    const d = new Sync(mockFiles[`${location}/${name}`], {readOnly: true});
    return {
      executeSync: (sql: string, params: unknown[] = []) => ({rows: d.prepare(sql).all(...params)}),
      close: () => d.close(),
    };
  },
}));

import {
  packCoverage,
  packMatches,
  packTarget,
  quizCheck,
  quizCheckFrench,
  quizItems,
  units,
  type Db,
  type FrenchQuizVerdict,
  type Unit,
} from '../src/pack';
import {
  courseStrings,
  frenchPilotStrings,
  practiceStrings,
  frenchQuizStrings,
  germanQuizStrings,
  targetName,
  targetSwitched,
} from '../src/courseStrings';
import {activeTarget, DEFAULT_SETTINGS, normalizeSettings, REPLY_LANGUAGES} from '../src/settings';
import {openInstalledPack, openInstalledPacks, PACK_DIRS, TARGET_PACKS} from '../src/packStore';
import {DEFAULT_PACK} from '../src/models';
import {lessonStarted, modelAbsentSays, quizStart, targetSwitchedSays, turn, type Quiz} from '../src/tutor';
import {aux4Db, FIXTURES, nodeDb} from '../test-utils/packDb';

const {DatabaseSync} = require('node:sqlite');

const LANGS = REPLY_LANGUAGES.map(([, n]) => n);
const FRENCH_WORD: Record<string, string> = {
  English: 'French', Spanish: 'francés', French: 'français', Italian: 'francese', Portuguese: 'francês'};
const GERMAN_WORD: Record<string, string> = {
  English: 'German', Spanish: 'alemán', French: 'allemand', Italian: 'tedesco', Portuguese: 'alemão'};
const VERDICTS: FrenchQuizVerdict[] = ['right', 'case', 'accent', 'wrong'];

/** A French pilot pack as specified: schema.sql unchanged, meta lang 'fr', source 'fi', units 'fi-NN',
 * unit_vocab gloss English / target French, no dictionary or grammar rows, no meta 'grounding'. */
function frenchPackFile(): string {
  const file = path.join(mkdtempSync(path.join(os.tmpdir(), 'fr-')), 'fr.pack.sqlite');
  const d = new DatabaseSync(file);
  d.exec(readFileSync(path.resolve(__dirname, '../../ibeto/packs/schema.sql'), 'utf8'));
  const run = (sql: string, ...args: unknown[]) => d.prepare(sql).run(...args);
  run("INSERT INTO meta VALUES ('lang', 'fr'), ('name', 'French')");
  run("INSERT INTO source VALUES ('fi', 'French pilot (test)', 'iBeto', 'CC BY-SA 4.0', 'https://example.org/fi', 'test fixture')");
  run("INSERT INTO unit VALUES ('fi-01', 1, 'A1', 'Salutations', 'fi'), ('fi-02', 2, 'A1', 'Au café', 'fi'), " +
    "('fi-03', 3, 'A1', 'Vide', 'fi')");
  const vocab: [string, number, string, string][] = [
    ['fi-01', 1, 'Bonjour !', 'hello'],
    ['fi-01', 2, 'Comment ça va ?', 'how are you?'],
    ['fi-01', 3, "l'ami", 'the friend'],
    ['fi-01', 4, 'le cœur', 'the heart'],
    ['fi-02', 1, 'le café', 'the coffee'],
    ['fi-02', 2, 'un thé', 'a tea'],
  ];
  for (const [u, ord, target, gloss] of vocab) {
    run("INSERT INTO unit_vocab VALUES (?, ?, 'Mots', ?, ?, NULL, 'fi')", u, ord, target, gloss);
  }
  d.close();
  return file;
}

const FR_FILE = frenchPackFile();
const fr = nodeDb(FR_FILE);
const de = aux4Db({topics: 1});
const frUnit = (id: string) => units(fr).find(u => u.id === id)!;

// --- which course a pack is ------------------------------------------------------------------------------------

test('a pack is French only if its meta says lang fr; German keeps the original rule', () => {
  expect(packTarget(fr)).toBe('fr');
  expect(packTarget(de)).toBe('de');
  expect(packTarget(null)).toBe('de');
  expect(packTarget({all: () => []})).toBe('de');
  expect(packMatches(fr, 'fr')).toBe(true);
  expect(packMatches(fr, 'de')).toBe(false);
  expect(packMatches(de, 'de')).toBe(true);
  expect(packMatches(de, 'fr')).toBe(false);
  const broken: Db = {all: () => { throw new Error('no such table: meta'); }};
  expect(packMatches(broken, 'de')).toBe(false);
  expect(packMatches(broken, 'fr')).toBe(false);
});

test('coverage is counted from the pack', () => {
  expect(packCoverage(fr)).toEqual({units: 3, words: 6, notes: 0, entries: 0});
});

// --- opening packs from both supported dirs ---------------------------------------------------------------------

describe('packStore', () => {
  const GERMAN_FILE = path.join(FIXTURES, 'pack_golden_v2f2aux3.sqlite');
  const place = (dir: string, name: string, file: string) => {
    mockPresent.add(`${dir}/${name}`);
    mockFiles[`${dir}/${name}`] = file;
  };
  beforeEach(() => {
    mockPresent.clear();
    for (const k of Object.keys(mockFiles)) {
      delete mockFiles[k];
    }
  });

  test('both dirs are searched; French has no download, German keeps its own', () => {
    expect(PACK_DIRS).toEqual(['/doc/packs', '/ext/packs']);
    expect(TARGET_PACKS.fr).toMatchObject({target: 'fr', file: 'fr.pack.sqlite', download: null});
    expect(TARGET_PACKS.de.download).toBe(DEFAULT_PACK);
    expect(TARGET_PACKS.de.file).toBe(DEFAULT_PACK.file);
  });

  test('no pack: nothing opens (German setup and its download link stay)', async () => {
    expect(await openInstalledPack()).toBeNull();
    expect(await openInstalledPack('fr')).toBeNull();
    expect(await openInstalledPacks()).toEqual({});
  });

  test('German in Documents and French in the external dir both open, each as its own course', async () => {
    place('/doc/packs', 'de.pack.sqlite', GERMAN_FILE);
    place('/ext/packs', 'fr.pack.sqlite', FR_FILE);
    const all = await openInstalledPacks();
    expect(Object.keys(all).sort()).toEqual(['de', 'fr']);
    expect(packTarget(all.fr!)).toBe('fr');
    expect(packTarget(all.de!)).toBe('de');
    expect(units(all.fr!).map(u => u.id)).toEqual(['fi-01', 'fi-02', 'fi-03']);
  });

  test('French only: German stays absent; a German file under the French name is refused', async () => {
    place('/doc/packs', 'fr.pack.sqlite', FR_FILE);
    expect(Object.keys(await openInstalledPacks())).toEqual(['fr']);
    mockPresent.clear();
    place('/doc/packs', 'fr.pack.sqlite', GERMAN_FILE);
    place('/ext/packs', 'de.pack.sqlite', FR_FILE);
    expect(await openInstalledPack('fr')).toBeNull();
    expect(await openInstalledPack('de')).toBeNull();
  });
});

// --- the course choice ------------------------------------------------------------------------------------------

test('the chosen course persists, is independent of the reply language, and falls back to German', () => {
  expect(DEFAULT_SETTINGS.target).toBe('de');
  expect(normalizeSettings({language: 'Spanish', unit: 'dib-01'})).toEqual({language: 'Spanish', unit: 'dib-01', target: 'de', progress: {}, chapters: {}});
  expect(normalizeSettings({target: 'fr', language: 'Italian'})).toMatchObject({target: 'fr', language: 'Italian'});
  for (const odd of [{target: 'xx'}, {target: null}, null, 'junk', 7]) {
    expect(normalizeSettings(odd).target).toBe('de');
  }
  expect(activeTarget('fr', {fr, de})).toBe('fr');
  expect(activeTarget('fr', {de})).toBe('de'); // French removed: the German setup, choice kept for later
  expect(activeTarget('fr', {})).toBe('de');
  expect(activeTarget('de', {fr, de})).toBe('de');
  expect(activeTarget(undefined, {fr})).toBe('de');
});

// --- French quiz grading ----------------------------------------------------------------------------------------

test('French grading: accents count, punctuation/apostrophes/first capital do not, no article rule', () => {
  const g = quizCheckFrench;
  expect(g(['le café'], 'le café')).toBe('right');
  expect(g(['le café'], '  Le   café. ')).toBe('right');
  expect(g(['le café'], 'le Café')).toBe('case');
  expect(g(['le café'], 'le cafe')).toBe('accent');
  expect(g(['le café'], 'LE CAFE')).toBe('accent');
  expect(g(['le café'], 'la café')).toBe('wrong');
  expect(g(['le café'], 'café')).toBe('wrong'); // no 'article' verdict for French
  expect(g(['le café'], '')).toBe('wrong');
  expect(g(['le café'], '!!!')).toBe('wrong');
  expect(g(["l'ami"], 'l’ami')).toBe('right');
  expect(g(["l'ami"], "l' ami")).toBe('right');
  expect(g(["l'ami"], 'l ami')).toBe('wrong');
  expect(g(['Comment ça va ?'], 'comment ça va?')).toBe('right');
  expect(g(['Comment ça va ?'], '« Comment ça va ? »')).toBe('right');
  expect(g(['Comment ça va ?'], 'Comment ca va')).toBe('accent');
  expect(g(['le cœur'], 'le coeur')).toBe('accent');
  expect(g(['Bonjour !'], 'bonjour')).toBe('right');
  expect(g(['un thé', 'le thé'], 'le thé')).toBe('right');
  expect(g(['le café (m)'], 'le café')).toBe('right');
  expect(g(['été'], 'été')).toBe('right'); // NFC
  // German grading is untouched
  expect(quizCheck(['der Hund'], 'Hund')).toBe('article');
});

// --- French wording in all five reply languages -----------------------------------------------------------------

test('French quiz wording: every reply language names French, never German, and quotes cue and answers', () => {
  for (const name of LANGS) {
    const q = frenchQuizStrings(name);
    const ask = q.ask("I'm hungry");
    expect(ask).toContain("I'm hungry");
    expect(ask).toContain(FRENCH_WORD[name]);
    expect(ask).not.toContain(GERMAN_WORD[name]);
    expect(ask).not.toBe(germanQuizStrings(name).ask("I'm hungry"));
    const says = VERDICTS.map(v => q.says[v]('le café / un café'));
    says.forEach(m => expect(m).toContain('le café / un café'));
    says.forEach(m => expect(m).not.toContain(GERMAN_WORD[name]));
    expect(new Set(says).size).toBe(VERDICTS.length);
  }
  expect(new Set(LANGS.map(n => frenchQuizStrings(n).ask('x'))).size).toBe(LANGS.length);
  for (const odd of ['German', '', null, undefined]) {
    expect(frenchQuizStrings(odd)).toBe(frenchQuizStrings('English'));
    expect(frenchPilotStrings(odd)).toBe(frenchPilotStrings('English'));
  }
});

test('French pilot notices: own wording per language, counts as given, course names localized', () => {
  const cov = {units: 3, words: 6, notes: 0, entries: 0};
  const seen = new Set<string>();
  for (const name of LANGS) {
    const fp = frenchPilotStrings(name);
    const c = fp.coverage(cov);
    expect(c).toMatch(/\b3\b[^\d]*\b6\b[^\d]*\b0\b[^\d]*\b0\b/u);
    expect(fp.practise).not.toMatch(/\b(Quiz|Lessons|Path)\b/u);
    expect(fp.chatUnavailable('COV', 'THEN')).toMatch(/COV THEN$/u);
    expect(fp.quizEmpty('Vide')).toContain('Vide');
    seen.add(fp.chatUnavailable('', '') + fp.practise + fp.practiceAside);
    expect(targetName('fr', name)).toBe(FRENCH_WORD[name]);
    expect(targetName('de', name)).toBe(GERMAN_WORD[name]);
    expect(targetSwitched('fr', name)).toContain(FRENCH_WORD[name]);
  }
  expect(seen.size).toBe(LANGS.length);
  // Beto's hello, not a "Course language: German." legend (the chat header already names the course, 2026-12-17)
  expect(targetSwitched('de', 'English')).toBe(
    "Hi! 👋 I'm Beto. Ask me how to say something in German, or tap the course name at the top to pick a chapter.");
  for (const name of LANGS) {
    expect(targetSwitched('de', name)).not.toMatch(/Course language|Idioma del curso|Langue du cours|Lingua del corso|Idioma do curso/u);
  }
});

// --- through tutor.ts with the French pack ----------------------------------------------------------------------

test('lesson and switch notices: Beto says hello (the same in every course), French adds what the pack holds', () => {
  const u = frUnit('fi-01');
  for (const name of LANGS) {
    const m = lessonStarted(u, name); // Beto's hello: the same words in every course
    expect(m.code).toBe(true);
    expect(m.content).toBe(practiceStrings(name).hello('Salutations', true));
    const sw = targetSwitchedSays(fr, 'fr', name);
    expect(sw.code).toBe(true);
    expect(sw.content).toBe(`${targetSwitched('fr', name)} ${frenchPilotStrings(name).coverage(packCoverage(fr))}`);
  }
  expect(targetSwitchedSays(de, 'de', 'English').content).toBe(targetSwitched('de', 'English'));
});

test('French quiz: asked in French wording, graded by the French rules, accents not scored right', async () => {
  const u = frUnit('fi-02');
  expect(quizItems(fr, u.id)).toEqual([['the coffee', ['le café']], ['a tea', ['un thé']]]);
  const q = quizStart(fr, u, 'course', 'Spanish');
  expect(q.message.content).toBe(courseStrings('Spanish').quizStart('Au café', frenchQuizStrings('Spanish').ask('the coffee')));
  const r1 = await turn(null, fr, 'Spanish', u, q.quiz, [q.message], 'le cafe', () => {});
  expect(r1.route).toBe('quiz:accent');
  expect(r1.quiz).toEqual({queue: [], asked: ['a tea', ['un thé']], right: 0, done: 1});
  const said = r1.messages[r1.messages.length - 1];
  expect(said.code).toBe(true);
  expect(said.content).toBe(`${frenchQuizStrings('Spanish').says.accent('le café')}\n\n${frenchQuizStrings('Spanish').ask('a tea')}`);
  const r2 = await turn(null, fr, 'Spanish', u, r1.quiz, r1.messages, 'Un thé.', () => {});
  expect(r2.route).toBe('quiz:right');
  expect(r2.quiz).toEqual({queue: [], asked: null, right: 1, done: 2});
  expect(r2.messages.some(m => new RegExp(`${courseStrings('Spanish').lastWord}$`, 'u').test(m.content))).toBe(true);
  expect(r2.marks?.map(m => m.key)).toEqual(['quiz']); // then the chapter's next step
  // the empty chapter: the French notice (no grammar-notes pointer)
  const empty = quizStart(fr, frUnit('fi-03'), 'course', 'Italian');
  expect(empty.quiz).toBeNull();
  expect(empty.message.content).toBe(frenchPilotStrings('Italian').quizEmpty('Vide'));
});

test("French quiz and '?': a French question answer is graded; a real question leaves the word open", async () => {
  const u = frUnit('fi-01');
  const asked: Quiz = {queue: [], asked: ['how are you?', ['Comment ça va ?']], right: 0, done: 0};
  const r = await turn(null, fr, 'English', u, asked, [], 'Comment ça va ?', () => {});
  expect(r.route).toBe('quiz:right');
  const other: Quiz = {queue: [], asked: ['the coffee', ['le café']], right: 0, done: 0};
  const right = await turn(null, fr, 'English', u, other, [], 'le café?', () => {});
  expect(right.route).toBe('quiz:right');
  const tutor = tutorWith(null);
  const q = await tutor.turn(null, fr, 'French', u, other, [], 'Is it masculine?', () => {});
  expect(q.route).toBe('fr:unavailable');
  expect(q.quiz).toBe(other);
  const said = q.messages[q.messages.length - 1].content;
  expect(said).toContain(courseStrings('French').absentQuizOpen(frenchQuizStrings('French').ask('the coffee')));
});

test('modelAbsentSays on the French pack names French words and no grammar notes', () => {
  const q: Quiz = {queue: [], asked: ['the coffee', ['le café']], right: 0, done: 0};
  for (const name of LANGS) {
    expect(modelAbsentSays(fr, null, name)).toBe(courseStrings(name).modelAbsent(frenchPilotStrings(name).practise));
    expect(modelAbsentSays(fr, q, name)).toContain(frenchQuizStrings(name).ask('the coffee'));
  }
  // German unchanged
  expect(modelAbsentSays(de, null, 'English')).toContain(courseStrings('English').absentCourse);
});

// The generated prompt module with or without a synced FRENCH_PRACTICE_PROMPT (never edited: mocked per test).
function tutorWith(prompt: string | null): typeof import('../src/tutor') {
  let mod: typeof import('../src/tutor') | undefined;
  jest.isolateModules(() => {
    jest.doMock('../src/generated/systemPrompt', () => {
      const copy: Record<string, unknown> = {...jest.requireActual('../src/generated/systemPrompt')};
      delete copy.FRENCH_PRACTICE_PROMPT;
      return prompt === null ? copy : {...copy, FRENCH_PRACTICE_PROMPT: prompt};
    });
    mod = require('../src/tutor');
  });
  jest.dontMock('../src/generated/systemPrompt');
  return mod!;
}

function recordingCtx(sent: {role: string; content: string}[][]) {
  return {completion: async (p: {messages: {role: string; content: string}[]}) => {
    sent.push(p.messages);
    return {content: 'Bonjour ! Ça va ?', timings: {predicted_per_second: 4, predicted_n: 5}};
  }} as never;
}

test('no French prompt synced: a deterministic notice in every language, the model is never called', async () => {
  const tutor = tutorWith(null);
  for (const name of LANGS) {
    const sent: {role: string; content: string}[][] = [];
    // German-looking input with a haben/sein error: no German verdict, grounding or course answer may run
    for (const text of ['Ich habe gegangen.', 'What is the dative?', 'Bonjour, ça va ?']) {
      const r = await tutor.turn(recordingCtx(sent), fr, name, frUnit('fi-01'), null, [], text, () => {});
      expect(r.route).toBe('fr:unavailable');
      expect(r.facts).toBe('');
      const fp = frenchPilotStrings(name);
      expect(r.messages).toEqual([{role: 'user', content: text, code: true},
        {role: 'assistant', content: fp.chatUnavailable(fp.coverage(packCoverage(fr)), fp.practise), code: true}]);
    }
    expect(sent).toEqual([]);
  }
});

test('French prompt synced: the scoped French setup with chapter cues; nothing German is sent', async () => {
  const PROMPT = 'Practise French conversation with the learner. Explain in {language}.';
  const tutor = tutorWith(PROMPT);
  const real = jest.requireActual('../src/generated/systemPrompt');
  const u = frUnit('fi-01');
  const sent: {role: string; content: string}[][] = [];
  const earlier = [{role: 'assistant' as const, content: 'app notice', code: true}];
  const r = await tutor.turn(recordingCtx(sent), fr, 'Spanish', u, null, earlier, 'Bonjour !', () => {});
  expect(r.route).toBe('fr:model');
  expect(r.facts).toBe('');
  const system = sent[0][0].content;
  expect(system).toBe(`Practise French conversation with the learner. Explain in Spanish.\n\n${tutor.frenchCues(fr, u)}`);
  expect(system).toContain("l'ami = the friend");
  expect(system).toContain('Salutations (level A1)');
  for (const german of [real.SYSTEM_PROMPT, real.REPLY_LANGUAGE_PROMPT, real.LESSON_PROMPT, real.TOPIC_PROMPT]) {
    expect(system).not.toContain(german);
  }
  expect(system).not.toMatch(/German|Verified facts|Grammar note/u);
  expect(sent[0].slice(1)).toEqual([{role: 'user', content: 'Bonjour !'}]); // app messages never sent
  const last = r.messages[r.messages.length - 1];
  expect(last).toEqual({role: 'assistant', content: 'Bonjour ! Ça va ?', aside: frenchPilotStrings('Spanish').practiceAside});
  expect(r.stats).toEqual({tokensPerSecond: 4, tokens: 5});
  // no lesson: prompt only; no model: the localized no-model notice
  const plain: {role: string; content: string}[][] = [];
  await tutor.turn(recordingCtx(plain), fr, 'English', null, null, [], 'Salut', () => {});
  expect(plain[0][0].content).toBe('Practise French conversation with the learner. Explain in English.');
  const off = await tutor.turn(null, fr, 'Portuguese', null, null, [], 'Salut', () => {});
  expect(off.route).toBe('no-model');
  expect(off.messages[off.messages.length - 1].content).toBe(modelAbsentSays(fr, null, 'Portuguese'));
});

test('German turns are unchanged by the French prompt (still the German setup and grounding)', async () => {
  const tutor = tutorWith('FRENCH ONLY {language}');
  const sent: {role: string; content: string}[][] = [];
  const r = await tutor.turn(recordingCtx(sent), de, 'English', null, null, [], 'How do modal verbs work?', () => {});
  expect(r.route).toBe('model:topic');
  expect(sent[0][0].content.startsWith(jest.requireActual('../src/generated/systemPrompt').SYSTEM_PROMPT)).toBe(true);
  expect(sent[0][0].content).not.toContain('FRENCH ONLY');
  // and the German quiz still asks in the German wording
  const u = units(de).find(x => quizItems(de, x.id).length > 0) as Unit;
  const q = quizStart(de, u, 'course', 'French');
  expect(q.message.content).toContain(germanQuizStrings('French').ask(q.quiz!.asked![0]));
});
