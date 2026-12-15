// The app's own (code-written) course and quiz messages, in the learner's reply language (settings.ts
// REPLY_LANGUAGES). Only the app's wording is translated: course titles, the pack's target words and the
// course's original cues are source data and are quoted as they are. Button names (Course, Quiz) stay as the
// UI shows them. An unknown language falls back to English, the strings the app has always written.
//
// Two tables, deliberately apart:
// - COURSE: messages about lessons, quizzes and the model's absence; they say nothing about the target language.
// - GERMAN_QUIZ: the German pack's quiz wording. Its question names German, its 'article' feedback states a
//   German rule and its cues are the course's English glosses. A future pack brings its own table with its own
//   rules; nothing here is meant as universal.
import type {FrenchQuizVerdict, PackCoverage, QuizVerdict, Target} from './pack';

export type CourseLocale = 'English' | 'Spanish' | 'French' | 'Italian' | 'Portuguese';
const LOCALES: CourseLocale[] = ['English', 'Spanish', 'French', 'Italian', 'Portuguese'];

/** The reply language (the model's name for it, e.g. 'Spanish') as a locale here; anything else -> English. */
export function courseLocale(language: string | null | undefined): CourseLocale {
  return LOCALES.find(l => l === language) ?? 'English';
}

export type CourseStrings = {
  lessonStarted: (title: string) => string;
  lessonLeft: (title: string) => string;
  quizEmpty: (title: string) => string;
  /** `ask` is the pack's quiz question for the first word */
  quizStart: (title: string, ask: string) => string;
  quizStop: (right: number, done: number) => string;
  lastWord: string;
  /** `then` is one of the three below */
  modelAbsent: (then: string) => string;
  absentQuizOpen: (ask: string) => string;
  absentCourse: string;
  absentNoPack: string;
};

const COURSE: Record<CourseLocale, CourseStrings> = {
  English: {
    lessonStarted: t => `Lesson: ${t}. Ask me anything about this chapter, or tap Quiz to practise its words.`,
    lessonLeft: t => `You left ${t}. Open Course to pick a chapter.`,
    quizEmpty: t => `${t} has no words to practise. Open Course for its grammar notes.`,
    quizStart: (t, ask) => `Quiz on ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz over: ${r} of ${d} right.`,
    lastWord: 'That was the last word.',
    modelAbsent: then => `The AI tutor is not ready, so I can't answer that yet (see the status above). ${then}`,
    absentQuizOpen: ask => `Your quiz word is still open: ${ask}`,
    absentCourse: 'Meanwhile, open Course for the chapters, their grammar notes and word quizzes.',
    absentNoPack: 'Meanwhile, get the language pack above for the course.',
  },
  Spanish: {
    lessonStarted: t =>
      `Lección: ${t}. Pregúntame lo que quieras sobre este capítulo, o toca "Quiz" para practicar sus palabras.`,
    lessonLeft: t => `Has salido de ${t}. Abre "Course" para elegir un capítulo.`,
    quizEmpty: t => `${t} no tiene palabras para practicar. Abre "Course" para ver sus notas de gramática.`,
    quizStart: (t, ask) => `Quiz sobre ${t}. ${ask}`,
    quizStop: (r, d) => `Fin del quiz: ${r} de ${d} respuestas correctas.`,
    lastWord: 'Esa era la última palabra.',
    modelAbsent: then =>
      `El tutor de IA aún no está listo, así que todavía no puedo responder a eso (mira el estado arriba). ${then}`,
    absentQuizOpen: ask => `Tu palabra del quiz sigue pendiente: ${ask}`,
    absentCourse: 'Mientras tanto, abre "Course" para ver los capítulos, sus notas de gramática y los quizzes de palabras.',
    absentNoPack: 'Mientras tanto, descarga arriba el paquete de idioma para tener el curso.',
  },
  French: {
    lessonStarted: t =>
      `Leçon : ${t}. Pose-moi toutes tes questions sur ce chapitre, ou touche « Quiz » pour pratiquer ses mots.`,
    lessonLeft: t => `Tu as quitté ${t}. Ouvre « Course » pour choisir un chapitre.`,
    quizEmpty: t => `${t} n'a pas de mots à pratiquer. Ouvre « Course » pour ses notes de grammaire.`,
    quizStart: (t, ask) => `Quiz sur ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz terminé : ${r} bonnes réponses sur ${d}.`,
    lastWord: "C'était le dernier mot.",
    modelAbsent: then =>
      `Le tuteur IA n'est pas encore prêt, je ne peux donc pas encore répondre (voir l'état ci-dessus). ${then}`,
    absentQuizOpen: ask => `Ton mot du quiz attend toujours ta réponse : ${ask}`,
    absentCourse: 'En attendant, ouvre « Course » pour les chapitres, leurs notes de grammaire et les quiz de vocabulaire.',
    absentNoPack: 'En attendant, télécharge le pack de langue ci-dessus pour avoir le cours.',
  },
  Italian: {
    lessonStarted: t =>
      `Lezione: ${t}. Chiedimi qualsiasi cosa su questo capitolo, oppure tocca "Quiz" per esercitarti con le sue parole.`,
    lessonLeft: t => `Hai lasciato ${t}. Apri "Course" per scegliere un capitolo.`,
    quizEmpty: t => `${t} non ha parole da esercitare. Apri "Course" per le sue note di grammatica.`,
    quizStart: (t, ask) => `Quiz su ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz finito: ${r} risposte giuste su ${d}.`,
    lastWord: "Era l'ultima parola.",
    modelAbsent: then =>
      `Il tutor IA non è ancora pronto, quindi non posso ancora rispondere (vedi lo stato qui sopra). ${then}`,
    absentQuizOpen: ask => `La parola del quiz aspetta ancora la tua risposta: ${ask}`,
    absentCourse: 'Intanto apri "Course" per i capitoli, le loro note di grammatica e i quiz di parole.',
    absentNoPack: 'Intanto scarica qui sopra il pacchetto della lingua per avere il corso.',
  },
  Portuguese: {
    lessonStarted: t =>
      `Lição: ${t}. Pergunte o que quiser sobre este capítulo ou toque em "Quiz" para praticar as palavras dele.`,
    lessonLeft: t => `Você saiu de ${t}. Abra "Course" para escolher um capítulo.`,
    quizEmpty: t => `${t} não tem palavras para praticar. Abra "Course" para ver as notas de gramática.`,
    quizStart: (t, ask) => `Quiz sobre ${t}. ${ask}`,
    quizStop: (r, d) => `Fim do quiz: ${r} de ${d} respostas certas.`,
    lastWord: 'Essa foi a última palavra.',
    modelAbsent: then =>
      `O tutor de IA ainda não está pronto, então ainda não posso responder a isso (veja o estado acima). ${then}`,
    absentQuizOpen: ask => `A palavra do quiz ainda espera a sua resposta: ${ask}`,
    absentCourse: 'Enquanto isso, abra "Course" para ver os capítulos, as notas de gramática e os quizzes de palavras.',
    absentNoPack: 'Enquanto isso, obtenha acima o pacote de idioma para ter o curso.',
  },
};

