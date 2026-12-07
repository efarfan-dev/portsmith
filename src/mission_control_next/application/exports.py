"""reports and source downloads."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.project_data import project_workspace
from mission_control_next.application.workspace import Json, WORKSPACE


def export_source(
    project: str, revision: Optional[str] = None, verification_plan: Optional[str] = None, workspace: Path = WORKSPACE
) -> Json:
    """source zip with the evidence that fits this revision."""
    from mission_control_next.file_handling.source_export import prepare

    return prepare(workspace, project, revision=revision, verification_plan=verification_plan)


def read_export(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """the checked source zip of a saved export."""
    from mission_control_next.file_handling.source_export import read

    return read(workspace, identifier)


def generate_report(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """PDF report from the project's saved evidence."""
    from mission_control_next.reports.pdf import generate

    return generate(workspace, project_workspace(project, revision, workspace))


def read_report(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """the checked PDF bytes of a saved report."""
    from mission_control_next.reports.pdf import read

    return read(workspace, identifier)


def export_candidate(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """zip the exact proposed source so it can be looked at before accepting."""
    from mission_control_next.file_handling.source_export import prepare_candidate

    return prepare_candidate(workspace, identifier)
