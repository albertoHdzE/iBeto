// The learner's settings, kept in one small JSON file next to the downloaded model and pack.
import * as FS from '@dr.pogodin/react-native-fs';

/** Languages a reply can be written in: label shown to the learner -> name given to the model. */
export const REPLY_LANGUAGES: [string, string][] = [
  ['English', 'English'],
  ['Español', 'Spanish'],
  ['Français', 'French'],
  ['Italiano', 'Italian'],
  ['Português', 'Portuguese'],
];

export type Settings = {language: string; unit: string | null};
export const DEFAULT_SETTINGS: Settings = {language: 'English', unit: null};

const FILE = `${FS.DocumentDirectoryPath}/settings.json`;

export async function loadSettings(): Promise<Settings> {
  try {
    return {...DEFAULT_SETTINGS, ...JSON.parse(await FS.readFile(FILE, 'utf8'))};
  } catch {
    return DEFAULT_SETTINGS; // first run, or an unreadable file: start from the defaults
  }
}

export async function saveSettings(s: Settings): Promise<void> {
  await FS.writeFile(FILE, JSON.stringify(s), 'utf8');
}
