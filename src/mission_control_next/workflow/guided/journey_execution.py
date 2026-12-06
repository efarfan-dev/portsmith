"""One bounded original capture or combined target build/test/collection scope."""

from typing import Any
from pathlib import Path
from copy import deepcopy
import time
from uuid import uuid4

from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.workflow.records import journal
from mission_control_next.baseline_creation import guided_checks
from mission_control_next.baseline_creation.observations import summarize


def prepare(workspace: Path, root: dict, value: dict) -> Any:

    baseline = value["state"]["stage"] == "baseline_running"
    label = "Original baseline" if baseline else "Target tests"
    choices = [
        r
        for r in journal.records(workspace, root["revision_id"])
        if r["kind"] == "journey-decision"
        and r["document"].get("journey_id") == root["id"]
        and r["document"]["decision"] == ("baseline_capture" if baseline else "test")
    ]
    if not choices or not choices[-1]["document"].get("execution_binding"):
        raise ValueError("No exact selected-repository execution decision exists.")
    binding = choices[-1]["document"]["execution_binding"]
    revision = root["revision_id"] if baseline else value["candidate_revision"]
    platform = wire.PLATFORMS[value["plan"]["original"] if baseline else root["document"]["target"]]

    def scope(b: dict, revision: str, config: dict, checks: list, platform: dict) -> str:
        return identity(
            dict(
                connection_id=b["id"],
                account=b["account"]["id"],
                repository=b["repository"],
                worker=b["worker"],
                revision=revision,
                configuration=config,
                checks=checks,
                platform=platform,
            )
        )

    execution_scope = scope(binding, revision, value["plan"]["configuration"], value["plan"]["checks"], platform)
    scope_key = execution_scope
    imported = None if baseline else value.get("imported_baseline")
    if imported:
        scope_key = identity(dict(execution=scope_key, baseline=imported["sha256"]))

    def matches(record: dict) -> bool:
        if record["kind"] != "journey-execution-plan":
            return False
        saved = record["document"]
        if (
            saved.get("journey_id") != root["id"]
            or saved["label"] != label
            or saved.get("imported_baseline") != imported
        ):
            return False
        frozen = saved["request"]["capture_plan"]
        return (
            scope(
                saved["binding"], saved["revision_id"], frozen["runner"]["config"], frozen["checks"], frozen["platform"]
            )
            == execution_scope
        )

    old = next((r for r in reversed(journal.records(workspace, root["revision_id"])) if matches(r)), None)
    if old:
        return old
    protocol = worker.protocol(binding)
    if (
        protocol.WORKER_RELEASE
        not in (
            wire.WORKER_RELEASE,
            "native-linux-tools-v30",
            "native-mac-folder-one-place-v29",
            "native-cmake-one-place-v28",
            "native-results-as-written-v27",
            "native-windows-library-path-v26",
            "native-microsoft-compiler-v25",
            "native-tests-run-twice-v24",
            "native-whole-test-output-v23",
            "native-results-that-fit-v22",
            "native-more-projects-v21",
            "native-larger-projects-v19",
            "native-runtime-evidence-v18b",
            "native-optional-packages-v18",
            "native-compiler-short-names-v17",
            "native-windows-msvc-mode-v16",
            "native-build-links-v15",
            "native-longer-logs-v14",
            "native-library-tests-v13",
            "native-large-source-v12",
            "native-longer-limits-v11",
            "native-selected-checks-v10",
            "native-platforms-v9",
            "native-conan-sdk-v8",
        )
        or platform not in protocol.PLATFORMS.values()
    ):
        raise ValueError("Review the platform worker update in Connections before using this target.")
    if protocol.platform_id(platform) not in protocol.RUNNERS:
        raise ValueError(
            "A native runner for this platform is unavailable. Source analysis and an untested download remain available."
        )
    plan = value["plan"]
    if plan["missing_configuration"]:
        raise ValueError("Execution configuration needs attention: " + "; ".join(plan["missing_configuration"]))
    revision = root["revision_id"] if baseline else value["candidate_revision"]
    view, originals, _ = project_store._load(workspace, root["document"]["project_id"], revision)
    mapping = plan["source_mapping"]
    files = {name: originals[original] for name, original in mapping.items()}
    for name, content in plan.get("generated_files", {}).items():
        if name in files:
            raise ValueError("Generated execution files conflict with retained source.")
        files[name] = content.encode()
    _, base_files, _ = project_store._load(workspace, root["document"]["project_id"], root["revision_id"])
    original_files = {name: base_files[original] for name, original in mapping.items()}
    original_files.update({n: v.encode() for n, v in plan.get("generated_files", {}).items()})
    config = deepcopy(plan["configuration"])
    platform = wire.PLATFORMS[plan["original"] if baseline else root["document"]["target"]]
    now = int(time.time())
    capture = dict(
        id=uuid4().hex,
        revision=revision,
        execution_source_revision=revision,
        original_revision=root["revision_id"],
        source_sha256=wire.identity(wire.manifest(files)),
        current_source_sha256=wire.identity(wire.manifest(files)),
        original_source_sha256=wire.identity(wire.manifest(original_files)),
        manifest=wire.manifest(files),
        checks=plan["checks"],
        platform=platform,
        nonce=uuid4().hex,
        mode="original" if baseline else "repaired",
        created_at=now,
        expires_at=now + 900,
        existing_test_sources=plan.get("existing_test_files", []),
    )
    capture["runner"] = protocol.describe(files, plan["checks"], platform, capture["nonce"], config)
    if not baseline:
        # The latest original run that passed. There is more than one when a person went on without a test
        # the target lacks: the original was then tested again without it, and that run is the one to compare.
        previous = next(
            (
                r
                for r in reversed(value["executions"])
                if r["document"]["label"] == "Original baseline" and r["document"]["passed"]
            ),
            None,
        )
        if previous:
            doc = previous["document"]
            capture["baseline"] = previous["id"]
            capture["baseline_reference"] = dict(
                record=previous["id"],
                run_id=str(doc["run"]["id"]),
                artifact=doc["artifact"]["name"],
                artifact_sha256=doc["artifact_manifest_sha256"],
                report_sha256=doc["report_sha256"],
                source_sha256=capture["original_source_sha256"],
                profile=wire.PROFILE,
            )
    request = protocol.request(
        capture,
        binding["worker"]["commit"],
        "original" if baseline else "target-check",
        repository=binding["repository"]["full_name"],
    )
    doc = dict(
        journey_id=root["id"],
        label=label,
        revision_id=revision,
        scope_sha256=scope_key,
        source_tree_sha256=view["revision"]["tree_sha256"],
        binding=binding,
        request=request,
        commands=protocol.approved_steps(request),
        limits=protocol.LIMITS,
        comparison=(
            "Record and compare original baseline"
            if capture.get("baseline_reference")
            else "No original comparison; original execution is not added implicitly"
        ),
    )
    if imported:
        doc.update(
            imported_baseline=imported,
            comparison="Compare the authenticated target with the imported baseline locally.",
        )
    return journal.append(
        workspace,
        root["revision_id"],
        "journey-execution-plan",
        doc,
        parent=root["id"],
        key="journey-execution-plan:" + root["id"] + ":" + label + ":" + revision + ":" + scope_key,
    )[0]


