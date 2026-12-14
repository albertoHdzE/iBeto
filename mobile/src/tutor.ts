// One tutor turn and the lesson/quiz actions, shared by the chat screen (App.tsx) and the on-device self-test
// (selftest.ts), so a scripted run goes through exactly the code a learner's message does.
import type {LlamaContext} from 'llama.rn';

import {
  coursePointer,
  grounding,
  lessonContext,
  quizCheck,
  quizItems,
  topicNotes,
  VERDICT_FOOTER,
  VERDICT_WHY,
  verdictReply,
  type Db,
  type QuizVerdict,
  type Unit,
} from './pack';
import {reply, tutorSetup, type ChatMessage, type ReplyStats} from './llm';

export type Quiz = {queue: [string, string[]][]; asked: [string, string[]] | null; right: number; done: number};

/** The quiz's words to the learner, written by code: the verdict is quizCheck's, the answer the course's. */
const QUIZ_SAYS: Record<QuizVerdict, (t: string) => string> = {
  right: t => `Right! ${t}`,
  case: t => `Right, but mind the capital letters: ${t}`,
  article: t => `Almost: German nouns go with their article: ${t}`,
  wrong: t => `Not quite. The course says: ${t}`,
};
const quizAsk = (q: [string, string[]]) => `How do you say "${q[0]}" in German?`;

function shuffled<T>(xs: T[]): T[] {
  const a = [...xs];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

// App-written messages are shown but never sent to the model (code: true): measured on the phone (§28.3), a
// "From the course: ..." line in the history made Granite write its own, with chapters that do not exist.
const byCode = (content: string): ChatMessage => ({role: 'assistant', content, code: true});

export const lessonStarted = (u: Unit) =>
  byCode(`Lesson: ${u.title}. Ask me anything about this chapter, or tap Quiz to practise its words.`);
export const lessonLeft = (u: Unit) => byCode(`You left ${u.title}. Open Course to pick a chapter.`);

export function quizStart(pack: Db, unit: Unit, order: 'random' | 'course' = 'random'): {quiz: Quiz; message: ChatMessage} {
  const items = quizItems(pack, unit.id);
  const [first, ...rest] = order === 'random' ? shuffled(items) : items;
  return {quiz: {queue: rest, asked: first, right: 0, done: 0}, message: byCode(`Quiz on ${unit.title}. ${quizAsk(first)}`)};
}

export const quizStop = (quiz: Quiz) => byCode(`Quiz over: ${quiz.right} of ${quiz.done} right.`);

export type Turn = {messages: ChatMessage[]; quiz: Quiz | null; stats: ReplyStats | null; facts: string; route: string;
  raw?: string};

// "Why?" right after the code's haben/sein verdict (§29): grounded on the course's auxiliary rule (VERDICT_WHY),
// not left to the model's memory (Review 7 F1: it said "sehen, hören, wissen take sein")
const WHY = /^\W*(why|warum|wieso|weshalb|por ?qu[eé]|perch[eé]|pourquoi)\b[^.!?]{0,30}\?*\s*$/iu;

/** The learner's message `text` after `messages`: a quiz answer (code), a haben/sein verdict (code) or a model
 * reply with the pack's grounding and, under it, the chapter pointer (code). */
export async function turn(
  ctx: LlamaContext,
  pack: Db | null,
  language: string,
  unit: Unit | null,
  quiz: Quiz | null,
  messages: ChatMessage[],
  text: string,
  onText: (soFar: string) => void,
): Promise<Turn> {
  // a question during the quiz goes to the tutor; the quiz word stays open
  if (quiz?.asked && !text.endsWith('?')) {
    // the quiz is code: checked against the course's own list, the model is not called
    const v = quizCheck(quiz.asked[1], text);
    const ok = v === 'right' || v === 'case';
    const [next, ...rest] = quiz.queue;
    const said = QUIZ_SAYS[v](quiz.asked[1].join(' / '));
    return {
      messages: [...messages, {role: 'user', content: text, code: true},
        byCode(next ? `${said}\n\n${quizAsk(next)}` : `${said}\n\nThat was the last word.`)],
      quiz: {queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1},
      stats: null, facts: '', route: `quiz:${v}`,
    };
  }
  const history: ChatMessage[] = [...messages, {role: 'user', content: text}];
  // check aux5 (§27.4): a flagged sentence gets the pack's own reply; the model is not called
  const fixed = pack ? verdictReply(pack, text) : '';
  if (fixed) {
    const body = fixed.endsWith(VERDICT_FOOTER) ? fixed.slice(0, -VERDICT_FOOTER.length).trim() : fixed;
    return {messages: [...history, {role: 'assistant', content: body, aside: VERDICT_FOOTER}],
      quiz, stats: null, facts: '', route: 'verdict'};
  }
  const last = messages[messages.length - 1];
  const why = pack && last?.aside === VERDICT_FOOTER && WHY.test(text);
  const asked = why ? VERDICT_WHY : text;
  const facts = pack ? grounding(pack, asked, unit?.id ?? null) : '';
  const topic = !!pack && topicNotes(pack, asked).length > 0;
  const lesson = pack && unit ? lessonContext(pack, unit.id) : null;
  const out = await reply(ctx, history, onText, facts, tutorSetup(language, lesson, topic));
  // §28.2: the chapter that teaches the topic the learner named, written by code
  const pointer = pack && !why ? coursePointer(pack, text, unit?.id ?? null) : '';
  return {messages: [...history, {role: 'assistant', content: out.text, ...(pointer ? {aside: pointer} : {})}],
    quiz, stats: out.stats, facts, route: why ? 'model:why' : topic ? 'model:topic' : 'model', raw: out.raw};
}
