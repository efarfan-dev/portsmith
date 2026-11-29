"""Shared application entry points; transports do not implement workflow rules."""

from typing import Any, Optional
import mission_control_next.codex.connection as codex_connection
import mission_control_next.github.account as github_account

from pathlib import Path

from mission_control_next import __version__
from mission_control_next.storage.database import initialize_database
from mission_control_next.storage.database import inspect_database
import mission_control_next.file_handling.policy as file_policy
import mission_control_next.project_analysis.inspection as project_inspection
from mission_control_next.storage import project_store
import mission_control_next.file_handling.validation as upload_validation

# Keep startup empty in every workspace.
WORKSPACE = Path.home() / ".mission-control-next"
Json = Any  # plain data (dicts, lists, text, numbers) as it is saved or sent to the page


def status(workspace: Path = WORKSPACE) -> Json:
    """Describe the local workspace and supported workflow for a caller opening Portsmith."""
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
    """Create or open the workspace database so it is ready for saved projects."""
    initialize_database(workspace)
    return status(workspace)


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
    from mission_control_next.workflow.execution import project_baselines
    from mission_control_next.workflow.journal import records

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
    from mission_control_next.workflow.repair import project_repairs

    repairs = project_repairs(workspace, view["revision"]["id"])
    if repairs:
        view["repairs"] = repairs
        latest = repairs[-1]
        view["workflow"].update(
            stage="repair_proposal", repair=latest["state"], state=latest["state"], next_action=latest["next_action"]
        )
    from mission_control_next.workflow.revisions import promotion
    from mission_control_next.workflow.revisions import reopen as reopen_promotion

    promoted = promotion(workspace, view["revision"]["id"])
    if promoted:
        view["source_promotion"] = reopen_promotion(workspace, project_id, view["revision"]["id"])
        if promoted["document"].get("purpose") == "source_translation":
            from mission_control_next.workflow.revisions import comparison_revision

            reference = comparison_revision(workspace, project_id, view["revision"]["id"])
            from mission_control_next.workflow.execution import project_baselines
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
    from mission_control_next.workflow.target import project_targets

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
    from mission_control_next.workflow import journey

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
    from mission_control_next.workflow.journey import start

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
    from mission_control_next.workflow.journey import decide

    return decide(workspace, identifier, decision_hash, decision, actor, feedback, options)


