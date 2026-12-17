// The app's own (code-written) course and quiz messages, in the learner's reply language (settings.ts
// REPLY_LANGUAGES). Only the app's wording is translated: course titles, the pack's target words and the
// course's original cues are source data and are quoted as they are. Button names (Lessons, Quiz) stay as the
// UI shows them. An unknown language falls back to English, the strings the app has always written.
//
// Two tables, deliberately apart:
// - COURSE: messages about lessons, quizzes and the model's absence; they say nothing about the target language.
// - GERMAN_QUIZ: the German pack's quiz wording. Its question names German, its 'article' feedback states a
//   German rule and its cues are the course's English glosses. A future pack brings its own table with its own
//   rules; nothing here is meant as universal.
import type {AnyQuizVerdict, FrenchQuizVerdict, PackCoverage, QuizVerdict, Target} from './pack';
import {course} from './courses';

/** A title closed as a sentence: no second stop after "Bonjour!" or "Ça va?". */
const dot = (t: string) => (/[.!?…]$/u.test(t.trim()) ? t.trim() : `${t}.`);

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
    lessonStarted: t => `Lesson: ${dot(t)} First its words, then we practise them here. Ask me anything along the way.`,
    lessonLeft: t => `You left ${dot(t)} Tap the course name at the top to pick a chapter.`,
    quizEmpty: t => `${t} has no words to practise. Its grammar notes are in Chapters (tap the course name at the top).`,
    quizStart: (t, ask) => `Quiz on ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz over: ${r} of ${d} right.`,
    lastWord: 'That was the last word.',
    modelAbsent: then => `The AI tutor is not ready, so I can't answer that yet (see the status above). ${then}`,
    absentQuizOpen: ask => `Your quiz word is still open: ${ask}`,
    absentCourse: 'Meanwhile, tap the course name at the top for the chapters, their grammar notes and practice.',
    absentNoPack: 'Meanwhile, get the language pack above for the course.',
  },
  Spanish: {
    lessonStarted: t =>
      `Lección: ${dot(t)} Primero sus palabras, luego las practicamos aquí. Pregúntame lo que quieras mientras tanto.`,
    lessonLeft: t => `Has salido de ${dot(t)} Toca el nombre del curso arriba para elegir un capítulo.`,
    quizEmpty: t => `${t} no tiene palabras para practicar. Sus notas de gramática están en "Chapters" (toca el nombre del curso arriba).`,
    quizStart: (t, ask) => `Quiz sobre ${t}. ${ask}`,
    quizStop: (r, d) => `Fin del quiz: ${r} de ${d} respuestas correctas.`,
    lastWord: 'Esa era la última palabra.',
    modelAbsent: then =>
      `El tutor de IA aún no está listo, así que todavía no puedo responder a eso (mira el estado arriba). ${then}`,
    absentQuizOpen: ask => `Tu palabra del quiz sigue pendiente: ${ask}`,
    absentCourse: 'Mientras tanto, toca el nombre del curso arriba para ver los capítulos, sus notas de gramática y la práctica.',
    absentNoPack: 'Mientras tanto, descarga arriba el paquete de idioma para tener el curso.',
  },
  French: {
    lessonStarted: t =>
      `Leçon : ${dot(t)} D'abord ses mots, puis on les pratique ici. Pose-moi tes questions quand tu veux.`,
    lessonLeft: t => `Tu as quitté ${dot(t)} Touche le nom du cours en haut pour choisir un chapitre.`,
    quizEmpty: t => `${t} n'a pas de mots à pratiquer. Ses notes de grammaire sont dans « Chapters » (touche le nom du cours en haut).`,
    quizStart: (t, ask) => `Quiz sur ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz terminé : ${r} bonnes réponses sur ${d}.`,
    lastWord: "C'était le dernier mot.",
    modelAbsent: then =>
      `Le tuteur IA n'est pas encore prêt, je ne peux donc pas encore répondre (voir l'état ci-dessus). ${then}`,
    absentQuizOpen: ask => `Ton mot du quiz attend toujours ta réponse : ${ask}`,
    absentCourse: 'En attendant, touche le nom du cours en haut pour les chapitres, leurs notes de grammaire et les exercices.',
    absentNoPack: 'En attendant, télécharge le pack de langue ci-dessus pour avoir le cours.',
  },
  Italian: {
    lessonStarted: t =>
      `Lezione: ${dot(t)} Prima le sue parole, poi le esercitiamo qui. Chiedimi pure quello che vuoi.`,
    lessonLeft: t => `Hai lasciato ${dot(t)} Tocca il nome del corso in alto per scegliere un capitolo.`,
    quizEmpty: t => `${t} non ha parole da esercitare. Le sue note di grammatica sono in "Chapters" (tocca il nome del corso in alto).`,
    quizStart: (t, ask) => `Quiz su ${t}. ${ask}`,
    quizStop: (r, d) => `Quiz finito: ${r} risposte giuste su ${d}.`,
    lastWord: "Era l'ultima parola.",
    modelAbsent: then =>
      `Il tutor IA non è ancora pronto, quindi non posso ancora rispondere (vedi lo stato qui sopra). ${then}`,
    absentQuizOpen: ask => `La parola del quiz aspetta ancora la tua risposta: ${ask}`,
    absentCourse: 'Intanto tocca il nome del corso in alto per i capitoli, le loro note di grammatica e gli esercizi.',
    absentNoPack: 'Intanto scarica qui sopra il pacchetto della lingua per avere il corso.',
  },
  Portuguese: {
    lessonStarted: t =>
      `Lição: ${dot(t)} Primeiro as palavras, depois praticamos aqui. Pergunte o que quiser pelo caminho.`,
    lessonLeft: t => `Você saiu de ${dot(t)} Toque no nome do curso no topo para escolher um capítulo.`,
    quizEmpty: t => `${t} não tem palavras para praticar. As notas de gramática estão em "Chapters" (toque no nome do curso no topo).`,
    quizStart: (t, ask) => `Quiz sobre ${t}. ${ask}`,
    quizStop: (r, d) => `Fim do quiz: ${r} de ${d} respostas certas.`,
    lastWord: 'Essa foi a última palavra.',
    modelAbsent: then =>
      `O tutor de IA ainda não está pronto, então ainda não posso responder a isso (veja o estado acima). ${then}`,
    absentQuizOpen: ask => `A palavra do quiz ainda espera a sua resposta: ${ask}`,
    absentCourse: 'Enquanto isso, toque no nome do curso no topo para ver os capítulos, as notas de gramática e a prática.',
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

// French course pack only. Its quiz has no article rule; an accent error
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

/** The app's French-course messages. Coverage is counted from the pack (packCoverage), never assumed. */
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
    lessonStarted: t => `Chapter: ${dot(t)} First its words, then we practise them here. Its lesson steps are in the class screen (tap the course name at the top).`,
    quizEmpty: t => `${t} has no words to practise.`,
    coverage: c =>
      `French course: ${c.units} chapters, ${c.words} words, ${c.notes} grammar notes, ${c.entries} dictionary entries.`,
    chatUnavailable: (cov, then) =>
      `Open chat in French is not available yet, and Beto does not check free French sentences. ${cov} ${then}`,
    practise: 'Meanwhile, tap the course name at the top, open Chapters and start one: its practice and exercises are checked by the app.',
    practiceAside: "French: this reply is the AI model's own; it was not checked against the French course or a dictionary.",
  },
  Spanish: {
    lessonStarted: t => `Capítulo: ${dot(t)} Primero sus palabras, luego las practicamos aquí. Sus pasos de lección están en la pantalla de la clase (toca el nombre del curso arriba).`,
    quizEmpty: t => `${t} no tiene palabras para practicar.`,
    coverage: c =>
      `Curso de francés: ${c.units} capítulos, ${c.words} palabras, ${c.notes} notas de gramática, ` +
      `${c.entries} entradas de diccionario.`,
    chatUnavailable: (cov, then) =>
      `El chat libre en francés aún no está disponible, y Beto no corrige frases libres en francés. ${cov} ${then}`,
    practise: 'Mientras tanto, toca el nombre del curso arriba, abre "Chapters" y empieza uno: su práctica y ejercicios los corrige la app.',
    practiceAside: 'Francés: esta respuesta es del modelo de IA; no se ha comprobado con el curso de francés ni con un diccionario.',
  },
  French: {
    lessonStarted: t => `Chapitre : ${dot(t)} D'abord ses mots, puis on les pratique ici. Ses étapes de leçon sont dans l'écran de la classe (touche le nom du cours en haut).`,
    quizEmpty: t => `${t} n'a pas de mots à pratiquer.`,
    coverage: c =>
      `Cours de français : ${c.units} chapitres, ${c.words} mots, ${c.notes} notes de grammaire, ` +
      `${c.entries} entrées de dictionnaire.`,
    chatUnavailable: (cov, then) =>
      `La conversation libre en français n'est pas encore disponible, et Beto ne corrige pas les phrases libres en français. ${cov} ${then}`,
    practise: 'En attendant, touche le nom du cours en haut, ouvre « Chapters » et commence-en un : ses exercices sont corrigés par l\'app.',
    practiceAside: "Français : cette réponse vient du modèle d'IA ; elle n'a pas été vérifiée avec le cours de français ni un dictionnaire.",
  },
  Italian: {
    lessonStarted: t => `Capitolo: ${dot(t)} Prima le sue parole, poi le esercitiamo qui. I passi della lezione sono nella schermata della classe (tocca il nome del corso in alto).`,
    quizEmpty: t => `${t} non ha parole da esercitare.`,
    coverage: c =>
      `Corso di francese: ${c.units} capitoli, ${c.words} parole, ${c.notes} note di grammatica, ` +
      `${c.entries} voci di dizionario.`,
    chatUnavailable: (cov, then) =>
      `La chat libera in francese non è ancora disponibile, e Beto non corregge frasi libere in francese. ${cov} ${then}`,
    practise: 'Intanto tocca il nome del corso in alto, apri "Chapters" e iniziane uno: i suoi esercizi sono corretti dall\'app.',
    practiceAside: 'Francese: questa risposta è del modello di IA; non è stata verificata con il corso di francese né con un dizionario.',
  },
  Portuguese: {
    lessonStarted: t => `Capítulo: ${dot(t)} Primeiro as palavras, depois praticamos aqui. Os passos da lição estão na tela da turma (toque no nome do curso no topo).`,
    quizEmpty: t => `${t} não tem palavras para praticar.`,
    coverage: c =>
      `Curso de francês: ${c.units} capítulos, ${c.words} palavras, ${c.notes} notas de gramática, ` +
      `${c.entries} entradas de dicionário.`,
    chatUnavailable: (cov, then) =>
      `O chat livre em francês ainda não está disponível, e o Beto não corrige frases livres em francês. ${cov} ${then}`,
    practise: 'Enquanto isso, toque no nome do curso no topo, abra "Chapters" e comece um: a prática e os exercícios são corrigidos pelo app.',
    practiceAside: 'Francês: esta resposta é do modelo de IA; não foi verificada com o curso de francês nem com um dicionário.',
  },
};

