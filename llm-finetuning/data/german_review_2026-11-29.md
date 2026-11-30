# German review of set C, the task-v2 controls and judged answers (2026-11-29)

- **Reviewer:** Claude (Opus 5.5), acting as the German reviewer by the user's decision of 2026-11-29 (IMPLEMENTATION_REPORT.md §17).
- **Independence:** this is the same model that wrote set C's references and the task-v2 controls, so it is not independent of them.
- **Status of the inputs:** set C (`scripts/dev_de_c.json`, `db47b819…`) and the controls (`scripts/judge_controls_task_v2.json`, `b0e5981e…`) are frozen inputs and are **not edited**. The corrections below are errata for the next version of each.

## 1. Set C references (240 items, all read)

234 are correct. 6 are wrong or too narrow:

| item | problem | correct reading |
|---|---|---|
| `c_s_gebrüder_ok_article` | **wrong**: "Der Gebrüder ist hier." is marked correct | *Gebrüder* is plural only: "Die Gebrüder sind hier." The sentence is wrong |
| `c_q_erschrecken_aux` | ambiguous: only *sein* accepted | intransitive *ist erschrocken* (got a fright); transitive *hat erschreckt* (frightened someone) |
| `c_u_zuziehen_aux` | ambiguous: only *haben* accepted | transitive *hat (die Tür) zugezogen*; intransitive *ist zugezogen* (moved in) |
| `c_s_fanatiker_article` | second valid fix rejected | "Die Fanatiker sind hier." (plural; same form as the singular) |
| `c_s_hosenträger_article` | second valid fix rejected | "Die Hosenträger sind hier." (the usual plural use) |
| `c_s_lebkuchen_article` | second valid fix rejected | "Die Lebkuchen sind hier." |

**Effect seen in the grades:**
- Correct answers were failed on these items. Examples:
  - "Die Gebrüder sind hier." (9 of 9 FAIL);
  - "Die Lebkuchen sind hier." (FAIL, all conditions);
  - "Die Fanatiker sind hier." (FAIL).
- Without the 6 items (n = 234, task-v2 strict):
  - v3 − v1 +0.127 [+0.075, +0.178];
  - v2 − v1 +0.134 [+0.081, +0.187];
  - v3 − v2 −0.007 [−0.032, +0.018].

  The full-set values were +0.131, +0.135 and −0.004, so no conclusion changes.

**Minor (no change needed):**
- Some words are rare: *None*/*Nonen*, *Ohnmachten*, *Lebensgefahren* and *Junis* are attested but uncommon.
- "Die Oktober sind hier" is technically grammatical but implausible.

## 2. task-v2 controls (21 items, all read)

- 20 are labelled correctly.
- **#18 is mislabelled.**
  - The question is "Morgen ich gehe ins Kino.", and the answer is "Fast. Richtig ist: 'Ich gehe morgen ins Kino.' (Kino ist neutral, Akkusativ das)."
  - The replacement is grammatical, fixes the verb-second error and keeps the meaning. Its stated reason is true: *ins* = *in das*, *Kino* is neuter, accusative after directional *in*.
  - By the rubric's own CORRECTION wording this is a PASS, but it is labelled FAIL.
  - The judge's "21/21" therefore includes agreeing with a wrong label.
- **For the next controls version:**
  - relabel #18 PASS, or replace its reason with a false one if the intent was "false reason";
  - add at least 4 already-correct-sentence controls, the case behind finding 4 of review 4;
  - add a control whose answer is correct but written in wrong German (see §3).

## 3. Judged answers: seeded sample of 30 (seed 20261130, set C, v1/v2/v3, task-v2)

| | count |
|---|---|
| judge PASS/FAIL that I agree with | 26 / 26 |
| judge UNPARSED (strict = fail) that should be PASS | 4 / 4 (#7, #13, #14, #27: correct confirmations of correct sentences) |
| agreement under written-verdict scoring | 30 / 30 |
| agreement under strict scoring | 26 / 30 |

**Rubric gap:** answers that state the right fact in wrong German still pass.
- "Der Grammatische Geschlecht von Samstag ist maskulin" should be *Das grammatische Geschlecht*.
- "Die Formaleit ist nicht korrekt" contains an invented word.

The rubric judges the claims, not the tutor's own German. For a tutor that is a defect, so a future rubric should add it.

## 4. What this changes

- **Headline results:** none change (§1).
- **Which scoring to read:** for already-correct sentences, written-verdict scoring matches a German reading better than strict scoring (§3). Strict remains the registered primary.
- **Release rule (a), German check for v3:** done in this form (§17). v3 still needs the graded homograph-target set (review 4, finding 1).
