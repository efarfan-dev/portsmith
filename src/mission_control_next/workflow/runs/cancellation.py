"""Exactly reviewed cancellation of one existing run; never dispatch or force-cancel."""

from typing import Any
from pathlib import Path
import time
from mission_control_next.workflow.runs import execution
from mission_control_next.workflow.records import journal
from mission_control_next.storage.identities import identity


def prepare(workspace: Path, plan_id: Any) -> Any:
    """Show the exact execution and scope the owner would authorize canceling."""
    saved = execution.reopen(workspace, plan_id)
    if saved["result"]:
        return dict(ready=False, state="Already terminal; saved result retained")
    if not saved["claim"] or not saved.get("run"):
        return dict(
            ready=False, state="Reconcile this same saved attempt first; no confirmed run is available to cancel"
        )
    plan = saved["plan"]
    run = saved["run"]
    execution_run = plan["document"]["request"]
    if any(
        r["kind"] == "execution-cancel-attempt"
        and r["document"]["plan_id"] == plan_id
        and r["document"]["run_id"] == run["id"]
        for r in journal.records(workspace, plan["revision_id"])
    ):
        return dict(
            ready=False, state="Cancellation already requested or uncertain; monitor this saved run without retrying"
        )
    from mission_control_next.github.jobs import GitHub

    GitHub.check_run(execution_run, run)
    scope = dict(
        operation="Cancel existing GitHub run",
        plan_id=plan_id,
        plan_sha256=plan["sha256"],
        claim_id=saved["claim"]["id"],
        revision_id=plan["revision_id"],
        repository=execution_run["repository"],
        run_id=run["id"],
        run_attempt=run["run_attempt"],
        request_sha256=execution_run["review_sha256"],
        expires_at=time.time() + 600,
        notice="Request cancellation only. GitHub may finish first; keep monitoring the same attempt. No retry, redispatch or force-cancel.",
    )
    record = journal.append(
        workspace,
        plan["revision_id"],
        "execution-cancel-review",
        dict(scope=scope, review_sha256=identity(scope)),
        parent=plan_id,
    )[0]
    return dict(ready=True, review=record, scope=scope, review_sha256=record["document"]["review_sha256"])


def cancel(workspace: Path, identifier: Any, approved_hash: Any, actor: Any, github: Any = None) -> Any:
    """Apply an approved cancellation and preserve the observed outcome."""
    review = journal.get(workspace, identifier, "execution-cancel-review")
    scope = review["document"]["scope"]
    if (
        approved_hash != identity(scope)
        or approved_hash != review["document"]["review_sha256"]
        or not isinstance(actor, str)
        or not actor.strip()
    ):
        raise ValueError("Review the exact run cancellation and identify the deciding actor.")
    saved = execution.reopen(workspace, scope["plan_id"])
    plan = saved["plan"]
    if saved["result"]:
        return dict(state="Already terminal; no cancellation sent", saved=saved)
    if (
        plan["sha256"] != scope["plan_sha256"]
        or saved["claim"]["id"] != scope["claim_id"]
        or not saved.get("run")
        or saved["run"]["id"] != scope["run_id"]
        or saved["run"]["run_attempt"] != scope["run_attempt"]
    ):
        raise ValueError("The saved execution identity changed; review it again.")
    if scope["expires_at"] < time.time():
        raise ValueError("Cancellation review expired; prepare it again without repeating the execution.")
    previous = next(
        (
            r
            for r in journal.records(workspace, plan["revision_id"])
            if r["kind"] == "execution-cancel-attempt"
            and r["document"]["plan_id"] == plan["id"]
            and r["document"]["run_id"] == scope["run_id"]
        ),
        None,
    )
    if previous:
        return dict(state="Cancellation already requested or uncertain; monitor the same saved run", attempt=previous)
    if github is None:
        from mission_control_next.github.jobs import GitHub

        github = GitHub(workspace, plan["document"].get("connection"))
    attempt, created = journal.append(
        workspace,
        plan["revision_id"],
        "execution-cancel-attempt",
        dict(
            plan_id=plan["id"],
            run_id=scope["run_id"],
            review_id=identifier,
            actor=actor.strip(),
            state="One-use cancellation reserved; remote outcome not assumed",
        ),
        parent=identifier,
        key="execution-cancel-attempt:" + plan["id"] + ":" + str(scope["run_id"]),
    )
    if not created:
        return dict(state="Cancellation already requested or uncertain; monitor the same saved run", attempt=attempt)
    try:
        value = github.cancel(plan["document"]["request"], scope["run_id"])
        result = dict(state="Cancellation requested; monitor the same saved run", response=value, remote_terminal=False)
    except Exception as error:
        result = dict(
            state="Cancellation outcome uncertain; no automatic retry", error=str(error), remote_terminal=False
        )
    record = journal.append(
        workspace,
        plan["revision_id"],
        "execution-cancel-outcome",
        result,
        parent=attempt["id"],
        key="execution-cancel-outcome:" + attempt["id"],
    )[0]
    return dict(**result, attempt=attempt, outcome=record)
