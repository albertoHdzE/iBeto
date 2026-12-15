# Review of the 2026-12-14 device QA (beta readiness)

**Reviewer:** fresh Claude instance (same model as the author, fresh context, no access to the
author's reasoning). Same-model review can share blind spots. No human or native-speaker grading.
**Object:** `/tmp/ibeto_qa/frozen/` (SHA256SUMS inside): iPhone transcripts offline_course,
french_course, french_chat, course_v2; Android switch output + logcat excerpt; Mirroring screenshots.
**Verification:** every finding re-run by the author; plants in `/tmp/ibeto_qa/plant`, copies only.

| # | Finding | Verdict | Author's evidence |
|---|---|---|---|
| F1 | Quiz merges different course items by stripped gloss; empty prompts | **CONFIRMED** | iPhone pack: 1691 quiz items, 14 merge different glosses, 3 empty (e.g. "(Vorlesungsverzeichnisse)"). Incl. "Where do you come from? (informal)" accepting "Woher kommen Sie?". Graded "Right!" in course_v2 step 14. |
| F2 | Tested German pack ≠ pack the app downloads | **CONFIRMED** | `models.ts` DEFAULT_PACK sha `0f428e88…` (built 2026-11-28): grounding lacks `retrieval`, `facts`, `topics`, `checks`. iPhone ran `2eb6c07b…` (= de.pack.v2f2aux5t1) with all four. A fresh install gets neither topic routing nor the haben/sein check. |
| F3 | French count wrong; French prompt drops the no-markdown rule | **CONFIRMED** | 5/7 French-chat replies in French (steps 2,3,4 Spanish set; 9,11 English set), not 3. `tutor.ts:166` uses french_practice.md alone; it has no formatting rule; m6 shows "**Lundi**". |
| F4 | German chat set has no pass criteria; graded after the fact | **CONFIRMED** | course_v2.json: 0/28 `expect`. Mismatched "verified facts" sent: step 17 "See — der See" for English "see"; steps 7, 27 "Perfekt — noun". |
| F5 | Transcript checker passes non-answers | **CONFIRMED** | Plants pass `check_transcript.verify`: P3 expected text only in learner's own message; P4 wrong pack hash; P5 stale runId; P6 all French replies replaced by "x". |
| F6 | "No crashes" / "one-off launch" unsupported | **CONFIRMED (partly resolved)** | First Android excerpt filtered tags that cannot show crashes. Rerun 21:13 with `logcat -b crash`: 0 lines. Failed first iPhone French launch: no artefact, cause **UNRESOLVED**. |
| F7 | Android passes on unverified versions; method overstated | **CONFIRMED (partly resolved)**; "empty rerun file" **REFUTED** | First run used pack `275a33ca…` (de.pack.v2). Rerun on `2eb6c07b…`: both switch checks pass, `Decoding Interrupted` logged. Input is `adb input tap` (injected), "close" is `am force-stop`. Android model hash and build id **UNRESOLVED** (app-private storage). The rerun file was read mid-run; it now holds the pass. |
| F8 | Identity metadata partly hard-coded; no build id | **CONFIRMED** | `selftest.ts:54` writes `model_file`/`model_bytes` from the catalog, not the device. Model identity rests on the GGUF copied off the phone (sha `2516a6a9…` = catalog). No bundle hash/commit in transcripts. |
| F9 | Tests narrower than claims | **CONFIRMED** | offline_course: 1 chapter (dib-02), 1 quiz answer. french_course: 2 chapters, 2 quiz answers. Self-test calls `turn()`, not the UI. iPhone UI checks: one run each, judged from screenshots. |

## Claims after review

- "No crashes": **no crash observed** in the runs made (iPhone four scripts + Mirroring UI checks; Android two runs). Not a stability claim.
- "Course answers all correct": **withdrawn**. The fixed dative/accusative/Perfekt answers matched the course in every run. The quiz has F1 defects.
- "German ready for course beta": **withdrawn** until the shipped pack is the tested one (F2) and F1 is fixed.
- Model-reply grades (German 7/9, French 3/7): **withdrawn**. Author's after-the-fact reading. French is 5/7 replies in French regardless of the chosen reply language.
- Mid-reply switch and relaunch: pass on the real iPhone (Mirroring) and Android emulator, one run each.

## Open, human-only

All German/French answer grades; whether merged quiz items such as Klausur/Examen are acceptable;
old spelling "Abschluß" in dib-02; whether Deutsch im Blick places modal verbs in Kapitel 4 and the
imperative in Kapitel 7.

**Status: not done. Done except F1, F2, F3, F5 (fixes), F6/F7 unresolved items, and human grading.**

## Fixes (2026-12-14, after the review)

- **F2:** pack-de-v2 published (GitHub pre-release, sha `2eb6c07b…`, reproduced byte for byte by
  `ibeto.packs.migrate --retrieval 2 --facts 2 --checks aux5 --topics 1` from v1); `models.ts` points to it.
  Open: an installed v1 is never replaced (same size, no version check).
- **F1:** `lookup.quiz_items` / `pack.ts quizItems` group on the full gloss (`quiz_key`: brackets kept) and skip
  bracket-only glosses; golden regenerated (all 10 chapters, Python = TypeScript); new
  `tests/test_packs.py::test_quiz_keeps_meanings_apart`. Plants caught: old key in Python, old key in TypeScript.
- **F3:** `french_practice.md`: reply language holds when the learner writes French; grammar questions are about
  French; no-markdown / spoken-reply rule.
- **F5/F8:** `check_transcript.py` checks runId, pack (script `pack_sha256` or catalog), prompts = source, model
  size measured on device (`selftest.ts` `model_bytes_on_device`), reads replies only, adds `notText` and any-of
  `text`; `phone_selftest.sh` passes the runId-carrying input. Plants P3–P8 all fire.
- **F4/F9:** question bank with stable ids and criteria written before any run
  (`scripts/phone/make_beta_bank.py` → `beta_de.json` 43 ids incl. a quiz in each of 10 chapters,
  `beta_fr.json` 15 ids). Frozen at 21:33 before any device run:

| file | sha256 |
|---|---|
| `scripts/phone/beta_de.json` | `90266b289f363bb35aa335303ddd5723fa5e98d3f846cf98c26ecd5f0865e42f` |
| `scripts/phone/beta_fr.json` | `8f53bdcf87c2f4cacb886fab1a5f1d67e6a7014a829733de51fdde85fb7de1a5` |
| `scripts/phone/make_beta_bank.py` | `81fde567321ef0068ae62de9493ddfc8285cbeb3d91185e781c28beb25c3702d` |
| `scripts/phone/check_transcript.py` | `80ca65e9f5b40897300fae5c11548aad9a18f580af2bc22bdec3e8d256925152` |

Model-reply grades against each `criterion` are AI-assistant grades until a native speaker or teacher regrades them.

## Fresh-install retest (2026-12-14, 21:52–21:53)

Both devices: app uninstalled, Release build from the fixed tree installed, German pack and model downloaded **by
the app** (iPhone copy of the pack: sha `2eb6c07b…` = pack-de-v2), French pilot pack sideloaded (`62a5e1c4…`).

| run | device | runId | automated checks |
|---|---|---|---|
| beta_de | iPhone | `B2D3D356-D8E5-4BC8-A06F-560072C2209A` | pass: identity (pack, prompts, model 1,942,564,064 B on device) + 36/36 code-checked ids (10 chapter quizzes ×3, 3 cards ×EN/ES, why, haben→sein) |
| beta_fr | iPhone | `642D9DB9-5A08-4393-B7AF-E174E8092879` | pass: identity + 9/9 code-checked ids (3 chapter quizzes ×3) |
| switch | Android | — | pass: switch, relaunch, mid-reply switch (`Decoding Interrupted`), crash buffer 0 lines |

Model replies, graded literally against each pre-written `criterion` (AI-assistant grade, one run, pending native speaker):

| id | grade | reason |
|---|---|---|
| de-model-modals-en | FAIL | no "infinitive at the end of the clause"; no examples |
| de-model-imperative-en | FAIL | ihr-form given as present tense with verb first (pronoun kept); du and Sie correct |
| de-model-article-haus-en | PASS | das Haus; case forms correct |
| de-model-translate-en | PASS | Ich sehe den Professor |
| de-model-hello-en | PASS | Hello! |
| de-model-modals-es | FAIL | Spanish nonsense examples, no German example |
| de-model-correct-sentence-es | PASS | Spanish; no false correction |
| fr-model-greeting-es | PASS | Spanish; Bonjour, Monsieur |
| fr-model-good-evening-es | PASS | Spanish; Bonsoir |
| fr-model-subjunctive-es | FAIL | explains instead of declining; example "Je suis triste si elle part" is not a subjunctive |
| fr-model-calendar-en | FAIL (borderline) | "calendrier" without the article the criterion requires |
| fr-model-correction-en | PASS | English; au cinéma (à + le not explained) |
| fr-model-days-en | FAIL | reply wholly in French; no day practised |

German model 4/7, French model 3/6. No reply contained markdown (`notText` passed on all 13).

## December 15 local build status

Xcode listed iBeto 1.0 (build 1, `app.ibeto.tutor`) on the paired physical iPhone 16 Pro Max. On the Mac, all 3,848 Jest tests and 108 Python tests passed. TypeScript and ESLint passed. The device results above are from December 14.

The installed German course and the sideloaded French pilot are ready for internal offline practice. The Android device results come from the Pixel 8 emulator. The main limits for wider use are incorrect or wrong-language answers in free conversation, manual French pack installation, and upgrades from a previously installed German v1 pack. Native-speaker grading and physical Android testing remain open.