export function frenchPilotStrings(language: string | null | undefined): FrenchPilotStrings {
  return FRENCH_PILOT[courseLocale(language)];
}

/** The notice after switching course; each course's name in each reply language is in the registry. */
const SWITCHED: Record<CourseLocale, (name: string) => string> = {
  English: n => `Course language: ${n}.`,
  Spanish: n => `Idioma del curso: ${n}.`,
  French: n => `Langue du cours : ${n}.`,
  Italian: n => `Lingua del corso: ${n}.`,
  Portuguese: n => `Idioma do curso: ${n}.`,
};

export function targetName(target: Target, language: string | null | undefined): string {
  return course(target).names[courseLocale(language)];
}

export function targetSwitched(target: Target, language: string | null | undefined): string {
  return SWITCHED[courseLocale(language)](targetName(target, language));
}

// Any other course (e.g. the Japanese preview): the course's name comes from the registry, in the reply language.
// Its quiz verdicts are its checker's (quizChecker): script, small kana and voicing say why an answer is refused.
export type OtherCourseStrings = {
  lessonStarted: (title: string) => string;
  quizEmpty: (title: string) => string;
  coverage: (c: PackCoverage, name: string, preview: boolean) => string;
  chatUnavailable: (name: string, coverage: string, then: string) => string;
  practise: string;
  ask: (cue: string, name: string) => string;
  says: Record<AnyQuizVerdict, (t: string) => string>;
};

