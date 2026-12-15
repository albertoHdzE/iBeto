// Learner answers with their intended verdicts (fixtures/answer_regressions.json), run through the app's own
// checker (course.checkItem) against the shipped packs. Items are found by activity id and prompt, so a case keeps
// testing the same question when the course is reordered. Build 4 failed these cases; see the release report.
import path from 'path';

jest.mock('llama.rn', () => ({}));
jest.mock('@dr.pogodin/react-native-fs', () => ({DocumentDirectoryPath: '/doc'}));

import {activity, activityItems, checkItem} from '../src/course';
import type {Db} from '../src/pack';

type Case = {pack: string; activity: string; prompt?: string; prompt_end?: string; answer: string; verdict: string};
const {cases} = require('./fixtures/answer_regressions.json') as {cases: Case[]};

const {DatabaseSync} = require('node:sqlite');
const PACKS = process.env.PACKS_DIR ?? path.join(__dirname, '..', 'assets', 'packs');
const open = (f: string): Db => {
  const d = new DatabaseSync(path.join(PACKS, f), {readOnly: true});
  return {all: (sql, params = []) => d.prepare(sql).all(...params)};
};
const dbs: Record<string, Db> = {fr: open('fr.pack.sqlite'), ja: open('ja.pack.sqlite')};

/** The verdict the app gives, or a reason the question cannot be asked. */
export function run(c: Case): string {
  const db = dbs[c.pack];
  const act = activity(db, c.activity);
  if (!act) {
    return 'no such activity';
  }
  const items = activityItems(db, act.id).filter(i =>
    c.prompt !== undefined ? i.prompt === c.prompt : i.prompt.endsWith(c.prompt_end!),
  );
  if (items.length !== 1) {
    return `${items.length} items with that prompt`;
  }
  return checkItem(db, act, items[0], c.answer).verdict;
}

if (process.env.REGRESSION_OUT) {
  // a record of what the packs under test answer (used for the release report's before/after table)
  require('fs').writeFileSync(process.env.REGRESSION_OUT, JSON.stringify(cases.map(c => ({...c, got: run(c)})), null, 1));
}

test.each(cases.map(c => [`${c.activity} «${c.prompt ?? '…' + c.prompt_end}» ← «${c.answer}»`, c] as const))(
  '%s',
  (_name, c) => {
    expect(run(c)).toBe(c.verdict);
  },
);
