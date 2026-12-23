// The Spanish course (assets/packs/es.pack.sqlite, Trayectos Vol. 1 modules 0-3, COERLL, CC BY-SA 4.0) through the
// learner path: every unit completed by code alone, every listed answer accepted with the checker Spanish uses (the
// French rules, with ¿ and ¡ as punctuation), wrong forms refused with their reason, each unit's quiz drawn from its
// own graded items, and chat kept off (no Spanish evaluation of the device model yet).
import path from 'path';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));

import {activity, activityItems, checkItem, isSelfItem, lessonSteps, markDone, unitStatus, type Progress} from '../src/course';
import {course} from '../src/courses';
import {packMatches, packTarget, quizChecker, quizCheckFrench, units, type Db} from '../src/pack';
import {targetName} from '../src/courseStrings';
import * as tutor from '../src/tutor';

const {DatabaseSync} = require('node:sqlite');
const open = (f: string): Db => {
  const d = new DatabaseSync(path.join(__dirname, '..', 'assets', 'packs', f), {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
};
const es = open('es.pack.sqlite');
const en = open('en.pack.sqlite');
const check = quizChecker('es');

test('registry: the Spanish course, chat off, named in every reply language', () => {
  expect(course('es')).toMatchObject({chat: 'none', preview: false, script: 'latin', file: 'es.pack.sqlite'});
  expect(targetName('es', 'English')).toBe('Spanish');
  expect(targetName('es', 'Spanish')).toBe('español');
  expect(targetName('es', 'French')).toBe('espagnol');
  expect(packTarget(es)).toBe('es');
  expect(packMatches(es, 'es')).toBe(true);
  expect(packMatches(en, 'es')).toBe(false);
});

test('modules 0-3: 31 units, each completed by code alone; every listed answer is accepted', () => {
  const us = units(es);
  expect(us.length).toBe(31);
  expect(us[0].title).toBe('Módulo introductorio · A conocernos');
  expect(new Set(us.map(u => u.level))).toEqual(new Set(['1'])); // the chapter list says "Level {level}"
  expect(new Set(us.map(u => u.title.split(' · ')[0]))).toEqual(new Set(['Módulo introductorio', 'Módulo 1', 'Módulo 2', 'Módulo 3']));
  let quizzes = 0;
  for (const u of us) {
    const steps = lessonSteps(es, u.id);
    expect(steps.length).toBeGreaterThan(0);
    let progress: Progress = {};
    for (const st of steps) {
      if (st.activityId) {
        const act = activity(es, st.activityId)!;
        for (const it of activityItems(es, act.id)) {
          if (isSelfItem(act, it)) {
            expect(it.reference || it.cues).toBeTruthy();
            continue;
          }
          for (const a of it.answers) {
            expect([act.id, it.prompt, checkItem(es, act, it, a).correct]).toEqual([act.id, it.prompt, true]);
          }
        }
      }
      progress = markDone(progress, u.id, st.key);
    }
    expect(unitStatus(es, u.id, progress)).toMatchObject({complete: true});
    if (steps[steps.length - 1].kind === 'quiz') {
      quizzes += 1;
    }
  }
  expect(quizzes).toBe(28);
});

test('the unit quiz: the unit\'s own graded items with their instructions; a listening task needs its recording, so it is left out', () => {
  const quiz = activityItems(es, 'tr-3-05-quiz');
  expect(quiz.length).toBe(6);
  expect(quiz[0].prompt).toBe('Type the indirect object pronoun that fits (me, te, le, nos, os, les).\nA Julia ____ gusta el chocolate.');
  const own = activityItems(es, 'tr-3-05-p99').map(i => i.prompt);
  expect(own).toContain(quiz[0].prompt.split('\n')[1]);
  expect(quiz.some(i => i.prompt.includes('Verónica'))).toBe(false);
  // a vocabulary list keeps its task without "listen to the recording above" (the quiz has no recording)
  const words = activityItems(es, 'tr-0-02-quiz');
  expect(words[0].prompt).toBe('Give the Spanish for each English expression, as the list has it.\nGood morning.');
  expect(words.every(i => !i.prompt.includes('recording above'))).toBe(true);
  // a spelled word keeps its own recording
  expect(activityItems(es, 'tr-0-06-quiz').filter(i => i.audioFile).length).toBe(2);
});

test('Spanish answers: ¿ ¡ and the first capital do not matter; accents and ñ count', () => {
  expect(quizChecker('es')).toBe(quizCheckFrench);
  expect(check(['¿Cómo te llamas?'], 'Cómo te llamas')).toBe('right');
  expect(check(['¿Cómo te llamas?'], 'cómo te llamas?')).toBe('right');
  expect(check(['¡Hola!'], 'hola')).toBe('right');
  expect(check(['Cómo'], '¿cómo')).toBe('right');
  expect(check(['¿Cómo te llamas?'], 'Como te llamas')).toBe('accent');
  expect(check(['el niño'], 'el nino')).toBe('accent');
  expect(check(['el señor'], 'El señor.')).toBe('right');
  expect(check(['Buenos días.'], 'BUENOS DÍAS')).toBe('case');
  expect(check(['estudian'], 'estudia')).toBe('wrong');
  expect(check(['la pizarra'], 'pizarra')).toBe('wrong');
  expect(check(['la pizarra'], '')).toBe('wrong');
  // German's checker would have refused a lower-case noun answer and applied its article rule
  const act = activity(es, 'tr-0-02-v1')!;
  const it = activityItems(es, act.id)[0];
  expect(checkItem(es, act, it, 'buenos dias')).toMatchObject({verdict: 'accent', correct: false});
  expect(checkItem(es, act, it, 'buenos días')).toMatchObject({verdict: 'right', correct: true});
});

test('Spanish chat never reaches the model; the chat quiz is checked by code with the Spanish checker', async () => {
  const u = units(es).find(x => x.id === 'tr-0-02')!;
  const ctx = {completion: jest.fn(), stopCompletion: jest.fn()} as never;
  const r = await tutor.turn(ctx, es, 'English', u, null, [], 'Hola', () => {});
  expect(r.route).toBe('es:unavailable');
  expect((ctx as {completion: jest.Mock}).completion).not.toHaveBeenCalled();
  const q = tutor.quizStart(es, u, 'course', 'English');
  expect(q.quiz).not.toBeNull();
  const target = q.quiz!.asked![1][0];
  const bare = target.replace(/[¿?¡!.]/gu, '');
  const right = await tutor.turn(null, es, 'English', u, q.quiz, [q.message], bare, () => {});
  expect(right.route).toBe('quiz:right');
  expect(right.quiz).toMatchObject({right: 1, done: 1});
});

test('a unit without a word list opens its steps, not an empty Words screen', () => {
  const {chapterHasWords, chapterAtoms} = require('../src/lessonPlan');
  const {practiceStrings} = require('../src/courseStrings');
  const withWords = units(es).filter(u => chapterHasWords(es, u.id)).map(u => u.id);
  expect(withWords.length).toBe(13);
  expect(chapterHasWords(es, 'tr-0-01')).toBe(false);
  expect(chapterHasWords(es, 'tr-0-02')).toBe(true);
  expect(chapterAtoms(es, 'tr-0-01').some((a: {kind: string}) => a.kind === 'words')).toBe(false);
  const u = units(es).find(x => x.id === 'tr-0-01')!;
  for (const lang of ['English', 'Spanish', 'French', 'Italian', 'Portuguese']) {
    const m = tutor.lessonStartedSteps(u, lang);
    expect(m.code).toBe(true);
    expect(m.content).toContain('A conocernos');
    expect(m.content).toBe(practiceStrings(lang).helloSteps(u.title));
  }
  expect(tutor.lessonStartedSteps(u, 'Spanish').content).toContain('no tiene lista de palabras');
});
