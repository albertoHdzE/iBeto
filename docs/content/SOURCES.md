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
| French | *Français interactif* — Kelton, Guilloteau, Blyth (COERLL, UT Austin) | CC BY; chapter 1 vocabulary HTML links to CC BY 3.0 | ✅ internal vocabulary pilot uses only the bilingual text tables | [publisher listing](https://coerll.utexas.edu/coerll/oer/francais-interactif/) · [chapter 1 and its licence footer](https://laits.utexas.edu/fi/voc/01/) |
| German | *Deutsch im Blick*, 2nd ed. 2017 (COERLL, UT Austin); chapter PDFs at `dib/pdfs/k_NN.pdf` | CC BY 4.0 | ✅ | https://coerll.utexas.edu/dib/ |
| German | *Grimm Grammar* (COERLL, UT Austin) — grammar notes for Deutsch im Blick | CC BY | ✅ | https://coerll.utexas.edu/gg/ |
| Spanish | COERLL Spanish materials (e.g. *Spanish Proficiency Exercises* CC BY; *Spanish Grammar in Context*, *Trayectos* CC BY-SA) | mixed per title | ⚠️ per title; NC titles excluded | https://coerll.utexas.edu/coerll/materials/format/open-textbook/ |
| Japanese | Mt. Hood Community College first/second-year Japanese — Yoko Sato | CC BY 4.0 | ⚠️ confirm on OER Commons | https://www.mhcc.edu/student-resources/textbook-affordability/course-materials/japanese-open-educational-resources |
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
