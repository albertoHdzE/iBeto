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
    "(Checked by iBeto's language pack, not by the AI model.)";
  expect(withoutCodeLines(t)).toBe('Das Perfekt uses haben or sein.');
  expect(withoutCodeLines('Plain answer.')).toBe('Plain answer.');
});

// §29 (Review 7 F3): the copied pointer however the model dresses it
test.each([
  '**From the course:** Kapitel 9 teaches this (Der Dativ).', '- From the course: Kapitel 9 teaches this.',
  '*From the course: Kapitel 9*', '> From the course: Kapitel 9', 'From the Course: Kapitel 9',
  'Del curso: Kapitel 9 enseña esto (Der Dativ).', 'See Kapitel 9, which teaches this (Der Dativ).',
  '_(Checked by iBeto\'s language pack, not by the AI model.)_',
])('withoutCodeLines drops %j', line => {
  expect(withoutCodeLines(`Der Dativ marks the indirect object.\n${line}`)).toBe('Der Dativ marks the indirect object.');
});

// What the model is sent (§29): a fake context records the system prompt of each completion.
import {aux4Db} from '../test-utils/packDb';
import {TOPIC_PROMPT} from '../src/generated/systemPrompt';
import {VERDICT_FOOTER} from '../src/pack';
import {turn} from '../src/tutor';

const pack = aux4Db({topics: 1});
function fakeCtx(sent: string[]) {
  return {completion: async (p: {messages: {role: string; content: string}[]}) => {
    sent.push(p.messages[0].content);
    return {content: 'From the course: Kapitel 2: Die Familie teaches this.\nOK.', timings: {}};
  }} as never;
}

test('a topic question gets its note and the topic prompt; the reply keeps no copied pointer, raw does', async () => {
  const sent: string[] = [];
  const r = await turn(fakeCtx(sent), pack, 'English', null, null, [], 'How do I make the Perfekt?', () => {});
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
