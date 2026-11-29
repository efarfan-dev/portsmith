"""Original-platform evidence for the exact accepted repair and frozen contract."""

from typing import Any
from pathlib import Path
from copy import deepcopy

from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire
from mission_control_next.storage import project_store
from mission_control_next.workflow.runs import execution
from mission_control_next.workflow.records import journal


def matching_plan(workspace: Path, value: dict) -> Any:
    """Find the saved original-platform recheck for the current candidate and baseline."""
    frozen = value["plan"]
    child = value["candidate_revision"]
    for record in reversed(journal.records(workspace, child)):
        if record["kind"] != "plan":
            continue
        doc = record["document"]
        if (
            doc["source_tree_sha256"] == value["proposal"]["candidate_tree_sha256"]
            and doc["platform"] == wire.PLATFORMS.get(frozen.get("original"))
            and all(
                doc.get(k) == frozen.get(k)
                for k in ("configuration", "checks", "build_root", "source_mapping", "generated_files")
            )
        ):
            return record
    return None


def inspect(workspace: Path, value: dict) -> Any:
    """Show the recorded state of the original-platform recheck."""
    plan = matching_plan(workspace, value)
    if not plan:
        return None
    saved = execution.reopen(workspace, plan["id"])
    result = saved.get("result")
    doc = result["document"] if result else {}
    return dict(
        plan_id=plan["id"],
        revision=plan["revision_id"],
        submitted=bool(saved.get("claim")),
        result_id=result["id"] if result else None,
        run_id=(doc.get("run") or {}).get("id"),
        passed=bool(saved.get("evidence_verified") and doc.get("frozen")) if result else None,
    )


def prepare(workspace: Path, identifier: Any) -> Any:
    """Save the plan needed to verify the candidate on the original platform."""
    from mission_control_next.workflow.guided.journey import _baseline_lock, status

    with _baseline_lock:
        return _prepare(workspace, status(workspace, identifier))


def _prepare(workspace: Any, value: Any) -> Any:
    child = value["candidate_revision"]
    if (
        not value["proposal"]
        or child == value["root"]["revision_id"]
        or not value["plan"].get("original") in wire.RUNNERS
    ):
        raise ValueError("Apply a repair and choose a supported original platform first.")
    existing = matching_plan(workspace, value)
    if existing and not execution.reopen(workspace, existing["id"]).get("review_expired"):
        return existing
    view, source, _ = project_store._load(workspace, value["project_id"], child)
    if view["revision"]["tree_sha256"] != value["proposal"]["candidate_tree_sha256"]:
        raise ValueError("The current revision differs from the accepted proposal.")
    frozen = deepcopy(value["plan"])
    candidate, _ = planner.proposal(
        workspace,
        value["project_id"],
        revision=child,
        platform=frozen["original"],
        options={"build_root": frozen["build_root"]},
        use_saved_advice=False,
    )
    for key in (
        "configuration",
        "checks",
        "build_root",
        "source_mapping",
        "generated_files",
        "existing_test_files",
        "missing_configuration",
    ):
        candidate[key] = frozen[key]
    files = {name: source[path] for name, path in candidate["source_mapping"].items()}
    files.update({name: raw.encode() for name, raw in candidate["generated_files"].items()})
    candidate["commands"] = wire.steps(
        files, candidate["configuration"], candidate["checks"], candidate["platform"], "original"
    )
    return planner.prepare_proposal(workspace, candidate, files, renew=existing is not None)
