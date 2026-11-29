"""Source ZIPs bound to exact saved revisions and optional real verification."""

from typing import Any
from pathlib import Path
import io
import zipfile

import mission_control_next.workflow.runs.execution as execution
import mission_control_next.workflow.records.journal as store
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import encoded
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.file_handling.archives import pack


def _package(workspace: Any, project: Any, revision: Any, verification_plan: Any, branch: Any = None) -> tuple:
    view, files, _ = project_store._load(workspace, project, revision)
    metadata = dict(
        format="mission-control-source-export-v1",
        project_id=project,
        revision_id=view["revision"]["id"],
        parent_revision=view["revision"]["parent_id"],
        source_tree_sha256=view["revision"]["tree_sha256"],
        source_manifest=view["manifest"],
        verified=False,
        status="Source only; target behavior unverified",
        program_peak_memory="Not measured",
    )
    if branch:
        metadata["workflow_branch"] = branch
    members = {"source/" + name: raw for name, raw in files.items()}
    if verification_plan:
        saved = execution.reopen(workspace, verification_plan)
        if (
            saved["plan"]["kind"] != "verification-plan"
            or saved["plan"]["revision_id"] != view["revision"]["id"]
            or saved["plan"]["document"]["project_id"] != project
            or not saved.get("verification", {}).get("verified")
        ):
            raise ValueError(
                "A verified source download requires this exact revision's successful authenticated frozen-test comparison."
            )
        doc = saved["plan"]["document"]
        metadata.update(
            verified=True,
            status="Frozen inputs verified on the recorded target; limited coverage",
            verification_plan_id=verification_plan,
            verification_result_id=saved["result"]["id"],
            verification_run_id=saved["result"]["document"]["run"]["id"],
            build_plan_id=doc["build_plan_id"],
            baseline_plan_id=doc["baseline_plan_id"],
            analysis_plan_id=doc["analysis_plan_id"],
            configuration=doc["configuration"],
            checks=doc["checks"],
            target_platform=doc["platform"],
            source_mapping=doc["source_mapping"],
            build_commands=execution.reopen(workspace, doc["build_plan_id"])["plan"]["document"]["commands"],
            verification_commands=doc["commands"],
            environment=saved["verification"]["environment"],
            scope=saved["verification"]["scope"],
            sanitizers=saved["verification"]["sanitizers"],
        )
        if doc.get("cache_association_id"):
            from mission_control_next.storage.build_cache import association

            selected, _, _ = association(workspace, doc["cache_association_id"])
            metadata["cached_build"] = dict(
                association_id=selected["id"],
                cache_key=selected["document"]["cache_key"],
                fresh_build=False,
                origin_run_id=selected["document"]["origin_run_id"],
            )
        for name, raw in doc["generated_files"].items():
            members["execution-overlay/" + name] = raw.encode()
        members["evidence/verification.json"] = encoded(saved["verification"])
    members["mission-control/manifest.json"] = encoded(metadata)
    members["mission-control/README.txt"] = (
        "Original directory structure and exact saved source bytes are under source/.\n"
        "Generated consumers/bridges, when present, are separate under execution-overlay/.\n"
        "Inspect manifest.json for revision, reviewed execution configuration and coverage.\n"
        "No credentials, provider configuration, build binaries or PDF report are included.\n"
        "This archive is not proof of universal portability.\n"
    ).encode()
    if metadata["verified"]:
        members["mission-control/README.txt"] += (
            "The verified manifest maps original paths to the reviewed execution root.\n"
            "Commands are the actual reviewed GitHub paths, not instructions to execute source on the application host.\n"
            "Re-import source and review matching build/dependency/test configuration through the application.\n"
        ).encode()
    raw = pack(members, ["source/" + name for name in view["manifest"]["directories"]])
    # Validate the actual download bytes, not only the inputs used to construct it.
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        observed = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        if observed != members:
            raise project_store.IntegrityError("Source download differs from its revision/evidence package.")
    return metadata, raw


