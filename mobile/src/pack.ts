// Language-pack lookup + grounding on the phone. A line-by-line port of
// ibeto/packs/lookup.py (the owner); parameters (stop words, thresholds, obsolete
// tags) are read from the pack's meta 'grounding', never duplicated here.
// Parity is enforced by __tests__/pack.test.ts against the golden file that
// tests/test_packs.py generates from the Python implementation.

export type Row = Record<string, any>;
/** Minimal synchronous SQL interface: op-sqlite on the phone, node:sqlite in jest. */
export interface Db {
  all(sql: string, params?: (string | number)[]): Row[];
}

type Config = {
  stop: string[];
  old_tags: string[];
  note_min_score: number;
  note_max_chars: number;
  note_k: number;
  max_words: number;
  max_senses: number;
};

export type Fact = {
  word: string;
  pos: string;
  gender: string | null;
  ipa: string | null;
  head: string | null;
  grammar: string | null;
  rank: number;
  senses: [string, string][];
  viaForm: string | null;
};

const QUOTED = /["“„«*]([^"“”„«»*]{1,40})["”“»*]/gu;
const WORD = /\p{L}+(?:[-']\p{L}+)*/gu;

const words = (text: string) => text.match(WORD) ?? [];
const isAscii = (w: string) => Array.from(w).every(c => c.charCodeAt(0) < 128);
const isUpper = (ch: string) => ch !== ch.toLowerCase() && ch === ch.toUpperCase();
const uniq = <T,>(xs: T[]) => Array.from(new Set(xs));
const first = (w: string) => Array.from(w)[0] ?? '';

const metaCache = new WeakMap<Db, Record<string, string>>();
function meta(db: Db): Record<string, string> {
  const cached = metaCache.get(db);
  if (cached) {
    return cached;
  }
  const m: Record<string, string> = Object.fromEntries(
    db.all('SELECT key, value FROM meta').map(r => [r.key, r.value]),
  );
  metaCache.set(db, m);
  return m;
}
const config = (db: Db): Config => JSON.parse(meta(db).grounding);

function facts(db: Db, rows: Row[], via: Record<number, string> = {}): Fact[] {
  return rows.map(r => ({
    word: r.word,
    pos: r.pos,
    gender: r.gender ?? null,
    ipa: r.ipa ?? null,
    head: r.head ?? null,
    grammar: r.grammar ?? null,
    rank: r.rank,
    senses: db
      .all('SELECT gloss, tags FROM sense WHERE entry_id=? ORDER BY ord', [r.id])
      .map(s => [s.gloss, s.tags] as [string, string]),
    viaForm: via[r.id] ?? null,
  }));
}

export function lookup(db: Db, word: string, limit = 4): Fact[] {
  const w = word.trim();
  let rows = db.all('SELECT * FROM entry WHERE word=? ORDER BY rank, id LIMIT ?', [w, limit]);
  if (!rows.length) {
    rows = db.all(
      'SELECT * FROM entry WHERE word=? COLLATE NOCASE ORDER BY rank, id LIMIT ?',
      [w, limit],
    );
  }
  if (rows.length) {
    return facts(db, rows);
  }
  const hits = db.all(
    'SELECT e.*, f.tags AS ftags FROM form f JOIN entry e ON e.id=f.entry_id ' +
      'WHERE f.form=? ORDER BY e.rank, e.id LIMIT ?',
    [w, limit],
  );
  const via: Record<number, string> = {};
  for (const r of hits) {
    via[r.id] = `${w} = ${r.ftags} of ${r.word}`;
  }
  return facts(db, hits, via);
}

export function current(fs: Fact[], oldTags: Set<string>): Fact[] {
  const out: Fact[] = [];
  for (const f of fs) {
    const senses = f.senses.filter(([, t]) => !t.split(/\s+/).some(x => oldTags.has(x)));
    if (senses.length) {
      out.push({...f, senses});
    }
  }
  return out.length ? out : fs;
}

export function render(fs: Fact[], arts: Record<string, string>, maxSenses = 99): string {
  const lines: string[] = [];
  for (const f of fs) {
    let g = '';
    if (f.gender) {
      const art = f.gender.split('/').filter(x => x in arts).map(x => arts[x]).join('/');
      g = `, ${f.gender}` + (art ? ` (${art})` : '');
    }
    lines.push(
      `${f.word} — ${f.pos}${g}` +
        (f.ipa ? `, IPA ${f.ipa}` : '') +
        (f.viaForm ? ` [${f.viaForm}]` : '') +
        (f.rank === 2 ? ' [only obsolete/rare senses]' : ''),
    );
    if (f.grammar) {
      lines.push(`  key facts: ${f.grammar}`);
    } else if (f.head) {
      lines.push(`  head: ${f.head}`);
    }
    for (const [gloss, tags] of f.senses.slice(0, maxSenses)) {
      lines.push(`  - ${gloss}` + (tags ? `  (${tags})` : ''));
    }
  }
  return lines.join('\n');
}

function inPack(db: Db, w: string): boolean {
  const q = 'SELECT 1 FROM entry WHERE word=? AND rank<2 LIMIT 1';
  return db.all(q, [w]).length > 0 || (isUpper(first(w)) && db.all(q, [w.toLowerCase()]).length > 0);
}

export function writtenInPackLanguage(db: Db, text: string): boolean {
  const ws = words(text);
  if (ws.length < 3) {
    return false;
  }
  const stop = new Set(config(db).stop);
  if (ws.filter(w => stop.has(w.toLowerCase())).length / ws.length > 0.25) {
    return false;
  }
  return ws.filter(w => inPack(db, w)).length / ws.length >= 0.7;
}

export function pickWords(db: Db, text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(QUOTED)) {
    if (m[1].split(/\s+/).filter(Boolean).length <= 2) {
      out.push(m[1].trim());
    }
  }
  const ws = words(text);
  out.push(...ws.filter(w => !isAscii(w)));
  if (writtenInPackLanguage(db, text)) {
    for (const w of ws.slice(1)) {
      if (
        isUpper(first(w)) &&
        db.all("SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank=0", [w]).length
      ) {
        out.push(w);
      }
    }
  }
  return uniq(out).slice(0, config(db).max_words);
}

export function aboutPackLanguage(db: Db, text: string): boolean {
  const m = meta(db);
  const names = new Set([m.name, m.endonym].filter(Boolean).map(x => x.toLowerCase()));
  return words(text).some(w => names.has(w.toLowerCase())) || writtenInPackLanguage(db, text);
}

export function notesFor(db: Db, text: string): Row[] {
  const cfg = config(db);
  const stop = new Set(cfg.stop);
  const terms = words(text)
    .map(w => w.toLowerCase())
    .filter(w => Array.from(w).length > 2 && !stop.has(w));
  if (!terms.length) {
    return [];
  }
  const query = uniq(terms).map(t => `"${t}"`).join(' OR ');
  const rows = db.all(
    'SELECT c.note_id, c.heading, c.body, -bm25(note_chunk) AS score, n.title, n.url, ' +
      'EXISTS (SELECT 1 FROM unit_note u WHERE u.note_id = c.note_id) AS core ' +
      'FROM note_chunk c JOIN note n ON n.id = c.note_id WHERE note_chunk MATCH ? ' +
      'ORDER BY core DESC, bm25(note_chunk) LIMIT ?',
    [query, cfg.note_k + 3],
  );
  const stems = new Set(terms.map(t => Array.from(t).slice(0, 5).join('')));
  const out: Row[] = [];
  let used = 0;
  for (const r of rows) {
    const hay = `${r.heading} ${r.body}`.toLowerCase();
    const matched = [...stems].filter(st => hay.includes(st)).length;
    if (r.score < cfg.note_min_score || matched < 2 || used + r.body.length > cfg.note_max_chars) {
      continue;
    }
    out.push(r);
    used += r.body.length;
    if (out.length === cfg.note_k) {
      break;
    }
  }
  return out;
}

const HEADER = (name: string) =>
  `Verified facts from the iBeto ${name} language pack (Wiktionary, CC BY-SA; ` +
  'grammar notes: Grimm Grammar, CC BY). ' +
  'They are correct: use them, and prefer them over your own memory.';

export function falseFriends(db: Db, ws: string[]): string[] {
  const out: string[] = [];
  for (const w of ws) {
    for (const r of db.all('SELECT * FROM false_friend WHERE word=? COLLATE NOCASE', [w])) {
      out.push(
        `FALSE FRIEND: "${r.target}" means "${r.meaning}". It does NOT mean ` +
          `English "${r.looks_like}" (that is "${r.looks_like_is}").`,
      );
    }
  }
  return out;
}

/** System-prompt block with verified facts and grammar notes for `text` ('' if none). */
export function grounding(db: Db, text: string): string {
  const cfg = config(db);
  const ws = pickWords(db, text);
  const old = new Set(cfg.old_tags);
  const fs = ws.flatMap(w => current(lookup(db, w), old));
  const friends = falseFriends(db, ws);
  const notes = fs.length || aboutPackLanguage(db, text) ? notesFor(db, text) : [];
  if (!fs.length && !notes.length && !friends.length) {
    return '';
  }
  const m = meta(db);
  const parts = [HEADER(m.name), ...friends];
  if (fs.length) {
    parts.push(render(fs, JSON.parse(m.articles ?? '{}'), cfg.max_senses));
  }
  for (const r of notes) {
    parts.push(`Grammar note (${r.title} — ${r.heading}):\n${r.body}`);
  }
  return parts.join('\n\n');
}

/** Sources to credit in the app (the pack's `source` table). */
export function credits(db: Db): Row[] {
  return db.all('SELECT title, author, license, url, changes FROM source ORDER BY id');
}