const OTHER: Record<CourseLocale, OtherCourseStrings> = {
  English: {
    lessonStarted: t => `Chapter: ${dot(t)} First its words, then we practise them here. Its lesson steps are in the class screen (tap the course name at the top).`,
    quizEmpty: t => `${t} has no words to practise.`,
    coverage: (c, n, p) => `${n[0].toUpperCase()}${n.slice(1)} course${p ? ' (preview)' : ''}: ${c.units} chapter(s), ${c.words} words, ${c.notes} readings.`,
    chatUnavailable: (n, cov, then) => `Open chat in ${n} is not available: Beto has not verified a model for it. ${cov} ${then}`,
    practise: 'Meanwhile, tap the course name at the top, open Chapters and start one: its practice and exercises are checked by the app.',
    ask: (cue, n) => `How do you write "${cue}" in ${n}?`,
    says: {
      right: t => `Right! ${t}`,
      case: t => `Right, but mind the capital letters: ${t}`,
      accent: t => `Almost: mind the accents: ${t}`,
      article: t => `Almost: mind the article: ${t}`,
      script: t => `Not accepted: write it in the script asked for: ${t}`,
      small: t => `Not accepted: mind the small letters (っ ゃ ゅ ょ): ${t}`,
      voicing: t => `Not accepted: mind the voicing marks (゛ ゜): ${t}`,
      wrong: t => `Not quite. The course says: ${t}`,
    },
  },
  Spanish: {
    lessonStarted: t => `Capítulo: ${dot(t)} Primero sus palabras, luego las practicamos aquí. Sus pasos de lección están en la pantalla de la clase (toca el nombre del curso arriba).`,
    quizEmpty: t => `${t} no tiene palabras para practicar.`,
    coverage: (c, n, p) => `Curso de ${n}${p ? ' (versión preliminar)' : ''}: ${c.units} capítulo(s), ${c.words} palabras, ${c.notes} lecturas.`,
    chatUnavailable: (n, cov, then) => `El chat libre en ${n} no está disponible: Beto no ha verificado un modelo para ello. ${cov} ${then}`,
    practise: 'Mientras tanto, toca el nombre del curso arriba, abre "Chapters" y empieza uno: su práctica y ejercicios los corrige la app.',
    ask: (cue, n) => `¿Cómo se escribe "${cue}" en ${n}?`,
    says: {
      right: t => `¡Correcto! ${t}`,
      case: t => `Correcto, pero ojo con las mayúsculas: ${t}`,
      accent: t => `Casi: ojo con los acentos: ${t}`,
      article: t => `Casi: ojo con el artículo: ${t}`,
      script: t => `No aceptado: escríbelo en la escritura pedida: ${t}`,
      small: t => `No aceptado: ojo con las letras pequeñas (っ ゃ ゅ ょ): ${t}`,
      voicing: t => `No aceptado: ojo con las marcas de sonorización (゛ ゜): ${t}`,
      wrong: t => `No del todo. El curso dice: ${t}`,
    },
  },
  French: {
    lessonStarted: t => `Chapitre : ${dot(t)} D'abord ses mots, puis on les pratique ici. Ses étapes de leçon sont dans l'écran de la classe (touche le nom du cours en haut).`,
    quizEmpty: t => `${t} n'a pas de mots à pratiquer.`,
    coverage: (c, n, p) => `Cours de ${n}${p ? ' (aperçu)' : ''} : ${c.units} chapitre(s), ${c.words} mots, ${c.notes} lectures.`,
    chatUnavailable: (n, cov, then) => `La conversation libre en ${n} n'est pas disponible : Beto n'a pas vérifié de modèle pour cela. ${cov} ${then}`,
    practise: "En attendant, touche le nom du cours en haut, ouvre « Chapters » et commence-en un : ses exercices sont corrigés par l'app.",
    ask: (cue, n) => `Comment écrit-on « ${cue} » en ${n} ?`,
    says: {
      right: t => `Juste ! ${t}`,
      case: t => `Juste, mais attention aux majuscules : ${t}`,
      accent: t => `Presque : attention aux accents : ${t}`,
      article: t => `Presque : attention à l'article : ${t}`,
      script: t => `Non accepté : écris-le dans l'écriture demandée : ${t}`,
      small: t => `Non accepté : attention aux petits caractères (っ ゃ ゅ ょ) : ${t}`,
      voicing: t => `Non accepté : attention aux signes de voisement (゛ ゜) : ${t}`,
      wrong: t => `Pas tout à fait. Le cours dit : ${t}`,
    },
  },
  Italian: {
    lessonStarted: t => `Capitolo: ${dot(t)} Prima le sue parole, poi le esercitiamo qui. I passi della lezione sono nella schermata della classe (tocca il nome del corso in alto).`,
    quizEmpty: t => `${t} non ha parole da esercitare.`,
    coverage: (c, n, p) => `Corso di ${n}${p ? ' (anteprima)' : ''}: ${c.units} capitolo/i, ${c.words} parole, ${c.notes} letture.`,
    chatUnavailable: (n, cov, then) => `La chat libera in ${n} non è disponibile: Beto non ha verificato un modello per questo. ${cov} ${then}`,
    practise: "Intanto tocca il nome del corso in alto, apri \"Chapters\" e iniziane uno: i suoi esercizi sono corretti dall'app.",
    ask: (cue, n) => `Come si scrive "${cue}" in ${n}?`,
    says: {
      right: t => `Giusto! ${t}`,
      case: t => `Giusto, ma attenzione alle maiuscole: ${t}`,
      accent: t => `Quasi: attenzione agli accenti: ${t}`,
      article: t => `Quasi: attenzione all'articolo: ${t}`,
      script: t => `Non accettato: scrivilo nella scrittura richiesta: ${t}`,
      small: t => `Non accettato: attenzione ai caratteri piccoli (っ ゃ ゅ ょ): ${t}`,
      voicing: t => `Non accettato: attenzione ai segni di sonorizzazione (゛ ゜): ${t}`,
      wrong: t => `Non proprio. Il corso dice: ${t}`,
    },
  },
  Portuguese: {
    lessonStarted: t => `Capítulo: ${dot(t)} Primeiro as palavras, depois praticamos aqui. Os passos da lição estão na tela da turma (toque no nome do curso no topo).`,
    quizEmpty: t => `${t} não tem palavras para praticar.`,
    coverage: (c, n, p) => `Curso de ${n}${p ? ' (prévia)' : ''}: ${c.units} capítulo(s), ${c.words} palavras, ${c.notes} leituras.`,
    chatUnavailable: (n, cov, then) => `O chat livre em ${n} não está disponível: o Beto não verificou um modelo para isso. ${cov} ${then}`,
    practise: 'Enquanto isso, toque no nome do curso no topo, abra "Chapters" e comece um: a prática e os exercícios são corrigidos pelo app.',
    ask: (cue, n) => `Como se escreve "${cue}" em ${n}?`,
    says: {
      right: t => `Certo! ${t}`,
      case: t => `Certo, mas atenção às maiúsculas: ${t}`,
      accent: t => `Quase: atenção aos acentos: ${t}`,
      article: t => `Quase: atenção ao artigo: ${t}`,
      script: t => `Não aceito: escreva na escrita pedida: ${t}`,
      small: t => `Não aceito: atenção às letras pequenas (っ ゃ ゅ ょ): ${t}`,
      voicing: t => `Não aceito: atenção às marcas de sonorização (゛ ゜): ${t}`,
      wrong: t => `Não exatamente. O curso diz: ${t}`,
    },
  },
};

