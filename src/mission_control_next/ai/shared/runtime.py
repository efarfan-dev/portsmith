"""Durable one-use model attempts and request-local cancellation/progress."""

from typing import Any, Callable, Iterator
from pathlib import Path

from contextlib import contextmanager
from threading import Event, Lock
import time
from mission_control_next.ai.shared.pricing import claude_quote
from mission_control_next.storage import workflow_scope as scopes
from mission_control_next.storage.identities import sha256
from mission_control_next.ai.shared.context_memory import request_bytes
from mission_control_next.workflow.records import journal
from mission_control_next.ai.shared import events

_running: dict[tuple[str, str], Event] = {}
_lock = Lock()


def cancel(workspace: Path, identifier: str) -> dict[str, Any]:
    """Request cancellation for a saved model operation without assuming a remote outcome."""
    saved = journal.get(workspace, identifier)
    if saved["kind"] not in (
        "repair-request",
        "translation-request",
        "advice-request",
        "annotation-request",
        "explanation-request",
    ):
        raise ValueError("Cancel an exact model request, not a compiler/execution review.")
    history = journal.records(workspace, saved["revision_id"])
    if any(r["parent_id"] == identifier and r["kind"].endswith(("-response", "-failure", "-result")) for r in history):
        return dict(state="Already terminal; saved result retained", request_id=identifier, canceled=False)
    doc = dict(
        request_id=identifier,
        request_sha256=saved["sha256"],
        state="Cancellation requested; remote completion may be uncertain",
        no_retry=True,
    )
    journal.append(
        workspace,
        saved["revision_id"],
        "provider-cancellation",
        doc,
        parent=identifier,
        key="provider-cancellation:" + identifier,
    )
    with _lock:
        token = _running.get((str(workspace), identifier))
        if token:
            token.set()
    return dict(
        state="Cancellation requested",
        request_id=identifier,
        canceled=True,
        remote_outcome="Not assumed; inspect preserved attempt before new work",
    )


@contextmanager
def attempt(workspace: Path, document: Any) -> Iterator[tuple[Event, Callable[..., None]]]:
    """Track request progress, cancellation, and delivery evidence for one model attempt."""
    context = document.get("context", document)
    revision = context.get("revision_id")
    matches = [
        r
        for r in journal.records(workspace, revision)
        if r["kind"]
        in ("repair-request", "translation-request", "advice-request", "annotation-request", "explanation-request")
        and r["document"] == document
    ]
    if len(matches) != 1:
        raise ValueError("A model request requires one exact saved request before provider invocation.")
    from mission_control_next.workflow.workspace.comparison import check_initial_context

    check_initial_context(workspace, document)
    from mission_control_next.ai.shared import model_operations

    operation = model_operations.current()
    saved = matches[0]
    identifier = saved["id"]
    provider = scopes.active()["provider"] if scopes.active() else document["codex_connection"].get("provider", "codex")
    token = operation["cancel"] if operation else Event()
    started = time.monotonic()
    if operation:
        journal.append(
            workspace,
            revision,
            "model-operation-request",
            dict(operation_id=operation["record"]["id"], request_id=identifier, request_sha256=saved["sha256"]),
            parent=operation["record"]["id"],
            key="model-operation-request:" + operation["record"]["id"],
        )
    if token.is_set():
        raise ValueError("Canceled before provider invocation; no source was sent.")
    if journal.child(workspace, saved, "provider-cancellation"):
        raise ValueError("This request was canceled before invocation; it will not be resent.")
    _, created = journal.append(
        workspace,
        revision,
        "provider-attempt",
        dict(
            request_id=identifier,
            provider=provider,
            model=context.get("model"),
            payload_sha256=sha256(request_bytes(document)),
            state="One-use provider attempt",
            tools="disabled",
        ),
        parent=identifier,
        key="provider-attempt:" + identifier,
    )
    if not created:
        raise ValueError("This provider attempt is already reserved. Reopen it; no retry or fallback.")
    with _lock:
        _running[(str(workspace), identifier)] = token
    journey_id = document.get("journey_id") or context.get("journey_id")
    observation = {}
    last_status: list[Any] = [None, started]

    def progress(state: str, **fields: Any) -> None:
        events.progress(identifier, state)
        if not journey_id:
            return
        observation.update(
            {
                k: v
                for k, v in fields.items()
                if k
                in (
                    "reported_model",
                    "thread_id",
                    "turn_id",
                    "model_source",
                    "stream_bytes",
                    "stderr_bytes",
                    "usage",
                    "usage_complete",
                    "provider_request_id",
                    "estimated_cost_usd",
                    "estimated_credits_micros",
                )
            }
        )
        if provider == "claude" and (
            "usage" in fields
            or "estimated_cost_usd" in fields
            or ("reported_model" in fields and observation.get("usage"))
        ):
            observation["token_cost"] = claude_quote(
                observation.get("reported_model") or context.get("model"),
                observation.get("usage"),
                observation.get("estimated_cost_usd"),
                observation.get("usage_complete"),
            )
        now = time.monotonic()
        if fields or (state != last_status[0] and now - last_status[1] >= 3):
            journal.append(
                workspace,
                revision,
                "provider-observation",
                dict(
                    journey_id=journey_id,
                    request_id=identifier,
                    state=state,
                    elapsed_seconds=now - started,
                    **observation,
                ),
                parent=identifier,
            )
            last_status[:] = [state, now]

    try:
        events.bind_request(identifier, provider, scopes.active()["session_id"] if scopes.active() else None)
        yield token, progress
    except Exception as e:
        journal.append(
            workspace,
            revision,
            "provider-attempt-status",
            dict(
                state=getattr(e, "state", "canceled" if token.is_set() else "failed"),
                request_id=identifier,
                elapsed_seconds=time.monotonic() - started,
                no_retry=True,
                **observation,
            ),
            parent=identifier,
            key="provider-attempt-status:" + identifier,
        )
        raise
    else:
        journal.append(
            workspace,
            revision,
            "provider-attempt-status",
            dict(
                state="Response received; validation and human review remain separate",
                request_id=identifier,
                elapsed_seconds=time.monotonic() - started,
                no_retry=True,
                **observation,
            ),
            parent=identifier,
            key="provider-attempt-status:" + identifier,
        )
    finally:
        with _lock:
            _running.pop((str(workspace), identifier), None)
