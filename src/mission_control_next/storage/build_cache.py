"""Validated successful build artifact cache, distinct from execution history.

Cache payloads have their own manifests/digests and complete recorded-input
keys. A hit materializes actual retained bytes; it never creates a build receipt
or a fresh behavior result. Current verification still requires a real target-
build receipt from the checked worker and same project/revision association.
"""

from typing import Any
from pathlib import Path
import re

import mission_control_next.workflow.runs.execution as execution
import mission_control_next.workflow.records.journal as store
import mission_control_next.github.wire as wire
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.file_handling.archives import pack

VERSION = "successful-build-cache-v2"


def _inputs(workspace: Path, saved: Any, version: Any = VERSION) -> Any:
    plan = saved["plan"]
    doc = plan["document"]
    result = saved["result"]
    if plan["kind"] not in ("plan", "build-plan") or not result or not saved.get("evidence_verified"):
        raise ValueError(
            "Cache admission requires an authenticated original/target-build receipt, not analysis, a pending job or a partial result."
        )
    if (
        not (result["document"].get("frozen") or saved.get("build", {}).get("succeeded"))
        or result["document"]["run"]["conclusion"] != "success"
    ):
        raise ValueError(
            "Failed or partial builds are never reusable cache successes; their diagnostics remain in history."
        )
    files = execution.evidence_files(workspace, plan["id"])
    report = wire.decode(files["comparison.json"])
    source = wire.validate(doc["request"])
    for name, raw in source.items():
        text = raw.decode()
        if (
            re.search(r"\b__(?:DATE|TIME|TIMESTAMP)__\b", text)
            or (name.endswith(".cmake") or name.endswith("CMakeLists.txt"))
            and re.search(
                r"\b(?:execute_process|add_custom_command|add_custom_target|FetchContent|ExternalProject)\b|file\s*\(\s*(?:DOWNLOAD|GLOB)",
                text,
                re.I,
            )
        ):
            raise ValueError(
                "This build has time-dependent or untracked generated/external build inputs. Cache reuse is disabled; preserve the actual build and diagnostics."
            )
    executable = "retained/build/" + wire.executable_name(doc["configuration"]["build"]["executable"], doc["platform"])
    if not files.get(executable):
        raise ValueError("No retained executable exists for this successful build; no cache entry was created.")
    binding = doc.get("connection")
    if not binding:
        raise ValueError("Historical unbound receipts remain readable, but are not assigned an inferred cache owner.")
    context = files.get("retained/build/compile_commands.json")
    environment = (
        report["environment"]
        if version == "successful-build-cache-v1"
        else {k: v for k, v in report["environment"].items() if k != "runner"}
    )
    inputs = dict(
        format=version,
        source_manifest=wire.manifest(source),
        configuration=doc["configuration"],
        checks=doc["checks"],
        build_commands=[s for s in doc["commands"] if s["phase"] in ("build", "dependency")],
        platform=doc["platform"],
        environment=environment,
        dependencies=report["dependencies"],
        dependency_lock_sha256=sha256(files["retained/resolved.lock"]) if "retained/resolved.lock" in files else None,
        dependency_profile_sha256=(
            sha256(files["retained/conan-profile"]) if "retained/conan-profile" in files else None
        ),
        compile_context_sha256=sha256(context) if context else None,
        producer=dict(commit=doc["request"]["source_revision"], files=binding["worker"]["files"]),
        owner=dict(
            connection_id=binding["id"],
            account_id=binding["account"]["id"],
            repository_id=binding["repository"]["id"],
            repository=doc["request"]["repository"],
        ),
    )
    return inputs, {n: raw for n, raw in files.items() if n.startswith("retained/")}


def store_build(workspace: Path, plan_id: Any) -> Any:
    """Save verified build artifacts and the inputs required to establish their provenance."""
    saved = execution.reopen(workspace, plan_id)
    inputs, payload = _inputs(workspace, saved)
    key = identity(inputs)
    for old in store.records(workspace, saved["plan"]["revision_id"]):
        if old["kind"] == "build-cache-entry" and old["document"]["cache_key"] == key:
            read(workspace, old["id"])
            return old
    provenance = dict(
        cache_key=key,
        inputs=inputs,
        origin_plan_id=plan_id,
        origin_result_id=saved["result"]["id"],
        origin_result_sha256=saved["result"]["sha256"],
        run_id=saved["result"]["document"]["run"]["id"],
        source_revision=saved["plan"]["revision_id"],
        phase=saved["plan"]["document"]["request"]["phase"],
        notice="Validated retained build artifact; not a fresh build/test and not a substitute for a required target-build receipt",
    )
    payload["cache/provenance.json"] = wire.encode(provenance)
    archive = pack(payload)
    if len(archive) > wire.LIMITS["artifact_bytes"]:
        raise ValueError("Cache artifact exceeds the 32 MiB limit; no partial entry was saved.")
    if read_archive(archive) != payload:
        raise IntegrityError("Cached artifact failed bounded archive validation before admission.")
    document = dict(
        format=VERSION,
        cache_key=key,
        inputs=inputs,
        provenance=provenance,
        manifest=wire.manifest(payload),
        archive_sha256=sha256(archive),
        bytes=len(archive),
    )
    return store.append(
        workspace,
        saved["plan"]["revision_id"],
        "build-cache-entry",
        document,
        parent=plan_id,
        key="build-cache-entry:" + saved["plan"]["revision_id"] + ":" + key,
        blobs={sha256(archive): archive},
    )[0]


