// §28.3: what the model sees. App-written messages and asides (chapter pointer, check footer) never reach it, and
// a line only code may write is dropped from its reply. Measured on the phone: with the pointer in the history,
// Granite wrote "From the course: Kapitel 2: Die Familie teaches this" (no such chapter).
jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/tmp'}));

import {modelHistory, withoutCodeLines, type ChatMessage} from '../src/llm';

test('modelHistory drops code messages and asides', () => {
  const h: ChatMessage[] = [
    {role: 'assistant', content: 'Lesson: Kapitel 2.', code: true},
    {role: 'user', content: 'How do modal verbs work?'},
    {role: 'assistant', content: 'Modal verbs ...', aside: 'From the course: Kapitel 4 teaches this (Modalverben).'},
    {role: 'user', content: 'das Haus', code: true},
    {role: 'assistant', content: 'Right! das Haus', code: true},
  ];
  const seen = modelHistory(h);
  expect(seen).toEqual([
    {role: 'user', content: 'How do modal verbs work?'},
    {role: 'assistant', content: 'Modal verbs ...'},
  ]);
  expect(JSON.stringify(seen)).not.toContain('From the course');
});

test('withoutCodeLines drops pointer and footer lines the model writes', () => {
  const t = 'Das Perfekt uses haben or sein.\n\nFrom the course: Kapitel 2: Die Familie teaches this (Das Perfekt).\n' +
    "(Checked by Beto's language pack, not by the AI model.)";
  expect(withoutCodeLines(t)).toBe('Das Perfekt uses haben or sein.');
  expect(withoutCodeLines('Plain answer.')).toBe('Plain answer.');
});

// §29 (Review 7 F3): the copied pointer however the model dresses it
test.each([
  '**From the course:** Kapitel 9 teaches this (Der Dativ).', '- From the course: Kapitel 9 teaches this.',
  '*From the course: Kapitel 9*', '> From the course: Kapitel 9', 'From the Course: Kapitel 9',
  'Del curso: Kapitel 9 enseña esto (Der Dativ).', 'See Kapitel 9, which teaches this (Der Dativ).',
  '_(Checked by iBeto\'s language pack, not by the AI model.)_',
  '_(Checked by Beto\'s language pack, not by the AI model.)_', 'Checked by Beto: the sentence has an error.',
])('withoutCodeLines drops %j', line => {
  expect(withoutCodeLines(`Der Dativ marks the indirect object.\n${line}`)).toBe('Der Dativ marks the indirect object.');
});

// What the model is sent (§29): a fake context records the system prompt of each completion.
import {aux4Db, FIXTURES} from '../test-utils/packDb';
import {TOPIC_PROMPT} from '../src/generated/systemPrompt';
import {quizItems, units, VERDICT_FOOTER, type Db, type Unit} from '../src/pack';
import {modelAbsentSays, prepareModel, quizStart, turn, type ModelIO, type ModelPhase, type Quiz} from '../src/tutor';

const pack = aux4Db({topics: 1});
function fakeCtx(sent: string[]) {
  return {completion: async (p: {messages: {role: string; content: string}[]}) => {
    sent.push(p.messages[0].content);
    return {content: 'From the course: Kapitel 2: Die Familie teaches this.\nOK.', timings: {}};
  }} as never;
}

test('a topic question gets its note and the topic prompt; the reply keeps no copied pointer, raw does', async () => {
  const sent: string[] = [];
  const r = await turn(fakeCtx(sent), pack, 'English', null, null, [], 'How do modal verbs work?', () => {});
  expect(r.route).toBe('model:topic');
  expect(sent[0]).toContain(TOPIC_PROMPT);
  expect(sent[0]).toContain('Grammar note (');
  expect(r.messages[r.messages.length - 1].content).toBe('OK.');
  expect(r.raw).toContain('From the course');
});

test('"Why?" after a haben/sein verdict is grounded on the auxiliary rule; without a verdict it is not', async () => {
  const verdict = [{role: 'user' as const, content: 'Wir haben gestern ins Kino gegangen.'},
    {role: 'assistant' as const, content: 'Not quite: ...', aside: VERDICT_FOOTER}];
  const sent: string[] = [];
  const r = await turn(fakeCtx(sent), pack, 'English', null, null, verdict, 'Why?', () => {});
  expect(r.route).toBe('model:why');
  expect(sent[0]).toContain('Auxiliary (helping) verbs');
  const plain: string[] = [];
  const r2 = await turn(fakeCtx(plain), pack, 'English', null, null, verdict.slice(0, 1), 'Why?', () => {});
  expect(r2.route).toBe('model');
  expect(plain[0]).not.toContain('Auxiliary (helping) verbs');
});

