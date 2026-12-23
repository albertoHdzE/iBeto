// On-device LLM: download the GGUF once, then run it fully offline via llama.cpp
// (llama.rn). Temperature 0.3, not the desktop's 0.7: on the judged battery
// Granite scored 47/63 at 0.7 vs 51/63 at 0.3 and 0.0 (docs/research/
// on-device-models.md, "Temperature"); 0.3 keeps some variety for chat.
// Thinking OFF — the benchmarks showed qwen3.5/gemma-4 otherwise spend the
// whole token budget reasoning and return an empty reply.
import * as FS from '@dr.pogodin/react-native-fs';
import {initLlama, type LlamaContext} from 'llama.rn';

import * as PROMPTS from './generated/systemPrompt';
import {LESSON_PROMPT, REPLY_LANGUAGE_PROMPT, SYSTEM_PROMPT, TOPIC_PROMPT} from './generated/systemPrompt';
import type {Download, ModelSpec} from './models';
import type {CourseTopic} from './courseAnswers';
import type {LetterDiff} from './practice';

/** content: what the model said or the learner wrote. aside: a line written by code under it (the chapter
 * pointer, the check's footer). code: the whole message is the app's (quiz, lesson notices). Neither an aside nor
 * a code message is ever sent to the model (modelHistory). */
export type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
  aside?: string;
  code?: boolean;
  courseTopic?: CourseTopic;
  /** a chapter (unit id) the message offers to start: the chat shows a button under it */
  start?: string;
  /** a practice answer's letters, the learner's and the course's (src/practice.ts letterDiff), shown above it */
  letters?: LetterDiff;
  /** quick replies under Beto's message (src/lessonPlan.ts steps): tapping one sends its label, or opens the words */
  replies?: ReplyId[];
};

export type ReplyId = 'next' | 'more' | 'skip' | 'words' | 'continue' | 'other';

/** A model reply's length cap (tokens): a chat message, not a lecture (user feedback 2026-12-17: "Teach me
 * something" got a monologue). The prompt asks for two or three short sentences; this is the backstop. */
export const REPLY_TOKENS = 200;

/** A reply cut at the token cap, back to its last full sentence (unchanged if it has none). */
export function wholeSentences(text: string): string {
  const t = text.trimEnd();
  const ends = [...t.matchAll(/[.!?…。！？](?=\s|$)/gu)];
  const last = ends[ends.length - 1];
  return last && last.index! >= t.length / 3 ? t.slice(0, last.index! + 1) : t;
}

/** What the model sees of the conversation: no app-written message, no aside. */
export const modelHistory = (h: ChatMessage[]) =>
  h.filter(m => !m.code).map(({role, content}) => ({role, content}));

