CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    current_revision TEXT NOT NULL REFERENCES source_revisions(id) DEFERRABLE INITIALLY DEFERRED
);
CREATE TABLE source_revisions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    parent_id TEXT REFERENCES source_revisions(id),
    tree_sha256 TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
CREATE TABLE blobs (
    sha256 TEXT PRIMARY KEY CHECK(length(sha256)=64),
    size INTEGER NOT NULL CHECK(size>=0),
    data BLOB NOT NULL CHECK(length(data)=size)
);
CREATE TABLE revision_files (
    revision_id TEXT NOT NULL REFERENCES source_revisions(id),
    path TEXT NOT NULL,
    blob_sha256 TEXT NOT NULL REFERENCES blobs(sha256),
    PRIMARY KEY(revision_id, path)
);
CREATE TABLE revision_directories (
    revision_id TEXT NOT NULL REFERENCES source_revisions(id),
    path TEXT NOT NULL,
    PRIMARY KEY(revision_id, path)
);
CREATE TABLE uploads (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL UNIQUE REFERENCES source_revisions(id),
    filename TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('file','zip')),
    blob_sha256 TEXT NOT NULL REFERENCES blobs(sha256),
    validation_policy TEXT NOT NULL
);
CREATE TABLE inspections (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL UNIQUE REFERENCES source_revisions(id),
    version TEXT NOT NULL,
    classification_policy TEXT NOT NULL,
    report_sha256 TEXT NOT NULL,
    report_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
CREATE INDEX revisions_by_project ON source_revisions(project_id);
PRAGMA user_version=2;
