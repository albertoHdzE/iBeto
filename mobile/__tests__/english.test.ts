// The English preview (assets/packs/en.pack.sqlite, Let's Learn English lessons 1-3, VOA, public domain) through the
// learner path: every chapter completed by code alone, every listed answer accepted with the checker English uses
// (the French rules: punctuation, apostrophe style and a first capital do not matter), wrong forms refused, the
// recordings attached, and English chat never reaching the model.
import path from 'path';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));

import {activity, activityItems, checkItem, isSelfItem, lessonSteps, markDone, unitStatus, type Progress} from '../src/course';
import {course} from '../src/courses';
import {packMatches, packTarget, quizChecker, units, type Db} from '../src/pack';
import {targetName} from '../src/courseStrings';
import * as tutor from '../src/tutor';

const {DatabaseSync} = require('node:sqlite');
const open = (f: string): Db => {
  const d = new DatabaseSync(path.join(__dirname, '..', 'assets', 'packs', f), {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
};
const en = open('en.pack.sqlite');
const ja = open('ja.pack.sqlite');
const check = quizChecker('en');

test('registry: the English preview, a course like any other, named in every reply language', () => {
  expect(course('en')).toMatchObject({chat: 'none', preview: true, script: 'latin', file: 'en.pack.sqlite'});
  expect(targetName('en', 'Spanish')).toBe('inglés');
  expect(targetName('en', 'French')).toBe('anglais');
  expect(packTarget(en)).toBe('en');
  expect(packMatches(en, 'en')).toBe(true);
  expect(packMatches(ja, 'en')).toBe(false);
});

test('three lessons labelled preview, each completed by code alone; every listed answer is accepted', () => {
  const us = units(en);
  expect(us.map(u => u.title)).toEqual([
    'Lesson 1: Welcome! (preview)', "Lesson 2: Hello, I'm Anna! (preview)", "Lesson 3: I'm Here! (preview)"]);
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
        .toEqual([{file: `en/${u.id.slice(4)}-conversation.m4a`}]);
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

test('English chat never reaches the model; the quiz is checked by code and asked in the reply language', async () => {
  const [u] = units(en);
  const ctx = {completion: jest.fn(), stopCompletion: jest.fn()} as never;
  const r = await tutor.turn(ctx, en, 'Spanish', u, null, [], 'Hello!', () => {});
  expect(r.route).toBe('en:unavailable');
  expect((ctx as {completion: jest.Mock}).completion).not.toHaveBeenCalled();
  const q = tutor.quizStart(en, u, 'course', 'Spanish');
  expect(q.message.content).toContain('¿Cómo se escribe "a usually rented room');
  expect(q.message.content).toContain('en inglés?');
  const right = await tutor.turn(null, en, 'Spanish', u, q.quiz, [q.message], 'Apartment', () => {});
  expect(right.route).toBe('quiz:right');
  expect(right.quiz).toMatchObject({right: 1, done: 1});
});
