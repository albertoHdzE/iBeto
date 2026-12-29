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
  practiceStrings,
  sayStrings,
  stepStrings,
  targetName,
  targetSwitched,
} from './courseStrings';
import {course} from './courses';
import type {Cards} from './cards';
import {markDone, type Progress, type StepResult} from './course';
import {noteCredit, notePieces, planLine, planState, type Atom} from './lessonPlan';
export {planLine};
import {sayAsked, sayCredit, sayHits} from './howSay';
import {checkCloze, isRight, practiceIntent, practiceNext, practiceRound, SKIP, SOCIAL, type Cloze, type Practice} from './practice';

import {
  coursePointer,
  grounding,
  lessonContext,
  packCoverage,
  packLang,
  packTarget,
  quizCheck,
  quizChecker,
  quizItems,
  topicNotes,
  units,
  unitVocab,
  VERDICT_FOOTER,
  VERDICT_WHY,
  verdictReply,
  type AnyQuizVerdict,
  type Db,
  type Target,
  type Unit,
} from './pack';
import {
  download,
  isDownloaded,
  load,
  practicePrompt,
  practiceSetup,
  reply,
  tutorSetup,
  type ChatMessage,
  type ReplyId,
  type ReplyStats,
} from './llm';
import type {ModelSpec} from './models';

/** The chapter's word quiz (queue/asked) or, while `practice` is set, Beto's fill-in-the-blank round (src/practice.ts;
 * queue and asked are then empty). right/done count the answers of either (the score shown in the chat). */
export type Quiz = {queue: [string, string[]][]; asked: [string, string[]] | null; right: number; done: number;
  practice?: Practice; teach?: Teach};
/** A grammar step open in the chat (src/lessonPlan.ts): which note, which of its pieces was sent last. */
export type Teach = {unit: string; note: string; piece: number};
/** What the turn finished or skipped in the chapter's plan: the app saves it in the learner's progress. */
export type Mark = {unit: string; key: string; result: StepResult};
/** The learner's saved state the plan is read from. */
export type Learner = {progress: Progress; cards: Cards};

/** The words for a verdict of the course's checker, written by code, in the course's own wording (German: GERMAN_QUIZ,
 * French: FRENCH_QUIZ, any other course: OTHER) and the reply language. */
const verdictSays = (target: Target, v: AnyQuizVerdict, t: string, language?: string): string => {
  const says = (target === 'de' ? germanQuizStrings(language).says : target === 'fr' ? frenchQuizStrings(language).says
    : otherCourseStrings(language).says) as Record<string, (x: string) => string>;
  return (says[v] ?? says.wrong)(t);
};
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
/** Beto opens a chapter (the same words in every course); `wordsFirst`: its words are shown next. */
export const lessonStarted = (u: Unit, language?: string, wordsFirst = true) =>
  byCode(practiceStrings(language).hello(u.title, wordsFirst));
/** Beto opens a chapter without a word list (chapterAtoms has no words atom): its lesson steps come next. */
export const lessonStartedSteps = (u: Unit, language?: string) => byCode(practiceStrings(language).helloSteps(u.title));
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
export function quizStart(pack: Db, unit: Unit, order: 'random' | 'course' = 'random', language?: string,
  max = Infinity): {quiz: Quiz | null; message: ChatMessage} {
  const items = quizItems(pack, unit.id);
  const say = courseStrings(language);
  const target = packTarget(pack);
  if (items.length === 0) {
    return {quiz: null,
      message: byCode((target === 'de' ? say : target === 'fr' ? frenchPilotStrings(language)
        : otherCourseStrings(language)).quizEmpty(unit.title))};
  }
  const [first, ...rest] = (order === 'random' ? shuffled(items) : items).slice(0, max);
  return {quiz: {queue: rest, asked: first, right: 0, done: 0},
    message: byCode(say.quizStart(unit.title, quizAsk(first, language, target)))};
}

