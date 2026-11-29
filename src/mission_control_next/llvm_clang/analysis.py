"""Reviewed unchanged-target analysis, using the same execution/evidence engine."""

from typing import Any
from pathlib import Path
import mission_control_next.github.repository as repository

import base64
from copy import deepcopy
import time
from uuid import uuid4

import mission_control_next.workflow.runs.execution as execution
import mission_control_next.workflow.records.journal as store
from mission_control_next.storage import project_store
import mission_control_next.github.wire as wire
from mission_control_next.storage.identities import identity
from mission_control_next.storage.project_store import IntegrityError


def validate_baseline_binding(workspace: Path, plan: Any) -> Any:
    """Require a frozen baseline for the exact source and plan being analyzed."""
    value = plan["document"]
    baseline = execution.reopen(workspace, value["baseline_plan_id"])
    if baseline["plan"]["kind"] != "plan" or not baseline["result"] or not baseline["result"]["document"]["frozen"]:
        raise IntegrityError("Unchanged-target analysis requires its preserved successful original baseline.")
    original = baseline["plan"]["document"]
    evidence = baseline["result"]["document"]["evidence"]
    binding = value["request"]["capture_plan"]["baseline_reference"]
    expected = {
        "record": baseline["result"]["id"],
        "run_id": str(baseline["result"]["document"]["run"]["id"]),
        "artifact": evidence["artifact"]["name"],
        "artifact_sha256": wire.identity(evidence["manifest"]),
        "report_sha256": evidence["report_sha256"],
        "source_sha256": original["request"]["capture_plan"]["source_sha256"],
        "profile": wire.PROFILE,
    }
    if (
        binding != expected
        or value["baseline_result_id"] != baseline["result"]["id"]
        or value["original_platform"] != original["platform"]
        or value["project_id"] != original["project_id"]
        or plan["revision_id"] != baseline["plan"]["revision_id"]
        or value["source_tree_sha256"] != original["source_tree_sha256"]
        or value["checks"] != original["checks"]
        or value["request"]["repository"] != original["request"]["repository"]
        or wire.validate(value["request"]) != wire.validate(original["request"])
    ):
        raise IntegrityError("Analysis differs from its exact baseline/source/input/repository binding.")
    return baseline


def prepare(
    workspace: Path,
    project: str,
    *,
    target: Any,
    revision: Any = None,
    baseline_plan: Any = None,
    options: Any = None,
    renew: bool = False,
) -> Any:
    """Save the Clang analysis plan and evidence for the selected target."""
    if target not in wire.PLATFORMS:
        raise ValueError("Select a supported target operating system and CPU.")
    options = deepcopy({} if options is None else options)
    if not isinstance(options, dict) or set(options) - {"build", "dependencies", "sanitizers"}:
        raise ValueError(
            "Target options may select build/dependencies/sanitizers; original source and frozen checks cannot be changed."
        )
    for key in ("build", "dependencies"):
        if key in options and not isinstance(options[key], dict):
            raise ValueError("Target " + key + " options must be an object.")
    view, _, _ = project_store._load(workspace, project, revision)
    records = store.records(workspace, view["revision"]["id"])
    candidates = [r for r in records if r["kind"] == "plan" and (not baseline_plan or r["id"] == baseline_plan)]
    baselines = [execution.reopen(workspace, r["id"]) for r in candidates]
    baselines = [b for b in baselines if b["result"] and b["result"]["document"]["frozen"]]
    if not baselines:
        return {
            "project_id": project,
            "revision_id": view["revision"]["id"],
            "state": "Original baseline required",
            "next_action": "Review/execute the saved original-platform plan, then prepare target analysis from its actual frozen evidence.",
            "analysis": "Not run",
        }
    baseline = baselines[-1]
    original = baseline["plan"]["document"]
    files = wire.validate(original["request"])
    config = deepcopy(original["configuration"])
    for key, item in options.items():
        if key == "build":
            if not isinstance(item, dict):
                raise ValueError("Target build options must be an object.")
            config[key].update(item)
        else:
            config[key] = item
    wire.configuration(files, config)
    if config["build"]["system"] != original["configuration"]["build"]["system"]:
        raise ValueError("Keep the existing project build system for unchanged-source target analysis.")
    if config["dependencies"]["manager"] != original["configuration"]["dependencies"]["manager"]:
        raise ValueError(
            "Target analysis preserves the selected existing dependency manager; it does not migrate dependencies."
        )
    if config.get("build_modes"):
        raise ValueError(
            "This analysis increment supports one reviewed build mode per plan; multiple-mode evidence projection is not implemented. No subset was selected."
        )
    connection = repository.execution_binding(workspace, required=False)
    if connection is None:
        for old in reversed([r for r in records if r["kind"] == "analysis-plan"]):
            doc = old["document"]
            if (
                not renew
                and doc["baseline_plan_id"] == baseline["plan"]["id"]
                and doc["platform"] == wire.PLATFORMS[target]
                and doc["configuration"] == config
            ):
                execution.reopen(workspace, old["id"])
                return old
        return {
            "state": "Execution connection required",
            "next_action": "Restore/select the intended checked private execution connection.",
            "analysis": "Not run",
        }
    value = _analysis_capture(connection, original, target, config, baseline, view)
    fingerprint = identity(value)
    for old in reversed(
        [r for r in records if r["kind"] == "analysis-plan" and r["document"].get("planning_sha256") == fingerprint]
    ):
        saved = execution.reopen(workspace, old["id"])
        summary = saved["result"]["document"]["summary"] if saved["result"] else {}
        final_source_outcomes = (
            "target_build_completed",
            "source_compilation_failure",
            "linker_failure",
            "build_failure_without_source_diagnostic",
        )
        if not renew or summary.get("completed") and summary.get("outcome") in final_source_outcomes:
            return old
    for claim in [r for r in records if r["kind"] in ("claim", "analysis-claim")]:
        if store.child(workspace, claim, "result" if claim["kind"] == "claim" else "analysis-result") is None:
            raise ValueError(
                "Resume/reconcile the existing dispatch before preparing another analysis version: "
                + claim["parent_id"]
            )
    identifier, nonce, now = uuid4().hex, uuid4().hex, int(time.time())
    capture = deepcopy(original["request"]["capture_plan"])
    capture.update(
        id=identifier,
        nonce=nonce,
        created_at=now,
        expires_at=now + 900,
        mode="target",
        platform=value["platform"],
        baseline=baseline["result"]["id"],
        runner=wire.describe(files, value["checks"], value["platform"], nonce, config),
    )
    request = _analysis_request(baseline, capture, connection, workspace, config)
    value.update(
        planning_sha256=fingerprint,
        request=request,
        review_sha256=request["review_sha256"],
        commands=wire.approved_steps(request),
        authorization={
            "scope": "Run this exact unchanged-source target compilation/LLVM analysis once; no repair or behavior verification",
            "review_sha256": request["review_sha256"],
            "expires_at": now + 900,
            "repository": request["repository"],
            "producer_commit": request["source_revision"],
        },
    )
    return store.append(workspace, value["revision_id"], "analysis-plan", value, identifier=identifier)[0]


