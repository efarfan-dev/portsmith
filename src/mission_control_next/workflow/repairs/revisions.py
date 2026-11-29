"""Promote an explicitly accepted Codex candidate to a new immutable revision."""

from typing import Any
from pathlib import Path
from datetime import datetime, timezone
from mission_control_next.storage import workflow_scope
import sqlite3
from uuid import uuid4

import mission_control_next.workflow.records.journal as store
import mission_control_next.project_analysis.inspection as project_inspection
from mission_control_next.storage import project_store
import mission_control_next.workflow.repairs.repair as repair_service
from mission_control_next.storage.identities import encoded
from mission_control_next.storage.identities import identity
from mission_control_next.file_handling.archives import pack
from mission_control_next.storage.database import database_path, database_connection
from mission_control_next.file_handling.validation import validate_upload


# Portsmith used to offer translating a project's source before checking it. That made the check
# about a renamed copy instead of the person's own code, so it is no longer offered. Translations
# accepted in the past still open; English is now a reading view, and a download option at the end.
TRANSLATE_FIRST_RETIRED = (
    "Translating a project before its check is no longer offered. Read it in English from the Files tab, "
    "or choose the English copy when you download the finished project."
)


def promotion(workspace: Any, revision: Any) -> Any:
    """Find the proposal acceptance record that created a source revision."""
    values = [r for r in store.records(workspace, revision) if r["kind"] == "source-promotion"]
    if len(values) > 1:
        raise project_store.IntegrityError("Multiple source promotions identify this revision.")
    return values[0] if values else None


def promote(workspace: Any, identifier: Any, approved_hash: Any) -> Any:
    """Save an approved proposal as a new revision with its original evidence intact."""
    saved = repair_service.reopen(workspace, identifier)
    proposal, review = saved["proposal"], saved["review"]
    if (
        not proposal
        or approved_hash != proposal["document"]["review_sha256"]
        or not review
        or review["document"]["decision"] != "accept"
    ):
        raise ValueError("Record acceptance of this exact patch through review-repair before source promotion.")
    if proposal["document"]["response"]["comparison"]["state"] != "unchanged":
        raise ValueError(
            "This candidate requests a separate comparison-policy decision; automatic promotion is blocked."
        )
    context = saved["request"]["document"]["context"]
    project, base = context["project_id"], saved["request"]["revision_id"]
    view, files, _ = project_store._load(workspace, project, base)
    for edit in proposal["document"]["response"]["edits"]:
        files[edit["path"]] = edit["content"].encode()
    upload = validate_upload("accepted-source.zip", pack(files, view["manifest"]["directories"]))
    if upload.tree_sha256 != proposal["document"]["candidate_tree_sha256"]:
        raise project_store.IntegrityError("Candidate bytes differ from the accepted diff.")
    report = project_inspection.inspect_project(upload)
    key = (
        workflow_scope.record_key("source-promotion:" + proposal["id"])
        if workflow_scope.active()
        else "source-promotion:" + proposal["id"]
    )
    # Revision, current selection, files, inspection and provenance commit together.
    with database_connection(database_path(workspace)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("SELECT * FROM baseline_records WHERE unique_key=?", (key,)).fetchone()
            if old:
                record = store._record(old)
                if record["document"]["review_id"] != review["id"]:
                    raise project_store.IntegrityError("Promotion differs from the saved acceptance.")
                revision = record["revision_id"]
            else:
                if saved["request"]["kind"] == "translation-request":
                    raise ValueError(TRANSLATE_FIRST_RETIRED)
                actual_review = connection.execute(
                    "SELECT * FROM baseline_records WHERE id=?", (review["id"],)
                ).fetchone()
                if not actual_review or store._record(actual_review) != review:
                    raise project_store.IntegrityError("Patch acceptance changed before promotion.")
                current = connection.execute("SELECT current_revision FROM projects WHERE id=?", (project,)).fetchone()
                current_revision = (
                    workflow_scope.current_revision(connection, project)
                    if workflow_scope.active()
                    else current[0] if current else None
                )
                if current_revision != base:
                    raise ValueError(
                        "The project now selects another revision. Reopen the accepted base before deciding how to branch; no revision was overwritten."
                    )
                revision, created = uuid4().hex, datetime.now(timezone.utc).isoformat()
                connection.execute(
                    "INSERT INTO source_revisions VALUES (?,?,?,?,?,?)",
                    (revision, project, base, upload.tree_sha256, encoded(upload.tree).decode(), created),
                )
                for name, raw in files.items():
                    connection.execute(
                        "INSERT INTO revision_files VALUES (?,?,?)",
                        (revision, name, project_store._put_blob(connection, raw)),
                    )
                for name in upload.directories:
                    connection.execute("INSERT INTO revision_directories VALUES (?,?)", (revision, name))
                connection.execute(
                    "INSERT INTO uploads VALUES (?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        revision,
                        upload.filename,
                        upload.kind,
                        project_store._put_blob(connection, upload.original),
                        report["classification_policy"],
                    ),
                )
                connection.execute(
                    "INSERT INTO inspections VALUES (?,?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        revision,
                        report["version"],
                        report["classification_policy"],
                        identity(report),
                        encoded(report).decode(),
                        created,
                    ),
                )
                document = dict(
                    project_id=project,
                    base_revision=base,
                    revision_id=revision,
                    request_id=saved["request"]["id"],
                    proposal_id=proposal["id"],
                    proposal_sha256=proposal["sha256"],
                    review_id=review["id"],
                    review_sha256=approved_hash,
                    candidate_tree_sha256=upload.tree_sha256,
                    analysis_plan_id=context.get("target_analysis", {}).get("plan_id"),
                    baseline_plan_id=context.get("original_baseline", {}).get("plan_id"),
                    origin="Accepted application Codex proposal; original upload remains on parent revision",
                    compiled=False,
                    executed=False,
                    verified=False,
                )
                if workflow_scope.active():
                    document["origin"] = (
                        "Accepted "
                        + workflow_scope.active()["provider"]
                        + " comparison proposal; original upload remains on parent revision"
                    )
                if saved["request"]["kind"] == "translation-request":
                    document.update(
                        purpose="source_translation",
                        origin="Accepted language-agnostic source translation; original files retained; new build/test verification required",
                    )
                connection.execute(
                    "INSERT INTO baseline_records VALUES (?,?,?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        revision,
                        "source-promotion",
                        None,
                        key,
                        encoded(document).decode(),
                        identity(document),
                        created,
                    ),
                )
                if workflow_scope.active():
                    workflow_scope.advance(connection, project, base, revision)
                else:
                    connection.execute("UPDATE projects SET current_revision=? WHERE id=?", (revision, project))
    return reopen(workspace, project, revision)