def run(workspace: Any, root: Any, value: Any, *, token: Any, github: Any = None) -> Any:
    from mission_control_next.github.jobs import GitHub
    from mission_control_next.workflow.guided.journey import _event, status
    from mission_control_next.workflow.runs.run_progress import published_run

    if value["state"]["stage"] == "baseline_running" and root["document"].get("comparison_parent"):
        from mission_control_next.workflow.guided import journey

        parent = journal.get(workspace, root["document"]["comparison_parent"], "journey")
        shared = journey.status(workspace, parent["id"])
        if identity(shared["plan"]) != identity(value["plan"]):
            raise ValueError("The comparison baseline plans differ; no shared execution was inferred.")
        original = next((r for r in shared["executions"] if r["document"]["label"] == "Original baseline"), None)
        if not original and journey.baseline_choice(workspace, parent) == "baseline_capture":
            # The parent owns its dispatch claim. A sibling only observes the receipt.
            journey.schedule(workspace, parent["id"])
            while not token.is_set():
                shared = journey.status(workspace, parent["id"])
                original = next(
                    (r for r in shared["executions"] if r["document"]["label"] == "Original baseline"), None
                )
                if original:
                    break
                if shared["state"]["stage"] != "baseline_running":
                    raise ValueError("The shared original capture needs attention in the Codex branch.")
                token.wait(2)
            if token.is_set():
                return None
        if original:
            if not original["document"]["passed"]:
                raise ValueError("The common original baseline failed; no second original job was dispatched.")
            journal.append(
                workspace,
                root["revision_id"],
                "journey-shared-baseline",
                dict(
                    journey_id=root["id"],
                    record=original["id"],
                    sha256=original["sha256"],
                    notice="Same source, plan and authenticated original receipt; no repeated job.",
                ),
                parent=root["id"],
                key="journey-shared-baseline:" + root["id"],
            )
            return original["document"]
    plan = prepare(workspace, root, value)
    old = journal.child(workspace, plan, "journey-execution-result")
    if old:
        return old["document"]
    doc = plan["document"]
    request = doc["request"]
    protocol = worker.protocol(doc["binding"])
    client = github or GitHub(workspace, doc["binding"])
    claim = journal.child(workspace, plan, "journey-execution-claim")
    if not claim:
        # Verify exact current producer, then reserve before the only dispatch.
        claim = _claim_and_send(client, protocol, request, workspace, root, plan, value)
    started = time.monotonic()
    while not token.is_set() and time.monotonic() - started < 1500:
        observed = [
            r
            for r in journal.records(workspace, root["revision_id"])
            if r["kind"] == "journey-remote-run" and r["parent_id"] == claim["id"]
        ]
        remote = client.observe(request, observed[-1]["document"]["run"]["id"] if observed else None)
        if remote is None:
            _event(
                workspace,
                root,
                value["state"]["stage"],
                "GitHub dispatch confirmation pending; it will not be sent again.",
                candidate_revision=value["candidate_revision"],
                changed=value["state"].get("changed", False),
                collection_only=value["state"].get("collection_only", False),
            )
            token.wait(6)
            continue
        journal.append(
            workspace,
            root["revision_id"],
            "journey-remote-run",
            dict(journey_id=root["id"], run=remote),
            parent=claim["id"],
            key="journey-run:" + claim["id"] + ":" + identity(remote),
        )
        current = status(workspace, root["id"])["state"]
        if current["stage"] not in ("paused", "canceled"):
            previous = current.get("run") or {}
            message = {
                "queued": "Waiting for the selected runner",
                "in_progress": "GitHub is running the selected commands; execution logs are pending.",
                "completed": "Collecting completed-run evidence",
            }.get(remote["status"], "GitHub reports run status " + str(remote["status"]) + ".")
            context = dict(
                candidate_revision=value["candidate_revision"],
                changed=value["state"].get("changed", False),
                collection_only=value["state"].get("collection_only", False),
            )
            # Publish the acknowledged ID and lifecycle before the optional job-steps read.
            # An unavailable jobs endpoint must never hold up this observation.
            visible = previous
            if (previous.get("id"), previous.get("status")) != (remote["id"], remote["status"]):
                _event(workspace, root, value["state"]["stage"], message, run=remote, **context)
                visible = remote
            progress = published_run(client, remote, previous)
            if progress != visible:
                _event(workspace, root, value["state"]["stage"], message, run=progress, **context)
        if remote["status"] != "completed":
            token.wait(6)
            continue
        evidence = client.collect(request, remote)
        client.release(request)  # an uploaded request is no longer needed once its run is collected
        if evidence is None:
            return _record_missing_results(client, remote, root, workspace, plan, value)
        return _verify_and_record(evidence, protocol, request, value, workspace, doc, root, remote, plan)
    if token.is_set():
        return None
    raise ValueError(
        "Bounded monitoring ended. The saved GitHub claim/run is retained; resume evidence collection without redispatching."
    )