// Course-only use: the 1.9 GB model is absent, downloading, loading or failed (ctx null). Course, quiz and the
// pack's own verdict work; nothing else is generated, and the app says so by code.
import {readFileSync} from 'fs';
import path from 'path';
import {DEFAULT_MODEL} from '../src/models';
import {stopGeneration} from '../src/tutor';

test('a native stop that returns void allows target switching and cleanup to finish', async () => {
  const stopCompletion = jest.fn();
  await expect(stopGeneration({stopCompletion})).resolves.toBeUndefined();
  expect(stopCompletion).toHaveBeenCalledTimes(1);
});

const quizUnit = () => units(pack).find(u => quizItems(pack, u.id).length > 0)!;

test('a chapter with no words: no quiz, a code notice instead of a crash', () => {
  const empty: Db = {all: () => []};
  const u = {id: 'u0', title: 'Kapitel 0', level: 'A1', course: 'C'} as unknown as Unit;
  for (const order of ['random', 'course'] as const) {
    const q = quizStart(empty, u, order);
    expect(q.quiz).toBeNull();
    expect(q.message.code).toBe(true);
    expect(q.message.content).toContain('no words to practise');
  }
});

test('course-only: with no model a quiz answer is checked by code', async () => {
  const u = quizUnit();
  const q = quizStart(pack, u, 'course');
  const answer = q.quiz!.asked![1][0];
  const r = await turn(null, pack, 'English', u, q.quiz, [q.message], answer, () => {});
  expect(r.route).toBe('quiz:right');
  expect(r.quiz!.right).toBe(1);
  expect(r.quiz!.done).toBe(1);
});

test("German quiz and '?': a course answer that is a question is graded, not sent to the tutor", async () => {
  const u = quizUnit();
  const asked: Quiz = {queue: [], asked: ['Where do you come from?(informal)', ['Woher kommst du?']], right: 0, done: 0};
  const r = await turn(null, pack, 'English', u, asked, [], 'Woher kommst du?', () => {});
  expect(r.route).toBe('quiz:right');
  expect(r.quiz!.right).toBe(1);
  const wrong = await turn(null, pack, 'English', u, asked, [], 'Wie heißt du?', () => {});
  expect(wrong.route).toBe('quiz:wrong');
  // a right answer with a stray '?' is graded too; a real question leaves the word open
  const plain: Quiz = {queue: [], asked: ['house', ['das Haus']], right: 0, done: 0};
  expect((await turn(null, pack, 'English', u, plain, [], 'das Haus?', () => {})).route).toBe('quiz:right');
  const q = await turn(null, pack, 'English', u, plain, [], 'Is it neuter?', () => {});
  expect(q.route).toBe('no-model');
  expect(q.quiz).toBe(plain);
});

test('course-only: with no model a question gets a code notice, nothing generated; the quiz word stays open', async () => {
  const u = quizUnit();
  const q = quizStart(pack, u, 'course');
  const r = await turn(null, pack, 'English', u, q.quiz, [q.message], 'How do modal verbs work?', () => {});
  expect(r.route).toBe('no-model');
  expect(r.quiz).toBe(q.quiz);
  expect(r.stats).toBeNull();
  const [asked, said] = r.messages.slice(-2);
  expect(asked).toEqual({role: 'user', content: 'How do modal verbs work?', code: true});
  expect(said.code).toBe(true);
  expect(said.content).toBe(modelAbsentSays(pack, q.quiz));
  expect(said.content).toContain(q.quiz!.asked![0]);
  // no pack, no quiz: still a notice, pointing to the pack
  const r2 = await turn(null, null, 'English', null, null, [], 'Hallo', () => {});
  expect(r2.route).toBe('no-model');
  expect(r2.messages[1].content).toContain('language pack');
});

test('course-only: with no model the pack verdict still answers (it is code, not the model)', async () => {
  const golden: {prompts: {text: string; reply: string}[]} = JSON.parse(
    readFileSync(path.join(FIXTURES, 'pack_golden_v2f2aux3.json'), 'utf8'));
  const p = golden.prompts.find(x => x.reply)!;
  const r = await turn(null, aux4Db(), 'English', null, null, [], p.text, () => {});
  expect(r.route).toBe('verdict');
  expect(r.messages[r.messages.length - 1].aside).toBe(VERDICT_FOOTER);
});

