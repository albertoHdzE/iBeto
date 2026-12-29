// "How do I say X?" answered from the course: the open pack's own words and phrases (unit_vocab: the course's
// target forms and its English glosses), by code, with the chapter that teaches them. Only what the course has is
// answered here; anything else goes on to the usual route (the AI where the course has a chat, robot-marked).
// The reverse ("what does X mean?", X a course form) is answered from the same rows.
import {units, unitVocab, type Db, type Unit} from './pack';

export type SayAsk = {dir: 'to' | 'from' | 'either'; phrase: string};

// language names a learner may add ("in German", "en alemán", "auf Deutsch"), by course id
const LANGS: [string, string][] = [
  ['de', 'german|deutsch|alem[aá]n|allemand|tedesco|alem[aã]o'],
  ['fr', 'french|franz[oö]sisch|franc[eé]s|fran[cç]ais|francese|franc[eê]s'],
  ['ja', 'japanese|japanisch|japon[eé]s|japonais|giapponese|japon[eê]s'],
  ['en', 'english|englisch|ingl[eé]s|anglais|inglese|ingl[eê]s'],
  ['es', 'spanish|spanisch|espa[nñ]ol|espagnol|spagnolo|espanhol'],
  ['it', 'italian|italienisch|italiano|italien'],
  ['pt', 'portuguese|portugiesisch|portugu[eé]s|portugais|portoghese|portugu[eê]s'],
];
const LANG_WORDS = LANGS.map(([, w]) => w).join('|');
const langId = (w: string) => LANGS.find(([, ws]) => new RegExp(`^(?:${ws})$`, 'iu').test(w))?.[0] ?? null;
// "... in German", "en alemán", "auf Deutsch", "em alemão" at the end of the phrase
const IN_LANG = new RegExp(`\\s+(?:in|en|em|auf|au|na|no)\\s+(?:the\\s+)?(${LANG_WORDS})(?:\\s+language)?$`, 'iu');
const GREETING = /^(?:(?:hey|hi|hello|ok|okay|so|and|hola|oye|salut|ciao|ol[aá]|hallo|bitte|please|beto|ibeto)\b[\s,!.:]*)+/iu;

