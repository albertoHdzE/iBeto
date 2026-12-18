// Beto-led practice after a chapter's starter words: fill in the blank, checked by the app, letter by letter.
// The one owner of cloze making and of the letter diff. The verdict on an answer is the course's own quiz checker
// (pack.quizChecker: German case/article, French accents, Japanese script/small kana/voicing); this module only
// decides what is blanked, which typed letters are wrong, and the order of the round. No model is involved.
import {noteSections, quizChecker, unitNotes, type AnyQuizVerdict, type Db} from './pack';
import {noteLabel} from './chapterAsk';
import {starterWords, type Cards, type Word} from './cards';
import {sayAsked} from './howSay';

/** One fill-in-the-blank item. `shown`: the phrase with the blank ("Guten ____!", "H _ _ _ _!"); `blank`: the word
 * to type; `hint`: the letter shown at the start of a single word ('' if none); `full`: the phrase as the course
 * writes it (first form, brackets removed); `targets`: every course form of the meaning (a whole phrase typed is
 * checked against these). */
export type Cloze = {key: string; gloss: string; shown: string; blank: string; hint: string; full: string; targets: string[]};

/** A word as the cloze reads it: letters (with marks), joined by an inner apostrophe or hyphen ("t'appelles"). */
const TOKEN = /[\p{L}\p{M}]+(?:['’-][\p{L}\p{M}]+)*/gu;
export const PHRASE_BLANK = '____';
const HINT_MIN = 3; // a single word of 1-2 letters shows no letter (the hint would be half the answer or all of it)

const letters = (x: string) => Array.from(x.normalize('NFC'));
const withoutBrackets = (x: string) => x.replace(/\([^)]*\)/gu, ' ').replace(/\s+/gu, ' ').trim();

/** The blank for a starter word: a phrase blanks its longest word (the last of equal ones); a single word keeps its
 * first letter (3+ letters) and shows one `_` per other letter. */
export function cloze(w: Word): Cloze | null {
  const full = withoutBrackets(w.targets[0] ?? '');
  const toks = [...full.matchAll(TOKEN)];
  if (!toks.length) {
    return null;
  }
  const base = {key: w.key, gloss: w.back, full, targets: w.targets};
  if (toks.length === 1) {
    const t = toks[0];
    const ls = letters(t[0]);
    const hint = ls.length >= HINT_MIN ? ls[0] : '';
    const marks = (hint ? [hint] : []).concat(ls.slice(hint ? 1 : 0).map(() => '_')).join(' ');
    return {...base, blank: t[0], hint, shown: full.slice(0, t.index) + marks + full.slice(t.index! + t[0].length)};
  }
  let pick = toks[0];
  for (const t of toks) {
    if (letters(t[0]).length >= letters(pick[0]).length) {
      pick = t;
    }
  }
  return {...base, blank: pick[0], hint: '',
    shown: full.slice(0, pick.index) + PHRASE_BLANK + full.slice(pick.index! + pick[0].length)};
}

// ---- letter diff ----
/** A run of letters of one kind: `bad` letters are the ones to look at. */
export type Seg = {t: string; bad: boolean};
/** `said`: the learner's letters, wrong or extra ones bad, a missing letter as a bad '_'; `want`: the course's
 * letters, the ones the learner missed or got wrong bad. */
export type LetterDiff = {said: Seg[]; want: Seg[]};

const push = (segs: Seg[], t: string, bad: boolean) => {
  const last = segs[segs.length - 1];
  if (last && last.bad === bad) {
    last.t += t;
  } else {
    segs.push({t, bad});
  }
};

/** Letter-by-letter comparison by the smallest number of edits (Levenshtein), case and accents as typed. */
export function letterDiff(said: string, want: string): LetterDiff {
  const a = letters(said);
  const b = letters(want);
  const d: number[][] = Array.from({length: a.length + 1}, (_, i) =>
    Array.from({length: b.length + 1}, (__, j) => (i === 0 ? j : j === 0 ? i : 0)));
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
  }
  const ops: ['same' | 'sub' | 'extra' | 'miss', string, string][] = [];
  let i = a.length;
  let j = b.length;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && d[i][j] === d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)) {
      ops.push([a[i - 1] === b[j - 1] ? 'same' : 'sub', a[i - 1], b[j - 1]]);
      i--;
      j--;
    } else if (i > 0 && d[i][j] === d[i - 1][j] + 1) {
      ops.push(['extra', a[i - 1], '']);
      i--;
    } else {
      ops.push(['miss', '', b[j - 1]]);
      j--;
    }
  }
  const out: LetterDiff = {said: [], want: []};
  for (const [op, x, y] of ops.reverse()) {
    if (op !== 'miss') {
      push(out.said, x, op !== 'same');
    } else {
      push(out.said, '_', true);
    }
    if (op !== 'extra') {
      push(out.want, y, op !== 'same');
    }
  }
  return out;
}

