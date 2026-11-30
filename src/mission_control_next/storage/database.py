"""Independent foundation database. No old-store imports or migrations."""

from typing import Any, Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from threading import RLock
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

APPLICATION_ID = 1296256561
SCHEMA_VERSION = 5


def database_path(workspace: Path) -> Any:
    """Locate the development database associated with this workspace."""
    return Path(workspace).resolve() / ".local" / "development.sqlite3"


@lru_cache(maxsize=None)
def _connection_lock(path: Path) -> Any:
    # Do not evict a lock while another connection may still be using it.
    return RLock()


@contextmanager
def database_connection(path: Path, *, readonly: bool = False) -> Iterator[Any]:
    """Keep connection lifetimes disjoint within this process and database.

    Overlapping RO/RW descriptors on the shipped macOS SQLite can fail a write
    lock with SQLITE_IOERR_LOCK/EBADF. Keep RO enforcement and native SQLite
    interprocess locking; serialize only SQL scopes, never provider requests.
    """
    path = Path(path).resolve()
    with _connection_lock(path):
        target = path.as_uri() + "?mode=ro" if readonly else str(path)
        with closing(sqlite3.connect(target, uri=readonly)) as connection:
            yield connection


def inspect_database(workspace: Path) -> dict:
    """Status is read-only, including when no database exists."""
    path = database_path(workspace)
    if path.is_symlink():
        raise ValueError("The development database must not be a symbolic link.")
    if not path.exists():
        return {"path": str(path), "initialized": False}
    if not path.is_file():
        raise ValueError("The development database must be a regular file.")
    with database_connection(path, readonly=True) as connection:
        application = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if application != APPLICATION_ID or version not in (1, 2, 3, 4, SCHEMA_VERSION):
            raise ValueError("Unrecognized database or schema; no migration or reset was performed.")
        row = connection.execute(
            "SELECT instance_id, created_at_utc FROM application_metadata WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise ValueError("Foundation initialization is incomplete; database preserved.")
    return {
        "path": str(path),
        "initialized": True,
        "schema_version": version,
        "instance_id": row[0],
        "created_at_utc": row[1],
        "schema_upgrade_required": version < SCHEMA_VERSION,
    }


def _apply_sql(connection: Any, name: str) -> None:
    # Only checked-in migrations, never submitted SQL/build files.
    script = (Path(__file__).parent / "migrations" / name).read_text(encoding="utf-8")
    statement = ""
    for line in script.splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("Incomplete application migration; transaction rolled back.")


def _intake_schema(connection: Any) -> None:
    _apply_sql(connection, "002_intake.sql")
    for table in ("source_revisions", "blobs", "revision_files", "revision_directories", "uploads", "inspections"):
        for operation in ("UPDATE", "DELETE"):
            connection.execute(
                "CREATE TRIGGER "
                + table
                + "_no_"
                + operation.lower()
                + " BEFORE "
                + operation
                + " ON "
                + table
                + " BEGIN SELECT RAISE(ABORT, 'Immutable project record'); END"
            )


def _library_schema(connection: Any) -> None:
    _apply_sql(connection, "004_project_library.sql")
    # Discard is confined to one expressly released draft in the writer transaction.
    # All updates, and deletes outside that scope, retain the original immutability.
    for table in (
        "revision_files",
        "revision_directories",
        "uploads",
        "inspections",
        "baseline_records",
        "source_revisions",
        "blobs",
    ):
        if table == "blobs":
            allowed = "SELECT 1 FROM releasing_blobs WHERE digest=OLD.sha256"
        elif table == "source_revisions":
            allowed = "SELECT 1 FROM project_retention WHERE project_id=OLD.project_id AND state='releasing'"
        else:
            allowed = (
                "SELECT 1 FROM project_retention p JOIN source_revisions s ON s.project_id=p.project_id "
                "WHERE s.id=OLD.revision_id AND p.state='releasing'"
            )
        connection.execute(f"DROP TRIGGER {table}_no_delete")
        message = "Immutable baseline record" if table == "baseline_records" else "Immutable project record"
        connection.execute(
            f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} WHEN NOT EXISTS ({allowed}) "
            f"BEGIN SELECT RAISE(ABORT, '{message}'); END"
        )


def _history_evidence(connection: Any) -> None:
    from mission_control_next.storage.library import retain_result

    for state_id, journey_id in connection.execute(
        "SELECT id,parent_id FROM baseline_records WHERE kind='journey-state' AND "
        "json_extract(document_json,'$.stage')='complete' ORDER BY rowid"
    ):
        retain_result(connection, journey_id, state_id, rebuild=True)
    connection.execute("PRAGMA user_version=5")


def initialize_database(workspace: Path) -> Any:
    """Create this workspace's empty store once; never overwrite another store."""
    path = database_path(workspace)
    if path.exists() or path.is_symlink():
        current = inspect_database(workspace)
        if current["schema_upgrade_required"]:
            backup_directory = path.parent / "backups"
            backup_directory.mkdir(mode=0o700, exist_ok=True)
            backup = backup_directory / (
                "pre-baseline-schema" + str(current["schema_version"]) + "-" + uuid4().hex + ".sqlite3"
            )
            with database_connection(path, readonly=True) as source:
                with database_connection(backup) as target:
                    source.backup(target)
                    if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("Backup integrity check failed; migration was not started.")
            backup.chmod(0o600)
            with database_connection(path) as connection:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                    if version == 1:
                        _intake_schema(connection)
                        version = 2
                    if version == 2:
                        _apply_sql(connection, "003_baseline.sql")
                        version = 3
                    if version == 3:
                        _library_schema(connection)
                        version = 4
                    if version == 4:
                        _history_evidence(connection)
                    elif version != SCHEMA_VERSION:
                        raise ValueError("Schema changed; no migration or reset was performed.")
        return inspect_database(workspace)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise ValueError("The development data directory must not be a symbolic link.")
    descriptor = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    with database_connection(path) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _apply_sql(connection, "001_foundation.sql")
            connection.execute(
                "INSERT INTO application_metadata VALUES (1, ?, ?)",
                (uuid4().hex, datetime.now(timezone.utc).isoformat()),
            )
            _intake_schema(connection)
            _apply_sql(connection, "003_baseline.sql")
            _library_schema(connection)
            _history_evidence(connection)
    return inspect_database(workspace)
