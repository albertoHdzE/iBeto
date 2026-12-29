// "How do I say X?" from the course (src/howSay.ts): the ask in six languages, matching against the course's own
// glosses (exact first, a near match only for 3+ content words), the reverse ("what does X mean?"), the reply by
// code with its chapter and credit, and the routing guard: over every prompt in the fixtures the route fires only
// where the course has the answer.
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import fs from 'fs';
import path from 'path';

import {glossKey, sayAsked, sayHits, type SayAsk} from '../src/howSay';
import {units, type Db} from '../src/pack';
import {turn} from '../src/tutor';
import {aux4Db, FIXTURES, nodeDb} from '../test-utils/packDb';

const ASSETS = path.join(__dirname, '..', 'assets', 'packs');
const de = aux4Db({topics: 1});
const fr = nodeDb(path.join(ASSETS, 'fr.pack.sqlite'));
const ja = nodeDb(path.join(ASSETS, 'ja.pack.sqlite'));
const hits = (db: Db, a: SayAsk | null) => (a ? sayHits(db, a).map(h => `${h.target}@${h.unit.id}${h.exact ? '' : '~'}`) : []);

describe('sayAsked', () => {
  test.each([
    ["hey Beto, how do I say 'where are you from?'", 'de', {dir: 'to', phrase: 'where are you from'}],
    ['How do you say good morning in German?', 'de', {dir: 'to', phrase: 'good morning'}],
    ['What is "see you tomorrow" in German?', 'de', {dir: 'to', phrase: 'see you tomorrow'}],
    ['¿Cómo se dice "good evening"?', 'de', {dir: 'to', phrase: 'good evening'}],
    ['Comment dit-on « goodbye » en français ?', 'fr', {dir: 'to', phrase: 'goodbye'}],
    ['Come si dice house in giapponese?', 'ja', {dir: 'to', phrase: 'house'}],
    ['Como se diz good night em alemão?', 'de', {dir: 'to', phrase: 'good night'}],
    ['Wie sagt man good morning?', 'de', {dir: 'to', phrase: 'good morning'}],
    ['What does Tschüss mean?', 'de', {dir: 'from', phrase: 'Tschüss'}],
    ['¿Qué significa "Bonsoir"?', 'fr', {dir: 'from', phrase: 'Bonsoir'}],
    ['Was heißt Tschüss?', 'de', {dir: 'either', phrase: 'Tschüss'}],
    ["What's the German word for goodbye?", 'de', {dir: 'to', phrase: 'goodbye'}],
  ])('%s', (text, course, want) => expect(sayAsked(text, course)).toEqual(want));
  test.each([
    ['how do I say hello in French', 'de'], // another course's language
    ["What's the French word for hello?", 'de'], // the same, named before (Review F2)
    ['what is the Japanese word for house', 'fr'],
    ['Ich habe gestern nach Berlin gefahren.', 'de'],
    ['How do I tell the time?', 'de'],
    ['Teach me the first lesson', 'de'],
    ['How do you conjugate regular verbs in the present?', 'de'],
    ['', 'de'],
  ])('not an ask: %s', (text, course) => expect(sayAsked(text, course)).toBeNull());
});

