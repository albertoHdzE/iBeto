// One tutor turn and the lesson/quiz actions, shared by the chat screen (App.tsx) and the on-device self-test
// (selftest.ts), so a scripted run goes through exactly the code a learner's message does.
import type {LlamaContext} from 'llama.rn';
import {courseAnswer} from './courseAnswers';
import {chapterAsked, chapterSays} from './chapterAsk';
import {
  courseStrings,
  frenchPilotStrings,
  frenchQuizStrings,
  germanQuizStrings,
  otherCourseStrings,
  targetName,
  targetSwitched,
} from './courseStrings';
import {course} from './courses';

import {
  coursePointer,
  grounding,
  lessonContext,
  packCoverage,
  packTarget,
  quizCheck,
  quizChecker,
  quizItems,
  topicNotes,
  unitVocab,
  VERDICT_FOOTER,
  VERDICT_WHY,
  verdictReply,
  type Db,
  type QuizVerdict,
  type Target,
  type Unit,
} from './pack';
import {
  download,
  frenchPracticePrompt,
  frenchPracticeSetup,
  isDownloaded,
  load,
  reply,
  tutorSetup,
  type ChatMessage,
  type ReplyStats,
} from './llm';
import type {ModelSpec} from './models';

export type Quiz = {queue: [string, string[]][]; asked: [string, string[]] | null; right: number; done: number};

/** The quiz's words to the learner, written by code: the verdict is quizCheck's, the answer the course's. The
 * wording is the German pack's (courseStrings.ts GERMAN_QUIZ), in the reply language; the scoring is unchanged. */
const quizSays = (v: QuizVerdict, t: string, language?: string) => germanQuizStrings(language).says[v](t);
/** The question for a quiz word, in the wording of the pack's course (German, French, or any other course by its
 * registry name). */
const quizAsk = (q: [string, string[]], language?: string, target: Target = 'de') =>
  target === 'de' ? germanQuizStrings(language).ask(q[0])
    : target === 'fr' ? frenchQuizStrings(language).ask(q[0])
      : otherCourseStrings(language).ask(q[0], targetName(target, language));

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

// `language` (all below): the reply language, as in settings.ts; omitted or unknown -> the English wording.
export const lessonStarted = (u: Unit, language?: string, target: Target = 'de') =>
  byCode((target === 'de' ? courseStrings(language) : target === 'fr' ? frenchPilotStrings(language)
    : otherCourseStrings(language)).lessonStarted(u.title));
export const lessonLeft = (u: Unit, language?: string) => byCode(courseStrings(language).lessonLeft(u.title));

/** What a course other than German says about its pack: what it actually holds, counted. */
const coverageSays = (pack: Db, target: Target, language?: string) =>
  target === 'fr' ? frenchPilotStrings(language).coverage(packCoverage(pack))
    : otherCourseStrings(language).coverage(packCoverage(pack), targetName(target, language), course(target).preview);

/** The app's notice after the learner switched course language (the chat starts afresh with it). Courses other
 * than German add what the pack actually holds. */
export function targetSwitchedSays(pack: Db | null, target: Target, language?: string): ChatMessage {
  const said = targetSwitched(target, language);
  return byCode(target !== 'de' && pack ? `${said} ${coverageSays(pack, target, language)}` : said);
}

/** quiz is null when the chapter has no words to practise (the message says so). */
export function quizStart(pack: Db, unit: Unit, order: 'random' | 'course' = 'random', language?: string):
  {quiz: Quiz | null; message: ChatMessage} {
  const items = quizItems(pack, unit.id);
  const say = courseStrings(language);
  const target = packTarget(pack);
  if (items.length === 0) {
    return {quiz: null,
      message: byCode((target === 'de' ? say : target === 'fr' ? frenchPilotStrings(language)
        : otherCourseStrings(language)).quizEmpty(unit.title))};
  }
  const [first, ...rest] = order === 'random' ? shuffled(items) : items;
  return {quiz: {queue: rest, asked: first, right: 0, done: 0},
    message: byCode(say.quizStart(unit.title, quizAsk(first, language, target)))};
}

