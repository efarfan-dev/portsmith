"""start and run guided checks and model comparisons."""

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
    """new guided check for this source, route and model."""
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
    """save a person's decision against the exact state they saw."""
    from mission_control_next.workflow.guided.journey import decide

    return decide(workspace, identifier, decision_hash, decision, actor, feedback, options)


def control_journey(identifier: str, action: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """pause, resume or cancel a guided check."""
    from mission_control_next.workflow.guided.journey import control

    return control(workspace, identifier, action, actor)


def prepare_original_recheck(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """get a recheck of the accepted source on its original platform ready."""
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
    """save the provider, model and effort picked for this check."""
    from mission_control_next.workflow.guided.journey import select_model

    return select_model(workspace, identifier, decision_hash, provider, model, effort)


def compare_journey(
    identifier: str,
    workspace: Path = WORKSPACE,
    provider: str = "claude",
    model: Optional[str] = None,
    effort: Optional[str] = None,
) -> Json:
    """open a second check so another model can be compared on the same inputs."""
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
    """same decision on both sides of a comparison."""
    from mission_control_next.workflow.guided.journey import decide_both

    return decide_both(workspace, identifiers, decision_hashes, decision, actor, options=options)


def comparison_availability(refresh: Json = False, workspace: Path = WORKSPACE) -> Json:
    """can this workspace compare the two providers yet?"""
    from mission_control_next.workflow.workspace.comparison import availability

    return availability(workspace, refresh)


def comparison_mode(enabled: bool, workspace: Path = WORKSPACE) -> Json:
    """save whether comparisons are on for this workspace."""
    from mission_control_next.workflow.workspace.comparison import set_mode

    return set_mode(workspace, enabled)


def prepare_comparison(
    project: str, revision: Optional[str] = None, attempt: Json = None, workspace: Path = WORKSPACE
) -> Json:
    """get the shared evidence and choices ready for review before a comparison."""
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
    """start a reviewed comparison on this revision and attempt."""
    from mission_control_next.workflow.workspace.comparison import create

    return create(workspace, project, approved_hash, actor, revision, attempt)


def open_comparison(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """the saved comparison, for the project page."""
    from mission_control_next.workflow.workspace.comparison import open_session

    return open_session(workspace, identifier)
