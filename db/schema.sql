-- Shared Postgres schema for TheKantProject.
-- Every module reads/writes this one database (default name: knowbase).
-- Apply with: psql -d knowbase -f db/schema.sql
--
-- IMPORTANT: this file uses CREATE TABLE IF NOT EXISTS throughout. That means
-- it will silently no-op against tables that already exist with an outdated
-- shape (e.g. an old `source_files` from before the indexer columns were
-- added). Apply against a fresh database. If you need to upgrade an existing
-- database, write explicit ALTER TABLE migrations rather than re-running this
-- file and expecting changes.

-- pgvector is used by the indexer module.
CREATE EXTENSION IF NOT EXISTS vector;

-- ── Crawler tables ────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS books (
    id          SERIAL PRIMARY KEY,
    title       TEXT NOT NULL,
    authors     TEXT[],
    total_pages INT,
    pdf_path    TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pages (
    id          SERIAL PRIMARY KEY,
    book_id     INT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    page_number INT NOT NULL,
    content     TEXT,
    total_lines INT,
    UNIQUE(book_id, page_number)
);

CREATE TABLE IF NOT EXISTS toc (
    id          SERIAL PRIMARY KEY,
    book_id     INT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    level       INT NOT NULL,
    title       TEXT NOT NULL,
    page_number INT,
    parent_id   INT REFERENCES toc(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS extractions (
    id          SERIAL PRIMARY KEY,
    book_id     INT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    heading     TEXT NOT NULL,
    content     TEXT,
    level       INT,
    page_start  INT,
    page_end    INT,
    line_start  INT,
    line_end    INT
);

-- Library manifest. Identity is SHA-256 file_hash.
-- Stage-prefixed columns let downstream modules track their own lifecycle
-- (segmentation_* owned by crawler, embedding_* owned by indexer's live path).
CREATE TABLE IF NOT EXISTS source_files (
    id                          SERIAL PRIMARY KEY,
    file_hash                   TEXT NOT NULL UNIQUE,
    path                        TEXT NOT NULL,
    file_size                   BIGINT NOT NULL,
    file_name                   TEXT NOT NULL,
    normalized_name             TEXT NOT NULL,

    -- Crawler stage.
    segmentation_status         TEXT NOT NULL DEFAULT 'pending',
                                -- pending | processing | processed | failed | skipped
    book_id                     INT REFERENCES books(id) ON DELETE SET NULL,
    segmentation_error          TEXT,
    discovered_at               TIMESTAMP DEFAULT NOW(),
    segmented_at                TIMESTAMP,
    last_segmentation_error_at  TIMESTAMP,

    -- Indexer "live" stage. Only the promoted experiment writes here;
    -- one-off experiment runs never touch these columns.
    embedding_status            TEXT NOT NULL DEFAULT 'pending',
                                -- pending | processing | processed | failed
    live_experiment             TEXT,
    embedded_at                 TIMESTAMP,
    embedding_error             TEXT,
    last_embedding_error_at     TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_source_files_segmentation_status
    ON source_files(segmentation_status);
CREATE INDEX IF NOT EXISTS idx_source_files_embedding_status
    ON source_files(embedding_status);

-- ── Indexer tables ────────────────────────────────────────────────

-- Per-experiment, per-book processing record. Lets multiple experiments
-- (different embedder / chunker / store combinations) coexist against
-- the same library without colliding on source_files.embedding_*.
CREATE TABLE IF NOT EXISTS embedding_runs (
    experiment   TEXT NOT NULL,
    book_id      INT  NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    status       TEXT NOT NULL DEFAULT 'pending',
                                 -- pending | processing | processed | failed
    embedder     TEXT NOT NULL,  -- snapshot of model id at run time
    chunker      TEXT NOT NULL,  -- snapshot of chunker id at run time
    store        TEXT NOT NULL,  -- e.g. 'pgvector:embeddings_baseline'
    chunk_count  INT,
    started_at   TIMESTAMP,
    finished_at  TIMESTAMP,
    error        TEXT,
    PRIMARY KEY (experiment, book_id)
);

CREATE INDEX IF NOT EXISTS idx_embedding_runs_status
    ON embedding_runs(experiment, status);

-- Per-experiment vector tables (one per experiment, created lazily by
-- the pgvector store adapter) are named `embeddings_<experiment>` and
-- defined by the adapter at upsert time — they are *not* listed here
-- because their embedding dimension depends on the chosen embedder.
-- See indexer/src/stores/pgvector.py for the CREATE TABLE template.

-- ── Agent tables ──────────────────────────────────────────────────

-- Conversation history for the chat agent. The OpenAI Agents SDK stores
-- input items (user messages, assistant messages, tool calls/outputs) as
-- opaque JSON blobs keyed by session id. We implement the SDK's Session
-- protocol against these tables instead of the SDK's default SQLite store
-- so all knowbase state lives in one Postgres database.
CREATE TABLE IF NOT EXISTS chat_sessions (
    session_id  TEXT PRIMARY KEY,
    created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id            BIGSERIAL PRIMARY KEY,
    session_id    TEXT NOT NULL REFERENCES chat_sessions(session_id) ON DELETE CASCADE,
    message_data  JSONB NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session_id
    ON chat_messages(session_id, id);
