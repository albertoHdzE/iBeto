// Beto's timing (src/pace.ts): its own messages one at a time after a short pause; the rest at once.
import {PACE, paceMs, paced, reveal} from '../src/pace';
import type {ChatMessage} from '../src/llm';

const beto = (content: string): ChatMessage => ({role: 'assistant', content, code: true});
const model: ChatMessage = {role: 'assistant', content: 'from the model'};
const learner: ChatMessage = {role: 'user', content: 'Hallo', code: true};

test('a pause grows with the message, never shorter than min nor longer than max', () => {
  expect(paceMs('')).toBe(PACE.min);
  expect(paceMs('x'.repeat(5000))).toBe(PACE.max);
  const lengths = [0, 20, 60, 120, 200, 400];
  const ms = lengths.map(n => paceMs('x'.repeat(n)));
  expect([...ms].sort((a, b) => a - b)).toEqual(ms);
  expect(ms[ms.length - 1]).toBeGreaterThan(ms[0]);
  expect(PACE.min).toBeGreaterThanOrEqual(400); // not a machine
  expect(PACE.max).toBeLessThanOrEqual(2000); // not a turtle
  expect(paceMs('😊😊')).toBe(paceMs('ab')); // counted in characters, not UTF-16 units
});

test("only Beto's own messages are paced", () => {
  expect(paced(beto('hi'))).toBe(true);
  expect(paced(model)).toBe(false);
  expect(paced(learner)).toBe(false);
});

async function run(msgs: ChatMessage[], live = () => true, hurry = () => false) {
  const log: string[] = [];
  await reveal(msgs, (m, i) => log.push(`show ${i} ${m.content}`), on => log.push(`writing ${on}`), live, hurry,
    async ms => { log.push(`wait ${ms}`); });
  return log;
}

test('in order: a pause with "writing" before each of Beto\'s, none before the others, writing off at the end', async () => {
  expect(await run([learner, model, beto('Right!'), beto('Next gap')])).toEqual([
    'show 0 Hallo', 'show 1 from the model',
    'writing true', `wait ${paceMs('Right!')}`, 'show 2 Right!',
    'writing true', `wait ${paceMs('Next gap')}`, 'show 3 Next gap',
    'writing false']);
});

test('a chat left meanwhile: nothing more is shown; Stop (hurry): the rest at once', async () => {
  let n = 0;
  const log = await run([beto('a'), beto('b'), beto('c')], () => n++ < 1);
  expect(log.filter(l => l.startsWith('show'))).toEqual(['show 0 a']);
  expect(log[log.length - 1]).toBe('writing false');
  const fast = await run([beto('a'), beto('b')], () => true, () => true);
  expect(fast).toEqual(['show 0 a', 'show 1 b', 'writing false']);
});
