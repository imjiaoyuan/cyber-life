-- Schema version 2: immutable per-session topic snapshots.
--
-- Before applying this to an existing database, back it up and verify the copy:
--   sqlite3 /path/to/agent.db ".backup '/path/to/agent.db.bak'"
--   sqlite3 /path/to/agent.db.bak "PRAGMA integrity_check;"
-- There is no automatic rollback CLI; restoring the verified backup is the rollback.

CREATE TABLE IF NOT EXISTS session_topics (
    session_id TEXT PRIMARY KEY REFERENCES sessions(session_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    content_type TEXT NOT NULL
        CHECK (content_type IN ('question', 'answer', 'article', 'other')),
    author TEXT,
    retrieved_at TEXT NOT NULL,
    text TEXT NOT NULL,
    authorized INTEGER NOT NULL CHECK (authorized = 1),
    created_at TEXT NOT NULL,
    CHECK (content_type <> 'answer' OR (author IS NOT NULL AND length(trim(author)) > 0))
);

-- The snapshot is pinned for the session: later edits are a new session, never an
-- in-place rewrite. Deletion stays allowed so session deletion can cascade.
CREATE TRIGGER IF NOT EXISTS session_topics_immutable
BEFORE UPDATE ON session_topics
BEGIN
    SELECT RAISE(ABORT, 'session topic snapshot is immutable');
END;
