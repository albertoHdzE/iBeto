// The pixel robot (src/ui/robot.json): one map for the course avatars (with their flags) and the app icon
// (scripts/make_app_icon.py).
import ROBOT from '../src/ui/robot.json';
import {TARGETS} from '../src/courses';

const palette = ROBOT.palette as Record<string, string>;
const variants = ROBOT.variants as Record<string, string[]>;

test('the base robot: one width, every pixel a palette colour or empty, symmetric, with eyes', () => {
  const rows = ROBOT.base;
  const w = rows[0].length;
  expect(rows.every(r => r.length === w)).toBe(true);
  expect([...rows.join('')].every(ch => ch === '.' || palette[ch])).toBe(true);
  expect(rows.slice(3).every(r => r === [...r].reverse().join(''))).toBe(true); // the head (the antenna is off-centre)
  expect(rows.join('')).toContain('E');
});

test('every course has a robot: its flag rows fit the base and use the palette', () => {
  for (const t of TARGETS) {
    const v = variants[t];
    expect(v).toBeDefined();
    expect(v.every(r => r.length === ROBOT.base[0].length && [...r].every(ch => ch === '.' || palette[ch]))).toBe(true);
    expect(v.length).toBeLessThan(ROBOT.base.length - 8); // the flag stays above the head
  }
});
