// The English preview (assets/packs/en.pack.sqlite, Let's Learn English lessons 1-45, VOA, public domain) through the
// learner path: every chapter completed by code alone, every listed answer accepted with the checker English uses
// (the French rules: punctuation, apostrophe style and a first capital do not matter), wrong forms refused, the
// recordings attached, English practice chat through the shared practice prompt (ibeto/prompts/practice.md), and
// a phone voice for the word cards.
import path from 'path';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));

import {activity, activityItems, checkItem, isSelfItem, lessonSteps, markDone, unitStatus, type Progress} from '../src/course';
import {course} from '../src/courses';
import {packMatches, packTarget, quizChecker, units, type Db} from '../src/pack';
import {targetName} from '../src/courseStrings';
import * as tutor from '../src/tutor';
import {PRACTICE_PROMPT, SYSTEM_PROMPT} from '../src/generated/systemPrompt';
import {otherCourseStrings} from '../src/courseStrings';

const {DatabaseSync} = require('node:sqlite');
const open = (f: string): Db => {
  const d = new DatabaseSync(path.join(__dirname, '..', 'assets', 'packs', f), {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
};
const en = open('en.pack.sqlite');
const ja = open('ja.pack.sqlite');
const check = quizChecker('en');

test('registry: the English preview, a course like any other, named in every reply language', () => {
  expect(course('en')).toMatchObject({chat: 'practice', preview: true, script: 'latin', file: 'en.pack.sqlite'});
  expect(targetName('en', 'Spanish')).toBe('inglés');
  expect(targetName('en', 'French')).toBe('anglais');
  expect(packTarget(en)).toBe('en');
  expect(packMatches(en, 'en')).toBe(true);
  expect(packMatches(ja, 'en')).toBe(false);
});

test('Level 1 lessons 1-52 and Level 2 lessons 1-14 labelled preview, each completed by code alone; every listed answer is accepted', () => {
  const us = units(en);
  expect(us.map(u => u.title)).toEqual([
    'Lesson 1: Welcome! (preview)', "Lesson 2: Hello, I'm Anna! (preview)", "Lesson 3: I'm Here! (preview)",
    'Lesson 4: What Is It? (preview)', 'Lesson 5: Where Are You? (preview)', 'Lesson 6: Where Is the Gym? (preview)',
    'Lesson 7: What Are You Doing? (preview)', 'Lesson 8: Are You Busy? (preview)', 'Lesson 9: Is It Cold? (preview)',
    'Lesson 10: Come Over to My Place (preview)', 'Lesson 11: This Is My Neighborhood (preview)',
    'Lesson 12: Meet My Family (preview)', 'Lesson 13: Happy Birthday, William Shakespeare! (preview)',
    'Lesson 14: How About This? (preview)', 'Lesson 15: I Love People-Watching! (preview)',
    'Lesson 16: Where Are You From? (preview)', 'Lesson 17: Are You Free on Friday? (preview)',
    'Lesson 18: She Always Does That (preview)', 'Lesson 19: When Do I Start? (preview)',
    'Lesson 20: What Can You Do? (preview)', 'Lesson 21: Can You Come to the Party? (preview)',
    'Lesson 22: Next Summer (preview)', 'Lesson 23: What Do You Want? (preview)',
    'Lesson 24: Yesterday Was Amazing! (preview)', 'Lesson 25: Watch Out! (preview)',
    'Lesson 26: This Game Is Fun! (preview)', "Lesson 27: I Can't Come In (preview)", 'Lesson 28: I Passed It! (preview)',
    'Lesson 29: A Long Time Ago (preview)', 'Lesson 30: Rolling on the River (preview)',
    'Lesson 31: Take Me Out to the Ball Game (preview)', 'Lesson 32: Welcome to the Treehouse! (preview)',
    "Lesson 33: Learning America's Sport (preview)", 'Lesson 34: What Will I Do? (preview)',
    'Lesson 35: Let’s Make Dinner! (preview)', 'Lesson 36: I Can Fix This! (preview)',
    "Lesson 37: Let's Agree to Disagree (preview)", "Lesson 38: She's My Best Friend! (preview)",
    'Lesson 39: It’s Unbelievable! (preview)', 'Lesson 40: The Woods Are Alive (preview)',
    'Lesson 41: Teamwork Works Best With a Team (preview)', 'Lesson 42: I Was Minding My Own Business (preview)',
    'Lesson 43: Time for Plan B (preview)', 'Lesson 44: Making Healthy Choices (preview)',
    'Lesson 45: This Land is Your Land (preview)', 'Lesson 46: May I Borrow That? (preview)',
    'Lesson 47: How Can I Help? (preview)', 'Lesson 48: Have You Ever ...? (preview)',
    'Lesson 49: Operation Spy! (preview)', 'Lesson 50: Back to School (preview)',
    'Lesson 51: A Good Habit (preview)', 'Lesson 52: Taking Chances (preview)',
    'Level 2, Lesson 1: Budget Cuts (preview)', 'Level 2, Lesson 2: The Interview (preview)',
    'Level 2, Lesson 3: He Said - She Said (preview)',
    'Level 2, Lesson 4: Run Away With the Circus! (preview)', 'Level 2, Lesson 5: Greatest Vacation of All Time (preview)',
    'Level 2, Lesson 6: Will It Float? (preview)', 'Level 2, Lesson 7: Tip Your Tour Guide (preview)',
    'Level 2, Lesson 8: The Best Barbecue (preview)', 'Level 2, Lesson 9: Pets Are Family, Too! (preview)',
    'Level 2, Lesson 10: Visit to Peru (preview)', 'Level 2, Lesson 11: The Big Snow (preview)',
    'Level 2, Lesson 12: Run! Bees! (preview)', 'Level 2, Lesson 13: Save the Bees! (preview)',
    'Level 2, Lesson 14: Made for Each Other (preview)']);
  for (const u of us) {
    const steps = lessonSteps(en, u.id);
    expect(steps[0].kind).toBe('reading');
    expect(steps[steps.length - 1].kind).toBe('quiz');
    let progress: Progress = {};
    for (const st of steps) {
      if (st.activityId) {
        const act = activity(en, st.activityId)!;
        for (const it of activityItems(en, act.id)) {
          if (isSelfItem(act, it)) {
            expect(it.reference || it.cues).toBeTruthy();
            continue;
          }
          for (const a of it.answers) {
            expect([act.id, it.prompt, checkItem(en, act, it, a).correct]).toEqual([act.id, it.prompt, true]);
          }
        }
      }
      progress = markDone(progress, u.id, st.key);
    }
    expect(unitStatus(en, u.id, progress)).toMatchObject({complete: true});
  }
});

test('the listening step comes before the transcript, and both listening exercises carry the recording', () => {
  for (const u of units(en)) {
    const keys = lessonSteps(en, u.id).map(s => s.key);
    expect(keys.indexOf(`${u.id}-listen`)).toBeLessThan(keys.indexOf(`${u.id}-conversation`));
    for (const id of [`${u.id}-listen`, `${u.id}-grammar`]) {
      expect(en.all('SELECT a.file FROM activity t JOIN audio a ON a.id = t.audio_id WHERE t.id = ?', [id]))
        .toEqual([{file: `en/${u.id.startsWith('lle-') ? u.id.slice(4) : u.id}-conversation.m4a`}]);  // Level 2: lle2-lNN
    }
  }
});

test('contractions: the publisher key, any apostrophe; the long form is not the short form', () => {
  const act = activity(en, 'lle-l03-contractions')!;
  const it = activityItems(en, act.id)[0];
  expect(it.answers).toEqual(['She’s']);
  expect(checkItem(en, act, it, "She's")).toMatchObject({verdict: 'right', correct: true});
  expect(checkItem(en, act, it, 'she’s')).toMatchObject({verdict: 'right', correct: true});
  expect(checkItem(en, act, it, 'She is')).toMatchObject({correct: false});
  expect(checkItem(en, act, it, 'Shes')).toMatchObject({correct: false});
});

test('English answers: case, punctuation and accents', () => {
  expect(check(['Street'], 'street')).toBe('right');
  expect(check(['apartment'], 'Apartment.')).toBe('right');
  expect(check(['I'], 'i')).toBe('right');
  expect(check(['are'], 'ARE')).toBe('case');
  expect(check(['café'], 'cafe')).toBe('accent');
  expect(check(['apartment'], 'apartmant')).toBe('wrong');
  expect(check(['apartment'], 'the apartment')).toBe('wrong');
  expect(check(['apartment'], '')).toBe('wrong');
});

test('English chat: the practice prompt for English with the chapter cues; quiz answers still checked by code', async () => {
  const [u] = units(en);
  const sent: {role: string; content: string}[][] = [];
  const ctx = {completion: async (p: {messages: {role: string; content: string}[]}) => {
    sent.push(p.messages);
    return {content: 'Hi! Nice to meet you.', timings: {predicted_per_second: 4, predicted_n: 5}};
  }} as never;
  const r = await tutor.turn(ctx, en, 'Spanish', u, null, [], 'Hello!', () => {});
  expect(r.route).toBe('en:model');
  const system = sent[0][0].content;
  expect(system).toContain('You are the English conversation partner');
  expect(system).toContain('Write every instruction, question, explanation and correction in Spanish');
  expect(system).not.toMatch(/\{target\}|\{language\}|French|German/u);
  expect(system).not.toContain(SYSTEM_PROMPT);
  expect(system).toContain('Chapter words (English = English definition, from the course): ');
  expect(system).toContain('meet = to see and speak to someone for the first time');
  expect(r.messages[r.messages.length - 1]).toEqual({role: 'assistant', content: 'Hi! Nice to meet you.',
    aside: otherCourseStrings('Spanish').practiceAside('inglés')});
  // no model loaded: the app says so by code
  expect((await tutor.turn(null, en, 'Spanish', u, null, [], 'Hello!', () => {})).route).toBe('no-model');
  const q = tutor.quizStart(en, u, 'course', 'Spanish');
  expect(q.message.content).toContain('¿Cómo se escribe "a usually rented room');
  expect(q.message.content).toContain('en inglés?');
  const right = await tutor.turn(null, en, 'Spanish', u, q.quiz, [q.message], 'Apartment', () => {});
  expect(right.route).toBe('quiz:right');
  expect(right.quiz).toMatchObject({right: 1, done: 1});
});

test('the shared practice prompt renders French exactly as the French-only prompt did', () => {
  const {practiceSetup} = require('../src/llm');
  expect(PRACTICE_PROMPT).toContain('{target}');
  const fr = practiceSetup(PRACTICE_PROMPT, 'French', 'Spanish', null);
  expect(fr.startsWith('You are the French conversation partner in an offline beginner vocabulary course.\n' +
    'Write every instruction, question, explanation and correction in Spanish, even when the\n' +
    'learner writes in French. French appears only in the phrases being practiced.')).toBe(true);
  expect(fr).toContain('Questions about grammar are about French grammar.');
});
