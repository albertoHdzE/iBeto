# iBeto knowledge sources — the rule and the register

This file is the single owner of **where iBeto's teaching content may come
from**. Every language pack (course units, grammar notes, exercises,
dictionary, example sentences) must trace back to a source listed here, and
the app must credit these sources to the user.

## The rule

1. **Facts come from the pack, not the model.** The on-device model converses,
   explains and corrects; word facts, grammar rules and answer keys come from
   the language pack built from the sources below.
2. **Only openly licensed or public-domain sources may be converted.** Allowed:
   public domain, CC0, CC BY, CC BY-SA (and compatible open licences).
3. **No NonCommercial (NC) or NoDerivatives (ND) sources** in a pack. NC cannot
   be combined with share-alike material and would block reuse of our packs.
4. **Commercial textbooks / courses are reference only.** They may be consulted
   for scope (what a level covers) but their text, dialogues, exercises and
   recordings are never copied, converted or paraphrased into a pack — even if
   the PDF was bought.
5. **Packs are published as CC BY-SA 4.0** (required by Wiktionary/JMdict
   share-alike) with full attribution.
6. **Attribution is shown in the app** (credits / about screen per pack) and in
   each pack's `SOURCES` metadata: title, author/institution, licence, URL,
   and what was changed. Wording for the app: *"This course is based on the
   open resources listed below, adapted by iBeto."*
