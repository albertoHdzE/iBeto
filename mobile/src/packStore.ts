// Where the language pack lives on the phone and how it is opened (op-sqlite).
// The lookup/grounding logic itself is in ./pack (port of ibeto/packs/lookup.py).
import * as FS from '@dr.pogodin/react-native-fs';
import {open} from '@op-engineering/op-sqlite';

import type {Db} from './pack';

export const PACK_DIR = `${FS.DocumentDirectoryPath}/packs`;
import {DEFAULT_PACK} from './models';

export const PACK_FILE = DEFAULT_PACK.file;
// Android dev sideload: `adb push` can reach the app-specific external dir
// (/sdcard/Android/data/<app>/files), not the private Documents dir of a release build.
const DIRS = [PACK_DIR, ...(FS.ExternalDirectoryPath ? [`${FS.ExternalDirectoryPath}/packs`] : [])];

/** Open the installed pack read-only, or null if none is installed yet.
 * Dev install: see mobile/README.md ("Language pack"). */
export async function openInstalledPack(): Promise<Db | null> {
  let dir: string | null = null;
  for (const d of DIRS) {
    if (await FS.exists(`${d}/${PACK_FILE}`)) {
      dir = d;
      break;
    }
  }
  if (!dir) {
    return null;
  }
  const db = open({name: PACK_FILE, location: dir, readOnly: true});
  return {
    all: (sql, params = []) => db.executeSync(sql, params).rows as Record<string, any>[],
  };
}
