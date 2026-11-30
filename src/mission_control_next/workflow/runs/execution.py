"""Review, one-use dispatch, reconciliation, evidence import and frozen reopening."""

from typing import Any
from pathlib import Path
from copy import deepcopy
from mission_control_next.storage import workflow_scope
from mission_control_next.storage.project_store import current_read_snapshot
import mission_control_next.workflow.records.journal as store
import mission_control_next.github.wire as wire
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.baseline_creation.observations import summarize as original_observations
from mission_control_next.baseline_creation.real_projects import stays_behind


def _not_accounted_for(value: Any, files: Any) -> set[str]:
    """The saved files a plan neither sends nor says it leaves behind, and any it sends that were never saved.

    A plan sends every file of the project except hidden and settings files, which stay behind and
    are listed in its `left_out`. Listing a file is not enough: it must also be one the rule
    itself leaves behind, from its name or from what was saved in it, so a plan cannot drop a source
    file, or a Conan recipe that asks for packages, by naming it there. A plan made
    before files were left behind has no list, and must send everything, as it always had to.
    """
    sent = set(value["source_mapping"].values())
    # Analysis and target plans, and plans saved before a build root could be chosen, name no root.
    root = value.get("build_root") or "."
    prefix = "" if root == "." else root + "/"
    left_behind = {
        prefix + row["path"]
        for row in value.get("left_out", ())
        if stays_behind(row["path"], files.get(prefix + row["path"]))
    }
    return (sent - set(files)) | (set(files) - sent - left_behind)


def _plan(workspace: Path, identifier: str) -> Any:
    plan = store.get(workspace, identifier)
    if plan["kind"] not in ("plan", "analysis-plan", "build-plan", "verification-plan"):
        raise ValueError("Choose a saved baseline, analysis, target build or verification plan.")
    value = plan["document"]
    request = value["request"]
    capture = request["capture_plan"]
    if (
        value["revision_id"] != plan["revision_id"]
        or capture["id"] != plan["id"]
        or any(capture[key] != plan["revision_id"] for key in ("revision", "execution_source_revision"))
        or plan["kind"] in ("plan", "analysis-plan")
        and capture["original_revision"] != plan["revision_id"]
        or value["review_sha256"] != request["review_sha256"]
        or value["configuration"] != capture["runner"]["config"]
        or value["checks"] != capture["checks"]
        or value["platform"] != capture["platform"]
    ):
        raise IntegrityError("Saved plan presentation, execution request or source revision identity differs.")
    if value.get("connection"):
        connection = value["connection"]
        expected = {
            "id": connection["id"],
            "account_id": connection["account"]["id"],
            "repository_id": connection["repository"]["id"],
            "owner_id": connection["repository"]["owner"]["id"],
        }
        if (
            value["request"]["repository"] != connection["repository"]["full_name"]
            or value["request"]["source_revision"] != connection["worker"]["commit"]
            or value["request"]["capture_plan"].get("execution_connection") != expected
        ):
            raise IntegrityError("Remote request differs from its saved account/repository/worker association.")
    validated_files = wire.validate(value["request"])
    if (
        value["request"]["phase"]
        != {
            "plan": "original",
            "analysis-plan": "target-analysis",
            "build-plan": "target-build",
            "verification-plan": "target-verify",
        }[plan["kind"]]
    ):
        raise IntegrityError("Plan kind differs from its worker operation.")
    # Revalidate the saved original tree and the execution overlay every time.
    from mission_control_next.storage.project_store import _load

    view, files, _ = _load(workspace, value["project_id"], value["revision_id"])
    if (
        view["revision"]["tree_sha256"] != value["source_tree_sha256"]
        or identity(view["inspection"]) != value["inspection_sha256"]
    ):
        raise IntegrityError("Plan differs from saved inspection/revision.")
    if _not_accounted_for(value, files):
        raise IntegrityError("The plan omitted original project files.")
    execution = {n: files[p] for n, p in value["source_mapping"].items()}
    for path, text in value["generated_files"].items():
        if path in execution:
            raise IntegrityError("Generated harness overlaps original source.")
        execution[path] = text.encode()
    if execution != validated_files or value["commands"] != wire.approved_steps(value["request"]):
        raise IntegrityError("Execution source/commands differ from the reviewable plan.")
    if plan["kind"] == "analysis-plan":
        from mission_control_next.llvm_clang.analysis import validate_baseline_binding

        validate_baseline_binding(workspace, plan)
    elif plan["kind"] in ("build-plan", "verification-plan"):
        from mission_control_next.workflow.runs.target import validate_binding

        validate_binding(workspace, plan)
    return plan