def read(workspace: Path, identifier: str) -> Any:
    """Recover the archive bytes and verify them against the saved cache inventory."""
    record = store.get(workspace, identifier, "build-cache-entry")
    doc = record["document"]
    saved = execution.reopen(workspace, doc["provenance"]["origin_plan_id"])
    inputs, payload = _inputs(workspace, saved, doc["format"])
    if (
        inputs != doc["inputs"]
        or identity(inputs) != doc["cache_key"]
        or saved["result"]["sha256"] != doc["provenance"]["origin_result_sha256"]
    ):
        raise IntegrityError(
            "Cache key/source/dependency/toolchain/flags/platform or authenticated build identity changed."
        )
    raw = store.blob(workspace, doc["archive_sha256"])
    if sha256(raw) != doc["archive_sha256"]:
        raise IntegrityError("Cached artifact digest changed.")
    files = read_archive(raw)
    if (
        len(raw) != doc["bytes"]
        or wire.manifest(files) != doc["manifest"]
        or wire.decode(files["cache/provenance.json"]) != doc["provenance"]
    ):
        raise IntegrityError("Cached artifact manifest/digest/provenance changed.")
    if any(files.get(n) != data for n, data in payload.items()):
        raise IntegrityError("Cached executable or retained build member differs from its real successful build.")
    return raw


def lookup(workspace: Path, identifier: str, *, expected_key: str) -> Any:
    """Check that a selected artifact matches the requested build identity."""
    entry = store.get(workspace, identifier, "build-cache-entry")
    if expected_key != entry["document"]["cache_key"]:
        return dict(
            hit=False,
            reason="Cache key mismatch; no source/header/dependency/toolchain/flags/platform substitution",
            fresh_build=False,
            fresh_behavior_check=False,
        )
    raw = read(workspace, identifier)
    return dict(
        hit=True,
        cache_id=identifier,
        cache_key=expected_key,
        bytes=len(raw),
        archive_sha256=sha256(raw),
        origin=entry["document"]["provenance"],
        fresh_build=False,
        fresh_behavior_check=False,
        required_target_receipt_preserved=entry["document"]["provenance"]["phase"] == "target-build",
        label="Validated successful-build artifact reuse; no fresh execution",
    )


def check(workspace: Path, model: dict, scope: str = "target") -> Any:
    """Check a selected cache entry against the original or target build in a guided check."""
    if scope not in ("original", "target"):
        raise ValueError("Select original or target build cache explicitly.")
    saved = model["baseline"] if scope == "original" else model["build"]
    if not saved or not saved["result"]:
        if saved and scope == "target":
            return dict(find(workspace, saved["plan"]["id"]), scope=scope)
        return dict(
            hit=False,
            scope=scope,
            reason="No eligible completed "
            + scope
            + " build receipt exists. Analysis/IR does not establish target cache eligibility.",
            fresh_build=False,
            fresh_behavior_check=False,
        )
    entry = store_build(workspace, saved["plan"]["id"])
    value = lookup(workspace, entry["id"], expected_key=entry["document"]["cache_key"])
    store.append(
        workspace,
        model["project"]["revision"]["id"],
        "build-cache-hit",
        dict(
            cache_id=entry["id"],
            cache_key=value["cache_key"],
            origin_plan=saved["plan"]["id"],
            scope=scope,
            fresh_build=False,
            fresh_behavior_check=False,
        ),
        key="build-cache-hit:" + model["project"]["revision"]["id"] + ":" + entry["id"],
    )
    return dict(value, scope=scope)


def expected_inputs(workspace: Path, plan: Any) -> Any:
    """Use actual completed analysis tool/dependency/context evidence, not major-only guesses."""
    doc = plan["document"]
    analysis = execution.reopen(workspace, doc["analysis_plan_id"])
    files = execution.evidence_files(workspace, analysis["plan"]["id"])
    report = wire.decode(files["comparison.json"])
    binding = doc["connection"]
    if analysis["plan"]["document"]["configuration"] != doc["configuration"]:
        raise ValueError(
            "Cache lookup requires matching actual analyzed configuration; no toolchain/configuration assumption is substituted."
        )
    context = files.get("retained/build/compile_commands.json")
    return dict(
        format=VERSION,
        source_manifest=wire.manifest(wire.validate(doc["request"])),
        configuration=doc["configuration"],
        checks=doc["checks"],
        build_commands=[s for s in doc["commands"] if s["phase"] in ("build", "dependency")],
        platform=doc["platform"],
        environment={k: v for k, v in report["environment"].items() if k != "runner"},
        dependencies=report["dependencies"],
        dependency_lock_sha256=sha256(files["retained/resolved.lock"]) if "retained/resolved.lock" in files else None,
        dependency_profile_sha256=(
            sha256(files["retained/conan-profile"]) if "retained/conan-profile" in files else None
        ),
        compile_context_sha256=sha256(context) if context else None,
        producer=dict(commit=doc["request"]["source_revision"], files=binding["worker"]["files"]),
        owner=dict(
            connection_id=binding["id"],
            account_id=binding["account"]["id"],
            repository_id=binding["repository"]["id"],
            repository=doc["request"]["repository"],
        ),
    )


