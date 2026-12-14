// Guard: every prompt the app sends must be byte-identical to its single owner in
// ibeto/prompts/ (shared with the desktop tutor and bench). If this fails, run
// `npm run sync-prompt` — never edit src/generated/ by hand.
import fs from 'fs';
import path from 'path';

import * as generated from '../src/generated/systemPrompt';

const owners = Object.entries(generated.PROMPT_FILES);

test('every prompt file is synced', () => {
  expect(owners.length).toBe(4); // an empty map must not pass vacuously
});

test.each(owners)('%s matches ibeto/prompts/%s', (name, file) => {
  const owner = fs.readFileSync(path.resolve(__dirname, '../../ibeto/prompts', file), 'utf8').trim();
  expect(owner.length).toBeGreaterThan(0);
  expect((generated as Record<string, unknown>)[name]).toBe(owner);
});
