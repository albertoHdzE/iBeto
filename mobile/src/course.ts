// The lesson path of a course pack (format 2, ibeto/packs/schema.sql: step, activity, activity_item, audio,
// unit_alias): a chapter's steps in order, its activities and their items, grading by code, and the learner's
// progress. Everything here works without the AI model. Packs without a lesson path (the German pack) keep the
// chapter view and the chat quiz of ./pack.
import {packLang, quizChecker, type AnyQuizVerdict, type Db, type Row} from './pack';

export type Grading = 'exact' | 'choice' | 'self';
export type Step = {
  ord: number;
  key: string; // the activity or note id: what saved progress is keyed by (positions change between builds)
  kind: string; // as activity.kind, or 'reading' for a note
  noteId: string | null;
  activityId: string | null;
  title: string;
  required: boolean;
};
export type Activity = {
  id: string;
  unitId: string;
  kind: string;
  title: string;
  instructions: string;
  grading: Grading;
  audioFile: string | null;
  sourceRef: string;
};
export type Item = {
  ord: number;
  prompt: string;
  answers: string[];
  choices: string[] | null;
  reference: string | null;
  cues: string | null;
  audioFile: string | null;
};

const json = <T,>(x: unknown, fallback: T): T => {
  if (typeof x !== 'string') {
    return fallback;
  }
  try {
    return JSON.parse(x) as T;
  } catch {
    return fallback;
  }
};

const pathCache = new WeakMap<Db, boolean>();
/** Does the pack carry a lesson path (format 2)? */
export function hasLessonPath(db: Db): boolean {
  let v = pathCache.get(db);
  if (v === undefined) {
    v = db.all("SELECT 1 AS x FROM sqlite_master WHERE type = 'table' AND name = 'step'").length > 0 &&
      db.all('SELECT 1 AS x FROM step LIMIT 1').length > 0;
    pathCache.set(db, v);
  }
  return v;
}

/** The chapter's steps in the course's order, each with its title (the note's or the activity's). */
export function lessonSteps(db: Db, unit: string): Step[] {
  if (!hasLessonPath(db)) {
    return [];
  }
  return db
    .all(
      'SELECT s.ord, s.kind, s.note_id, s.activity_id, s.required, COALESCE(a.title, n.title) AS title FROM step s ' +
        'LEFT JOIN activity a ON a.id = s.activity_id LEFT JOIN note n ON n.id = s.note_id ' +
        'WHERE s.unit_id = ? ORDER BY s.ord',
      [unit],
    )
    .map((r: Row) => ({
      ord: Number(r.ord),
      key: String(r.activity_id ?? r.note_id),
      kind: String(r.kind),
      noteId: r.note_id ?? null,
      activityId: r.activity_id ?? null,
      title: String(r.title ?? r.note_id ?? r.activity_id),
      required: Number(r.required) === 1,
    }));
}

export function activity(db: Db, id: string): Activity | null {
  const r = db.all(
    'SELECT a.id, a.unit_id, a.kind, a.title, a.instructions, a.grading, a.source_ref, au.file AS audio_file ' +
      'FROM activity a LEFT JOIN audio au ON au.id = a.audio_id WHERE a.id = ?',
    [id],
  )[0];
  if (!r) {
    return null;
  }
  return {
    id: r.id,
    unitId: r.unit_id,
    kind: r.kind,
    title: r.title,
    instructions: r.instructions,
    grading: (['exact', 'choice', 'self'].includes(r.grading) ? r.grading : 'self') as Grading,
    audioFile: r.audio_file ?? null,
    sourceRef: r.source_ref,
  };
}

export function activityItems(db: Db, id: string): Item[] {
  return db
    .all(
      'SELECT i.ord, i.prompt, i.answers, i.choices, i.reference, i.cues, au.file AS audio_file FROM activity_item i ' +
        'LEFT JOIN audio au ON au.id = i.audio_id WHERE i.activity_id = ? ORDER BY i.ord',
      [id],
    )
    .map((r: Row) => ({
      ord: Number(r.ord),
      prompt: String(r.prompt),
      answers: json<string[]>(r.answers, []),
      choices: r.choices == null ? null : json<string[]>(r.choices, []),
      reference: r.reference ?? null,
      cues: r.cues ?? null,
      audioFile: r.audio_file ?? null,
    }));
}

// --- grading ------------------------------------------------------------------------------------------------
/** right: accepted; case: accepted with a capitalisation note; others are not accepted and say why. */
export type ItemVerdict = AnyQuizVerdict | 'self';
export type Checked = {verdict: ItemVerdict; correct: boolean; expected: string[]};

/** Grade one answer. `exact`: one of the item's accepted forms (as the language's checker reads it); `choice`:
 * one of the accepted choices, exactly; `self`: never graded by code (the learner compares with the reference). */
export function checkItem(db: Db, act: Activity, item: Item, answer: string): Checked {
  const expected = item.answers;
  if (act.grading === 'self' || expected.length === 0) {
    return {verdict: 'self', correct: false, expected};
  }
  if (act.grading === 'choice' || item.choices) {
    const ok = expected.includes(answer);
    return {verdict: ok ? 'right' : 'wrong', correct: ok, expected};
  }
  const verdict = quizChecker(packLang(db))(expected, answer);
  return {verdict, correct: verdict === 'right' || verdict === 'case', expected};
}

