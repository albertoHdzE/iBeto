// The learner's settings, kept in one small JSON file next to the downloaded model and pack.
import * as FS from '@dr.pogodin/react-native-fs';

import type {Target} from './pack';

/** Languages a reply can be written in: label shown to the learner -> name given to the model. */
export const REPLY_LANGUAGES: [string, string][] = [
  ['English', 'English'],
  ['Español', 'Spanish'],
  ['Français', 'French'],
  ['Italiano', 'Italian'],
  ['Português', 'Portuguese'],
];

/** target: the course language the learner picked ('de' unless the French pilot pack is installed and chosen);
 * independent of `language`, the reply language. */
export type Settings = {language: string; unit: string | null; target: Target};
export const DEFAULT_SETTINGS: Settings = {language: 'English', unit: null, target: 'de'};

const FILE = `${FS.DocumentDirectoryPath}/settings.json`;

/** A stored settings object made safe: missing keys take the defaults, an unknown target is German. */
export function normalizeSettings(raw: unknown): Settings {
  const s = (raw && typeof raw === 'object' ? raw : {}) as Partial<Settings>;
  return {
    language: REPLY_LANGUAGES.find(([, name]) => name === s.language)?.[1] ?? DEFAULT_SETTINGS.language,
    unit: typeof s.unit === 'string' ? s.unit : null,
    target: s.target === 'fr' ? 'fr' : 'de',
  };
}

/** The course shown: the saved target if its pack is installed, else German (the original setup). The saved
 * choice is kept, so French comes back once its pack is there again. */
export function activeTarget(saved: Target | null | undefined, installed: Partial<Record<Target, unknown>>): Target {
  return saved === 'fr' && installed.fr ? 'fr' : 'de';
}

export async function loadSettings(): Promise<Settings> {
  try {
    return normalizeSettings(JSON.parse(await FS.readFile(FILE, 'utf8')));
  } catch {
    return DEFAULT_SETTINGS; // first run, or an unreadable file: start from the defaults
  }
}

let pendingWrite = Promise.resolve();

export function saveSettings(s: Settings): Promise<void> {
  const contents = JSON.stringify(s);
  pendingWrite = pendingWrite.catch(() => {}).then(() => FS.writeFile(FILE, contents, 'utf8'));
  return pendingWrite;
}