export const quizStop = (quiz: Quiz, language?: string) =>
  byCode(courseStrings(language).quizStop(quiz.right, quiz.done));

export type Turn = {messages: ChatMessage[]; quiz: Quiz | null; stats: ReplyStats | null; facts: string; route: string;
  raw?: string};

// "Why?" right after the code's haben/sein verdict (§29): grounded on the course's auxiliary rule (VERDICT_WHY),
// not left to the model's memory (Review 7 F1: it said "sehen, hören, wissen take sein")
const WHY = /^\W*(why|warum|wieso|weshalb|por ?qu[eé]|perch[eé]|pourquoi)\b[^.!?]{0,30}\?*\s*$/iu;

/** What the app says, by code, to a message only the model could answer while the model is not loaded. */
export function modelAbsentSays(pack: Db | null, quiz: Quiz | null, language?: string): string {
  const say = courseStrings(language);
  const target = packTarget(pack);
  const then = quiz?.asked
    ? say.absentQuizOpen(quizAsk(quiz.asked, language, target))
    : pack
      ? target === 'de' ? say.absentCourse : target === 'fr' ? frenchPilotStrings(language).practise
        : otherCourseStrings(language).practise
      : say.absentNoPack;
  return say.modelAbsent(then);
}

const FR_CUE_WORDS = 30;

/** The open chapter's cues for French practice, from the pack only: its title/level line and its first words. */
export function frenchCues(pack: Db, unit: Unit): string {
  const ws = unitVocab(pack, unit.id).slice(0, FR_CUE_WORDS).map(v => `${v.target} = ${v.gloss}`);
  return lessonContext(pack, unit.id) + (ws.length ? `\nChapter words (French = English, from the course): ${ws.join('; ')}` : '');
}

/** Whether a message during a quiz answers it. A message ending in '?' asks the tutor instead, unless it is not
 * wrong or the course item is itself a question ("Woher kommst du?", "Comment ça va ?"). */
export function answersQuiz(targets: string[], text: string, verdict: string): boolean {
  return !text.endsWith('?') || verdict !== 'wrong' || targets.some(t => t.trim().endsWith('?'));
}

/** A question about the course's chapters ("the first lesson", "Kapitel 3", "which lessons are there?"): the app
 * answers from the pack (src/chapterAsk.ts), offering to start the chapter; the model is not called. */
function chapterTurn(pack: Db, target: Target, language: string, unit: Unit | null, quiz: Quiz | null,
  messages: ChatMessage[], text: string): Turn | null {
  const ask = chapterAsked(pack, text, unit);
  if (!ask) {
    return null;
  }
  const says = chapterSays(pack, ask, targetName(target, language), unit, language);
  return {
    messages: [...messages, {role: 'user', content: text, code: true},
      {...byCode(says), ...(ask.kind === 'card' ? {start: ask.unit.id} : {})}],
    quiz, stats: null, facts: '', route: `chapter:${ask.kind}`,
  };
}

/** turn() for a course other than German: the code's quiz with the course's checker, else (French only: chat
 * 'practice' in the registry) practice with the scoped French prompt if one is synced and the model is loaded,
 * else the app's notice. No German grounding, rule, course answer, verdict, pointer or prompt runs here; a course
 * with chat 'none' (Japanese) never reaches the model. */
