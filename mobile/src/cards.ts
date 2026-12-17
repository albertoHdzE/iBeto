// Starter flashcards: before a chapter's lesson the learner studies ~10 of its words, and the app brings each one
// back on the day the FSRS scheduler picks (ts-fsrs, MIT; the algorithm modern Anki uses, none of Anki's own
// AGPL code). The words are the chapter quiz's own (pack.quizItems: same filter, same course order), so the words
// studied are the words the quiz asks. Card state lives in cards.json (settings.jsonStore). The one owner of
// scheduling: nothing else imports ts-fsrs (guarded in __tests__/cards.test.ts).
import {createEmptyCard, fsrs, Rating, State, type Card as FsrsCard, type Grade} from 'ts-fsrs';

import {packLang, quizItems, type Db} from './pack';
import {jsonStore} from './settings';

export const STARTER_WORDS = 10;
const MAX_TERMS = 4; // a card holds a word or a short phrase, not a sentence

/** One card: the word (as the course writes it, alternatives joined), its meaning, and its FSRS state.
 * `good`: answered Good or Easy at least once (the chapter's words count as learned when all of them are). */
export type Card = {
  key: string;
  lang: string;
  unit: string;
  front: string;
  back: string;
  good: boolean;
  due: string; // ISO date
  stability: number;
  difficulty: number;
  scheduled_days: number;
  reps: number;
  lapses: number;
  learning_steps: number;
  state: number; // ts-fsrs State: 0 new, 1 learning, 2 review, 3 relearning
  last_review: string | null;
};
export type Cards = Record<string, Card>;
/** `targets`: the course's forms for the meaning, as the quiz accepts them (front joins them for the card). */
export type Word = {key: string; front: string; back: string; targets: string[]};

const casefold = (x: string) => x.normalize('NFC').toLowerCase().replace(/ß/gu, 'ss').trim();
export const cardKey = (lang: string, front: string) => `${lang}|${casefold(front)}`;

/** The chapter's first `n` words for cards: the quiz's items in course order, without long phrases and without
 * words that are already a card from another chapter. */
export function starterWords(db: Db, unit: string, cards: Cards = {}, n = STARTER_WORDS): Word[] {
  const lang = packLang(db) ?? '';
  const out: Word[] = [];
  const seen = new Set<string>();
  for (const [gloss, targets] of quizItems(db, unit)) {
    const forms = [...new Set(targets)];
    const front = forms.join(' · ');
    const key = cardKey(lang, front);
    if (targets.some(t => t.split(/\s+/u).length > MAX_TERMS) || seen.has(key) || (cards[key] && cards[key].unit !== unit)) {
      continue;
    }
    seen.add(key);
    out.push({key, front, back: gloss, targets: forms});
    if (out.length === n) {
      break;
    }
  }
  return out;
}

const scheduler = fsrs({request_retention: 0.9, enable_fuzz: true});

const toFsrs = (c: Card): FsrsCard => ({
  due: new Date(c.due),
  stability: c.stability,
  difficulty: c.difficulty,
  scheduled_days: c.scheduled_days,
  reps: c.reps,
  lapses: c.lapses,
  learning_steps: c.learning_steps,
  state: c.state as State,
  last_review: c.last_review ? new Date(c.last_review) : undefined,
} as FsrsCard);

const fromFsrs = (base: Pick<Card, 'key' | 'lang' | 'unit' | 'front' | 'back' | 'good'>, f: FsrsCard): Card => ({
  ...base,
  due: f.due.toISOString(),
  stability: f.stability,
  difficulty: f.difficulty,
  scheduled_days: f.scheduled_days,
  reps: f.reps,
  lapses: f.lapses,
  learning_steps: f.learning_steps,
  state: f.state,
  last_review: f.last_review ? f.last_review.toISOString() : null,
});

/** A new card for a word of `unit`, due now. */
export function newCard(lang: string, unit: string, w: Pick<Word, 'key' | 'front' | 'back'>, now: Date): Card {
  return fromFsrs({key: w.key, lang, unit, front: w.front, back: w.back, good: false}, createEmptyCard(now));
}

