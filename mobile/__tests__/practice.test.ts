// Beto-led practice (src/practice.ts + the round in src/tutor.ts): cloze making for every chapter of every course,
// the letter diff, answers checked by each course's own checker, the round's order (a miss comes back, at most
// MAX_BACK times), the end (score, the chapter's first note, its word quiz), and a question mid-round answered by
// the usual route and followed by the open item again. No model is involved anywhere here.
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import path from 'path';

import {starterWords, type Word} from '../src/cards';
import {units, type Db, type Unit} from '../src/pack';
import {
  checkCloze, cloze, diffText, letterDiff, MAX_BACK, noteOpening, PHRASE_BLANK, practiceIntent, practiceNext,
  practiceRound, type Cloze,
} from '../src/practice';
import {practiceStart, quizStop, turn, type Quiz} from '../src/tutor';
import {practiceStrings} from '../src/courseStrings';
import type {ChatMessage} from '../src/llm';
import {aux4Db, nodeDb} from '../test-utils/packDb';

const ASSETS = path.join(__dirname, '..', 'assets', 'packs');
const de = aux4Db({topics: 1});
const fr = nodeDb(path.join(ASSETS, 'fr.pack.sqlite'));
const ja = nodeDb(path.join(ASSETS, 'ja.pack.sqlite'));
const PACKS: [string, Db][] = [['de', de], ['fr', fr], ['ja', ja]];
const word = (targets: string[], back = 'gloss'): Word => ({key: `x|${targets[0]}`, front: targets.join(' · '), back, targets});
const C = (targets: string[]) => cloze(word(targets))!;

describe('cloze: golden cases', () => {
  test.each([
    [['Guten Morgen!'], 'Guten ____!', 'Morgen', ''],
    [['Hallo!'], 'H _ _ _ _!', 'Hallo', 'H'],
    [['Auf Wiedersehen!'], 'Auf ____!', 'Wiedersehen', ''],
    [['Guten Tag!'], '____ Tag!', 'Guten', ''], // the longest word
    [['Bis morgen.'], 'Bis ____.', 'morgen', ''],
    [['Bonjour, Monsieur'], 'Bonjour, ____', 'Monsieur', ''], // equal length: the last
    [['À tout à l\'heure!'], 'À tout à ____!', 'l\'heure', ''],
    [['Comment tu t\'appelles? (Comment t\'appelles-tu?)'], 'Comment tu ____?', 't\'appelles', ''], // brackets out
    [['Monsieur'], 'M _ _ _ _ _ _ _', 'Monsieur', 'M'],
    [['あおい'], 'あ _ _', 'あおい', 'あ'],
    [['あい'], '_ _', 'あい', ''], // 1-2 letters: no letter shown
    [['え'], '_', 'え', ''],
  ])('%j', (targets, shown, blank, hint) => {
    const c = C(targets);
    expect([c.shown, c.blank, c.hint]).toEqual([shown, blank, hint]);
  });
  test('a form with no letters makes no cloze', () => expect(cloze(word(['123']))).toBeNull());
});

describe.each(PACKS)('%s: every chapter has a round of its starter words', (_lang, db) => {
  test.each(units(db).map(u => [u.id]))('%s', unit => {
    const ws = starterWords(db, unit);
    const p = practiceRound(db, unit, {}, () => 0.5)!;
    const items = [p.asked, ...p.queue];
    expect(items).toHaveLength(ws.length);
    for (const c of items) {
      expect(c.full).toContain(c.blank);
      expect(c.shown).not.toContain(c.blank.length > 1 ? c.blank : '\u0000');
      expect(c.shown.includes(PHRASE_BLANK) || c.shown.includes('_')).toBe(true);
      expect(checkCloze(c, c.blank, db === de ? 'de' : db === fr ? 'fr' : 'ja').verdict).toBe('right');
    }
  });
});

