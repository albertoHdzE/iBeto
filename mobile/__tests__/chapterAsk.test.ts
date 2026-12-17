// Questions about a chapter ("the first lesson", "Kapitel 3", "which lessons are there?") are answered by the app
// from the pack, never by the model (src/chapterAsk.ts). The German fixture has Kapitel 1-10; the shipped French
// pack Chapitre 00-13; the Japanese preview one chapter.
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import path from 'path';

import {chapterAsked, chapterSays} from '../src/chapterAsk';
import {turn} from '../src/tutor';
import {units, type Db, type Unit} from '../src/pack';
import {aux4Db, nodeDb} from '../test-utils/packDb';
import type {LlamaContext} from 'llama.rn';

const ASSETS = path.join(__dirname, '..', 'assets', 'packs');
const de = aux4Db({topics: 1});
const fr = nodeDb(path.join(ASSETS, 'fr.pack.sqlite'));
const ja = nodeDb(path.join(ASSETS, 'ja.pack.sqlite'));
const unit = (db: Db, id: string): Unit => units(db).find(u => u.id === id)!;
const asked = (db: Db, text: string, open: Unit | null = null) => {
  const a = chapterAsked(db, text, open);
  return a === null ? null : a.kind === 'card' ? a.unit.id : a.kind === 'none' ? `none:${a.n}` : 'list';
};

test.each([
  // the iPhone message the model answered with an invented lesson
  ['Wanna tech me something brief regarding the first lesson of the course on German?', 'dib-01'],
  ['Explain Kapitel 3', 'dib-03'],
  ['Tell me about chapter two', 'dib-02'],
  ['lesson 4', 'dib-04'],
  ['What is in the last chapter?', 'dib-10'],
  ['¿Qué aprendo en la primera lección?', 'dib-01'],
  ['Enséñame el capítulo 5', 'dib-05'],
  ['Erkläre mir das 2. Kapitel', 'dib-02'],
  ['Was lerne ich in der ersten Lektion?', 'dib-01'],
  ['Explique-moi la deuxième leçon', 'dib-02'],
  ['Cosa c’è nella terza lezione?', 'dib-03'],
  ['O que tem na quarta lição?', 'dib-04'],
  ['Can you teach me chapter 11?', 'none:11'],
  ['Which lessons are there?', 'list'],
  ['¿Cuántos capítulos tiene el curso?', 'list'],
])('German: %s -> %s', (text, want) => {
  expect(asked(de, text)).toBe(want);
});

test.each([
  ['How do you say first lesson in German?'],
  ['What does “lesson one” mean?'],
  ['Ich habe gestern die erste Lektion gemacht und sie war gut.'],
  ['¿Me explicas la lección un poco mejor, por favor?'],
  ['Why is the dative used here?'],
  ['Ich habe Hunger'],
  ['What is in this lesson?'], // no chapter open: nothing to point at
])('German, not a chapter question: %s', text => {
  expect(asked(de, text)).toBeNull();
});

test('this / next chapter follow the open one', () => {
  const open = unit(de, 'dib-02');
  expect(asked(de, 'What is in this lesson?', open)).toBe('dib-02');
  expect(asked(de, 'next chapter please', open)).toBe('dib-03');
  expect(asked(de, 'next chapter please')).toBe('dib-01');
  expect(asked(de, 'next chapter please', unit(de, 'dib-10'))).toBeNull();
});

test('French: the first chapter is Chapitre 00, chapter n is the course number', () => {
  expect(asked(fr, 'Tell me about the first chapter')).toBe('fi-c00');
  expect(asked(fr, 'chapitre 1 ?')).toBe('fi-c01');
  expect(asked(fr, 'chapter 0')).toBe('fi-c00');
  expect(asked(fr, 'leçon 13')).toBe('fi-c13');
  expect(asked(fr, 'lesson 14?')).toBe('none:14');
});

test('Japanese preview: one chapter', () => {
  expect(asked(ja, 'lesson 1?')).toBe('jpn-01');
  expect(asked(ja, 'lesson 2?')).toBe('none:2');
  expect(asked(ja, 'What is the first lesson?')).toBe('jpn-01');
});

test('the card is the pack: title, level, course, grammar, first words, count', () => {
  const card = chapterSays(de, {kind: 'card', unit: unit(de, 'dib-01')}, 'German', null, 'English');
  const u = unit(de, 'dib-01');
  expect(card.startsWith(`${u.title} · ${u.level}\nTopics: `)).toBe(true);
  expect(card).toContain('First words:\n• Hallo! — Hello!');
  expect(card).toMatch(/Grammar: nominative case;/u);
  expect(card).toMatch(/\d+ words in this chapter\. Tap "Start this chapter" to begin\.$/u);
  const open = chapterSays(de, {kind: 'card', unit: u}, 'German', u, 'Spanish');
  expect(open).toContain('Primeras palabras:');
  expect(open).toMatch(/Ya está abierto: toca "Quiz"/u);
  const list = chapterSays(de, {kind: 'list'}, 'German', null, 'English');
  expect(list.split('\n• ').length - 1).toBe(units(de).length);
  expect(chapterSays(fr, {kind: 'card', unit: unit(fr, 'fi-c01')}, 'French', null, 'English'))
    .toMatch(/Grammar: subject pronouns; être 'to be';/u);
});

const noModel = {
  completion: () => {
    throw new Error('the model must not be called');
  },
} as unknown as LlamaContext;

test.each([
  ['de', de],
  ['fr', fr],
  ['ja', ja],
] as const)('turn(%s): a chapter question is answered by code with a start button, model loaded or not', async (_, db) => {
  for (const ctx of [noModel, null]) {
    const r = await turn(ctx, db, 'English', null, null, [], 'Can you teach me the first lesson?', () => {});
    expect(r.route).toBe('chapter:card');
    const [q, a] = r.messages;
    expect(q).toMatchObject({role: 'user', code: true});
    expect(a).toMatchObject({role: 'assistant', code: true, start: units(db)[0].id});
    expect(a.content.startsWith(units(db)[0].title)).toBe(true);
  }
});

test('a chapter question during a quiz leaves the quiz word open', async () => {
  const quiz = {queue: [], asked: ['Hello', ['Hallo']] as [string, string[]], right: 0, done: 0};
  const r = await turn(null, de, 'English', unit(de, 'dib-01'), quiz, [], 'What is in chapter 2?', () => {});
  expect(r.route).toBe('chapter:card');
  expect(r.quiz).toBe(quiz);
});
