// A learner asking about a chapter by its place or number ("teach me the first lesson", "Kapitel 3", "this
// chapter", "which lessons are there?"): the app answers from the pack, by code, with no model. On the iPhone
// (build 5) the model, asked about "the first lesson of the course", invented one (German "ersteres" as a genitive).
// The words are read in the five reply languages and German; anything else goes on to the usual route.
import {units, unitNotes, unitVocab, type Db, type Unit} from './pack';
import {chapterStrings} from './courseStrings';

const NOUN =
  'lessons?|chapters?|units?|lecci[oó]n|lecciones|cap[ií]tulos?|unidad|unidades|le[cç]ons?|chapitres?|unit[eé]s?|' +
  'lezion[ei]|capitol[oi]|unit[aà]|li[cç][aã]o|li[cç][oõ]es|unidades?|kapitels?|lektion|lektionen';

// position words: n-th chapter of the course (-1: the last; 0: this one; +1: the next one)
const POSITION: [number, string][] = [
  [1, 'first|1st|primer|primera|primero|premier|premi[eè]re|primo|prima|primeiro|primeira|erste[nrsm]?'],
  [2, 'second|2nd|segundo|segunda|deuxi[eè]me|seconde?|secondo|seconda|zweite[nrsm]?'],
  [3, 'third|3rd|tercer|tercero|tercera|troisi[eè]me|terzo|terza|terceiro|terceira|dritte[nrsm]?'],
  [4, 'fourth|4th|cuarto|cuarta|quatri[eè]me|quarto|quarta|vierte[nrsm]?'],
  [5, 'fifth|5th|quinto|quinta|cinqui[eè]me|f[uü]nfte[nrsm]?'],
  [6, 'sixth|6th|sexto|sexta|sixi[eè]me|sesto|sesta|sechste[nrsm]?'],
  [7, 'seventh|7th|s[eé]ptimo|s[eé]ptima|septi[eè]me|settimo|settima|s[eé]timo|s[eé]tima|siebte[nrsm]?'],
  [8, 'eighth|8th|octavo|octava|huiti[eè]me|ottavo|ottava|oitavo|oitava|achte[nrsm]?'],
  [9, 'ninth|9th|noveno|novena|neuvi[eè]me|nono|nona|neunte[nrsm]?'],
  [10, 'tenth|10th|d[eé]cimo|d[eé]cima|dixi[eè]me|decimo|decima|zehnte[nrsm]?'],
  [-1, 'last|[uú]ltimo|[uú]ltima|derni[eè]re?|ultimo|ultima|letzte[nrsm]?'],
  [0, 'this|current|este|esta|ese|esa|actual|ce|cet|cette|questo|questa|esse|essa|diese[nrsm]?|aktuelle[nrsm]?'],
  [100, 'next|following|siguiente|pr[oó]ximo|pr[oó]xima|prochaine?|suivante?|prossimo|prossima|seguinte|n[aä]chste[nrsm]?'],
];
// numbers after the noun: chapter n as the course numbers it ("Kapitel 3", "lesson two", "chapitre 1"); words
// that are also common words after the noun (un, una, due, sei) are left out
const NUMBER: [number, string][] = [
  [1, 'one|uno|eins'],
  [2, 'two|dos|deux|dois|duas|zwei'],
  [3, 'three|tres|trois|tre|tr[eê]s|drei'],
  [4, 'four|cuatro|quatre|quattro|quatro|vier'],
  [5, 'five|cinco|cinq|cinque|f[uü]nf'],
  [6, 'six|seis|sechs'],
  [7, 'seven|siete|sept|sette|sete|sieben'],
  [8, 'eight|ocho|huit|otto|oito|acht'],
  [9, 'nine|nueve|neuf|nove|neun'],
  [10, 'ten|diez|dix|dieci|dez|zehn'],
];
const alt = (xs: [number, string][]) => xs.map(([, w]) => w).join('|');
const W = '[\\p{L}\\p{M}]';
const B = `(?<!${W})`;
const E = `(?!${W})`;
// "the first lesson", "the first German lesson" (one word between at most), "primera lección", "1. Kapitel"
const BEFORE = new RegExp(`${B}(${alt(POSITION)}|\\d{1,2}\\.)${E}(?:\\s+${W}+)??\\s+(${NOUN})${E}`, 'iu');
// "lesson 2", "Kapitel 3", "chapter two", "lesson number one", "la lección uno"
const AFTER = new RegExp(`${B}(${NOUN})\\s+(?:(?:number|n[uú]mero|num[eé]ro|nummer|no\\.?|n[ºo°]\\.?)\\s*)?` +
  `(\\d{1,2}|${alt(NUMBER)})${E}`, 'iu');
