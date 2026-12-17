// The learner's settings, kept in one small JSON file next to the downloaded model and pack.
import * as FS from '@dr.pogodin/react-native-fs';

import {normalizeProgress, type Progress} from './course';
import {DEFAULT_COURSE, TARGETS} from './courses';
import type {Target} from './pack';

/** Languages a reply can be written in: label shown to the learner -> name given to the model. */
export const REPLY_LANGUAGES: [string, string][] = [
  ['English', 'English'],
  ['Español', 'Spanish'],
  ['Français', 'French'],
  ['Italiano', 'Italian'],
  ['Português', 'Portuguese'],
];

/** target: the course language the learner picked (a registry id, src/courses.ts; German by default);
 * independent of `language`, the reply language. progress: the lesson-path steps finished, by chapter id (chapter
 * ids are unique across courses). chapters: the chapter each course's chat was on when the learner left it (by
 * course id), so coming back to that chat reopens it; `unit` is the open chat's chapter. */
export type Settings = {language: string; unit: string | null; target: Target; progress: Progress; chapters: Record<string, string>};
export const DEFAULT_SETTINGS: Settings = {language: 'English', unit: null, target: DEFAULT_COURSE, progress: {}, chapters: {}};

const FILE = `${FS.DocumentDirectoryPath}/settings.json`;
const PART = `${FILE}.part`;

/** A stored settings object made safe: missing keys take the defaults, an unknown target is German. */
export function normalizeSettings(raw: unknown): Settings {
  const s = (raw && typeof raw === 'object' ? raw : {}) as Partial<Settings>;
  return {
    language: REPLY_LANGUAGES.find(([, name]) => name === s.language)?.[1] ?? DEFAULT_SETTINGS.language,
    unit: typeof s.unit === 'string' ? s.unit : null,
    target: typeof s.target === 'string' && TARGETS.includes(s.target) ? s.target : DEFAULT_COURSE,
    progress: normalizeProgress(s.progress),
    chapters: Object.fromEntries(
      Object.entries(s.chapters && typeof s.chapters === 'object' ? s.chapters : {}).filter(
        ([k, v]) => TARGETS.includes(k) && typeof v === 'string',
      ),
    ),
  };
}

/** The course shown: the saved target if its pack is installed, else German (the original setup). The saved
 * choice is kept, so that course comes back once its pack is there again. */
export function activeTarget(saved: Target | null | undefined, installed: Partial<Record<Target, unknown>>): Target {
  return saved && saved !== DEFAULT_COURSE && installed[saved] ? saved : DEFAULT_COURSE;
}

/** The saved settings. A save is written to settings.json.part and then moved into place, so the file is never
 * half-written; if the app stopped between removing the old file and the move, the complete .part is used. */
export async function loadSettings(): Promise<Settings> {
  for (const f of [FILE, PART]) {
    try {
      return normalizeSettings(JSON.parse(await FS.readFile(f, 'utf8')));
    } catch {
      // missing or unreadable: try the next, then the defaults (first run)
    }
  }
  return DEFAULT_SETTINGS;
}

let pendingWrite = Promise.resolve();

export function saveSettings(s: Settings): Promise<void> {
  const contents = JSON.stringify(s);
  pendingWrite = pendingWrite
    .catch(() => {})
    .then(async () => {
      await FS.writeFile(PART, contents, 'utf8');
      if (await FS.exists(FILE)) {
        await FS.unlink(FILE);
      }
      await FS.moveFile(PART, FILE);
    });
  return pendingWrite;
}
