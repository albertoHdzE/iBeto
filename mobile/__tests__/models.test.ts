import {DEFAULT_MODEL, MODELS} from '../src/models';

test('catalog entries are complete and unique', () => {
  expect(MODELS.length).toBeGreaterThan(0);
  expect(new Set(MODELS.map(m => m.id)).size).toBe(MODELS.length);
  for (const m of MODELS) {
    expect(m.url).toMatch(/^https:\/\/huggingface\.co\/.+\/resolve\/main\/.+\.gguf$/);
    expect(m.url.endsWith(`/${m.file}`)).toBe(true);
    expect(m.sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(m.bytes).toBeGreaterThan(1e8);
  }
  expect(MODELS).toContain(DEFAULT_MODEL);
});

import {PACKS} from '../src/models';

test('pack catalog entries are complete', () => {
  for (const p of PACKS) {
    expect(p.url).toMatch(/^https:\/\/github\.com\/albertoHdzE\/iBeto\/releases\/download\//);
    expect(p.url.endsWith(`/${p.file}`)).toBe(true);
    expect(p.bytes).toBeGreaterThan(0);
    expect(p.sha256).toMatch(/^[0-9a-f]{64}$/);
  }
});