// "which lessons are there", "what chapters does the course have", "list the chapters"
const LIST = new RegExp(`${B}(what|which|how many|list|show|qu[eé]|cu[aá]les|cu[aá]ntos|cu[aá]ntas|quels|quelles|` +
  `combien|quali|quanti|quante|quais|quantos|quantas|welche|wie viele|zeig)${E}.*${B}(lessons|chapters|units|` +
  `lecciones|cap[ií]tulos|unidades|le[cç]ons|chapitres|unit[eé]s|lezioni|capitoli|li[cç][oõ]es|kapitel|lektionen)${E}`,
'iu');
// a question or a request: the message has a '?', opens with an asking word (or its stem: erkläre, zeige) or is short
const ASK = new RegExp(`\\?|^\\W*(teach|tell|explain|show|give|let'?s|start|open|begin|go|can|could|would|wanna|want|` +
  `i'?d like|please|what|which|ens[eé][ñn]ame|expl[ií]came|cu[eé]ntame|dime|mu[eé]strame|empecemos|empieza|abre|quiero|` +
  `puedes|apprends|explique|dis|montre|commen[cç]ons|ouvre|je veux|peux|insegnami|spiegami|dimmi|mostrami|iniziamo|` +
  `apri|voglio|puoi|ensina|explica|diz|mostra|come[cç]a|abra|quero|pode|erkl[aä]r|sag|zeig|lass|[oö]ffne|ich m[oö]chte|` +
  `kannst)`, 'iu');
const SHORT = 5; // words: a bare "lesson 2" or "next chapter please" is a request too
// the chapter phrase is the thing to translate, not a request about the course
const TRANSLATE = /how do (?:you|i) say|translate|c[oó]mo se dice|traduc|comment (?:dit-on|on dit)|tradui|come si dice|tradu|como (?:se )?diz|wie sagt man|[uü]bersetz/iu;
const QUOTED = /["“„«‘‹][^"”»’›]*["”»’›]/gu;

export type ChapterAsk = {kind: 'card'; unit: Unit} | {kind: 'list'} | {kind: 'none'; n: number};

const numberOf = (w: string) => {
  if (/^\d+$/u.test(w)) {
    return Number(w);
  }
  return NUMBER.find(([, ws]) => new RegExp(`^(?:${ws})$`, 'iu').test(w))?.[0] ?? null;
};

/** What the message asks about the course's chapters, or null when it is not such a question. */
export function chapterAsked(db: Db, text: string, open: Unit | null): ChapterAsk | null {
  const t = text.replace(QUOTED, ' ');
  const short = t.trim().split(/\s+/u).length <= SHORT;
  if (t.length > 300 || !(ASK.test(t) || short) || TRANSLATE.test(t)) {
    return null;
  }
  const us = units(db);
  if (!us.length) {
    return null;
  }
  const after = AFTER.exec(t);
  if (after) {
    const n = numberOf(after[2]);
    if (n !== null) {
      const u = us.find(x => x.ord === n);
      return u ? {kind: 'card', unit: u} : {kind: 'none', n};
    }
  }
  const before = BEFORE.exec(t);
  if (before) {
    const w = before[1];
    if (/^\d+\.$/u.test(w)) {
      const n = Number(w.slice(0, -1));
      const u = us.find(x => x.ord === n);
      return u ? {kind: 'card', unit: u} : {kind: 'none', n};
    }
    const pos = POSITION.find(([, ws]) => new RegExp(`^(?:${ws})$`, 'iu').test(w))![0];
    const at = open ? us.findIndex(x => x.id === open.id) : -1;
    const u = pos === -1 ? us[us.length - 1]
      : pos === 0 ? (at < 0 ? null : us[at])
        : pos === 100 ? us[at + 1] ?? null
          : us[pos - 1] ?? null;
    if (u) {
      return {kind: 'card', unit: u};
    }
    return pos > 0 && pos < 100 ? {kind: 'none', n: pos} : null;
  }
  return LIST.test(t) ? {kind: 'list'} : null;
}

// a note title as a learner reads it: "nominative case : Der Nominativ" -> "nominative case", "01.1. subject
// pronouns" -> "subject pronouns"
export const noteLabel = (title: string) => {
  const i = title.indexOf(' : ');
  return (i < 0 ? title : title.slice(0, i)).replace(/^[\d.]+\s+/u, '').trim();
};

/** The app's answer to `ask` about the course `name`, in the reply language. */
export function chapterSays(db: Db, ask: ChapterAsk, name: string, open: Unit | null, language: string): string {
  const s = chapterStrings(language);
  const titles = units(db).map(u => u.title);
  if (ask.kind === 'list') {
    return s.list(name, titles);
  }
  if (ask.kind === 'none') {
    return s.none(ask.n, name, titles);
  }
  const u = ask.unit;
  const vocab = unitVocab(db, u.id);
  const topics = [...new Set(vocab.map(r => String(r.topic ?? '').trim()).filter(Boolean))];
  return s.card({
    title: u.title,
    level: u.level,
    topics: topics.length > 4 ? [...topics.slice(0, 3), `${topics[3]} …`] : topics,
    grammar: [...new Set(unitNotes(db, u.id).map(r => noteLabel(String(r.title))))].slice(0, 5),
    words: vocab.slice(0, 5).map(r => [String(r.target), String(r.gloss)]),
    total: vocab.length,
    open: open?.id === u.id,
  });
}
