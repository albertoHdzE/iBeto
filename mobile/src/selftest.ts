// On-device self-test: a script of learner actions, run through the same turn() as the chat screen, with the
// transcript written to a file. Driven from the Mac (scripts/phone_selftest.sh): copy selftest.json into the app's
// Documents, relaunch, wait for selftest_out.json, copy it back. The input is deleted when the run starts, so a
// script runs once.
import * as FS from '@dr.pogodin/react-native-fs';
import type {LlamaContext} from 'llama.rn';

import {units, type Db, type Unit} from './pack';
import type {ChatMessage} from './llm';
import {DEFAULT_MODEL, DEFAULT_PACK} from './models';
import {PACK_DIR} from './packStore';
import {LESSON_PROMPT, REPLY_LANGUAGE_PROMPT, SYSTEM_PROMPT, TOPIC_PROMPT} from './generated/systemPrompt';
import {lessonLeft, lessonStarted, quizStart, quizStop, turn, type Quiz} from './tutor';

export const SELFTEST_IN = `${FS.DocumentDirectoryPath}/selftest.json`;
export const SELFTEST_OUT = `${FS.DocumentDirectoryPath}/selftest_out.json`;

/** One step: {say} a message, {lesson} start a chapter, {leave}, {quiz} start (in course order, so a script can
 * know the words), {stopQuiz}, {language} set the reply language, {reset} clear the conversation. */
type Step = {say?: string; lesson?: string; leave?: true; quiz?: true; stopQuiz?: true; language?: string; reset?: true};

export async function pendingSelftest(): Promise<{name: string; steps: Step[]} | null> {
  if (!(await FS.exists(SELFTEST_IN))) {
    return null;
  }
  const script = JSON.parse(await FS.readFile(SELFTEST_IN, 'utf8'));
  await FS.unlink(SELFTEST_IN);
  return script;
}

export async function runSelftest(
  ctx: LlamaContext,
  pack: Db | null,
  script: {name: string; steps: Step[]},
  onProgress: (done: number, total: number, messages: ChatMessage[]) => void,
): Promise<void> {
  let messages: ChatMessage[] = [];
  let unit: Unit | null = null;
  let quiz: Quiz | null = null;
  let language = 'English';
  const log: object[] = [];
  const t0 = Date.now();
  // what was tested (Review 7 F8): the pack's hash, the model file, the prompts as sent
  const about = {
    pack_sha256: await FS.hash(`${PACK_DIR}/${DEFAULT_PACK.file}`, 'sha256').catch(e => `unavailable: ${String(e)}`),
    model_file: DEFAULT_MODEL.file, model_bytes: DEFAULT_MODEL.bytes,
    prompts: {SYSTEM_PROMPT, REPLY_LANGUAGE_PROMPT, LESSON_PROMPT, TOPIC_PROMPT},
  };
  for (const [i, step] of script.steps.entries()) {
    const before = messages.length;
    const started = Date.now();
    let extra: object = {};
    if (step.reset) {
      messages = [];
      unit = null;
      quiz = null;
    } else if (step.language) {
      language = step.language;
    } else if (step.lesson) {
      unit = (pack && units(pack).find(u => u.id === step.lesson)) || null;
      quiz = null;
      if (unit) {
        messages = [...messages, lessonStarted(unit)];
      }
    } else if (step.leave) {
      if (unit) {
        messages = [...messages, lessonLeft(unit)];
      }
      unit = null;
      quiz = null;
    } else if (step.quiz && pack && unit) {
      const q = quizStart(pack, unit, 'course');
      quiz = q.quiz;
      messages = [...messages, q.message];
    } else if (step.stopQuiz && quiz) {
      messages = [...messages, quizStop(quiz)];
      quiz = null;
    } else if (step.say !== undefined) {
      const r = await turn(ctx, pack, language, unit, quiz, messages, step.say, () => {});
      messages = r.messages;
      quiz = r.quiz;
      extra = {route: r.route, facts: r.facts, tokens_per_s: r.stats?.tokensPerSecond ?? null,
        ...(r.raw !== undefined ? {raw: r.raw} : {})};
    }
    log.push({i, step, unit: unit?.id ?? null, language, ms: Date.now() - started, ...extra,
      new: messages.slice(before)});
    onProgress(i + 1, script.steps.length, messages);
    // written after every step: a crash still leaves the transcript so far
    await FS.writeFile(SELFTEST_OUT, JSON.stringify({name: script.name, done: i + 1, total: script.steps.length,
      seconds: (Date.now() - t0) / 1000, about, log}, null, 1), 'utf8');
  }
}
