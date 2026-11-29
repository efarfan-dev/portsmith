"""In-process actual provider activity; never a provider or execution trigger."""

from typing import Any
from functools import wraps
from pathlib import Path
from threading import Lock
import time
from uuid import uuid4

_active = {}
_lock = Lock()


def model_request(function: Any) -> Any:
    """Track a running model request so progress is visible during long operations."""

    @wraps(function)
    def wrapped(self: Any, context: Any, **kwargs: Any) -> Any:
        identifier = uuid4().hex
        version = kwargs.get("prompt_version", "")
        role = (
            "repair"
            if "repair" in version or "translation" in version
            else "explainer" if "annotation" in version or "explainer" in version else "analyst"
        )
        content = context.get("context", context)
        value = dict(
            project_id=content.get("project_id"),
            revision_id=content.get("revision_id"),
            provider="codex",
            id=identifier,
            workspace=str(Path(self.workspace).resolve()),
            role=role,
            kind="Model request",
            state="Checking provider",
            started_at=time.time(),
        )
        from mission_control_next.storage import workflow_scope

        scope = workflow_scope.active()
        if scope:
            value.update(provider=scope["provider"], comparison_session=scope["session_id"])
        import threading

        value["thread"] = threading.get_ident()
        with _lock:
            _active[identifier] = value
        try:
            return function(self, context, **kwargs)
        finally:
            with _lock:
                _active.pop(identifier, None)

    return wrapped


def active(workspace: Any, project: Any = None) -> Any:
    """Read the active model operation visible to this workspace and comparison scope."""
    name = str(Path(workspace).resolve())
    from mission_control_next.storage import workflow_scope

    scope = workflow_scope.active()
    with _lock:
        return [
            {k: v for k, v in x.items() if k not in ("workspace", "thread")}
            for x in _active.values()
            if x["workspace"] == name
            and (not project or x.get("project_id") == project)
            and (
                not scope
                or (x.get("provider") == scope["provider"] and x.get("comparison_session") == scope["session_id"])
            )
        ]


def bind_request(request_id: Any, provider: Any, session_id: Any) -> Any:
    """Associate a saved request with its live progress entry."""

    with _lock:
        # Each invocation owns its current thread/context, never the peer event.
        import threading

        for value in _active.values():
            if value.get("thread") == threading.get_ident():
                value.update(request_id=request_id, provider=provider, comparison_session=session_id)


def progress(request_id: Any, state: Any) -> Any:
    """Publish the latest progress for a running model request."""
    with _lock:
        for value in _active.values():
            if value.get("request_id") == request_id:
                value["state"] = state