def kinds(plan: Any) -> Any:
    """Identify the journal record kinds associated with a plan's lifecycle."""
    prefix = {"analysis-plan": "analysis-", "build-plan": "build-", "verification-plan": "verification-"}.get(
        plan["kind"], ""
    )
    return {name: prefix + name for name in ("decision", "claim", "run", "result", "error", "recovery")}


def summarize(
    plan: Any, report: Any, files: Any, run: Any, *, projection_version: int = 2, workspace: Any = None
) -> Any:
    """Project verified worker evidence into the result appropriate to the plan's phase."""
    failure = report["response"].get("evidence_failure")
    if failure:
        result = original_observations(plan["document"]["request"], report)
        return dict(result, completed=False, succeeded=False, verified=False, next_action=failure["message"])
    if plan["kind"] in ("build-plan", "verification-plan"):
        if plan["kind"] == "build-plan":
            from mission_control_next.workflow.runs.target import summarize_build

            result = summarize_build(plan["document"], report, files)
        else:
            from mission_control_next.workflow.runs.verification import summarize as verify_summary
            from mission_control_next.workflow.runs.target import validate_binding

            # Raw original artifact is already checked by baseline reopening.
            baseline, build = validate_binding(workspace, plan)
            original_files = evidence_files(workspace, baseline["plan"]["id"])
            original = wire.decode(original_files["comparison.json"])
            build_files = evidence_files(workspace, build["plan"]["id"])
            result = verify_summary(plan["document"], report, original, build, files, build_files)
        if run["conclusion"] != "success":
            result.update(
                frozen=False,
                succeeded=False,
                verified=False,
                outcome="worker_infrastructure_failure",
                next_action="Inspect authenticated worker logs; no successful build/verification was established.",
            )
        return result
    if plan["kind"] == "analysis-plan":
        from mission_control_next.llvm_clang.diagnostics import summarize as analysis_summary

        result = analysis_summary(plan["document"], report, files, projection_version=projection_version)
        if run["conclusion"] != "success":
            result.update(
                completed=False,
                outcome="worker_infrastructure_failure",
                next_action="Inspect the failed GitHub worker logs and preserved partial evidence; original baseline remains preserved.",
            )
        return result
    result = original_observations(plan["document"]["request"], report)
    if run["conclusion"] != "success" and result["frozen"]:
        result.update(frozen=False, outcome="worker_infrastructure_failure")
    return result


