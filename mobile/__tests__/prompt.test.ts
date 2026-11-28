// Guard: the app's system prompt must be byte-identical to the single owner,
// ibeto/prompts/assistant.md (shared with the desktop tutor). If this fails,
// run `npm run sync-prompt` — never edit src/generated/ by hand.
import fs from 'fs';
import path from 'path';

import {SYSTEM_PROMPT} from '../src/generated/systemPrompt';

test('system prompt matches ibeto/prompts/assistant.md', () => {
  const owner = fs
    .readFileSync(path.resolve(__dirname, '../../ibeto/prompts/assistant.md'), 'utf8')
    .trim();
  expect(owner.length).toBeGreaterThan(0); // an empty owner must not pass vacuously
  expect(SYSTEM_PROMPT).toBe(owner);
});