export const quizStop = (quiz: Quiz, language?: string) =>
  byCode(quiz.practice ? practiceStrings(language).stop(quiz.right, quiz.done)
    : courseStrings(language).quizStop(quiz.right, quiz.done));

// ---- Beto-led practice (src/practice.ts): the round's messages; the checking is practice.ts's ----
const clozeAsk = (c: Cloze) => `${c.shown}\n“${c.gloss}”`;

/** Beto starts the chapter's fill-in-the-blank round (after its starter words), or null if it has no words: what the
 * round is, then its first gap, as two messages (the app shows them one after the other, src/pace.ts). `cards`: the
 * learner's cards, so the round has the words studied; `afterWords`: the learner has just seen them. */
export function practiceStart(pack: Db, unit: Unit, language?: string, cards: Cards = {}, afterWords = false):
  {quiz: Quiz; messages: ChatMessage[]} | null {
  const p = practiceRound(pack, unit.id, cards);
  if (!p) {
    return null;
  }
  return {quiz: {queue: [], asked: null, right: 0, done: 0, practice: p},
    messages: [byCode(practiceStrings(language).start(afterWords)), byCode(clozeAsk(p.asked))]};
}

/** The end of a round: the score, then the chapter's next step (src/lessonPlan.ts), the round marked done. */
function practiceEnd(pack: Db, unit: Unit | null, right: number, done: number, language: string | undefined,
  learner: Learner): {messages: ChatMessage[]; quiz: Quiz | null; marks: Mark[]} {
  const out: ChatMessage[] = [byCode(practiceStrings(language).done(right, done))];
  if (!unit) {
    return {messages: out, quiz: null, marks: []};
  }
  const marks = [{unit: unit.id, key: 'gaps', result: {right, total: done}}];
  const next = nextStep(pack, unit, learner, marks, language);
  return {messages: [...out, ...next.messages], quiz: next.quiz, marks};
}

/** A message during the round: an answer (checked by code, letter by letter), a skip, or anything else (the usual
 * turn, `rest`, answers it; then the open item is asked again). */
async function practiceTurn(pack: Db, language: string, unit: Unit | null, quiz: Quiz & {practice: Practice},
  messages: ChatMessage[], text: string, rest: () => Promise<Turn>, learner: Learner): Promise<Turn> {
  const p = quiz.practice;
  const s = practiceStrings(language);
  const target = packTarget(pack);
  const checked = checkCloze(p.asked, text, packLang(pack));
  const intent = practiceIntent(p.asked, text, checked.verdict, checked.letters !== null);
  if (intent === 'other') {
    const r = await rest();
    return {...r, messages: [...r.messages, byCode(s.resume), byCode(clozeAsk(p.asked))]};
  }
  if (intent === 'social') { // "Hallo!", "ok": a person answers in kind, then the gap again; nothing is judged
    return {messages: [...messages, {role: 'user', content: text, code: true}, byCode(s.social), byCode(clozeAsk(p.asked))],
      quiz, stats: null, facts: '', route: 'practice:social'};
  }
  const ok = intent === 'answer' && isRight(checked.verdict);
  const said = verdictSays(target, intent === 'skip' ? 'wrong' : checked.verdict, p.asked.full, language);
  const {next, back} = practiceNext(p, ok);
  const right = quiz.right + (ok ? 1 : 0);
  const done = quiz.done + 1;
  const answer: ChatMessage = {
    ...byCode([said, back ? s.back : ''].filter(Boolean).join('\n\n')),
    ...(intent === 'answer' && checked.letters ? {letters: checked.letters} : {}),
  };
  const user: ChatMessage = {role: 'user', content: text, code: true};
  if (next) { // the verdict, then the next gap in its own message
    return {messages: [...messages, user, answer, byCode(clozeAsk(next.asked))], quiz: {...quiz, practice: next, right, done},
      stats: null, facts: '', route: `practice:${intent === 'skip' ? 'skip' : checked.verdict}`};
  }
  const open = units(pack).find(u => u.id === p.unit) ?? unit;
  const end = practiceEnd(pack, open, right, done, language, learner);
  return {messages: [...messages, user, answer, ...end.messages], quiz: end.quiz,
    stats: null, facts: '', route: `practice:${checked.verdict}:end`, marks: end.marks};
}

