"""Atomic immutable project intake in the independent development database.

File bytes live in content-addressed SQLite blobs for this increment, so source,
original upload, manifest and inspection commit together. No extraction occurs.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterator, Optional
import json
import sqlite3
from uuid import uuid4

from mission_control_next.storage import workflow_scope
import mission_control_next.file_handling.policy as file_policy
from mission_control_next.storage.identities import encoded
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.identities import source_tree
from mission_control_next.storage.database import SCHEMA_VERSION
from mission_control_next.storage.database import database_path, database_connection
from mission_control_next.storage.database import initialize_database
from mission_control_next.storage.database import inspect_database

if TYPE_CHECKING:
    from mission_control_next.file_handling.validation import ValidatedUpload


class IntegrityError(ValueError):
    """Signal that saved project data failed its integrity checks."""

    pass


@dataclass
class ProjectReadSnapshot:
    """Keep related project reads on one consistent database view."""

    path: Path
    connection: sqlite3.Connection
    completed_plans: dict[str, dict[str, Any]] = field(default_factory=dict)
    journal_children: dict[str, dict[tuple[Optional[str], str], list[dict[str, Any]]]] = field(default_factory=dict)


_snapshot: ContextVar[Optional[ProjectReadSnapshot]] = ContextVar("mission_control_project_read_snapshot", default=None)


def current_read_snapshot(workspace: Path) -> Optional[ProjectReadSnapshot]:
    """Return the active read snapshot only for the requested workspace."""
    snapshot = _snapshot.get()
    if snapshot is not None and snapshot.path == database_path(workspace):
        return snapshot
    return None


@contextmanager
def read_project_snapshot(workspace: Path) -> Iterator[None]:
    """Hold one read transaction while assembling a single inventory row."""
    with _read_connection(workspace) as connection:
        token = _snapshot.set(ProjectReadSnapshot(database_path(workspace), connection))
        try:
            yield
        finally:
            _snapshot.reset(token)


@contextmanager
def _read_connection(workspace: Path) -> Iterator[sqlite3.Connection]:
    snapshot = current_read_snapshot(workspace)
    if snapshot is not None:
        yield snapshot.connection
        return
    state = inspect_database(workspace)
    if not state["initialized"] or state["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Initialize this workspace before opening saved projects.")
    with database_connection(database_path(workspace), readonly=True) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        yield connection


def _put_blob(connection: sqlite3.Connection, raw: bytes) -> str:
    digest = sha256(raw)
    old = connection.execute("SELECT data FROM blobs WHERE sha256=?", (digest,)).fetchone()
    if old is not None and bytes(old[0]) != raw:
        raise IntegrityError("Existing blob differs from its content hash; no project was saved.")
    connection.execute("INSERT OR IGNORE INTO blobs VALUES (?, ?, ?)", (digest, len(raw), raw))
    return digest


def save_project(
    workspace: Path,
    upload: "ValidatedUpload",
    inspection: dict[str, Any],
    name: Optional[str] = None,
    *,
    draft: bool = False,
    intake_key: Optional[str] = None,
    original: Optional[str] = "",
    target: Optional[str] = "",
) -> dict[str, Any]:
    """Save an accepted upload and its inspection as a project revision."""
    if inspection["tree_sha256"] != upload.tree_sha256:
        raise IntegrityError("Inspection belongs to a different source tree.")
    name = name if name is not None else upload.filename
    if not isinstance(name, str) or not name.strip() or len(name) > 160 or any(ord(c) < 32 for c in name):
        raise ValueError("Choose a readable project name of at most 160 characters.")
    initialize_database(workspace)
    project, revision = uuid4().hex, uuid4().hex
    created = datetime.now(timezone.utc).isoformat()
    with database_connection(database_path(workspace)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if intake_key:
                import re

                if not draft or not re.fullmatch(r"[0-9a-f]{32}", intake_key):
                    raise ValueError("Invalid draft upload identity.")
                existing = connection.execute(
                    "SELECT p.id,s.tree_sha256 FROM project_retention t JOIN projects p ON p.id=t.project_id "
                    "JOIN source_revisions s ON s.project_id=p.id AND s.parent_id IS NULL WHERE t.intake_key=?",
                    (intake_key,),
                ).fetchone()
                if existing:
                    if existing[1] != upload.tree_sha256:
                        raise ValueError("The draft upload identity belongs to another source.")
                    return open_project(workspace, existing[0])
            connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?)", (project, name, created, revision))
            if draft:
                connection.execute(
                    "INSERT INTO project_retention VALUES (?,?,?,?,?)",
                    (project, "draft", intake_key, original or "", target or ""),
                )
            connection.execute(
                "INSERT INTO source_revisions VALUES (?, ?, NULL, ?, ?, ?)",
                (revision, project, upload.tree_sha256, encoded(upload.tree).decode(), created),
            )
            for path, raw in upload.files.items():
                digest = _put_blob(connection, raw)
                connection.execute("INSERT INTO revision_files VALUES (?, ?, ?)", (revision, path, digest))
            for directory in upload.directories:
                connection.execute("INSERT INTO revision_directories VALUES (?, ?)", (revision, directory))
            connection.execute(
                "INSERT INTO uploads VALUES (?, ?, ?, ?, ?, ?)",
                (
                    uuid4().hex,
                    revision,
                    upload.filename,
                    upload.kind,
                    _put_blob(connection, upload.original),
                    file_policy.VERSION,
                ),
            )
            connection.execute(
                "INSERT INTO inspections VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    uuid4().hex,
                    revision,
                    inspection["version"],
                    inspection["classification_policy"],
                    identity(inspection),
                    encoded(inspection).decode(),
                    created,
                ),
            )
    return open_project(workspace, project)


def _blob(connection: sqlite3.Connection, digest: str) -> bytes:
    row = connection.execute("SELECT size,data FROM blobs WHERE sha256=?", (digest,)).fetchone()
    if row is None or len(row[1]) != row[0] or sha256(bytes(row[1])) != digest:
        raise IntegrityError(
            "Saved file/upload blob is missing or differs from its hash. Preserve the database for recovery."
        )
    return bytes(row[1])


def _report(row: Optional[sqlite3.Row], tree_sha256: str) -> dict[str, Any]:
    if row is None:
        raise IntegrityError("Saved inspection is missing.")
    try:
        report = json.loads(row["report_json"])
        valid = (
            identity(report) == row["report_sha256"]
            and report["tree_sha256"] == tree_sha256
            and isinstance(report["project_type"], str)
        )
    except (ValueError, TypeError, KeyError, RecursionError):
        valid = False
    if not valid:
        raise IntegrityError("Saved inspection differs from its source-bound hash.")
    return report


def _load(
    workspace: Path, project_id: str, revision_id: Optional[str] = None
) -> tuple[dict[str, Any], dict[str, bytes], bytes]:
    with _read_connection(workspace) as connection:
        project = connection.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if project is None:
            raise ValueError("Project not found in this workspace. Use the exact ID from 'projects'.")
        selected = revision_id or workflow_scope.current_revision(connection, project_id) or project["current_revision"]
        workflow_scope.assert_revision(connection, project_id, selected)
        revision = connection.execute(
            "SELECT * FROM source_revisions WHERE id=? AND project_id=?", (selected, project_id)
        ).fetchone()
        if revision is None:
            raise ValueError("Revision does not belong to this project.")
        rows = connection.execute(
            "SELECT path,blob_sha256 FROM revision_files WHERE revision_id=? ORDER BY path", (revision["id"],)
        ).fetchall()
        files = {r["path"]: _blob(connection, r["blob_sha256"]) for r in rows}
        directories = [
            r[0]
            for r in connection.execute(
                "SELECT path FROM revision_directories WHERE revision_id=? ORDER BY path", (revision["id"],)
            )
        ]
        tree = source_tree(files, directories)
        if json.loads(revision["manifest_json"]) != tree or identity(tree) != revision["tree_sha256"]:
            raise IntegrityError("Saved revision manifest differs from its file bytes. No source was rewritten.")
        inspection = connection.execute("SELECT * FROM inspections WHERE revision_id=?", (revision["id"],)).fetchone()
        report = _report(inspection, revision["tree_sha256"])
        upload = connection.execute("SELECT * FROM uploads WHERE revision_id=?", (revision["id"],)).fetchone()
        if upload is None:
            raise IntegrityError("Original upload record is missing.")
        original = _blob(connection, upload["blob_sha256"])
        view: dict[str, Any] = {
            "project": dict(project),
            "revision": {k: revision[k] for k in revision.keys() if k != "manifest_json"},
            "manifest": tree,
            "upload": dict(upload),
            "inspection": report,
            "workflow": {
                "stage": "upload_inspect",
                "state": "Inspected; requirements need review",
                "next_action": "Review the reported requirements and prepare an original-platform baseline plan.",
                "baseline": "Not run",
                "analysis": "Not run",
                "repair": "Not run",
                "build": "Not run",
                "verification": "Not run",
            },
        }
    if workflow_scope.active():
        view["workflow_branch"] = {
            k: workflow_scope.active()[k] for k in ("session_id", "provider", "original_revision")
        }
        view["project"]["current_revision"] = view["revision"]["id"]
    return view, files, original


def open_project(workspace: Path, project_id: str, revision_id: Optional[str] = None) -> dict[str, Any]:
    """Read the current or selected saved revision of a project."""
    return _load(workspace, project_id, revision_id)[0]


def rename(workspace: Path, project_id: str, name: object) -> dict[str, Any]:
    """Save a new project display name without changing its source revision."""
    if not isinstance(name, str) or not name.strip() or len(name) > 160 or any(ord(c) < 32 for c in name):
        raise ValueError("Use a readable project name of at most 160 characters.")
    open_project(workspace, project_id)
    with database_connection(database_path(workspace)) as connection:
        with connection:
            connection.execute("UPDATE projects SET name=? WHERE id=?", (name.strip(), project_id))
    return open_project(workspace, project_id)


def read_file(workspace: Path, project_id: str, path: str, revision_id: Optional[str] = None) -> bytes:
    """Read source bytes from the requested saved project revision."""
    _, files, _ = _load(workspace, project_id, revision_id)
    if path not in files:
        raise ValueError("File is absent from this exact project revision.")
    return files[path]


def original_upload(workspace: Path, project_id: str) -> bytes:
    """Return the original accepted upload preserved for the project."""
    return _load(workspace, project_id)[2]


def list_projects(workspace: Path) -> list[dict[str, Any]]:
    """List the projects available in the workspace database."""
    state = inspect_database(workspace)
    if not state["initialized"] or state["schema_version"] < SCHEMA_VERSION:
        return []
    with _read_connection(workspace) as connection:
        rows = connection.execute(
            "SELECT p.id,p.name,p.created_at_utc,p.current_revision,r.tree_sha256,i.report_json,i.report_sha256 "
            "FROM projects p LEFT JOIN source_revisions r ON r.id=p.current_revision AND r.project_id=p.id "
            "LEFT JOIN inspections i ON i.revision_id=r.id ORDER BY p.created_at_utc,p.id"
        ).fetchall()
        return [
            {k: row[k] for k in ("id", "name", "created_at_utc", "current_revision", "tree_sha256")}
            | {"project_type": _report(row, row["tree_sha256"])["project_type"]}
            for row in rows
        ]