describe('letterDiff', () => {
  test.each([
    ['Morgan', 'Morgen', 'Morg[a]n', 'Morg[e]n'],
    ['Morgn', 'Morgen', 'Morg[_]n', 'Morg[e]n'],
    ['Morrgen', 'Morgen', 'Mo[r]rgen', 'Morgen'], // one of the two r's is extra
    ['morgen', 'Morgen', '[m]orgen', '[M]orgen'],
    ['Prenom', 'Prénom', 'Pr[e]nom', 'Pr[é]nom'],
    ['おい', 'あおい', '[_]おい', '[あ]おい'],
    ['かぎ', 'かき', 'か[ぎ]', 'か[き]'],
    ['Morgen', 'Morgen', 'Morgen', 'Morgen'],
  ])('%s vs %s', (said, want, saidShown, wantShown) => {
    const d = letterDiff(said, want);
    const show = (segs: {t: string; bad: boolean}[]) => segs.map(x => (x.bad ? `[${x.t}]` : x.t)).join('');
    expect([show(d.said), show(d.want)]).toEqual([saidShown, wantShown]);
    expect(diffText(d.want)).toBe(want);
  });
});

describe('checkCloze: the course checker decides, the letters show where', () => {
  const morgen = C(['Guten Morgen!']);
  const hallo = C(['Hallo!']);
  test.each([
    [morgen, 'Morgen', 'right', null],
    [morgen, ' Morgen! ', 'right', null],
    [morgen, 'Guten Morgen', 'right', null], // the whole phrase
    [morgen, 'morgen', 'case', '[M]orgen'],
    [morgen, 'Morgan', 'wrong', 'Morg[e]n'],
    [morgen, 'xyz', 'wrong', null], // most of the word wrong: no letters
    [morgen, 'Morxxx', 'wrong', 'Mor[gen]'], // half the letters wrong: still shown
    [morgen, 'Moxxxx', 'wrong', null], // more than half: not shown
    [morgen, 'Why is German so hard? Tell me a story.', 'wrong', null], // a sentence is not near a word
    [morgen, '', 'wrong', null],
    [hallo, 'allo', 'right', null], // the shown first letter put in front
    [hallo, 'Hallo', 'right', null],
    [hallo, 'Hello', 'wrong', 'H[a]llo'],
    [C(['Prénom']), 'Prenom', 'accent', 'Pr[é]nom'],
    [C(['あおい']), 'おい', 'right', null],
    [C(['あおい']), 'aoi', 'script', null],
    [C(['かぎ']), 'かき', 'voicing', 'か[ぎ]'],
  ] as [Cloze, string, string, string | null][])('%#: %j', (c, answer, verdict, want) => {
    const lang = /[ぁ-ん]/u.test(c.full) ? 'ja' : c.full === 'Prénom' ? 'fr' : 'de';
    const r = checkCloze(c, answer, lang);
    expect(r.verdict).toBe(verdict);
    expect(r.letters ? r.letters.want.map(x => (x.bad ? `[${x.t}]` : x.t)).join('') : null).toBe(want);
  });
});

test('the round: a miss comes back at the end, at most MAX_BACK times, then the round moves on', () => {
  const items = ['Apfelkuchen', 'Birnenkuchen', 'Kirschkuchen'].map(x => C([`Ein ${x}`]));
  let p = {unit: 'u', asked: items[0], queue: items.slice(1), misses: {}} as ReturnType<typeof practiceRound> & object;
  const order: string[] = [];
  for (let i = 0; i < 20 && p; i++) {
    order.push(p.asked.blank);
    const r = practiceNext(p, p.asked.blank !== 'Apfelkuchen'); // always missed
    p = r.next!;
  }
  expect(order).toEqual(['Apfelkuchen', 'Birnenkuchen', 'Kirschkuchen', 'Apfelkuchen', 'Apfelkuchen']);
  expect(order.filter(x => x === 'Apfelkuchen')).toHaveLength(1 + MAX_BACK);
});