/** Self-assessed items and items without a key (reference or cues only). */
export const isSelfItem = (act: Activity, item: Item): boolean => act.grading === 'self' || item.answers.length === 0;

// --- progress -----------------------------------------------------------------------------------------------
/** Per chapter, the steps finished, by step key (activity or note id): for an activity, the items right of those
 * graded by code. Build 4 keyed them by position (digits); migrateProgress moves those onto step keys. */
export type StepResult = {right: number; total: number; skipped?: true}; // skipped: passed over, not done
export type Progress = Record<string, Record<string, StepResult>>;

/** A stored progress object made safe: anything malformed is dropped, the rest kept. */
export function normalizeProgress(raw: unknown): Progress {
  const out: Progress = {};
  if (!raw || typeof raw !== 'object') {
    return out;
  }
  for (const [unit, steps] of Object.entries(raw as Record<string, unknown>)) {
    if (!steps || typeof steps !== 'object') {
      continue;
    }
    const kept: Record<string, StepResult> = {};
    for (const [ord, r] of Object.entries(steps as Record<string, unknown>)) {
      const x = r as Partial<StepResult> | null;
      if (/^[\w.:-]+$/.test(ord) && x && Number.isInteger(x.right) && Number.isInteger(x.total) && x.right! >= 0 && x.total! >= x.right!) {
        kept[ord] = {right: x.right!, total: x.total!, ...(x.skipped === true ? {skipped: true as const} : {})};
      }
    }
    if (Object.keys(kept).length) {
      out[unit] = kept;
    }
  }
  return out;
}

/** Progress with one more step finished (a later attempt replaces the earlier result). */
export function markDone(progress: Progress, unit: string, key: string, result: StepResult = {right: 0, total: 0}): Progress {
  return {...progress, [unit]: {...(progress[unit] ?? {}), [key]: result}};
}

const LEGACY_KEY = /^\d+$/;

/** Progress saved by position (build 4) moved onto step keys, for the chapters of this pack: each position is
 * looked up in the pack's `step_legacy` (the step at that position in that build). A position the pack cannot
 * place is dropped; a step already saved by key keeps that (later) result. Returns the same object when there is
 * nothing to move, so callers can skip saving. */
export function migrateProgress(db: Db, progress: Progress): Progress {
  if (!hasLessonPath(db)) {
    return progress;
  }
  const units = new Set(db.all('SELECT id FROM unit').map((r: Row) => String(r.id)));
  const stale = Object.keys(progress).filter(u => units.has(u) && Object.keys(progress[u]).some(k => LEGACY_KEY.test(k)));
  if (!stale.length) {
    return progress;
  }
  const hasLegacy = db.all("SELECT 1 AS x FROM sqlite_master WHERE type = 'table' AND name = 'step_legacy'").length > 0;
  const out: Progress = {...progress};
  for (const u of stale) {
    const place = new Map<string, string>(
      hasLegacy
        ? db.all('SELECT ord, step_key FROM step_legacy WHERE unit_id = ?', [u]).map((r: Row) => [String(r.ord), String(r.step_key)])
        : [],
    );
    const moved: Record<string, StepResult> = {};
    for (const [k, r] of Object.entries(progress[u])) {
      if (!LEGACY_KEY.test(k)) {
        moved[k] = r;
      }
    }
    for (const [k, r] of Object.entries(progress[u])) {
      const key = LEGACY_KEY.test(k) ? place.get(k) : undefined;
      if (key && !moved[key]) {
        moved[key] = r;
      }
    }
    if (Object.keys(moved).length) {
      out[u] = moved;
    } else {
      delete out[u];
    }
  }
  return out;
}

export type UnitStatus = {done: number; required: number; complete: boolean; next: Step | null};

/** How far the learner is in a chapter: required steps done, whether it is complete, the next step to do. */
export function unitStatus(db: Db, unit: string, progress: Progress): UnitStatus {
  const steps = lessonSteps(db, unit);
  const done = progress[unit] ?? {};
  const req = steps.filter(s => s.required);
  const n = req.filter(s => done[s.key]).length;
  return {
    done: n,
    required: req.length,
    complete: req.length > 0 && n === req.length,
    next: steps.find(s => !done[s.key]) ?? null,
  };
}

// --- ids from older packs -----------------------------------------------------------------------------------
/** A chapter id saved by an older pack (the French pilot's fi-01/02/03) resolved through `unit_alias`: the
 * chapter that now teaches it and, if the alias names a topic, the step that teaches that topic. Null if the id
 * is a current chapter or unknown. */
export function resolveAlias(db: Db, id: string): {unit: string; ord: number | null} | null {
  if (!hasLessonPath(db) || db.all('SELECT 1 AS x FROM unit WHERE id = ?', [id]).length) {
    return null;
  }
  const hasAlias = db.all("SELECT 1 AS x FROM sqlite_master WHERE type = 'table' AND name = 'unit_alias'").length > 0;
  const a = hasAlias ? db.all('SELECT unit_id, topic FROM unit_alias WHERE alias = ?', [id])[0] : undefined;
  if (!a) {
    return null;
  }
  const topic = String(a.topic ?? '').toLowerCase();
  const step = lessonSteps(db, a.unit_id).find(
    s => s.kind === 'vocabulary' && topic && s.title.toLowerCase().includes(`: ${topic}`),
  );
  return {unit: a.unit_id, ord: step?.ord ?? null};
}
