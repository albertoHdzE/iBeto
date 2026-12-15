// Where the language packs live on the phone, how they are installed and how they are opened (op-sqlite).
// The lookup/grounding logic itself is in ./pack (port of ibeto/packs/lookup.py).
import * as FS from '@dr.pogodin/react-native-fs';
import {open} from '@op-engineering/op-sqlite';
import {Platform} from 'react-native';

import {COURSES, TARGETS, type PackFile} from './courses';
import {downloadPart} from './llm';
import {packMatches, type Db, type Target} from './pack';
import {DEFAULT_PACK, type Download} from './models';

export const PACK_DIR = `${FS.DocumentDirectoryPath}/packs`;

export const PACK_FILE = DEFAULT_PACK.file;
// Android dev sideload: `adb push` can reach the app-specific external dir
// (/sdcard/Android/data/<app>/files), not the private Documents dir of a release build.
export const PACK_DIRS = [PACK_DIR, ...(FS.ExternalDirectoryPath ? [`${FS.ExternalDirectoryPath}/packs`] : [])];

export {TARGETS, type PackFile};

/** One course's pack, from the registry (src/courses.ts, mobile/assets/packs.json): downloaded from a release
 * asset (`download`, German) or shipped inside the app (`bundled`, rebuilt by `python -m ibeto.packs.bundled`) and
 * installed on launch. */
export type TargetPack = {target: Target; file: string; name: string; download: Download | null; bundled: PackFile | null};
export const TARGET_PACKS: Record<Target, TargetPack> = Object.fromEntries(
  COURSES.map(c => [c.id, {target: c.id, file: c.file, name: c.name, download: c.download, bundled: c.bundled}]),
);

/** The pack the app verifies for `target`: its download or its bundled file. */
export const expectedPack = (target: Target): PackFile => TARGET_PACKS[target].download ?? TARGET_PACKS[target].bundled!;

/** The first supported dir holding `file`, or null. */
export async function installedPackDir(file: string): Promise<string | null> {
  for (const d of PACK_DIRS) {
    if (await FS.exists(`${d}/${file}`)) {
      return d;
    }
  }
  return null;
}

const closers = new WeakMap<Db, () => void>();

/** Close a pack opened by openInstalledPack (before its file is replaced); a second call does nothing. */
export function closePack(db: Db | null | undefined): void {
  const close = db && closers.get(db);
  if (db && close) {
    closers.delete(db);
    try {
      close();
    } catch {
      // already closed: nothing to free
    }
  }
}

/** Open the installed pack for `target` read-only, or null if none is installed (or the file is not a pack for
 * that target, e.g. a German pack under the French name). Dev install: see mobile/README.md ("Language pack"). */
export async function openInstalledPack(target: Target = 'de'): Promise<Db | null> {
  const {file} = TARGET_PACKS[target];
  const dir = await installedPackDir(file);
  if (!dir) {
    return null;
  }
  const raw = open({name: file, location: dir, readOnly: true});
  const db: Db = {
    all: (sql, params = []) => raw.executeSync(sql, params).rows as Record<string, any>[],
  };
  closers.set(db, () => raw.close());
  if (!packMatches(db, target)) {
    closePack(db);
    return null;
  }
  return db;
}

/** Every installed pack, by target; one that fails to open is left out (the others still work). */
export async function openInstalledPacks(): Promise<Partial<Record<Target, Db>>> {
  const out: Partial<Record<Target, Db>> = {};
  for (const t of TARGETS) {
    const db = await openInstalledPack(t).catch(() => null);
    if (db) {
      out[t] = db;
    }
  }
  return out;
}

// --- installing and replacing a pack -------------------------------------------------------------------------
// A pack under its final name is always complete. A new file is written to <file>.part and checked (size and
// SHA-256); only then the old one is moved to <file>.old, the new one into place, and the old one deleted.
// recoverPacks, on launch, finishes or undoes a replacement the app was killed in the middle of.

async function unlinkIfThere(p: string): Promise<void> {
  if (await FS.exists(p)) {
    await FS.unlink(p);
  }
}

/** Is the file at `path` exactly `spec` (size, then SHA-256)? */
export async function isPack(path: string, spec: PackFile): Promise<boolean> {
  if (!(await FS.exists(path))) {
    return false;
  }
  if (Number((await FS.stat(path)).size) !== spec.bytes) {
    return false;
  }
  return (await FS.hash(path, 'sha256')) === spec.sha256;
}

/** Move the verified `part` to `dest`, keeping the old pack as dest.old until the new one is in place. */
async function replaceWithPart(part: string, dest: string): Promise<void> {
  const old = `${dest}.old`;
  await unlinkIfThere(old);
  if (await FS.exists(dest)) {
    await FS.moveFile(dest, old);
  }
  await FS.moveFile(part, dest);
  await unlinkIfThere(old);
}

/** On launch, before any pack is opened: a replacement interrupted after the check of the new file is finished;
 * one interrupted earlier is undone (the old pack is restored); leftovers are deleted. */
