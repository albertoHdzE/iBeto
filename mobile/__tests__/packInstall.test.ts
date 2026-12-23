// Installing packs on the phone: the bundled French pilot is installed on launch without any developer step; a
// German pack is only ever replaced by a complete, checksum-verified file; an update interrupted at any point
// leaves a working pack (old or new) and never a partial one; settings are never touched.
import {createHash} from 'crypto';

// An in-memory file system with the calls packStore and llm.downloadPart make.
const mockFiles = new Map<string, Buffer>();
const mockMtime = new Map<string, number>();
const mockBundle = new Map<string, Buffer>(); // iOS main bundle / Android assets
const mockNet = {body: Buffer.alloc(0), status: 200, failAfter: null as number | null};
let mockClock = 1;
const mockHashed: string[] = [];
const mockWrite = (p: string, b: Buffer) => {
  mockFiles.set(p, b);
  mockMtime.set(p, mockClock++);
};
jest.mock('llama.rn', () => ({}));
jest.mock('@op-engineering/op-sqlite', () => ({open: () => ({executeSync: () => ({rows: []}), close: () => {}})}));
jest.mock('@dr.pogodin/react-native-fs', () => {
  const need = (p: string) => {
    if (!mockFiles.has(p)) {
      throw new Error(`ENOENT ${p}`);
    }
    return mockFiles.get(p)!;
  };
  return {
    DocumentDirectoryPath: '/doc',
    MainBundlePath: '/bundle',
    exists: async (p: string) => mockFiles.has(p),
    stat: async (p: string) => ({size: need(p).length, mtime: new Date(mockMtime.get(p)!)}),
    hash: async (p: string) => mockHashed.push(p) && require('crypto').createHash('sha256').update(need(p)).digest('hex'),
    mkdir: async () => {},
    unlink: async (p: string) => {
      need(p);
      mockFiles.delete(p);
    },
    moveFile: async (a: string, b: string) => {
      if (mockFiles.has(b)) {
        throw new Error(`EEXIST ${b}`); // as NSFileManager moveItemAtPath on iOS
      }
      mockFiles.set(b, need(a));
      mockMtime.set(b, mockMtime.get(a)!);
      mockFiles.delete(a);
    },
    copyFile: async (a: string, b: string) => {
      const src = mockBundle.get(a);
      if (!src) {
        throw new Error(`ENOENT ${a}`);
      }
      mockWrite(b, src);
    },
    copyFileAssets: async () => {
      throw new Error('not android');
    },
    readFile: async (p: string) => need(p).toString('utf8'),
    writeFile: async (p: string, s: string) => mockWrite(p, Buffer.from(s, 'utf8')),
    downloadFile: ({toFile, progress}: {toFile: string; progress: (r: object) => void}) => ({
      promise: (async () => {
        const n = mockNet.failAfter ?? mockNet.body.length;
        mockWrite(toFile, mockNet.body.subarray(0, n));
        progress({bytesWritten: n, contentLength: mockNet.body.length});
        if (mockNet.failAfter !== null) {
          throw new Error('connection lost');
        }
        return {statusCode: mockNet.status};
      })(),
    }),
  };
});

import {
  expectedPack,
  germanPackOutdated,
  installBundledPacks,
  installPack,
  installedPackSha,
  preparePacks,
  recoverPacks,
  TARGET_PACKS,
} from '../src/packStore';
import {DEFAULT_PACK, type Download} from '../src/models';
import BUNDLED from '../assets/packs.json';

const {readFileSync} = require('fs');
const path = require('path');

const sha = (b: Buffer) => createHash('sha256').update(b).digest('hex');
const SHIPPED_FR: Buffer = readFileSync(path.resolve(__dirname, '../assets/packs', BUNDLED.fr.file));
const SHIPPED_JA: Buffer = readFileSync(path.resolve(__dirname, '../assets/packs', BUNDLED.ja.file));
const SHIPPED_EN: Buffer = readFileSync(path.resolve(__dirname, '../assets/packs', BUNDLED.en.file));
const SHIPPED_ES: Buffer = readFileSync(path.resolve(__dirname, '../assets/packs', BUNDLED.es.file));
const JA = '/doc/packs/ja.pack.sqlite';
const EN = '/doc/packs/en.pack.sqlite';
const ES = '/doc/packs/es.pack.sqlite';
const DE = '/doc/packs/de.pack.sqlite';
const FR = '/doc/packs/fr.pack.sqlite';
const SETTINGS = '/doc/settings.json';
const V1 = Buffer.from('german pack v1 ......');
const V2 = Buffer.from('german pack v2 ++++++'); // same size as v1, as the real v1 and v2 are
const spec: Download = {...DEFAULT_PACK, bytes: V2.length, sha256: sha(V2)};

