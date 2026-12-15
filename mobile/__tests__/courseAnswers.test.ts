// Course answers (src/courseAnswers.ts): code-written, evidence-bound answers to general dative / accusative /
// Perfekt-formation questions. Runs on the course fixture (pack_golden_v2f2aux3.sqlite, Grimm Grammar CC BY);
// defects are planted in temporary copies, never in the fixture.
import path from 'path';
import os from 'os';
import {copyFileSync, mkdtempSync} from 'fs';

import {FIXTURES, nodeDb} from '../test-utils/packDb';
import {courseAnswer, matchCourseQuestion} from '../src/courseAnswers';
import type {Db} from '../src/pack';

const {DatabaseSync} = require('node:sqlite');

const FIXTURE = path.join(FIXTURES, 'pack_golden_v2f2aux3.sqlite');
const db = nodeDb(FIXTURE);

/** A temporary copy of the fixture with `sql` applied (a planted defect). */
function planted(...sql: string[]): Db {
  const file = path.join(mkdtempSync(path.join(os.tmpdir(), 'course-answers-')), 'pack.sqlite');
  copyFileSync(FIXTURE, file);
  const d = new DatabaseSync(file);
  sql.forEach(s => d.exec(s));
  d.close();
  return nodeDb(file);
}

test.each([
  ['When do I use the dative?', 'English', 'who receives', 'Das kleine Mädchen gibt dem alten Mann sein Stückchen Brot.'],
  ['Wann benutze ich den Dativ?', 'Spanish', 'quién recibe', 'Das kleine Mädchen gibt dem alten Mann sein Stückchen Brot.'],
  ['Was ist der Akkusativ?', 'English', 'direct object', 'Aschenputtel verliert ihre Mutter.'],
  ['How do I make the Perfekt?', 'Spanish', 'raíz mach-', 'Was hast du gestern gemacht?'],
  ['¿Cómo se forma el Perfekt?', 'French', 'radical mach-', 'Was hast du gestern gemacht?'],
  ['Was ist der Akkusativ?', 'Italian', 'complemento oggetto', 'Aschenputtel verliert ihre Mutter.'],
  ['What is the accusative?', 'Portuguese', 'objeto direto', 'Aschenputtel verliert ihre Mutter.'],
])('%s with %s selected', (question, language, claim, example) => {
  const answer = courseAnswer(db, language, question)!;
  expect(answer.text).toContain(claim);
  expect(answer.text.split('\n').pop()).toBe(example);
  expect(answer.credit).toContain('Grimm Grammar');
});
test('a why follow-up requires an active example and respects the new locale', () => {
  expect(courseAnswer(db, 'English', 'Why?')).toBeNull();
  expect(courseAnswer(db, 'Spanish', '¿Por qué?', 'dative')?.text).toContain('objeto indirecto');
  expect(courseAnswer(db, 'English', 'Why did my teacher say that?', 'dative')).toBeNull();
});

// --- what must NOT be answered (null = existing turn behaviour) ----------------------------------------------

test.each([
  // a keyword inside an ordinary sentence or a learner sentence
  'Ich gebe dem Kind den Dativ.', 'I always forget the dative.', 'Wir haben gegangen.',
  'Das kleine Mädchen gibt dem alten Mann sein Stückchen Brot.',
  // negated / false-premise
  'When do I not use the dative?', "When don't I use the dative?", 'Is the dative used for the direct object?',
  'Why does German have no accusative?', '¿No se usa el dativo para el objeto directo?',
  'Is the Perfekt formed with the infinitive?',
  // sentence-specific, comparisons, other operations, follow-ups
  "Why is 'dem Kind' dative?", 'What is the dative of Mann?', 'Was ist der Dativ von Mann?',
  'When do I use the dative or the accusative?', 'What is the difference between dative and accusative?',
  'When do I use the dative with mit?', 'How do I make the Perfekt of reparieren?',
  'What is the Perfekt?', 'When do I use the Perfekt?', 'How do I make the dative?',
  'Why?', 'And the accusative?', 'Can you give me another example?', 'Explain it in Spanish',
  // unrelated
  'Wie sagt man good morning?', 'What does Haus mean?', '',
])('%j gets null', q => {
  expect(matchCourseQuestion(q)).toBeNull();
  expect(courseAnswer(db, 'English', q)).toBeNull();
  expect(courseAnswer(db, 'Spanish', q)).toBeNull();
});

test('a very long message is never matched', () => {
  expect(matchCourseQuestion(`${'please '.repeat(30)}when do I use the dative?`)).toBeNull();
});

test('paraphrases and mixed-language input are matched to one topic', () => {
  expect([
    'Can you explain the dative?', 'please explain the dative case to me', 'Erklär mir den Dativ',
    'When do I use the Dativ?', 'Wann benutzt man den dativo?', 'explícame el dativo, por favor',
  ].map(matchCourseQuestion)).toEqual(Array(6).fill('dative'));
  expect(['How is the Perfekt formed?', 'Wie wird das Perfekt gebildet?', '¿Cómo puedo formar el Perfekt?']
    .map(matchCourseQuestion)).toEqual(Array(3).fill('perfekt'));
});

test.each([
  ["UPDATE meta SET value='fr' WHERE key='lang'", 'When do I use the dative?'],
  ["UPDATE source SET license='CC BY-NC' WHERE id='grimm'", 'When do I use the dative?'],
  ["UPDATE source SET url='https://example.com/' WHERE id='grimm'", 'When do I use the dative?'],
  ["DELETE FROM note_chunk WHERE note_id='cas_07' AND body LIKE '%Stückchen Brot%'", 'When do I use the dative?'],
  ["DELETE FROM note_chunk WHERE note_id='vcp_02' AND body LIKE '%machen (make, do)%'", 'How do I make the Perfekt?'],
])('missing evidence or changed provenance: %s', (mutation, question) => {
  expect(courseAnswer(planted(mutation), 'English', question)).toBeNull();
});

test('no answer for an unknown reply language or an absent pack', () => {
  expect(courseAnswer(db, 'Unknown', 'What is the dative?')).toBeNull();
  expect(courseAnswer(null, 'English', 'What is the dative?')).toBeNull();
});