async function courseTurn(
  target: Target,
  ctx: LlamaContext | null,
  pack: Db,
  language: string,
  unit: Unit | null,
  quiz: Quiz | null,
  messages: ChatMessage[],
  text: string,
  onText: (soFar: string) => void,
): Promise<Turn> {
  if (quiz?.asked) {
    const v = quizChecker(target)(quiz.asked[1], text);
    if (answersQuiz(quiz.asked[1], text, v)) {
      const ok = v === 'right' || v === 'case';
      const [next, ...rest] = quiz.queue;
      const says: Record<string, (t: string) => string> =
        target === 'fr' ? frenchQuizStrings(language).says : otherCourseStrings(language).says;
      const said = says[v](quiz.asked[1].join(' / '));
      return {
        messages: [...messages, {role: 'user', content: text, code: true},
          byCode(`${said}\n\n${next ? quizAsk(next, language, target) : courseStrings(language).lastWord}`)],
        quiz: {queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1},
        stats: null, facts: '', route: `quiz:${v}`,
      };
    }
  }
  const chapter = chapterTurn(pack, target, language, unit, quiz, messages, text);
  if (chapter) {
    return chapter;
  }
  const fp = frenchPilotStrings(language);
  const prompt = course(target).chat === 'practice' && target === 'fr' ? frenchPracticePrompt() : null;
  if (!prompt) {
    const other = otherCourseStrings(language);
    const practise = target === 'fr' ? fp.practise : other.practise;
    const then = quiz?.asked ? courseStrings(language).absentQuizOpen(quizAsk(quiz.asked, language, target)) : practise;
    const cov = coverageSays(pack, target, language);
    return {messages: [...messages, {role: 'user', content: text, code: true},
      byCode(target === 'fr' ? fp.chatUnavailable(cov, then) : other.chatUnavailable(targetName(target, language), cov, then))],
      quiz, stats: null, facts: '', route: `${target}:unavailable`};
  }
  if (!ctx) {
    return {messages: [...messages, {role: 'user', content: text, code: true}, byCode(modelAbsentSays(pack, quiz, language))],
      quiz, stats: null, facts: '', route: 'no-model'};
  }
  const history: ChatMessage[] = [...messages, {role: 'user', content: text}];
  const system = frenchPracticeSetup(prompt, language, unit ? frenchCues(pack, unit) : null);
  const out = await reply(ctx, history, onText, '', '', system);
  return {messages: [...history, {role: 'assistant', content: out.text, aside: fp.practiceAside}],
    quiz, stats: out.stats, facts: '', route: 'fr:model', raw: out.raw};
}

/** The learner's message `text` after `messages`: a quiz answer (code), a haben/sein verdict (code) or a model
 * reply with the pack's grounding and, under it, the chapter pointer (code). With no model (ctx null: absent,
 * downloading, loading or failed) the first two still work and nothing else is generated: the app says so, by
 * code, and the exchange is code-only so the model never sees a question it did not answer. */