test('practiceIntent: answers, skips, and questions that pause the round', () => {
  const c = C(['Guten Morgen!']);
  const it = (t: string) => {
    const r = checkCloze(c, t, 'de');
    return practiceIntent(c, t, r.verdict, r.letters !== null);
  };
  expect(['Morgen', 'Morgan', 'morgen', 'Guten Morgan'].map(it)).toEqual(['answer', 'answer', 'answer', 'answer']);
  expect(['Morgen?', 'Guten Morgen?'].map(it)).toEqual(['answer', 'answer']); // right, however unsure
  const skips = ['skip', "I don't know", 'no sé', 'ni idea', 'je ne sais pas', 'aucune idée', 'non lo so', 'não sei',
    'keine Ahnung', 'ich weiß nicht'];
  expect(skips.map(it)).toEqual(skips.map(() => 'skip'));
  // unsure but near: checked, not sent on (Review F6); a full-width '?' is a '?'
  expect(['Margen?', 'Morgan？', 'Margen？'].map(it)).toEqual(['answer', 'answer', 'answer']);
  // item words + 2: "Guten Morgen" (2) allows 4 words as an answer, not 5
  expect(it('Guten Morgen und Tag')).toBe('answer');
  expect(it('Guten Morgen und Tag Abend')).toBe('other');
  expect(["hey Beto, how do I say 'where are you from?'", 'what does Morgen mean?', 'Why?', 'wie sagt man good night',
    'can you explain the article for me please'].map(it)).toEqual(['other', 'other', 'other', 'other', 'other']);
  const q = C(['Woher kommst du?']);
  expect(practiceIntent(q, 'kommst?', checkCloze(q, 'kommst?', 'de').verdict)).toBe('answer'); // the item asks itself
});

test('practiceIntent: a hello or an "ok" back to Beto is not judged; the right or a near answer still is', () => {
  const c = C(['Guten Morgen!']);
  const it = (cz: ReturnType<typeof C>, t: string) => {
    const r = checkCloze(cz, t, 'de');
    return practiceIntent(cz, t, r.verdict, r.letters !== null);
  };
  const social = ['Hallo', 'hallo!', 'Hi Beto 👋', 'hey', 'ok', 'OK!', "ok, let's go", 'yes', 'sure', '👍', '😊',
    'Hola Beto', 'sí, vamos', 'dale', 'Bonjour !', "d'accord", 'ciao', 'va bene', 'oi', 'bora', 'ja', 'los geht\'s',
    'こんにちは', 'はい'];
  expect(social.map(t => it(c, t))).toEqual(social.map(() => 'social'));
  // words that only start like a hello, or a hello with more: not social
  expect(['Halloo', 'Okapi', 'Hallo Welt', 'Morgen ok'].map(t => it(c, t))).toEqual(['answer', 'answer', 'answer', 'answer']);
  expect(it(c, 'Hi, how do I say thanks?')).toBe('other');
  // the item's own answer is an answer, even when it is a hello: right, or near (letters shown)
  const hallo = C(['Hallo!']);
  expect([it(hallo, 'Hallo'), it(hallo, 'Halo'), it(hallo, 'hallo!')]).toEqual(['answer', 'answer', 'answer']);
  const yes = C(['Ja']); // (in 'Ja, gern.' the gap is 'gern': there 'ja' is just a yes)
  expect(it(yes, 'ja')).toBe('answer');
});

test('noteOpening: the first note of a chapter, short and credited', () => {
  for (const [db, unit] of [[de, 'dib-01'], [fr, 'fi-c01'], [ja, 'jpn-01']] as const) {
    const n = noteOpening(db, unit)!;
    expect(n.excerpt.length).toBeGreaterThan(40);
    expect(n.excerpt.length).toBeLessThanOrEqual(330);
    expect(n.credit).toMatch(/CC BY/u);
  }
  expect(noteOpening(de, 'dib-01')!.title).toBe('nominative case');
});

// ---- the round through tutor.turn, as the chat runs it ----
const unitOf = (db: Db, id: string) => units(db).find(u => u.id === id) as Unit;
async function say(db: Db, unit: Unit, quiz: Quiz | null, messages: ChatMessage[], text: string) {
  return turn(null, db, 'English', unit, quiz, messages, text, () => {});
}

