# Spanish Level 1: source check and importer plan (2026-12-19)

Task: pick the open source for the Spanish Level 1 course (stable-version plan, user 2026-12-19). One pack for the
target language (content in Spanish, usable by any reply language), like Français interactif for French. No course
code in this step. Evidence (pages and PDFs as fetched today) is kept in `~/ibeto-data/scratch/es_src/`. It is not
committed. The importer will pin its inputs by SHA-256, as the French importer does.

## Licence check (each on the publisher's own page)

| Candidate | Publisher's statement | Verdict |
|---|---|---|
| *Trayectos* (Zapata, COERLL / Texas A&M), 2 vols, 2023 PDFs | Site footer on every page: `rel="license"` CC BY-SA 4.0 (trayectosoer.org home, online module pages, Práctica individual pages). Vol. 1 PDF p. iii: "This work and its ancillary materials are licensed under a Creative Commons Attribution-ShareAlike 4.0 International License" | ✅ **chosen** |
| *Semillas: Elementary Spanish I* (Olivares, jones, Klevar, Zimotti; U. Iowa Pressbooks, 2024) | Every page footer: CC BY 4.0 "except where otherwise noted". The intro says "Creative Commons license CC BY". Copyright page: "The content of this textbook (including images and videos) has been created under a CC BY 4.0 license" (adapted items: a CC BY YouTube video, Wikipedia text) | ✅ allowed; registered as a vocabulary companion, not used in batch 1 |
| *Spanish Grammar in Context* (Bullock, Toribio; COERLL) | Site footer: CC BY-NC-SA 4.0 (grammar.spanishintexas.org). COERLL catalogue agrees: CC-BY-NC-SA. **SOURCES.md had it as CC BY-SA; that was wrong** | ❌ NC |
| *Spanish Proficiency Exercises* (Kelm; COERLL) | No licence statement on laits.utexas.edu/spe/. Only COERLL's catalogue says CC-BY | ⚠️ unverified; also a video collection by topic, not a sequential course |
| COERLL catalogue, other Spanish items | *¡Así me expreso!*, *Estamos aquí!*, *SpinTX* CC-BY-NC-SA; *Spanish Proficiency Training* CC-BY-NC-ND; *Intro to Oral Proficiency Levels* CC-BY-NC; *Hecho en Texas* CC-BY-SA (heritage learners); *Recorridos* CC-BY (Don Quijote, upper level); *¡Listos!* CC-BY (heritage, grades 6-12) | NC/ND excluded; the open ones are not beginner L2 courses |
| *Libro Libre* (Huebener / LOUIS) | Open Textbook Library record: CC BY-NC-SA 4.0 | ❌ NC |
| *¡Chévere! Introductory Spanish I/II* (SUNY Oneonta), *Spanish Language Textbook* (U. West Georgia), *Hola a Todos*, *Tarea Libre* | CC BY per catalogue listings only (ASCCC OERI, search results). The Lumen version of the SUNY book is listed as "licenses vary" | ⚠️ not checked on the publisher page; not needed |

## What Trayectos Volume 1 offers a beginner (checked in the PDF and online version)

- **Order.** Vol. 1 *Mi vida en la universidad*, 230 pp.: Módulo introductorio *Interacciones* (p. 1-37), Módulo 1
  *Somos estudiantes universitarios* (38-90), Módulo 2 *Mi familia* (91-144), Módulo 3 *Mi hogar* (145-200). Each
  module has, in order: Objetivos, Introducción comunicativa (dialogues), Hablemos más (vocabulary), Hablemos de
  gramática (×2), Y después… (use, form, culture), Más comunicación (functional language: numbers, time, nationalities,
  chores, *tener* expressions), Hablemos de cultura, Trayectos hispanos, Para terminar (Cartelera, Lectura,
  ¡Conversemos!, Proyecto digital), Antes de partir. Grammar in Vol. 1: subject pronouns + *ser*, *hay*, question words,
  alphabet; gender/number/articles, present *-ar*; possession + adjectives, present *-er/-ir*; *gustar*, irregular *yo*
  forms, *tener* expressions. Vol. 2 (219 pp.) has *ir a*, reflexives, comparatives, stem-changing verbs, *estar* +
  progressive, and the preterite. That is Level 2.
- **Vocabulary lists.** These are Spanish–English tables in Hablemos más and Más comunicación (e.g. *Saludamos* p. 5-6: about 35 rows
  with register notes "(informal)/(formal)"). There is no end-of-module glossary.
- **Grammar notes.** Written English prose with Spanish examples, in the PDF text layer. The online grammar pages link to
  *Spanish Grammar in Context* (NC), and those links must not be followed into the pack.