def _record_missing_results(client: Any, remote: dict, root: dict, workspace: Path, plan: dict, value: dict) -> Any:
    """A finished run that left no results package: keep its logs as evidence and stop. It never counts as a result."""
    from mission_control_next.workflow.guided.journey import _event

    reason = client.not_started(remote)
    if reason:
        raise ValueError(
            f"GitHub did not start this build, so nothing was built or tested. {reason} "
            "Checking this run again will not start it. Once that is fixed, start a new check."
        )
    raw = client.logs(remote["id"])
    detail = dict(
        journey_id=root["id"],
        run=remote,
        logs_sha256=sha256(raw),
        message="The completed run has no final worker receipt. Inspect the retained GitHub logs.",
    )
    blobs = {sha256(raw): raw}
    partial = getattr(client, "partial_evidence", None)
    if isinstance(partial, dict):
        archive = partial["archive"]
        detail.update(partial_archive_sha256=sha256(archive), artifact=partial["artifact"])
        blobs[sha256(archive)] = archive
    if not journal.child(workspace, plan, "journey-infrastructure-failure"):
        journal.append(
            workspace,
            root["revision_id"],
            "journey-infrastructure-failure",
            detail,
            parent=plan["id"],
            key="journey-infrastructure-failure:" + plan["id"],
            blobs=blobs,
        )
    if remote.get("conclusion") == "cancelled":
        _event(
            workspace,
            root,
            "canceled",
            "GitHub confirmed cancellation. The run log is retained.",
            candidate_revision=value["candidate_revision"],
            changed=value["state"].get("changed", False),
            run=remote,
            collection_finished=True,
        )
        return None
    from mission_control_next.workflow.guided import why_stopped

    raise ValueError(
        "GitHub finished without a final worker receipt."
        + why_stopped.helper_error(raw)
        + " Inspect the retained run logs or review an updated worker."
    )