// Lines only code may write (§28.3: the model copied the pointer and invented chapters): dropped from its reply,
// however it dresses them (§29, Review 7 F3: bold, bullets, quotes, other case, the Spanish or German pointer).
const CODE_ONLY = /^(from the course|del curso|aus dem kurs|\(?checked by i?beto)\b|\bteaches this\b/iu;
const bare = (l: string) => l.replace(/^[\s>*_#\-•–]+/u, '').replace(/[*_]/gu, '');
export const withoutCodeLines = (t: string) =>
  t.split('\n').filter(l => !CODE_ONLY.test(bare(l))).join('\n').trim();

const MODEL_DIR = `${FS.DocumentDirectoryPath}/models`;
export const modelPath = (m: ModelSpec) => `${MODEL_DIR}/${m.file}`;

/** True only if the file is present AND complete (size matches the catalog). */
export async function isDownloaded(m: ModelSpec): Promise<boolean> {
  const p = modelPath(m);
  if (!(await FS.exists(p))) {
    return false;
  }
  const st = await FS.stat(p);
  return Number(st.size) === m.bytes;
}

/** Download to a .part file, verify the size, then move into place. Used for the model (language packs are
 * installed by src/packStore.ts installPack, which also checks the SHA-256 and keeps the old pack until then). */
export async function download(
  m: Download,
  onProgress: (fraction: number) => void,
  dir: string = MODEL_DIR,
): Promise<void> {
  const part = await downloadPart(m, onProgress, dir);
  const dest = `${dir}/${m.file}`;
  if (await FS.exists(dest)) {
    await FS.unlink(dest);
  }
  await FS.moveFile(part, dest);
}

/** Download `m` to `<dir>/<file>.part` and check its size; returns that path. The file under the final name is
 * not touched. */
export async function downloadPart(
  m: Download,
  onProgress: (fraction: number) => void,
  dir: string,
): Promise<string> {
  await FS.mkdir(dir);
  const part = `${dir}/${m.file}.part`;
  if (await FS.exists(part)) {
    await FS.unlink(part);
  }
  const {promise} = FS.downloadFile({
    fromUrl: m.url,
    toFile: part,
    background: true,
    progressInterval: 500,
    progress: r => onProgress(r.contentLength ? r.bytesWritten / r.contentLength : 0),
  });
  const res = await promise;
  if (res.statusCode !== 200) {
    throw new Error(`download failed: HTTP ${res.statusCode}`);
  }
  const st = await FS.stat(part);
  if (Number(st.size) !== m.bytes) {
    await FS.unlink(part);
    throw new Error(`download incomplete: ${st.size} of ${m.bytes} bytes`);
  }
  return part;
}

export async function load(
  m: ModelSpec,
  onProgress?: (pct: number) => void,
): Promise<LlamaContext> {
  return initLlama(
    {
      model: modelPath(m),
      n_ctx: 4096,
      n_gpu_layers: 99, // Metal on iPhone; OpenCL on supported Android GPUs, else CPU
      use_mlock: true,
    },
    onProgress,
  );
}

export type ReplyStats = {tokensPerSecond: number; tokens: number};

/** Stream one tutor reply. onText receives the full visible reply so far
 * (llama.rn's parsed `content`, which excludes any reasoning). `facts` is the
 * language pack's grounding block for the latest message (src/pack.ts), appended
 * to the system prompt exactly as the desktop benchmark does. `setup` is the learner's
 * settings block (tutorSetup), placed between the two. */
export async function reply(
  ctx: LlamaContext,
  history: ChatMessage[],
  onText: (soFar: string) => void,
  facts = '',
  setup = '',
  base: string = SYSTEM_PROMPT,
): Promise<{text: string; raw: string; stats: ReplyStats}> {
  let raw = '';
  const system = [base, setup, facts].filter(Boolean).join('\n\n');
  const res = await ctx.completion(
    {
      messages: [{role: 'system', content: system}, ...modelHistory(history)],
      jinja: true,
      enable_thinking: false,
      reasoning_format: 'auto', // any stray reasoning goes to reasoning_content, not the reply
      n_predict: REPLY_TOKENS,
      temperature: 0.3,
    },
    data => {
      raw += data.token ?? '';
      onText(withoutCodeLines(data.content ?? raw));
    },
  );
  const text = withoutCodeLines(res.content ?? res.text);
  return {
    text: res.stopped_limit ? wholeSentences(text) : text,
    raw: res.content ?? res.text, // before the filter: the self-test logs it, so a copied line stays visible
    stats: {
      tokensPerSecond: res.timings?.predicted_per_second ?? 0,
      tokens: res.timings?.predicted_n ?? 0,
    },
  };
}

/** The learner's settings for the system prompt (owners: ibeto/prompts/reply_language.md, lesson.md):
 * the language every reply is written in, and the lesson they are in (lookup.py lesson_context), if any. */
export function tutorSetup(language: string, lesson: string | null, topic = false): string {
  const parts = [REPLY_LANGUAGE_PROMPT.split('{language}').join(language)];
  if (lesson) {
    parts.push(LESSON_PROMPT.split('{lesson}').join(lesson));
  }
  // §29 (owner ibeto/prompts/topic.md): a topic question's note is given; answer from it, briefly
  if (topic) {
    parts.push(TOPIC_PROMPT);
  }
  return parts.join('\n\n');
}

/** The practice-chat prompt (courses with chat 'practice' in the registry: French, English), or null. Its owner is
 * ibeto/prompts/practice.md, generated as PRACTICE_PROMPT by scripts/sync-prompt.js; until that is synced this is
 * null and the chat gets the app's notice instead (no German prompt is ever reused for another course). */
export function practicePrompt(): string | null {
  const p = (PROMPTS as unknown as Record<string, unknown>).PRACTICE_PROMPT;
  return typeof p === 'string' && p.trim() ? p : null;
}

/** The whole system prompt for practice: the prompt with {target} = the course language's English name and
 * {language} = the reply language, then the chapter's cues from the pack (practiceCues), if a lesson is open.
 * Nothing German is included. */
export function practiceSetup(prompt: string, target: string, language: string, cues: string | null): string {
  return [prompt.split('{target}').join(target).split('{language}').join(language), cues].filter(Boolean).join('\n\n');
}