export const diffText = (segs: Seg[]) => segs.map(s => s.t).join('');

// ---- checking an answer ----
const RANK: Record<string, number> = {right: 0, case: 1, wrong: 3};
const rank = (v: AnyQuizVerdict) => RANK[v] ?? 2; // accent, article, script, small, voicing: near misses
export const isRight = (v: AnyQuizVerdict) => v === 'right' || v === 'case';

const EDGE = /^[\s"“”„«»'‘’.,!?？¿¡;:…。、！]+|[\s"“”„«»'‘’.,!?？¿¡;:…。、！]+$/gu;
const answerOf = (text: string) => text.replace(EDGE, '');

export type Checked = {verdict: AnyQuizVerdict; letters: LetterDiff | null};

/** The learner's answer to a cloze, checked by the course's checker (lang: the pack's language). The blank is
 * compared as typed and, for a single word, also with its shown first letter put in front ("allo" for "H _ _ _ _");
 * the whole phrase typed counts too. Letters are diffed for anything not right. */
export function checkCloze(c: Cloze, text: string, lang: string | null): Checked {
  const check = quizChecker(lang);
  const a = answerOf(text);
  const tries: [string, string, AnyQuizVerdict][] = [[a, c.blank, check([c.blank], a)]];
  if (c.hint && a) {
    tries.push([c.hint + a, c.blank, check([c.blank], c.hint + a)]);
  }
  if ([...a.matchAll(TOKEN)].length > 1) {
    tries.push([a, c.full, check(c.targets.map(withoutBrackets), a)]);
  }
  const best = tries.reduce((x, y) => (rank(y[2]) < rank(x[2]) ? y : x));
  if (best[2] === 'right') {
    return {verdict: 'right', letters: null};
  }
  // the attempt to show is the one closest to the course's form
  const near = best[2] === 'wrong'
    ? tries.reduce((x, y) => (editCount(y[0], y[1]) < editCount(x[0], x[1]) ? y : x))
    : best;
  const ld = a ? letterDiff(near[0], answerOf(near[1])) : null;
  // letters are shown for a near answer only: when most of the word is wrong they say nothing ("xyz" for "Morgen")
  // near: at most half the course's letters missed and at most as many wrong or extra letters typed
  const half = Math.ceil(letters(answerOf(near[1])).length / 2);
  return {verdict: best[2], letters: ld && badCount(ld.want) <= half && badCount(ld.said) <= half ? ld : null};
}

const badCount = (segs: Seg[]) => segs.filter(s => s.bad).reduce((n, s) => n + letters(s.t).length, 0);

const editCount = (a: string, b: string) => {
  const ld = letterDiff(a, answerOf(b));
  return badCount(ld.want) + badCount(ld.said);
};

// ---- the round ----
/** A round: the open item, the items still to ask, and how often each item was missed (a missed item comes back
 * at the end of the round, at most MAX_BACK times; then its answer is shown and the round moves on). */
export type Practice = {unit: string; asked: Cloze; queue: Cloze[]; misses: Record<string, number>};
export const MAX_BACK = 2;

const shuffled = <T,>(xs: T[], rnd: () => number): T[] => {
  const a = [...xs];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
};

/** The chapter's round: its starter words (the ones the learner studied as cards), shuffled; null if it has none. */
export function practiceRound(db: Db, unit: string, cards: Cards = {}, rnd: () => number = Math.random): Practice | null {
  const items = shuffled(starterWords(db, unit, cards).flatMap(w => cloze(w) ?? []), rnd);
  return items.length ? {unit, asked: items[0], queue: items.slice(1), misses: {}} : null;
}

/** After an answer: `back` the item will be asked again later; `next` the round's state (null: the round is over). */
export function practiceNext(p: Practice, right: boolean): {next: Practice | null; back: boolean} {
  const missed = right ? 0 : (p.misses[p.asked.key] ?? 0) + 1;
  const back = !right && missed <= MAX_BACK;
  const misses = right ? p.misses : {...p.misses, [p.asked.key]: missed};
  const queue = back ? [...p.queue, p.asked] : p.queue;
  return {next: queue.length ? {...p, asked: queue[0], queue: queue.slice(1), misses} : null, back};
}

// A message that is not an answer: the open item stays and Beto asks it again after replying.
const GREETS = /^\W*(hey|hi|hello|hola|oye|salut|ciao|ol[aá]|hallo|beto)\b/iu;
// A hello or an "ok, let's go" (what a person says back to Beto's lead-in): Beto greets back and asks the item again;
// it is not judged as an answer (a right or near one still is: those are checked first).
const SOCIAL_WORDS = "hey|hi|hii+|hello|hallo|hola|holi|oye|salut|bonjour|coucou|ciao|ol[aá]|oi|servus|moin|beto|" +
  "ok|okay|okey|yes|yeah|yep|sure|ready|let'?s go|go|great|cool|nice|thanks|thank you|vale|s[ií]|claro|dale|vamos|" +
  "venga|listo|lista|gracias|oui|d'accord|allez|on y va|merci|va bene|certo|andiamo|grazie|sim|bora|obrigad[oa]|" +
  "ja|klar|los geht'?s|gerne|danke|こんにちは|はい|よろしく";
export const SOCIAL = new RegExp(`^[\\s\\p{P}\\p{S}]*(?:(?:${SOCIAL_WORDS})(?![\\p{L}\\p{M}])[\\s\\p{P}\\p{S}]*)*$`, 'iu');
export const SKIP = /^\W*(skip|pass|next|i don'?t know|dunno|no idea|no s[eé]|ni idea|paso|siguiente|je ne sais pas|aucune id[eé]e|passe|suivant|non lo so|salta|n[aã]o sei|pr[oó]ximo|wei[sß] nicht|ich wei[sß] (es )?nicht|keine ahnung|weiter)\W*$/iu;

/** What a message during the round is: an answer, a request to skip (counts as missed: the answer is shown), a hello
 * or an "ok" (not judged: Beto replies and asks the item again), or something else (a question: the normal turn answers it, then the item is asked again). A message the checker
 * finds right is always an answer; so is a short one, unless it asks with '?' (and the item is not a question). */
export function practiceIntent(c: Cloze, text: string, verdict: AnyQuizVerdict, near = false):
  'answer' | 'skip' | 'social' | 'other' {
  // a right or near answer is an answer, however unsure ("Margen?"): it is checked, not sent on (Review F6)
  if (isRight(verdict) || (near && !sayAsked(text))) {
    return 'answer';
  }
  const t = text.trim();
  if (SKIP.test(t)) {
    return 'skip';
  }
  if (SOCIAL.test(t)) {
    return 'social';
  }
  const words = t.split(/\s+/u).length;
  const itemWords = [...c.full.matchAll(TOKEN)].length;
  const asks = /[?？]/u.test(t) && !/[?？]/u.test(c.full);
  return asks || sayAsked(t) || words > itemWords + 2 || (words >= 3 && GREETS.test(t)) ? 'other' : 'answer';
}

// ---- after the round: the chapter's first grammar note ----
const NOTE_CHARS = 320;
const NOTE_MIN_WORDS = 3; // a shorter line is a table cell or a lone example: the excerpt stops there

/** The opening of the chapter's first grammar note, as the course writes it: its first prose lines up to ~320
 * characters (stopping at a table or a lone word), with the note's title and its source's credit; null if none. */
export function noteOpening(db: Db, unit: string): {title: string; excerpt: string; credit: string} | null {
  const n = unitNotes(db, unit)[0];
  if (!n) {
    return null;
  }
  const body = noteSections(db, String(n.id)).find(x => String(x.body).trim())?.body ?? '';
  const lines = String(body).split('\n').map(l => l.trim()).filter(Boolean);
  let excerpt = '';
  for (const l of lines) {
    if (l.split(/\s+/u).length < NOTE_MIN_WORDS || excerpt.length + l.length + 1 > NOTE_CHARS) {
      break;
    }
    excerpt += (excerpt ? '\n' : '') + l;
  }
  if (!excerpt && lines[0]) {
    // one long first line: cut at its last sentence end within the limit
    const head = lines[0].slice(0, NOTE_CHARS);
    const end = Math.max(head.lastIndexOf('. '), head.lastIndexOf(': '));
    excerpt = end > 40 ? head.slice(0, end + 1) : `${head.trim()}…`;
  }
  if (!excerpt) {
    return null;
  }
  const src = db.all('SELECT s.title, s.license FROM note n JOIN source s ON s.id = n.source WHERE n.id = ?', [n.id])[0];
  return {title: noteLabel(String(n.title)), excerpt, credit: src ? `${src.title} · ${src.license}` : ''};
}