export function otherCourseStrings(language: string | null | undefined): OtherCourseStrings {
  return OTHER[courseLocale(language)];
}

/** The app's answer to a question about a chapter (src/chapterAsk.ts). Titles, words and glosses are the pack's. */
export type ChapterCard = {
  title: string;
  level: string;
  topics: string[];
  grammar: string[];
  words: [string, string][];
  total: number;
  /** the chapter is the one open in the chat */
  open: boolean;
};
export type ChapterStrings = {
  card: (c: ChapterCard) => string;
  /** the course's chapters, for "which lessons are there?" */
  list: (name: string, titles: string[]) => string;
  /** chapter `n` was asked for and the course has no such chapter */
  none: (n: number, name: string, titles: string[]) => string;
};

const lines = (xs: string[]) => xs.map(x => `• ${x}`).join('\n');
const pairs = (ws: [string, string][]) => lines(ws.map(([t, g]) => `${t} — ${g}`));
const part = (label: string, xs: string[]) => (xs.length ? `\n${label}: ${dot(xs.join('; '))}` : '');

const CHAPTER: Record<CourseLocale, ChapterStrings> = {
  English: {
    card: c =>
      `${c.title} · ${c.level}` + part('Topics', c.topics) + part('Grammar', c.grammar) +
      (c.words.length ? `\n\nFirst words:\n${pairs(c.words)}\n\n${c.total} words in this chapter.` : '') +
      (c.open ? ' It is open now: tap Quiz to practise its words.' : ' Tap "Start this chapter" to begin.'),
    list: (n, ts) => `The ${n} course has ${ts.length} chapter(s):\n${lines(ts)}\n\nAsk me about one, e.g. "the first lesson".`,
    none: (k, n, ts) => `The ${n} course has no chapter ${k}. Its chapters:\n${lines(ts)}`,
  },
  Spanish: {
    card: c =>
      `${c.title} · ${c.level}` + part('Temas', c.topics) + part('Gramática', c.grammar) +
      (c.words.length ? `\n\nPrimeras palabras:\n${pairs(c.words)}\n\n${c.total} palabras en este capítulo.` : '') +
      (c.open ? ' Ya está abierto: toca "Quiz" para practicar sus palabras.' : ' Toca "Start this chapter" para empezar.'),
    list: (n, ts) => `El curso de ${n} tiene ${ts.length} capítulo(s):\n${lines(ts)}\n\nPregúntame por uno, p. ej. "la primera lección".`,
    none: (k, n, ts) => `El curso de ${n} no tiene capítulo ${k}. Sus capítulos:\n${lines(ts)}`,
  },
  French: {
    card: c =>
      `${c.title} · ${c.level}` + part('Thèmes', c.topics) + part('Grammaire', c.grammar) +
      (c.words.length ? `\n\nPremiers mots :\n${pairs(c.words)}\n\n${c.total} mots dans ce chapitre.` : '') +
      (c.open ? ' Il est ouvert : touche « Quiz » pour pratiquer ses mots.' : ' Touche « Start this chapter » pour commencer.'),
    list: (n, ts) => `Le cours de ${n} a ${ts.length} chapitre(s) :\n${lines(ts)}\n\nDemande-moi l'un d'eux, p. ex. « la première leçon ».`,
    none: (k, n, ts) => `Le cours de ${n} n'a pas de chapitre ${k}. Ses chapitres :\n${lines(ts)}`,
  },
  Italian: {
    card: c =>
      `${c.title} · ${c.level}` + part('Temi', c.topics) + part('Grammatica', c.grammar) +
      (c.words.length ? `\n\nPrime parole:\n${pairs(c.words)}\n\n${c.total} parole in questo capitolo.` : '') +
      (c.open ? ' È già aperto: tocca "Quiz" per esercitarti con le sue parole.' : ' Tocca "Start this chapter" per iniziare.'),
    list: (n, ts) => `Il corso di ${n} ha ${ts.length} capitolo/i:\n${lines(ts)}\n\nChiedimi di uno, ad es. "la prima lezione".`,
    none: (k, n, ts) => `Il corso di ${n} non ha il capitolo ${k}. I suoi capitoli:\n${lines(ts)}`,
  },
  Portuguese: {
    card: c =>
      `${c.title} · ${c.level}` + part('Temas', c.topics) + part('Gramática', c.grammar) +
      (c.words.length ? `\n\nPrimeiras palavras:\n${pairs(c.words)}\n\n${c.total} palavras neste capítulo.` : '') +
      (c.open ? ' Já está aberto: toque em "Quiz" para praticar as palavras.' : ' Toque em "Start this chapter" para começar.'),
    list: (n, ts) => `O curso de ${n} tem ${ts.length} capítulo(s):\n${lines(ts)}\n\nPergunte-me sobre um, p. ex. "a primeira lição".`,
    none: (k, n, ts) => `O curso de ${n} não tem o capítulo ${k}. Os capítulos:\n${lines(ts)}`,
  },
};