afterEach(() => jest.restoreAllMocks());

beforeEach(() => {
  mockFiles.clear();
  mockMtime.clear();
  mockBundle.clear();
  mockBundle.set(`/bundle/packs/${BUNDLED.fr.file}`, SHIPPED_FR);
  mockBundle.set(`/bundle/packs/${BUNDLED.ja.file}`, SHIPPED_JA);
  mockBundle.set(`/bundle/packs/${BUNDLED.en.file}`, SHIPPED_EN);
  mockBundle.set(`/bundle/packs/${BUNDLED.es.file}`, SHIPPED_ES);
  Object.assign(mockNet, {body: V2, status: 200, failAfter: null});
});

test('the shipped French, Japanese, English and Spanish packs are the recipe, and the app expects exactly them', () => {
  expect([SHIPPED_FR.length, sha(SHIPPED_FR)]).toEqual([BUNDLED.fr.bytes, BUNDLED.fr.sha256]);
  expect([SHIPPED_JA.length, sha(SHIPPED_JA)]).toEqual([BUNDLED.ja.bytes, BUNDLED.ja.sha256]);
  expect([SHIPPED_EN.length, sha(SHIPPED_EN)]).toEqual([BUNDLED.en.bytes, BUNDLED.en.sha256]);
  expect([SHIPPED_ES.length, sha(SHIPPED_ES)]).toEqual([BUNDLED.es.bytes, BUNDLED.es.sha256]);
  for (const t of ['fr', 'ja', 'en', 'es'] as const) {
    const pinned = {file: BUNDLED[t].file, bytes: BUNDLED[t].bytes, sha256: BUNDLED[t].sha256};
    expect(TARGET_PACKS[t].bundled).toEqual(pinned);
    expect(expectedPack(t)).toEqual(pinned);
  }
  expect(expectedPack('de')).toBe(DEFAULT_PACK);
  expect(TARGET_PACKS.de.bundled).toBeNull();
});

test('first launch installs the bundled packs; a later launch leaves them alone', async () => {
  expect(await preparePacks()).toEqual([]);
  expect(sha(mockFiles.get(FR)!)).toBe(BUNDLED.fr.sha256);
  expect(sha(mockFiles.get(JA)!)).toBe(BUNDLED.ja.sha256);
  expect(sha(mockFiles.get(EN)!)).toBe(BUNDLED.en.sha256);
  expect(sha(mockFiles.get(ES)!)).toBe(BUNDLED.es.sha256);
  expect([...mockFiles.keys()].sort()).toEqual([EN, ES, FR, JA]); // no .part or .old left, German not invented
  const t = mockMtime.get(FR);
  await installBundledPacks();
  expect(mockMtime.get(FR)).toBe(t);
});

test('a different French file (older sideload, damaged copy) is replaced by the bundled one', async () => {
  mockWrite(FR, Buffer.from('an older pilot pack'));
  await installBundledPacks();
  expect(sha(mockFiles.get(FR)!)).toBe(BUNDLED.fr.sha256);
  expect(mockFiles.has(`${FR}.old`)).toBe(false);
});

test('a damaged bundle is refused and the installed French pack is kept; the other course still installs', async () => {
  mockBundle.set(`/bundle/packs/${BUNDLED.fr.file}`, Buffer.from('truncated'));
  mockWrite(FR, Buffer.from('previous'));
  await expect(installBundledPacks()).rejects.toThrow('checksum');
  expect(mockFiles.get(FR)!.toString()).toBe('previous');
  expect(mockFiles.has(`${FR}.part`)).toBe(false);
  expect(sha(mockFiles.get(JA)!)).toBe(BUNDLED.ja.sha256);
});

