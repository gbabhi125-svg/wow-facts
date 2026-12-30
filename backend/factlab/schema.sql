-- Catalogue schema. Safe to run more than once.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS topics (
  id           BIGSERIAL PRIMARY KEY,
  title        TEXT NOT NULL UNIQUE,          -- Wikipedia title, e.g. "Mercury (planet)"
  description  TEXT,
  kind         TEXT NOT NULL DEFAULT 'general', -- general, fiction, living_person, place
  source_url   TEXT,
  revid        BIGINT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Every way people write a topic: redirects ("cow" -> Cattle), plurals, what readers typed.
-- One alias can point at several topics ("mercury").
CREATE TABLE IF NOT EXISTS aliases (
  alias     TEXT NOT NULL,
  topic_id  BIGINT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
  source    TEXT NOT NULL DEFAULT 'typed',
  PRIMARY KEY (alias, topic_id)
);
CREATE INDEX IF NOT EXISTS aliases_trgm ON aliases USING gin (alias gin_trgm_ops);

CREATE TABLE IF NOT EXISTS facts (
  id            TEXT PRIMARY KEY,
  topic_id      BIGINT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
  text          TEXT NOT NULL,
  text_norm     TEXT NOT NULL,
  comparison    TEXT,
  rank_score    REAL NOT NULL,                -- higher is better
  fun           SMALLINT NOT NULL,
  min_age       SMALLINT NOT NULL DEFAULT 6,  -- 6 or 9
  safety        TEXT NOT NULL DEFAULT 'standard', -- strict or standard
  status        TEXT NOT NULL DEFAULT 'live', -- live or pulled
  checks        JSONB NOT NULL,
  evidence      JSONB NOT NULL,
  cost_usd      DOUBLE PRECISION NOT NULL DEFAULT 0,
  models        JSONB,
  run_id        TEXT,
  embedding     vector(768),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS facts_norm_unique ON facts (topic_id, text_norm);
CREATE INDEX IF NOT EXISTS facts_serve ON facts (topic_id, status, safety, min_age, rank_score DESC);
CREATE INDEX IF NOT EXISTS facts_text_trgm ON facts USING gin (text_norm gin_trgm_ops);

-- Why a fact was created, pulled or restored, and who did it.
CREATE TABLE IF NOT EXISTS fact_events (
  id        BIGSERIAL PRIMARY KEY,
  fact_id   TEXT NOT NULL REFERENCES facts(id) ON DELETE CASCADE,
  event     TEXT NOT NULL,
  reason    TEXT,
  actor     TEXT,
  at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Which reader has seen which fact. At full scale this moves to Redis bitmaps (see design note).
CREATE TABLE IF NOT EXISTS reader_seen (
  reader_id  TEXT NOT NULL,
  fact_id    TEXT NOT NULL,
  seen_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (reader_id, fact_id)
);

-- Every pipeline run, with every candidate kept or rejected, for audit and the JSONL export.
CREATE TABLE IF NOT EXISTS runs (
  id          TEXT PRIMARY KEY,
  topic       TEXT NOT NULL,
  topic_id    BIGINT REFERENCES topics(id) ON DELETE SET NULL,
  result      JSONB NOT NULL,
  cost_usd    DOUBLE PRECISION NOT NULL DEFAULT 0,
  kept        INT NOT NULL DEFAULT 0,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Topics readers asked for that have no facts yet.
CREATE TABLE IF NOT EXISTS gen_queue (
  topic         TEXT PRIMARY KEY,
  requested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  requests      INT NOT NULL DEFAULT 1,
  status        TEXT NOT NULL DEFAULT 'waiting'
);

-- Cached Wikipedia evidence, so a rerun reads the same text.
CREATE TABLE IF NOT EXISTS evidence_cache (
  title      TEXT PRIMARY KEY,
  article    JSONB NOT NULL,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Results of measurement jobs (benchmark, evaluation, load test), read back by the scripts.
CREATE TABLE IF NOT EXISTS measure_results (
  id       BIGSERIAL PRIMARY KEY,
  kind     TEXT NOT NULL,
  label    TEXT NOT NULL,
  result   JSONB NOT NULL,
  at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
