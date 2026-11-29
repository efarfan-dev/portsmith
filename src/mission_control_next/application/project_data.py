"""Inspects, saves, and reopens projects and their retained workspace views."""

from typing import Optional
from pathlib import Path
import mission_control_next.file_handling.policy as file_policy
import mission_control_next.project_analysis.inspection as project_inspection
from mission_control_next.storage import project_store
import mission_control_next.file_handling.validation as upload_validation
from mission_control_next.application.workspace import Json, WORKSPACE


def upload_policy() -> Json:
    """Give callers the intake limits and file types to show before upload."""
    return file_policy.describe()


def inspect_path(path: Json) -> Json:
    """Read a local upload candidate for a source and build inventory."""
    return project_inspection.inspect_project(upload_validation.read_upload(path))


def inspect_submission(filename: str, raw: bytes) -> Json:
    """Validate the submitted bytes and describe the source they contain."""
    return project_inspection.inspect_project(upload_validation.validate_upload(filename, raw))


def _import(upload: Json, name: Json, workspace: Path, **retention: Json) -> Json:
    report = project_inspection.inspect_project(upload)
    return project_store.save_project(workspace, upload, report, name, **retention)


def import_path(path: Json, name: Json = None, workspace: Path = WORKSPACE) -> Json:
    """Retain a local source submission and its inspection as a project."""
    return _import(upload_validation.read_upload(path), name, workspace)


def import_submission(
    filename: str, raw: bytes, name: Optional[str] = None, workspace: Path = WORKSPACE, **retention: Json
) -> Json:
    """Future upload transport entry point; same validation/policy as the CLI."""
    return _import(upload_validation.validate_upload(filename, raw), name, workspace, **retention)


