"""Reviews and promotes model-proposed changes."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.workspace import Json, WORKSPACE


def prepare_repair(
    project: str,
    analysis_plan: str,
    revision: Optional[str] = None,
    requirements: Json = None,
    editable_paths: Optional[list[str]] = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Assemble the reviewable source and analysis context for a repair request."""
    from mission_control_next.workflow.repairs.repair import prepare

    return prepare(
        workspace,
        project,
        analysis_plan=analysis_plan,
        revision=revision,
        requirements=requirements,
        editable_paths=editable_paths,
    )


def request_repair(
    project: str,
    analysis_plan: str,
    approved_source_hash: str,
    actor: str,
    revision: Optional[str] = None,
    requirements: Json = None,
    editable_paths: Optional[list[str]] = None,
    workspace: Path = WORKSPACE,
    *,
    answers: Json = None,
) -> Json:
    """Send the approved repair context to the selected model and retain the response."""
    from mission_control_next.workflow.repairs.repair import request

    return request(
        workspace,
        project,
        analysis_plan=analysis_plan,
        approved_source_hash=approved_source_hash,
        actor=actor,
        revision=revision,
        requirements=requirements,
        editable_paths=editable_paths,
        answers=answers,
    )


def open_repair(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen a saved repair request with its response, proposal, and review evidence."""
    from mission_control_next.workflow.repairs.repair import reopen

    return reopen(workspace, identifier)


def validate_repair(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Check that the retained response still satisfies the original repair contract."""
    from mission_control_next.workflow.repairs.repair import validate_saved_response

    return validate_saved_response(workspace, identifier)


def review_repair(
    identifier: str, approved_hash: str, decision: str, actor: str, feedback: str = "", workspace: Path = WORKSPACE
) -> Json:
    """Record whether the person accepted, rejected, or requested changes to the exact proposal."""
    from mission_control_next.workflow.repairs.repair import review

    return review(workspace, identifier, approved_hash, decision, actor=actor, feedback=feedback)


def request_repair_revision(
    identifier: str, approved_source_hash: str, actor: str, workspace: Path = WORKSPACE
) -> Json:
    """Request a revised proposal within the approved source and feedback."""
    from mission_control_next.workflow.repairs.repair import revise

    return revise(workspace, identifier, approved_source_hash, actor=actor)


def repair_diff(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Deliver the saved patch for a proposal that contains source changes."""
    saved = open_repair(identifier, workspace)
    if not saved["proposal"] or saved["proposal"]["document"]["response"]["decision"] != "patch":
        raise ValueError("No source patch exists; inspect the saved questions/no-change assessment or failure first.")
    return saved["proposal"]["document"]["diff"].encode()


def promote_repair(identifier: str, approved_hash: str, workspace: Path = WORKSPACE) -> Json:
    """Retain an accepted patch as a child revision of the reviewed source."""
    from mission_control_next.workflow.repairs.revisions import promote

    return promote(workspace, identifier, approved_hash)
