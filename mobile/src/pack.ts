// Language-pack lookup + grounding on the phone. A line-by-line port of
// ibeto/packs/lookup.py (the owner); parameters (stop words, thresholds, obsolete
// tags) are read from the pack's meta 'grounding', never duplicated here.
// Parity is enforced by __tests__/pack.test.ts against the golden file that
// tests/test_packs.py generates from the Python implementation.

export type Row = Record<string, any>;
/** Minimal synchronous SQL interface: op-sqlite on the phone, node:sqlite in jest. */
export interface Db {
  all(sql: string, params?: (string | number | null)[]): Row[];
}

type Config = {
  stop: string[];
  old_tags: string[];
  note_min_score: number;
  note_max_chars: number;
  note_k: number;
  max_words: number;
  max_senses: number;
  // retrieval v2 (absent in packs built before it: those keep v1 behaviour)
  retrieval?: number;
  max_facts?: number;
  unquoted_pos?: string[];
  name_cues?: string[];
  cue_words?: string[];
  // retrieval v3 (see ibeto/packs/lookup.py _named_homograph)
  english_homographs?: string[];
  homograph_articles?: string[];
  homograph_noun_cues?: string[];
  homograph_frames?: string[];
  homograph_links?: string[];
  homograph_meaning?: string[];
  // facts style 2 (see ibeto/packs/lookup.py FACTS_V2; absent = style 1)
  facts?: number;
  // code-decided verdicts (lookup.py CHECKS_AUX; absent = none)
  checks?: string[];  // topic routing (lookup.py topic_notes, §28.2; absent = none)
  topics?: number;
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
  id: number | null;
};

const QUOTED = /["“„«*]([^"“”„«»*]{1,40})["”“»*]/gu;
const WORD = /\p{L}+(?:[-']\p{L}+)*/gu;

const words = (text: string) => text.match(WORD) ?? [];
const isAscii = (w: string) => Array.from(w).every(c => c.charCodeAt(0) < 128);
const isUpper = (ch: string) => ch !== ch.toLowerCase() && ch === ch.toUpperCase();
const isLower = (ch: string) => ch !== ch.toUpperCase() && ch === ch.toLowerCase();
export const cap = (w: string) => first(w).toUpperCase() + Array.from(w).slice(1).join('');
const tagList = (t: string) => t.split(/\s+/);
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
function config(db: Db): Config {
  const raw = meta(db).grounding;
  if (raw === undefined) {
    throw new Error("language pack has no meta 'grounding' (rebuild or migrate it with ibeto.packs)");
  }
  return JSON.parse(raw);
}

/** The pack's retrieval version (packs built before v2 carry none: v1). Shown in the app header. */
export function retrieval(db: Db): number {
  return config(db).retrieval ?? 1;
}

/** Facts style the pack asks for (1 if absent): shown in the header next to the retrieval version. */
export function factsStyle(db: Db): number {
  return config(db).facts ?? 1;
}

/** Checks the pack enables (none if absent): shown in the header, so a tester sees whether e.g. aux2 is on. */
export function enabledChecks(db: Db): string[] {
  return config(db).checks ?? [];
}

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
    id: r.id ?? null,
  }));
}

const FORM_OF = /(?:^|\s)of (\p{L}[^\s:;,()]*)/u;

/** (lemma, gloss) pairs named by the form-of senses of an entry (at most 2 lemmas). */
function formOf(f: Fact): [string, string][] {
  const out: [string, string][] = [];
  for (const [gloss, tags] of f.senses) {
    const m = tagList(tags).includes('form-of') ? gloss.match(FORM_OF) : null;
    if (m && !out.some(([x]) => x === m[1])) {
      out.push([m[1], gloss]);
    }
  }
  return out.slice(0, 2);
}

function dedupe(fs: Fact[]): Fact[] {
  const seen = new Set<number | null>();
  const out: Fact[] = [];
  for (const f of fs) {
    if (!seen.has(f.id)) {
      seen.add(f.id);
      out.push(f);
    }
  }
  return out;
}

/** See ibeto/packs/lookup.py lookup(): follow=true is retrieval v2. */
export function lookup(db: Db, word: string, limit = 4, follow = false): Fact[] {
  const fs = lookupV1(db, word, limit);
  if (!follow) {
    return fs;
  }
  const out: Fact[] = [];
  for (const f of fs) {
    const lemmas = f.rank === 1 ? formOf(f) : [];
    const found: Fact[] = [];
    for (const [lemma, gloss] of lemmas) {
      const rows = db.all(
        'SELECT * FROM entry WHERE word=? AND pos=? AND rank<2 ORDER BY rank, id LIMIT 2',
        [lemma, f.pos],
      );
      const via: Record<number, string> = {};
      for (const r of rows) {
        via[r.id] = `${f.word} = ${gloss}`;
      }
      found.push(...facts(db, rows, via));
    }
    out.push(...(found.length ? found : [f]));
  }
  const w = word.trim();
  if (isLower(first(w)) && cap(w) !== w) {
    out.push(
      ...facts(
        db,
        db.all("SELECT * FROM entry WHERE word=? AND pos='noun' AND rank=0 ORDER BY id LIMIT 2", [
          cap(w),
        ]),
      ),
    );
  }
  return dedupe(out).slice(0, limit);
}

