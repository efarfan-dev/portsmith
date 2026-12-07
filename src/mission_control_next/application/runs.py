"""plan, approve, run and reopen baseline and target work."""

from typing import Optional
from pathlib import Path
from mission_control_next.application.project_data import project_workspace
from mission_control_next.application.workspace import Json, WORKSPACE


def plan_baseline(
    project: str,
    platform: Json,
    revision: Optional[str] = None,
    options: Json = None,
    workspace: Path = WORKSPACE,
    *,
    renew: bool = False,
) -> Json:
    """plan an original-platform check of the saved source, for review."""
    from mission_control_next.baseline_creation.planner import prepare

    return prepare(workspace, project, platform=platform, revision=revision, options=options, renew=renew)


def execute_baseline(
    plan_id: str,
    approved_hash: str,
    actor: str,
    workspace: Path = WORKSPACE,
    *,
    wait: bool = True,
    timeout_seconds: int = 4500,
) -> Json:
    """start the reviewed original-platform check; can wait for it."""
    from mission_control_next.workflow.runs.execution import start
    from mission_control_next.workflow.records.journal import get

    get(workspace, plan_id, "plan")
    return start(workspace, plan_id, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def reconcile_baseline(plan_id: str, run_id: Json = None, workspace: Path = WORKSPACE) -> Json:
    """pick up the remote run and its evidence for a prepared baseline."""
    from mission_control_next.workflow.runs.execution import reconcile

    return reconcile(workspace, plan_id, run_id=run_id)


def open_baseline(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """reopen an original-platform plan with its decision and result."""
    from mission_control_next.workflow.runs.execution import reopen

    return reopen(workspace, plan_id)


def plan_analysis(
    project: str,
    target: Json,
    revision: Optional[str] = None,
    baseline_plan: Optional[str] = None,
    options: Json = None,
    workspace: Path = WORKSPACE,
    *,
    renew: bool = False,
) -> Json:
    """plan target compiler analysis tied to a saved baseline."""
    from mission_control_next.llvm_clang.analysis import prepare

    return prepare(
        workspace, project, target=target, revision=revision, baseline_plan=baseline_plan, options=options, renew=renew
    )


def execute_analysis(
    plan_id: str,
    approved_hash: str,
    actor: str,
    workspace: Path = WORKSPACE,
    *,
    wait: bool = True,
    timeout_seconds: int = 4500,
) -> Json:
    """start the approved analysis of the unchanged source on its target."""
    from mission_control_next.workflow.runs.execution import start
    from mission_control_next.workflow.records.journal import get

    get(workspace, plan_id, "analysis-plan")
    return start(workspace, plan_id, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def open_analysis(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """the saved target analysis, checked against its original plan."""
    from mission_control_next.workflow.records.journal import get

    get(workspace, plan_id, "analysis-plan")
    return open_baseline(plan_id, workspace)


def resume_execution(
    plan_id: str, workspace: Path = WORKSPACE, *, timeout_seconds: int = 4500, poll_seconds: int = 10
) -> Json:
    """keep watching a remote job that hasn't finished."""
    from mission_control_next.workflow.runs.execution import monitor

    return monitor(workspace, plan_id, timeout_seconds=timeout_seconds, poll_seconds=poll_seconds)


def execution_evidence(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """saved run files with their sizes and fingerprints."""
    from mission_control_next.workflow.runs.execution import evidence_files
    from mission_control_next.storage.identities import sha256

    return [
        {"path": name, "bytes": len(raw), "sha256": sha256(raw)}
        for name, raw in sorted(evidence_files(workspace, plan_id).items())
    ]


def read_execution_evidence(plan_id: str, path: Json, workspace: Path = WORKSPACE) -> Json:
    """bytes of one file from a saved run."""
    from mission_control_next.workflow.runs.execution import read_evidence

    return read_evidence(workspace, plan_id, path)


def plan_target_build(
    project: str,
    analysis_plan: str,
    revision: Optional[str] = None,
    workspace: Path = WORKSPACE,
    *,
    renew: bool = False,
) -> Json:
    """plan the build of this revision on its target."""
    from mission_control_next.workflow.runs.target import prepare_build

    return prepare_build(workspace, project, analysis_plan=analysis_plan, revision=revision, renew=renew)


def plan_verification(build_plan: str, workspace: Path = WORKSPACE, *, renew: bool = False) -> Json:
    """plan checks against the saved target build and the original's results."""
    from mission_control_next.workflow.runs.target import prepare_verification

    return prepare_verification(workspace, build_plan, renew=renew)


def execute_target(
    plan: str,
    approved_hash: str,
    actor: str,
    workspace: Path = WORKSPACE,
    *,
    wait: bool = True,
    timeout_seconds: int = 4500,
) -> Json:
    """start an approved target build or check."""
    from mission_control_next.workflow.records.journal import get
    from mission_control_next.workflow.runs.execution import start

    if get(workspace, plan)["kind"] not in ("build-plan", "verification-plan"):
        raise ValueError("Choose a reviewed target build or verification plan.")
    return start(workspace, plan, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def review_execution(plan: str, approved_hash: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """save the person's approval of a remote run request."""
    from mission_control_next.workflow.runs.execution import review

    return review(workspace, plan, approved_hash, actor=actor)


def renew_target_review(plan: str, workspace: Path = WORKSPACE) -> Json:
    """renew the request window of an approved target, same inputs."""
    from mission_control_next.workflow.runs.reviews import renew_approved_review

    return renew_approved_review(workspace, plan)


def check_build_cache(
    project: str, revision: Optional[str] = None, scope: str = "target", workspace: Path = WORKSPACE
) -> Json:
    """can this target reuse a saved build? and why."""
    from mission_control_next.storage.build_cache import check

    return check(workspace, project_workspace(project, revision, workspace), scope)


def store_build_cache(plan: str, workspace: Path = WORKSPACE) -> Json:
    """save a finished target build for reuse."""
    from mission_control_next.storage.build_cache import store_build

    return store_build(workspace, plan)


def lookup_build_cache(identifier: str, expected_key: str, workspace: Path = WORKSPACE) -> Json:
    """check a cache entry against the exact build key expected."""
    from mission_control_next.storage.build_cache import lookup

    return lookup(workspace, identifier, expected_key=expected_key)


def read_build_cache(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """the checked zip of a saved build cache entry."""
    from mission_control_next.storage.build_cache import read

    return read(workspace, identifier)


def find_build_cache(plan: str, workspace: Path = WORKSPACE) -> Json:
    """a saved target build that fits the plan."""
    from mission_control_next.storage.build_cache import find

    return find(workspace, plan)


def reuse_build_cache(plan: str, identifier: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """save the person's choice to use a checked cached build."""
    from mission_control_next.storage.build_cache import adopt

    return adopt(workspace, plan, identifier, actor=actor)


def prepare_execution_cancellation(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """get the review for canceling a remote job ready."""
    from mission_control_next.workflow.runs.cancellation import prepare

    return prepare(workspace, plan_id)


def cancel_execution(identifier: str, approved_hash: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """cancel the remote job the person approved canceling."""
    from mission_control_next.workflow.runs.cancellation import cancel

    return cancel(workspace, identifier, approved_hash, actor)