test('restore of ready chat: once the model is loaded it answers, and never sees the no-model exchange', async () => {
  const offline = await turn(null, pack, 'English', null, null, [], 'How do modal verbs work?', () => {});
  const seen: {role: string; content: string}[][] = [];
  const ctx = {completion: async (p: {messages: {role: string; content: string}[]}) => {
    seen.push(p.messages.slice(1));
    return {content: 'Hallo!', timings: {predicted_per_second: 5, predicted_n: 3}};
  }} as never;
  const r = await turn(ctx, pack, 'English', null, null, offline.messages, 'Hello', () => {});
  expect(r.route).toBe('model');
  expect(r.stats).toEqual({tokensPerSecond: 5, tokens: 3});
  expect(seen).toEqual([[{role: 'user', content: 'Hello'}]]);
  expect(r.messages[r.messages.length - 1]).toEqual({role: 'assistant', content: 'Hallo!'});
  expect(r.messages.slice(0, offline.messages.length)).toEqual(offline.messages); // the transcript is kept
});

// The model's lifecycle (App.tsx Setup: start-up check, Download, Retry, Download again)
function io(o: Partial<ModelIO>): ModelIO {
  return {isDownloaded: jest.fn(async () => true), download: jest.fn(async () => {}),
    load: jest.fn(async () => ({release: jest.fn()}) as never), ...o};
}
async function run(mode: 'check' | 'download' | 'redownload', x: ModelIO, alive = () => true) {
  const phases: ModelPhase[] = [];
  const ctx = await prepareModel(DEFAULT_MODEL, mode, p => phases.push(p), alive, x);
  return {ctx, phases, last: phases[phases.length - 1]};
}

test('start-up / Retry: a missing file offers the download, it does not start it', async () => {
  const x = io({isDownloaded: jest.fn(async () => false)});
  const r = await run('check', x);
  expect(r.ctx).toBeNull();
  expect(r.last).toEqual({kind: 'need-download'});
  expect(x.download).not.toHaveBeenCalled();
  expect(x.load).not.toHaveBeenCalled();
});

test('Retry after a failed load re-checks the file: present -> loads, gone -> offers the download', async () => {
  const ctx = {release: jest.fn()};
  const load = jest.fn().mockRejectedValueOnce(new Error('no memory')).mockResolvedValue(ctx);
  const x = io({load});
  const failed = await run('check', x);
  expect(failed.ctx).toBeNull();
  expect(failed.last).toEqual({kind: 'error', step: 'load', message: 'no memory'});
  const retried = await run('check', x);
  expect(retried.ctx).toBe(ctx);
  expect(x.isDownloaded).toHaveBeenCalledTimes(2);
  const gone = await run('check', io({isDownloaded: jest.fn(async () => false), load}));
  expect(gone.last).toEqual({kind: 'need-download'});
});

test('Download: a failed download is reported as such; the tap fetches then loads; Download again refetches', async () => {
  const bad = io({isDownloaded: jest.fn(async () => false), download: jest.fn(async () => {
    throw new Error('download failed: HTTP 503');
  })});
  const failed = await run('download', bad);
  expect(failed.last).toEqual({kind: 'error', step: 'download', message: 'download failed: HTTP 503'});
  expect(bad.load).not.toHaveBeenCalled();
  const good = io({isDownloaded: jest.fn(async () => false)});
  const ok = await run('download', good);
  expect(ok.ctx).not.toBeNull();
  expect(ok.phases.map(p => p.kind)).toEqual(['checking', 'downloading', 'loading']);
  const present = io({});
  await run('redownload', present);
  expect(present.download).toHaveBeenCalledTimes(1);
  const plain = io({});
  await run('check', plain);
  expect(plain.download).not.toHaveBeenCalled();
});

test('unmounted while loading: the late context is released and nothing more is shown', async () => {
  let alive = true;
  const ctx = {release: jest.fn(async () => {})};
  const x = io({load: jest.fn(async () => {
    alive = false;
    return ctx as never;
  })});
  const r = await run('check', x, () => alive);
  expect(r.ctx).toBeNull();
  expect(ctx.release).toHaveBeenCalledTimes(1);
  expect(r.last).toEqual({kind: 'loading', pct: 0});
});