def _analysis_capture(connection: Any, original: Any, target: Any, config: dict, baseline: Any, view: Any) -> Any:
    if connection["repository"]["full_name"] != original["request"]["repository"]:
        raise ValueError(
            "The selected repository differs from the frozen baseline repository; no automatic redirection is allowed."
        )
    previous_repository = original.get("connection", {}).get("repository")
    if previous_repository and (
        connection["repository"]["id"] != previous_repository["id"]
        or connection["repository"]["owner"]["id"] != previous_repository["owner"]["id"]
    ):
        raise ValueError(
            "The repository/owner identity differs from the frozen baseline, even though its name matches. Restore the original selection."
        )
    value = {
        k: deepcopy(original[k])
        for k in (
            "project_id",
            "revision_id",
            "source_tree_sha256",
            "inspection_sha256",
            "source_mapping",
            "generated_files",
            "checks",
            "inspection",
            "advice_id",
        )
    }
    value.update(
        operation="target-analysis",
        original_platform=original["platform"],
        platform=wire.PLATFORMS[target],
        configuration=config,
        baseline_plan_id=baseline["plan"]["id"],
        baseline_result_id=baseline["result"]["id"],
        connection=connection,
        state="Ready for exact target-analysis review",
        test_observations="Not rerun in analysis; frozen original checks remain unchanged",
        scope={
            "build_system": config["build"]["system"],
            "selected_target": config["build"]["target"],
            "requested_ir_sources": config["build"]["sources"],
            "declared_targets": view["inspection"]["build"]["targets"],
            "limitations": [
                "Selected build target and its build-system dependency graph only; other link targets are not verified.",
                "IR is requested separately per listed translation unit using actual CMake compile context where available; it does not prove portability or behavior.",
                "The existing worker stops after a failed dependency/configuration/build/IR command; unexecuted operations and files are reported explicitly.",
            ],
        },
    )
    if "make" in view["inspection"]["build"]["systems"] and "cmake" not in view["inspection"]["build"]["systems"]:
        value["scope"]["limitations"].append(
            "The unchanged Make bridge preserves Make flags/targets, but cannot provide a CMake compile database for Make recipes. IR may be unavailable; this is a worker coverage limitation, not a source-compatibility finding."
        )
    return value


def _analysis_request(baseline: Any, capture: Any, connection: Any, workspace: Path, config: dict) -> Any:
    evidence = baseline["result"]["document"]["evidence"]
    capture["baseline_reference"] = {
        "record": baseline["result"]["id"],
        "run_id": str(baseline["result"]["document"]["run"]["id"]),
        "artifact": evidence["artifact"]["name"],
        "artifact_sha256": wire.identity(evidence["manifest"]),
        "report_sha256": evidence["report_sha256"],
        "source_sha256": capture["original_source_sha256"],
        "profile": wire.PROFILE,
    }
    capture["execution_connection"] = {
        "id": connection["id"],
        "account_id": connection["account"]["id"],
        "repository_id": connection["repository"]["id"],
        "owner_id": connection["repository"]["owner"]["id"],
    }
    baseline_files = execution.evidence_files(workspace, baseline["plan"]["id"])
    if config["dependencies"]["manager"] == "conan" and "retained/resolved.lock" in baseline_files:
        lock = baseline_files["retained/resolved.lock"]
        capture["dependency_lock"] = {
            "data_base64": base64.b64encode(lock).decode(),
            "sha256": wire.sha(lock),
            "origin": baseline["result"]["id"],
        }
    request = wire.request(
        capture, connection["worker"]["commit"], "target-analysis", repository=connection["repository"]["full_name"]
    )
    return request


def project_analyses(workspace: Path, revision: str) -> Any:
    """Retrieve the saved analyses associated with a project revision."""
    return [
        execution.reopen(workspace, r["id"]) for r in store.records(workspace, revision) if r["kind"] == "analysis-plan"
    ]