- **Dialogues and recordings.** The book prints "Audio link: bit.ly/AudioNNTrayectos". Each link resolves to the online module page
  (`trayectosoer.org/v1/modN/<section>/`), and that page plays the publisher's MP3s
  (`trayectos.coerll.utexas.edu/wp-content/uploads/Trayectos_Mod0_Audio0.1.1-1.mp3`, audio/mpeg, fetches fine).
  Vol. 1 has 21 audio links: the dialogues of Introducción comunicativa and the vocabulary tables.
- **Exercises with answers.** In-book *¡Manos a la obra!* tasks are communicative pair work with no key, so they are not
  usable as checked items. *Práctica individual* (Vol. 1 only; about 29 bit.ly links) are publisher-keyed H5P sets on
  `trayectos.coerll.utexas.edu/?p=NNNN`. The keys sit in the page's `H5PIntegration` JSON, e.g. p=1552 has
  DragQuestion ×2 (greetings by time of day; greetings vs. farewells) and QuestionSet (true/false categories). The H5P
  metadata licence is "U" (undisclosed), so the page footer CC BY-SA 4.0 applies. This is the same rule as the two unlabelled
  Testez-vous sets in French.
- **Extraction.** The PDF text layer is clean (InDesign, `pdftotext -layout`; dialogue speaker columns need `-raw` or the
  online HTML). The online pages are plain WordPress HTML. Vol. 1 PDF sha256 `d5c3466d55fa…`, Vol. 2 `b0314ae1c7ba…`.
- **Third-party items (per item, like `fi_coverage.csv`).** Every image and quoted text carries an "Attribution:" line,
  mostly CC BY / CC BY-SA / public domain. Vol. 1 has one "used with authors' permission" figure (front matter, not
  used). Vol. 2 has NC or permission-only items (SGIC adaptations "CC BY-SA NC", "Spanish Grammar Exercises CC BY NC",
  AJ+ video, "Ciber Profe, Copyrighted"); they must be excluded if Vol. 2 is ever used. The course is
  built from text and recordings only: no images, no YouTube videos, no Cartelera short films, no Lectura texts
  unless their attribution line is open.

Why not Semillas as the main source: its grammar is taught mainly through YouTube videos (the 01AB Grammar page is three video
embeds plus an alphabet table), so the pack would have little written grammar to ground answers on. Its vocabulary
lists (16, two per lesson pair, clean HTML, EPUB download) are a good companion if Trayectos' tables prove thin.
Neither book needs a separate grammar companion. Trayectos' notes are in the book, and the one grammar companion it
links to (SGIC) is NC.

## Importer plan (`ibeto/packs/trayectos.py`, French pattern)

1. **Inputs + pins** (`data/tr_inputs.json`): the Vol. 1 PDF, the home page (the build refuses to run if its CC BY-SA
   statement is gone, as with the VOA reuse page), the online Vol. 1 module pages (`/v1/modN/<section>/`), their MP3s,
   and the Práctica individual pages. Same CLI as `francais_interactif.py`: `fetch --raw ~/ibeto-data/raw/tr`,
   `pin`, `verify`. The bit.ly links are resolved once by the fetch step. The resolved URLs are pinned, not the short links.
2. **Units**: one unit per teaching section, in book order, ids `tr-0-01…` (module-section). Culture, Cartelera,
   Proyecto digital and Antes de partir are skipped. A unit holds:
   - `vocabulary`: rows from the Spanish–English tables, reusing `row_items` / `accepted_forms` (they already handle
     `A / B`, `(m)/(f)`, and `Encantado/a`-style endings may need a Spanish `SUFFIX` rule);
   - `notes`: the grammar prose (from the online page HTML, cross-checked against the PDF page the way
     `in_textbook()` does);
   - `conversation`: dialogue lines with speaker, plus the module MP3 (audio `es/tr-…-dialogue.m4a`);
   - `exercises`: H5P sets parsed from `H5PIntegration` (extend `testez_vous()`'s parser: DragQuestion, QuestionSet
     with TrueFalse / MultiChoice, DragText, Blanks), answers as the publisher keyed them.