export function courseStrings(language: string | null | undefined): CourseStrings {
  return COURSE[courseLocale(language)];
}

/** A pack's quiz wording: the question for one cue and the feedback for each quizCheck verdict (`t` = the
 * course's accepted answers, quoted as they are). */
export type PackQuizStrings = {ask: (cue: string) => string; says: Record<QuizVerdict, (t: string) => string>};

// German pack only. The cue is the course's English gloss, so outside English the question says it is English.
const GERMAN_QUIZ: Record<CourseLocale, PackQuizStrings> = {
  English: {
    ask: cue => `How do you say "${cue}" in German?`,
    says: {
      right: t => `Right! ${t}`,
      case: t => `Right, but mind the capital letters: ${t}`,
      article: t => `Almost: German nouns go with their article: ${t}`,
      wrong: t => `Not quite. The course says: ${t}`,
    },
  },
  Spanish: {
    ask: cue => `¿Cómo se dice en alemán "${cue}" (en inglés, como en el curso)?`,
    says: {
      right: t => `¡Correcto! ${t}`,
      case: t => `Correcto, pero ojo con las mayúsculas: ${t}`,
      article: t => `Casi: en alemán los sustantivos van con su artículo: ${t}`,
      wrong: t => `No del todo. El curso dice: ${t}`,
    },
  },
  French: {
    ask: cue => `Comment dit-on en allemand « ${cue} » (en anglais, comme dans le cours) ?`,
    says: {
      right: t => `Juste ! ${t}`,
      case: t => `Juste, mais attention aux majuscules : ${t}`,
      article: t => `Presque : en allemand, les noms vont avec leur article : ${t}`,
      wrong: t => `Pas tout à fait. Le cours dit : ${t}`,
    },
  },
  Italian: {
    ask: cue => `Come si dice in tedesco "${cue}" (in inglese, come nel corso)?`,
    says: {
      right: t => `Giusto! ${t}`,
      case: t => `Giusto, ma attenzione alle maiuscole: ${t}`,
      article: t => `Quasi: in tedesco i nomi vanno con il loro articolo: ${t}`,
      wrong: t => `Non proprio. Il corso dice: ${t}`,
    },
  },
  Portuguese: {
    ask: cue => `Como se diz em alemão "${cue}" (em inglês, como no curso)?`,
    says: {
      right: t => `Certo! ${t}`,
      case: t => `Certo, mas atenção às maiúsculas: ${t}`,
      article: t => `Quase: em alemão os substantivos vão com o seu artigo: ${t}`,
      wrong: t => `Não exatamente. O curso diz: ${t}`,
    },
  },
};

