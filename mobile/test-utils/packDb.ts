// Fixture packs for jest (one owner: pack.test.ts and tutor.test.ts both open them here).
import path from 'path';
import {copyFileSync, mkdtempSync} from 'fs';
import os from 'os';

import type {Db} from '../src/pack';
const {DatabaseSync} = require('node:sqlite');

export const FIXTURES = path.join(__dirname, '..', '__tests__', 'fixtures');

export function nodeDb(file: string): Db {
  const d = new DatabaseSync(file, {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
}

/** The aux3 fixture with check aux5 and `extra` grounding keys (as migrate does: tests/test_packs.py). */
export function aux4Db(extra: Record<string, unknown> = {}): Db {
  const file = path.join(mkdtempSync(path.join(os.tmpdir(), 'aux5-')), 'aux5.sqlite');
  copyFileSync(path.join(FIXTURES, 'pack_golden_v2f2aux3.sqlite'), file);
  const d = new DatabaseSync(file);
  const row = d.prepare("SELECT value FROM meta WHERE key='grounding'").get() as {value: string};
  d.prepare("UPDATE meta SET value=? WHERE key='grounding'").run(
    JSON.stringify({...JSON.parse(row.value), checks: ['aux5'], ...extra}));
  d.close();
  return nodeDb(file);
}
