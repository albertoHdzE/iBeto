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