3. **Curated file** `data/tr_course/modN.json` (iBeto's adaptation, labelled as such): section → page range, which
   tables/notes to keep, English instructions for the phone, answer keys for any curated item, `page_only`/fix lists.
4. **Credits**: SOURCES rows → pack `SOURCES` metadata: textbook (CC BY-SA 4.0) and online site + Práctica individual
   (CC BY-SA 4.0, footer).
5. **Checks**: golden fixture like `pack_golden_course.json`, every quoted passage found on its PDF page, no SGIC URL in any
   note, MP3 durations > 0.

## First batch (next session)

Módulo introductorio *Interacciones* (PDF p. 1-37, Práctica individual 01-07, audio links 01-06):
A conocernos (dialogues), Saludamos (vocabulary), subject pronouns + *ser* (grammar), ¡Hola! ¿Cómo estás? (Y después),
*hay* + numbers 0-30, question words, the alphabet (with its letter recordings), classroom expressions, ¡A escuchar!.
Start by fetching the module 0 online pages and Práctica individual pages, listing their MP3s and H5P content types,
then write the inputs list and the pin step. Modules 1-3 follow as batches 2-4.

## Batch 1 progress (2026-12-19, second session)

Done: `ibeto/packs/trayectos.py` (inputs, licence guard, section parser, PDF check, Práctica individual parser,
`survey` / `batch` commands), `ibeto/packs/data/tr_inputs.json` (66 pins: Vol. 1 PDF sha256 d5c3466d…, home page,
9 module 0 section pages, 42 MP3s = 15 dialogue/vocabulary + 27 alphabet letters, 7 Práctica pages, 6 Dictation
recordings). H5P parsing moved to its own owner `ibeto/packs/h5p.py` (French `testez_vous` output identical on
chapters 1-13, 713 items); `clean`/`read_html` moved to `lesson_path.py`. Raw inputs: `~/ibeto-data/raw/tr`
(fetch needs `SSL_CERT_FILE=$(.venv/bin/python -m certifi)` with the uv Python).

Findings:
- 13 online sections in module 0 (next-arrow crawl); 9 used, 4 in `SKIPPED` (culture, Lectura, Conversemos,
  Antes de partir). PDF page = printed + 28. Section pages: printed 2-4, 4-8, 9-13, 13-14, 14-18, 18-23, 23-26,
  30-32, 32-33 (`MODULES[0]`).
- Short links (`SHORT_LINKS`, `links` re-checks): Audio01-06 → section pages; PracticaIndividual01-07 →
  `?p=1552,1565,1637,1641,1646,1648,1650` (pages served at that URL, HTTP 200, no further redirect).
- H5P in module 0: 21 sets. Shown: DragQuestion, Blanks ×5, DragText ×2, QuestionSet (TrueFalse ×2, MultiChoice
  ×1), Dictation ×1 (PD recordings, Paloma Serrano, CC PDM). Not shown: InteractiveVideo ×3, MemoryGame ×1
  (image cards), DragQuestion cid-39 (zones are pictures) and cid-28 (any adjective fits: no key). cid-12 has two
  image draggables but its zones are names: check in curation. All sets have H5P licence "U" → page footer CC BY-SA 4.0.
- Survey (`python -m ibeto.packs.trayectos survey`): passages not on the section's PDF pages: 3/34, 7/96, 12/101,
  9/24, 8/95, 16/87, 7/169, 4/54, 1/12. Most are web-only (navigation "Click on the following button…", "Now it's
  time to…", activity headings, links). To look at: gramática 1 *vos* rows and the "One important difference…"
  paragraph, the "Los números 0-30" caption, Actividad 0-12 blanks (no key: pair work).
- SGIC: 2 paragraphs on gramática 1 link to it and are dropped (`dropped`).

Next (batch 1, continued):
1. Curated `ibeto/packs/data/tr_course/mod0.json`: per section, what to keep (recordings → conversation or
   vocabulary, notes by heading, web-only lines to drop, accepted PDF differences), English instructions per
   Práctica set, ¡A escuchar! as a self-check listening task (4 speakers, questions without a key).
2. `Course(LessonPath)` in trayectos.py on the French pattern (`unit`/`step`/`activity`/`note`/`recording`),
   vocabulary via `row_items` / `accepted_forms` (Spanish `Encantado/a`, `(Muy) Bien` forms), ids `tr-0-NN`,
   audio `es/tr-0-NN-*.m4a`, `SOURCES` rows (book CC BY-SA 4.0 p. iii; site + Práctica CC BY-SA 4.0 footer).
3. Wire into `build.py` (`--tr`), golden fixture, checks (no SGIC URL in notes, MP3 durations > 0).

## Batch 1 done (2026-12-19, third session)

- `ibeto/packs/data/tr_course/mod0.json` (iBeto's curation): per section the unit number, what each recording is
  (dialogue / vocabulary / numbers / letter / self_check), note paragraphs kept by text range, web-only suffixes
  stripped (" More information."), accepted PDF differences with reasons (4), one erratum ("My nombre es" → "Mi nombre
  es", page and PDF p. 6), curated vocabulary rows the rules cannot read (6), and per Práctica set English instructions
  or the reason it is not shown. *Y después…* is skipped (a YouTube song task with Wikipedia links).
- `Course` / `Section` in `trayectos.py` (French pattern, `LessonPath`): units `tr-0-01…08`, recordings
  `es/tr-0-NN-<stem>.m4a`, pack sources `tr-book`, `tr-site`, `tr-practica` with `changes` written from the build.
  Every shown passage (dialogue lines, captions, table cells, note paragraphs, book items) is checked on its PDF pages;
  a curated entry that matches nothing fails the build. `row_items` and the same-English merge (`merge_row_items`,
  moved out of `Course.chapter`) are shared with French; the French pack rebuilds byte-identical (sha256 bd33f9b7…).
- `build.py es --tr DIR --audio DIR --out FILE` (`build_spanish`, `LANGS["es"]`). Module 0 as built: 8 units, 84
  vocabulary rows (80 site + 4 picture captions from p. 30-31 with English by iBeto), 32 activities, 266 items, 7 notes,
  48 recordings (15 dialogue/vocabulary, 27 letters, 6 public-domain Dictation words). Práctica: 15 sets shown, 6 not
  (3 videos, memory game, picture zones, no key). iBeto-made: Actividad 0-11 key (p. 21), digits for the calendar set,
  the word-order board as typed questions (words checked against the set), ¡A escuchar! as a self-check per speaker.
- Tests (`tests/test_trayectos.py`): golden `tests/fixtures/tr_mod0_golden.json` (regenerate with
  `IBETO_REGEN_GOLDEN=1`), 6 planted curation defects that must fail the build.

Open before Spanish reaches the phone: `mobile/src/pack.ts` `quizChecker` has no `es` (it falls to the German
checker); Spanish needs the French-style checker with ¿ ¡ ignored. No `packs.json` entry or bundling yet, no unit quiz.
Next: batch 2 (Módulo 1): pin its section and Práctica pages (`MODULES[1]`, `SHORT_LINKS`), survey, `mod1.json`.

## Batch 2 done (2026-12-19, fourth session)

- Módulo 1 *Somos estudiantes universitarios* (printed p. 38-90): 13 online sections (next-arrow crawl). `MODULES[1]`
  has 9 (printed p. 39-40, 40-46, 46-53, 53-55, 55-58, 58-66, 66-73, 79-81, 81-83); 4 in `SKIPPED` (Trayectos
  hispanos: Educadores, ¡Conversemos!, Proyecto digital, Antes de partir).
- Short links: the book numbers them per module, `Audio1-1Trayectos`…`Audio1-4Trayectos` and
  `PracticaIndividual1-1`…`1-8` (not Audio07+/PracticaIndividual08+). All 12 resolve in one 301 hop: audio → the
  section pages, Práctica → `?p=1819, 1821, 1883, 1826, 1828, 1885, 1887, 1992`; `links` checks 25 short links.
- Pins: 104 (66 + 38: 9 section pages, 8 Práctica pages, 13 MP3s, 8 Dictation recordings).
- `mod1.json`: 6 units `tr-1-01…06` (Compañeras de cuarto; Las clases en la universidad; Gender, number, and
  articles; México: San Miguel de Allende; Present tense of -ar verbs; La hora y los días de la semana). Not shown:
  Y después (YouTube video), Cartelera (third-party short film), Lectura (the text is only an image, also in the
  PDF). Práctica: 16 sets shown, 3 not (picture items, picture zones, interactive video), 3 more in skipped sections.
- New curation fields (`Section`, failing loudly, planted in tests): vocabulary lists read from the recording's own
  table (`columns`: a 4-column verb list is two lists side by side; a table wider than 2 columns must name its pairs);
  `glosses` (English by iBeto: 41 cognates the page leaves blank, dibujar “to dance” → “to draw”); recording kind
  `skip` (two recordings whose words are only in a photo); `prompts` for any set whose cue is a picture (calendar dates
  of August 2017 in words; “estudiante (a woman)”). Errata: “blacboard”, “la ciencias políticas”, “ellos/ellos”
  (the PDF p. 59 prints ellos/ellas). 14 PDF differences with reasons (dash/arrow typography, a table column order
  in the PDF text layer, page numbers or photo credits inside a paragraph, the San Miguel text revised online).
- Textbook Actividad 1-10 (p. 63, Carolina's blog, 14 verbs) with a key by iBeto.
- Build: `build.py es` now builds every module in `MODULES` (`add_spanish_course` default). Modules 0+1: 14 units,
  205 vocabulary rows, 60 activities, 560 items, 15 notes, 67 recordings; module 1 alone: 6 units, 121 rows, 28
  activities, 294 items, 8 notes, 19 recordings. Golden renamed `tests/fixtures/tr_golden.json`; its module 0
  records are identical to the batch 1 golden (only the three credit texts change). 12 planted defects (6 per module).

Still open before Spanish reaches the phone (unchanged): `quizChecker` has no `es`, no `packs.json` entry, no unit quiz.
Next: batch 3 (Módulo 2), same steps.

## Batch 3 progress (2026-12-19, fifth session)

Done (commit 4707b0a): Módulo 2 *Mi vida fuera de la universidad: Mi familia* (printed p. 91-144), 14 online
sections (next-arrow crawl from `/v1/mod2/`). `MODULES[2]` has 10 (printed p. 92-93, 94-98, 98-104, 105-108, 108-112,
112-117, 118-121, 121-124, 132-134, 134-138); 4 in `SKIPPED` (Trayectos hispanos: Visiones artísticas, ¡Conversemos!,
Proyecto digital, Antes de partir). The first section's slug is the module title
(`modulo-2-mi-vida-fuera-de-la-universidad-mi-familia`). Short links `Audio2-1…2-5Trayectos` → section pages
(intro, hablemos-mas, gramática 1, gramática 2, números 30-100) and `PracticaIndividual2-1…2-8` →
`?p=2126, 2131, 2133, 2137, 2139, 2141, 2143, 2145` (2-3 is broken across a line on p. 112); `links` checks 38.
Pins: 135 (104 + 31: 10 section pages, 8 Práctica pages, 7 MP3s, 6 Dictation recordings in cid-87).
Survey: 23 Práctica sets, all parsed; not_in_pdf 2/35, 7/123, 13/151, 7/39, 12/72, 14/134, 14/61, 26/78, 2/39, 3/30.
Parsed dump: `~/ibeto-data/scratch/es_src/m2/batch2.json` (view with `../m1/show.py batch2.json SLUG…`).

The build is broken until `mod2.json` exists (`build.py es` builds every module in `MODULES`).

Curation decisions so far (sections 1-5 read; 6-10 not yet):

1. Intro, n 1 “La familia de Mariana”: `Trayectos_Mod2_Audio2.1.mp3` dialogue (8 lines). The blog
   “Mi familia mexicana” (N003) is revised online (“Ellos son muy divertidos”; PDF p. 93 “Todos son”) → `pdf_differs`
   if kept as a note. ¿Comprendiste? (6 C/F, no key) is optional: an iBeto key needs the blog's full text. No Práctica.
2. hablemos-mas, n 2 “La familia”: vocabulary `Audio2.3.1` (16 rows; erratum: la hermanastra “stepdaughter” →
   “stepsister”, check the PDF p. 95 first) and `Audio2.3.3` (5 rows; `vocabulary_items` for “(el/la) menor”,
   “(el/la) mayor”, “el hijo único” / “la hija única”, “los ancestros/los antepasados”). The extended-family table
   (N001-N014, el tío … la bisabuela, 14 rows) has **no recording**: `Section.vocabulary` needs a list without audio
   (curated `rows` range, no `audio`; instructions without “Listen to the list”, not counted against the recordings).
   Práctica: cid-68 skip (drop zones are faces in a picture), cid-69 show (vocabulary, Blanks), cid-70 skip (needs
   Eduardo's family-tree picture; answers include cuñada, not taught).
3. gramática 1, n 3 “Possession and adjectives”: vocabulary `Audio2.4.1` (7 rows, physical; “delgado/flaco”,
   “güero/ rubio”) and `Audio2.4.2` (11 rows, personality; “cómico/a gracioso/a” has no slash → `vocabulary_items`).
   Both recordings have the same heading, so `vocabulary` must name topics (Describimos la apariencia física /
   Describimos la personalidad, N046-N047). Cognados N049-N062 have no English (“Write the meaning”): a list without
   audio with iBeto glosses, or leave out. Notes: I. de (N004-N018), II. possessive adjectives (N019-N037, table
   N025-N030), III. descriptive adjectives (N038-N045), regional words (N064-N065), tener + age (N089-N092).
   Actividad 2-4 (N069, p. ~102, possessives with English cues) → book activity with an iBeto key. Práctica: cid-71
   word board “Posesiones” (DragQuestion, 29 tokens, parsed answers garbled) → `rebuild` as typed questions or skip;
   cid-72 show; cid-73 show (the English cues are in the prompts; say “Loli's family” without the picture).
4. Y después (Día de la Madre): skip (a commercial video, Botero videos, Wikipedia; no Práctica).
5. mas-comunicacion, n 4 “Las nacionalidades”: the nationalities table is an image online and in the PDF → no list.
   Notes: ¡Ojo! capitalization (N008-N009). Videos not used. Práctica: cid-74 skip (drop zones are flags), cid-75
   show (DragText, languages), cid-76 show (Blanks, nationalities; “británico/inglés” accepted by the key).
6. gramática 2, n 5 “Present tense of -er and -ir verbs” (read, not yet decided in full): vocabulary `Audio2.5`
   (11 verbs). Notes: Carolina's email (N002), conjugation tables comer/vivir (N017-N036). Errata: “ellos/ellos” (×2),
   vivir's vos row “you (informal) eat” → “live”; usted/ustedes rows printed “Ud./Uds.” in the PDF (as module 1).
   Actividad 2-16 (Dylan's email, 12 blanks, N046-N051) → book activity with an iBeto key. Práctica: cid-80
   QuestionSet show, cid-81 DragText show, cid-82 Blanks show.

Sections 7-10 (read in the sixth session):

7. hablemos-de-cultura-colombia, n 6 “Colombia: Cartagena de Indias”: the Cartagena text as a note (N014-N015, N019-N020,
   with its footnote “Text modified from … Wikiviajes, CC BY-SA 3.0”; `strip` drops the online footnote mark “[1]”).
   Práctica all skipped: cid-83 (Erika's video), cid-84 (question 3 has two identical options and a key that
   contradicts the text; question 4 needs a linked page), cid-85 (third-party video).
8. mas-comunicacion-los-numeros-30-a-100, n 7: `Audio2.6` numbers list (cells written “30 – treinta”: `numbers_list`
   now reads them; module 0's digit/word cells unchanged), ¡Ojo! decimals note, Actividad 2-23 (p. 124, 8 numbers in
   words, iBeto key; item 8 = 99 − 84 left for a 21-peso taxi → seis). cid-86 skip (picture cards), cid-87 Dictation
   (6 public-domain recordings), cid-88 shown.
9. Cartelera: skipped (third-party short film).
10. Lectura, n 8 “Ser indígena, ser mujer”: the text is HTML this time (module 1's was an image) → note with its
    CC BY 4.0 credit line (Esteban Ruffa, ANRed); cid-91 shown.

## Batch 3 done (2026-12-19, sixth session)

- `mod2.json`: 8 units `tr-2-01…08` (La familia de Mariana; La familia; Possession and adjectives; Las nacionalidades;
  Present tense of -er and -ir verbs; Colombia: Cartagena de Indias; Los números del 30 al 100; Ser indígena, ser
  mujer). Not shown: Y después (commercial video, Wikipedia), Cartelera (short film). Written by
  `~/ibeto-data/scratch/es_src/m2/make_mod2.py` (the JSON is the committed artefact).
- Module 2 alone: 8 units, 81 vocabulary rows, 22 activities, 212 items, 8 notes, 13 recordings. Práctica: 11 sets
  shown, 8 not (faces/flags as drop zones, family-tree picture, garbled word board, videos, picture cards, cid-84),
  2 more in Cartelera.
- New in `trayectos.py`: a curated vocabulary list without `audio` must name page `rows` (“Los parientes”, 14 rows,
  no recording: “Give the Spanish…” without “Listen”; only lists with a recording count against the recordings);
  `Section.fixed` applies errata also to a joined table row (vivir's vos row “you (informal) eat” → “live”; the comer
  row with the same cell is right); `numbers_list` reads “30 – treinta” cells.
- Errata: la hermanastra “stepdaughter” → “stepsister” (the PDF p. 95 prints it too), “ellos/ellos”, vivir's vos row.
  12 PDF differences with reasons (page references and link addresses inside paragraphs in the PDF, “--” dashes,
  footnote numbering, online revisions of PDF p. 93 and p. 99, a paragraph run across a page break). Book activities
  2-4 (p. 102), 2-16 (p. 116), 2-23 (p. 124) quote the PDF's own underscore runs (13/19/25).
- `vocabulary_items` for every in-word slash (10 personality adjectives as masc + fem answers, delgado/flaco,
  güero/rubio, (el/la) menor/mayor, los ancestros/los antepasados).
- Tests: unit count 22, golden regenerated (modules 0-1 records unchanged apart from the credit texts), 3 planted
  module 2 defects (list without recording or rows, stale row erratum, `strip` removed).
- SOURCES.md: the two quoted third-party texts (Wikiviajes CC BY-SA 3.0, ANRed CC BY 4.0) and modules 0-2.

Still open before Spanish reaches the phone (unchanged): `quizChecker` has no `es`, no `packs.json` entry, no unit quiz.
Next: batch 4 (Módulo 3), same steps.

## Batch 4 done (2026-12-19, seventh session)

- Módulo 3 *Mi vida fuera de la universidad: Mi hogar* (printed p. 145-200): 14 online sections (next-arrow crawl from
  `/v1/mod3/`). `MODULES[3]` has 10 (printed p. 146-147, 147-155, 155-159, 159-163, 163-169, 175-181, 181-186, 186-191,
  191-194, 194-197); 4 in `SKIPPED` (Trayectos hispanos: El activismo en los espacios urbanos, ¡Conversemos!, Proyecto
  digital, Antes de partir). Module 3 has no Lectura.
- Short links `Audio3-1…3-6Trayectos`, `PracticaIndividual3-1…3-8` → `?p=2147, 2149, 2154, 2156, 2160, 2162, 2164,
  2166` (3-6 broken across a line on p. 186); `links` checks 52. `Audio3-2Trayectos` (p. 150, Actividad 3-3, Cristina)
  points to a *Spanish Proficiency Exercises* video on laits.utexas.edu, outside Trayectos (the book says Kelm, CC BY 3.0;
  the SPE site states no licence): not an input, Actividad 3-3 not shown.
- Pins: 164 (135 + 29: 10 section pages, 8 Práctica pages, 11 MP3s; no Dictation in module 3).
- `mod3.json`: 9 units `tr-3-01…09` (Busco un apartamento; Las casas; Las casas ecológicas; Las tareas de la casa;
  El verbo gustar; Los números de 100 a 1.000.000; España; Irregular verbs in the yo form; Expresiones con tener). Not
  shown: Cartelera (an AJ+ documentary “used with permission … should not be embedded in derivatives”). Written by
  `~/ibeto-data/scratch/es_src/m3/make_mod3.py`. Module 3 alone: 9 units, 34 vocabulary rows, 21 activities, 154 items,
  7 notes, 3 recordings. Práctica: 16 of 22 sets shown, 6 not (memory game, interactive video, picture drop zones ×3,
  a chronology set whose events are mostly not in the text).
- Recordings: the 7 room recordings of Hablemos más (`Audio3.2.1…7`) read words that are only labels in photos (online
  and PDF) → `skip`, so the house vocabulary (rooms, furniture, appliances) has **no list** in this pack; the dialogue
  of Introducción comunicativa and the party dialogue of gramática 2 have no recording (reading notes). Transcribed
  locally to classify them (faster-whisper large-v3, cached model; transcripts not shipped): `Audio3.7` reads Ricardo's
  statements (a picture), not the *tener* table printed after it → the table is a list without a recording
  (`rows_of`); `Audio3.4` is Verónica's likes → Actividad 3-11's 8 C/F statements keyed by iBeto from the recording.
- New in `trayectos.py` / `h5p.py` (each fails the build loudly, planted in tests): `h5p.question_set` reads Blanks
  questions (cid-106, prices in digits → words); `numbers_list` reads “1.000 mil” / “100 cien (ciento + número)”
  cells, `numbers_items` gives the answers for “doscientos(as)” (both genders) and “cien (ciento + número)”; vocabulary
  `rows_of` a skipped recording; recording kind `activity` (played by a book activity, which must use it); book
  activities with choice items, an `audio`, and `last_page` (items on the page after the heading); Práctica
  `keep_text` keeps the set's own reading passage (Casa Vicens, zero-width spaces removed).
- Book activities by iBeto: Actividad C (p. 156-157, Casa Teo: is the detail in the text? 11 of 14 items; 11, 13, 14
  left out because the answer is a judgement) and Actividad 3-11 (p. 167-168, listening).
- 29 PDF differences with reasons (page reference “(pg. 147)”, link addresses inside paragraphs, two-column dialogue
  lines printed without the colon or final period, “-->” arrows, verb-table person labels “nosotros(as)”, “usted, Ud.,
  él, ella”, “(A ti/a vos)” in the PDF's gustar table, footnote numbers 11 and 15, the online NOMBRE OFICIAL line).
- Third-party texts shown, with their attribution lines: Casa Teo (RES, CC BY-SA 4.0), Spanish gastronomy
  (Wikiviajes, CC BY-SA 3.0), Casa Vicens (Wikipedia, CC BY-SA) → SOURCES.md.
- Tests: unit count 31, golden regenerated (modules 0-2 records unchanged apart from the three credit texts), 7 planted
  module 3 defects, a unit test for a QuestionSet of Blanks. All modules: 31 units, 103 activities, 926 items, 30 notes,
  83 recordings.

Still open before Spanish reaches the phone (unchanged): `quizChecker` has no `es`, no `packs.json` entry, no unit quiz.
Known gap: module 3 teaches the house words only through photos; a list by iBeto would need its own source decision.
Vol. 1 is now fully imported (modules 0-3).

## Spanish in the app (2026-12-20, eighth session)

- **Unit quiz** (`Section.quiz` in `trayectos.py`): the last step of each unit, a fixed sample of the unit's own graded
  items (round robin over its exact/choice activities in path order, at most 2 per activity, 12 in all; open items
  without a key are skipped), each prompt headed by its activity's instructions. A vocabulary or numbers list keeps its
  task without “Listen to the … (the recording above), then” (the quiz has no recording); any other activity with a
  recording is left out (Actividad 3-11, Verónica). Item recordings (spelled words) travel with their items. 28 of 31
  units have a quiz (180 items); tr-0-08 (self-checks only) and two other units have no graded items. The tr-site credit
  text says so. Golden: +28 steps, +28 activities, +180 items, nothing else changed apart from that credit text.
- **Checker**: `quizChecker('es')` is the French checker (`quizCheckFrench`, shared with English); its punctuation now
  includes ¿ and ¡. A missing accent or tilde (como/cómo, nino/niño) is `accent`, not scored right.
- **Registry** (`mobile/assets/packs.json`): `es`, bundled, `chat: none` (no Spanish evaluation of the device model
  yet, as ADD_A_COURSE.md requires), `preview: false` (the whole of Vol. 1, the stable plan's Level 1), name “Spanish
  course (Trayectos Vol. 1, modules 0-3)”, built 2026-12-20: 548,864 bytes, sha256 0f3913a6…, 31 units, 320 words,
  131 activities, 1,106 items, 83 recordings (6,306,086 bytes). `python -m ibeto.packs.bundled` reproduces all four
  bundled packs byte-identically. Robot flag: red-yellow-red. `bundled.py` has `BUILDERS["es"]` and `--tr`.
- **Tests**: `mobile/__tests__/spanish.test.ts` (every unit completed by code, every listed answer accepted, quiz
  sampling, ¿ ¡ / accent / ñ verdicts, chat never reaches the model and the chat quiz uses the Spanish checker);
  `packInstall` and the registry list include `es`. Plants: Spanish on the German checker, ¿ ¡ not punctuation: both
  caught.
- **Phone voice**: `src/audio.ts` VOICE gains `es: 'es-MX'` (Trayectos is a US course with mostly Latin American
  speakers); `audio.test.ts` (every registered course has a voice) failed until it was added.
- Suites: pytest 232 passed, 2 skipped, 1 failed (`test_eval_metrics` parity, the known one needing the private
  learning repo); jest 4176/4176; tsc clean; ruff clean on the changed files (the 71 repo-wide findings are in files
  this change does not touch); eslint 1 pre-existing warning (`ui/icons.tsx`).
- iPhone: the Release build stopped at signing (“No Accounts”: no Apple ID in Xcode, its provisioning profiles folder
  emptied 2026-12-20 18:31). Needs the user to sign in to Xcode before the device run.

### On the iPhone (2026-12-20, through iPhone Mirroring)

- Xcode 27.2 had lost the Apple ID (the free 7-day profile of Dec 12 expired Dec 19 19:49); after the user signed in
  again, the build got a new profile (to Dec 27) and the user trusted it on the phone.
- Seen working: Spanish in Chats with its flag; chat off with the notice; coverage line (31 chapters, 320 words, 30
  readings); chapter list; word cards (Saludamos) with Again/Hard/Good/Easy; Beto's gap practice: `estas` → letter
  diff and “Casi: ojo con los acentos: ¿Cómo estás?”, `Buenos` and `Hay` right; lesson steps; unit quiz (12 items with
  instructions): `buenos dias` “Not accepted: check the accents. Answer: Buenos días.”, `Buenas tardes` right.
- Found and fixed on the device (first course whose units can have no word list, 18 of 31):
  - starting such a unit opened an empty Words screen (“Nothing to review now”): `wordsLearned` is false without words.
    Now Beto says the unit has no word list (`helloSteps`, 5 reply languages) and its lesson steps open
    (`chapterHasWords` in lessonPlan.ts, used by `chapterAtoms`, App.startLesson and ClassView);
  - the class screen offered “Practice with Beto”, which did nothing there: hidden for such units;
  - the chapter page showed an empty WORDS heading: shown only with words;
  - the chapter list said “Level Level 1”: the pack's unit level is now `1` (the app prefixes “Level”); new sha256
    0f3913a6…, golden: the 31 unit rows' level only;
  - a graded answer field still took typing: `editable={!checked}` (all courses).
- Not checked: recordings. Under mirroring (phone locked) every recording, French as well, says “Recording
  unavailable”, so it says nothing about the Spanish files (present in the app bundle at the paths the pack names);
  to be checked on the unlocked phone.
