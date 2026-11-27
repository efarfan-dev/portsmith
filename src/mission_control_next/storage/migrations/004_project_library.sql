-- Existing projects are saved. Only an explicitly created draft gets a draft row.
CREATE TABLE project_retention (
    project_id TEXT PRIMARY KEY REFERENCES projects(id),
    state TEXT NOT NULL CHECK(state IN ('draft','saved','releasing')),
    intake_key TEXT UNIQUE,
    original TEXT NOT NULL DEFAULT '',
    target TEXT NOT NULL DEFAULT ''
);
CREATE TABLE run_history (
    journey_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    summary_json TEXT NOT NULL
);
CREATE INDEX history_by_project ON run_history(project_id,completed_at);
CREATE TABLE released_drafts (project_id TEXT PRIMARY KEY, released_at TEXT NOT NULL);
CREATE TABLE journal_blobs (
    record_id TEXT NOT NULL REFERENCES baseline_records(id) ON DELETE CASCADE,
    digest TEXT NOT NULL REFERENCES blobs(sha256),
    PRIMARY KEY(record_id,digest)
);
CREATE INDEX journal_blobs_digest ON journal_blobs(digest);
CREATE TABLE releasing_blobs (digest TEXT PRIMARY KEY);
PRAGMA user_version=4;