/** "How do I say X?" (or "what does X mean?") answered from the open course's words, by code, with the chapter
 * that teaches them; null when the course has no such row (the usual route answers). */
function sayTurn(pack: Db, target: Target, language: string, unit: Unit | null, quiz: Quiz | null,
  messages: ChatMessage[], text: string): Turn | null {
  const ask = sayAsked(text, target);
  const hits = ask ? sayHits(pack, ask, unit) : [];
  if (!hits.length) {
    return null;
  }
  const s = sayStrings(language);
  const titles = [...new Set(hits.map(h => h.unit.title))];
  const body = `${s.head(targetName(target, language), hits[0].exact)}\n` +
    hits.map(h => `• ${h.target} — ${h.gloss}`).join('\n') + `\n\n${s.chapters(titles)}`;
  const credit = sayCredit(pack, hits);
  return {messages: [...messages, {role: 'user', content: text, code: true}, {...byCode(body), ...(credit ? {aside: credit} : {})}],
    quiz, stats: null, facts: '', route: `say:${hits[0].exact ? 'exact' : 'near'}`};
}

export type Turn = {messages: ChatMessage[]; quiz: Quiz | null; stats: ReplyStats | null; facts: string; route: string;
  raw?: string; marks?: Mark[]; unit?: string};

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

const CUE_WORDS = 30;

/** The open chapter's cues for practice chat, from the pack only: its title/level line and its first words. The
 * glosses are the course's own: English translations (French) or English definitions (the English course). */