export function germanQuizStrings(language: string | null | undefined): PackQuizStrings {
  return GERMAN_QUIZ[courseLocale(language)];
}

// French pilot pack only (internal, sideloaded; vocabulary only). Its quiz has no article rule; an accent error
// is its own verdict. The cue is the course's English gloss, as for German.
export type FrenchQuizStrings = {ask: (cue: string) => string; says: Record<FrenchQuizVerdict, (t: string) => string>};

const FRENCH_QUIZ: Record<CourseLocale, FrenchQuizStrings> = {
  English: {
    ask: cue => `How do you say "${cue}" in French?`,
    says: {
      right: t => `Right! ${t}`,
      case: t => `Right, but mind the capital letters: ${t}`,
      accent: t => `Almost: mind the accents: ${t}`,
      wrong: t => `Not quite. The course says: ${t}`,
    },
  },
  Spanish: {
    ask: cue => `¿Cómo se dice en francés "${cue}" (en inglés, como en el curso)?`,
    says: {
      right: t => `¡Correcto! ${t}`,
      case: t => `Correcto, pero ojo con las mayúsculas: ${t}`,
      accent: t => `Casi: ojo con los acentos: ${t}`,
      wrong: t => `No del todo. El curso dice: ${t}`,
    },
  },
  French: {
    ask: cue => `Comment dit-on en français « ${cue} » (en anglais, comme dans le cours) ?`,
    says: {
      right: t => `Juste ! ${t}`,
      case: t => `Juste, mais attention aux majuscules : ${t}`,
      accent: t => `Presque : attention aux accents : ${t}`,
      wrong: t => `Pas tout à fait. Le cours dit : ${t}`,
    },
  },
  Italian: {
    ask: cue => `Come si dice in francese "${cue}" (in inglese, come nel corso)?`,
    says: {
      right: t => `Giusto! ${t}`,
      case: t => `Giusto, ma attenzione alle maiuscole: ${t}`,
      accent: t => `Quasi: attenzione agli accenti: ${t}`,
      wrong: t => `Non proprio. Il corso dice: ${t}`,
    },
  },
  Portuguese: {
    ask: cue => `Como se diz em francês "${cue}" (em inglês, como no curso)?`,
    says: {
      right: t => `Certo! ${t}`,
      case: t => `Certo, mas atenção às maiúsculas: ${t}`,
      accent: t => `Quase: atenção aos acentos: ${t}`,
      wrong: t => `Não exatamente. O curso diz: ${t}`,
    },
  },
};

export function frenchQuizStrings(language: string | null | undefined): FrenchQuizStrings {
  return FRENCH_QUIZ[courseLocale(language)];
}

/** The app's French-pilot messages. Coverage is counted from the pack (packCoverage), never assumed. */
export type FrenchPilotStrings = {
  lessonStarted: (title: string) => string;
  quizEmpty: (title: string) => string;
  coverage: (c: PackCoverage) => string;
  /** chat with no French tutor setup: `then` is absentQuizOpen(...) or `practise` */
  chatUnavailable: (coverage: string, then: string) => string;
  practise: string;
  /** under a model reply in French practice */
  practiceAside: string;
};

