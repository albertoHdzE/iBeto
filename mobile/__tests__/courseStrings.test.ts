// The app's code-written course and quiz messages in the reply language (src/courseStrings.ts): English is
// byte-identical to the strings the app always wrote, every reply language has its own wording, unknown ones
// fall back to English, source data (titles, cues, German answers) is quoted unchanged, and the quiz scoring
// does not depend on the language.
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import {courseLocale, courseStrings, germanQuizStrings, practiceStrings} from '../src/courseStrings';
import {REPLY_LANGUAGES} from '../src/settings';
import {quizItems, units, type Db, type QuizVerdict, type Unit} from '../src/pack';
import {lessonLeft, lessonStarted, modelAbsentSays, quizStart, quizStop, turn, type Quiz} from '../src/tutor';
import {aux4Db} from '../test-utils/packDb';

const VERDICTS: QuizVerdict[] = ['right', 'case', 'article', 'wrong'];
const NON_ENGLISH = REPLY_LANGUAGES.map(([, n]) => n).filter(n => n !== 'English');
// how each locale says the cue is English
const ENGLISH_WORD: Record<string, string> = {Spanish: 'inglés', French: 'anglais', Italian: 'inglese', Portuguese: 'inglês'};
const GERMAN_WORD: Record<string, string> = {Spanish: 'alemán', French: 'allemand', Italian: 'tedesco', Portuguese: 'alemão'};

const TITLE = 'Kapitel 7: Ä/ö "Test" — 7';  // source data: must come back exactly as given
const unit = {id: 'u7', title: TITLE, level: 'A1', course: 'C'} as unknown as Unit;

test('English (and no language) is exactly what the app wrote before', () => {
  for (const lang of ['English', undefined]) {
    expect(lessonStarted(unit, lang).content).toBe(
      `Hi! 👋 Today: ${TITLE}. Have a look at its words first; I'll be right here.`);
    expect(lessonStarted(unit, lang, false).content).toBe(`Hi! 👋 Back to ${TITLE}. Let's warm up with its words.`);
    expect(lessonLeft(unit, lang).content).toBe(`You left ${TITLE}. Tap the course name at the top to pick a chapter.`);
    expect(quizStop({queue: [], asked: null, right: 2, done: 5}, lang).content).toBe('Quiz over: 2 of 5 right.');
    expect(quizStart({all: () => []}, unit, 'course', lang).message.content).toBe(
      `${TITLE} has no words to practise. Its grammar notes are in Chapters (tap the course name at the top).`);
    expect(modelAbsentSays(null, null, lang)).toBe("The AI tutor is not ready, so I can't answer that yet " +
      '(see the status above). Meanwhile, get the language pack above for the course.');
  }
  const g = germanQuizStrings('English');
  expect(g.ask('hungry')).toBe('How do you say "hungry" in German?');
  expect(VERDICTS.map(v => g.says[v]('der Hund'))).toEqual(['Right! der Hund',
    'Right, but mind the capital letters: der Hund', 'Almost: German nouns go with their article: der Hund',
    'Not quite. The course says: der Hund']);
  expect(courseStrings('English').lastWord).toBe('That was the last word.');
});

test('every reply language has its own wording; unknown, empty or missing languages fall back to English', () => {
  const en = courseStrings('English');
  for (const [, name] of REPLY_LANGUAGES) {
    expect(courseLocale(name)).toBe(name);
  }
  for (const name of NON_ENGLISH) {
    const s = courseStrings(name);
    for (const w of [true, false]) {
      expect(practiceStrings(name).hello(TITLE, w)).not.toBe(practiceStrings('English').hello(TITLE, w));
    }
    expect(s.lastWord).not.toBe(en.lastWord);
    expect(s.absentCourse).not.toBe(en.absentCourse);
  }
  for (const odd of ['German', 'spanish', '', '  ', null, undefined, 'Klingon']) {
    expect(courseStrings(odd)).toBe(en);
    expect(germanQuizStrings(odd)).toBe(germanQuizStrings('English'));
  }
});

test('course messages: the title is quoted unchanged, screen names keep their UI names, no removed button is named', () => {
  for (const [, name] of REPLY_LANGUAGES) {
    const s = courseStrings(name);
    const hello = [true, false].map(w => practiceStrings(name).hello(TITLE, w));
    for (const msg of [...hello, s.lessonLeft(TITLE), s.quizEmpty(TITLE), s.quizStart(TITLE, 'ASK')]) {
      expect(msg).toContain(TITLE);
    }
    // the chat has no Quiz, Lessons or Path button any more (2026-12-17: the class screen holds them)
    for (const msg of [...hello, s.lessonLeft(TITLE), s.quizEmpty(TITLE), s.absentCourse]) {
      expect(msg).not.toMatch(/\b(Quiz|Lessons|Path)\b/u);
    }
    expect(s.quizEmpty(TITLE)).toContain('Chapters');
    expect(s.quizStart(TITLE, 'ASK')).toContain('ASK');
    expect(s.quizStop(3, 8)).toMatch(/\b3\b[^\d]*\b8\b/u);
    expect(s.modelAbsent('THEN')).toMatch(/THEN$/u);
    expect(s.absentQuizOpen('ASK')).toContain('ASK');
  }
});

