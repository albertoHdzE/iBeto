// The course registry: every course the app knows, from the manifest mobile/assets/packs.json (written and checked
// by `python -m ibeto.packs.bundled`). A course is identified by its pack's meta 'lang'. Adding a course is a
// manifest entry plus its pack (docs/content/ADD_A_COURSE.md); nothing here names a language.
import MANIFEST from '../assets/packs.json';
import {PACKS, type Download} from './models';
import type {CourseLocale} from './courseStrings';

/** A pack file the app can verify: its name, size and SHA-256. */
export type PackFile = {file: string; bytes: number; sha256: string};

/** grounded: the German tutor (pack grounding, checks, course answers); practice: the scoped practice prompt if
 * one is synced, else the notice; none: no generated chat (the notice says so; lessons and quiz still work). */
export type ChatSupport = 'grounded' | 'practice' | 'none';

export type Course = {
  id: string; // = the pack's meta 'lang'
  name: string; // the pack's display name
  file: string;
  download: Download | null; // fetched in the app (release asset)
  bundled: PackFile | null; // shipped inside the app (assets/packs/<file>), installed on launch
  names: Record<CourseLocale, string>; // the course language's name in each reply language
  script: 'latin' | 'japanese'; // how answers are typed (keyboard hint)
  chat: ChatSupport;
  preview: boolean;
};

type Entry = {
  lang: string;
  delivery: 'download' | 'bundled';
  script: Course['script'];
  chat: ChatSupport;
  preview: boolean;
  names: Record<CourseLocale, string>;
  file?: string;
  name?: string;
  bytes?: number;
  sha256?: string;
};

export const COURSES: Course[] = Object.entries(MANIFEST as unknown as Record<string, Entry>).map(([id, e]) => {
  const download = e.delivery === 'download' ? PACKS.find(p => p.lang === e.lang) ?? null : null;
  if (e.delivery === 'download' && !download) {
    throw new Error(`course ${id}: no downloadable pack for '${e.lang}' in models.ts PACKS`);
  }
  const bundled = e.delivery === 'bundled' ? {file: e.file!, bytes: e.bytes!, sha256: e.sha256!} : null;
  return {
    id,
    name: download?.name ?? e.name ?? id,
    file: download?.file ?? e.file!,
    download,
    bundled,
    names: e.names,
    script: e.script,
    chat: e.chat,
    preview: e.preview,
  };
});

/** The original course: German (its rules and settings are the defaults). */
export const DEFAULT_COURSE = 'de';
export const TARGETS: string[] = COURSES.map(c => c.id);

/** The registry entry for a course id; an unknown id is the default course. */
export function course(id: string | null | undefined): Course {
  return COURSES.find(c => c.id === id) ?? COURSES.find(c => c.id === DEFAULT_COURSE)!;
}
