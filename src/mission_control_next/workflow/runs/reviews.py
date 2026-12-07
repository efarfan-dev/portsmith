"""saved review display, and renewing a target approval when only its expiry changed."""

from typing import Any
from pathlib import Path
from copy import deepcopy
import time

import mission_control_next.workflow.runs.execution as execution
import mission_control_next.workflow.records.journal as store
from mission_control_next.storage.identities import identity


def pending_review(model: Any) -> Any:
    """one saved review someone can act on now. never prepares or approves work."""
    view = model["project"]
    primary = model.get("primary") or {}
    common = dict(
        project_id=view["project"]["id"],
        project_name=view["project"]["name"],
        revision_id=view["revision"]["id"],
        source_tree_sha256=view["revision"]["tree_sha256"],
    )
    if primary.get("kind") == "patch-review":
        saved = model["repair"]
        proposal = saved["proposal"]
        doc = proposal["document"]
        return dict(
            common,
            kind="repair",
            state=saved["state"],
            request_id=saved["request"]["id"],
            proposal_id=proposal["id"],
            review_sha256=doc["review_sha256"],
            diff=doc["diff"],
            explanation=doc["response"]["explanation"],
            behavior_effects=doc["response"]["behavior_effects"],
            limitations=doc["response"]["limitations"],
            comparison=doc["response"]["comparison"],
            execution_included=False,
        )
    saved = None
    if primary.get("kind") == "execution-review":
        saved = next(
            (
                s
                for s in [
                    model.get("analysis"),
                    model.get("build"),
                    model.get("verification"),
                    *(view.get("baselines", [])),
                ]
                if s and s["plan"]["id"] == primary["plan"]["id"]
            ),
            None,
        )
    elif not model["baseline"] and view.get("baselines"):
        saved = view["baselines"][-1]
    elif primary.get("kind") == "plan-analysis":
        saved = model.get("analysis")
    if not saved or saved["decision"] or saved["claim"] or saved["result"]:
        return None
    plan = saved["plan"]
    doc = plan["document"]
    connection = doc.get("connection") or {}
    return dict(
        common,
        kind="execution",
        state=saved["state"],
        plan_id=plan["id"],
        operation=doc["request"]["phase"],
        revision_id=plan["revision_id"],
        review_sha256=doc["review_sha256"],
        review_expired=saved.get("review_expired", False),
        repository=doc["request"]["repository"],
        owner=connection.get("repository", {}).get("owner", {}).get("login"),
        account=connection.get("account", {}).get("login"),
        worker=doc["request"]["source_revision"],
        platform=doc["platform"],
        commands=doc["commands"],
        configuration=doc["configuration"],
        checks=doc["checks"],
        limits=doc["request"]["capture_plan"]["runner"]["limits"],
    )


def scope(request: Any) -> Any:
    """drop only the request's identity and lifetime."""
    value = deepcopy(request)
    for name in ("review_sha256", "capture_plan_sha256", "created_at", "expires_at"):
        value.pop(name)
    for name in ("id", "nonce", "created_at", "expires_at"):
        value["capture_plan"].pop(name)
    return value


def renew_approved_review(workspace: Path, plan_id: Any) -> Any:
    """refresh only identity and lifetime, after a real recorded exact-scope approval."""
    saved = execution.reopen(workspace, plan_id)
    plan = saved["plan"]
    doc = plan["document"]
    if plan["kind"] not in ("build-plan", "verification-plan") or not saved["decision"]:
        raise ValueError(
            "Record the user's exact target execution approval with review-execution first; no decision is inferred."
        )
    for record in reversed(store.records(workspace, plan["revision_id"])):
        if record["kind"] == "review-renewal" and record["document"]["prior_decision_id"] == saved["decision"]["id"]:
            renewed = execution.reopen(workspace, record["parent_id"])
            if renewed["claim"] or renewed["plan"]["document"]["request"]["expires_at"] >= time.time():
                return renewed["plan"]
            return renew_approved_review(workspace, renewed["plan"]["id"])
    if saved["claim"]:
        return plan  # keep the existing attempt.
    if doc["request"]["expires_at"] >= time.time():
        return plan
    from mission_control_next.workflow.runs.target import prepare_build
    from mission_control_next.workflow.runs.target import prepare_verification

    if plan["kind"] == "build-plan":
        renewed = prepare_build(
            workspace,
            doc["project_id"],
            analysis_plan=doc["analysis_plan_id"],
            revision=plan["revision_id"],
            renew=True,
        )
    else:
        renewed = prepare_verification(workspace, doc.get("cache_association_id") or doc["build_plan_id"], renew=True)
    if scope(doc["request"]) != scope(renewed["document"]["request"]):
        raise ValueError(
            "Material execution scope changed; the prepared plan "
            + renewed["id"]
            + " requires a new user review. No approval transferred or execution submitted."
        )
    if execution.reopen(workspace, renewed["id"])["claim"]:
        return renewed
    old = saved["decision"]
    execution.review(workspace, renewed["id"], renewed["document"]["review_sha256"], actor=old["document"]["actor"])
    store.append(
        workspace,
        plan["revision_id"],
        "review-renewal",
        dict(
            prior_plan_id=plan_id,
            prior_decision_id=old["id"],
            prior_review_sha256=doc["review_sha256"],
            current_review_sha256=renewed["document"]["review_sha256"],
            normalized_scope_sha256=identity(scope(doc["request"])),
            changes=["request identity", "nonce", "review lifetime", "derived hashes"],
            execution_submitted=False,
        ),
        parent=renewed["id"],
        key="review-renewal:" + renewed["id"],
    )
    return renewed