export async function recoverPacks(): Promise<void> {
  for (const t of TARGETS) {
    const spec = expectedPack(t);
    const dest = `${PACK_DIR}/${spec.file}`;
    const part = `${dest}.part`;
    const old = `${dest}.old`;
    if (!(await FS.exists(dest))) {
      if (await isPack(part, spec)) {
        await FS.moveFile(part, dest);
      } else if (await FS.exists(old)) {
        await FS.moveFile(old, dest);
      }
    }
    await unlinkIfThere(part);
    await unlinkIfThere(old);
  }
}

/** Install every pack shipped in the app, unless the installed one is already that file. No developer step: the
 * packs are app resources (iOS bundle folder `packs/`, Android asset `packs/<file>`, both from mobile/assets/packs).
 * One that fails is reported; the others are still installed. */
export async function installBundledPacks(): Promise<void> {
  const failed: string[] = [];
  for (const t of TARGETS) {
    const spec = TARGET_PACKS[t].bundled;
    if (!spec) {
      continue;
    }
    try {
      await installBundled(spec, TARGET_PACKS[t].name);
    } catch (e) {
      failed.push(String(e instanceof Error ? e.message : e));
    }
  }
  if (failed.length) {
    throw new Error(failed.join('; '));
  }
}

async function installBundled(spec: PackFile, name: string): Promise<void> {
  const dest = `${PACK_DIR}/${spec.file}`;
  if (await isPack(dest, spec)) {
    return;
  }
  await FS.mkdir(PACK_DIR);
  const part = `${dest}.part`;
  await unlinkIfThere(part);
  if (Platform.OS === 'android') {
    await FS.copyFileAssets(`packs/${spec.file}`, part);
  } else {
    await FS.copyFile(`${FS.MainBundlePath}/packs/${spec.file}`, part);
  }
  if (!(await isPack(part, spec))) {
    await unlinkIfThere(part);
    throw new Error(`the ${name} shipped with the app does not match its checksum`);
  }
  await replaceWithPart(part, dest);
}

/** Recover, then install the bundled packs; each failure is reported, none stops the app. */
export async function preparePacks(): Promise<string[]> {
  const problems: string[] = [];
  await recoverPacks().catch(e => problems.push(String(e)));
  await installBundledPacks().catch(e => problems.push(String(e)));
  return problems;
}

/** Download the German pack, check size and SHA-256, then call `beforeReplace` (close the open pack) and put it
 * in place. A failed or interrupted download leaves the installed pack and the settings as they were. */
export async function installPack(
  spec: Download,
  onProgress: (fraction: number) => void,
  beforeReplace: () => void | Promise<void>,
): Promise<void> {
  const part = await downloadPart(spec, onProgress, PACK_DIR);
  if (!(await isPack(part, spec))) {
    await unlinkIfThere(part);
    throw new Error('the downloaded pack does not match its checksum; nothing was changed');
  }
  await beforeReplace();
  const dest = `${PACK_DIR}/${spec.file}`;
  await replaceWithPart(part, dest);
  await rememberSha(dest, spec.sha256).catch(() => {}); // just verified: no need to hash it again on launch
}

const IDENTITY = `${PACK_DIR}/identity.json`;
const identityKey = async (path: string) => {
  const st = await FS.stat(path);
  return `${path} ${Number(st.size)} ${new Date(st.mtime).getTime()}`;
};
async function readIdentity(): Promise<Record<string, string>> {
  try {
    return JSON.parse(await FS.readFile(IDENTITY, 'utf8'));
  } catch {
    return {}; // first time, or unreadable: hash again
  }
}
async function rememberSha(path: string, sha: string): Promise<void> {
  const others = Object.entries(await readIdentity()).filter(([k]) => !k.startsWith(`${path} `));
  await FS.mkdir(PACK_DIR);
  await FS.writeFile(IDENTITY, JSON.stringify(Object.fromEntries([[await identityKey(path), sha], ...others])), 'utf8');
}

/** SHA-256 of the installed pack for `target` (or null if none). Hashing 150 MB takes a moment, so the result is
 * kept in packs/identity.json, keyed by the file's path, size and modification time. */
export async function installedPackSha(target: Target): Promise<string | null> {
  const {file} = TARGET_PACKS[target];
  const dir = await installedPackDir(file);
  if (!dir) {
    return null;
  }
  const path = `${dir}/${file}`;
  const known = (await readIdentity())[await identityKey(path)];
  if (typeof known === 'string') {
    return known;
  }
  const sha = await FS.hash(path, 'sha256');
  await rememberSha(path, sha).catch(() => {});
  return sha;
}

/** Is the installed German pack older than the verified one the app offers (e.g. pack-de-v1)? */
export async function germanPackOutdated(): Promise<boolean> {
  const sha = await installedPackSha('de');
  return sha !== null && sha !== DEFAULT_PACK.sha256;
}
