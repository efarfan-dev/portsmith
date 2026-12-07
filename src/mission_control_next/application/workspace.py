"""set up a workspace, say what this computer can do."""

from typing import Any
from pathlib import Path
from mission_control_next import __version__
from mission_control_next.storage.database import initialize_database
from mission_control_next.storage.database import inspect_database


# start empty in every workspace.
WORKSPACE = Path.home() / ".mission-control-next"
Json = Any  # plain data (dicts, lists, text, numbers), as saved or sent to the page


def status(workspace: Path = WORKSPACE) -> Json:
    """the workspace and what it supports, for whoever opens Portsmith."""
    return {
        "application": "mission-control-next",
        "version": __version__,
        "workspace": str(Path(workspace).resolve()),
        "database": inspect_database(workspace),
        "workflow_implemented": True,
        "providers_implemented": True,
        "workflow_scope": "intake_planning_baseline_analysis_repair_target_verification_and_exports",
        "intake_implemented": True,
        "baseline_implemented": True,
        "test_advice_implemented": True,
        "target_analysis_implemented": True,
        "repair_proposals_implemented": True,
        "target_verification_implemented": True,
        "frontend_implemented": True,
        "browser_acceptance": "Pending actual user-journey exercise",
    }


def initialize(workspace: Path = WORKSPACE) -> Json:
    """make or open the workspace database."""
    initialize_database(workspace)
    return status(workspace)