export function practiceCues(pack: Db, target: Target, unit: Unit): string {
  const ws = unitVocab(pack, unit.id).slice(0, CUE_WORDS).map(v => `${v.target} = ${v.gloss}`);
  const pair = `${targetName(target, 'English')} = ${target === 'en' ? 'English definition' : 'English'}`;
  return lessonContext(pack, unit.id) + (ws.length ? `\nChapter words (${pair}, from the course): ${ws.join('; ')}` : '');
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

/** turn() for a course other than German: the code's quiz with the course's checker, else (chat 'practice' in the
 * registry: French, English) practice with the scoped practice prompt if one is synced and the model is loaded,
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
      const said = verdictSays(target, v, quiz.asked[1].join(' / '), language);
      return {
        messages: [...messages, {role: 'user', content: text, code: true},
          byCode(`${said}\n\n${next ? quizAsk(next, language, target) : courseStrings(language).lastWord}`)],
        quiz: {queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1},
        stats: null, facts: '', route: `quiz:${v}`,
      };
    }
  }
  const said = sayTurn(pack, target, language, unit, quiz, messages, text);
  if (said) {
    return said;
  }
  const chapter = chapterTurn(pack, target, language, unit, quiz, messages, text);
  if (chapter) {
    return chapter;
  }
  const fp = frenchPilotStrings(language);
  const prompt = course(target).chat === 'practice' ? practicePrompt() : null;
  if (!prompt) {
    const other = otherCourseStrings(language);
    const practise = target === 'fr' ? fp.practise : other.practise;
    const then = quiz?.asked ? courseStrings(language).absentQuizOpen(quizAsk(quiz.asked, language, target)) : practise;
    const ask = sayAsked(text, target);
    if (ask) { // "how do I say X?" that the course cannot answer: say so, not "chat unavailable"
      return {messages: [...messages, {role: 'user', content: text, code: true},
        byCode(`${sayStrings(language).missing(targetName(target, language), ask.phrase)} ${then}`)],
        quiz, stats: null, facts: '', route: 'say:none'};
    }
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
  const system = practiceSetup(prompt, targetName(target, 'English'), language, unit ? practiceCues(pack, target, unit) : null);
  const out = await reply(ctx, history, onText, '', '', system);
  const aside = target === 'fr' ? fp.practiceAside : otherCourseStrings(language).practiceAside(targetName(target, language));
  return {messages: [...history, {role: 'assistant', content: out.text, aside}],
    quiz, stats: out.stats, facts: '', route: `${target}:model`, raw: out.raw};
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
  learner: Learner = {progress: {}, cards: {}},
): Promise<Turn> {
  const rest = () => courseOrGerman(ctx, pack, language, unit, quiz, messages, text, onText);
  if (pack && quiz?.teach) {
    return teachTurn(pack, language, quiz as Quiz & {teach: Teach}, messages, text, learner, rest);
  }
  if (pack && quiz?.practice) {
    // the round: open while it lasts; any other message is answered with the round paused (quiz kept as it is)
    return practiceTurn(pack, language, unit, quiz as Quiz & {practice: Practice}, messages, text, rest, learner);
  }
  if (pack && !quiz?.asked) {
    const step = stepAsked(text);
    if (step) {
      return step === 'other' ? {messages: [...messages, {role: 'user', content: text, code: true},
        byCode(stepStrings(language).other)], quiz, stats: null, facts: '', route: 'step:other'}
        : startTurn(pack, language, unit, messages, text, learner);
    }
  }
  const r = await rest();
  // the word quiz's last answer: the quiz step is done, the plan goes on
  if (pack && unit && quiz?.asked && !quiz.practice && r.quiz && !r.quiz.asked && r.route.startsWith('quiz:')) {
    const marks = [{unit: unit.id, key: 'quiz', result: {right: r.quiz.right, total: r.quiz.done}}];
    const next = nextStep(pack, unit, learner, marks, language);
    return {...r, messages: [...r.messages, ...next.messages], quiz: next.quiz ?? r.quiz, marks};
  }
  return r;
}

// ---- step by step (src/lessonPlan.ts): the chapter's plan, one small piece at a time ----
const applyMarks = (progress: Progress, marks: Mark[]) =>
  marks.reduce((p, m) => markDone(p, m.unit, m.key, m.result), progress);

const withReplies = (m: ChatMessage, replies: ReplyId[]): ChatMessage => ({...m, replies});

/** One piece of a grammar note, the course's text unchanged and credited, with its quick replies. */
function pieceSays(pack: Db, atom: Atom, i: number): ChatMessage {
  const pieces = notePieces(pack, atom.noteId!);
  const credit = noteCredit(pack, atom.noteId!);
  const head = `📖 ${atom.title}${pieces.length > 1 ? ` · ${i + 1}/${pieces.length}` : ''}`;
  return withReplies({...byCode(`${head}\n\n${pieces[i]}`), ...(credit ? {aside: credit} : {})},
    i + 1 < pieces.length ? ['next', 'more', 'skip'] : ['next', 'skip']);
}

/** Beto starts a step of the chapter (null: the chapter is done). */
function stepStart(pack: Db, unit: Unit, atom: Atom | null, language: string | undefined, cards: Cards):
  {messages: ChatMessage[]; quiz: Quiz | null} {
  const s = stepStrings(language);
  if (!atom) {
    return {messages: [byCode(s.chapterDone(unit.title))], quiz: null};
  }
  if (atom.kind === 'words') {
    return {messages: [withReplies(byCode(s.wordsNext), ['words'])], quiz: null};
  }
  if (atom.kind === 'gaps') {
    const p = practiceStart(pack, unit, language, cards);
    return p ?? {messages: [byCode(s.chapterDone(unit.title))], quiz: null};
  }
  if (atom.kind === 'note') {
    return {messages: [pieceSays(pack, atom, 0)],
      quiz: {queue: [], asked: null, right: 0, done: 0, teach: {unit: unit.id, note: atom.noteId!, piece: 0}}};
  }
  const q = quizStart(pack, unit, 'random', language, STEP_QUIZ);
  return {messages: [q.message], quiz: q.quiz};
}
/** The quiz step: a few of the chapter's words, not all of them (a step is small). */
export const STEP_QUIZ = 10;

/** The step after these marks. */
function nextStep(pack: Db, unit: Unit, learner: Learner, marks: Mark[], language: string | undefined) {
  const state = planState(pack, unit.id, applyMarks(learner.progress, marks), learner.cards);
  return stepStart(pack, unit, state.current, language, learner.cards);
}

// what the learner says to a step: "tell me more", "got it"/"next"/"ok" (or a hello), "skip"; the quick replies' labels
// in any reply language count as typed
const MORE = /^\W*(tell me more|more|more please|explain( more| that)?|m[aá]s|cu[eé]ntame m[aá]s|expl[ií]ca(me)?( m[aá]s)?|plus|dis-m'en plus|explique|di pi[uù]|dimmi di pi[uù]|spiega(mi)?|mais|conta mais|explica|mehr|erz[aä]hl mehr|erkl[aä]r)\W*$/iu;
const NEXT = /^\W*(next|got it|understood|done|clear|entendido|entendi|listo|siguiente|compris|suivant|capito|prossimo|pr[oó]ximo|verstanden|n[aä]chste|alles klar)\W*$/iu;
// "teach me", "what's next", "continue" (outside a round or quiz): Beto opens the plan
const START = /^\W*(teach me|let'?s (start|begin|continue|go on|learn)|what'?s next|continue|go on|ens[eé][ñn]ame|sigamos|seguimos|seguir|continuar|contin[uú]a|qu[eé] sigue|apprends-moi|on continue|continuons|continuer|la suite|insegnami|continuiamo|continua|andiamo avanti|ensina-me|me ensina|vamos continuar|bring mir|lass uns (anfangen|weitermachen)|weitermachen|was kommt (jetzt|als n[aä]chstes))\b/iu;
const OTHER = /^\W*(something else|otra cosa|autre chose|qualcos'altro|outra coisa|etwas anderes)\W*$/iu;
const LABELS = (id: ReplyId) => new Set(['English', 'Spanish', 'French', 'Italian', 'Portuguese']
  .map(l => stepStrings(l).replies[id].toLowerCase()));

/** "Teach me", "continue" (start the plan), "something else", or null. */
export function stepAsked(text: string): 'start' | 'other' | null {
  const t = text.trim();
  if (LABELS('other').has(t.toLowerCase()) || OTHER.test(t)) {
    return 'other';
  }
  return LABELS('continue').has(t.toLowerCase()) || START.test(t) ? 'start' : null;
}

/** During a grammar step: more of the note, done (next step), skipped, or anything else. */
export function teachIntent(text: string): 'more' | 'next' | 'skip' | 'other' {
  const t = text.trim();
  const low = t.toLowerCase();
  if (LABELS('more').has(low) || MORE.test(t)) {
    return 'more';
  }
  if (LABELS('next').has(low) || NEXT.test(t) || SOCIAL.test(t)) {
    return 'next';
  }
  return LABELS('skip').has(low) || SKIP.test(t) ? 'skip' : 'other';
}

/** A message while a grammar step is open. */
async function teachTurn(pack: Db, language: string, quiz: Quiz & {teach: Teach}, messages: ChatMessage[], text: string,
  learner: Learner, rest: () => Promise<Turn>): Promise<Turn> {
  const t = quiz.teach;
  const unit = units(pack).find(u => u.id === t.unit);
  const state = unit ? planState(pack, unit.id, learner.progress, learner.cards) : null;
  const atom = state?.atoms.find(a => a.atom.noteId === t.note)?.atom;
  if (!unit || !atom) {
    return rest();
  }
  const s = stepStrings(language);
  const user: ChatMessage = {role: 'user', content: text, code: true};
  const intent = teachIntent(text);
  if (intent === 'other') {
    const r = await rest();
    const more = t.piece + 1 < notePieces(pack, t.note).length;
    return {...r, messages: [...r.messages, withReplies(byCode(s.goOn), more ? ['next', 'more', 'skip'] : ['next', 'skip'])],
      quiz};
  }
  if (intent === 'more' && t.piece + 1 < notePieces(pack, t.note).length) {
    return {messages: [...messages, user, pieceSays(pack, atom, t.piece + 1)],
      quiz: {...quiz, teach: {...t, piece: t.piece + 1}}, stats: null, facts: '', route: 'step:more'};
  }
  const result: StepResult = intent === 'skip' ? {right: 0, total: 0, skipped: true} : {right: 0, total: 0};
  const marks = [{unit: unit.id, key: atom.key, result}];
  const next = nextStep(pack, unit, learner, marks, language);
  return {messages: [...messages, user, ...(intent === 'more' ? [byCode(s.noMore)] : []), ...next.messages],
    quiz: next.quiz, stats: null, facts: '', route: `step:${intent}`, marks};
}

/** "Teach me something" / "continue": the plan of the open chapter (or the first unfinished one) in one line, then
 * its current step. */
function startTurn(pack: Db, language: string, unit: Unit | null, messages: ChatMessage[], text: string,
  learner: Learner): Turn {
  const user: ChatMessage = {role: 'user', content: text, code: true};
  const s = stepStrings(language);
  const open = unit && planState(pack, unit.id, learner.progress, learner.cards).current ? unit
    : units(pack).find(u => planState(pack, u.id, learner.progress, learner.cards).current) ?? null;
  if (!open) {
    return {messages: [...messages, user, byCode(s.courseDone)], quiz: null, stats: null, facts: '', route: 'step:all-done'};
  }
  const state = planState(pack, open.id, learner.progress, learner.cards);
  const first = stepStart(pack, open, state.current, language, learner.cards);
  return {messages: [...messages, user, byCode(s.plan(open.title, planLine(state, language))), ...first.messages],
    quiz: first.quiz, stats: null, facts: '', route: `step:start:${state.current!.kind}`,
    ...(open.id !== unit?.id ? {unit: open.id} : {})};
}

/** Beto's welcome when the learner comes back to a chat after a while with a chapter under way, or null. */
export const WELCOME_AFTER_MS = 60 * 60 * 1000;
export function welcomeBack(pack: Db, unit: Unit | null, learner: Learner, language: string | undefined,
  lastAt: number, now: number): ChatMessage | null {
  if (!unit || now - lastAt < WELCOME_AFTER_MS) {
    return null;
  }
  const state = planState(pack, unit.id, learner.progress, learner.cards);
  if (!state.current || state.atoms.every(a => a.status === 'todo')) {
    return null; // done, or not started: nothing to come back to
  }
  const s = stepStrings(language);
  const k = state.current.kind;
  const notes = state.atoms.filter(a => a.atom.kind === 'note');
  const step = k === 'words' ? s.words : k === 'gaps' ? s.gaps : k === 'quiz' ? s.quiz
    : `${s.grammar(notes.findIndex(n => n.atom === state.current) + 1, notes.length)} (${state.current.title})`;
  return withReplies(byCode(s.welcome(unit.title, step)), ['continue', 'other']);
}

async function courseOrGerman(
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
    const said = verdictSays('de', v, quiz.asked[1].join(' / '), language);
    return {
      messages: [...messages, {role: 'user', content: text, code: true},
        byCode(`${said}\n\n${next ? quizAsk(next, language) : courseStrings(language).lastWord}`)],
      quiz: {queue: rest, asked: next ?? null, right: quiz.right + (ok ? 1 : 0), done: quiz.done + 1},
      stats: null, facts: '', route: `quiz:${v}`,
    };
  }
  const said = pack ? sayTurn(pack, 'de', language, unit, quiz, messages, text) : null;
  if (said) {
    return said;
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
