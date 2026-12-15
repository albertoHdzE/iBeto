// Short adaptations of the German course. Each answer requires its source passage and example
// in the installed pack. Question matching is deliberately limited to general course questions.
import type {Db} from './pack';
import type {CourseLocale} from './courseStrings';

export type CourseTopic = 'dative' | 'accusative' | 'perfekt';
type Text = Record<CourseLocale, string>;
type Card = {note: string; evidence: string[]; example: string; answer: Text; explain: Text};

const cards: Record<CourseTopic, Card> = {
  dative: {
    note: 'cas_07',
    evidence: ['The dative case is used to describe the indirect object of a sentence. The indirect object is the recipient of the direct object.'],
    example: 'Das kleine Mädchen gibt dem alten Mann sein Stückchen Brot.',
    answer: {
      English: 'One use of the dative is to mark the person who receives something.',
      Spanish: 'Un uso del dativo es indicar quién recibe algo.',
      French: 'Le datif peut indiquer la personne qui reçoit quelque chose.',
      Italian: 'Il dativo può indicare chi riceve qualcosa.',
      Portuguese: 'Um dos usos do dativo é indicar quem recebe algo.',
    },
    explain: {
      English: 'The old man receives the bread. In this sentence, “dem alten Mann” is the indirect object.',
      Spanish: 'El anciano recibe el pan. En esta oración, «dem alten Mann» es el objeto indirecto.',
      French: 'Le vieil homme reçoit le pain. Dans cette phrase, « dem alten Mann » est le complément d’objet indirect.',
      Italian: 'L’anziano riceve il pane. In questa frase «dem alten Mann» è il complemento di termine.',
      Portuguese: 'O idoso recebe o pão. Nesta frase, «dem alten Mann» é o objeto indireto.',
    },
  },
  accusative: {
    note: 'cas_03',
    evidence: ['The accusative case is used to describe the direct object of a sentence.'],
    example: 'Aschenputtel verliert ihre Mutter.',
    answer: {
      English: 'One use of the accusative is to mark the direct object of a verb.',
      Spanish: 'Un uso del acusativo es marcar el objeto directo de un verbo.',
      French: 'L’accusatif peut marquer le complément d’objet direct d’un verbe.',
      Italian: 'L’accusativo può indicare il complemento oggetto di un verbo.',
      Portuguese: 'Um dos usos do acusativo é marcar o objeto direto de um verbo.',
    },
    explain: {
      English: 'Cinderella loses her mother. The phrase “ihre Mutter” is the direct object.',
      Spanish: 'Cenicienta pierde a su madre. «Ihre Mutter» es el objeto directo.',
      French: 'Cendrillon perd sa mère. « Ihre Mutter » est le complément d’objet direct.',
      Italian: 'Cenerentola perde sua madre. «Ihre Mutter» è il complemento oggetto.',
      Portuguese: 'Cinderela perde a mãe. «Ihre Mutter» é o objeto direto.',
    },
  },
  perfekt: {
    note: 'vcp_02',
    evidence: ['the participle is used with an auxiliary verb: a conjugated form of haben or sein.',
      'machen (make, do) 2) remove the -en suffix mach 3) replace it with the -t suffix macht 4) add ge- prefix gemacht'],
    example: 'Was hast du gestern gemacht?',
    answer: {
      English: 'Use a conjugated form of haben or sein with the past participle. For machen, add ge- and -t to the stem mach- to get gemacht.',
      Spanish: 'Combina una forma conjugada de haben o sein con el participio pasado. En machen, se añaden ge- y -t a la raíz mach- para formar gemacht.',
      French: 'On associe une forme conjuguée de haben ou sein au participe passé. Pour machen, on ajoute ge- et -t au radical mach- pour obtenir gemacht.',
      Italian: 'Si usa una forma coniugata di haben o sein con il participio passato. Per machen si aggiungono ge- e -t alla radice mach-, ottenendo gemacht.',
      Portuguese: 'Usa-se uma forma conjugada de haben ou sein com o particípio passado. Em machen, acrescentam-se ge- e -t ao radical mach- para formar gemacht.',
    },
    explain: {
      English: 'Here “hast” is the conjugated auxiliary and “gemacht” is the past participle.',
      Spanish: 'Aquí «hast» es el auxiliar conjugado y «gemacht» es el participio pasado.',
      French: 'Ici, « hast » est l’auxiliaire conjugué et « gemacht » le participe passé.',
      Italian: 'Qui «hast» è l’ausiliare coniugato e «gemacht» è il participio passato.',
      Portuguese: 'Aqui, «hast» é o auxiliar conjugado e «gemacht» é o particípio passado.',
    },
  },
};

