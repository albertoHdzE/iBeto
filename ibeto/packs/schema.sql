-- iBeto language pack: one SQLite file per language (e.g. de.pack.sqlite).
-- The single owner of the pack format; read by the desktop (ibeto/packs/lookup.py)
-- and by the phone app. Every content row names the source it came from
-- (docs/content/SOURCES.md), so the app can credit it.

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE source (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  author TEXT NOT NULL,
  license TEXT NOT NULL,
  url TEXT NOT NULL,
  changes TEXT NOT NULL            -- what iBeto changed (required by CC BY / BY-SA)
);

-- Dictionary -----------------------------------------------------------------
-- rank: 0 = current usage, 1 = only an inflected form of another word,
--       2 = only obsolete/archaic/dated/rare senses (shown last, labelled).
CREATE TABLE entry (
  id INTEGER PRIMARY KEY,
  word TEXT NOT NULL,
  pos TEXT NOT NULL,
  gender TEXT,                     -- 'm', 'f', 'n', combos like 'm/n', or NULL
  ipa TEXT,
  head TEXT,                       -- headword line, e.g. "Mädchen n (strong, ... plural Mädchen)"
  grammar TEXT,                    -- key facts parsed from head, e.g. "plural: Häuser; genitive: Hauses"
  rank INTEGER NOT NULL,
  source TEXT NOT NULL REFERENCES source(id)
);
CREATE INDEX entry_word ON entry(word);
CREATE INDEX entry_word_nocase ON entry(word COLLATE NOCASE);

CREATE TABLE sense (
  entry_id INTEGER NOT NULL REFERENCES entry(id),
  ord INTEGER NOT NULL,
  gloss TEXT NOT NULL,
  tags TEXT NOT NULL               -- space-separated, e.g. "neuter strong" / "obsolete"
);
CREATE INDEX sense_entry ON sense(entry_id);

CREATE TABLE form (
  entry_id INTEGER NOT NULL REFERENCES entry(id),
  form TEXT NOT NULL,
  tags TEXT NOT NULL               -- e.g. "genitive" / "plural" / "past first-person singular"
);
CREATE INDEX form_form ON form(form);

-- Course ---------------------------------------------------------------------
CREATE TABLE unit (
  id TEXT PRIMARY KEY,             -- e.g. "dib-01"
  ord INTEGER NOT NULL,
  level TEXT NOT NULL,             -- CEFR, e.g. "A1"
  title TEXT NOT NULL,
  source TEXT NOT NULL REFERENCES source(id)
);

CREATE TABLE unit_vocab (
  unit_id TEXT NOT NULL REFERENCES unit(id),
  ord INTEGER NOT NULL,
  topic TEXT NOT NULL,             -- vocabulary section, e.g. "Herkunft"
  target TEXT NOT NULL,            -- the target-language item as the course gives it
  gloss TEXT NOT NULL,             -- the course's translation
  entry_id INTEGER REFERENCES entry(id),   -- dictionary link (NULL = phrase / not found)
  source TEXT NOT NULL REFERENCES source(id)
);
CREATE INDEX unit_vocab_unit ON unit_vocab(unit_id);

-- Grammar notes ----------------------------------------------------------------
CREATE TABLE note (
  id TEXT PRIMARY KEY,             -- e.g. "no_01" (Grimm Grammar page slug)
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  source TEXT NOT NULL REFERENCES source(id)
);

-- one row per section (short enough to hand to the model); full-text indexed
CREATE VIRTUAL TABLE note_chunk USING fts5(
  note_id UNINDEXED, ord UNINDEXED, heading, body, tokenize = 'porter unicode61'
);

CREATE TABLE unit_note (
  unit_id TEXT NOT NULL REFERENCES unit(id),
  note_id TEXT NOT NULL REFERENCES note(id)
);