def reopen(workspace: Any, plan_id: Any) -> Any:
    """Recover a saved plan, approval, execution evidence, and result for review."""
    snapshot = current_read_snapshot(workspace) if workflow_scope.active() is None else None
    if snapshot is not None and plan_id in snapshot.completed_plans:
        return deepcopy(snapshot.completed_plans[plan_id])
    plan = _plan(workspace, plan_id)
    names = kinds(plan)
    claim = store.child(workspace, plan, names["claim"])
    decision = store.child(workspace, plan, names["decision"])
    result = store.child(workspace, claim, names["result"]) if claim else None
    if decision and (
        decision["document"]["plan_sha256"] != plan["sha256"]
        or decision["document"]["review_sha256"] != plan["document"]["review_sha256"]
    ):
        raise IntegrityError("Saved decision no longer binds the prepared plan.")
    if claim and (not decision or claim["document"]["review_sha256"] != plan["document"]["review_sha256"]):
        raise IntegrityError("Saved dispatch lacks its matching decision.")
    value = {
        "plan": plan,
        "decision": decision,
        "claim": claim,
        "result": result,
        "state": (
            "Result preserved" if result else "Reconciliation required" if claim else "Awaiting exact plan approval"
        ),
    }
    if not claim:
        import time

        expired = plan["document"]["request"]["expires_at"] < time.time()
        value["review_expired"] = expired
        value["next_action"] = (
            "Repeat the original planning options with --renew, review the new request and approve its exact hash. No execution was submitted."
            if expired
            else "Review the saved commands, inputs, dependencies and destination, then approve this exact plan hash."
        )
        if expired:
            value["state"] = "Review expired; renew the unclaimed plan for review"
        if expired and not decision and plan["kind"] in ("build-plan", "verification-plan"):
            value["next_action"] = (
                "Review this exact saved target scope and record the user's decision with review-execution. After actual approval, renew-target-review may refresh identical identity/lifetime fields before execution; material changes require review. No execution was submitted."
            )
        if decision and not expired:
            value.update(
                state="Execution approved; ready to dispatch",
                next_action="Execute this exact saved plan with its recorded review hash and actor. The recorded decision has not submitted a job.",
            )
        elif decision and expired and plan["kind"] in ("build-plan", "verification-plan"):
            value.update(
                state="Approved scope; request window expired",
                next_action="Use renew-target-review for this plan to refresh only identity/lifetime under the recorded approval. Material changes require review; renewal never dispatches.",
            )
    if result and result["document"].get("evidence"):
        evidence = result["document"]["evidence"]
        archive = store.blob(workspace, evidence["archive_sha256"])
        logs = store.blob(workspace, evidence["logs_sha256"])
        if evidence.get("logs_archive_sha256"):
            from mission_control_next.github.jobs import log_archive_text

            if log_archive_text(store.blob(workspace, evidence["logs_archive_sha256"])) != logs:
                raise IntegrityError("Saved readable logs differ from the retained authenticated log archive.")
        files = read_archive(archive)
        if wire.manifest(files) != evidence["manifest"]:
            raise IntegrityError("Saved execution evidence manifest changed.")
        report = wire.decode(files["comparison.json"])
        from mission_control_next.github.jobs import GitHub

        run = result["document"]["run"]
        GitHub.check_run(plan["document"]["request"], run)
        if (
            report.get("ci")
            != dict(
                repository=plan["document"]["request"]["repository"],
                run_id=str(run["id"]),
                run_attempt="1",
                commit=plan["document"]["request"]["source_revision"],
            )
            or report.get("record_sha256") != evidence["report_sha256"]
        ):
            raise IntegrityError("Saved report, run or producer binding changed.")
        wire.verify_response(plan["document"]["request"], report, files)
        if ("PROJECT_EVIDENCE " + report["record_sha256"]).encode() not in logs:
            raise IntegrityError("Saved authenticated logs no longer bind the report.")
        stored_version = result["document"]["summary"].get("projection_version", 1)
        expected_summary = summarize(plan, report, files, run, projection_version=stored_version, workspace=workspace)
        if result["document"]["summary"] != expected_summary:
            raise IntegrityError("Saved baseline summary differs from raw observations.")
        if result["document"]["frozen"] != expected_summary["frozen"]:
            raise IntegrityError("Frozen baseline status differs from execution evidence.")
        value["evidence_verified"] = True
        if plan["kind"] == "analysis-plan":
            value["analysis"] = summarize(plan, report, files, run, workspace=workspace)
            value["stored_summary_version"] = stored_version
            if stored_version != value["analysis"]["projection_version"]:
                value["analysis_projection_note"] = (
                    "The immutable journal summary retains its original version; current findings are reprojected in analysis from the same verified raw evidence. No execution or result rewrite occurred."
                )
            value["state"] = (
                "Analysis completed" if expected_summary["completed"] else "Analysis blocked; inspect evidence"
            )
        elif plan["kind"] in ("build-plan", "verification-plan"):
            key = "build" if plan["kind"] == "build-plan" else "verification"
            value[key] = expected_summary
            value["state"] = (
                (
                    "Target build preserved; unverified"
                    if expected_summary.get("succeeded")
                    else "Target build failed; inspect findings"
                )
                if key == "build"
                else (
                    "Frozen target checks verified"
                    if expected_summary.get("verified")
                    else "Target verification failed; inspect differences"
                )
            )
            value["next_action"] = expected_summary["next_action"]
    elif result and result["document"].get("logs_sha256"):
        store.blob(workspace, result["document"]["logs_sha256"])
        value["state"] = "Execution infrastructure failed; inspect the preserved GitHub logs"
    if claim and not result:
        value["next_action"] = (
            "Resume this same plan to reconcile its dispatch and import evidence. Never submit another job for this claim."
        )
        history = [r for r in store.records(workspace, plan["revision_id"]) if r["parent_id"] == claim["id"]]
        recovered = {r["document"]["error_record"] for r in history if r["kind"] == names["recovery"]}
        errors = [r for r in history if r["kind"] == names["error"] and r["id"] not in recovered]
        if errors:
            value["last_error"] = errors[-1]["document"]
            value["state"] = "Recovery required; inspect the saved problem and resume this plan"
        runs = [
            r
            for r in store.records(workspace, plan["revision_id"])
            if r["parent_id"] == claim["id"] and r["kind"] == names["run"]
        ]
        if runs:
            value["run"] = runs[-1]["document"]
            if not errors:
                value["state"] = "GitHub " + runs[-1]["document"]["status"]
    if snapshot is not None and value.get("evidence_verified"):
        snapshot.completed_plans[plan_id] = deepcopy(value)
    return value