export function chapterStrings(language: string | null | undefined): ChapterStrings {
  return CHAPTER[courseLocale(language)];
}

/** Beto-led practice (src/practice.ts): the round's own words. Verdict feedback is each course's quiz wording
 * (germanQuizStrings / frenchQuizStrings / otherCourseStrings .says); the shown phrase and gloss are the pack's. */
export type PracticeStrings = {
  start: (title: string) => string;
  /** a missed item: it is asked again later in the round */
  back: string;
  next: string;
  done: (right: number, done: number) => string;
  /** the chapter's first grammar note: its title and a short excerpt */
  note: (title: string, excerpt: string) => string;
  /** then the chapter's word quiz starts by itself */
  quizNext: string;
  /** after a question mid-round: the open item again */
  resume: (ask: string) => string;
  stop: (right: number, done: number) => string;
  /** the learner's letters and the course's, shown above the feedback */
  yours: string;
  course: string;
};

const PRACTICE: Record<CourseLocale, PracticeStrings> = {
  English: {
    start: t => `Let's practise the words of ${dot(t)} Fill in the gap; I check every letter. Ask me anything along the way.`,
    back: 'This one comes back later.',
    next: 'Next:',
    done: (r, d) => `Round over: ${r} of ${d} right.`,
    note: (t, x) => `Now a little grammar from the chapter: ${t}.\n\n${x}\n\nThe whole note is in Chapters (tap the course name at the top).`,
    quizNext: 'Now without gaps: write each word from its meaning.',
    resume: ask => `Back to the practice: ${ask}`,
    stop: (r, d) => `Practice stopped: ${r} of ${d} right.`,
    yours: 'You',
    course: 'Course',
  },
  Spanish: {
    start: t => `Practiquemos las palabras de ${dot(t)} Completa el hueco; reviso cada letra. Pregúntame lo que quieras mientras tanto.`,
    back: 'Esta vuelve más tarde.',
    next: 'Siguiente:',
    done: (r, d) => `Ronda terminada: ${r} de ${d} correctas.`,
    note: (t, x) => `Ahora un poco de gramática del capítulo: ${t}.\n\n${x}\n\nLa nota completa está en "Chapters" (toca el nombre del curso arriba).`,
    quizNext: 'Ahora sin huecos: escribe cada palabra a partir de su significado.',
    resume: ask => `Volvamos a la práctica: ${ask}`,
    stop: (r, d) => `Práctica detenida: ${r} de ${d} correctas.`,
    yours: 'Tú',
    course: 'Curso',
  },
  French: {
    start: t => `Pratiquons les mots de ${dot(t)} Complète le trou ; je vérifie chaque lettre. Pose-moi tes questions quand tu veux.`,
    back: 'Celui-ci reviendra plus tard.',
    next: 'Suivant :',
    done: (r, d) => `Série terminée : ${r} sur ${d} justes.`,
    note: (t, x) => `Maintenant un peu de grammaire du chapitre : ${t}.\n\n${x}\n\nLa note complète est dans « Chapters » (touche le nom du cours en haut).`,
    quizNext: 'Maintenant sans trous : écris chaque mot à partir de son sens.',
    resume: ask => `Revenons à l'exercice : ${ask}`,
    stop: (r, d) => `Exercice arrêté : ${r} sur ${d} justes.`,
    yours: 'Toi',
    course: 'Cours',
  },
  Italian: {
    start: t => `Esercitiamoci con le parole di ${dot(t)} Completa lo spazio; controllo ogni lettera. Chiedimi pure quello che vuoi.`,
    back: 'Questa torna più tardi.',
    next: 'Prossima:',
    done: (r, d) => `Giro finito: ${r} su ${d} giuste.`,
    note: (t, x) => `Ora un po' di grammatica del capitolo: ${t}.\n\n${x}\n\nLa nota completa è in "Chapters" (tocca il nome del corso in alto).`,
    quizNext: 'Ora senza spazi: scrivi ogni parola a partire dal suo significato.',
    resume: ask => `Torniamo all'esercizio: ${ask}`,
    stop: (r, d) => `Esercizio interrotto: ${r} su ${d} giuste.`,
    yours: 'Tu',
    course: 'Corso',
  },
  Portuguese: {
    start: t => `Vamos praticar as palavras de ${dot(t)} Preencha a lacuna; eu verifico cada letra. Pergunte o que quiser pelo caminho.`,
    back: 'Esta volta mais tarde.',
    next: 'Próxima:',
    done: (r, d) => `Rodada terminada: ${r} de ${d} certas.`,
    note: (t, x) => `Agora um pouco de gramática do capítulo: ${t}.\n\n${x}\n\nA nota completa está em "Chapters" (toque no nome do curso no topo).`,
    quizNext: 'Agora sem lacunas: escreva cada palavra a partir do seu significado.',
    resume: ask => `De volta à prática: ${ask}`,
    stop: (r, d) => `Prática interrompida: ${r} de ${d} certas.`,
    yours: 'Você',
    course: 'Curso',
  },
};

