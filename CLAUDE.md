# iBeto — project rules

- **Knowledge sources:** all teaching content (courses, grammar notes,
  exercises, dictionaries, sentences) must come from a source registered in
  `docs/content/SOURCES.md` and follow its rule: open licences only (no NC/ND),
  commercial books are reference only, packs are CC BY-SA 4.0, and the app
  credits every source. Add a new source there before using it.
- The tutor prompt owner is `ibeto/prompts/assistant.md`; the mobile copy is
  generated (`mobile/scripts/sync-prompt.js`) and guarded by a jest test.
- **Start here:** read `docs/CONTINUE.md` before working (state, the user's
  decisions, how to talk with them, what is next). Where the `recall` tool is
  missing, it is the project's memory: keep its section 11 up to date.
- Commits carry the user's name only: no Claude co-author line. Never commit
  keys, passwords or `.env`; the repository is public.