describe('sayHits: the course glosses', () => {
  test('the agreed German example: "where are you from?" is Kapitel 1\'s "Where do you come from?" (near)', () => {
    expect(hits(de, sayAsked("hey Beto, how do I say 'where are you from?'", 'de')))
      .toEqual(['Woher kommst du?@dib-01~', 'Woher kommen Sie?@dib-01~']);
  });
  test('the agreed French example: Chapitre 01 and 02, exact', () => {
    expect(hits(fr, sayAsked('how do I say where are you from?', 'fr')))
      .toEqual(["Et vous? Vous êtes d'où?@fi-c01", "Et toi? Tu es d'où?@fi-c01", "Vous êtes d'où?@fi-c02"]);
  });
  test.each([
    [de, 'how do you say good morning', ['Guten Morgen!@dib-01']],
    [de, 'what does Tschüss mean', ['Tschüss!@dib-01']],
    [ja, 'how do I say house', ['いえ@jpn-01']],
    [fr, 'how do I say see you tomorrow', ['À demain.@fi-c01']],
  ] as [Db, string, string[]][])('%#: %s', (db, text, want) => expect(hits(db, sayAsked(text))).toEqual(want));
  test.each([
    'how do I say good', // one word: exact only ("Good morning." must not answer it)
    'how do I say morning please now', // near needs every word of the question in the gloss
    'how do I say where do you come from in the evening', // 2+ words more: not near
    'how do I say Lebensversicherungsgesellschaft',
    'how do I say light evening meal', // the gloss "light evening meal, generally cold" has two words more
    'how do I say menu at mensa', // "menu at the mensa or canteen": two more
    // the one extra word may not turn the meaning (Review F1: these answered the opposite)
    "How do I say I'm feeling well?", 'How do I say I have time?', 'how do I say my luggage did arrive',
    'how do I say I have hobbies',
  ])('no answer from the course: %s', text => expect(hits(de, sayAsked(text))).toEqual([]));
  test('the open chapter comes first', () => {
    const c02 = units(fr).find(u => u.id === 'fi-c02')!;
    expect(sayHits(fr, {dir: 'to', phrase: 'where are you from'}, c02)[0].unit.id).toBe('fi-c02');
  });
  test('glossKey: brackets, contractions and punctuation', () => {
    expect(glossKey('What’s your name? (informal)')).toBe('what is your name');
    expect(glossKey("I'm fine, thanks!")).toBe('i am fine thanks');
  });
});

test('the reply: code-written, the forms with their glosses, the chapter, the source credited', async () => {
  const r = await turn(null, de, 'Spanish', null, null, [], 'How do you say good morning in German?', () => {});
  expect(r.route).toBe('say:exact');
  const m = r.messages[r.messages.length - 1];
  expect(m.code).toBe(true);
  expect(m.content).toBe('En alemán, según el curso:\n• Guten Morgen! — Good morning.\n\nCapítulo: Kapitel 1: Willkommen in Würzburg!');
  expect(m.aside).toMatch(/Deutsch im Blick.*CC BY 4\.0/u);
});

test('a learner\'s English without "do" (seen on the iPhone, 29 Dec): Spanish, no chat, still answers from the course', async () => {
  const es = nodeDb(path.join(ASSETS, 'es.pack.sqlite'));
  for (const q of ['How you say hello in Spanish?', 'how I say good morning']) {
    const r = await turn(null, es, 'Spanish', null, null, [], q, () => {});
    expect(r.route).toBe('say:exact');
  }
  const r = await turn(null, es, 'Spanish', null, null, [], 'How you say hello in Spanish?', () => {});
  expect(r.messages[r.messages.length - 1].content).toContain('¡Hola!');
});

test('no chat, a phrase the course does not have (seen on the iPhone, 29 Dec): said so, not "chat unavailable", nothing made up', async () => {
  const es = nodeDb(path.join(ASSETS, 'es.pack.sqlite'));
  const r = await turn(null, es, 'Spanish', null, null, [], 'How you say my house is beautiful in Spanish?', () => {});
  expect(r.route).toBe('say:none');
  const said = r.messages[r.messages.length - 1];
  expect(said.code).toBe(true);
  expect(said.content).toContain('«my house is beautiful»');
  expect(said.content).not.toMatch(/no está disponible/u);
  const other = await turn(null, es, 'Spanish', null, null, [], '¿qué haces hoy?', () => {});
  expect(other.route).toBe('es:unavailable'); // an ordinary message still gets the notice
});

test('Japanese (no chat): the course still answers "how do I say"', async () => {
  const r = await turn(null, ja, 'English', null, null, [], 'how do I say house?', () => {});
  expect(r.route).toBe('say:exact');
  expect(r.messages[r.messages.length - 1].content).toContain('いえ — house');
});

test('routing guard: over every prompt in the fixtures, the route fires only on real asks the course answers', () => {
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
  const fired = [...texts].filter(t => hits(de, sayAsked(t, 'de')).length);
  expect(fired).toEqual(['Wie sagt man good morning?']);
});
