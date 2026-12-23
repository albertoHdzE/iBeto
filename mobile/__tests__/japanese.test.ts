// The Japanese starter (assets/packs/ja.pack.sqlite, JPN101 preview) through the same learner path as French, its
// answer checker (IME output, unspaced text, combining marks, kanji with readings, punctuation, width variants;
// small kana, long vowels, voicing and script kept distinct), the course registry, and that Japanese never
// reaches the model.
import path from 'path';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));

import {activity, activityItems, checkItem, isSelfItem, lessonSteps, markDone, unitStatus, type Progress} from '../src/course';
import {COURSES, TARGETS, course} from '../src/courses';
import {jaNorm, packMatches, packTarget, quizCheckJapanese as check, units, type Db} from '../src/pack';
import {activeTarget, normalizeSettings} from '../src/settings';
import {targetName} from '../src/courseStrings';
import * as tutor from '../src/tutor';

const {DatabaseSync} = require('node:sqlite');
const open = (f: string): Db => {
  const d = new DatabaseSync(path.join(__dirname, '..', 'assets', 'packs', f), {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
};
const ja = open('ja.pack.sqlite');
const fr = open('fr.pack.sqlite');

test('registry: German, French, the Japanese and English previews and Spanish, from the manifest; course and reply language independent', () => {
  expect(TARGETS).toEqual(['de', 'fr', 'ja', 'en', 'es']);
  expect(course('ja')).toMatchObject({chat: 'none', preview: true, script: 'japanese', file: 'ja.pack.sqlite'});
  expect(course('de')).toMatchObject({chat: 'grounded', preview: false, bundled: null});
  expect(course('xx').id).toBe('de');
  expect(COURSES.every(c => Object.keys(c.names).length === 5)).toBe(true);
  expect(targetName('ja', 'Spanish')).toBe('japonés');
  expect(normalizeSettings({target: 'ja', language: 'French'})).toMatchObject({target: 'ja', language: 'French'});
  expect(normalizeSettings({target: 'klingon'}).target).toBe('de');
  expect(activeTarget('ja', {ja: {}})).toBe('ja');
  expect(activeTarget('ja', {fr: {}})).toBe('de'); // its pack is missing: German, the choice is kept in settings
  expect(packTarget(ja)).toBe('ja');
  expect(packMatches(ja, 'ja')).toBe(true);
  expect(packMatches(ja, 'fr')).toBe(false);
  expect(packMatches(fr, 'ja')).toBe(false);
});

test('the starter is one chapter labelled preview, completed by code alone', () => {
  const [u] = units(ja);
  expect(units(ja)).toHaveLength(1);
  expect(u.title).toMatch(/\(preview\)$/);
  const steps = lessonSteps(ja, u.id);
  expect(steps.map(s => s.kind)).toEqual(['reading', 'reading', 'vocabulary', 'vocabulary', 'vocabulary', 'vocabulary',
    'vocabulary', 'grammar', 'quiz']);
  let progress: Progress = {};
  for (const st of steps) {
    if (st.activityId) {
      const act = activity(ja, st.activityId)!;
      for (const it of activityItems(ja, act.id)) {
        expect(isSelfItem(act, it)).toBe(false);
        for (const a of it.answers) {
          expect([act.id, it.prompt, checkItem(ja, act, it, a).correct]).toEqual([act.id, it.prompt, true]);
        }
      }
    }
    progress = markDone(progress, u.id, st.key);
  }
  expect(unitStatus(ja, u.id, progress)).toMatchObject({complete: true});
});

test('accepted forms are explicit per item: both long-sound spellings for romaji, kana only where kana is asked', () => {
  const ws10 = activityItems(ja, 'jpn-01-ws10');
  expect(ws10.find(i => i.prompt === 'Romaji for: とうきょう')!.answers).toEqual(['tookyoo', 'tōkyō']);
  expect(ws10.find(i => i.prompt === 'Hiragana for: tookyoo (Tokyo)')!.answers).toEqual(['とうきょう']);
  const s = activityItems(ja, 'jpn-01-sentences');
  expect(s[0]).toMatchObject({answers: ['わたしはたなかです。'], reference: expect.stringContaining('私は田中です。')});
  expect(s[1]).toMatchObject({prompt: 'Read the kanji: 私は田中です。 Type the sentence in hiragana.', answers: ['わたしはたなかです。']});
});

test('IME output, unspaced or spaced text, punctuation and width variants are read alike', () => {
  const t = ['わたしはたなかです。'];
  expect(check(t, 'わたしはたなかです。')).toBe('right');
  expect(check(t, 'わたしは たなかです')).toBe('right'); // a space after the particle (worksheets p. 9), no final 。
  expect(check(t, 'わたしは　たなかです．')).toBe('right'); // ideographic space, full-width stop
  expect(check(['とうきょう'], 'とうきょう ')).toBe('right');
  expect(check(['tookyoo', 'tōkyō'], 'Ｔｏｏｋｙｏｏ')).toBe('right'); // full-width latin from the IME
  expect(check(['tookyoo', 'tōkyō'], 'tōkyō')).toBe('right');
  expect(check(['tookyoo', 'tōkyō'], 'tokyo')).toBe('wrong'); // a long sound must be written
  expect(check(['私は田中です。'], '私は田中です')).toBe('right'); // kanji form
});

test('combining voicing marks join their kana; half-width katakana is still katakana', () => {
  const combining = 'か\u3099くせい'; // か + combining voiced mark, as some keyboards send it
  expect(combining).not.toBe('がくせい');
  expect(jaNorm(combining)).toBe('がくせい');
  expect(check(['がくせい'], combining)).toBe('right');
  expect(check(['ごご'], 'こ\u3099こ\u3099')).toBe('right');
  expect(check(['ぱん'], 'は\u309aん')).toBe('right'); // combining semi-voiced mark
  expect(check(['がくせい'], 'ｶﾞｸｾｲ')).toBe('script');
});

test('small kana, long vowels, voicing and script stay distinct, each with its reason', () => {
  expect(check(['きって'], 'きつて')).toBe('small');
  expect(check(['おちゃ'], 'おちや')).toBe('small');
  expect(check(['じしょ'], 'じしよ')).toBe('small');
  expect(check(['ごご'], 'ここ')).toBe('voicing');
  expect(check(['かぐ'], 'かく')).toBe('voicing');
  expect(check(['とうきょう'], 'ときょう')).toBe('wrong'); // long vowel missing
  expect(check(['とおい'], 'とうい')).toBe('wrong'); // a different long-vowel spelling is another word
  expect(check(['おかあさん'], 'おかさん')).toBe('wrong');
  expect(check(['あい'], 'アイ')).toBe('script');
  expect(check(['あい'], 'ai')).toBe('script');
  expect(check(['ai'], 'あい')).toBe('script');
  expect(check(['わたしはたなかです。'], 'わたしわたなかです')).toBe('wrong'); // particle は written わ
  expect(check(['あい'], '')).toBe('wrong');
});

test('in the lesson screen grading: wrong forms are not counted right', () => {
  const act = activity(ja, 'jpn-01-ws4')!;
  const it = activityItems(ja, act.id).find(i => i.answers[0] === 'きって')!;
  expect(checkItem(ja, act, it, 'きって')).toMatchObject({verdict: 'right', correct: true});
  expect(checkItem(ja, act, it, 'きつて')).toMatchObject({verdict: 'small', correct: false});
  expect(checkItem(ja, act, it, 'キッテ')).toMatchObject({verdict: 'script', correct: false});
});

test('Japanese chat never reaches the model; the quiz is checked by code with the Japanese checker', async () => {
  const [u] = units(ja);
  const ctx = {completion: jest.fn(), stopCompletion: jest.fn()} as never;
  const r = await tutor.turn(ctx, ja, 'English', u, null, [], 'こんにちは', () => {});
  expect(r.route).toBe('ja:unavailable');
  expect(r.messages[r.messages.length - 1].content).toMatch(/^Open chat in Japanese is not available/);
  expect((ctx as {completion: jest.Mock}).completion).not.toHaveBeenCalled();
  const q = tutor.quizStart(ja, u, 'course', 'Spanish');
  expect(q.message.content).toContain('¿Cómo se escribe "love" en japonés?');
  const wrong = await tutor.turn(null, ja, 'Spanish', u, q.quiz, [q.message], 'アイ', () => {});
  expect(wrong.route).toBe('quiz:script');
  expect(wrong.quiz).toMatchObject({right: 0, done: 1});
  const right = await tutor.turn(null, ja, 'Spanish', u, wrong.quiz, wrong.messages, 'おい', () => {});
  expect(right.route).toBe('quiz:right');
  expect(right.quiz).toMatchObject({right: 1, done: 2});
});