test('German v1 is detected as outdated (same size, other checksum); v2 is current', async () => {
  mockHashed.length = 0;
  expect(await germanPackOutdated()).toBe(false); // nothing installed: the download link shows instead
  mockWrite(DE, V1);
  expect(await germanPackOutdated()).toBe(true);
  expect(await installedPackSha('de')).toBe(sha(V1));
  expect(mockHashed).toEqual([DE]); // cached by path, size and time
  jest.replaceProperty(DEFAULT_PACK, 'sha256', sha(V1));
  expect(await germanPackOutdated()).toBe(false);
  mockWrite(DE, V2); // a new file (new time): hashed again
  expect(await installedPackSha('de')).toBe(sha(V2));
  expect(mockHashed).toEqual([DE, DE]);
});

test('the update from v1 keeps settings, closes the old pack first and leaves only v2', async () => {
  mockWrite(DE, V1);
  mockWrite(SETTINGS, Buffer.from('{"language":"Spanish","unit":"dib-03","target":"de"}'));
  const settings = mockFiles.get(SETTINGS);
  const seen: string[] = [];
  await installPack(spec, () => {}, () => {
    seen.push(mockFiles.get(DE)!.toString()); // still v1 while the old pack is closed
  });
  expect(seen).toEqual([V1.toString()]);
  expect(mockFiles.get(DE)).toEqual(V2);
  expect(mockFiles.get(SETTINGS)).toBe(settings);
  expect([...mockFiles.keys()].filter(k => k.startsWith(DE)).sort()).toEqual([DE]);
  expect(await installedPackSha('de')).toBe(sha(V2)); // remembered: no second hash of 150 MB
});

test('a wrong checksum or an interrupted download changes nothing', async () => {
  mockWrite(DE, V1);
  const before = vi(DE);
  mockNet.body = Buffer.from('german pack v3 ######'); // right size, wrong file
  const closed = jest.fn();
  await expect(installPack(spec, () => {}, closed)).rejects.toThrow('checksum');
  mockNet.body = V2;
  mockNet.failAfter = 7;
  await expect(installPack(spec, () => {}, closed)).rejects.toThrow('connection lost');
  expect(closed).not.toHaveBeenCalled();
  expect(vi(DE)).toEqual(before);
  // a partial .part from the lost connection is cleared on the next launch
  await recoverPacks();
  expect([...mockFiles.keys()].filter(k => k.startsWith(DE))).toEqual([DE]);
});

const vi = (p: string) => [mockFiles.get(p)?.toString(), mockMtime.get(p)];

describe('killed in the middle of replacing the German pack, the next launch', () => {
  // the states replaceWithPart passes through: (1) .part verified, dest v1; (2) dest moved to .old, .part
  // verified; (3) .part moved to dest, .old still there
  test('(1) keeps v1 and drops the .part (the update can be started again)', async () => {
    mockWrite(DE, V1);
    mockWrite(`${DE}.part`, V2);
    await recoverPacks();
    expect(mockFiles.get(DE)).toEqual(V1);
    expect(mockFiles.has(`${DE}.part`)).toBe(false);
  });
  test('(2) with a verified .part installs it', async () => {
    mockWrite(`${DE}.old`, V1);
    mockWrite(`${DE}.part`, V2);
    jest.replaceProperty(DEFAULT_PACK, 'sha256', sha(V2));
    jest.replaceProperty(DEFAULT_PACK, 'bytes', V2.length);
    await recoverPacks();
    expect(mockFiles.get(DE)).toEqual(V2);
    expect([...mockFiles.keys()].filter(k => k.startsWith(DE))).toEqual([DE]);
  });
  test('(2) with an unverifiable .part restores v1', async () => {
    mockWrite(`${DE}.old`, V1);
    mockWrite(`${DE}.part`, V2.subarray(0, 5));
    await recoverPacks();
    expect(mockFiles.get(DE)).toEqual(V1);
    expect([...mockFiles.keys()].filter(k => k.startsWith(DE))).toEqual([DE]);
  });
  test('(3) keeps v2 and deletes the old file', async () => {
    mockWrite(DE, V2);
    mockWrite(`${DE}.old`, V1);
    await recoverPacks();
    expect(mockFiles.get(DE)).toEqual(V2);
    expect(mockFiles.has(`${DE}.old`)).toBe(false);
  });
});