7. **A new source is added here first** (with its licence verified on the
   publisher's own page), before any of its content enters a pack.
8. A native speaker reviews each pack before release.

## Register

Licence status: ✅ verified on the publisher / catalogue page · ⚠️ verify before use.

### Courses (curriculum, notes, exercises)

| Language | Source | Licence | Status | URL |
|---|---|---|---|---|
| French | *Français interactif*, 4th ed. 2019 — Kelton, Guilloteau, Blyth (COERLL, UT Austin): textbook PDF; site pages for chapters 00-13 (outline `toc/NN`, vocabulary `voc/NN`, phonetics `html/pho/NN`, listening `listening/NN`) and their recordings | textbook CC BY 4.0 (title page); site pages and recordings CC BY 3.0 (page footer) | ✅ checked 2026-12-15; 293 inputs pinned by SHA-256 in `ibeto/packs/data/fi_inputs.json`, including the phonetics answer pages (`html/pho/NN_lprof_ans.html`, linked from pho/01, 08, 11, 13) and `aud/pho/075.mp3` (not linked: pho/12 links 074 twice, publisher exception). The app credits the textbook, the site, the CC BY 4.0 self-tests and the two CC BY 3.0 self-tests as separate rows. Pinned for the coverage review only, not read by the build: video pages (interview transcripts), worksheet PDFs and vocabulary list recordings, 451 files in `ibeto/packs/data/fi_review_inputs.json`. Excluded: videos, songs (third-party artists), photographs and illustrations, links to third-party sites (row-by-row audit: `docs/content/fi_coverage.csv`) | [textbook](https://laits.utexas.edu/fi/FrancaisInteractif-textbook.pdf) · [adoption and attribution](https://www.laits.utexas.edu/fi/page/adopt/index.html) · [chapter 1 and its licence footer](https://laits.utexas.edu/fi/voc/01/) |
| French | *Testez-vous!* self-tests for Français interactif (COERLL; H5P, keyed by the publisher), chapters 01-13 | CC BY 4.0 in the H5P metadata of 76 sets; 2 unlabelled sets fall under the site footer, CC BY 3.0 | ✅ checked 2026-12-15 | https://fi-quiz.coerll.utexas.edu/quiz/tv/01/ |
| French | *Tex's French Grammar* (COERLL, UT Austin) — the grammar explanations the Français interactif outlines link to | CC BY 3.0 (page footer) | ✅ checked 2026-12-15; the laits.utexas.edu mirror is used (Pressbooks blocks scripted downloads) | https://www.laits.utexas.edu/tex/gr/ |
| German | *Deutsch im Blick*, 2nd ed. 2017 (COERLL, UT Austin); chapter PDFs at `dib/pdfs/k_NN.pdf` | CC BY 4.0 | ✅ | https://coerll.utexas.edu/dib/ |
| German | *Grimm Grammar* (COERLL, UT Austin) — grammar notes for Deutsch im Blick | CC BY | ✅ | https://coerll.utexas.edu/gg/ |
| Spanish | *Trayectos*, Vol. 1 *Mi vida en la universidad* (230 p.) and Vol. 2 (219 p.), 2023 PDFs — Gabriela C. Zapata et al., COERLL (UT Austin) / Texas A&M: textbook; online version (`trayectosoer.org/v1/modN/<section>/`) with the dialogue and vocabulary recordings (`trayectos.coerll.utexas.edu/wp-content/uploads/Trayectos_Mod*_Audio*.mp3`); *Práctica individual* self-correcting H5P sets (`trayectos.coerll.utexas.edu/?p=NNNN`, keys by the publisher) | CC BY-SA 4.0: Vol. 1 p. iii "This work and its ancillary materials are licensed under a Creative Commons Attribution-ShareAlike 4.0 International License"; site footer `rel="license"` CC BY-SA 4.0 on the home, module and Práctica individual pages (H5P metadata licence "U", so the footer applies) | ✅ checked 2026-12-19 (Vol. 1 PDF sha256 d5c3466d…, Vol. 2 b0314ae1…; evidence and plan: `docs/research/spanish_source_check_2026-12-19.md`). Main source of the Spanish Level 1 (Vol. 1). Excluded: images, YouTube videos and short films, and any quoted text or item whose own "Attribution:" line is not open. Vol. 1 front matter has one "used with authors' permission" figure. Vol. 2 has NC/permission-only items: SGIC adaptations, "Spanish Grammar Exercises CC BY NC", an AJ+ video, "Ciber Profe, Copyrighted". Links to *Spanish Grammar in Context* (NC) are not followed. Quoted texts with their own open attribution line keep it in the note that shows them: “Cartagena de Indias” (Wikiviajes, CC BY-SA 3.0, adaptable under BY-SA 4.0) and “Ser indígena, ser mujer” (Esteban Ruffa, ANRed, CC BY 4.0), both Módulo 2; “La arquitectura ecológica tiene sus ejemplos: Casa Teo” (adapted from ecointeligencia.com, “By RES, licensed under CC BY-SA 4.0”), the Spanish gastronomy paragraph (Wikiviajes, CC BY-SA 3.0) and, inside a Práctica set, “Casa Vicens” (“Text modified from Wikipedia”, CC BY-SA), Módulo 3. Pack rows: `tr-book`, `tr-site`, `tr-practica` (modules 0-3 imported, batches 1-4; bundled in the app as `es.pack.sqlite`); the Práctica Dictation recordings are public domain (Paloma Serrano, CC PDM, in the H5P metadata; the build checks each) | [home and licence](https://trayectosoer.org/) · [Vol. 1 PDF](https://trayectosoer.org/wp-content/uploads/Trayectos_Vol1-2023.pdf) · [Vol. 2 PDF](https://trayectosoer.org/wp-content/uploads/Trayectos_Vol2-2023.pdf) · [online Vol. 1](https://trayectosoer.org/v1/) |
| Spanish | *Semillas: Elementary Spanish I* (2024) — Gabriela Olivares, eden jones, Rachel Klevar, Giovanni Zimotti, University of Iowa (Pressbooks): 4 modules × lessons A-D, a vocabulary list and a grammar page per lesson pair, H5P self-checks, EPUB/PDF download | CC BY 4.0 "except where otherwise noted" (every page footer); copyright page: "The content of this textbook (including images and videos) has been created under a CC BY 4.0 license" (adapted items listed there: a CC BY YouTube video, Wikipedia text) | ✅ checked 2026-12-19 on the publisher's pages. Companion only (vocabulary lists), not in batch 1: its grammar is taught mainly in YouTube videos | https://pressbooks.uiowa.edu/elementary-spanish-i/ |
| Japanese | *First Year Japanese I* (JPN101) — Yoko Sato, Mt Hood Community College: textbook (24 lesson slide sets, 192 p., 2023-10-09) and *Supplemental material and worksheets* (76 p., 2023-08-03) | CC BY 4.0 (title page of each PDF: "… by Yoko Sato, Mt Hood Community College is licensed under CC BY 4.0") | ✅ checked 2026-12-15 on the title page of both PDFs (user-downloaded; mhcc.edu refuses scripted downloads); PDFs pinned by SHA-256 in `ibeto/packs/data/jpn101_inputs.json`. Excluded: photographs (photo-ac.com) and illustrations (ac-illust.com), which the PDFs credit to third parties, and the NHK kana charts they link to | [publisher page](https://www.mhcc.edu/student-resources/textbook-affordability/course-materials/japanese-open-educational-resources) · [textbook](https://www.mhcc.edu/_files/student-resources/open-educational-resource-textbook-japanese-jpn101.pdf) · [worksheets](https://www.mhcc.edu/_files/student-resources/open-educational-resource-supplemental-japanese-jpn101.pdf) |
| English | *Let's Learn English* — VOA Learning English (Voice of America, US Agency for Global Media): Level 1 (52 lessons, beginner) and Level 2 (30 lessons), each lesson page (conversation text and MP3, speaking and pronunciation practice, listening quiz) and its lesson plan PDF (topics, grammar goal, learning strategy, video script, key words, activity sheets); the Level 1 how-to guide | public domain: "Learning English texts, MP3s, photos and videos are in the public domain. You are allowed to reprint them for educational and commercial purposes, with credit to learningenglish.voanews.com." (publisher's *Request Our Content* page) | ✅ checked 2026-12-18 on the publisher page (saved copy sha256 38a65946…). Credit line required: learningenglish.voanews.com. Excluded: "stories, photos and video images from news agencies such as AP, Reuters and AFP" (same page) and any item that carries a third-party credit. Inputs pinned by SHA-256 in `ibeto/packs/data/lle_inputs.json`: the reuse page (the build refuses to run if its public-domain sentence is gone), the Level 1 lesson plans as one 601-page PDF (all 52 lessons), the Level 2 lesson plans for lessons 1-10 (114-page PDF) and 11-20 (126-page PDF; lessons 21-30 are one more PDF; the complete Level 2 book, 391 pages, has no usable text layer), the lesson pages and their conversation MP3s (Level 1 lessons 1-52, Level 2 lessons 1-14; all shipped; Level 2 lesson 8's page has no MP3, so its recording is the sound of the page's video, 240p file). Level 2's reviews after every fifth lesson have no lesson plan and are not used. Photographs and videos are not used, except the sound of Level 2 lesson 8's video | [reuse terms](https://learningenglish.voanews.com/p/6861.html) · [Level 1 hub](https://learningenglish.voanews.com/p/5644.html) · [Lesson 1](https://learningenglish.voanews.com/a/lets-learn-english-lesson-one/3111026.html) · [Level 2 hub](https://learningenglish.voanews.com/p/6765.html) · [Level 2 plans, lessons 1-10](https://learningenglish.voanews.com/a/lets-learn-english-level-2-lesson-plans-for-lesson-1-0/5917209.html) · [Level 2 plans, lessons 11-20](https://learningenglish.voanews.com/a/lets-learn-english-level-2-lesson-plans-for-lesson-11-20/5917211.html) |
| English | VOA Learning English: *Everyday Grammar* (grammar explanations) and *A dictionary of the most useful words for learning American English* (112 p. PDF, 2022) | public domain (same publisher statement as above) | ✅ checked 2026-12-18 (same page); word-book PDF sha256 63824b53… | [reuse terms](https://learningenglish.voanews.com/p/6861.html) · [word book](https://docs.voanews.eu/en-us-learn/2022/06/07/c4dbd6af-5f63-4f28-bc42-0bd175f4e4b4.pdf) |
| English | *A Digital Workbook for Beginning ESOL* (2018) — Eric Dodson, Davida Jordan, Tim Krause, Portland Community College (Open Oregon Pressbooks): 10 units, three levels, self-correcting H5P exercises | CC BY 4.0, "except where otherwise noted" (title page) | ✅ checked 2026-12-18 on the PDF title page (PDF sha256 1ad7d46b…; Pressbooks refuses plain scripted fetches, a browser user agent works). Usable part: the exercises only. Excluded: the embedded grammar videos ("not created by or for this project, and are not included in the Creative Commons license") | https://openoregon.pressbooks.pub/esol23/ |
| English | *English as a Second Language Level 1A / 1B* (2021) — Panczenko, Maclean, Khoury, College of the Canyons NCESL | CC BY per library listings | ⚠️ not yet checked on the publisher's page or in the book | (listing) https://minnesotanorth.libguides.com/c.php?g=1145023&p=8361172 |
| 40+ languages | US Foreign Service Institute (FSI) basic courses (text + audio) | public domain (US Government work) | ⚠️ some digitised recordings disputed; use original texts | https://www.livelingua.com/fsi/ · http://fsi.antibozo.net/ |

Excluded (NonCommercial): *Beginning Japanese for Professionals*,
*Preadvanced Japanese* (Konomi, PSU), *Japanese Introductory 1* (Monash) —
CC BY-NC.

Excluded (NonCommercial, per OER catalogue listings, 2026-12-18): English —
*ESL Grammar, The Way You Like It* (Bissonnette, South Seattle College,
CC BY-NC), *Explorations 1: Grammar for the Experienced Beginner*,
*Digital ESL*, *Beginner ESL for Adult Learners* (Gorokhova), *People and
Places* (Ferguson), *College ESL Writers* — CC BY-NC-SA.

Excluded (Spanish, checked 2026-12-19): *Spanish Grammar in Context*
(Bullock, Toribio, COERLL) — CC BY-NC-SA 4.0 in its own site footer
(this register previously listed it as CC BY-SA, which was wrong); COERLL's
*¡Así me expreso!*, *Estamos aquí!*, *SpinTX* (CC BY-NC-SA), *Spanish
Proficiency Training* (CC BY-NC-ND), *Introduction to Oral Proficiency
Levels* (CC BY-NC); *Libro Libre* (Huebener/LOUIS, CC BY-NC-SA 4.0).
Not verified: *Spanish Proficiency Exercises* (Kelm, COERLL): CC BY in
COERLL's catalogue, but there is no licence statement on its own site (and it is a video
collection, not a course). Not checked on the publisher's page (CC BY per
catalogue listings only): *¡Chévere! Introductory Spanish I/II* (SUNY
Oneonta), *Spanish Language Textbook* (U. West Georgia), *Hola a Todos*,
*Tarea Libre*.

### Dictionaries and sentences

| Scope | Source | Licence | Status | URL |
|---|---|---|---|---|
| All languages | Wiktionary, extracted by kaikki.org / wiktextract | CC BY-SA (Wiktionary) | ✅ | https://kaikki.org/dictionary/rawdata.html |
| Japanese | JMdict / KANJIDIC2 (EDRDG) | CC BY-SA 4.0 | ⚠️ confirm on EDRDG licence page | https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project |
| All languages | Tatoeba example sentences | CC BY 2.0 FR (audio: per contributor) | ⚠️ | https://tatoeba.org |

### Training data (fine-tuning, not shipped content)

| Source | Licence | Status | URL |
|---|---|---|---|
| MERLIN learner corpus (de, it, cz) | CC BY-SA 4.0 | ✅ publisher page, checked 2026-11-28 ("All MERLIN data and ressources are freely accesible under a Creative Commons licence (CC BY-SA 4.0)"); corpus download: Eurac Research CLARIN repository, hdl 20.500.12124/59. Ingested 2026-12-13 for EVALUATION only (merlin-text-v1.2.zip, sha256 949f1ef6…; set S4, IMPLEMENTATION_REPORT.md §26.3): no MERLIN text is in a pack or shown to a learner, so the app credit is not needed until one is. MERLIN-derived sentences ARE committed in scripts/dev_de_s4.json and docs/research/data/stageS4/ (evaluation data): they stay CC BY-SA 4.0, attributed to the MERLIN project (Wisniewski et al., MERLIN Corpus v1.2, Eurac Research CLARIN, hdl 20.500.12124/59). Verifies the upstream corpus only: any repackaged derivative (GEC datasets built from it) and the licence questions of models trained on it are a separate check | https://www.merlin-platform.eu/ |
| juancavallotti/multilingual-gec (en, es, fr, de) | Apache 2.0 | ⚠️ | https://huggingface.co/datasets/juancavallotti/multilingual-gec |
| Index of GEC datasets | – | – | https://github.com/gotutiyan/GEC-Info |

### Research references (methods, not content)

- AfriLangTutor — dictionary + synthetic tutoring dialogues for SFT/DPO: https://arxiv.org/html/2604.20996v1
- TinySwallow / TAID distillation (Sakana AI): https://sakana.ai/taid/
- Candidate per-language bases: EuroLLM-1.7B (https://huggingface.co/utter-project/EuroLLM-1.7B-Instruct),
  TinySwallow-1.5B, SILMA Kashif 2B (https://huggingface.co/silma-ai/SILMA-Kashif-2B-Instruct-v1.0),
  Chocolatine-2-4B; see `docs/research/on-device-models.md`.
