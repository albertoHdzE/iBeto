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