export async function turn(
  ctx: LlamaContext | null,
  pack: Db | null,
  language: string,
  unit: Unit | null,
  quiz: Quiz | null,
  messages: ChatMessage[],
  text: string,
  onText: (soFar: string) => void,
): Promise<Turn> {
  if (pack && packTarget(pack) !== 'de') {
    return courseTurn(packTarget(pack), ctx, pack, language, unit, quiz, messages, text, onText);
  }
  // the quiz is code: checked against the course's own list, the model is not called
  const v = quiz?.asked ? quizCheck(quiz.asked[1], text) : null;
  // a question during the quiz goes to the tutor; the quiz word stays open
  if (quiz?.asked && v && answersQuiz(quiz.asked[1], text, v)) {
    const ok = v === 'right' || v === 'case';
    const [next, ...rest] = quiz.queue;
    const said = quizSays(v, quiz.asked[1].join(' / '), language);
    return {
      messages: [...messages, {role: 'user', content: text, code: true},
        byCode(`${said}\n\n${next ? quizAsk(next, language) : courseStrings(language).lastWord}`)],
      quiz: {queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1},
      stats: null, facts: '', route: `quiz:${v}`,
    };
  }
  const chapter = pack ? chapterTurn(pack, 'de', language, unit, quiz, messages, text) : null;
  if (chapter) {
    return chapter;
  }
  const history: ChatMessage[] = [...messages, {role: 'user', content: text}];
  const answer = courseAnswer(pack, language, text, messages[messages.length - 1]?.courseTopic);
  if (answer) {
    return {messages: [...messages, {role: 'user', content: text, code: true},
      {...byCode(answer.text), aside: answer.credit, courseTopic: answer.topic}],
      quiz, stats: null, facts: '', route: `course:${answer.topic}`};
  }
  // check aux5 (§27.4): a flagged sentence gets the pack's own reply; the model is not called
  const fixed = pack ? verdictReply(pack, text) : '';
  if (fixed) {
    const body = fixed.endsWith(VERDICT_FOOTER) ? fixed.slice(0, -VERDICT_FOOTER.length).trim() : fixed;
    return {messages: [...history, {role: 'assistant', content: body, aside: VERDICT_FOOTER}],
      quiz, stats: null, facts: '', route: 'verdict'};
  }
  if (!ctx) {
    const pointer = pack ? coursePointer(pack, text, unit?.id ?? null) : '';
    return {messages: [...messages, {role: 'user', content: text, code: true},
      {...byCode(modelAbsentSays(pack, quiz, language)), ...(pointer ? {aside: pointer} : {})}],
      quiz, stats: null, facts: '', route: 'no-model'};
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

/** Where the on-device model is. The app works without it (course, quiz, credits, language); chat needs 'ready'. */
export type ModelPhase =
  | {kind: 'checking'}
  | {kind: 'need-download'}
  | {kind: 'downloading'; fraction: number}
  | {kind: 'loading'; pct: number}
  | {kind: 'ready'}
  | {kind: 'error'; step: 'check' | 'download' | 'load'; message: string};

export type ModelIO = {
  isDownloaded: (m: ModelSpec) => Promise<boolean>;
  download: (m: ModelSpec, onProgress: (fraction: number) => void) => Promise<void>;
  load: (m: ModelSpec, onProgress?: (pct: number) => void) => Promise<LlamaContext>;
};
const MODEL_IO: ModelIO = {isDownloaded, download: (m, p) => download(m, p), load};

/** The native implementation can return void even though llama.rn declares a promise. */
export async function stopGeneration(ctx: Pick<LlamaContext, 'stopCompletion'> | null): Promise<void> {
  try {
    await ctx?.stopCompletion();
  } catch {
    // The generation may already have ended while the user was switching screens.
  }
}

export async function releaseQuietly(ctx: LlamaContext | null | undefined): Promise<void> {
  try {
    await ctx?.release();
  } catch {
    // already released or never fully loaded: nothing left to free
  }
}

/** Get the model to a loaded context, reporting each phase through `show`. mode 'check' (start-up and Retry)
 * re-checks the file: complete -> load it, missing or incomplete -> 'need-download' (no download without a tap);
 * 'download' fetches it if missing, then loads; 'redownload' fetches it even if present (a file that will not
 * load). Returns the context, or null on failure, on 'need-download', or when `alive()` turned false meanwhile
 * (unmounted: a context loaded too late is released, nothing more is shown). The caller marks 'ready'. */
export async function prepareModel(
  m: ModelSpec,
  mode: 'check' | 'download' | 'redownload',
  show: (p: ModelPhase) => void,
  alive: () => boolean,
  io: ModelIO = MODEL_IO,
): Promise<LlamaContext | null> {
  const say = (p: ModelPhase) => {
    if (alive()) {
      show(p);
    }
  };
  let step: 'check' | 'download' | 'load' = 'check';
  try {
    say({kind: 'checking'});
    const present = await io.isDownloaded(m);
    if (!alive()) {
      return null;
    }
    if (!present && mode === 'check') {
      say({kind: 'need-download'});
      return null;
    }
    if (!present || mode === 'redownload') {
      step = 'download';
      say({kind: 'downloading', fraction: 0});
      await io.download(m, fraction => say({kind: 'downloading', fraction}));
      if (!alive()) {
        return null; // the verified file stays: the next start loads it
      }
    }
    step = 'load';
    say({kind: 'loading', pct: 0});
    const ctx = await io.load(m, pct => say({kind: 'loading', pct}));
    if (!alive()) {
      await releaseQuietly(ctx);
      return null;
    }
    return ctx;
  } catch (e) {
    say({kind: 'error', step, message: e instanceof Error ? e.message : String(e)});
    return null;
  }
}
