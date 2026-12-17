// Starter flashcards (src/cards.ts): the words of every chapter of every course, FSRS scheduling through ts-fsrs,
// the stored cards, the due count, and the guard that keeps ts-fsrs and the JSON write in one place each.
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import fs from 'fs';
import path from 'path';

import {
  dueCount, nextIntervals, normalizeCards, rate, session, span, starterWords, STARTER_WORDS, wordsLearned,
  newCard, type Cards,
} from '../src/cards';
import {packLang, quizItems, units, type Db} from '../src/pack';
import {aux4Db, nodeDb} from '../test-utils/packDb';

const ASSETS = path.join(__dirname, '..', 'assets', 'packs');
const PACKS: [string, Db][] = [
  ['de', aux4Db({topics: 1})],
  ['fr', nodeDb(path.join(ASSETS, 'fr.pack.sqlite'))],
  ['ja', nodeDb(path.join(ASSETS, 'ja.pack.sqlite'))],
];
const T0 = new Date('2026-12-17T10:00:00Z');
const MIN = 60_000;
const DAY = 86_400_000;

describe.each(PACKS)('%s: starter words of every chapter', (_lang, db) => {
  const all = units(db);
  test('the pack has chapters', () => expect(all.length).toBeGreaterThan(0));
  test.each(all.map(u => [u.id]))('%s', unit => {
    const ws = starterWords(db, unit);
    expect(ws).toHaveLength(STARTER_WORDS);
    const quiz = new Set(quizItems(db, unit).map(([g]) => g));
    for (const w of ws) {
      expect(w.front).not.toMatch(/\.\.\.|…|\//u); // no templates ("Je suis de ...")
      expect(w.front.split(' · ').every(t => t.split(/\s+/u).length <= 4)).toBe(true);
      expect(quiz.has(w.back)).toBe(true); // the quiz's own words
    }
    expect(new Set(ws.map(w => w.key)).size).toBe(ws.length);
  });
});

test('the first German words are the course order of Kapitel 1', () => {
  const de = PACKS[0][1];
  expect(starterWords(de, 'dib-01').slice(0, 3).map(w => w.front)).toEqual(['Hallo!', 'Guten Morgen!', 'Guten Tag!']);
});

test('a word already carded in another chapter is not offered again', () => {
  const fr = PACKS[1][1];
  const [u1, u2] = units(fr).map(u => u.id);
  const first = starterWords(fr, u2)[0];
  const cards: Cards = {[first.key]: newCard('fr', u1, first, T0)};
  expect(starterWords(fr, u2, cards).map(w => w.key)).not.toContain(first.key);
  expect(starterWords(fr, u2, cards)).toHaveLength(STARTER_WORDS);
});

describe('scheduling', () => {
  const w = {key: 'fr|bonjour', front: 'Bonjour', back: 'Hello'};
  const c0 = newCard('fr', 'fi-c01', w, T0);
  test('a new card: Again within minutes, Good later the same day, Easy days away', () => {
    const due = (a: 'again' | 'good' | 'easy') => new Date(rate(c0, a, T0).due).getTime() - T0.getTime();
    expect(due('again')).toBeLessThanOrEqual(5 * MIN);
    expect(due('good')).toBeGreaterThan(due('again'));
    expect(due('good')).toBeLessThan(DAY);
    expect(due('easy')).toBeGreaterThanOrEqual(DAY);
    expect(rate(c0, 'again', T0).good).toBe(false);
    expect(rate(c0, 'good', T0).good).toBe(true);
  });
  test('a card learned and reviewed Good moves days ahead; Again brings it back the same day', () => {
    let c = rate(c0, 'good', T0);
    c = rate(c, 'good', new Date(c.due));
    expect(c.state).toBe(2); // review
    const at = new Date(c.due);
    expect(new Date(rate(c, 'good', at).due).getTime() - at.getTime()).toBeGreaterThan(DAY);
    const lapse = rate(c, 'again', at);
    expect(new Date(lapse.due).getTime() - at.getTime()).toBeLessThan(DAY);
    expect(lapse.good).toBe(true); // once learned, stays counted as learned
  });
  test('the buttons show the same intervals the answers give', () => {
    const iv = nextIntervals(c0, T0);
    expect(iv.again).toBe(span(new Date(rate(c0, 'again', T0).due).getTime() - T0.getTime()));
    expect(iv.easy).toMatch(/day/u);
  });
  test('span', () => {
    expect([span(30_000), span(10 * MIN), span(3 * 3600_000), span(DAY), span(3 * DAY), span(90 * DAY)]).toEqual(
      ['1 min', '10 min', '3 h', '1 day', '3 days', '3 mo'],
    );
  });
});

describe('a chapter session and the due count', () => {
  const fr = PACKS[1][1];
  const unit = units(fr)[1].id;
  test('a first session is the 10 starter words; answering them Good learns the chapter', () => {
    let cards: Cards = {};
    const s = session(fr, unit, cards, T0);
    expect(s).toHaveLength(STARTER_WORDS);
    expect(wordsLearned(fr, unit, cards)).toBe(false);
    for (const c of s) {
      cards = {...cards, [c.key]: rate(c, 'good', T0)};
    }
    expect(wordsLearned(fr, unit, cards)).toBe(true);
    expect(dueCount(cards, packLang(fr)!, T0)).toBe(0);
    expect(dueCount(cards, packLang(fr)!, new Date(T0.getTime() + DAY))).toBe(STARTER_WORDS);
    expect(dueCount(cards, 'de', new Date(T0.getTime() + DAY))).toBe(0); // per course
    // the next session (a day later) is the reviews, no new words for a learned chapter
    expect(session(fr, unit, cards, new Date(T0.getTime() + DAY))).toHaveLength(STARTER_WORDS);
    expect(session(fr, unit, cards, T0)).toHaveLength(0);
  });
  test('one Again keeps the chapter unlearned and that word in the next session', () => {
    let cards: Cards = {};
    const s = session(fr, unit, cards, T0);
    s.forEach((c, i) => (cards = {...cards, [c.key]: rate(c, i === 0 ? 'again' : 'good', T0)}));
    expect(wordsLearned(fr, unit, cards)).toBe(false);
    expect(session(fr, unit, cards, T0).map(c => c.key)).toEqual([s[0].key]);
  });
});

test('stored cards: a round trip keeps them, malformed ones are dropped', () => {
  const c = rate(newCard('de', 'dib-01', {key: 'de|hallo!', front: 'Hallo!', back: 'Hello!'}, T0), 'good', T0);
  const raw = JSON.parse(JSON.stringify({[c.key]: c, 'de|x': {...c, key: 'de|y'}, 'de|z': {...c, key: 'de|z', due: 'never'}, n: null}));
  expect(normalizeCards(raw)).toEqual({[c.key]: c});
  expect(normalizeCards('junk')).toEqual({});
});

test('guard: ts-fsrs is imported only by src/cards.ts, and only settings.ts writes a JSON file through .part', () => {
  const root = path.join(__dirname, '..');
  const files = [
    'App.tsx',
    ...fs.readdirSync(path.join(root, 'src'), {recursive: true}).map(f => `src/${f}`).filter(f => /\.tsx?$/u.test(f)),
  ];
  const having = (re: RegExp) => files.filter(f => re.test(fs.readFileSync(path.join(root, f), 'utf8'))).sort();
  expect(files.length).toBeGreaterThan(10); // the guard reads the sources (fails on an empty list)
  expect(having(/from 'ts-fsrs'/u)).toEqual(['src/cards.ts']);
  // the atomic JSON write: JSON.stringify then FS.writeFile of a .part (llm.ts / packStore.ts write downloads)
  expect(having(/JSON\.stringify\([^)]*\);?\s*[\s\S]{0,200}FS\.writeFile\(part/u)).toEqual(['src/settings.ts']);
});
