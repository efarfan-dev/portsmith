"""Prepares reports and downloadable source evidence."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.project_data import project_workspace
from mission_control_next.application.workspace import Json, WORKSPACE


def export_source(
    project: str, revision: Optional[str] = None, verification_plan: Optional[str] = None, workspace: Path = WORKSPACE
) -> Json:
    """Prepare a source ZIP with the assessment evidence appropriate to the selected revision."""
    from mission_control_next.file_handling.source_export import prepare

    return prepare(workspace, project, revision=revision, verification_plan=verification_plan)


def read_export(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Return the validated source ZIP from a saved export record."""
    from mission_control_next.file_handling.source_export import read

    return read(workspace, identifier)


def generate_report(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Make a PDF assessment from the selected project's retained evidence."""
    from mission_control_next.reports.pdf import generate

    return generate(workspace, project_workspace(project, revision, workspace))


def read_report(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Return the validated PDF bytes for a saved assessment."""
    from mission_control_next.reports.pdf import read

    return read(workspace, identifier)


def export_candidate(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Package the exact proposed source so it can be inspected before acceptance."""
    from mission_control_next.file_handling.source_export import prepare_candidate

    return prepare_candidate(workspace, identifier)