def _helper_folder(report: Any) -> Any:
    """The folder the build helper worked in for a run, as that run's request names it (None when a request
    made for one of the first helpers does not say)."""
    plan = (report.get("request") or {}).get("capture_plan") if isinstance(report, dict) else None
    folder = ((plan or {}).get("runner") or {}).get("workspace")
    return folder if isinstance(folder, str) else None


def _helper_folders(doc: dict, original_report: Any, report: Any) -> Any:
    """The folder the build helper worked in for the original and for the target of this run.

    None for an original that came from a capture kit: it ran in a folder of its owner's that we do not
    know, so what it printed is compared as it is.
    """
    if doc.get("imported_baseline"):
        return None
    return (_helper_folder(original_report), _helper_folder(report))


def _verify_and_record(
    evidence: dict,
    protocol: Any,
    request: dict,
    value: dict,
    workspace: Path,
    doc: dict,
    root: dict,
    remote: dict,
    plan: dict,
) -> Any:
    """Verify a finished run's results package, compare it with the baseline, and save the result. Nothing is saved unless every check on the package holds."""
    files = read_archive(evidence["archive"])
    report = evidence["report"]
    protocol.verify_response(request, report, files)
    summary = summarize(request, report, protocol=protocol)
    membership_error = None
    if summary["frozen"] and value["plan"].get("check_policy"):
        from mission_control_next.baseline_creation.portable_format import validate_case_names

        names = [
            name
            for row in summary["observations"]
            for name in summary["suites"].get(row["name"], {}).get("names", [row["name"]])
        ]
        try:
            if value["plan"].get("own_tests_only"):
                # A library's checks are its own tests, up to its plan's limit, and nothing else ran.
                reviewed = sorted(case["name"] for case in value["plan"]["baseline_cases"])
                if not 1 <= len(names) <= guided_checks.most(value["plan"]) or sorted(names) != reviewed:
                    raise ValueError("The project's tests that ran differ from the reviewed checks.")
            else:
                validate_case_names(value["plan"]["baseline_cases"], names)
        except ValueError as error:
            membership_error = str(error)
            summary["frozen"] = False
    if summary["frozen"]:
        executable = "retained/build/" + wire.executable_name(
            request["capture_plan"]["runner"]["config"]["build"]["executable"], request["capture_plan"]["platform"]
        )
        if not files.get(executable):
            raise ValueError("Successful execution lacks its retained native executable; no pass was recorded.")
    executable_sha256 = sha256(files[executable]) if summary["frozen"] else None
    comparison = None
    original_report = None
    if request["capture_plan"].get("baseline_reference"):
        reference = request["capture_plan"]["baseline_reference"]
        original = journal.get(workspace, reference["record"], "journey-execution-result")
        original_files = read_archive(journal.blob(workspace, original["document"]["archive_sha256"]))
        if wire.identity(wire.manifest(original_files)) != reference["artifact_sha256"]:
            raise ValueError("Original artifact identity changed; no comparison was accepted.")
        original_report = wire.decode(original_files["comparison.json"])
        from mission_control_next.workflow.runs.verification import compare

        comparison = compare(request, report, original_report)
        if comparison != report.get("comparison"):
            raise ValueError("Worker comparison differs from recomputed original observations.")
    if doc.get("imported_baseline"):
        from mission_control_next.workflow.guided import portable_baseline as portable

        ref, imported = portable.selected(workspace, value, doc["imported_baseline"]["record"])
        comparison = dict(
            portable.compare_target(imported["observations"], report, summary),
            baseline=dict(record=ref["record"], sha256=ref["sha256"], kind="imported"),
            policy="User-supplied original observations compared with the authenticated target receipt.",
        )
    output_proof = None
    if comparison:
        from mission_control_next.reports.outcomes import (
            OUTPUT_RULES,
            case_outputs,
            compare_outputs,
            second_outputs,
        )

        partly: set = set()
        by_ctest: set = set()

        if doc.get("imported_baseline"):
            left = {
                c["name"]: (c["stdout"], c.get("stderr", ""), c.get("exit_code", 0))
                for c in ref["cases"]
                if "stdout" in c
            }
        else:
            left = case_outputs(original["document"]["stages"], OUTPUT_RULES, partly)
        right = case_outputs(summary["stages"], OUTPUT_RULES, partly, by_ctest)
        names = [n for suite in summary["suites"].values() for n in suite["names"]]
        names.extend(s["name"] for s in summary["stages"] if s.get("phase") == "check" and not s.get("ctest_junit"))
        # What the original printed differently on its own second run (helper v24) is set aside, and listed.
        # So are the times Google Test prints for a test that CTest ran, and the name of the folder the build
        # helper worked in on each machine.
        again = None if doc.get("imported_baseline") else second_outputs(original["document"]["stages"], OUTPUT_RULES)
        folders = _helper_folders(doc, original_report, report)
        output_proof = compare_outputs(
            left, right, names, partly, rules=OUTPUT_RULES, again=again, by_ctest=by_ctest, folders=folders
        )
    # A capture made by an older kit may have check status but no original program output.
    # Record target success in that case, with its original comparison unconfirmed.
    unavailable = bool(
        doc.get("imported_baseline")
        and comparison
        and comparison.get("checks")
        and all(
            c.get("matched") or (c.get("output_available") is False and c.get("inventory_matched"))
            for c in comparison["checks"]
        )
    )
    passed = bool(
        summary["frozen"]
        and (comparison is None or comparison["matched"] or unavailable)
        and not (output_proof and output_proof["different"])
    )
    if doc["label"] == "Target tests" and not comparison:
        passed = passed and all(s["exit_code"] == 0 for s in summary["stages"] if s["phase"] == "check")
    output = dict(
        journey_id=root["id"],
        label=doc["label"],
        run=remote,
        passed=passed,
        matched=bool(passed and comparison and comparison["matched"] and output_proof and output_proof["complete"]),
        comparison=comparison,
        output_comparison=output_proof,
        stages=summary["stages"],
        # Each test inside a CTest suite counts once; the suite's own line does not. A suite that
        # never ran (the build failed first) contributes nothing, not minus one.
        test_count=sum(1 for seen in summary["observations"] if seen["name"] not in summary["suites"])
        + sum(suite["count"] for suite in summary["suites"].values()),
        suites=summary["suites"],
        environment=summary["environment"],
        sanitizers=summary["sanitizers"],
        artifact=evidence["artifact"],
        archive_sha256=sha256(evidence["archive"]),
        artifact_manifest_sha256=wire.identity(wire.manifest(files)),
        report_sha256=report["record_sha256"],
        logs_sha256=sha256(evidence["logs"]),
        plan_id=plan["id"],
        source_revision=doc["revision_id"],
        source_tree_sha256=doc["source_tree_sha256"],
        executable_sha256=executable_sha256,
        authenticated=True,
    )
    if summary.get("evidence_failure"):
        output["evidence_failure"] = summary["evidence_failure"]
    if membership_error:
        output["membership_error"] = membership_error
    blobs = {sha256(evidence["archive"]): evidence["archive"], sha256(evidence["logs"]): evidence["logs"]}
    if evidence.get("log_archive"):
        output["logs_archive_sha256"] = sha256(evidence["log_archive"])
        blobs[output["logs_archive_sha256"]] = evidence["log_archive"]
    existing_result = journal.child(workspace, plan, "journey-execution-result")
    if existing_result:
        return existing_result["document"]
    return journal.append(
        workspace,
        root["revision_id"],
        "journey-execution-result",
        output,
        parent=plan["id"],
        key="journey-execution-result:" + plan["id"],
        blobs=blobs,
    )[0]["document"]