def execute(workspace: Path, plan_id: Any, approved_hash: Any, *, actor: Any, github: Any = None) -> Any:
    """Submit the approved execution plan or resume its existing attempt."""
    plan = _plan(workspace, plan_id)
    names = kinds(plan)
    value = plan["document"]
    if approved_hash != value["review_sha256"] or not isinstance(actor, str) or not actor.strip():
        raise ValueError("Approve the concrete prepared plan's exact review_sha256 and identify the decision actor.")
    existing_claim = store.child(workspace, plan, names["claim"])
    if existing_claim and store.child(workspace, existing_claim, names["result"]):
        return reopen(workspace, plan_id)
    if plan["kind"] == "build-plan" and store.child(workspace, plan, "cached-build-association"):
        raise ValueError(
            "This scope selected a validated cached target-build artifact. Prepare verification using that association; no fresh build was submitted."
        )
    if plan["kind"] in ("build-plan", "verification-plan"):
        for peer in reversed(store.records(workspace, plan["revision_id"])):
            if (
                peer["id"] != plan_id
                and peer["kind"] == plan["kind"]
                and peer["document"]["planning_sha256"] == value["planning_sha256"]
            ):
                preserved = reopen(workspace, peer["id"])
                if preserved.get("build", {}).get("succeeded") or preserved.get("verification", {}).get("verified"):
                    return preserved
    # Saved approvals survive restart; unclaimed requests still expire.
    review(workspace, plan_id, approved_hash, actor=actor)
    if store.child(workspace, plan, names["claim"]):
        return reconcile(workspace, plan_id, github=github)
    if github is None:
        from mission_control_next.github.jobs import GitHub

        github = GitHub(workspace, value.get("connection"))
    existing = github.observe(value["request"])
    # A restored pre-claim backup may still name an already dispatched run.
    # Expiry forbids a new submission; it must not prevent recovering that run.
    if not existing:
        wire.validate(value["request"], historical=False)
    publication = github.published()
    claim, created = store.append(
        workspace,
        plan["revision_id"],
        names["claim"],
        {"review_sha256": approved_hash, "publication": publication},
        parent=plan_id,
        key=names["claim"] + ":" + plan_id,
    )
    if created and not existing:
        # Save the claim first; recover failures without dispatching again.
        github.dispatch(value["request"])
    return reconcile(workspace, plan_id, github=github, run_id=existing["id"] if existing else None)


def review(workspace: Path, plan_id: Any, approved_hash: Any, *, actor: Any) -> Any:
    """Record a real exact-scope decision without dispatching or using providers."""
    plan = _plan(workspace, plan_id)
    names = kinds(plan)
    if approved_hash != plan["document"]["review_sha256"] or not isinstance(actor, str) or not actor.strip():
        raise ValueError("Approve the exact prepared execution hash and identify the user decision actor.")
    decision = {"decision": "approve", "actor": actor, "plan_sha256": plan["sha256"], "review_sha256": approved_hash}
    return store.append(
        workspace,
        plan["revision_id"],
        names["decision"],
        decision,
        parent=plan_id,
        key=names["decision"] + ":" + plan_id,
    )[0]


