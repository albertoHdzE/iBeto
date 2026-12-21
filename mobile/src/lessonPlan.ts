// A chapter's plan: the shared context Beto teaches by, one small piece at a time (docs/research/
// lesson_steps_plan_2026-12-17.md). Derived, never stored: the pack gives the atoms (its words, the gap round, each
// grammar note, the word quiz), the learner's saved progress (course.ts Progress) gives each one's status. The code
// steers by it, the class screen shows it, the chat says it in one line. Owner of the note pieces too: the course's
// own text, cut into pieces short enough for a chat message.
import {wordsLearned, type Cards} from './cards';
import {noteLabel} from './chapterAsk';
import type {Progress} from './course';
import {stepStrings} from './courseStrings';
import {noteSections, quizItems, unitNotes, type Db} from './pack';

export type AtomKind = 'words' | 'gaps' | 'note' | 'quiz';
export type Atom = {key: string; kind: AtomKind; title: string; noteId: string | null};
export type AtomStatus = 'done' | 'skipped' | 'todo';
export type PlanState = {unit: string; atoms: {atom: Atom; status: AtomStatus}[]; current: Atom | null};

/** The progress key of a note atom (namespaced: a lesson-path step may be keyed by the same note id). */
export const noteKey = (noteId: string) => `note:${noteId}`;

/** Whether the chapter has a word list (its words, gap round and word quiz); most Spanish units have none. */
export const chapterHasWords = (db: Db, unit: string) => quizItems(db, unit).length > 0;

/** The chapter's atoms in teaching order: its words, the gap round on them, each grammar note, the word quiz. */
export function chapterAtoms(db: Db, unit: string): Atom[] {
  const hasWords = chapterHasWords(db, unit);
  const notes = unitNotes(db, unit).filter(n => notePieces(db, String(n.id)).length > 0);
  return [
    ...(hasWords ? [{key: 'words', kind: 'words' as const, title: 'words', noteId: null},
      {key: 'gaps', kind: 'gaps' as const, title: 'gaps', noteId: null}] : []),
    ...notes.map(n => ({key: noteKey(String(n.id)), kind: 'note' as const, title: noteLabel(String(n.title)),
      noteId: String(n.id)})),
    ...(hasWords ? [{key: 'quiz', kind: 'quiz' as const, title: 'quiz', noteId: null}] : []),
  ];
}

/** Where the learner is in the chapter: each atom's status and the current one (the first still to do). The words
 * count as done once learned on their cards, whatever the progress says. */
export function planState(db: Db, unit: string, progress: Progress, cards: Cards): PlanState {
  const saved = progress[unit] ?? {};
  const atoms = chapterAtoms(db, unit).map(atom => {
    const r = saved[atom.key];
    const status: AtomStatus = atom.kind === 'words' && wordsLearned(db, unit, cards) ? 'done'
      : r ? (r.skipped ? 'skipped' : 'done') : 'todo';
    return {atom, status};
  });
  return {unit, atoms, current: atoms.find(a => a.status === 'todo')?.atom ?? null};
}

// ---- a note in pieces ----
export const PIECE_CHARS = 300;

/** Cut one long line at sentence ends into parts of at most `max` characters (a sentence longer than that is cut
 * at its last space, with "…"). */
function sentences(line: string, max: number): string[] {
  const out: string[] = [];
  let rest = line.trim();
  while (rest.length > max) {
    const head = rest.slice(0, max);
    const end = Math.max(head.lastIndexOf('. '), head.lastIndexOf('! '), head.lastIndexOf('? '), head.lastIndexOf(': '));
    const cut = end > max / 4 ? end + 1 : head.lastIndexOf(' ') > max / 4 ? head.lastIndexOf(' ') : max;
    out.push(end > max / 4 ? rest.slice(0, cut).trim() : `${rest.slice(0, cut).trim()}…`);
    rest = rest.slice(cut).trim();
  }
  if (rest) {
    out.push(rest);
  }
  return out;
}

/** The note's text, in the course's order, as chat-sized pieces of at most PIECE_CHARS characters: whole lines kept
 * together (an example stays with its translation when both fit), a long line cut at sentence ends. Nothing is
 * added or reworded. */
export function notePieces(db: Db, noteId: string): string[] {
  const lines = noteSections(db, noteId)
    .flatMap(s => String(s.body ?? '').split('\n'))
    .map(l => l.trim())
    .filter(Boolean)
    .flatMap(l => sentences(l, PIECE_CHARS));
  const pieces: string[] = [];
  let cur = '';
  for (const l of lines) {
    if (cur && cur.length + 1 + l.length > PIECE_CHARS) {
      pieces.push(cur);
      cur = '';
    }
    cur = cur ? `${cur}\n${l}` : l;
  }
  if (cur) {
    pieces.push(cur);
  }
  return pieces;
}

/** "Source title · licence" of a note (shown under each piece: the app credits every source). */
export function noteCredit(db: Db, noteId: string): string {
  const src = db.all('SELECT s.title, s.license FROM note n JOIN source s ON s.id = n.source WHERE n.id = ?', [noteId])[0];
  return src ? `${src.title} · ${src.license}` : '';
}

/** The plan in one line: ✓ done, ↷ skipped, ▸ now, · to do; the grammar notes as one entry ("Grammar 3 of 12"). */
export function planLine(state: PlanState, language?: string): string {
  const s = stepStrings(language);
  const mark = (a: {atom: Atom; status: string}) =>
    a.atom === state.current ? '▸' : a.status === 'done' ? '✓' : a.status === 'skipped' ? '↷' : '·';
  const notes = state.atoms.filter(a => a.atom.kind === 'note');
  const parts: string[] = [];
  for (const a of state.atoms) {
    if (a.atom.kind !== 'note') {
      parts.push(`${mark(a)} ${a.atom.kind === 'words' ? s.words : a.atom.kind === 'gaps' ? s.gaps : s.quiz}`);
    } else if (a === notes[0]) {
      const at = notes.findIndex(n => n.atom === state.current);
      const finished = notes.filter(n => n.status !== 'todo').length;
      const sym = at >= 0 ? '▸' : finished === notes.length ? '✓' : '·';
      parts.push(`${sym} ${s.grammar(at >= 0 ? at + 1 : finished, notes.length)}`);
    }
  }
  return parts.join(' · ');
}
