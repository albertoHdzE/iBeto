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
| Spanish | COERLL Spanish materials (e.g. *Spanish Proficiency Exercises* CC BY; *Spanish Grammar in Context*, *Trayectos* CC BY-SA) | mixed per title | ⚠️ per title; NC titles excluded | https://coerll.utexas.edu/coerll/materials/format/open-textbook/ |
| Japanese | *First Year Japanese I* (JPN101) — Yoko Sato, Mt Hood Community College: textbook (24 lesson slide sets, 192 p., 2023-10-09) and *Supplemental material and worksheets* (76 p., 2023-08-03) | CC BY 4.0 (title page of each PDF: "… by Yoko Sato, Mt Hood Community College is licensed under CC BY 4.0") | ✅ checked 2026-12-15 on the title page of both PDFs (user-downloaded; mhcc.edu refuses scripted downloads); PDFs pinned by SHA-256 in `ibeto/packs/data/jpn101_inputs.json`. Excluded: photographs (photo-ac.com) and illustrations (ac-illust.com), which the PDFs credit to third parties, and the NHK kana charts they link to | [publisher page](https://www.mhcc.edu/student-resources/textbook-affordability/course-materials/japanese-open-educational-resources) · [textbook](https://www.mhcc.edu/_files/student-resources/open-educational-resource-textbook-japanese-jpn101.pdf) · [worksheets](https://www.mhcc.edu/_files/student-resources/open-educational-resource-supplemental-japanese-jpn101.pdf) |
| 40+ languages | US Foreign Service Institute (FSI) basic courses (text + audio) | public domain (US Government work) | ⚠️ some digitised recordings disputed; use original texts | https://www.livelingua.com/fsi/ · http://fsi.antibozo.net/ |

Excluded (NonCommercial): *Beginning Japanese for Professionals*,
*Preadvanced Japanese* (Konomi, PSU), *Japanese Introductory 1* (Monash) —
CC BY-NC.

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