def reconcile(workspace: Path, plan_id: Any, *, github: Any = None, run_id: Any = None) -> Any:
    """Recover a remote attempt's outcome and record it against the approved plan."""
    saved = reopen(workspace, plan_id)
    if saved["result"]:
        return saved
    plan, claim = saved["plan"], saved["claim"]
    names = kinds(plan)
    if claim is None:
        raise ValueError("This plan has no approved one-use dispatch claim.")
    if github is None:
        from mission_control_next.github.jobs import GitHub

        github = GitHub(workspace, plan["document"].get("connection"))
    old = [
        r
        for r in store.records(workspace, plan["revision_id"])
        if r["kind"] == names["run"] and r["parent_id"] == claim["id"]
    ]
    if run_id and old and str(old[-1]["document"]["id"]) != str(run_id):
        raise ValueError("The claim already identifies a different run.")
    run = github.observe(plan["document"]["request"], run_id or (old[-1]["document"]["id"] if old else None))
    if run is None:
        return {**saved, "state": "Dispatch unconfirmed; reconcile later. Redispatch is prohibited."}
    if saved.get("last_error"):
        errors = [
            r
            for r in store.records(workspace, plan["revision_id"])
            if r["parent_id"] == claim["id"] and r["kind"] == names["error"]
        ]
        for error in errors:
            store.append(
                workspace,
                plan["revision_id"],
                names["recovery"],
                {"error_record": error["id"], "run_id": run["id"]},
                parent=claim["id"],
                key=names["recovery"] + ":" + error["id"],
            )
    store.append(
        workspace,
        plan["revision_id"],
        names["run"],
        run,
        parent=claim["id"],
        key=names["run"] + ":" + plan_id + ":" + identity(run),
    )
    if run["status"] != "completed":
        return reopen(workspace, plan_id)
    evidence = github.collect(plan["document"]["request"], run)
    github.release(plan["document"]["request"])  # an uploaded request is no longer needed once its run is collected
    if evidence is None:
        # Missing receipts are infrastructure failures, not source findings.
        logs = (
            github.logs(run["id"])
            if hasattr(github, "logs")
            else github.command(
                ["run", "view", str(run["id"]), "--repo", plan["document"]["request"]["repository"], "--log"]
            )
        )
        result = {
            "frozen": False,
            "summary": {
                "outcome": "worker_infrastructure_failure",
                "source_outcome": "Unknown; authenticated execution receipt unavailable",
            },
            "run": run,
            "logs_sha256": sha256(logs),
            "evidence": None,
        }
        blobs = {sha256(logs): logs}
        if plan["kind"] == "analysis-plan":
            result["summary"].update(
                completed=False,
                next_action="Inspect the saved GitHub infrastructure logs and connection/worker configuration; source compatibility is unknown. Original baseline remains preserved.",
            )
    else:
        files = read_archive(evidence["archive"])
        summary = summarize(plan, evidence["report"], files, run, workspace=workspace)
        result = {
            "frozen": summary["frozen"],
            "summary": summary,
            "run": run,
            "evidence": {
                "archive_sha256": sha256(evidence["archive"]),
                "logs_sha256": sha256(evidence["logs"]),
                "artifact": evidence["artifact"],
                "manifest": evidence["manifest"],
                "report_sha256": evidence["report"]["record_sha256"],
            },
        }
        blobs = {sha256(evidence["archive"]): evidence["archive"], sha256(evidence["logs"]): evidence["logs"]}
        if evidence.get("log_archive"):
            digest = sha256(evidence["log_archive"])
            blobs[digest] = evidence["log_archive"]
            result["evidence"].update(logs_archive_sha256=digest, logs_format="github-attempt-log-archive-v1")
    store.append(
        workspace,
        plan["revision_id"],
        names["result"],
        result,
        parent=claim["id"],
        key=names["result"] + ":" + claim["id"],
        blobs=blobs,
    )
    return reopen(workspace, plan_id)


