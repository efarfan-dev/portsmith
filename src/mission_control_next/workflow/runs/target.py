"""Accepted/unchanged target builds and frozen verification via the shared worker."""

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
import mission_control_next.workflow.repairs.revisions as revision_service
import mission_control_next.github.wire as wire
from mission_control_next.storage.identities import identity
from mission_control_next.storage.project_store import IntegrityError


def _reference(saved: Any) -> Any:
    result = saved["result"]
    evidence = result["document"]["evidence"]
    return dict(
        record=result["id"],
        run_id=str(result["document"]["run"]["id"]),
        artifact=evidence["artifact"]["name"],
        artifact_sha256=wire.identity(evidence["manifest"]),
        report_sha256=evidence["report_sha256"],
        source_sha256=saved["plan"]["document"]["request"]["capture_plan"]["source_sha256"],
        profile=wire.PROFILE,
    )


def validate_binding(workspace: Path, plan: Any) -> Any:
    """Require target execution to match the approved source and baseline evidence."""
    doc = plan["document"]
    capture = doc["request"]["capture_plan"]
    baseline = execution.reopen(workspace, doc["baseline_plan_id"])
    original = baseline["plan"]["document"]
    if (
        baseline["plan"]["kind"] != "plan"
        or not baseline["result"]
        or not baseline["result"]["document"]["frozen"]
        or original["project_id"] != doc["project_id"]
        or _reference(baseline) != capture["baseline_reference"]
        or baseline["plan"]["revision_id"] != capture["original_revision"]
        or doc["checks"] != original["checks"]
        or doc["source_mapping"] != original["source_mapping"]
        or doc["generated_files"] != original["generated_files"]
    ):
        raise IntegrityError("Target execution differs from its frozen original source/input association.")
    analysis = execution.reopen(workspace, doc["analysis_plan_id"])
    if (
        analysis["plan"]["kind"] != "analysis-plan"
        or analysis["plan"]["document"]["baseline_plan_id"] != baseline["plan"]["id"]
        or not analysis.get("analysis", {}).get("completed")
        or analysis["plan"]["document"]["platform"] != doc["platform"]
    ):
        raise IntegrityError("Target execution requires its completed source-bound analysis.")
    if plan["revision_id"] != baseline["plan"]["revision_id"]:
        promoted = revision_service.reopen(workspace, doc["project_id"], plan["revision_id"])["promotion"]
        translation = promoted["document"].get("purpose") == "source_translation"
        bound = (
            (
                revision_service.accepted_ancestor(
                    workspace, doc["project_id"], plan["revision_id"], baseline["plan"]["revision_id"]
                )
                and analysis["plan"]["revision_id"] == baseline["plan"]["revision_id"]
            )
            if translation
            else (
                promoted["document"]["analysis_plan_id"] == analysis["plan"]["id"]
                and promoted["document"]["base_revision"] == baseline["plan"]["revision_id"]
            )
        )
        if promoted["id"] != doc["promotion_id"] or not bound:
            raise IntegrityError("Target build differs from its accepted repair/revision association.")
    elif doc["promotion_id"] is not None or not analysis["analysis"]["compilation"]["succeeded"]:
        raise IntegrityError(
            "An unchanged path requires successful original target compilation; no repair was accepted."
        )
    if (
        doc["configuration"]["build"]["system"] != original["configuration"]["build"]["system"]
        or doc["configuration"]["dependencies"]["manager"] != original["configuration"]["dependencies"]["manager"]
    ):
        raise IntegrityError("Target execution cannot silently replace the original build/dependency system.")
    for previous in (original, analysis["plan"]["document"]):
        previous_binding = previous.get("connection")
        if previous_binding and (
            doc["connection"]["id"] != previous_binding["id"]
            or doc["connection"]["account"] != previous_binding["account"]
            or doc["connection"]["repository"] != previous_binding["repository"]
        ):
            raise IntegrityError("Target execution changed the selected account or repository.")
    if plan["kind"] == "verification-plan":
        build = execution.reopen(workspace, doc["build_plan_id"])
        cached = doc.get("cache_association_id")
        if cached:
            from mission_control_next.storage.build_cache import association

            record, prepared, origin = association(workspace, cached)
            if (
                record["revision_id"] != plan["revision_id"]
                or prepared["document"]["project_id"] != doc["project_id"]
                or origin["plan"]["id"] != build["plan"]["id"]
                or wire.validate(build["plan"]["document"]["request"]) != wire.validate(doc["request"])
            ):
                raise IntegrityError("Cached verification differs from its complete source/input/artifact association.")
        if (
            build["plan"]["kind"] != "build-plan"
            or not cached
            and build["plan"]["revision_id"] != plan["revision_id"]
            or not build.get("build", {}).get("succeeded")
            or build["plan"]["document"]["configuration"] != doc["configuration"]
            or not cached
            and build["plan"]["document"]["analysis_plan_id"] != analysis["plan"]["id"]
            or build["plan"]["document"]["connection"] != doc["connection"]
        ):
            raise IntegrityError("Verification differs from its exact successful retained build.")
        reference = _reference(build)
        expected = {k: reference[k] for k in ("record", "run_id", "artifact", "artifact_sha256", "report_sha256")}
        expected["plan_sha256"] = wire.identity(build["plan"]["document"]["request"]["capture_plan"])
        if doc["request"]["build"] != expected:
            raise IntegrityError("Retained binary reference differs from the authenticated build.")
        return baseline, build
    return baseline, None


