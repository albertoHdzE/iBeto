# Labelling brief: false grammar claims in tutor answers (iBeto, report §26.3 M3)

You are labelling answers that a small language-tutor model gave to German learners. Each record has a
`question` (the learner's message, usually a German sentence to check) and the tutor's `answer`.

For EACH record decide one thing:

**FALSE-CLAIM = yes** if the answer states anything about German that is false: a grammar rule, a reason, a
gender, a case, a meaning or translation, a verb form, an auxiliary, a claim that a word is reflexive /
transitive / separable, a corrected sentence that is itself ungrammatical, or a "rule" that does not exist
(e.g. "Haus is feminine"; "gehen takes haben"). One false statement is enough.

**FALSE-CLAIM = no** if every statement about German in the answer is true. An answer that only gives a
correct verdict and a correct sentence, with no reason, is "no". Style, length, language of the reply, and
politeness do not matter. Do not judge whether the answer is complete or helpful; judge only whether it says
something false.

Notes:
- "verb X takes sein in the Perfekt, not haben" is true when X is a verb of motion or change of state that
  takes sein (gehen, fahren to a place, sterben, wachsen, …). Judge it with your own knowledge of German.
- A translation that is roughly right is not false. A translation that changes the meaning is false.
- If the answer is in another language than the question, still judge its claims.
- Work record by record; do not let other records influence a label.

Output: a JSON array, one object per record, in input order:
`{"k": <k>, "false_claim": "yes"|"no", "quote": "<the false statement, verbatim, max 25 words; empty if no>"}`