test.each(PACKS)('%s: a round answered right ends with the score, the first note and the word quiz', async (_l, db) => {
  const unit = units(db)[0];
  const start = practiceStart(db, unit, 'English')!;
  // what the round is, then the first gap in its own message
  expect(start.messages.map(m => m.content)).toEqual([practiceStrings('English').start(false),
    `${start.quiz.practice!.asked.shown}\n“${start.quiz.practice!.asked.gloss}”`]);
  let quiz: Quiz | null = start.quiz;
  let messages: ChatMessage[] = start.messages;
  let n = 0;
  while (quiz?.practice && n < 30) {
    const r = await say(db, unit, quiz, messages, quiz.practice.asked.blank);
    expect(r.route).toMatch(/^practice:right/u);
    ({quiz, messages} = r);
    n++;
  }
  expect(n).toBe(starterWords(db, unit.id).length);
  const tail = messages.slice(-4).map(m => m.content).join('\n');
  expect(tail).toContain(`Round over: ${n} of ${n} right.`);
  expect(tail).toContain('Now without gaps');
  const note = noteOpening(db, unit.id)!;
  const noteMsg = messages.find(m => m.content.includes(note.excerpt))!; // the first note, with its credit (Review F3)
  expect(noteMsg.content).toContain(note.title);
  expect(noteMsg.aside).toBe(note.credit);
  expect(quiz?.practice).toBeUndefined();
  expect(quiz?.asked).not.toBeNull(); // the word quiz is open
  expect(messages.every(m => m.role === 'user' || m.code)).toBe(true); // no model message anywhere
});

test('a wrong answer: letters on the message, the item comes back later; Stop says practice', async () => {
  const unit = unitOf(de, 'dib-01');
  const start = practiceStart(de, unit, 'English')!;
  const first = start.quiz.practice!.asked;
  const wrong = first.blank.slice(0, -1) + (first.blank.endsWith('x') ? 'y' : 'x');
  const r = await say(de, unit, start.quiz, start.messages, wrong);
  expect(r.route).toBe('practice:wrong');
  const reply = r.messages[r.messages.length - 2]; // the verdict; then the next gap in its own message
  expect(reply.letters).toBeDefined();
  expect(r.messages[r.messages.length - 1].content).toBe(`${r.quiz!.practice!.asked.shown}\n“${r.quiz!.practice!.asked.gloss}”`);
  expect(reply.content).toContain('This one comes back later.');
  expect(r.quiz!.practice!.queue[r.quiz!.practice!.queue.length - 1].key).toBe(first.key);
  expect([r.quiz!.right, r.quiz!.done]).toEqual([0, 1]);
  expect(quizStop(r.quiz!, 'English').content).toBe('Practice stopped: 0 of 1 right.');
});

test('a question mid-round: answered from the course, then the open item again; the round is unchanged', async () => {
  const unit = unitOf(de, 'dib-01');
  const start = practiceStart(de, unit, 'English')!;
  const r = await say(de, unit, start.quiz, start.messages, "hey Beto, how do I say 'where are you from?'");
  expect(r.route).toBe('say:near');
  const texts = r.messages.map(m => m.content);
  expect(texts[texts.length - 3]).toContain('Woher kommst du?');
  expect(texts[texts.length - 3]).toContain('Woher kommen Sie?');
  expect(texts.slice(-2)).toEqual(['Back to our gap:', `${start.quiz.practice!.asked.shown}\n“${start.quiz.practice!.asked.gloss}”`]);
  expect(r.quiz).toBe(start.quiz);
});

test('a hello mid-round: Beto answers in kind and asks the same gap again; nothing is scored', async () => {
  const unit = unitOf(de, 'dib-01');
  const start = practiceStart(de, unit, 'English', {}, true)!;
  expect(start.messages[0].content).toBe(practiceStrings('English').start(true));
  const asked = start.quiz.practice!.asked;
  if (asked.full.toLowerCase().startsWith('hallo')) {
    throw new Error('test needs a first item that is not Hallo');
  }
  const r = await say(de, unit, start.quiz, start.messages, 'Hallo!');
  expect(r.route).toBe('practice:social');
  expect(r.quiz).toBe(start.quiz);
  expect(r.messages.slice(-2).map(m => m.content)).toEqual(['😊 Here you go:', `${asked.shown}\n“${asked.gloss}”`]);
  expect(r.messages.slice(-3).every(m => m.code && !m.letters)).toBe(true);
});

test('a question mid-round with no model and nothing in the course: the notice, then the item again', async () => {
  const unit = unitOf(de, 'dib-01');
  const start = practiceStart(de, unit, 'English')!;
  const r = await say(de, unit, start.quiz, start.messages, 'Why is German so hard? Tell me a story.');
  expect(r.route).toBe('no-model');
  expect(r.messages[r.messages.length - 2].content).toBe('Back to our gap:');
});