def find(workspace: Path, plan_id: str) -> Any:
    """List compatible build artifacts for the owner to choose explicitly."""
    plan = execution._plan(workspace, plan_id)
    if plan["kind"] != "build-plan":
        raise ValueError("Choose a prepared target-build plan for cache lookup.")
    key = identity(expected_inputs(workspace, plan))
    candidates = []
    from mission_control_next.storage.project_store import _read_connection

    with _read_connection(workspace) as c:
        rows = c.execute(
            "SELECT * FROM baseline_records WHERE kind='build-cache-entry' ORDER BY rowid DESC LIMIT 101"
        ).fetchall()
        if len(rows) > 100:
            raise ValueError("Cache candidate inventory exceeds 100 entries; no subset was reported complete.")
        for row in rows:
            record = store._record(row)
            if record["document"]["cache_key"] == key and record["document"]["provenance"]["phase"] == "target-build":
                read(workspace, record["id"])
                candidates.append(dict(cache_id=record["id"], cache_key=key, origin=record["document"]["provenance"]))
    return dict(
        hit=False,
        candidates=candidates,
        expected_key=key,
        reason=(
            "Explicit artifact selection is required; no build was dispatched or relabeled"
            if candidates
            else "No complete source/dependency/compiler/flags/platform/owner key matched a real target-build artifact"
        ),
        fresh_build=False,
        fresh_behavior_check=False,
    )


def adopt(workspace: Path, plan_id: Any, identifier: Any, *, actor: Any) -> Any:
    """Associate an explicitly selected and verified cached artifact with a build plan."""
    plan = execution._plan(workspace, plan_id)
    saved = execution.reopen(workspace, plan_id)
    if plan["kind"] != "build-plan" or saved["claim"]:
        raise ValueError(
            "Only an unsubmitted target-build scope can select cache reuse; existing dispatches must resume."
        )
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify the user selecting this exact cached artifact.")
    entry = store.get(workspace, identifier, "build-cache-entry")
    doc = entry["document"]
    if doc["provenance"]["phase"] != "target-build" or identity(expected_inputs(workspace, plan)) != doc["cache_key"]:
        raise ValueError(
            "Cached artifact is not the exact current source/dependency/toolchain/flags/platform/owner target-build scope."
        )
    read(workspace, identifier)
    old = next(
        (
            r
            for r in store.records(workspace, plan["revision_id"])
            if r["kind"] == "cached-build-association" and r["parent_id"] == plan_id
        ),
        None,
    )
    if old:
        if old["document"]["cache_id"] != identifier:
            raise ValueError("A different artifact was already selected for this scope; preserve its association.")
        return old
    value = dict(
        project_id=plan["document"]["project_id"],
        revision_id=plan["revision_id"],
        prepared_plan_id=plan_id,
        prepared_plan_sha256=plan["sha256"],
        cache_id=identifier,
        cache_key=doc["cache_key"],
        cache_record_sha256=entry["sha256"],
        origin_build_plan=doc["provenance"]["origin_plan_id"],
        origin_run_id=doc["provenance"]["run_id"],
        actor=actor,
        fresh_build=False,
        fresh_behavior_check=False,
        state="Validated cached target-build artifact selected; behavior unverified; original target-build receipt retained",
    )
    return store.append(
        workspace,
        plan["revision_id"],
        "cached-build-association",
        value,
        parent=plan_id,
        key="cached-build-association:" + plan_id,
    )[0]


def association(workspace: Path, identifier: Any) -> Any:
    """Resolve a saved plan and its verified cached build association."""
    record = store.get(workspace, identifier, "cached-build-association")
    doc = record["document"]
    plan = execution._plan(workspace, doc["prepared_plan_id"])
    entry = store.get(workspace, doc["cache_id"], "build-cache-entry")
    if (
        plan["sha256"] != doc["prepared_plan_sha256"]
        or entry["sha256"] != doc["cache_record_sha256"]
        or identity(expected_inputs(workspace, plan)) != doc["cache_key"]
        or entry["document"]["provenance"]["origin_plan_id"] != doc["origin_build_plan"]
    ):
        raise IntegrityError("Cached target association changed its exact source/configuration/build receipt.")
    read(workspace, entry["id"])
    build = execution.reopen(workspace, doc["origin_build_plan"])
    if build["plan"]["kind"] != "build-plan" or not build.get("build", {}).get("succeeded"):
        raise IntegrityError("Cached association lost its required real successful target-build receipt.")
    return record, plan, build