def reopen(workspace: Any, project: str, revision: Any) -> Any:
    """Read a promoted source revision and verify its saved provenance."""
    view, files, _ = project_store._load(workspace, project, revision)
    record = promotion(workspace, revision)
    if not record:
        raise ValueError("This revision has no accepted repair promotion.")
    doc = record["document"]
    saved = repair_service.reopen(workspace, doc["request_id"])
    if (
        not saved["review"]
        or saved["review"]["document"]["decision"] != "accept"
        or saved["review"]["id"] != doc["review_id"]
        or saved["proposal"]["id"] != doc["proposal_id"]
        or saved["proposal"]["sha256"] != doc["proposal_sha256"]
        or saved["proposal"]["document"]["candidate_tree_sha256"] != view["revision"]["tree_sha256"]
        or view["revision"]["parent_id"] != doc["base_revision"]
        or doc["project_id"] != project
    ):
        raise project_store.IntegrityError("Accepted revision no longer matches its exact proposal/review/base.")
    _, expected, _ = project_store._load(workspace, project, view["revision"]["parent_id"])
    for edit in saved["proposal"]["document"]["response"]["edits"]:
        expected[edit["path"]] = edit["content"].encode()
    if files != expected:
        raise project_store.IntegrityError("Accepted revision bytes differ from the actual reviewed model response.")
    return {
        "project_id": project,
        "revision": view["revision"],
        "promotion": record,
        "state": "Accepted source revision; build and verification required",
        "verified": False,
    }


def journey_translation(workspace: Path, root: Any) -> Any:
    """Return the reviewed source diff and links for the bound English child."""
    doc = root["document"]
    if not doc.get("translation_review"):
        raise ValueError("This workbench has no accepted translation.")
    child = reopen(workspace, doc["project_id"], doc["initial_candidate"])
    promotion = child["promotion"]["document"]
    if promotion.get("purpose") != "source_translation" or promotion["review_id"] != doc["translation_review"]:
        raise project_store.IntegrityError("Translation review association changed.")
    proposal = repair_service.reopen(workspace, promotion["request_id"])["proposal"]["document"]
    result = {k: promotion[k] for k in ("base_revision", "revision_id", "request_id", "review_id", "proposal_id")}
    return dict(result, diff=proposal["diff"], paths=[edit["path"] for edit in proposal["response"]["edits"]])


