"""Append-only baseline journal and atomic one-use claims, in the intake DB."""

from typing import Any
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from mission_control_next.storage import workflow_scope as scope
import hashlib
import json
import sqlite3
from uuid import uuid4

from mission_control_next.storage.identities import encoded
from mission_control_next.storage.identities import identity
from mission_control_next.storage.project_store import IntegrityError, current_read_snapshot
from mission_control_next.storage.project_store import _blob
from mission_control_next.storage.project_store import _put_blob
from mission_control_next.storage.project_store import _read_connection
from mission_control_next.storage.database import database_path, database_connection
from mission_control_next.storage.database import initialize_database
from mission_control_next.storage.database import inspect_database
from mission_control_next.storage.database import SCHEMA_VERSION


# Every read of a saved record re-checks its content against the hash stored beside it. That
# check rebuilds the record's canonical text and hashes it, and one page refresh reads the same
# records about fifteen times over, so it was the largest single cost of answering the page.
# A record never changes once written, so a text that has passed the check is remembered by a
# fingerprint of that exact text; the same text is not re-checked, and any other text (an
# altered row included) still gets the full check.
_VERIFIED: set[Any] = set()
# While one answer is being built, the same project's records are wanted many times over. This
# holds them for the length of that one answer only (never between answers), and is emptied the
# moment anything is written, so a read can never miss a record saved during the same answer.
from contextvars import ContextVar

_read_memo = ContextVar("journal_read_memo", default=None)
_VERIFIED_LIMIT = 200000


def _record(row: Any) -> Any:
    text = row["document_json"]
    value = json.loads(text)
    seen = (row["document_sha256"], hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=16).digest())
    if seen not in _VERIFIED:
        if identity(value) != row["document_sha256"]:
            raise IntegrityError("Baseline journal content differs from its saved hash.")
        if len(_VERIFIED) >= _VERIFIED_LIMIT:
            _VERIFIED.clear()
        _VERIFIED.add(seen)
    record = dict(
        id=row["id"],
        revision_id=row["revision_id"],
        kind=row["kind"],
        parent_id=row["parent_id"],
        document=value,
        sha256=row["document_sha256"],
    )
    if row["kind"] in {"journey-state", "journey-execution-result", "journey-decision"}:
        record["created_at_utc"] = row["created_at_utc"]
    branch = scope.branch_of(row["unique_key"])
    if branch:
        record["workflow_branch"] = branch
    return record


def records(workspace: Any, revision: Any) -> Any:
    """List saved workflow records visible for a project revision."""
    # Within one answer (see _read_memo) the same revision's records are asked for again and
    # again; they are read once. Only when no branch scope is active, so visibility is the same
    # for every caller.
    memo = _read_memo.get() if scope.active() is None else None
    key = ("revision", str(workspace), revision)
    if memo is not None and key in memo:
        return list(memo[key])
    state = inspect_database(workspace)
    if state.get("schema_version", 0) < SCHEMA_VERSION:
        return []
    with _read_connection(workspace) as connection:
        rows = connection.execute("SELECT * FROM baseline_records WHERE revision_id=? ORDER BY rowid", (revision,))
        found = [r for r in (_record(row) for row in rows) if scope.visible(r)]
    if memo is not None:
        memo[key] = found
    return list(found)


def journey_questions(workspace: Path, identifier: Any, revisions: Any) -> Any:
    """Keep insertion order across child revisions, including a return to the original."""
    slots = ",".join("?" for _ in revisions)
    with _read_connection(workspace) as connection:
        rows = connection.execute(
            f"SELECT * FROM baseline_records WHERE kind='explanation-request' AND revision_id IN ({slots}) "
            "AND json_extract(document_json,'$.context.journey_id')=? ORDER BY rowid",
            (*revisions, identifier),
        )
        return [record for record in map(_record, rows) if scope.visible(record)]


def observed_model(workspace: Path, selection: Any, model: Any) -> Any:
    """Confirm only a validated local response for this exact account and model."""
    if not selection or not model or inspect_database(workspace).get("schema_version") != SCHEMA_VERSION:
        return False
    with _read_connection(workspace) as connection:
        rows = connection.execute(
            "SELECT r.* FROM baseline_records r WHERE r.kind='repair-response' "
            "AND json_extract(r.document_json,'$.metadata.connection.id')=? "
            "AND json_extract(r.document_json,'$.metadata.model')=? "
            "AND EXISTS (SELECT 1 FROM baseline_records p WHERE p.parent_id=r.parent_id AND p.kind='repair-result')",
            (selection, model),
        )
        return any(_record(row)["document"]["metadata"]["model"] == model for row in rows)


def get(workspace: Any, identifier: Any, kind: Any = None) -> Any:
    """Read a saved record by identity and check its expected kind."""
    with _read_connection(workspace) as connection:
        row = connection.execute("SELECT * FROM baseline_records WHERE id=?", (identifier,)).fetchone()
        if row is None or kind and row["kind"] != kind:
            raise ValueError("Saved baseline record not found or has the wrong kind.")
        value = _record(row)
        scope.assert_read(value)
        return value