function lookupV1(db: Db, word: string, limit: number): Fact[] {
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

const GENDER_NAMES: Record<string, string> = {m: 'masculine', f: 'feminine', n: 'neuter'};

/** Port of lookup.py _gender: style 2 = "gender: NEUTER (das Kind); it is not masculine or feminine". */
function gender(f: Fact, arts: Record<string, string>, style: number): string {
  const codes = f.gender!.split('/');
  const art = codes.filter(x => x in arts).map(x => arts[x]).join('/');
  if (style < 2 || !codes.every(x => x in GENDER_NAMES && x in arts)) {
    return `, ${f.gender}` + (art ? ` (${art})` : '');
  }
  const others = Object.keys(arts).filter(x => x in GENDER_NAMES && !codes.includes(x)).map(x => GENDER_NAMES[x]);
  return (
    `, gender: ${codes.map(x => GENDER_NAMES[x].toUpperCase()).join(' or ')} (${art} ${f.word})` +
    (others.length ? `; it is not ${others.join(' or ')}` : '')
  );
}

export function render(fs: Fact[], arts: Record<string, string>, maxSenses = 99, style = 1): string {
  const lines: string[] = [];
  for (const f of fs) {
    const g = f.gender ? gender(f, arts, style) : '';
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

/** See ibeto/packs/lookup.py pick_words(). */
export function pickWords(db: Db, text: string): string[] {
  return retrieval(db) >= 2 ? pickWordsV2(db, text) : pickWordsV1(db, text);
}

function pickWordsV1(db: Db, text: string): string[] {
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

const QUOTED_LONG = /["“„«]([^"“”„«»]{1,200})["”“»]/gu;
const SENTENCE = /[.!?\n]+/u;
const CLAUSE = /[:;]+/u;
const nWords = (s: string) => s.split(/\s+/).filter(Boolean).length;

/** [segment, its first word starts a sentence]; see ibeto/packs/lookup.py _segments(). */
function segments(text: string): [string, boolean][] {
  const out: [string, boolean][] = [...text.matchAll(QUOTED_LONG)]
    .map(m => m[1])
    .filter(q => nWords(q) > 2)
    .map(q => [q, true] as [string, boolean]);
  const rest = text.replace(QUOTED_LONG, (m: string, q: string) => (nWords(q) > 2 ? ' ' : m));
  for (const sentence of rest.split(SENTENCE)) {
    sentence.split(CLAUSE).forEach((c, j) => {
      if (c.trim()) {
        out.push([c, j === 0]);
      }
    });
  }
  return out;
}

type Analysis = [string, string[]] | null;

/** See ibeto/packs/lookup.py _analyse(). */
function analyseWord(db: Db, w: string, posOk: Set<string>, headwordFirst = true): Analysis {
  if (isUpper(first(w))) {
    return db.all("SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank<2 LIMIT 1", [w]).length
      ? ['noun', [w]]
      : null;
  }
  const exact = db.all('SELECT * FROM entry WHERE word=? AND rank<2 ORDER BY rank, id LIMIT 4', [w]);
  for (const r of exact) {
    if (headwordFirst && r.rank === 0 && posOk.has(r.pos)) {
      return [r.pos, [w]];
    }
  }
  if (!exact.length) {
    if (
      posOk.has('noun') &&
      db.all("SELECT 1 FROM entry WHERE word=? AND pos='noun' AND rank<2 LIMIT 1", [cap(w)]).length
    ) {
      return ['noun', [cap(w)]];
    }
    const hit = db.all(
      'SELECT e.word, e.pos FROM form f JOIN entry e ON e.id=f.entry_id ' +
        'WHERE f.form=? AND e.rank=0 ORDER BY e.id LIMIT 1',
      [w],
    )[0];
    return hit && posOk.has(hit.pos) ? ['finite', [hit.word]] : null;
  }
  const participle: string[] = [];
  const finite: string[] = [];
  const rows = exact.filter(r => r.rank === 1 && posOk.has(r.pos));
  for (const f of facts(db, rows)) {
    for (const [gloss, tags] of f.senses) {
      const tl = tagList(tags);
      const m = tl.includes('form-of') ? gloss.match(FORM_OF) : null;
      if (m) {
        (tl.includes('participle') ? participle : finite).push(m[1]);
      }
    }
  }
  if (participle.length) {
    return [finite.length ? 'ambiguous' : 'participle', uniq([...participle, ...finite])];
  }
  if (finite.length) {
    return ['finite', uniq(finite)];
  }
  return null;
}

const isLowerWord = (w: string) => w === w.toLowerCase() && w !== w.toUpperCase();

/** See ibeto/packs/lookup.py _pick_words_v2() for the tiers. */
/** v3: is the English-looking word ws[i] named as a German word? (lookup.py _named_homograph) */
function namedHomograph(ws: string[], i: number, cfg: Config): boolean {
  const prev = i ? ws[i - 1].toLowerCase() : '';
  const nxt = i + 1 < ws.length ? ws[i + 1].toLowerCase() : '';
  const nounCues = new Set(cfg.homograph_noun_cues ?? []);
  const nonNoun = new Set((cfg.name_cues ?? []).map(c => c.toLowerCase()).filter(c => !nounCues.has(c)));
  if (nonNoun.has(prev)) {
    return false;
  }
  if ((cfg.homograph_articles ?? []).includes(prev) || nounCues.has(prev) || (cfg.homograph_meaning ?? []).includes(nxt)) {
    return true;
  }
  const frames = new Set(cfg.homograph_frames ?? []);
  return (cfg.homograph_links ?? []).includes(prev) && ws.slice(Math.max(0, i - 4), Math.max(0, i - 1)).some(t => frames.has(t.toLowerCase()));
}

function pickWordsV2(db: Db, text: string): string[] {
  const cfg = config(db);
  const stop = new Set(cfg.stop);
  const posOk = new Set(cfg.unquoted_pos ?? []);
  const v3 = (cfg.retrieval ?? 1) >= 3;
  const homographs = new Set(v3 ? cfg.english_homographs ?? [] : []);
  if (v3) {
    // non-letter alphanumerics (², Ⅻ): blank them, exactly as lookup.py does
    text = text.replace(/[\p{No}\p{Nl}]/gu, ' ');
  }
  const cues = new Set((cfg.cue_words ?? []).map(c => c.toLowerCase()));
  const nameCues = new Set((cfg.name_cues ?? []).map(c => c.toLowerCase()));
  const tiers: string[][] = [[], [], []];
  const lower: [string, boolean][] = [];
  const tier3: string[] = [];
  const demoted: string[] = [];
  for (const m of text.matchAll(QUOTED)) {
    if (nWords(m[1]) <= 2) {
      tiers[0].push(m[1].trim());
    }
  }
  const cache = new Map<string, Analysis>();
  const analyse = (w: string): Analysis => {
    if (!cache.has(w)) {
      cache.set(w, analyseWord(db, w, posOk));
    }
    return cache.get(w)!;
  };
  const place = (w: string, tier: number, native = false, aux = false) => {
    let a = analyse(w);
    if (a === null && isUpper(first(w))) {
      a = analyse(w.toLowerCase());
      a = a && (a[0] === 'finite' || a[0] === 'ambiguous') ? a : null;
    }
    if (a === null && tier !== 1 && isAscii(w)) {
      return;
    }
    let kind = a ? a[0] : null;
    if (kind === 'ambiguous') {
      kind = aux ? 'participle' : 'finite';
    }
    if (tier !== 1 && (kind === 'finite' || (native && kind === 'prep' && isAscii(w)))) {
      return;
    }
    const lemmas = a ? a[1] : [w];
    if (cues.has(w.toLowerCase()) || lemmas.some(x => cues.has(x.toLowerCase()))) {
      demoted.push(w);
    } else {
      (tier === 3 ? tier3 : tiers[tier]).push(w);
    }
  };
  const initialNouns: string[] = [];
  let about = aboutPackLanguage(db, text) || words(text).some(w => cues.has(w.toLowerCase()));
  for (const [seg, initial] of segments(text)) {
    const ws = words(seg);
    const native = writtenInPackLanguage(db, seg);
    const aux = ws
      .filter(isLowerWord)
      .some(x => {
        const a = analyse(x);
        return !!a && (a[0] === 'verb' || a[0] === 'finite') && a[1].some(y => cues.has(y.toLowerCase()));
      });
    ws.forEach((w, i) => {
      if (stop.has(w.toLowerCase())) {
        return;
      }
      if (!native && homographs.has(w) && !namedHomograph(ws, i, cfg)) {
        return; // v3: an English word, not a German target
      }
      if (i && nameCues.has(ws[i - 1].toLowerCase()) && !cues.has(w.toLowerCase())) {
        place(w, 1);
      } else if (!isAscii(w)) {
        place(w, 2, false, aux);
      } else if (isUpper(first(w))) {
        if (i || !initial) {
          place(w, 2);
        } else if (Array.from(w).length > 1) {
          initialNouns.push(w);
        }
      } else if (native) {
        place(w, 2, true, aux);
      } else {
        lower.push([w, aux]);
      }
    });
  }
  about = about || tiers.some(t => t.length > 0);
  if (about) {
    for (const [w, aux] of lower) {
      place(w, 3, false, aux);
    }
    for (const w of initialNouns) {
      const a = analyse(w);
      if (a && a[0] === 'noun') {
        place(w, 3);
      }
    }
  }
  let picked = [...tiers[0], ...tiers[1], ...tiers[2], ...tier3];
  if (!picked.length) {
    picked = demoted;
  }
  const out: string[] = [];
  const seen = new Set<string>();
  for (const w of picked) {
    if (!seen.has(w.toLowerCase())) {
      seen.add(w.toLowerCase());
      out.push(w);
    }
  }
  return out.slice(0, cfg.max_words);
}

export function aboutPackLanguage(db: Db, text: string): boolean {
  const m = meta(db);
  const names = new Set([m.name, m.endonym].filter(Boolean).map(x => x.toLowerCase()));
  return words(text).some(w => names.has(w.toLowerCase())) || writtenInPackLanguage(db, text);
}

/** See lookup.py notes_for(); unit: lesson chat (§28), only that chapter's notes, LESSON_NOTE_K of them;
 * topics (topicSpans, §28.2): the named topics' sections, chosen by topicSections (§29). */
export function notesFor(db: Db, text: string, unit: string | null = null, topics: TopicSpan[] = []): Row[] {
  const cfg = config(db);
  if (topics.length) {
    return topicSections(db, text, topics);
  }
  const k = unit ? LESSON_NOTE_K : cfg.note_k;
  if (k <= 0) {
    return []; // notes off (facts style 2); the loop below would otherwise return up to k + 3
  }
  return notesRanked(db, text, cfg, k,
    '(? IS NULL OR c.note_id IN (SELECT note_id FROM unit_note WHERE unit_id = ?))', [unit, unit]);
}

function notesRanked(db: Db, text: string, cfg: Config, k: number, where: string, args: (string | null)[]): Row[] {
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
      `AND ${where} ORDER BY core DESC, bm25(note_chunk) LIMIT ?`,
    [query, ...args, k + 3],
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
    if (out.length === k) {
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

// --- check "aux3" (port of lookup.py: check v3, IMPLEMENTATION_REPORT.md §26; v0 "aux", v1 "aux1", v2 "aux2" withdrawn)
// and "aux5" (v5, §27.4: same verdicts, the app writes the reply: verdictReply; v4 "aux4" withdrawn)
const HABEN_TO_SEIN: Record<string, string> = {
  habe: 'bin', hast: 'bist', hat: 'ist', haben: 'sind', habt: 'seid',
  hatte: 'war', hattest: 'warst', hatten: 'waren', hattet: 'wart',
  hätte: 'wäre', hättest: 'wärst', hätten: 'wären', hättet: 'wärt',
};
const SEIN_FORMS = new Set(['bin', 'bist', 'ist', 'sind', 'seid', 'war', 'warst', 'waren', 'wart', 'sein', 'gewesen',
  'wäre', 'wären', 'wärst', 'wärt', 'sei', 'seist', 'seien', 'seiet']);
const CHECK_TAIL = 'Tell the learner this result and the correct sentence. Do not add any other grammar rule or reason.';
const CHECKS_WITHDRAWN: Record<string, string> = {
  aux: 'check aux v0 wrote false verdicts (IMPLEMENTATION_REPORT.md §23a); migrate with --checks aux3',
  aux1: 'check aux v1 wrote false verdicts (IMPLEMENTATION_REPORT.md §24.5); migrate with --checks aux3',
  aux2: 'check aux v2 asked the model to explain, and its reasons were often false (IMPLEMENTATION_REPORT.md ' +
    '§25.7); migrate with --checks aux3',
  aux4: "check aux v4's reply called the learner's whole sentence correct after changing only the auxiliary " +
    '(IMPLEMENTATION_REPORT.md §27.3); migrate with --checks aux5',
};
// reasons: ibeto/packs/lookup.py AUX_SENSE_EXCEPTIONS
const AUX_SENSE_EXCEPTIONS = new Set(['folgen', 'altern', 'abschrecken', 'wachen', 'hocken', 'vorstehen', 'fortwähren',
  'kreisen', 'paddeln', 'galoppieren', 'desertieren', 'flanieren', 'sprinten', 'korrodieren', 'faulen', 'streunen',
  'staken', 'bereitstehen', 'näherstehen', 'einstehen']);
const AUX_PREPOSITIONS = new Set(['an', 'auf', 'aus', 'bei', 'bis', 'durch', 'für', 'gegen', 'hinter', 'in', 'mit',
  'nach', 'neben', 'ohne', 'seit', 'über', 'um', 'unter', 'von', 'vor', 'während', 'wegen', 'zu', 'zwischen', 'ab',
  'gegenüber', 'außer', 'trotz', 'statt', 'entlang']);
const AUX_CONTRACTED = new Set(['am', 'ans', 'aufs', 'beim', 'im', 'ins', 'vom', 'zum', 'zur', 'durchs', 'fürs',
  'ums', 'übers', 'unters', 'vors', 'hinters']);
const AUX_OBJECT_ONLY = new Set(['mich', 'dich', 'ihn', 'sich', 'uns', 'euch', 'einander', 'den', 'einen', 'keinen',
  'meinen', 'deinen', 'seinen', 'ihren', 'unseren', 'euren', 'diesen', 'jeden', 'jenen', 'welchen', 'manchen']);
const AUX_PRONOUNS = new Set(['ich', 'du', 'er', 'sie', 'es', 'wir', 'ihr', 'man']);
const AUX_DATIVE_PRONOUNS = new Set(['mir', 'dir', 'ihm', 'ihnen', 'niemandem', 'jemandem']);
const AUX_NP_DET = new Set(['der', 'die', 'das', 'ein', 'eine', 'kein', 'keine', 'mein', 'meine', 'dein', 'deine',
  'sein', 'seine', 'ihre', 'unser', 'unsere', 'euer', 'eure', 'diese', 'dieses', 'dieser', 'jede', 'jedes', 'jeder',
  'jene', 'jenes', 'jener', 'manche', 'manches', 'mancher', 'welche', 'welches', 'welcher', 'alle']);
const AUX_OBLIQUE_DET = new Set(['dem', 'des', 'einem', 'einer', 'eines', 'keinem', 'keiner', 'keines', 'meinem',
  'meiner', 'meines', 'deinem', 'deiner', 'deines', 'seinem', 'seiner', 'seines', 'ihrem', 'ihrer', 'ihres',
  'unserem', 'unserer', 'unseres', 'eurem', 'eurer', 'eures', 'diesem', 'jedem', 'jenem', 'manchem', 'welchem',
  'allen', 'aller']);
const AUX_WH = new Set(['wo', 'wie', 'wann', 'warum', 'wieso', 'weshalb', 'weswegen', 'wohin', 'woher']);
const AUX_PERSONAL = new Set([...AUX_PRONOUNS, ...AUX_DATIVE_PRONOUNS, 'mich', 'dich', 'ihn', 'sich', 'uns', 'euch',
  'einander']);
const AUX_ADVERB_POS = new Set(['adv', 'particle']);
const AUX_NOT_ADVERB_POS = new Set(['pron', 'det', 'article', 'num', 'verb', 'noun', 'name', 'prep', 'postp']);
const AUX_DET = new Set([...AUX_NP_DET, ...AUX_OBLIQUE_DET]);
const AUX_CLOSED = new Set([...AUX_PREPOSITIONS, ...AUX_CONTRACTED, ...AUX_PERSONAL, ...AUX_DET, ...AUX_WH]);

/** See lookup.py _adverbial(). */
function adverbial(db: Db, w: string): boolean {
  if (AUX_WH.has(w)) {
    return true;
  }
  const pos = new Set(db.all('SELECT pos FROM entry WHERE word=? AND rank=0', [w]).map(r => r.pos));
  return [...pos].some(p => AUX_ADVERB_POS.has(p) || p === 'adj') && ![...pos].some(p => AUX_NOT_ADVERB_POS.has(p));
}

/** See lookup.py clause_safe(). */
export function clauseSafe(db: Db, seg: string, skip: Set<string>): boolean {
  const toks = words(seg);
  const n = toks.length;
  let phrases = 0;
  let k = 0;
  const t0 = toks[0] ?? '';
  if (n && isUpper(first(t0)) && (AUX_CLOSED.has(t0.toLowerCase()) || skip.has(t0.toLowerCase()) ||
      adverbial(db, t0.toLowerCase()))) {
    toks[0] = t0.toLowerCase();
  }
  const nounPhrase = (start: number): number | null => {
    let j = start;
    while (j < n && isLower(first(toks[j]))) {
      const w = toks[j].toLowerCase();
      if (AUX_PREPOSITIONS.has(w) || AUX_CONTRACTED.has(w) || AUX_OBJECT_ONLY.has(w) || w in HABEN_TO_SEIN ||
          AUX_NP_DET.has(w) || AUX_OBLIQUE_DET.has(w) || AUX_PRONOUNS.has(w) || skip.has(w)) {
        return null;
      }
      j += 1;
    }
    return j < n && isUpper(first(toks[j])) ? j + 1 : null;
  };
  while (k < n) {
    const t = toks[k];
    const w = t.toLowerCase();
    if (skip.has(w)) {
      k += 1;
      continue;
    }
    if (isUpper(first(t)) && !AUX_CLOSED.has(w)) {
      phrases += 1;
      k += 1;
      continue;
    }
    if (AUX_OBJECT_ONLY.has(w)) {
      return false;
    }
    if (AUX_PRONOUNS.has(w)) {
      phrases += 1;
      k += 1;
      continue;
    }
    if (AUX_DATIVE_PRONOUNS.has(w)) {
      k += 1;
      continue;
    }
    if (AUX_DET.has(w)) {
      const end = nounPhrase(k + 1);
      if (end === null && AUX_NP_DET.has(w)) {
        phrases += 1;
        k += 1;
        continue;
      }
      if (end === null) {
        return false;
      }
      phrases += AUX_NP_DET.has(w) ? 1 : 0;
      k = end;
      continue;
    }
    if (AUX_PREPOSITIONS.has(w) || AUX_CONTRACTED.has(w)) {
      let j = k + 1;
      if (j < n && AUX_PREPOSITIONS.has(w) && AUX_PERSONAL.has(toks[j].toLowerCase())) {
        k = j + 1;
        continue;
      }
      if (j < n && AUX_PREPOSITIONS.has(w) && isLower(first(toks[j])) && adverbial(db, toks[j])) {
        k = j + 1;
        continue;
      }
      if (j < n && AUX_PREPOSITIONS.has(w) && (AUX_DET.has(toks[j].toLowerCase()) || AUX_OBJECT_ONLY.has(toks[j].toLowerCase()))) {
        j += 1;
      }
      let end = nounPhrase(j);
      while (end !== null && end + 1 < n && (toks[end].toLowerCase() === 'und' || toks[end].toLowerCase() === 'oder')) {
        j = end + 1;
        if (AUX_DET.has(toks[j].toLowerCase())) {
          j += 1;
        }
        end = nounPhrase(j);
      }
      if (end === null) {
        return false;
      }
      k = end;
      continue;
    }
    if (isLower(first(t)) && adverbial(db, w)) {
      k += 1;
      continue;
    }
    const end = nounPhrase(k);
    if (end !== null) {
      phrases += 1;
      k = end;
      continue;
    }
    return false;
  }
  return phrases === 1;
}

export function grammarKey(grammar: string | null, name: string): string | null {
  const m = (grammar ?? '').match(new RegExp(`(?:^|; )${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}: ([^;]+)`, 'u'));
  return m ? m[1].trim() : null;
}

export function perfektAux(db: Db, lemma: string, participle: string): string | null {
  const auxes = new Set(
    db.all("SELECT grammar FROM entry WHERE word=? AND pos='verb' AND rank=0", [lemma])
      .filter(r => grammarKey(r.grammar, 'past participle') === participle)
      .map(r => grammarKey(r.grammar, 'Perfekt auxiliary')),
  );
  const [only] = [...auxes];
  return auxes.size === 1 && (only === 'haben' || only === 'sein') ? only : null;
}

const seinOnly = (db: Db, lemma: string, participle: string) =>
  !AUX_SENSE_EXCEPTIONS.has(lemma) && perfektAux(db, lemma, participle) === 'sein';

/** See lookup.py participle_lemmas(). */
function participleLemmas(db: Db, t: string, last: boolean, afterZu = false): string[] {
  const a = analyseWord(db, t, new Set(['verb']));
  if (a && (a[0] === 'participle' || (a[0] === 'ambiguous' && last))) {
    return a[1];
  }
  if (a && a[0] === 'verb' && last && !afterZu) {
    const own = db.all("SELECT grammar FROM entry WHERE word=? AND pos='verb' AND rank=0", [t])
      .some(r => grammarKey(r.grammar, 'past participle') === t) ? [t] : [];
    const b = analyseWord(db, t, new Set(['verb']), false);
    return uniq([...own, ...(b && (b[0] === 'participle' || b[0] === 'ambiguous') ? b[1] : [])]);
  }
  if (a && a[0] === 'finite') {
    return db.all(
      'SELECT DISTINCT e.word FROM form f JOIN entry e ON e.id=f.entry_id WHERE f.form=? AND e.rank=0 ' +
        "AND e.pos='verb' AND ' '||f.tags||' ' LIKE '% participle %' AND ' '||f.tags||' ' LIKE '% past %' " +
        'ORDER BY e.id',
      [t],
    ).map(r => r.word);
  }
  return [];
}

export function auxErrors(db: Db, text: string): [string, string][] {
  return auxErrorsAt(db, text).map(([verb, fixed]) => [verb, fixed]);
}

/** See lookup.py _aux_errors(): (verb, corrected segment, haben form written, sein form replacing it). */
function auxErrorsAt(db: Db, text: string): [string, string, string, string][] {
  const out: [string, string, string, string][] = [];
  for (const [seg] of segments(text)) {
    const toks = words(seg);
    const habs = toks.filter(t => t.toLowerCase() in HABEN_TO_SEIN);
    if (habs.length !== 1 || toks.some(t => SEIN_FORMS.has(t.toLowerCase()))) {
      continue;
    }
    const cuts = [...[...seg.matchAll(/,/gu)].map(m => m.index ?? 0), seg.length];
    const clauseEnds = new Set(cuts.map(c => words(seg.slice(0, c)).length));
    const verbs: string[] = [];
    let ok = true;
    for (let k = 0; k < toks.length; k++) {
      const t = toks[k];
      const lemmas = isLower(first(t))
        ? participleLemmas(db, t, clauseEnds.has(k + 1), k > 0 && toks[k - 1].toLowerCase() === 'zu')
        : [];
      if (!lemmas.length) {
        continue;
      }
      if (!lemmas.every(lemma => seinOnly(db, lemma, t))) {
        ok = false;
        break;
      }
      verbs.push(lemmas.join(' or '));
    }
    const keys = new Set([...habs.map(h => h.toLowerCase()),
      ...toks.filter(t => isLower(first(t)) && participleLemmas(db, t, true).length).map(t => t.toLowerCase())]);
    const core = seg.split(',').filter(c => words(c).some(w => keys.has(w.toLowerCase()))).join(', ');
    if (!ok || !verbs.length || !clauseSafe(db, core, keys)) {
      continue;
    }
    const h = habs[0];
    const sein = isUpper(first(h)) ? cap(HABEN_TO_SEIN[h.toLowerCase()]) : HABEN_TO_SEIN[h.toLowerCase()];
    // Python re \b: word characters are Unicode letters, digits and '_'
    const re = new RegExp(`(?<![\\p{L}\\p{N}_])${h}(?![\\p{L}\\p{N}_])`, 'u');
    out.push([verbs[0], seg.trim().replace(re, sein), h, sein]);
  }
  return out;
}

/** See lookup.py active_checks(). */
function activeChecks(db: Db): string[] {
  const checks = config(db).checks ?? [];
  for (const c of checks) {
    if (c in CHECKS_WITHDRAWN) {
      throw new Error(`pack enables withdrawn check '${c}': ${CHECKS_WITHDRAWN[c]}`);
    }
  }
  return checks;
}

export function checkLines(db: Db, text: string): string[] {
  const checks = activeChecks(db);
  if (!checks.includes('aux3')) {
    return [];
  }
  const lines = auxErrors(db, text).map(
    ([verb, fixed]) =>
      `Checked by Beto: the sentence has an error. ${verb} takes sein in the Perfekt, not haben. ` +
      `Correct sentence: ${fixed.replace(/[.!?]+$/u, '')}.`,
  );
  return lines.length ? [...lines, CHECK_TAIL] : [];
}

export const VERDICT_FOOTER =
  "(Checked by Beto's language pack, not by the AI model. It checks only haben or sein; " +
  'the rest of the sentence was not checked.)';

/** See lookup.py verdict_reply(): the whole reply when check aux5 flags `text` ('' otherwise); the model is not called. */
export function verdictReply(db: Db, text: string): string {
  if (!activeChecks(db).includes('aux5')) {
    return '';
  }
  const lines = auxErrorsAt(db, text).map(
    ([verb, , h, sein]) => `Not quite: ${verb} takes sein in the Perfekt, not haben. Write ${sein} instead of ${h}.`,
  );
  return lines.length ? [...lines, VERDICT_FOOTER].join('\n\n') : '';
}

/** System-prompt block with verified facts and grammar notes for `text` ('' if none). */
export function grounding(db: Db, text: string, unit: string | null = null): string {
  const cfg = config(db);
  const ws = pickWords(db, text);
  const old = new Set(cfg.old_tags);
  const fs =
    (cfg.retrieval ?? 1) >= 2
      ? dedupe(ws.flatMap(w => current(lookup(db, w, 4, true), old))).slice(0, cfg.max_facts)
      : ws.flatMap(w => current(lookup(db, w), old));
  const friends = falseFriends(db, ws);
  const topics = topicSpans(db, text, ws);
  const notes = fs.length || unit || topics.length || aboutPackLanguage(db, text) ? notesFor(db, text, unit, topics) : [];
  const checks = checkLines(db, text);
  if (!fs.length && !notes.length && !friends.length && !checks.length) {
    return '';
  }
  const m = meta(db);
  const parts = [HEADER(m.name), ...friends];
  if (fs.length) {
    parts.push(render(fs, JSON.parse(m.articles ?? '{}'), cfg.max_senses, cfg.facts ?? 1));
  }
  for (const r of notes) {
    parts.push(`Grammar note (${r.title} — ${r.heading}):\n${r.body}`);
  }
  if (checks.length) {
    parts.push(checks.join(' '));
  }
  return parts.join('\n\n');
}

/** Sources to credit in the app (the pack's `source` table). */
export function credits(db: Db): Row[] {
  return db.all('SELECT title, author, license, url, changes FROM source ORDER BY id');
}

// --- course (port of lookup.py, IMPLEMENTATION_REPORT.md §28): Course screen, vocabulary quiz, lesson chat.
// The quiz is asked and checked by code against the course's own list.
const LESSON_NOTE_K = 2;
const QUIZ_ARTICLES = new Set(['der', 'die', 'das']);
const QUIZ_SKIP = /\/|\.\.\.|…/u;
// Python str.casefold() for the letters German uses (ß -> ss); the golden checks it on the whole course
const pyCasefold = (x: string) => x.toLowerCase().replace(/ß/gu, 'ss');

export type Unit = {id: string; ord: number; level: string; title: string; course: string};
export type QuizVerdict = 'right' | 'case' | 'article' | 'wrong';

export function units(db: Db): Unit[] {
  return db.all(
    'SELECT u.id, u.ord, u.level, u.title, s.title AS course FROM unit u ' +
      'JOIN source s ON s.id = u.source ORDER BY u.ord',
  ) as Unit[];
}

export function unitVocab(db: Db, unit: string): Row[] {
  return db.all('SELECT topic, target, gloss, source FROM unit_vocab WHERE unit_id = ? ORDER BY ord', [unit]);
}

/** The grammar notes the course links to the chapter, in the course's order, each once (see lookup.py). */
export function unitNotes(db: Db, unit: string): Row[] {
  return db.all(
    'SELECT n.id, n.title, n.url FROM unit_note u JOIN note n ON n.id = u.note_id ' +
      'WHERE u.unit_id = ? GROUP BY n.id ORDER BY MIN(u.rowid)',
    [unit],
  );
}

/** Full course reading in its original order, including chunks beyond the tutor prompt budget. */
export function noteSections(db: Db, noteId: string): {heading: string; body: string}[] {
  return db.all(
    'SELECT heading, body FROM note_chunk WHERE note_id = ? ORDER BY CAST(ord AS INTEGER), rowid',
    [noteId],
  ) as {heading: string; body: string}[];
}

// Topic routing (port of lookup.py, §28.2): a message naming a course grammar topic gets that topic's notes,
// and the app names the chapter that teaches it (coursePointer).
const TOPIC_SKIP = new Set(['fragen', 'wissen', 'verben', 'plural', 'articles']);
const TOPIC_MIN = 4;
// §29 (see lookup.py): a topic only for a question or a request; "make/form" asks for the forming sections
const TOPIC_ASK = /\?|^[^\p{L}\p{N}_]*(explain|tell|describe|teach|show|help|erklär|sag|zeig)/iu;
const TOPIC_FORM = /(?<![\p{L}\p{M}\p{N}_])(make|makes|form|forms|formed|build|conjugate|bilde|bildet|bilden)(?![\p{L}\p{M}\p{N}_])/iu;
const TOPIC_FORM_TERMS = ['form', 'participle', 'conjugate'];
const TOPIC_MIN_CHARS = 100;
const TOPIC_NOTE_CHARS = 1800;
/** See lookup.py VERDICT_WHY: the question a "Why?" after a haben/sein verdict is grounded with. */
export const VERDICT_WHY = 'Why does the Perfekt use this auxiliary?';
const reEscape = (x: string) => x.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&');

/** See lookup.py topic_aliases(): alias -> note ids; a German half's alias starts with "^". */
export function topicAliases(db: Db): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const r of db.all('SELECT DISTINCT n.id, n.title FROM note n JOIN unit_note u ON u.note_id = n.id ORDER BY n.id')) {
    const i = r.title.indexOf(' : ');
    const [en, de] = i < 0 ? [r.title, ''] : [r.title.slice(0, i), r.title.slice(i + 3)];
    if (pyCasefold(en.trim()) === pyCasefold(de.trim())) {
      continue;
    }
    for (const [half, mark] of [[en, ''], [de, '^']]) {
      const head = pyCasefold(half.split(/ - |[,:(]/u)[0].trim().replace(/^(der|die|das)\s+/iu, ''));
      const cut = head.endsWith(' case') ? head.slice(0, -5) : head;
      for (const a of [...new Set([head, cut])].filter(x => !TOPIC_SKIP.has(x)).sort()) {
        const key = mark + a;
        if (Array.from(a).length >= TOPIC_MIN && !(out.get(key) ?? []).includes(r.id)) {
          out.set(key, [...(out.get(key) ?? []), r.id]);
        }
      }
    }
  }
  return out;
}

export type TopicSpan = [string, string[]];

/** See lookup.py topic_spans(): (the words as written, note ids) per named topic, in text order. */
export function topicSpans(db: Db, text: string, ws: string[] | null = null): TopicSpan[] {
  if (!config(db).topics || !TOPIC_ASK.test(text)) {
    return [];
  }
  const t = text.normalize('NFC').replace(QUOTED_LONG, ' ');
  const spans: [number, number, string[]][] = [];
  for (const [a, ids] of topicAliases(db)) {
    const word = a.replace(/^\^/u, '');
    const pat = word.endsWith('s') ? reEscape(word.slice(0, -1)) + 's?' : reEscape(word);
    for (const m of t.matchAll(new RegExp(`(?<![\\p{L}\\p{M}\\p{N}_])${pat}(?![\\p{L}\\p{M}\\p{N}_])`, 'giu'))) {
      if (!a.startsWith('^') || /\p{Lu}/u.test(m[0][0])) {
        spans.push([m.index!, m.index! + m[0].length, ids]);
      }
    }
  }
  const kept = spans.filter(sp => !spans.some(o => o[0] <= sp[0] && sp[1] <= o[1] && o[1] - o[0] > sp[1] - sp[0]));
  const named = pyCasefold(kept.map(sp => t.slice(sp[0], sp[1])).join(' '));
  const picked = ws ?? pickWords(db, text);
  if (!kept.length || picked.some(w => !named.includes(pyCasefold(w)))) {
    return [];
  }
  const ord = firstOrds(db);
  const out = new Map<string, string[]>();
  for (const sp of [...kept].sort((x, y) => x[0] - y[0])) {
    const key = t.slice(sp[0], sp[1]);
    const have = out.get(key) ?? [];
    out.set(key, [...have, ...sp[2].filter(i => !have.includes(i))]);
  }
  return [...out].map(([w, ids]) => [w, [...ids].sort((x, y) => ord.get(x)! - ord.get(y)!)]);
}

const firstOrds = (db: Db) => new Map(db.all(
  'SELECT u.note_id, MIN(x.ord) AS o FROM unit_note u JOIN unit x ON x.id = u.unit_id GROUP BY u.note_id',
).map(r => [r.note_id as string, r.o as number]));

/** See lookup.py topic_notes(). */
export function topicNotes(db: Db, text: string, ws: string[] | null = null): string[] {
  const ord = firstOrds(db);
  return uniq(topicSpans(db, text, ws).flatMap(([, ids]) => ids)).sort((x, y) => ord.get(x)! - ord.get(y)!);
}

const SECTION_SQL = 'SELECT c.note_id, c.ord, c.heading, c.body, n.title, n.url FROM note_chunk c ' +
  'JOIN note n ON n.id = c.note_id WHERE c.note_id = ?';

/** See lookup.py topic_sections() (§29): per named topic the section whose heading names the rest of the question,
 * else the opening one; one topic: the sections after it; under TOPIC_MIN_CHARS skipped; TOPIC_NOTE_CHARS in all. */
export function topicSections(db: Db, text: string, spans: TopicSpan[]): Row[] {
  const named = new Set(spans.flatMap(([w]) => words(w).map(pyCasefold)));
  const stop = new Set(config(db).stop);
  const terms = new Set(words(text.replace(QUOTED_LONG, ' ')).map(pyCasefold).filter(w => !stop.has(w) && !named.has(w)));
  if (TOPIC_FORM.test(text)) {
    TOPIC_FORM_TERMS.forEach(w => terms.add(w));
  }
  const keys = new Set([...terms].filter(w => Array.from(w).length > 1).map(w => Array.from(w).slice(0, 4).join('')));
  const score = (r: Row) => {
    const heads = words(r.heading).map(pyCasefold);
    return [...keys].filter(k => heads.some(h => h.startsWith(k))).length;
  };
  const out: Row[] = [];
  for (const [, ids] of spans.slice(0, LESSON_NOTE_K)) {
    const rows = ids.flatMap(i => db.all(`${SECTION_SQL} ORDER BY c.ord`, [i]));
    const ok = rows.filter(r => r.body.length >= TOPIC_MIN_CHARS);
    const usable = ok.length ? ok : rows.slice(0, 1);
    let best = usable[0];
    for (const r of usable) {
      if (score(r) > score(best)) {
        best = r;
      }
    }
    if (!out.some(r => r.note_id === best.note_id && r.ord === best.ord)) {
      out.push(best);
    }
  }
  if (spans.length === 1) {
    const lead = out[0];
    out.push(...db.all(`${SECTION_SQL} AND c.ord > ? ORDER BY c.ord`, [lead.note_id, lead.ord])
      .filter(r => r.body.length >= TOPIC_MIN_CHARS).slice(0, LESSON_NOTE_K - 1));
  }
  const kept: Row[] = [];
  let used = 0;
  for (const r of out) {
    if (kept.length && used + r.body.length > TOPIC_NOTE_CHARS) {
      continue;
    }
    kept.push(r);
    used += r.body.length;
  }
  return kept;
}

/** See lookup.py course_pointer(): the app's line under the reply naming the chapter that teaches the topic. */
export function coursePointer(db: Db, text: string, unit: string | null = null, ws: string[] | null = null): string {
  const ids = topicNotes(db, text, ws);
  if (!ids.length || (unit && unitNotes(db, unit).some(r => ids.includes(r.id)))) {
    return '';
  }
  const r = db.all(
    'SELECT x.title, n.title AS note FROM unit_note u JOIN unit x ON x.id = u.unit_id ' +
      'JOIN note n ON n.id = u.note_id WHERE u.note_id = ? ORDER BY x.ord LIMIT 1', [ids[0]])[0];
  const i = r.note.indexOf(' : ');
  return `From the course: ${r.title} teaches this (${i < 0 ? r.note : r.note.slice(i + 3) || r.note}).`;
}

/** See lookup.py lesson_context(). */
export function lessonContext(db: Db, unit: string): string {
  const u = units(db).find(r => r.id === unit);
  if (!u) {
    throw new Error(`no unit ${unit}`);
  }
  const topics = unitNotes(db, unit).map(r => r.title).join('; ');
  return `${u.title} (level ${u.level}) from the course ${u.course}.` + (topics ? ` Grammar in this chapter: ${topics}.` : '');
}

function quizNorm(x: string): string {
  return x
    .normalize('NFC')
    .replace(/[’‘]/gu, "'")
    .replace(/\([^)]*\)/gu, ' ')
    .replace(/[.!?,;:"“”„«»]/gu, ' ')
    .split(/\s+/u)
    .filter(Boolean)
    .join(' ');
}

/** See lookup.py quiz_items(): [gloss, targets] in course order. */
export function quizItems(db: Db, unit: string): [string, string[]][] {
  const by = new Map<string, [string, string[]]>();
  for (const r of unitVocab(db, unit)) {
    if (QUIZ_SKIP.test(r.target) || !quizNorm(r.gloss)) {
      continue;
    }
    const key = quizKey(r.gloss);
    if (!by.has(key)) {
      by.set(key, [r.gloss, []]);
    }
    by.get(key)![1].push(r.target);
  }
  return [...by.values()];
}

/** See lookup.py quiz_key(): bracket text is part of the question ("(formal)", "(female)"). */
export function quizKey(gloss: string): string {
  return pyCasefold(
    gloss
      .normalize('NFC')
      .replace(/[’‘]/gu, "'")
      .replace(/[()[\].!?,;:"“”„«»]/gu, ' ')
      .split(/\s+/u)
      .filter(Boolean)
      .join(' '),
  );
}

/** See lookup.py quiz_check(). */
export function quizCheck(targets: string[], answer: string): QuizVerdict {
  const a = quizNorm(answer);
  const ts = targets.map(quizNorm);
  if (ts.includes(a)) {
    return 'right';
  }
  if (ts.some(t => pyCasefold(t) === pyCasefold(a))) {
    return 'case';
  }
  const bare = (t: string) => (t.includes(' ') && QUIZ_ARTICLES.has(t.slice(0, t.indexOf(' '))) ? t.slice(t.indexOf(' ') + 1) : null);
  if (ts.some(t => bare(t) !== null && pyCasefold(bare(t)!) === pyCasefold(a))) {
    return 'article';
  }
  return 'wrong';
}

// --- target course (app-only, no lookup.py counterpart): which language a pack teaches, by its meta 'lang' (the
// registry, src/courses.ts, lists the courses). German is the original setup: a pack naming no language is German,
// and only German is grounded and checked.
export type Target = string;

/** The pack's meta 'lang' (e.g. 'de', 'fr'), or null if it names none. */
export function packLang(db: Db): string | null {
  return meta(db).lang ?? null;
}

/** The course a pack teaches: its meta 'lang'; a pack naming none (or 'de') is the German setup. */
export function packTarget(db: Db | null): Target {
  const lang = db ? packLang(db) : null;
  return lang && lang !== 'de' ? lang : 'de';
}

/** Is `db` a pack for `target`? A course pack must name its language; German keeps the original rule (no lang, or
 * 'de'). */
export function packMatches(db: Db, target: Target): boolean {
  let lang: string | null;
  try {
    lang = packLang(db);
  } catch {
    return false; // not a pack (no meta table)
  }
  return target === 'de' ? lang === null || lang === 'de' : lang === target;
}

export type PackCoverage = {units: number; words: number; notes: number; entries: number};

/** What the pack actually holds, counted (the French notices state it, not a claim about it). */
export function packCoverage(db: Db): PackCoverage {
  const n = (table: string) => Number(db.all(`SELECT COUNT(*) AS n FROM ${table}`)[0]?.n ?? 0);
  return {units: n('unit'), words: n('unit_vocab'), notes: n('note'), entries: n('entry')};
}

/** French quiz verdicts: no article rule; a missing or wrong accent is its own verdict and is not scored right. */
export type FrenchQuizVerdict = 'right' | 'case' | 'accent' | 'wrong';

function frNorm(x: string): string {
  return x
    .normalize('NFC')
    .replace(/[’‘ʼ`´]/gu, "'")
    .replace(/\([^)]*\)/gu, ' ')
    .replace(/[.!?¿¡,;:"“”„«»…]/gu, ' ')
    .replace(/\s*'\s*/gu, "'") // "l' ami" = "l'ami"
    .split(/\s+/u)
    .filter(Boolean)
    .join(' ');
}
const frLower = (x: string) => x.toLowerCase();
const frLowerFirst = (x: string) => frLower(first(x)) + Array.from(x).slice(1).join('');
const frBase = (x: string) =>
  frLower(x).replace(/œ/gu, 'oe').replace(/æ/gu, 'ae').normalize('NFD').replace(/\p{M}/gu, '').normalize('NFC');

/** Check a French (also English, Spanish) quiz answer against the course's targets: punctuation, apostrophe style
 * and spacing do not matter, nor a capital on the first letter; other case differences are 'case' (scored right);
 * accents must match. */
export function quizCheckFrench(targets: string[], answer: string): FrenchQuizVerdict {
  const a = frNorm(answer);
  const ts = targets.map(frNorm).filter(Boolean);
  if (!a) {
    return 'wrong';
  }
  if (ts.some(t => t === a || frLowerFirst(t) === frLowerFirst(a))) {
    return 'right';
  }
  if (ts.some(t => frLower(t) === frLower(a))) {
    return 'case';
  }
  if (ts.some(t => frBase(t) === frBase(a))) {
    return 'accent';
  }
  return 'wrong';
}

/** Japanese verdicts: `script` = the answer is in another script than asked (katakana, romaji or kanji for hiragana,
 * kana for romaji); `small` = only a small/large kana differs (っ/つ, ゃ/や); `voicing` = only a voicing mark differs
 * (か/が, は/ぱ). Neither is accepted: they change the word. */
export type JapaneseQuizVerdict = 'right' | 'script' | 'small' | 'voicing' | 'wrong';

const JA_FINAL = /[。．.!！]+$/u;
/** How a Japanese answer is compared: NFKC (full/half width alike; a combining voicing mark joins its kana), case
 * and spaces ignored (ASCII, ideographic), a final 。 optional. Small kana, long vowels and voicing are kept. */
export function jaNorm(x: string): string {
  return x.normalize('NFKC').toLowerCase().replace(/[\s　]+/gu, '').replace(JA_FINAL, '');
}
const KATA_HIRA = (x: string) => x.replace(/[ァ-ヶ]/gu, c => String.fromCharCode(c.charCodeAt(0) - 0x60));
const SMALL_KANA: Record<string, string> = {ぁ: 'あ', ぃ: 'い', ぅ: 'う', ぇ: 'え', ぉ: 'お', っ: 'つ', ゃ: 'や', ゅ: 'ゆ', ょ: 'よ', ゎ: 'わ'};
const unSmall = (x: string) => x.replace(/[ぁぃぅぇぉっゃゅょゎ]/gu, c => SMALL_KANA[c]);
const unVoice = (x: string) => x.normalize('NFD').replace(/[゙゚]/gu, '').normalize('NFC');
const isLatin = (x: string) => /^[\p{Script=Latin}\d\s'.,!?-]+$/u.test(x);
const hasKana = (x: string) => /[\p{Script=Hiragana}\p{Script=Katakana}]/u.test(x);
const hasHan = (x: string) => /\p{Script=Han}/u.test(x);

/** Check a Japanese answer against the item's accepted forms (each written out in the pack, e.g. both "tookyoo"
 * and "tōkyō"). */
export function quizCheckJapanese(targets: string[], answer: string): JapaneseQuizVerdict {
  const a = jaNorm(answer);
  const ts = targets.map(jaNorm).filter(Boolean);
  if (!a) {
    return 'wrong';
  }
  if (ts.includes(a)) {
    return 'right';
  }
  if (
    ts.some(t => KATA_HIRA(t) === KATA_HIRA(a)) ||
    ts.every(t => isLatin(t) !== isLatin(a) && (hasKana(t) || hasKana(a))) ||
    (hasHan(a) && !ts.some(hasHan)) // kanji where the item asks for kana
  ) {
    return 'script';
  }
  if (ts.some(t => unSmall(t) === unSmall(a))) {
    return 'small';
  }
  if (ts.some(t => unVoice(t) === unVoice(a))) {
    return 'voicing';
  }
  return 'wrong';
}

export type AnyQuizVerdict = QuizVerdict | FrenchQuizVerdict | JapaneseQuizVerdict;

/** The answer checker for a pack language: French and Japanese have their own; anything else is German's. */
// English and Spanish are read with the French rules: punctuation (Spanish ¿ and ¡ too), apostrophe style
// (I’m = I'm) and a capital on the first letter do not matter, other case differences are 'case' (accepted), accents
// count (a missing accent or tilde, como for cómo or nino for niño, is 'accent', not scored right). German's checker
// would apply its noun capitals and article rule (der/die/das) to their answers.
export function quizChecker(lang: string | null): (targets: string[], answer: string) => AnyQuizVerdict {
  return lang === 'fr' || lang === 'en' || lang === 'es' ? quizCheckFrench : lang === 'ja' ? quizCheckJapanese : quizCheck;
}
