// On-device self-test: a script of learner actions, run through the same turn() as the chat screen, with the
// transcript written to a file. Driven from the Mac (scripts/phone_selftest.sh): copy selftest.json into the app's
// Documents, relaunch, wait for selftest_out.json, copy it back. The input is deleted when the run starts, so a
// script runs once.
import * as FS from '@dr.pogodin/react-native-fs';
import type {LlamaContext} from 'llama.rn';

import {noteSections, packTarget, unitNotes, units, type Db, type Target, type Unit} from './pack';
import {modelPath, type ChatMessage} from './llm';
import {DEFAULT_MODEL} from './models';
import {installedPackDir, TARGET_PACKS} from './packStore';
import {FRENCH_PRACTICE_PROMPT, LESSON_PROMPT, REPLY_LANGUAGE_PROMPT, SYSTEM_PROMPT, TOPIC_PROMPT} from './generated/systemPrompt';
import {lessonLeft, lessonStarted, quizStart, quizStop, turn, type Quiz} from './tutor';

export const SELFTEST_IN = `${FS.DocumentDirectoryPath}/selftest.json`;
export const SELFTEST_OUT = `${FS.DocumentDirectoryPath}/selftest_out.json`;

/** One step: {say} a message, {lesson} start a chapter, {leave}, {quiz} start (in course order, so a script can
 * know the words), {stopQuiz}, {language} set the reply language, {reset} clear the conversation. */
type Step = {say?: string; lesson?: string; readFirstNote?: true; leave?: true; quiz?: true; stopQuiz?: true; language?: string; reset?: true};
type Script = {name: string; runId?: string; target?: Target; courseOnly?: boolean; steps: Step[]};

export async function pendingSelftest(modelReady = true): Promise<Script | null> {
  if (!(await FS.exists(SELFTEST_IN))) {
    return null;
  }
  const script = JSON.parse(await FS.readFile(SELFTEST_IN, 'utf8'));
  if (!modelReady && !script.courseOnly) {
    return null;
  }
  await FS.unlink(SELFTEST_IN);
  return script;
}

export async function runSelftest(
  ctx: LlamaContext | null,
  pack: Db | null,
  script: Script,
  onProgress: (done: number, total: number, messages: ChatMessage[]) => void,
): Promise<void> {
  let messages: ChatMessage[] = [];
  let unit: Unit | null = null;
  let quiz: Quiz | null = null;
  let language = 'English';
  const log: object[] = [];
  const t0 = Date.now();
  const target = packTarget(pack);
  const file = TARGET_PACKS[target].file;
  const dir = await installedPackDir(file);
  // what was tested (Review 7 F8): the pack's hash, the model file, the prompts as sent
  const about = {
    target,
    pack_sha256: dir ? await FS.hash(`${dir}/${file}`, 'sha256').catch(e => `unavailable: ${String(e)}`) : null,
    model_file: DEFAULT_MODEL.file, model_bytes: DEFAULT_MODEL.bytes,
    // measured on the device (review 2026-12-14 F8): the two fields above are the catalog's
    model_bytes_on_device: await FS.stat(modelPath(DEFAULT_MODEL)).then(st => Number(st.size)).catch(() => null),
    prompts: target === 'fr' ? {FRENCH_PRACTICE_PROMPT} : {SYSTEM_PROMPT, REPLY_LANGUAGE_PROMPT, LESSON_PROMPT, TOPIC_PROMPT},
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
        messages = [...messages, lessonStarted(unit, language, target)];
      }
    } else if (step.readFirstNote && pack && unit) {
      const firstNote = unitNotes(pack, unit.id)[0];
      const sections = firstNote ? noteSections(pack, firstNote.id) : [];
      extra = {noteId: firstNote?.id, sections: sections.length, firstHeading: sections[0]?.heading};
    } else if (step.leave) {
      if (unit) {
        messages = [...messages, lessonLeft(unit, language)];
      }
      unit = null;
      quiz = null;
    } else if (step.quiz && pack && unit) {
      const q = quizStart(pack, unit, 'course', language);
      quiz = q.quiz;
      messages = [...messages, q.message];
    } else if (step.stopQuiz && quiz) {
      messages = [...messages, quizStop(quiz, language)];
      quiz = null;
    } else if (step.say !== undefined) {
      const r = await turn(script.courseOnly ? null : ctx, pack, language, unit, quiz, messages, step.say, () => {});
      messages = r.messages;
      quiz = r.quiz;
      extra = {route: r.route, facts: r.facts, tokens_per_s: r.stats?.tokensPerSecond ?? null,
        ...(r.raw !== undefined ? {raw: r.raw} : {})};
    }
    log.push({i, step, unit: unit?.id ?? null, language, ms: Date.now() - started, ...extra,
      new: messages.slice(before)});
    onProgress(i + 1, script.steps.length, messages);
    // written after every step: a crash still leaves the transcript so far
    await FS.writeFile(SELFTEST_OUT, JSON.stringify({name: script.name, runId: script.runId, done: i + 1, total: script.steps.length,
      seconds: (Date.now() - t0) / 1000, about, log}, null, 1), 'utf8');
  }
}
