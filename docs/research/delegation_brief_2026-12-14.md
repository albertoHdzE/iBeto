# External brief: grounded grammar answers from a small on-device model

Paste **Part A** into the other AI. Paste **Part B** only after it has given its
own answer to Part A, so our current idea does not steer its thinking.

---

## Part A — the problem (paste this first)

You are an independent expert reviewer. I want your own view, not agreement. Be
concrete, skeptical, and willing to say "this cannot work, do X instead". Please
search the web, papers and open repositories if you can, and cite what you find.

### The product

An offline German tutor app for iPhone and Android, built in React Native. All AI
runs on the phone, with no server. The goal is to guide a learner through an open
German course: the model answers questions and teaches, using the course material
as a local knowledge base (RAG).

Hard constraints:
- **The model must run on the phone.** It is currently IBM Granite 4.0 H Micro
  (about 3B parameters, GGUF Q4_K_M, 1.9 GB) running in llama.cpp via llama.rn.
  It writes 14–16 tokens/s. Any replacement must be under about 3 GB, open
  weights, and allow commercial use.
- **All teaching content must come from open sources.** Allowed licences are
  public domain, CC0, CC BY and CC BY-SA, plus permissive code licences. NC and
  ND licences are excluded. Commercial textbooks may be used only as reference.
  The app credits every source.
- **Content now on the phone:**
  - the course *Deutsch im Blick* (UT Austin, CC BY 4.0);
  - its grammar notes *Grimm Grammar* (CC BY), split into sections with headings;
  - chapter vocabulary;
  - a Wiktionary-derived dictionary (gender, plural, inflection; CC BY-SA).
  They sit in one SQLite "language pack" with full-text search.
- **The learner chooses their own language** (English, Spanish and others). Replies must be in that
  language, with German only for the examples.

### What the system does now

1. A question such as "When do I use the dative?" is matched to a course grammar
   topic. Code picks the note section whose heading best fits the question, up to
   about 1,800 characters.
2. That text goes into the prompt as "Verified facts… Grammar note…" with this
   instruction: "Answer from that note only: at most three short sentences, then
   one or two German examples taken from the note. Do not add rules, categories or
   examples the note does not give. If the note does not answer the question, say
   so plainly instead of guessing."
3. Deterministic code already handles some things without the model:
   - a check that flags a wrong haben/sein auxiliary in the Perfekt (e.g. "Wir
     haben … gegangen" → "gehen takes sein");
   - a vocabulary quiz;
   - chapter pointers.
   Lines the app writes itself are never sent back to the model.

### What goes wrong: real transcripts from the phone

The model receives the correct course text and still states false grammar or
ignores instructions.

**1. "When do I use the dative?"** The note given says, among other things: "The
dative case is used to describe the indirect object… Das kleine Mädchen gibt dem
alten Mann sein Stückchen Brot." The model replied:
> …in the sentence "Ich gebe dem Kind einen Stern" (I give the child a star),
> "Kind" (child) is the direct object and "dem Kind" (to the child) is in the
> dative case…

"Kind" is not the direct object; "einen Stern" is.

**2. "Wann benutze ich den Dativ?"** It got the same note. The model replied:
> The indirect object answers the question "Wem?" (to whom?) or "Wen?" (to
> whom?). Here are some key situations… 2. When referring to the place where
> something happens… 3. When indicating the means or instrument used…

"Wen?" asks for the accusative. The categories and examples are not in the note,
even though the prompt forbids adding them.

**3. "How do I make the Perfekt?"** The note sections sent covered the auxiliary
and the extra -e in participles such as "gearbeitet". The model replied:
> The past participle is formed by adding "-t" or "-en" to the verb's infinitive
> form.

That is wrong. The ge- + stem + -t/-en rule was in a section that was not sent.

**4. "Was ist der Akkusativ?"** with English set as the reply language. The model
answered in German, although the prompt says "Always write your reply in English,
whatever language the learner writes in."

In one scripted run of 15 model replies, 12 contained no grammar error. The
replies were read by the developer, not by a native speaker or a separate grader.
Earlier, before the right sections were chosen, only 4 of 12 were error-free. Better
retrieval helped, but errors remain even when the right text is in the prompt.

### Already tried, or known

- **Prompt instructions** ("answer only from the note", "do not add rules"):
  partly followed.
- **Better section selection:** this helped a lot, but did not remove errors.
- **A LoRA fine-tune** of a small model on grammar correction (an earlier
  study): it did not beat its pre-registered target.
- **Literature:**
  - Grammar-error-explanation studies (e.g. Song et al. 2023, "GEE!") report that
    even GPT-4 explains learner errors poorly on its own (about 60%). Given
    structured edits extracted first, it reached about 94% correct for German.
  - A 2025 GraphRAG study found graph retrieval improved faithfulness except
    with the smaller model.

### What I want from you

1. **Your diagnosis.** Why does a 3B model produce these errors with the right text
   in front of it? What part comes from the model, the prompt, the retrieval, and
   the task itself?
2. **Approaches you would consider.** Give a broad survey, then a ranking. Cover
   whatever you think matters, for example:
   - knowledge graphs or Graph-RAG;
   - deterministic grammar engines (Grammatical Framework, finite-state
     morphology, rule systems such as LanguageTool);
   - templated or extractive answers;
   - constrained decoding (GBNF/JSON schema, available in llama.cpp);
   - verification or self-check passes;
   - fine-tuning on open data for faithfulness;
   - different small models;
   - retrieval of worked examples;
   - anything else, including ideas outside the usual LLM toolbox.
   For each, say what it fixes, what it cannot fix, the cost on a phone, and
   whether open-licence data or code for German already exists. Name the repos,
   datasets and papers.
3. **Your recommended architecture**, concrete enough to build: what the model
   does, what code does, what data is stored, and how a question flows through it.
   Be explicit about which statements of grammar fact the model is allowed to
   produce itself.
4. **How to measure it honestly:** test-set design, who or what grades, the
   number of items needed, and what result would prove your design wrong.
5. **What you would *not* do,** and why.

Please state your confidence and flag anything you are guessing.

---

## Part B — our current idea (paste only after its answer to Part A)

Here is the direction we were considering. Please attack it. Where is it wrong,
naive, over-built, or missing something better?

> **A fixed grammar graph that answers, with the model only phrasing.**
> - **Nodes** are the course's grammar topics (dative, accusative, Perfekt,
>   haben/sein, modal verbs…). Each node holds the course section, the course's
>   examples, and short pre-written "answer cards" for each kind of question (what
>   it is, how to form it, when to use it, why). The cards are written offline by a
>   large model from the open course text and checked before shipping.
> - **Edges** hold fixed facts: question word → case (Wem → dative, Wen →
>   accusative), article form → gender and case, preposition → case, verb →
>   auxiliary and participle. They come from Wiktionary and the course, and code
>   checks them.
> - **The flow:**
>   - A topic question routes to a node, and the app shows the card text itself.
>   - A question about a specific sentence ("which case is *dem Kind*?") is computed
>     by following the edges.
>   - The 3B model adds a short friendly line, handles follow-ups with the card in
>     its prompt, and chats. It never writes grammar facts itself.
> - **Evaluation:** a frozen set of about 40 unseen topic questions, run on the
>   phone, comparing errors on the card path with the current setup.

Specific questions:
- Is "the app shows the card verbatim" too rigid for a tutor?
- How should follow-up questions be handled without the model inventing facts again?
- How do the cards scale to more topics and other languages?
- Is there an existing open resource that already *is* this graph?