def append(
    workspace: Any,
    revision: Any,
    kind: Any,
    document: Any,
    *,
    parent: Any = None,
    key: Any = None,
    identifier: Any = None,
    blobs: Any = None,
) -> Any:
    """Save a workflow record and any linked evidence with retry-safe identity checks."""
    memo = _read_memo.get()
    if memo is not None:
        memo.clear()
    """Reserve unique keys before external effects. Identical writes are idempotent."""
    if scope.active():
        key = scope.record_key(key)
    initialize_database(workspace)
    with database_connection(database_path(workspace)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if scope.active():
                scope.assert_revision(connection, scope.active()["project_id"], revision, writing=True)
            if key:
                existing = connection.execute("SELECT * FROM baseline_records WHERE unique_key=?", (key,)).fetchone()
                if existing:
                    record = _record(existing)
                    if (
                        record["document"] != document
                        or record["revision_id"] != revision
                        or record["kind"] != kind
                        or record["parent_id"] != parent
                    ):
                        raise ValueError("One-use record already exists; reopen/reconcile it. No retry was performed.")
                    return record, False
            if parent:
                row = connection.execute("SELECT revision_id FROM baseline_records WHERE id=?", (parent,)).fetchone()
                if row is None or row[0] != revision:
                    raise IntegrityError("Parent belongs to a different revision.")
            if kind in ("claim", "analysis-claim", "build-claim", "verification-claim"):
                history = [
                    r
                    for r in (
                        _record(row)
                        for row in connection.execute("SELECT * FROM baseline_records WHERE revision_id=?", (revision,))
                    )
                    if scope.visible(r)
                ]
                if kind == "build-claim" and any(
                    r["kind"] == "cached-build-association" and r["parent_id"] == parent for r in history
                ):
                    raise ValueError(
                        "Cached target artifact already selected for this scope; no fresh build claim was created."
                    )
                if kind == "claim" and any(r["kind"] == "result" and r["document"].get("frozen") for r in history):
                    raise ValueError("A successful baseline is already frozen; reopen it.")
                completed = {
                    r["parent_id"]
                    for r in history
                    if r["kind"] in ("result", "analysis-result", "build-result", "verification-result")
                }
                if any(
                    r["kind"] in ("claim", "analysis-claim", "build-claim", "verification-claim")
                    and r["id"] not in completed
                    for r in history
                ):
                    raise ValueError("Another plan has an unresolved dispatch for this revision; reconcile it first.")
                if kind in ("build-claim", "verification-claim"):
                    current = next(r for r in history if r["id"] == parent)
                    plans = {
                        r["id"]
                        for r in history
                        if r["kind"] == current["kind"]
                        and r["document"].get("planning_sha256") == current["document"].get("planning_sha256")
                    }
                    claims = {r["id"] for r in history if r["parent_id"] in plans and r["kind"] == kind}
                    if any(
                        r["parent_id"] in claims
                        and r["kind"] == kind.replace("claim", "result")
                        and (r["document"]["summary"].get("succeeded") or r["document"]["summary"].get("verified"))
                        for r in history
                    ):
                        raise ValueError(
                            "An identical target operation already succeeded; reopen its preserved result. No second job was submitted."
                        )
            if kind in ("repair-request", "translation-request"):
                history = [
                    r
                    for r in (
                        _record(row)
                        for row in connection.execute("SELECT * FROM baseline_records WHERE revision_id=?", (revision,))
                    )
                    if scope.visible(r)
                ]
                answered = {
                    r["parent_id"]
                    for r in history
                    if r["kind"] in ("repair-response", "repair-failure", "translation-response", "translation-failure")
                }
                if any(
                    r["kind"] in ("repair-request", "translation-request")
                    and r["id"] not in answered
                    and r["document"].get("journey_id") == document.get("journey_id")
                    for r in history
                ):
                    raise ValueError(
                        "A repair/translation model request is already pending for this revision; reopen it without repeating inference."
                    )
            if (
                kind == "cached-build-association"
                and connection.execute(
                    "SELECT 1 FROM baseline_records WHERE parent_id=? AND kind='build-claim'", (parent,)
                ).fetchone()
            ):
                raise ValueError(
                    "This build already has a dispatch claim; resume it instead of changing to cache reuse."
                )
            identifier = identifier or uuid4().hex
            for digest, raw in (blobs or {}).items():
                if _put_blob(connection, raw) != digest:
                    raise IntegrityError("Evidence blob hash mismatch; import rolled back.")
            connection.execute(
                "INSERT INTO baseline_records VALUES (?,?,?,?,?,?,?,?)",
                (
                    identifier,
                    revision,
                    kind,
                    parent,
                    key,
                    encoded(document).decode(),
                    identity(document),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            connection.executemany(
                "INSERT INTO journal_blobs VALUES (?,?)", ((identifier, digest) for digest in blobs or ())
            )
            if kind == "journey-state" and document.get("stage") == "complete":
                from mission_control_next.storage.library import retain_result

                retain_result(connection, document["journey_id"], identifier)
    return get(workspace, identifier), True


def blob(workspace: Path, digest: str) -> Any:
    """Read and verify the saved bytes associated with an evidence digest."""
    with _read_connection(workspace) as connection:
        return _blob(connection, digest)


def child(workspace: Any, record: Any, kind: Any) -> Any:
    """Find the saved child of the given kind for a workflow record."""
    snapshot = current_read_snapshot(workspace)
    if snapshot is None or scope.active() is not None:
        matches = [
            r for r in records(workspace, record["revision_id"]) if r["parent_id"] == record["id"] and r["kind"] == kind
        ]
    else:
        revision = record["revision_id"]
        if revision not in snapshot.journal_children:
            children: dict[Any, Any] = {}
            for child_record in records(workspace, revision):
                pair = (child_record["parent_id"], child_record["kind"])
                children.setdefault(pair, []).append(child_record)
            snapshot.journal_children[revision] = children
        matches = deepcopy(snapshot.journal_children[revision].get((record["id"], kind), []))
    if len(matches) > 1:
        raise IntegrityError("Ambiguous one-use baseline child record.")
    return matches[0] if matches else None
