PRAGMA application_id = 1296256561;
PRAGMA user_version = 1;

CREATE TABLE application_metadata (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    instance_id TEXT NOT NULL UNIQUE CHECK (length(instance_id) = 32),
    created_at_utc TEXT NOT NULL
);