def comparison_revision(workspace: Any, project: str, revision: Any) -> Any:
    """Original reference for a translation chain; never freeze translated output as an oracle."""
    for _ in range(16):
        view = project_store.open_project(workspace, project, revision)
        record = promotion(workspace, revision)
        if not record:
            return revision
        if record["document"].get("purpose") == "source_translation":
            revision = view["revision"]["parent_id"]
            continue
        baseline = record["document"].get("baseline_plan_id")
        return store.get(workspace, baseline)["revision_id"] if baseline else revision
    raise ValueError("Source translation ancestry exceeds 16 revisions; review the retained lineage explicitly.")


def accepted_ancestor(workspace: Path, project: str, revision: Any, ancestor: Any) -> Any:
    """Find the accepted source ancestor within the revision verification bound."""
    for _ in range(16):
        if revision == ancestor:
            return True
        saved = reopen(workspace, project, revision)
        revision = saved["revision"]["parent_id"]
        if not revision:
            return False
    raise ValueError("Accepted source ancestry exceeds its verification bound.")


def save_candidate(workspace: Path, root: dict, proposal: dict, decision: dict) -> dict:
    """Atomic exact accepted child for the optional-testing controller.

    Runtime evidence is deliberately absent. Provider branches retain their own
    child identity; creating this child cannot grant another branch approval.
    """
    request = store.get(workspace, proposal["request_id"], "repair-request")
    response = store.child(workspace, request, "repair-response")
    if (
        request["document"].get("journey_id") != root["id"]
        or not response
        or decision.get("proposal_sha256") != proposal["review_sha256"]
        or decision.get("decision") != "apply"
    ):
        raise ValueError("The accepted proposal must belong to this exact journey/source.")
    expected = repair_service._proposal(request["document"]["context"], response["document"]["reply"])
    for key, value in expected.items():
        if proposal.get(key) != value:
            raise project_store.IntegrityError("Accepted source differs from its actual provider response.")
    project, base = root["document"]["project_id"], request["revision_id"]
    view, files, _ = project_store._load(workspace, project, base)
    for edit in expected["response"]["edits"]:
        files[edit["path"]] = edit["content"].encode()
    upload = validate_upload("accepted-source.zip", pack(files, view["manifest"]["directories"]))
    if upload.tree_sha256 != expected["candidate_tree_sha256"]:
        raise project_store.IntegrityError("Candidate tree differs from the accepted proposal.")
    report = project_inspection.inspect_project(upload)
    key = "journey-promotion:" + proposal["record_id"]
    with database_connection(database_path(workspace)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("SELECT * FROM baseline_records WHERE unique_key=?", (key,)).fetchone()
            if old:
                revision = store._record(old)["document"]["revision_id"]
            else:
                revision, created = uuid4().hex, datetime.now(timezone.utc).isoformat()
                connection.execute(
                    "INSERT INTO source_revisions VALUES (?,?,?,?,?,?)",
                    (revision, project, base, upload.tree_sha256, encoded(upload.tree).decode(), created),
                )
                for name, raw in files.items():
                    connection.execute(
                        "INSERT INTO revision_files VALUES (?,?,?)",
                        (revision, name, project_store._put_blob(connection, raw)),
                    )
                for name in upload.directories:
                    connection.execute("INSERT INTO revision_directories VALUES (?,?)", (revision, name))
                connection.execute(
                    "INSERT INTO uploads VALUES (?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        revision,
                        upload.filename,
                        upload.kind,
                        project_store._put_blob(connection, upload.original),
                        report["classification_policy"],
                    ),
                )
                connection.execute(
                    "INSERT INTO inspections VALUES (?,?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        revision,
                        report["version"],
                        report["classification_policy"],
                        identity(report),
                        encoded(report).decode(),
                        created,
                    ),
                )
                document = dict(
                    journey_id=root["id"],
                    project_id=project,
                    base_revision=base,
                    revision_id=revision,
                    proposal_id=proposal["record_id"],
                    proposal_sha256=proposal["review_sha256"],
                    decision=decision,
                    source_tree_sha256=upload.tree_sha256,
                    compiled=False,
                    executed=False,
                    verified=False,
                )
                connection.execute(
                    "INSERT INTO baseline_records VALUES (?,?,?,?,?,?,?,?)",
                    (
                        uuid4().hex,
                        root["revision_id"],
                        "journey-promotion",
                        root["id"],
                        key,
                        encoded(document).decode(),
                        identity(document),
                        created,
                    ),
                )
                # Branch selection lives in the journey. The project pointer stays
                # on its original source so parallel providers cannot overwrite it.
    return project_store.open_project(workspace, project, revision)