// the phrase is the rest of the message after one of these
const TO = [
  // the helper verb optional: learners write "how you say X", "how I say X"
  /^how (?:(?:do|would|can|could|should|does) )?(?:i|you|we|one|someone) say\s+(.+)$/iu,
  /^how (?:to|is one to) say\s+(.+)$/iu,
  // "the French word for X": the language named goes to the end, where it is checked like "X in French"
  new RegExp(`^what(?:'s| is) (?:the (${LANG_WORDS}) )?(?:word|phrase|expression) for\\s+(.+)$`, 'iu'),
  /^(?:please )?(?:translate|say)\s+(.+?)$/iu,
  new RegExp(`^(?:what|how)(?:'s| is| do you say| would you say)\\s+(.+\\s+(?:in|en)\\s+(?:${LANG_WORDS}))$`, 'iu'),
  /^c[oó]mo (?:se dice|digo|puedo decir|se puede decir|decir)\s+(.+)$/iu,
  /^(?:traduce|trad[uú]ceme)\s+(.+)$/iu,
  /^comment (?:dit-on|on dit|dire|je dis|est-ce qu'on dit)\s+(.+)$/iu,
  /^(?:traduis|traduire)\s+(.+)$/iu,
  /^come (?:si dice|dico|posso dire|dire)\s+(.+)$/iu,
  /^(?:traduci|traducimi)\s+(.+)$/iu,
  /^como (?:se diz|digo|posso dizer|dizer)\s+(.+)$/iu,
  /^(?:traduz|traduza)\s+(.+)$/iu,
  /^wie (?:sagt man|sage ich|kann ich)\s+(.+?)(?:\s+sagen)?$/iu,
  /^[uü]bersetze?\s+(.+)$/iu,
];
const FROM = [
  /^what does\s+(.+?)\s+mean$/iu,
  /^what(?:'s| is) the meaning of\s+(.+)$/iu,
  /^qu[eé] (?:significa|quiere decir)\s+(.+)$/iu,
  /^que (?:veut dire|signifie)\s+(.+)$/iu,
  /^(?:che )?cosa (?:significa|vuol dire)\s+(.+)$/iu,
  /^o que (?:significa|quer dizer)\s+(.+)$/iu,
  /^was bedeutet\s+(.+)$/iu,
];
// "Was heißt X?" asks either way ("Was heißt 'Guten Morgen'?", "Was heißt 'good morning' auf Deutsch?")
const EITHER = [/^was hei[sß]t\s+(.+)$/iu];
const QUOTED = /^["“„«‘'‹](.+)["”»’'›]$/u;

/** The phrase a "how do I say X" / "what does X mean" message asks about, or null. A language named at the end
 * that is not the open course's (`courseId`) or English: null (the course cannot answer it). */
export function sayAsked(text: string, courseId: string | null = null): SayAsk | null {
  if (text.length > 200) {
    return null;
  }
  let t = text.normalize('NFC').trim().replace(/[’‘]/gu, "'").replace(/[¿¡]/gu, '').replace(GREETING, '');
  t = t.replace(/[\s?!.]+$/u, '').trim();
  const hit = (res: RegExp[]) => res.map(re => {
    const m = re.exec(t);
    return m && (m[2] !== undefined ? `${m[2]}${m[1] ? ` in ${m[1]}` : ''}` : m[1]);
  }).find(Boolean);
  const to = hit(TO);
  const from = to ? undefined : hit(FROM);
  const either = to || from ? undefined : hit(EITHER);
  const dir = to ? 'to' : from ? 'from' : 'either';
  let phrase = (to ?? from ?? either)?.trim();
  if (!phrase) {
    return null;
  }
  const lang = IN_LANG.exec(phrase);
  if (lang) {
    const named = langId(lang[1]);
    if (courseId && named !== courseId && named !== 'en') {
      return null; // another language than the course's
    }
    phrase = phrase.slice(0, lang.index).trim();
  }
  phrase = phrase.replace(/[\s,:?!.]+$/u, '');
  const q = QUOTED.exec(phrase);
  phrase = (q ? q[1] : phrase).replace(/[?!.,]+$/u, '').trim();
  return phrase && phrase.length <= 80 ? {dir, phrase} : null;
}

// ---- matching against the course's glosses ----
const CONTRACTIONS: [RegExp, string][] = [
  [/\b(what|it|that|where|how|who|there|he|she|here)'s\b/gu, '$1 is'],
  [/\bi'm\b/gu, 'i am'],
  [/'re\b/gu, ' are'],
  [/\bcan't\b/gu, 'can not'],
  [/n't\b/gu, ' not'],
  [/'ll\b/gu, ' will'],
  [/'ve\b/gu, ' have'],
];
/** An English gloss or question as compared: lower case, brackets out, contractions spelt out, punctuation out. */
export function glossKey(x: string): string {
  let s = x.normalize('NFC').toLowerCase().replace(/[’‘`]/gu, "'").replace(/\([^)]*\)|\[[^\]]*\]/gu, ' ');
  for (const [re, by] of CONTRACTIONS) {
    s = s.replace(re, by);
  }
  return s.replace(/[^\p{L}\p{M}\p{N}' ]+/gu, ' ').replace(/\s+/gu, ' ').trim();
}
const STOP = new Set(['a', 'an', 'the', 'do', 'does', 'did', 'is', 'are', 'am', 'be', 'to', 'and', 'of']);
const content = (k: string) => new Set(k.split(' ').filter(w => w && !STOP.has(w)));
const NEAR_MIN = 3; // content words a question needs before a near match is allowed
// a near match's one extra gloss word may not turn the meaning: a negation ("I have time" is not "I have no time")
// or a question word (Review 2026-12-17 F1)
const NEAR_NEVER = new Set(['not', 'no', 'never', 'nothing', 'nobody', 'none', 'neither', 'nor', 'without', 'nowhere',
  'what', 'where', 'when', 'why', 'who', 'how', 'which']);

/** A gloss's ways of being asked: the whole gloss, and each sentence of it ("And you? Where are you from?"). */
const glossKeys = (gloss: string) => {
  const parts = gloss.replace(/\([^)]*\)/gu, ' ').split(/[?!.;]+/u).map(glossKey).filter(Boolean);
  return [...new Set([glossKey(gloss), ...parts])];
};
/** A form as compared for "what does X mean": case, punctuation and apostrophe style ignored. */
const formKey = (x: string) =>
  x.normalize('NFC').toLowerCase().replace(/[’‘`]/gu, "'").replace(/\([^)]*\)/gu, ' ')
    .replace(/[^\p{L}\p{M}\p{N}' ]+/gu, ' ').replace(/\s+/gu, ' ').trim();

export type SayHit = {target: string; gloss: string; unit: Unit; source: string; exact: boolean};
export const SAY_MAX = 4;

/** The course rows that answer `ask`: exact matches if any, else near ones (a question of 3+ content words whose
 * words are all in the gloss, with at most one more); the open chapter's first, then course order; at most SAY_MAX
 * distinct forms. */
export function sayHits(db: Db, ask: SayAsk, open: Unit | null = null): SayHit[] {
  const us = units(db);
  const ordered = open ? [...us.filter(u => u.id === open.id), ...us.filter(u => u.id !== open.id)] : us;
  const exact: SayHit[] = [];
  const near: SayHit[] = [];
  const q = glossKey(ask.phrase);
  const qf = formKey(ask.phrase);
  const qc = content(q);
  for (const u of ordered) {
    for (const r of unitVocab(db, u.id)) {
      const target = String(r.target);
      const gloss = String(r.gloss);
      if (/\.\.\.|…/u.test(target)) {
        continue; // a template ("Je suis de ..."), not a form to say
      }
      const hit = {target, gloss, unit: u, source: String(r.source ?? '')};
      if (ask.dir !== 'to' && target.split(/\s+\/\s+/u).map(formKey).includes(qf)) {
        exact.push({...hit, exact: true});
        continue;
      }
      if (ask.dir === 'from') {
        continue;
      }
      const keys = glossKeys(gloss);
      if (keys.includes(q)) {
        exact.push({...hit, exact: true});
      } else if (qc.size >= NEAR_MIN && keys.some(k => {
        const kc = content(k);
        const extra = [...kc].filter(w => !qc.has(w));
        return [...qc].every(w => kc.has(w)) && extra.length <= 1 && !extra.some(w => NEAR_NEVER.has(w));
      })) {
        near.push({...hit, exact: false});
      }
    }
  }
  const seen = new Set<string>();
  return (exact.length ? exact : near).filter(h => {
    const k = formKey(h.target);
    return !seen.has(k) && seen.add(k) && seen.size <= SAY_MAX;
  });
}

/** The credit line for the rows shown: each source's title and licence (SOURCES.md: every source is credited). */
export function sayCredit(db: Db, hits: SayHit[]): string {
  const ids = [...new Set(hits.map(h => h.source).filter(Boolean))];
  return ids.flatMap(id => db.all('SELECT title, license FROM source WHERE id = ?', [id]))
    .map(r => `${r.title} · ${r.license}`).join('; ');
}