test('quiz question: the cue is quoted unchanged, and outside English it says the cue is English', () => {
  const cue = "I'm hungry";
  expect(germanQuizStrings('English').ask(cue)).not.toMatch(/\(/u);  // no note in English
  for (const name of NON_ENGLISH) {
    const ask = germanQuizStrings(name).ask(cue);
    expect(ask).toContain(cue);
    expect(ask).toContain(ENGLISH_WORD[name]);
    expect(ask).toContain(GERMAN_WORD[name]);
  }
});

test('quiz feedback: every verdict in every language quotes the course answers unchanged', () => {
  const answers = 'der Hund / die Hunde';
  for (const [, name] of REPLY_LANGUAGES) {
    const says = germanQuizStrings(name).says;
    const all = VERDICTS.map(v => says[v](answers));
    all.forEach(m => expect(m).toContain(answers));
    expect(new Set(all).size).toBe(VERDICTS.length);
    // the article rule is stated as German's, not as a rule of every language
    expect(says.article(answers)).toContain(name === 'English' ? 'German' : GERMAN_WORD[name]);
  }
});

// Through tutor.ts with the test pack: same quiz, same scoring, only the wording changes.
const pack = aux4Db({topics: 1});
const quizUnit = () => units(pack).find(u => quizItems(pack, u.id).length > 0)!;

test('an empty chapter gets the notice in the reply language', () => {
  const empty: Db = {all: () => []};
  const q = quizStart(empty, unit, 'random', 'French');
  expect(q.quiz).toBeNull();
  expect(q.message.code).toBe(true);
  expect(q.message.content).toBe(courseStrings('French').quizEmpty(TITLE));
});

test('a Spanish quiz asks, scores and ends exactly like the English one', async () => {
  const u = quizUnit();
  const en = quizStart(pack, u, 'course', 'English');
  const es = quizStart(pack, u, 'course', 'Spanish');
  expect(es.quiz).toEqual(en.quiz);
  const first = es.quiz!.asked!;
  expect(es.message.content).toBe(courseStrings('Spanish').quizStart(u.title, germanQuizStrings('Spanish').ask(first[0])));
  for (const answer of [first[1][0], 'zzz']) {
    const rEn = await turn(null, pack, 'English', u, en.quiz, [en.message], answer, () => {});
    const rEs = await turn(null, pack, 'Spanish', u, es.quiz, [es.message], answer, () => {});
    expect(rEs.route).toBe(rEn.route);
    expect(rEs.quiz).toEqual(rEn.quiz);
    const v = rEs.route.replace('quiz:', '') as QuizVerdict;
    const said = rEs.messages[rEs.messages.length - 1];
    expect(said.code).toBe(true);
    expect(said.content.startsWith(germanQuizStrings('Spanish').says[v](first[1].join(' / ')))).toBe(true);
  }
  // the last word
  const last: Quiz = {queue: [], asked: first, right: 0, done: 0};
  const r = await turn(null, pack, 'Italian', u, last, [], first[1][0], () => {});
  // the quiz's last word, then Beto goes on with the chapter's plan (src/lessonPlan.ts): the quiz step is marked done
  expect(r.messages.some(m => /\n\nEra l'ultima parola\.$/u.test(m.content))).toBe(true);
  expect(r.marks).toEqual([{unit: u.id, key: 'quiz', result: {right: 1, total: 1}}]);
  expect(r.quiz).toEqual({queue: [], asked: null, right: 1, done: 1});
  expect(quizStop(r.quiz!, 'Portuguese').content).toBe('Fim do quiz: 1 de 1 respostas certas.');
});

test('no model: the notice is in the reply language and keeps the open quiz word', async () => {
  const u = quizUnit();
  const q = quizStart(pack, u, 'course', 'Portuguese');
  const r = await turn(null, pack, 'Portuguese', u, q.quiz, [q.message], 'Is this right?', () => {});
  expect(r.route).toBe('no-model');
  const said = r.messages[r.messages.length - 1];
  expect(said.content).toBe(modelAbsentSays(pack, q.quiz, 'Portuguese'));
  expect(said.content).toContain(q.quiz!.asked![0]);
  expect(said.content).toContain(courseStrings('Portuguese').absentQuizOpen(''));
  expect(modelAbsentSays(pack, null, 'French')).toContain(courseStrings('French').absentCourse);
  expect(modelAbsentSays(null, null, 'Spanish')).toContain(courseStrings('Spanish').absentNoPack);
});