def prepare(workspace: Any, project: Any, *, revision: Any = None, verification_plan: Any = None) -> Any:
    """Record a downloadable source export tied to its approved project revision."""
    from mission_control_next.storage.workflow_scope import active

    scope = active()
    branch = {k: scope[k] for k in ("session_id", "provider", "conditions_sha256")} if scope else None
    metadata, raw = _package(workspace, project, revision, verification_plan, branch)
    document = dict(metadata=metadata, archive_sha256=sha256(raw), bytes=len(raw))
    record = store.append(
        workspace,
        metadata["revision_id"],
        "source-export",
        document,
        key="source-export:" + identity(document),
        blobs={sha256(raw): raw},
    )[0]
    return dict(export_id=record["id"], **document)


def read(workspace: Path, identifier: str) -> Any:
    """Read the exact archive bound to a saved source export."""
    record = store.get(workspace, identifier, "source-export")
    doc = record["document"]
    metadata = doc["metadata"]
    if metadata.get("artifact_kind") == "candidate":
        expected, raw = _candidate_package(workspace, metadata["request_id"], metadata.get("workflow_branch"))
    else:
        expected, raw = _package(
            workspace,
            metadata["project_id"],
            record["revision_id"],
            metadata.get("verification_plan_id"),
            metadata.get("workflow_branch"),
        )
    preserved = store.blob(workspace, doc["archive_sha256"])
    if expected != metadata or preserved != raw or len(raw) != doc["bytes"]:
        raise project_store.IntegrityError("Saved download differs from its exact source/verification association.")
    return raw


def _candidate_package(workspace: Path, identifier: Any, branch: Any = None) -> Any:
    from mission_control_next.workflow.repairs import repair

    saved = repair.reopen(workspace, identifier)
    proposal = saved.get("proposal")
    if not proposal or proposal["document"]["response"]["decision"] != "patch":
        raise ValueError("A source candidate download requires an actual validated patch proposal.")
    request = saved["request"]
    project = request["document"]["context"]["project_id"]
    view, files, _ = project_store._load(workspace, project, request["revision_id"])
    for edit in proposal["document"]["response"]["edits"]:
        files[edit["path"]] = edit["content"].encode()
    from mission_control_next.file_handling.validation import validate_upload

    candidate = validate_upload("candidate.zip", pack(files, view["manifest"]["directories"]))
    if candidate.tree_sha256 != proposal["document"]["candidate_tree_sha256"]:
        raise project_store.IntegrityError("Candidate bytes differ from the validated proposal.")
    metadata = dict(
        format="mission-control-candidate-export-v1",
        artifact_kind="candidate",
        project_id=project,
        revision_id=request["revision_id"],
        proposal_id=proposal["id"],
        request_id=request["id"],
        proposal_sha256=proposal["sha256"],
        source_tree_sha256=candidate.tree_sha256,
        verified=False,
        accepted_revision=False,
        status="Proposal snapshot only; this archive does not assert an accepted revision, build or verification",
    )
    if branch:
        metadata["workflow_branch"] = branch
    members = {"source/" + name: raw for name, raw in files.items()}
    members["mission-control/manifest.json"] = encoded(metadata)
    members["mission-control/README.txt"] = (
        b"Proposed source only. Downloading does not accept this patch, select a revision, authorize execution or establish behavior. Original source and proposal remain saved.\n"
    )
    return metadata, pack(members, ["source/" + n for n in view["manifest"]["directories"]])


def prepare_candidate(workspace: Any, identifier: Any) -> Any:
    """Record a downloadable archive of a candidate without changing the saved source."""
    from mission_control_next.storage.workflow_scope import active

    scope = active()
    branch = {k: scope[k] for k in ("session_id", "provider", "conditions_sha256")} if scope else None
    metadata, raw = _candidate_package(workspace, identifier, branch)
    document = dict(metadata=metadata, archive_sha256=sha256(raw), bytes=len(raw))
    record = store.append(
        workspace,
        metadata["revision_id"],
        "source-export",
        document,
        key="candidate-export:" + identity(document),
        blobs={sha256(raw): raw},
    )[0]
    return dict(export_id=record["id"], **document)
