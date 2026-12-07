"""per-request comparison scopes over the saved journal.

no second engine or database, no global provider switch. keys say which branch owns a record
without changing old records or run contracts.
"""

from typing import Any, Iterator, Optional
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import json
from uuid import uuid4
from datetime import datetime, timezone

from mission_control_next.storage.identities import identity, encoded

_current = ContextVar("mission_control_workflow_scope", default=None)


def active() -> Any:
    """the comparison scope for this operation."""
    return _current.get()


@contextmanager
def use(value: Any) -> Iterator[Any]:
    """run work inside the chosen provider's scope."""
    token = _current.set(deepcopy(value))
    try:
        yield _current.get()
    finally:
        _current.reset(token)


@contextmanager
def suspend() -> Iterator[Any]:
    """briefly allow work that needs the workspace outside a comparison."""
    token = _current.set(None)
    try:
        yield
    finally:
        _current.reset(token)


def branch_of(key: Optional[str]) -> Any:
    """which comparison and provider own a saved record."""
    if key and key.startswith("comparison:"):
        parts = key.split(":", 3)
        if len(parts) == 4 and len(parts[1]) == 32 and parts[2] in ("codex", "claude"):
            return dict(session_id=parts[1], provider=parts[2], id=parts[1] + ":" + parts[2])
    return None


def prefix() -> Any:
    """the current branch's part of saved record keys."""
    scope = active()
    return "comparison:" + scope["session_id"] + ":" + scope["provider"] + ":" if scope else ""


def record_key(key: Any = None) -> Any:
    """a record key scoped to the active comparison, when there is one."""
    return prefix() + (key or "record:" + uuid4().hex)


def own(record: Any) -> Any:
    """does this record belong to the active provider's branch?"""
    scope = active()
    branch = record.get("workflow_branch")
    return bool(
        scope and branch and branch["session_id"] == scope["session_id"] and branch["provider"] == scope["provider"]
    )


def visible(record: Any) -> Any:
    """may the current branch show this record?"""
    scope = active()
    if not scope:
        return not record.get("workflow_branch")
    return own(record) or record["id"] in scope["shared_records"]


def readable(record: Any) -> Any:
    """is the record visible, or allowed as history?"""
    scope = active()
    return visible(record) or bool(scope and record["id"] in scope["historical_records"])


def assert_read(record: dict) -> None:
    """stop reads from a branch that can't see the record."""
    if not readable(record):
        raise ValueError("This record belongs to another provider branch. Open its comparison history explicitly.")


def current_revision(connection: Any, project: Any) -> Any:
    """the working revision for the current branch."""
    scope = active()
    if not scope:
        return None
    if project != scope["project_id"]:
        raise ValueError("This comparison cannot open another project.")
    row = connection.execute(
        "SELECT document_json FROM baseline_records WHERE kind='comparison-selection' AND unique_key LIKE ? ORDER BY rowid DESC LIMIT 1",
        (prefix() + "selection:%",),
    ).fetchone()
    return json.loads(row[0])["revision_id"] if row else scope["original_revision"]


def assert_revision(connection: Any, project: Any, revision: Any, writing: Any = False) -> Any:
    """need a revision the current branch can see."""
    scope = active()
    if not scope:
        return
    if project != scope["project_id"]:
        raise ValueError("This comparison cannot change another project.")
    if revision == scope["original_revision"]:
        return
    if not writing and scope.get("allow_history") and revision in scope.get("historical_revisions", []):
        return
    rows = connection.execute(
        "SELECT document_json FROM baseline_records WHERE kind='comparison-selection' AND unique_key LIKE ?",
        (prefix() + "selection:%",),
    )
    if not any(json.loads(row[0])["revision_id"] == revision for row in rows):
        raise ValueError("This revision belongs to another source/provider branch.")


def advance(connection: Any, project: Any, base: Any, revision: Any) -> Any:
    """save a new working revision inside the provider's branch."""
    scope = active()
    if not scope:
        return
    if current_revision(connection, project) != base:
        raise ValueError(
            "This provider branch already selects a different revision. Reopen it; no candidate was overwritten."
        )
    doc = dict(
        project_id=project,
        session_id=scope["session_id"],
        provider=scope["provider"],
        base_revision=base,
        revision_id=revision,
    )
    connection.execute(
        "INSERT INTO baseline_records VALUES (?,?,?,?,?,?,?,?)",
        (
            uuid4().hex,
            scope["original_revision"],
            "comparison-selection",
            None,
            record_key("selection:" + base),
            encoded(doc).decode(),
            identity(doc),
            datetime.now(timezone.utc).isoformat(),
        ),
    )


def decorate_context(context: Any) -> Any:
    """tie model context to the provider, model and settings picked for the comparison."""
    scope = active()
    if not scope:
        return context
    descriptor = scope["providers"][scope["provider"]]
    return dict(
        context,
        model=descriptor["model"],
        client=descriptor["client"],
        comparison_scope=dict(
            session_id=scope["session_id"],
            provider=scope["provider"],
            original_revision=scope["original_revision"],
            conditions_sha256=scope["conditions_sha256"],
            independence="Same frozen starting evidence; other branch proposals excluded",
        ),
    )


@contextmanager
def historical_reads() -> Iterator[Any]:
    """briefly allow the saved history needed to reopen a workflow."""
    scope = active()
    if not scope:
        yield
    else:
        with use(dict(scope, allow_history=True)):
            yield