def prepare_build(
    workspace: Any, project: str, *, analysis_plan: Any, revision: Any = None, renew: bool = False
) -> Any:
    """Save a target build plan linked to the original baseline and Clang analysis."""
    view, files, _ = project_store._load(workspace, project, revision)
    analysis = execution.reopen(workspace, analysis_plan)
    if analysis["plan"]["kind"] != "analysis-plan" or analysis["plan"]["document"]["project_id"] != project:
        raise ValueError("Choose this project's saved target analysis.")
    if not analysis.get("analysis", {}).get("completed"):
        raise ValueError("Complete/recover the actual target analysis first.")
    promotion = revision_service.promotion(workspace, view["revision"]["id"])
    if view["revision"]["id"] != analysis["plan"]["revision_id"]:
        revision_service.reopen(workspace, project, view["revision"]["id"])
    elif not analysis["analysis"]["compilation"]["succeeded"]:
        raise ValueError(
            "Target compilation failed. Review/accept the actual Repair Engineer patch and promote its new revision first."
        )
    baseline = execution.reopen(workspace, analysis["plan"]["document"]["baseline_plan_id"])
    doc = deepcopy(analysis["plan"]["document"])
    doc.update(
        operation="target-build",
        revision_id=view["revision"]["id"],
        source_tree_sha256=view["revision"]["tree_sha256"],
        inspection_sha256=identity(view["inspection"]),
        analysis_plan_id=analysis_plan,
        promotion_id=promotion["id"] if promotion else None,
        state="Ready for exact target-build review",
    )
    doc["scope"]["limitations"] = [
        "Build all existing CMake targets required by the complete frozen CTest suite; no tests execute in this build operation.",
        "The checked worker only admits phase target-build as the retained input of verification. The analysis receipt cannot substitute for that build; analysis may omit test executables and auxiliary harnesses.",
        "This build produces binaries from source, not from LLVM IR; existing analysis/IR/baseline evidence is retained.",
    ]
    execution_files = {name: files[path] for name, path in doc["source_mapping"].items()}
    execution_files.update({n: raw.encode() for n, raw in doc["generated_files"].items()})
    return _prepare(workspace, doc, execution_files, baseline, "build-plan", renew=renew)


def prepare_verification(workspace: Path, build_plan: Any, *, renew: bool = False) -> Any:
    """Save verification for the exact target build artifact selected for comparison."""
    identifier = store.get(workspace, build_plan)
    cached = None
    if identifier["kind"] == "cached-build-association":
        from mission_control_next.storage.build_cache import association

        cached, prepared, build = association(workspace, build_plan)
    else:
        build = execution.reopen(workspace, build_plan)
    if build["plan"]["kind"] != "build-plan":
        raise ValueError(
            "The checked worker requires a successful target-build receipt; target-analysis artifacts cannot be used for verification. Prepare plan-target-build without repeating baseline or analysis."
        )
    if not build.get("build", {}).get("succeeded"):
        raise ValueError(
            "A successful authenticated target build and retained executable are required before verification."
        )
    doc = deepcopy(prepared["document"] if cached else build["plan"]["document"])
    doc.update(
        operation="target-verify",
        build_plan_id=build["plan"]["id"],
        state="Ready for exact frozen-test verification review",
    )
    if cached:
        doc["cache_association_id"] = cached["id"]
    doc["scope"]["limitations"] = [
        "Run the complete frozen inputs and existing suites against the exact retained target build; no source compilation or dependency reinstall.",
        "Exact CLI stdout/stderr/exit; complete CTest inventory and structured pass results; raw successful test output and timing are retained, not equality-compared.",
        "Results apply only to these inputs, compiler flags, sanitizer configuration and environment; program peak memory is not measured.",
    ]
    baseline = execution.reopen(workspace, doc["baseline_plan_id"])
    reference = _reference(build)
    build_reference = {k: reference[k] for k in ("record", "run_id", "artifact", "artifact_sha256", "report_sha256")}
    build_reference["plan_sha256"] = wire.identity(build["plan"]["document"]["request"]["capture_plan"])
    return _prepare(
        workspace,
        doc,
        wire.validate(build["plan"]["document"]["request"]),
        baseline,
        "verification-plan",
        renew=renew,
        build_reference=build_reference,
    )