def open_project(project_id: str, revision_id: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Assemble the selected revision with its retained baseline, analysis, review, and build evidence."""
    view = project_store.open_project(workspace, project_id, revision_id)
    from mission_control_next.workflow.runs.execution import project_baselines
    from mission_control_next.workflow.records.journal import records

    baselines = project_baselines(workspace, view["revision"]["id"])
    if baselines:
        view["baselines"] = baselines
        frozen: Json = [b for b in baselines if b["result"] and b["result"]["document"]["frozen"]]
        view["workflow"].update(
            stage="baseline",
            baseline="Frozen" if frozen else baselines[-1]["state"],
            state="Original-platform baseline preserved" if frozen else baselines[-1]["state"],
            next_action=(
                "Select a target and prepare unchanged-source compiler analysis from the frozen baseline."
                if frozen
                else baselines[-1].get(
                    "next_action",
                    "Inspect the preserved baseline attempt and its actual outcome before preparing another plan.",
                )
            ),
        )
    from mission_control_next.llvm_clang.analysis import project_analyses

    analyses = project_analyses(workspace, view["revision"]["id"])
    if analyses:
        view["analyses"] = analyses
        latest = analyses[-1]
        summary = latest.get("analysis") or (latest["result"]["document"]["summary"] if latest["result"] else None)
        view["workflow"].update(
            stage="target_analysis",
            analysis=latest["state"],
            state=latest["state"],
            next_action=(
                summary["next_action"]
                if summary and "next_action" in summary
                else latest.get("next_action", "Inspect the preserved analysis attempt and its logs.")
            ),
        )
    advice = [r for r in records(workspace, view["revision"]["id"]) if r["kind"].startswith("advice-")]
    if advice:
        view["test_advice"] = advice
    from mission_control_next.workflow.repairs.repair import project_repairs

    repairs = project_repairs(workspace, view["revision"]["id"])
    if repairs:
        view["repairs"] = repairs
        latest = repairs[-1]
        view["workflow"].update(
            stage="repair_proposal", repair=latest["state"], state=latest["state"], next_action=latest["next_action"]
        )
    from mission_control_next.workflow.repairs.revisions import promotion
    from mission_control_next.workflow.repairs.revisions import reopen as reopen_promotion

    promoted = promotion(workspace, view["revision"]["id"])
    if promoted:
        view["source_promotion"] = reopen_promotion(workspace, project_id, view["revision"]["id"])
        if promoted["document"].get("purpose") == "source_translation":
            from mission_control_next.workflow.repairs.revisions import comparison_revision

            reference = comparison_revision(workspace, project_id, view["revision"]["id"])
            from mission_control_next.workflow.runs.execution import project_baselines
            from mission_control_next.llvm_clang.analysis import project_analyses

            baselines = project_baselines(workspace, reference)
            analyses = project_analyses(workspace, reference)
            frozen = next((r for r in reversed(baselines) if r["result"] and r["result"]["document"]["frozen"]), None)
            view["baselines"] = baselines
            view["analyses"] = analyses
            view["translation_promotion"] = view["source_promotion"]
            view["inherited_evidence"] = dict(
                original_revision=reference,
                baseline_plan_id=frozen["plan"]["id"] if frozen else None,
                analysis_plan_id=None,
            )
            view["workflow"].update(
                stage="source_translation",
                state="Accepted translation; build/test verification pending",
                repair="Accepted translation",
                baseline="Original reference retained; freeze it if needed",
                next_action="Retain original reference observations and separately review the translated child build/tests. No verification was inferred.",
            )
        else:
            view["inherited_evidence"] = {
                "original_revision": promoted["document"]["base_revision"],
                "baseline_plan_id": promoted["document"]["baseline_plan_id"],
                "analysis_plan_id": promoted["document"]["analysis_plan_id"],
            }
            view["workflow"].update(
                stage="target_build",
                state="Accepted source; unverified",
                repair="Accepted",
                baseline="Frozen on original revision",
                analysis="Preserved unchanged-source parent analysis",
                next_action="Prepare the accepted revision's exact target build using its preserved analysis/baseline association.",
            )
    from mission_control_next.workflow.runs.target import project_targets

    targets = project_targets(workspace, view["revision"]["id"])
    if targets:
        view["target_executions"] = targets
        latest = targets[-1]
        key = "verification" if latest["plan"]["kind"] == "verification-plan" else "build"
        view["workflow"].update(
            stage="target_" + key,
            state=latest["state"],
            next_action=latest.get("next_action", "Inspect the saved target execution."),
        )
        view["workflow"][key] = latest["state"]
    from mission_control_next.storage.build_cache import association

    cached = [r for r in records(workspace, view["revision"]["id"]) if r["kind"] == "cached-build-association"]
    if cached:
        record, prepared, origin = association(workspace, cached[-1]["id"])
        view["cached_build"] = {"association": record, "prepared_plan": prepared, "origin_build": origin}
        if not targets or targets[-1]["plan"]["kind"] == "build-plan":
            view["workflow"].update(
                stage="target_build",
                state=record["document"]["state"],
                build="Cached successful target build; not fresh",
                next_action="Prepare separately reviewed frozen verification using the preserved real target-build receipt.",
            )
    return view


def projects(workspace: Path = WORKSPACE) -> Json:
    """List projects in the workspace for callers choosing what to open."""
    return project_store.list_projects(workspace)


def project_summaries(workspace: Path = WORKSPACE) -> Json:
    """Gather the status and outcomes needed to scan the project list."""
    rows = []
    for project in projects(workspace):
        with project_store.read_project_snapshot(workspace):
            rows.append(_project_summary(workspace, project))
    return rows


def _project_summary(workspace: Path, project: Json) -> Json:
    from mission_control_next.workflow.guided import journey

    guided = journey.latest(workspace, project["id"])
    if guided:
        saved = journey.status(workspace, guided["id"])
        return dict(
            project,
            display_name=project["name"],
            journey_id=guided["id"],
            status_label=saved["state"].get("outcome", saved["state"]["message"]),
            current_step=saved["state"]["stage"],
            progress_label=saved["state"]["message"],
            next_action_label="View results" if saved["completed"] else "Continue",
            execution_runs=[],
            recovery_required=saved["state"]["stage"] == "attention",
            completed=saved["completed"],
            completed_runs=[],
        )
    model = project_workspace(project["id"], workspace=workspace)
    summary = model["presentation"]
    earlier = (
        project_history(project["id"], workspace)
        if not summary["verified"] and model["project"]["revision"]["parent_id"]
        else []
    )
    return dict(
        project,
        display_name=summary["summary"]["name"],
        status_label=summary["status_label"],
        current_step=summary["current_step"],
        progress_label=summary["progress_label"],
        next_action_label=summary["action_label"],
        execution_runs=summary["execution_runs"],
        recovery_required=summary["recovery_required"],
        completed=summary["verified"],
        completed_runs=[r for r in earlier if r["verified"]],
    )


def project_history(project: str, workspace: Path = WORKSPACE) -> Json:
    """Canonical revision ancestry and retained artifacts, offline and read-only."""
    current = project_store.open_project(workspace, project)
    revision = current["revision"]["id"]
    rows: list[Json] = []
    seen = set()
    while revision:
        if revision in seen or len(rows) >= 64:
            raise ValueError("Project history exceeds its bounded ancestry; no subset was presented as complete.")
        seen.add(revision)
        model = project_workspace(project, revision, workspace)
        view = model["project"]
        verification = model.get("verification")
        rows.append(
            dict(
                revision_id=revision,
                parent_id=view["revision"]["parent_id"],
                tree_sha256=view["revision"]["tree_sha256"],
                verified=bool(model["verified"] and model["presentation"]["verified"]),
                status=model["presentation"]["status_label"],
                run_id=(
                    verification["result"]["document"]["run"]["id"]
                    if verification and verification.get("result")
                    else None
                ),
                run_url=(
                    verification["result"]["document"]["run"]["html_url"]
                    if verification and verification.get("result")
                    else None
                ),
                exports=model["exports"],
            )
        )
        revision = view["revision"]["parent_id"]
    return rows


def new_attempt(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Explicit separate submission; no inherited approval/result or dispatch."""
    from mission_control_next.file_handling.archives import pack

    view, files, _ = project_store._load(workspace, project, revision)
    suffix = " · new check"
    return import_submission(
        view["upload"]["filename"] if view["upload"]["filename"].lower().endswith(".zip") else "new-attempt.zip",
        pack(files, view["manifest"]["directories"]),
        view["project"]["name"][: 160 - len(suffix)] + suffix,
        workspace,
    )


def rename_project(project: str, name: str, workspace: Path = WORKSPACE) -> Json:
    """Update the display name of an existing project."""
    return project_store.rename(workspace, project, name)


def project_workspace(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Assemble the older project page's evidence, next actions, and current downloads."""
    from mission_control_next.workflow.workspace.state import present

    model = present(workspace, open_project(project, revision, workspace))
    from mission_control_next.reports.pdf import current_report

    sources = [
        r
        for r in model["exports"]
        if r["kind"] == "source-export"
        and r["document"]["metadata"].get("artifact_kind") != "candidate"
        and r["document"]["metadata"].get("source_tree_sha256") == model["project"]["revision"]["tree_sha256"]
        and bool(r["document"]["metadata"].get("verified")) == bool(model["verified"])
        and (
            not model["verified"]
            or r["document"]["metadata"].get("verification_result_id") == model["verification"]["result"]["id"]
        )
    ]
    model["downloads"] = dict(source_id=sources[-1]["id"] if sources else None, report_id=current_report(model))
    return model


def pending_reviews(workspace: Path = WORKSPACE) -> Json:
    """Collect outstanding decisions from saved projects and guided checks."""
    from mission_control_next.workflow.runs.reviews import pending_review

    saved = projects(workspace)
    if len(saved) > 100:
        raise ValueError("Pending-review inventory exceeds 100 saved projects; no subset was reported complete.")
    values = [pending_review(project_workspace(p["id"], workspace=workspace)) for p in saved]
    from mission_control_next.workflow.guided import journey

    for project in saved:
        for root in journey.roots(workspace, project["id"]):
            current = journey.status(workspace, root["id"])
            if current["state"]["stage"] in ("baseline", "changes", "tests", "attention"):
                values.append(
                    dict(
                        kind="journey",
                        project_id=project["id"],
                        project_name=project["name"],
                        revision_id=current["candidate_revision"],
                        journey_id=root["id"],
                        state=current["state"]["message"],
                        url="/journey.html?journey=" + root["id"],
                        decision_hash=current["decision_hash"],
                        execution_included=False,
                    )
                )
    return dict(
        reviews=[v for v in values if v],
        checked_projects=len(saved),
        scope="Current saved revisions and source-bound guided decisions in this workspace; read only",
    )


def configure_project(
    project: str,
    original: Json,
    target: Json,
    revision: Optional[str] = None,
    options: Json = None,
    target_memory_gib: Json = None,
    workspace: Path = WORKSPACE,
    *,
    target_options: Json = None,
) -> Json:
    """Retain the selected platform route and build settings for the project revision."""
    from mission_control_next.workflow.workspace.state import configure

    return configure(
        workspace,
        project,
        revision=revision,
        original=original,
        target=target,
        options=options,
        target_options=target_options,
        target_memory_gib=target_memory_gib,
    )


def read_file(project_id: str, path: str, revision_id: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Return the original bytes of a named file from the chosen retained revision."""
    return project_store.read_file(workspace, project_id, path, revision_id)


def dependency_context(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Describe the project's declared dependencies for review and model context."""
    from mission_control_next.baseline_creation.dependencies import describe

    return describe(workspace, project, revision)


def dependency_documents(
    project: str, revision: Optional[str] = None, renew: bool = False, workspace: Path = WORKSPACE
) -> Json:
    """Retrieve relevant dependency references for the selected source revision."""
    from mission_control_next.baseline_creation.dependencies import refresh

    return refresh(workspace, project, revision, renew=renew)
