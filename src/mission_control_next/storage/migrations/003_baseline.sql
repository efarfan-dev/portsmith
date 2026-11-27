CREATE TABLE baseline_records (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL REFERENCES source_revisions(id),
    kind TEXT NOT NULL,
    parent_id TEXT REFERENCES baseline_records(id),
    unique_key TEXT UNIQUE,
    document_json TEXT NOT NULL,
    document_sha256 TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
CREATE INDEX baseline_by_revision ON baseline_records(revision_id, created_at_utc);
CREATE TRIGGER baseline_records_no_update BEFORE UPDATE ON baseline_records
BEGIN SELECT RAISE(ABORT, 'Immutable baseline record'); END;
CREATE TRIGGER baseline_records_no_delete BEFORE DELETE ON baseline_records
BEGIN SELECT RAISE(ABORT, 'Immutable baseline record'); END;
PRAGMA user_version=3;