const FRENCH_PILOT: Record<CourseLocale, FrenchPilotStrings> = {
  English: {
    lessonStarted: t => `Lesson: ${t}. Tap Quiz to practise this French chapter's words.`,
    quizEmpty: t => `${t} has no words to practise.`,
    coverage: c =>
      `French pilot pack: ${c.units} chapters, ${c.words} words, ${c.notes} grammar notes, ${c.entries} dictionary entries.`,
    chatUnavailable: (cov, then) =>
      `Open chat in French is not available in this pilot, and iBeto does not check French sentences. ${cov} ${then}`,
    practise: 'Meanwhile, open Course, start a chapter and tap Quiz to practise its words.',
    practiceAside: "French pilot: this reply is the AI model's own; it was not checked against a French course or dictionary.",
  },
  Spanish: {
    lessonStarted: t => `Lección: ${t}. Toca "Quiz" para practicar las palabras de este capítulo de francés.`,
    quizEmpty: t => `${t} no tiene palabras para practicar.`,
    coverage: c =>
      `Paquete piloto de francés: ${c.units} capítulos, ${c.words} palabras, ${c.notes} notas de gramática, ` +
      `${c.entries} entradas de diccionario.`,
    chatUnavailable: (cov, then) =>
      `El chat libre en francés no está disponible en este piloto, e iBeto no corrige frases en francés. ${cov} ${then}`,
    practise: 'Mientras tanto, abre "Course", empieza un capítulo y toca "Quiz" para practicar sus palabras.',
    practiceAside: 'Piloto de francés: esta respuesta es del modelo de IA; no se ha comprobado con un curso ni un diccionario de francés.',
  },
  French: {
    lessonStarted: t => `Leçon : ${t}. Touche « Quiz » pour pratiquer les mots de ce chapitre de français.`,
    quizEmpty: t => `${t} n'a pas de mots à pratiquer.`,
    coverage: c =>
      `Pack pilote de français : ${c.units} chapitres, ${c.words} mots, ${c.notes} notes de grammaire, ` +
      `${c.entries} entrées de dictionnaire.`,
    chatUnavailable: (cov, then) =>
      `La conversation libre en français n'est pas disponible dans ce pilote, et iBeto ne corrige pas les phrases en français. ${cov} ${then}`,
    practise: 'En attendant, ouvre « Course », commence un chapitre et touche « Quiz » pour pratiquer ses mots.',
    practiceAside: "Pilote de français : cette réponse vient du modèle d'IA ; elle n'a pas été vérifiée avec un cours ni un dictionnaire de français.",
  },
  Italian: {
    lessonStarted: t => `Lezione: ${t}. Tocca "Quiz" per esercitarti con le parole di questo capitolo di francese.`,
    quizEmpty: t => `${t} non ha parole da esercitare.`,
    coverage: c =>
      `Pacchetto pilota di francese: ${c.units} capitoli, ${c.words} parole, ${c.notes} note di grammatica, ` +
      `${c.entries} voci di dizionario.`,
    chatUnavailable: (cov, then) =>
      `La chat libera in francese non è disponibile in questo pilota, e iBeto non corregge frasi in francese. ${cov} ${then}`,
    practise: 'Intanto apri "Course", inizia un capitolo e tocca "Quiz" per esercitarti con le sue parole.',
    practiceAside: 'Pilota di francese: questa risposta è del modello di IA; non è stata verificata con un corso o un dizionario di francese.',
  },
  Portuguese: {
    lessonStarted: t => `Lição: ${t}. Toque em "Quiz" para praticar as palavras deste capítulo de francês.`,
    quizEmpty: t => `${t} não tem palavras para praticar.`,
    coverage: c =>
      `Pacote piloto de francês: ${c.units} capítulos, ${c.words} palavras, ${c.notes} notas de gramática, ` +
      `${c.entries} entradas de dicionário.`,
    chatUnavailable: (cov, then) =>
      `O chat livre em francês não está disponível neste piloto, e o iBeto não corrige frases em francês. ${cov} ${then}`,
    practise: 'Enquanto isso, abra "Course", comece um capítulo e toque em "Quiz" para praticar as palavras dele.',
    practiceAside: 'Piloto de francês: esta resposta é do modelo de IA; não foi verificada com um curso nem um dicionário de francês.',
  },
};

export function frenchPilotStrings(language: string | null | undefined): FrenchPilotStrings {
  return FRENCH_PILOT[courseLocale(language)];
}

/** Name of each course language in each reply language, and the notice after switching course. */
const TARGET_NAMES: Record<Target, Record<CourseLocale, string>> = {
  de: {English: 'German', Spanish: 'alemán', French: 'allemand', Italian: 'tedesco', Portuguese: 'alemão'},
  fr: {English: 'French', Spanish: 'francés', French: 'français', Italian: 'francese', Portuguese: 'francês'},
};
const SWITCHED: Record<CourseLocale, (name: string) => string> = {
  English: n => `Course language: ${n}.`,
  Spanish: n => `Idioma del curso: ${n}.`,
  French: n => `Langue du cours : ${n}.`,
  Italian: n => `Lingua del corso: ${n}.`,
  Portuguese: n => `Idioma do curso: ${n}.`,
};

export function targetName(target: Target, language: string | null | undefined): string {
  return TARGET_NAMES[target][courseLocale(language)];
}

export function targetSwitched(target: Target, language: string | null | undefined): string {
  return SWITCHED[courseLocale(language)](targetName(target, language));
}
