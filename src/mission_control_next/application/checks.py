"""Starts and manages guided checks and provider comparisons."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.workspace import Json, WORKSPACE


def start_journey(
    project: str,
    original: Json,
    target: Json,
    task: str = "",
    provider: str = "codex",
    revision: Optional[str] = None,
    options: Json = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Create a guided check for the selected source, platform route, and model."""
    from mission_control_next.workflow.guided.journey import start

    return start(workspace, project, original, target, task, provider, revision, options)


def decide_journey(
    identifier: str,
    decision_hash: str,
    decision: str,
    actor: str,
    feedback: str = "",
    options: Json = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Record a person's review decision against the exact guided state they saw."""
    from mission_control_next.workflow.guided.journey import decide

    return decide(workspace, identifier, decision_hash, decision, actor, feedback, options)


def control_journey(identifier: str, action: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Apply the requested pause, resume, or cancellation to the saved guided check."""
    from mission_control_next.workflow.guided.journey import control

    return control(workspace, identifier, action, actor)


def prepare_original_recheck(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Prepare a comparison of the accepted source on its original platform."""
    from mission_control_next.workflow.guided import original_recheck

    return original_recheck.prepare(workspace, identifier)


def select_journey_model(
    identifier: str,
    decision_hash: str,
    provider: str,
    model: Optional[str],
    workspace: Path = WORKSPACE,
    effort: Optional[str] = None,
) -> Json:
    """Record which provider, model, and effort the person chose for this check."""
    from mission_control_next.workflow.guided.journey import select_model

    return select_model(workspace, identifier, decision_hash, provider, model, effort)


def compare_journey(
    identifier: str,
    workspace: Path = WORKSPACE,
    provider: str = "claude",
    model: Optional[str] = None,
    effort: Optional[str] = None,
) -> Json:
    """Open a peer check so a second model can be compared on shared inputs."""
    from mission_control_next.workflow.guided.journey import comparison

    return comparison(workspace, identifier, provider, model, effort)


def decide_journeys(
    identifiers: Json,
    decision_hashes: Json,
    decision: str,
    actor: str,
    workspace: Path = WORKSPACE,
    options: Json = None,
) -> Json:
    """Apply the same reviewed choice to both sides of a guided comparison."""
    from mission_control_next.workflow.guided.journey import decide_both

    return decide_both(workspace, identifiers, decision_hashes, decision, actor, options=options)


def comparison_availability(refresh: Json = False, workspace: Path = WORKSPACE) -> Json:
    """Report whether the workspace is ready to compare the two model providers."""
    from mission_control_next.workflow.workspace.comparison import availability

    return availability(workspace, refresh)


def comparison_mode(enabled: bool, workspace: Path = WORKSPACE) -> Json:
    """Record whether the person enabled provider comparisons for this workspace."""
    from mission_control_next.workflow.workspace.comparison import set_mode

    return set_mode(workspace, enabled)


def prepare_comparison(
    project: str, revision: Optional[str] = None, attempt: Json = None, workspace: Path = WORKSPACE
) -> Json:
    """Prepare the common evidence and provider choices for review before a comparison."""
    from mission_control_next.workflow.workspace.comparison import prepare

    return prepare(workspace, project, revision, attempt)


def create_comparison(
    project: str,
    approved_hash: str,
    actor: str,
    revision: Optional[str] = None,
    attempt: Json = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Start a reviewed comparison against the specified project revision and attempt."""
    from mission_control_next.workflow.workspace.comparison import create

    return create(workspace, project, approved_hash, actor, revision, attempt)


def open_comparison(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Read the retained comparison session for the project page."""
    from mission_control_next.workflow.workspace.comparison import open_session

    return open_session(workspace, identifier)