export type Answer = 'again' | 'hard' | 'good' | 'easy';
const GRADE: Record<Answer, Grade> = {again: Rating.Again, hard: Rating.Hard, good: Rating.Good, easy: Rating.Easy};
export const ANSWERS: Answer[] = ['again', 'hard', 'good', 'easy'];

/** The card after the learner's answer at `now`. */
export function rate(card: Card, answer: Answer, now: Date): Card {
  const next = scheduler.next(toFsrs(card), now, GRADE[answer]).card;
  return fromFsrs({...card, good: card.good || answer === 'good' || answer === 'easy'}, next);
}

/** When each answer would bring the card back, as the button shows it ("1 min", "10 min", "3 days"). */
export function nextIntervals(card: Card, now: Date): Record<Answer, string> {
  const out = {} as Record<Answer, string>;
  for (const a of ANSWERS) {
    out[a] = span(new Date(rate(card, a, now).due).getTime() - now.getTime());
  }
  return out;
}

export function span(ms: number): string {
  const min = Math.max(1, Math.round(ms / 60000));
  if (min < 60) {
    return `${min} min`;
  }
  const h = Math.round(min / 60);
  if (h < 24) {
    return `${h} h`;
  }
  const d = Math.round(h / 24);
  if (d < 31) {
    return d === 1 ? '1 day' : `${d} days`;
  }
  const mo = Math.round(d / 30);
  return mo < 12 ? `${mo} mo` : `${(d / 365).toFixed(1)} y`;
}

/** Cards of `lang` already started (not new) and due at `now`, the earliest first. */
export function dueCards(cards: Cards, lang: string, now: Date): Card[] {
  const t = now.getTime();
  return Object.values(cards)
    .filter(c => c.lang === lang && c.state !== State.New && new Date(c.due).getTime() <= t)
    .sort((a, b) => a.due.localeCompare(b.due));
}

/** Cards due for review (the "N words to review" on the chat row). Learning cards due within minutes count too. */
export const dueCount = (cards: Cards, lang: string, now: Date): number => dueCards(cards, lang, now).length;

/** Has the learner learned the chapter's starter words (each answered Good or Easy at least once)? */
export function wordsLearned(db: Db, unit: string, cards: Cards): boolean {
  const ws = starterWords(db, unit, cards);
  return ws.length > 0 && ws.every(w => cards[w.key]?.good);
}

/** The cards of one study session: the language's due cards, then the chapter's starter words not yet learned
 * (created as new cards, not saved until answered). */
export function session(db: Db, unit: string | null, cards: Cards, now: Date): Card[] {
  const lang = packLang(db) ?? '';
  const due = dueCards(cards, lang, now);
  const out = [...due];
  if (unit) {
    const have = new Set(due.map(c => c.key));
    for (const w of starterWords(db, unit, cards)) {
      const c = cards[w.key];
      if (!have.has(w.key) && (!c || !c.good)) {
        out.push(c ?? newCard(lang, unit, w, now));
      }
    }
  }
  return out;
}

const isNum = (x: unknown) => typeof x === 'number' && Number.isFinite(x);
const isDate = (x: unknown) => typeof x === 'string' && !Number.isNaN(Date.parse(x));

/** Stored cards made safe: a malformed card is dropped, the rest kept. */
export function normalizeCards(raw: unknown): Cards {
  const out: Cards = {};
  if (!raw || typeof raw !== 'object') {
    return out;
  }
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    const c = v as Partial<Card> | null;
    if (
      c && c.key === k && typeof c.lang === 'string' && typeof c.unit === 'string' && typeof c.front === 'string' &&
      typeof c.back === 'string' && isDate(c.due) && [c.stability, c.difficulty, c.scheduled_days, c.reps, c.lapses,
      c.learning_steps].every(isNum) && [0, 1, 2, 3].includes(c.state as number) && (c.last_review == null || isDate(c.last_review))
    ) {
      out[k] = {...(c as Card), good: c.good === true, last_review: c.last_review ?? null};
    }
  }
  return out;
}

const store = jsonStore<Cards>('cards.json', normalizeCards, {});
export const loadCards = (): Promise<Cards> => store.load();
export const saveCards = (c: Cards): Promise<void> => store.save(c);
