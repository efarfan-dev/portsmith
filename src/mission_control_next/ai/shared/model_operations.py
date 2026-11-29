"""Durable, cancelable asynchronous entry to existing model services.

The operation reservation precedes the owned thread. Each service still saves
its exact request before invocation. Interrupted attempts are never resubmitted.
"""

from typing import Any, Optional
from pathlib import Path

from contextvars import ContextVar, copy_context
from threading import Thread, Event, Lock
from copy import deepcopy

from mission_control_next.workflow.records import journal
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import identity

OPERATIONS = {
    "request-repair",
    "request-repair-revision",
    "suggest-tests",
    "request-annotations",
    "request-explanation",
}
_context: ContextVar[Optional[dict[str, Any]]] = ContextVar("mission_control_model_operation", default=None)
_running: dict[tuple[str, str], Event] = {}
_lock = Lock()


def current() -> Optional[dict[str, Any]]:
    """Return the background model operation governing the current work."""
    return _context.get()


def status(workspace: Path, identifier: str) -> dict[str, Any]:
    """Read a model operation's saved status, request link, and outcome."""
    record = journal.get(workspace, identifier, "model-operation")
    outcome = journal.child(workspace, record, "model-operation-outcome")
    canceled = journal.child(workspace, record, "model-operation-cancellation")
    linked = journal.child(workspace, record, "model-operation-request")
    with _lock:
        running = (str(workspace), identifier) in _running
    return dict(
        operation=record,
        outcome=outcome,
        request=linked,
        state=(
            outcome["document"]["state"]
            if outcome
            else (
                "Cancellation requested; outcome not assumed"
                if canceled
                else (
                    "Preparing or receiving the reviewed request"
                    if running
                    else "Interrupted or uncertain; inspect the saved request without repeating it"
                )
            )
        ),
        active=running,
        model_requested=bool(linked),
    )


def inventory(workspace: Path, project: str, revision: Optional[str] = None) -> list[dict[str, Any]]:
    """List model operations visible for the selected project or revision."""
    project_store.open_project(workspace, project, revision)  # refuses a project or revision that is not here
    from mission_control_next.storage import workflow_scope

    with project_store._read_connection(workspace) as connection:
        rows = connection.execute(
            "SELECT b.* FROM baseline_records b JOIN source_revisions s ON s.id=b.revision_id WHERE s.project_id=? AND b.kind='model-operation' ORDER BY b.rowid",
            (project,),
        ).fetchall()
    records = [journal._record(row) for row in rows]
    return [
        status(workspace, r["id"])
        for r in records
        if workflow_scope.visible(r) and (not revision or r["revision_id"] == revision)
    ]


def cancel(workspace: Path, identifier: str, actor: str) -> dict[str, Any]:
    """Record the owner's cancellation request for a model operation."""
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify who is canceling this exact request.")
    value = status(workspace, identifier)
    record = value["operation"]
    if value["outcome"]:
        return value
    journal.append(
        workspace,
        record["revision_id"],
        "model-operation-cancellation",
        dict(
            operation_id=identifier, actor=actor.strip(), notice="Cancellation requested; remote outcome is not assumed"
        ),
        parent=identifier,
        key="model-operation-cancellation:" + identifier,
    )
    with _lock:
        token = _running.get((str(workspace), identifier))
        if token:
            token.set()
    return status(workspace, identifier)


def schedule(workspace: Path, operation: str, arguments: dict[str, Any], actor: str) -> dict[str, Any]:
    """Save and start an approved model operation with a recoverable identity."""
    if operation not in OPERATIONS:
        raise ValueError("This operation cannot start an asynchronous model request.")
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify who approved this exact source-sharing operation.")
    args = deepcopy(arguments)
    project = args.get("project")
    revision = args.get("revision")
    if not project:
        previous = journal.get(workspace, args.get("identifier"))
        context = previous["document"].get("context", previous["document"])
        project = context["project_id"]
        revision = previous["revision_id"]
    view = project_store.open_project(workspace, project, revision)
    revision = view["revision"]["id"]
    args.setdefault("revision", revision) if "project" in args else None
    signature = identity(dict(operation=operation, arguments={k: v for k, v in args.items() if k != "actor"}))
    record, created = journal.append(
        workspace,
        revision,
        "model-operation",
        dict(
            operation=operation,
            arguments=args,
            actor=actor.strip(),
            project_id=project,
            revision_id=revision,
            notice="Exact provider request is saved by the shared service before invocation; no automatic retry",
        ),
        key="model-operation:" + signature,
    )
    if not created:
        return status(workspace, record["id"])
    token = Event()
    key = (str(workspace), record["id"])
    with _lock:
        _running[key] = token

    def run() -> None:
        from mission_control_next.web_api import server as api

        marker = _context.set(dict(record=record, cancel=token))
        try:
            if token.is_set():
                raise ValueError("Canceled before provider invocation; no source was sent.")
            value = api.call(workspace, operation, args)
            failure = value.get("failure") if isinstance(value, dict) else None
            state = (
                "Failed; inspect the retained request"
                if failure
                else "Response recorded; validation and human review remain separate"
            )
            document = dict(state=state, operation_id=record["id"], no_retry=True)
        except Exception as error:
            document = dict(
                state=(
                    "Canceled; remote outcome may be uncertain"
                    if token.is_set()
                    else "Failed; no retry or provider fallback"
                ),
                operation_id=record["id"],
                error=str(error),
                error_type=type(error).__name__,
                no_retry=True,
            )
        finally:
            journal.append(
                workspace,
                revision,
                "model-operation-outcome",
                document,
                parent=record["id"],
                key="model-operation-outcome:" + record["id"],
            )
            _context.reset(marker)
            with _lock:
                _running.pop(key, None)

    context = copy_context()
    Thread(target=lambda: context.run(run), name="mission-control-model-" + record["id"][:8], daemon=True).start()
    return status(workspace, record["id"])