const DAT = '(?:the |den |der |dem |el )?(?:caso )?(?:dative|dativ|dativo)(?: case)?';
const ACC = '(?:the |den |der |dem |el )?(?:caso )?(?:accusative|akkusativ|acusativo)(?: case)?';
const PERF = '(?:the |das |el )?(?:german )?(?:perfekt|perfect tense|conversational past|perfecto alem[aá]n)(?: tense)?';
const PRE = '(?:(?:hi|hello|hey|hallo|hola|ok|okay|please|bitte|por favor)[,!]? )?';
const POST = '(?:,? (?:please|bitte|por favor|in german|auf deutsch|en alem[aá]n))?';
const CASE_ASKS = [
  // English
  'when (?:do|should|can|would) (?:i|we|you|one) use {T}', 'when is {T} used', "what(?: is|'s) {T}(?: used)?(?: for)?",
  'what does {T} mean', '(?:can|could|would) you (?:please )?explain {T}(?: to me)?', 'explain {T}(?: to me)?',
  'how does {T} work', 'tell me about {T}',
  // German
  'wann (?:benutze|verwende|brauche|nutze|nehme) ich {T}', 'wann (?:benutzt|verwendet|braucht|nutzt|nimmt) man {T}',
  'wann wird {T} (?:benutzt|verwendet|gebraucht)', 'was ist {T}', 'was bedeutet {T}',
  'wof[uü]r (?:braucht|benutzt|verwendet) man {T}', '(?:kannst du|k[oö]nnen sie|k[oö]nntest du) (?:mir )?{T} erkl[aä]ren',
  'erkl[aä]r(?:e|en sie)? (?:mir )?(?:bitte )?{T}',
  // Spanish
  'cu[aá]ndo (?:uso|se usa|utilizo|se utiliza|usamos|hay que usar|debo usar) {T}', 'qu[eé] es {T}',
  'qu[eé] significa {T}', 'para qu[eé] (?:sirve|se usa|se utiliza) {T}',
  '(?:me )?(?:puedes|podr[ií]as|puede) explicar(?:me)? {T}', 'expl[ií]ca(?:me)? {T}', 'c[oó]mo funciona {T}',
];
const FORM_ASKS = [
  'how (?:do|can|should) (?:i|we|you|one) (?:make|form|build|create) {T}', 'how is {T} (?:formed|made|built)',
  'how to (?:make|form|build) {T}',
  'wie (?:bilde|mache) ich {T}', 'wie (?:bildet|macht) man {T}', 'wie wird {T} gebildet',
  'c[oó]mo (?:se forma|se hace|se construye|formo|hago|construyo) {T}',
  'c[oó]mo (?:puedo|se puede) (?:formar|hacer|construir) {T}',
];
const MAX_QUESTION = 120;

const compile = (asks: string[], topic: string) =>
  new RegExp(`^${PRE}(?:${asks.map(a => a.replace('{T}', topic)).join('|')})${POST}$`, 'u');
const MATCHERS: [CourseTopic, RegExp][] = [
  ['dative', compile(CASE_ASKS, DAT)],
  ['accusative', compile(CASE_ASKS, ACC)],
  ['perfekt', compile(FORM_ASKS, PERF)],
];

function questionKey(text: string): string {
  return text.normalize('NFC').toLowerCase().replace(/[’‘`]/gu, "'").replace(/[¿¡]/gu, '')
    .replace(/\s+/gu, ' ').trim().replace(/[\s?!.]+$/u, '').trim();
}

/** The topic of a supported general question, or null (no partial / keyword matches). */
export function matchCourseQuestion(text: string): CourseTopic | null {
  if (text.length > MAX_QUESTION) {
    return null;
  }
  const q = questionKey(text);
  const hits = MATCHERS.filter(([, re]) => re.test(q)).map(([t]) => t);
  return hits.length === 1 ? hits[0] : null;
}


/** A bare follow-up can refer only to the immediately preceding course example. */
export function courseAnswer(db: Db | null, language: string, text: string, previous?: CourseTopic) {
  const why = !!previous && /^(why|warum|wieso|por qu[eé]|pourquoi|perch[eé]|por qu[êe])$/u.test(questionKey(text));
  const topic = why ? previous : matchCourseQuestion(text);
  if (!topic || !db) {
    return null;
  }
  const card = cards[topic];
  if (!Object.prototype.hasOwnProperty.call(card.answer, language)) {
    return null;
  }
  const rows = db.all(
    'SELECT c.body, n.title, n.url, s.license FROM note_chunk c ' +
    'JOIN note n ON n.id = c.note_id JOIN source s ON s.id = n.source ' +
    "WHERE n.id = ? AND n.url = ? AND s.id = 'grimm' AND s.url = 'https://coerll.utexas.edu/gg/' " +
    "AND s.license IN ('CC BY', 'CC BY 4.0') AND (SELECT value FROM meta WHERE key = 'lang') = 'de'",
    [card.note, `https://coerll.utexas.edu/gg/gr/${card.note}.html`],
  );
  const chunks = rows.map(row => String(row.body));
  const flat = chunks.map(body => body.replace(/\s+/gu, ' '));
  const supported = card.evidence.every(quote => flat.some(body => body.includes(quote)));
  const examplePresent = chunks.some(body => body.split(/\r?\n/u).some(line => line.trim() === card.example));
  if (!supported || !examplePresent) {
    return null;
  }
  const words = why ? card.explain : card.answer;
  return {topic, text: `${words[language as CourseLocale]}\n\n${card.example}`,
    credit: `Grimm Grammar · ${rows[0].title} · ${rows[0].license}`, noteId: card.note};
}