def _prepare(
    workspace: Path, doc: Any, files: Any, baseline: Any, kind: Any, *, renew: Any, build_reference: Any = None
) -> Any:
    for field in ("request", "commands", "review_sha256", "authorization", "planning_sha256", "build_plan_id"):
        if field != "build_plan_id" or kind != "verification-plan":
            doc.pop(field, None)
    binding = repository.execution_binding(workspace, required=False)
    if binding is not None:
        doc["connection"] = binding
    fingerprint = identity({**doc, "retained_build": build_reference})
    for old in reversed(store.records(workspace, doc["revision_id"])):
        if old["kind"] == kind and old["document"].get("planning_sha256") == fingerprint:
            saved = execution.reopen(workspace, old["id"])
            if (
                not renew
                or saved["result"]
                and (saved.get("build", {}).get("succeeded") or saved.get("verification", {}).get("verified"))
            ):
                return old
    if binding is None:
        raise ValueError("Restore the selected account/repository/checked worker before preparing new execution.")
    for claim in store.records(workspace, doc["revision_id"]):
        if claim["kind"] in ("claim", "analysis-claim", "build-claim", "verification-claim"):
            result_kind = claim["kind"].replace("claim", "result")
            if not store.child(workspace, claim, result_kind):
                raise ValueError(
                    "Resume/reconcile the existing execution before preparing another: " + claim["parent_id"]
                )
    identifier, nonce, now = uuid4().hex, uuid4().hex, int(time.time())
    original_capture = baseline["plan"]["document"]["request"]["capture_plan"]
    capture = deepcopy(original_capture)
    source_digest = wire.identity(wire.manifest(files))
    capture.update(
        id=identifier,
        nonce=nonce,
        created_at=now,
        expires_at=now + 900,
        mode="target",
        platform=doc["platform"],
        revision=doc["revision_id"],
        execution_source_revision=doc["revision_id"],
        source_sha256=source_digest,
        current_source_sha256=source_digest,
        manifest=wire.manifest(files),
        baseline=baseline["result"]["id"],
        baseline_reference=_reference(baseline),
        runner=wire.describe(files, doc["checks"], doc["platform"], nonce, doc["configuration"]),
    )
    capture["execution_connection"] = {
        "id": binding["id"],
        "account_id": binding["account"]["id"],
        "repository_id": binding["repository"]["id"],
        "owner_id": binding["repository"]["owner"]["id"],
    }
    baseline_files = execution.evidence_files(workspace, baseline["plan"]["id"])
    if doc["configuration"]["dependencies"]["manager"] == "conan" and "retained/resolved.lock" in baseline_files:
        lock = baseline_files["retained/resolved.lock"]
        capture["dependency_lock"] = dict(
            data_base64=base64.b64encode(lock).decode(), sha256=wire.sha(lock), origin=baseline["result"]["id"]
        )
    request = wire.request(
        capture,
        binding["worker"]["commit"],
        doc["operation"],
        repository=binding["repository"]["full_name"],
        build=build_reference,
    )
    doc.update(
        planning_sha256=fingerprint,
        request=request,
        review_sha256=request["review_sha256"],
        commands=wire.approved_steps(request),
        authorization=dict(
            scope="Execute this exact " + doc["operation"] + " once; no other source or comparison-policy changes",
            review_sha256=request["review_sha256"],
            expires_at=now + 900,
            repository=request["repository"],
            producer_commit=request["source_revision"],
        ),
    )
    record = dict(id=identifier, kind=kind, revision_id=doc["revision_id"], document=doc)
    validate_binding(workspace, record)
    return store.append(workspace, doc["revision_id"], kind, doc, identifier=identifier)[0]


def summarize_build(plan: Any, report: Any, files: Any) -> Any:
    """Explain the target build outcome supported by its recorded worker stages."""
    from mission_control_next.llvm_clang.diagnostics import summarize

    result = summarize(plan, report, files)
    expected = wire.approved_steps(plan["request"])
    stages = report["response"]["stages"]
    executable = "retained/build/" + wire.executable_name(
        plan["configuration"]["build"]["executable"], plan["platform"]
    )
    succeeded = (
        len(stages) == len(expected)
        and all(s["exit_code"] == 0 and not s.get("reason") and s["child_reaped"] for s in stages)
        and report["response"].get("cleanup_confirmed") is True
        and executable in files
        and bool(files[executable])
    )
    result.update(
        succeeded=succeeded,
        verified=False,
        frozen=False,
        executable={"member": executable, "sha256": wire.sha(files[executable]) if executable in files else None},
        next_action=(
            "Prepare exact frozen-test verification of this retained build."
            if succeeded
            else "Inspect build/dependency/compiler logs; preserve the baseline and review a corrected candidate/configuration."
        ),
    )
    result["llvm_ir"][
        "explanation"
    ] = "No new IR requested by target-build; earlier unchanged-source analysis IR remains preserved separately."
    return result


def project_targets(workspace: Path, revision: str) -> Any:
    """Read target build and verification plans saved for the selected revision."""
    return [
        execution.reopen(workspace, r["id"])
        for r in store.records(workspace, revision)
        if r["kind"] in ("build-plan", "verification-plan")
    ]