-- False friends: target-language word, its real meaning, the English look-alike
-- it is confused with, and the correct target-language word for that English word.
CREATE TABLE false_friend (
  word TEXT NOT NULL,              -- lookup key without article, e.g. "Art"
  target TEXT NOT NULL,            -- as the source gives it, e.g. "die Art"
  meaning TEXT NOT NULL,           -- "kind (type)"
  looks_like TEXT NOT NULL,        -- English false friend: "art"
  looks_like_is TEXT NOT NULL,     -- German for the English word: "die Kunst"
  source TEXT NOT NULL REFERENCES source(id)
);
CREATE INDEX false_friend_word ON false_friend(word COLLATE NOCASE);

-- Lesson path (format 2; absent in packs built before it) ----------------------------
-- A chapter is an ordered list of steps: readings (grammar, pronunciation, culture notes in `note`)
-- and activities the app asks and grades by code. `required` steps make up "chapter completed".
CREATE TABLE IF NOT EXISTS audio (
  id TEXT PRIMARY KEY,             -- e.g. "fi-l-03_ex03"
  file TEXT NOT NULL,              -- shipped next to the pack, e.g. "fr/03_ex03.m4a"
  bytes INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  url TEXT NOT NULL,               -- the publisher's original recording
  source TEXT NOT NULL REFERENCES source(id)
);

CREATE TABLE IF NOT EXISTS activity (
  id TEXT PRIMARY KEY,             -- e.g. "fi-03-tb13" (textbook exercise 13), "fi-03-taf1" (Texercise)
  unit_id TEXT NOT NULL REFERENCES unit(id),
  kind TEXT NOT NULL,              -- vocabulary | grammar | pronunciation | listening | culture | reading
                                   -- | communication | quiz
  title TEXT NOT NULL,
  instructions TEXT NOT NULL,      -- in English, the learner's task
  grading TEXT NOT NULL,           -- exact: accepted forms; choice: one of `choices`; self: reference + cues
  audio_id TEXT REFERENCES audio(id),
  source_ref TEXT NOT NULL,        -- where the source teaches it: URL#anchor or "textbook p. 64, Exercice 3"
  source TEXT NOT NULL REFERENCES source(id)
);

CREATE TABLE IF NOT EXISTS activity_item (
  activity_id TEXT NOT NULL REFERENCES activity(id),
  ord INTEGER NOT NULL,
  prompt TEXT NOT NULL,
  answers TEXT NOT NULL,           -- JSON list of accepted forms (exact, choice); [] for self
  choices TEXT,                    -- JSON list (choice) or NULL
  reference TEXT,                  -- model answer shown after the learner's (self; optional otherwise)
  cues TEXT,                       -- self-assessment cues (self) or a hint
  audio_id TEXT REFERENCES audio(id)
);
CREATE INDEX IF NOT EXISTS activity_item_activity ON activity_item(activity_id);

CREATE TABLE IF NOT EXISTS step (
  unit_id TEXT NOT NULL REFERENCES unit(id),
  ord INTEGER NOT NULL,
  kind TEXT NOT NULL,              -- as activity.kind, or "reading" for a note
  note_id TEXT REFERENCES note(id),
  activity_id TEXT REFERENCES activity(id),
  required INTEGER NOT NULL
);

-- Saved progress from a build that keyed finished steps by position: the step key (activity or note id) that
-- was at that position in that build, so the app can move such progress onto step keys.
CREATE TABLE IF NOT EXISTS step_legacy (
  unit_id TEXT NOT NULL,
  build TEXT NOT NULL,             -- e.g. "build 4 (cc94c82)"
  ord INTEGER NOT NULL,            -- the step's position in that build
  step_key TEXT NOT NULL,          -- activity_id or note_id of a step in this pack
  PRIMARY KEY (unit_id, ord)
);

-- Old lesson IDs that now live inside a chapter (the French pilot's fi-01..fi-03 = chapter 1 topics).
CREATE TABLE IF NOT EXISTS unit_alias (
  alias TEXT PRIMARY KEY,
  unit_id TEXT NOT NULL REFERENCES unit(id),
  topic TEXT NOT NULL
);