def _claim_and_send(
    client: Any, protocol: Any, request: dict, workspace: Path, root: dict, plan: dict, value: dict
) -> Any:
    """Reserve this exact run, then send it to GitHub once. A run that already exists there is never sent again."""
    from mission_control_next.workflow.guided.journey import _event

    # Verify exact current producer, then reserve before the only dispatch.
    client.published()
    protocol.validate(request, historical=False)
    existing = client.observe(request)
    claim, created = journal.append(
        workspace,
        root["revision_id"],
        "journey-execution-claim",
        dict(journey_id=root["id"], plan_sha256=plan["sha256"], review_sha256=request["review_sha256"]),
        parent=plan["id"],
        key="journey-execution-claim:" + plan["id"],
    )
    if created and not existing:
        _event(
            workspace,
            root,
            value["state"]["stage"],
            "Sending the approved dispatch to GitHub.",
            candidate_revision=value["candidate_revision"],
            changed=value["state"].get("changed", False),
        )
        client.dispatch(request)
        _event(
            workspace,
            root,
            value["state"]["stage"],
            "GitHub accepted the dispatch. Waiting for the run ID.",
            candidate_revision=value["candidate_revision"],
            changed=value["state"].get("changed", False),
        )
    return claim


def evidence(workspace: Path, identifier: Any) -> Any:
    """Validate and download the retained source/binary/receipt archive offline."""
    record = journal.get(workspace, identifier)
    doc = record["document"]
    if record["kind"] == "journey-infrastructure-failure" and doc.get("partial_archive_sha256"):
        plan = journal.get(workspace, record["parent_id"], "journey-execution-plan")
        if plan["document"]["journey_id"] != doc["journey_id"]:
            raise ValueError("Partial evidence belongs to a different workbench.")
        raw = journal.blob(workspace, doc["partial_archive_sha256"])
        if sha256(raw) != doc["partial_archive_sha256"]:
            raise ValueError("Partial evidence archive changed.")
        return doc, raw
    if record["kind"] != "journey-execution-result":
        raise ValueError("Choose a saved execution receipt or partial evidence archive.")
    plan = journal.get(workspace, doc["plan_id"], "journey-execution-plan")
    if (
        not doc.get("authenticated")
        or plan["document"]["journey_id"] != doc["journey_id"]
        or plan["document"]["revision_id"] != doc["source_revision"]
    ):
        raise ValueError("Execution evidence source association changed.")
    raw = journal.blob(workspace, doc["archive_sha256"])
    files = read_archive(raw)
    report = wire.decode(files["comparison.json"])
    worker.protocol(plan["document"]["binding"]).verify_response(plan["document"]["request"], report, files)
    if (
        sha256(raw) != doc["archive_sha256"]
        or wire.identity(wire.manifest(files)) != doc["artifact_manifest_sha256"]
        or report["record_sha256"] != doc["report_sha256"]
    ):
        raise ValueError("Retained execution evidence changed.")
    return doc, raw