def control_journey(identifier: str, action: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Apply the requested pause, resume, or cancellation to the saved guided check."""
    from mission_control_next.workflow.journey import control

    return control(workspace, identifier, action, actor)


def prepare_original_recheck(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Prepare a comparison of the accepted source on its original platform."""
    from mission_control_next.workflow import original_recheck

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
    from mission_control_next.workflow.journey import select_model

    return select_model(workspace, identifier, decision_hash, provider, model, effort)


def compare_journey(
    identifier: str,
    workspace: Path = WORKSPACE,
    provider: str = "claude",
    model: Optional[str] = None,
    effort: Optional[str] = None,
) -> Json:
    """Open a peer check so a second model can be compared on shared inputs."""
    from mission_control_next.workflow.journey import comparison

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
    from mission_control_next.workflow.journey import decide_both

    return decide_both(workspace, identifiers, decision_hashes, decision, actor, options=options)


def rename_project(project: str, name: str, workspace: Path = WORKSPACE) -> Json:
    """Update the display name of an existing project."""
    return project_store.rename(workspace, project, name)


def project_workspace(project: str, revision: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Assemble the older project page's evidence, next actions, and current downloads."""
    from mission_control_next.workflow.state import present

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
    from mission_control_next.workflow.reviews import pending_review

    saved = projects(workspace)
    if len(saved) > 100:
        raise ValueError("Pending-review inventory exceeds 100 saved projects; no subset was reported complete.")
    values = [pending_review(project_workspace(p["id"], workspace=workspace)) for p in saved]
    from mission_control_next.workflow import journey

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
    from mission_control_next.workflow.state import configure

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


def disconnect_connection(provider: str, workspace: Path = WORKSPACE) -> Json:
    """Clear the workspace's active selection for a provider."""
    from mission_control_next.storage.settings import disconnect as disconnect

    if provider not in ("codex", "github", "claude"):
        raise ValueError("Choose Codex, Claude or GitHub.")
    return disconnect(workspace, provider)


def check_worker(producer: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Verify that the selected repository has the expected build helper at its producer revision."""
    from mission_control_next.github.worker import check

    return check(workspace, producer)


def read_file(project_id: str, path: str, revision_id: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Return the original bytes of a named file from the chosen retained revision."""
    return project_store.read_file(workspace, project_id, path, revision_id)


def plan_baseline(
    project: str,
    platform: Json,
    revision: Optional[str] = None,
    options: Json = None,
    workspace: Path = WORKSPACE,
    *,
    renew: bool = False,
) -> Json:
    """Prepare an original-platform check for review against the saved source."""
    from mission_control_next.baseline_creation.planner import prepare

    return prepare(workspace, project, platform=platform, revision=revision, options=options, renew=renew)


def prepare_test_advice(
    project: str, platform: Json, revision: Optional[str] = None, options: Json = None, workspace: Path = WORKSPACE
) -> Json:
    """Assemble the original-platform evidence that bounds a model's test advice."""
    from mission_control_next.codex.test_planner import prepare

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
    from mission_control_next.codex.context_memory import saved_request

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
    from mission_control_next.codex.test_planner import suggest

    return suggest(
        workspace,
        project,
        platform=platform,
        approved_source_hash=approved_source_hash,
        revision=revision,
        options=options,
        answers=answers,
    )


def execute_baseline(
    plan_id: str,
    approved_hash: str,
    actor: str,
    workspace: Path = WORKSPACE,
    *,
    wait: bool = True,
    timeout_seconds: int = 4500,
) -> Json:
    """Start the reviewed original-platform check and optionally wait for it to finish."""
    from mission_control_next.workflow.execution import start
    from mission_control_next.workflow.journal import get

    get(workspace, plan_id, "plan")
    return start(workspace, plan_id, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def reconcile_baseline(plan_id: str, run_id: Json = None, workspace: Path = WORKSPACE) -> Json:
    """Recover the remote run and its evidence for an already prepared baseline."""
    from mission_control_next.workflow.execution import reconcile

    return reconcile(workspace, plan_id, run_id=run_id)


def open_baseline(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen an original-platform plan together with its decision and recorded result."""
    from mission_control_next.workflow.execution import reopen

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
    """Prepare target compiler analysis bound to a preserved original baseline."""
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
    """Start the approved unchanged-source analysis on its selected target."""
    from mission_control_next.workflow.execution import start
    from mission_control_next.workflow.journal import get

    get(workspace, plan_id, "analysis-plan")
    return start(workspace, plan_id, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def open_analysis(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """Read the retained target analysis and check its original plan association."""
    from mission_control_next.workflow.journal import get

    get(workspace, plan_id, "analysis-plan")
    return open_baseline(plan_id, workspace)


def resume_execution(
    plan_id: str, workspace: Path = WORKSPACE, *, timeout_seconds: int = 4500, poll_seconds: int = 10
) -> Json:
    """Continue monitoring a remote operation whose result is still pending."""
    from mission_control_next.workflow.execution import monitor

    return monitor(workspace, plan_id, timeout_seconds=timeout_seconds, poll_seconds=poll_seconds)


def execution_evidence(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """List retained execution artifacts with the sizes and fingerprints needed to identify them."""
    from mission_control_next.workflow.execution import evidence_files
    from mission_control_next.storage.identities import sha256

    return [
        {"path": name, "bytes": len(raw), "sha256": sha256(raw)}
        for name, raw in sorted(evidence_files(workspace, plan_id).items())
    ]


def read_execution_evidence(plan_id: str, path: Json, workspace: Path = WORKSPACE) -> Json:
    """Return the bytes of a selected file from a retained execution."""
    from mission_control_next.workflow.execution import read_evidence

    return read_evidence(workspace, plan_id, path)


def prepare_repair(
    project: str,
    analysis_plan: str,
    revision: Optional[str] = None,
    requirements: Json = None,
    editable_paths: Optional[list[str]] = None,
    workspace: Path = WORKSPACE,
) -> Json:
    """Assemble the reviewable source and analysis context for a repair request."""
    from mission_control_next.workflow.repair import prepare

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
    from mission_control_next.workflow.repair import request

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
    from mission_control_next.workflow.repair import reopen

    return reopen(workspace, identifier)


def validate_repair(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Check that the retained response still satisfies the original repair contract."""
    from mission_control_next.workflow.repair import validate_saved_response

    return validate_saved_response(workspace, identifier)


def review_repair(
    identifier: str, approved_hash: str, decision: str, actor: str, feedback: str = "", workspace: Path = WORKSPACE
) -> Json:
    """Record whether the person accepted, rejected, or requested changes to the exact proposal."""
    from mission_control_next.workflow.repair import review

    return review(workspace, identifier, approved_hash, decision, actor=actor, feedback=feedback)


def request_repair_revision(
    identifier: str, approved_source_hash: str, actor: str, workspace: Path = WORKSPACE
) -> Json:
    """Request a revised proposal within the approved source and feedback."""
    from mission_control_next.workflow.repair import revise

    return revise(workspace, identifier, approved_source_hash, actor=actor)


def repair_diff(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Deliver the saved patch for a proposal that contains source changes."""
    saved = open_repair(identifier, workspace)
    if not saved["proposal"] or saved["proposal"]["document"]["response"]["decision"] != "patch":
        raise ValueError("No source patch exists; inspect the saved questions/no-change assessment or failure first.")
    return saved["proposal"]["document"]["diff"].encode()


def promote_repair(identifier: str, approved_hash: str, workspace: Path = WORKSPACE) -> Json:
    """Retain an accepted patch as a child revision of the reviewed source."""
    from mission_control_next.workflow.revisions import promote

    return promote(workspace, identifier, approved_hash)


def plan_target_build(
    project: str,
    analysis_plan: str,
    revision: Optional[str] = None,
    workspace: Path = WORKSPACE,
    *,
    renew: bool = False,
) -> Json:
    """Prepare the build of the chosen source revision on its selected target."""
    from mission_control_next.workflow.target import prepare_build

    return prepare_build(workspace, project, analysis_plan=analysis_plan, revision=revision, renew=renew)


def plan_verification(build_plan: str, workspace: Path = WORKSPACE, *, renew: bool = False) -> Json:
    """Prepare checks against the exact retained target build and original expectations."""
    from mission_control_next.workflow.target import prepare_verification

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
    """Start an approved target build or verification request."""
    from mission_control_next.workflow.journal import get
    from mission_control_next.workflow.execution import start

    if get(workspace, plan)["kind"] not in ("build-plan", "verification-plan"):
        raise ValueError("Choose a reviewed target build or verification plan.")
    return start(workspace, plan, approved_hash, actor=actor, wait=wait, timeout_seconds=timeout_seconds)


def review_execution(plan: str, approved_hash: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Retain the person's approval of a concrete remote execution request."""
    from mission_control_next.workflow.execution import review

    return review(workspace, plan, approved_hash, actor=actor)


def renew_target_review(plan: str, workspace: Path = WORKSPACE) -> Json:
    """Refresh the request window for an approved target scope with the same inputs."""
    from mission_control_next.workflow.reviews import renew_approved_review

    return renew_approved_review(workspace, plan)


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


def open_translation(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen the model's retained proposal for translating source text."""
    from mission_control_next.codex.translation import reopen

    return reopen(workspace, identifier)


def prepare_annotations(
    project: str, revision: Optional[str] = None, paths: Optional[list[str]] = None, workspace: Path = WORKSPACE
) -> Json:
    """Collect a reviewable source context for a model's reading annotations."""
    from mission_control_next.codex.reading_view import prepare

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
    from mission_control_next.codex.reading_view import request

    return request(workspace, project, approved_source_hash, actor=actor, revision=revision, paths=paths)


def open_annotations(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Reopen the reading annotations retained for a source revision."""
    from mission_control_next.codex.reading_view import reopen

    return reopen(workspace, identifier)


def check_build_cache(
    project: str, revision: Optional[str] = None, scope: str = "target", workspace: Path = WORKSPACE
) -> Json:
    """Explain whether the current target scope can reuse a retained build."""
    from mission_control_next.storage.build_cache import check

    return check(workspace, project_workspace(project, revision, workspace), scope)


def store_build_cache(plan: str, workspace: Path = WORKSPACE) -> Json:
    """Retain a completed target build as evidence available for reuse."""
    from mission_control_next.storage.build_cache import store_build

    return store_build(workspace, plan)


def lookup_build_cache(identifier: str, expected_key: str, workspace: Path = WORKSPACE) -> Json:
    """Check a retained cache entry against the exact expected build key."""
    from mission_control_next.storage.build_cache import lookup

    return lookup(workspace, identifier, expected_key=expected_key)


def read_build_cache(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Return the validated archive for a saved target build cache entry."""
    from mission_control_next.storage.build_cache import read

    return read(workspace, identifier)


def find_build_cache(plan: str, workspace: Path = WORKSPACE) -> Json:
    """Find a retained target build that matches the prepared plan."""
    from mission_control_next.storage.build_cache import find

    return find(workspace, plan)


def reuse_build_cache(plan: str, identifier: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Record the person's choice to use a verified cached artifact for this plan."""
    from mission_control_next.storage.build_cache import adopt

    return adopt(workspace, plan, identifier, actor=actor)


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


def connection_status(workspace: Path = WORKSPACE) -> Json:
    """Check the state of each provider the workspace can use."""
    return {p: connection_check(p, workspace) for p in ("codex", "github", "claude")}


def connection_check(provider: str, workspace: Path = WORKSPACE) -> Json:
    """Check one provider's selected identity and readiness for this workspace."""
    if provider == "codex":
        value = codex_connection.codex_status(workspace)
    elif provider == "github":
        return github_account.github_status(workspace)
    elif provider == "claude":
        value = claude_status(workspace=workspace)
    else:
        raise ValueError("Select Codex, Claude or GitHub.")
    from mission_control_next.storage.workflow_scope import active

    if active() and active()["provider"] == provider and value.get("connected"):
        try:
            codex_connection.codex_binding(workspace)
        except ValueError as error:
            return dict(
                provider=provider,
                connected=False,
                ready=False,
                state="Selection changed or unavailable",
                message=str(error),
            )
    if value.get("connected"):
        from mission_control_next.codex.client import MODEL
        from mission_control_next.storage.settings import load
        from mission_control_next.workflow.journal import observed_model

        selection = load(workspace).get(provider) or {}
        model = MODEL if provider == "codex" else selection.get("model")
        value = dict(value, model=model, inference_verified=observed_model(workspace, selection.get("id"), model))
    return value


def prepare_codex_signin(change: Json = False, workspace: Path = WORKSPACE) -> Json:
    """Prepare the Codex sign-in session the person will complete."""
    return codex_connection.prepare_signin(workspace, change=change)


def finish_codex_signin(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Record the selected Codex account after its sign-in has completed."""
    return codex_connection.finish_signin(workspace, identifier)


def discover_github_account(workspace: Path = WORKSPACE) -> Json:
    """Preview the identity available from the local GitHub client."""
    from mission_control_next.storage.settings import load

    selected = load(workspace)["github"]
    client = github_account.GitHubAccount(selected.get("config_dir") if selected else None)
    return dict(account=client.identity(), selected=False)


def github_signin_instructions(workspace: Path = WORKSPACE) -> Json:
    """Tell the person how to sign in through the GitHub client."""
    return github_account.signin_instructions(workspace)


def connect_codex(home: Optional[str] = None, label: str = "My Codex", workspace: Path = WORKSPACE) -> Json:
    """Associate a Codex credential home and display label with the workspace."""
    from uuid import uuid4

    chosen = home or Path.home() / ".mission-control-next-accounts" / "codex" / uuid4().hex
    return codex_connection.connect_codex(workspace, chosen, label)


def connect_github(user: str, config_dir: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Select the GitHub identity the workspace will use for reviewed builds."""
    from mission_control_next.github.account import connect_github as connect

    return connect(workspace, user, config_dir)


def eligible_repositories(page: int = 1, workspace: Path = WORKSPACE) -> Json:
    """List a page of private repositories available to the selected GitHub account."""
    from mission_control_next.github.repository import eligible_repositories as eligible

    return eligible(workspace, page)


def create_private_repository(name: str, expected_owner: str, workspace: Path = WORKSPACE) -> Json:
    """Create a private build repository for the confirmed account owner."""
    from mission_control_next.github.repository import create_private_repository as create

    return create(workspace, name, expected_owner)


def select_claude_api_key(api_key: str, model: Optional[str], actor: str, workspace: Path = WORKSPACE) -> Json:
    """Save the reviewed Claude API credential choice and model."""
    from mission_control_next.providers.claude import select_api_key

    return select_api_key(workspace, api_key, model, actor)


def select_execution_repository(repository: str, workspace: Path = WORKSPACE) -> Json:
    """Choose the repository that will host approved remote executions."""
    from mission_control_next.github.repository import select_repository as select_repository

    return select_repository(workspace, repository)


def execution_preflight(workspace: Path = WORKSPACE) -> Json:
    """Check whether the selected GitHub account, repository, and helper are ready."""
    from mission_control_next.github.worker import preflight

    return preflight(workspace)


def prepare_worker(workspace: Path = WORKSPACE) -> Json:
    """Prepare the repository changes for a person to review before helper publication."""
    from mission_control_next.github.worker import prepare

    return prepare(workspace)


def publish_worker(review_sha256: str, workspace: Path = WORKSPACE) -> Json:
    """Apply the exact approved helper changes to the selected repository."""
    from mission_control_next.github.worker import publish

    return publish(workspace, review_sha256)


# Provider/comparison operations use the same services and immutable source store.
def claude_status(
    credential_file: Optional[str] = None, model: Optional[str] = None, workspace: Path = WORKSPACE
) -> Json:
    """Check the Anthropic credential and model selected for this workspace."""
    from mission_control_next.providers.claude import check

    return check(workspace, credential_file, model)


def connect_claude(
    credential_file: Optional[str], model: Optional[str], actor: str, workspace: Path = WORKSPACE
) -> Json:
    """Connect the reviewed Anthropic credential file and model for the workspace."""
    from mission_control_next.providers.claude import connect

    return connect(workspace, credential_file, model, actor)


def claude_code_account(workspace: Path = WORKSPACE) -> Json:
    """Preview the local Claude Code identity before the person selects it."""
    from mission_control_next.providers import claude_code

    return claude_code.preview(workspace)


def select_claude_code(
    expected_identity: str, actor: str, workspace: Path = WORKSPACE, expected_version: Optional[str] = None
) -> Json:
    """Connect the reviewed local Claude Code identity and client version."""
    from mission_control_next.providers import claude_code

    return claude_code.connect(workspace, expected_identity, actor, expected_version=expected_version)


def comparison_availability(refresh: Json = False, workspace: Path = WORKSPACE) -> Json:
    """Report whether the workspace is ready to compare the two model providers."""
    from mission_control_next.workflow.comparison import availability

    return availability(workspace, refresh)


def comparison_mode(enabled: bool, workspace: Path = WORKSPACE) -> Json:
    """Record whether the person enabled provider comparisons for this workspace."""
    from mission_control_next.workflow.comparison import set_mode

    return set_mode(workspace, enabled)


def prepare_comparison(
    project: str, revision: Optional[str] = None, attempt: Json = None, workspace: Path = WORKSPACE
) -> Json:
    """Prepare the common evidence and provider choices for review before a comparison."""
    from mission_control_next.workflow.comparison import prepare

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
    from mission_control_next.workflow.comparison import create

    return create(workspace, project, approved_hash, actor, revision, attempt)


def open_comparison(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Read the retained comparison session for the project page."""
    from mission_control_next.workflow.comparison import open_session

    return open_session(workspace, identifier)


def cancel_model_request(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Stop an active legacy model request by its retained identifier."""
    from mission_control_next.providers.runtime import cancel

    return cancel(workspace, identifier)


def cancel_model_operation(identifier: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Record who canceled the selected model operation before interrupting it."""
    from mission_control_next.workflow.model_operations import cancel

    return cancel(workspace, identifier, actor)


def model_operation(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Read the current state of a model operation for callers following its progress."""
    from mission_control_next.workflow.model_operations import status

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
    from mission_control_next.codex.explanation import prepare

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
    from mission_control_next.codex.explanation import request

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
    from mission_control_next.codex.explanation import reopen

    return reopen(workspace, identifier)


def export_candidate(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Package the exact proposed source so it can be inspected before acceptance."""
    from mission_control_next.file_handling.source_export import prepare_candidate

    return prepare_candidate(workspace, identifier)


def prepare_execution_cancellation(plan_id: str, workspace: Path = WORKSPACE) -> Json:
    """Prepare an exact cancellation review for an active remote operation."""
    from mission_control_next.workflow.cancellation import prepare

    return prepare(workspace, plan_id)


def cancel_execution(identifier: str, approved_hash: str, actor: str, workspace: Path = WORKSPACE) -> Json:
    """Cancel the remote operation identified by the person's approved cancellation review."""
    from mission_control_next.workflow.cancellation import cancel

    return cancel(workspace, identifier, approved_hash, actor)
