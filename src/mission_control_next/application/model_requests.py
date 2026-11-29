"""Prepares, requests, and reopens model advice, annotations, and explanations."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.workspace import Json, WORKSPACE


def prepare_test_advice(
    project: str, platform: Json, revision: Optional[str] = None, options: Json = None, workspace: Path = WORKSPACE
) -> Json:
    """Assemble the original-platform evidence that bounds a model's test advice."""
    from mission_control_next.ai.codex.test_planner import prepare

    return prepare(workspace, project, platform=platform, revision=revision, options=options)


def retrieve_memory(
    project: str,
    revision: Optional[str] = None,
    query: Json = None,
    max_items: Json = 6,
    max_bytes: Json = 12288,
    workspace: Path = WORKSPACE,
) -> Json:
    """Find relevant retained project decisions and evidence within the requested limits."""
    from mission_control_next.storage.memory import retrieve

    return retrieve(workspace, project, revision=revision, query=query, max_items=max_items, max_bytes=max_bytes)


def memory_source(project: str, revision: Optional[str], record: Json, workspace: Path = WORKSPACE) -> Json:
    """Resolve a project memory item to its retained source record."""
    from mission_control_next.storage.memory import source

    return source(workspace, project, revision, record)


def codex_request_context(
    project: str, identifier: str, revision: Optional[str] = None, workspace: Path = WORKSPACE
) -> Json:
    """Read the exact context preserved with a prior Codex request."""
    from mission_control_next.ai.shared.context_memory import saved_request

    return saved_request(workspace, project, identifier, revision)


def suggest_tests(
    project: str,
    platform: Json,
    approved_source_hash: str,
    revision: Optional[str] = None,
    options: Json = None,
    workspace: Path = WORKSPACE,
    *,
    answers: Json = None,
) -> Json:
    """Ask for test advice using the exact source context approved by the person."""
    from mission_control_next.ai.codex.test_planner import suggest

    return suggest(
        workspace,
        project,
        platform=platform,
        approved_source_hash=approved_source_hash,
        revision=revision,
        options=options,
        answers=answers,
    )


def open_translation(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen the model's retained proposal for translating source text."""
    from mission_control_next.ai.shared.translation import reopen

    return reopen(workspace, identifier)


def prepare_annotations(
    project: str, revision: Optional[str] = None, paths: Optional[list[str]] = None, workspace: Path = WORKSPACE
) -> Json:
    """Collect a reviewable source context for a model's reading annotations."""
    from mission_control_next.ai.shared.reading_view import prepare

    return prepare(workspace, project, revision=revision, paths=paths)


def request_annotations(
    project: str,
    approved_source_hash: str,
    actor: str,
    revision: Optional[str] = None,
    paths: Optional[list[str]] = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Request annotations for the source context the person reviewed."""
    from mission_control_next.ai.shared.reading_view import request

    return request(workspace, project, approved_source_hash, actor=actor, revision=revision, paths=paths)


def open_annotations(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen the reading annotations retained for a source revision."""
    from mission_control_next.ai.shared.reading_view import reopen

    return reopen(workspace, identifier)


def cancel_model_request(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Stop an active legacy model request by its retained identifier."""
    from mission_control_next.ai.shared.runtime import cancel

    return cancel(workspace, identifier)


def cancel_model_operation(identifier: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Record who canceled the selected model operation before interrupting it."""
    from mission_control_next.ai.shared.model_operations import cancel

    return cancel(workspace, identifier, actor)


def model_operation(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Read the current state of a model operation for callers following its progress."""
    from mission_control_next.ai.shared.model_operations import status

    return status(workspace, identifier)


def prepare_explanation(
    project: str,
    question: str,
    revision: Optional[str] = None,
    path: Optional[str] = None,
    line: Json = None,
    workspace: Path = WORKSPACE,
    *,
    journey_id: Optional[str] = None,
    selection: Json = None,
    followup: Json = None,
    greeting: Json = None,
) -> Json:
    """Assemble the source selection and retained evidence relevant to the person's question."""
    from mission_control_next.ai.shared.explanation import prepare

    return prepare(
        workspace,
        project,
        question,
        revision,
        path,
        line,
        journey_id=journey_id,
        selection=selection,
        followup=followup,
        greeting=greeting,
    )


def request_explanation(
    project: str,
    question: str,
    approved_source_hash: str,
    actor: str,
    revision: Optional[str] = None,
    path: Optional[str] = None,
    line: Json = None,
    workspace: Path = WORKSPACE,
    *,
    journey_id: Optional[str] = None,
    selection: Json = None,
    followup: Json = None,
    greeting: Json = None,
) -> Json:
    """Send the approved question and context to the model and retain its answer."""
    from mission_control_next.ai.shared.explanation import request

    return request(
        workspace,
        project,
        question,
        approved_source_hash,
        actor,
        revision,
        path,
        line,
        journey_id=journey_id,
        selection=selection,
        followup=followup,
        greeting=greeting,
    )


def open_explanation(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen the saved answer and evidence links for a source question."""
    from mission_control_next.ai.shared.explanation import reopen

    return reopen(workspace, identifier)