export function practiceStrings(language: string | null | undefined): PracticeStrings {
  return PRACTICE[courseLocale(language)];
}

/** "How do I say X?" answered from the course (src/howSay.ts). Forms, glosses and chapter titles are the pack's. */
export type SayStrings = {
  /** exact: the course's gloss matches; else the closest the course has */
  head: (name: string, exact: boolean) => string;
  chapters: (titles: string[]) => string;
};

const SAY: Record<CourseLocale, SayStrings> = {
  English: {
    head: (n, e) => (e ? `In ${n}, from the course:` : `The closest the ${n} course has:`),
    chapters: ts => `${ts.length > 1 ? 'Chapters' : 'Chapter'}: ${ts.join('; ')}`,
  },
  Spanish: {
    head: (n, e) => (e ? `En ${n}, según el curso:` : `Lo más parecido que tiene el curso de ${n}:`),
    chapters: ts => `${ts.length > 1 ? 'Capítulos' : 'Capítulo'}: ${ts.join('; ')}`,
  },
  French: {
    head: (n, e) => (e ? `En ${n}, d'après le cours :` : `Le plus proche dans le cours de ${n} :`),
    chapters: ts => `${ts.length > 1 ? 'Chapitres' : 'Chapitre'} : ${ts.join('; ')}`,
  },
  Italian: {
    head: (n, e) => (e ? `In ${n}, dal corso:` : `La cosa più vicina nel corso di ${n}:`),
    chapters: ts => `${ts.length > 1 ? 'Capitoli' : 'Capitolo'}: ${ts.join('; ')}`,
  },
  Portuguese: {
    head: (n, e) => (e ? `Em ${n}, segundo o curso:` : `O mais próximo no curso de ${n}:`),
    chapters: ts => `${ts.length > 1 ? 'Capítulos' : 'Capítulo'}: ${ts.join('; ')}`,
  },
};

export function sayStrings(language: string | null | undefined): SayStrings {
  return SAY[courseLocale(language)];
}