def project_baselines(workspace: Path, revision: str) -> Any:
    """Read the saved original-platform baseline runs for a project revision."""
    plans = [r for r in store.records(workspace, revision) if r["kind"] == "plan"]
    return [reopen(workspace, p["id"]) for p in plans]


def _save_error(workspace: Path, saved: Any, error: Any) -> None:
    names = kinds(saved["plan"])
    from mission_control_next.web_api.public_data import safe_message

    detail = {"type": type(error).__name__, "message": safe_message(error, workspace)}
    recovered = [
        r
        for r in store.records(workspace, saved["plan"]["revision_id"])
        if r["parent_id"] == saved["claim"]["id"] and r["kind"] == names["recovery"]
    ]
    generation = recovered[-1]["id"] if recovered else "initial"
    store.append(
        workspace,
        saved["plan"]["revision_id"],
        names["error"],
        detail,
        parent=saved["claim"]["id"],
        key=names["error"] + ":" + saved["plan"]["id"] + ":" + generation + ":" + identity(detail),
    )


def start(
    workspace: Path, plan_id: Any, approved_hash: Any, *, actor: Any, wait: bool = True, timeout_seconds: int = 4500
) -> Any:
    """Normal CLI/API operation: execute once, then automatically import evidence."""
    if not 0 <= timeout_seconds <= 4500:
        raise ValueError("Monitor timeout must be 0–4500 seconds.")
    plan = _plan(workspace, plan_id)
    if approved_hash != plan["document"]["review_sha256"] or not isinstance(actor, str) or not actor.strip():
        raise ValueError("Approve the concrete prepared plan's exact review_sha256 and identify the decision actor.")
    try:
        saved = execute(workspace, plan_id, approved_hash, actor=actor)
    except (ValueError, OSError) as error:
        saved = reopen(workspace, plan_id)
        if saved["claim"] is None:
            raise
        _save_error(workspace, saved, error)
        saved = reopen(workspace, plan_id)
    return (
        monitor(workspace, plan_id, timeout_seconds=timeout_seconds)
        if wait and saved["claim"] and not saved["result"]
        else saved
    )


def monitor(
    workspace: Path, plan_id: Any, *, timeout_seconds: int = 4500, poll_seconds: int = 10, github: Any = None
) -> Any:
    """Only observe an existing claim. Never dispatch or manufacture approval."""
    import time

    if not 0 <= timeout_seconds <= 4500 or not 0 < poll_seconds <= 60:
        raise ValueError("Monitor timeout must be 0–4500 seconds and poll interval 1–60 seconds.")
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            saved = reconcile(workspace, plan_id, github=github)
        except (ValueError, OSError) as error:
            saved = reopen(workspace, plan_id)
            if saved["claim"] is None:
                raise
            _save_error(workspace, saved, error)
            return reopen(workspace, plan_id)
        if saved["result"] or time.monotonic() >= deadline:
            return saved
        time.sleep(min(poll_seconds, max(0, deadline - time.monotonic())))


def evidence_files(workspace: Path, plan_id: Any) -> Any:
    """List the preserved evidence files for a completed execution plan."""
    saved = reopen(workspace, plan_id)
    if saved["result"] is None:
        raise ValueError("No imported execution evidence yet; approve or resume the saved plan.")
    document = saved["result"]["document"]
    evidence = document.get("evidence")
    if evidence:
        files = read_archive(store.blob(workspace, evidence["archive_sha256"]))
        files["github.log"] = store.blob(workspace, evidence["logs_sha256"])
        if evidence.get("logs_archive_sha256"):
            files["github-logs.zip"] = store.blob(workspace, evidence["logs_archive_sha256"])
        return files
    return {"github.log": store.blob(workspace, document["logs_sha256"])}


def read_evidence(workspace: Path, plan_id: Any, path: Any) -> Any:
    """Read a requested file from the execution's preserved evidence."""
    files = evidence_files(workspace, plan_id)
    if path not in files:
        raise ValueError("Evidence member is absent from this exact saved result.")
    return files[path]
