"""Exchange an original capture without granting execution or provider access."""

from typing import Any
import json
from pathlib import Path
import re

from mission_control_next.baseline_creation import guided_checks
from mission_control_next.baseline_creation import portable_format as fmt
from mission_control_next.file_handling.archives import pack
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import encoded, identity, sha256
from mission_control_next.workflow.records import journal


def binding(value: Any) -> Any:
    """Identify the source, original platform, and checks that a portable baseline must match."""
    p = value["plan"]
    if p["original"] not in wire.PLATFORMS:
        raise ValueError("Choose the original OS and CPU before capturing a baseline.")
    return dict(
        format=fmt.FORMAT,
        source_sha256=value["root"]["document"]["source_tree_sha256"],
        platform=wire.PLATFORMS[p["original"]],
        checks=p["checks"],
        configuration_sha256=identity(p["configuration"]),
    )


def capture_name(value: dict) -> str:
    """Choose a recognizable download name for a project's baseline evidence."""
    # ASCII names keep the single command safe to paste into any supported shell.
    name = (
        Path(value["plan"].get("build_root") or "").name
        or (value["plan"].get("configuration") or {}).get("build", {}).get("executable")
        or "project"
    )
    return (re.sub("[^a-zA-Z0-9_-]+", "-", name).strip("-")[:48] or "project") + "-baseline"


def kit(workspace: Path, value: Any, *, source_archive: bool = False) -> Any:
    """Package the approved original-platform plan for portable evidence capture."""
    p = value["plan"]
    envelope = binding(value)
    if p["missing_configuration"] or not p["configuration"] or not p["commands"]:
        raise ValueError("Resolve the build configuration before downloading the kit.")
    _, originals, _ = project_store._load(workspace, value["project_id"], value["root"]["revision_id"])
    files = {name: originals[path] for name, path in p["source_mapping"].items()}
    files.update({n: t.encode() for n, t in p["generated_files"].items()})
    directory = Path(fmt.__file__).parent
    helpers = directory.parent / "github/worker_template"
    members = {path.relative_to(helpers).as_posix(): path.read_bytes() for path in helpers.rglob("*.py")}
    members.update({"source/" + name: data for name, data in files.items()})
    plan = dict(
        baseline=dict(envelope, revision=value["root"]["revision_id"]),
        commands=p["commands"],
        configuration=p["configuration"],
        files={name: sha256(data) for name, data in files.items()},
        worker_root=wire.execution_root(envelope["platform"]),
        output=capture_name(value) + ".json",
        output_limit=wire.LIMITS["output_bytes"],
        program_is_test=bool(
            p.get("existing_test_files")
            or any(n.startswith("mc_generated/") for n in p["configuration"]["build"]["sources"])
        ),
        limits={
            phase: wire.LIMITS[k + "_seconds"]
            for phase, k in [
                ("inventory", "check"),
                ("check", "check"),
                ("build", "build"),
                ("dependency", "dependency"),
            ]
        },
    )
    if p.get("check_policy"):
        if len(p["baseline_cases"]) > guided_checks.MAXIMUM:
            raise ValueError(
                "A kit for another computer can hold up to ten checks, and this baseline has %d. Remove some in Edit baseline, or run the baseline on GitHub."
                % len(p["baseline_cases"])
            )
        plan["baseline_cases"] = p["baseline_cases"]
    members.update(
        {
            "__main__.py": (directory / "capture_kit.py").read_bytes(),
            "portable_format.py": Path(fmt.__file__).read_bytes(),
            "capture-plan.json": encoded(plan),
        }
    )
    name = capture_name(value)
    if source_archive:
        folder = name + "-kit"
        members[name + ".py"] = members.pop("__main__.py")
        return folder + ".zip", pack({folder + "/" + path: raw for path, raw in members.items()})
    return name + ".pyz", pack(members)


def observed(report: Any) -> Any:
    """Project captured stages into comparable original-platform observations."""
    p = report["request"]["capture_plan"]
    runner = p["runner"]
    return fmt.observations(
        report["response"]["stages"],
        p["checks"],
        runner["workspace"],
        report["environment"].get("tools", {}).get("cmake", {}).get("path"),
        wire.executable_name(runner["config"]["build"]["executable"], p["platform"]),
    )


def receipt(workspace: Path, record: Any) -> Any:
    """Recover the comparison receipt from saved build evidence."""
    from mission_control_next.workflow.guided.journey_execution import evidence

    _, raw = evidence(workspace, record["id"])
    return wire.decode(read_archive(raw)["comparison.json"])


def download(workspace: Path, value: Any) -> Any:
    """Download the completed or imported original-platform evidence as a baseline file."""
    # The latest original run that passed: the one a target run is compared with (journey_execution.prepare).
    original = next(
        (
            r
            for r in reversed(value["executions"])
            if r["document"]["label"] == "Original baseline" and r["document"]["passed"]
        ),
        None,
    )
    if original:
        report = receipt(workspace, original)
        value_doc = fmt.seal(
            dict(
                binding(value),
                revision=original["document"]["source_revision"],
                observations=observed(report),
                origin=dict(
                    kind="runner", run_id=str(original["document"]["run"]["id"]), receipt_sha256=report["record_sha256"]
                ),
            )
        )
        raw = encoded(value_doc)
    elif value.get("imported_baseline"):
        raw = journal.blob(workspace, value["imported_baseline"]["sha256"])
    else:
        raise ValueError("Complete an original capture or import its baseline file first.")
    return capture_name(value) + ".json", raw


def validate(value: Any, raw: Any) -> Any:
    """Verify a portable baseline against the approved source and original check conditions."""
    if not isinstance(raw, str) or len(raw.encode()) > fmt.MAX_BYTES:
        raise ValueError("Choose a Portsmith baseline JSON file smaller than 2 MiB.")

    def pairs(items: Any) -> Any:
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("Duplicate keys in baseline file. Download a fresh file.")
        return result

    try:
        document = json.loads(raw, object_pairs_hook=pairs)
        expected = binding(value)
        if not isinstance(document, dict) or document.get("format") != fmt.FORMAT:
            raise ValueError("Choose the JSON produced by Download baseline or the original-machine kit.")
        for key, fix in [
            (
                "source_sha256",
                "The source version differs. Reopen the original revision or download its kit and capture again.",
            ),
            (
                "platform",
                "The platform differs. Choose the matching original OS and CPU or capture on the selected machine.",
            ),
            ("checks", "The frozen checks differ. Capture a new baseline for the current selection in Manage checks."),
            (
                "configuration_sha256",
                "The build configuration differs. Download the updated kit and capture with the current checks and build settings.",
            ),
        ]:
            if document.get(key) != expected[key]:
                raise ValueError(fix)
        checksum = document.pop("checksum", None)
        if fmt.digest(document) != checksum:
            raise ValueError("The baseline file changed. Download it again or rerun the capture kit.")
        if set(document) != set(expected) | {"revision", "origin", "observations"} or not re.fullmatch(
            "[a-f0-9]{32}", document["revision"]
        ):
            raise ValueError("Invalid baseline revision or fields. Download the file again.")
        origin = document["origin"]
        if origin != {"kind": "original-machine"} and not (
            isinstance(origin, dict)
            and set(origin) == {"kind", "run_id", "receipt_sha256"}
            and origin["kind"] == "runner"
            and re.fullmatch("[0-9]{1,24}", origin["run_id"])
            and re.fullmatch("[a-f0-9]{64}", origin["receipt_sha256"])
        ):
            raise ValueError("Invalid baseline provenance. Download the original file again.")
        rows = document["observations"]
        if not isinstance(rows, list) or [r["name"] for r in rows] != [c["name"] for c in expected["checks"]]:
            raise ValueError("Missing, duplicate or reordered observations. Recapture the complete check plan.")
        for row, check in zip(rows, expected["checks"]):
            if check["command"][0] == "{ctest}":
                suite = row.get("suite")
                if not (
                    set(row) == {"name", "suite", "passed"}
                    and row["passed"] is True
                    and isinstance(suite, list)
                    and 0 < len(suite) <= 4096
                    and all(
                        set(t)
                        in (
                            {"name", "command", "properties", "passed"},
                            {"name", "command", "properties", "passed", "stdout", "stderr"},
                        )
                        and all(
                            isinstance(t.get(k, ""), str) and len(t.get(k, "").encode()) <= 262144
                            for k in ("stdout", "stderr")
                        )
                        and isinstance(t["name"], str)
                        and t["name"]
                        and t["passed"] is True
                        and isinstance(t["command"], list)
                        and t["command"]
                        and all(isinstance(a, str) for a in t["command"])
                        and isinstance(t["properties"], list)
                        for t in suite
                    )
                    and len({t["name"] for t in suite}) == len(suite)
                ):
                    raise ValueError(
                        "The original CTest inventory is incomplete or failed. Capture the complete passing suite."
                    )
                if check["command"][1:] and {test["name"] for test in suite} != set(check["command"][1:]):
                    raise ValueError("The imported CTest names differ from the selected baseline checks.")
            elif not (
                set(row) == {"name", "stdout", "stderr", "exit_code"}
                and type(row["exit_code"]) is int
                and row["exit_code"] >= 0
                and all(
                    isinstance(row[k], str) and len(row[k].encode()) <= wire.LIMITS["output_bytes"]
                    for k in ("stdout", "stderr")
                )
            ):
                raise ValueError("Missing CLI output or exit status. Capture the complete original checks.")
        if value["plan"].get("check_policy"):
            fmt.validate_case_names(value["plan"]["baseline_cases"], fmt.observation_names(rows))
        return document
    except (TypeError, KeyError, AttributeError, RecursionError, json.JSONDecodeError) as error:
        raise ValueError(
            "Invalid baseline JSON. Use Download baseline or run the original-machine kit again."
        ) from error


def import_file(identifier: str, decision_hash: str, content: Any, workspace: Path) -> dict[str, Any]:
    """Save accepted portable baseline evidence against the current guided check."""
    from mission_control_next.workflow.guided.journey import status

    value = status(workspace, identifier)
    if value["decision_hash"] != decision_hash or value["state"]["stage"] not in ("baseline", "complete"):
        raise ValueError("Reopen the current Baseline or Verify step before importing.")
    if value["root"]["document"].get("comparison_parent") and value["state"]["stage"] == "baseline":
        raise ValueError("Import the shared baseline in the Codex workbench.")
    doc = validate(value, content)
    raw = content.encode()
    digest = sha256(raw)
    data = dict(
        journey_id=identifier,
        sha256=digest,
        source_sha256=doc["source_sha256"],
        scope_sha256=identity(binding(value)),
        original_revision=doc["revision"],
        platform=doc["platform"],
        reported_origin=doc["origin"],
        count=sum(len(row["suite"]) if "suite" in row else 1 for row in doc["observations"]),
    )
    entry = journal.append(
        workspace,
        value["root"]["revision_id"],
        "journey-baseline-file",
        data,
        parent=identifier,
        key="journey-baseline-file:" + identifier + ":" + digest,
        blobs={digest: raw},
    )[0]
    cases = case_results(doc["observations"])
    outputs = [row for row in doc["observations"] if "stdout" in row]
    return dict(data, record=entry["id"], cases=cases, outputs=outputs, case_names=[row["name"] for row in cases])


def selected(workspace: Path, value: Any, entry_id: Any) -> Any:
    """Recover the selected imported baseline and the observations it carries."""
    if not isinstance(entry_id, str):
        raise ValueError("Choose and validate a baseline file first.")
    entry = journal.get(workspace, entry_id, "journey-baseline-file")
    parent = value["root"]["document"].get("comparison_parent")
    if entry["parent_id"] not in (value["id"], parent) or entry["document"]["scope_sha256"] != identity(binding(value)):
        raise ValueError("This file belongs to another check plan. Import it again in this project.")
    raw = journal.blob(workspace, entry["document"]["sha256"])
    document = validate(value, raw.decode())
    return dict(entry["document"], record=entry["id"], cases=case_results(document["observations"])), document


def case_results(rows: Any) -> Any:
    """Present the recorded portable observations as original-platform check results."""
    cases = []
    for row in rows:
        if "suite" in row:
            for c in row["suite"]:
                case = dict(name=c["name"], result="Passed" if c["passed"] else "Failed")
                if "stdout" in c:
                    case.update(stdout=c["stdout"], stderr=c.get("stderr", ""), exit_code=0 if c["passed"] else 1)
                cases.append(case)
        else:
            cases.append(
                dict(
                    name=row["name"],
                    result="Exit " + str(row["exit_code"]),
                    stdout=row["stdout"],
                    stderr=row["stderr"],
                    exit_code=row["exit_code"],
                )
            )
    return cases


def compare_target(original: Any, report: Any, summary: Any) -> Any:
    """Compare target observations with the frozen portable baseline."""
    try:
        comparison = fmt.compare_rows(original, observed(report))
    except ValueError as error:
        if summary["frozen"]:
            raise
        return dict(
            matched=False,
            checks=[dict(name=c["name"], matched=False) for c in case_results(original)],
            incomplete=str(error),
        )
    comparison["matched"] = comparison["matched"] and summary["frozen"]
    return comparison


def compare_saved(identifier: str, decision_hash: str, baseline: Any, workspace: Path) -> dict[str, Any]:
    """Compare a saved guided result with portable baseline evidence and preserve it."""
    from mission_control_next.workflow.guided.journey import status

    v = status(workspace, identifier)
    if not v["completed"] or v["decision_hash"] != decision_hash:
        raise ValueError("Reopen this completed Verify step.")
    target = next(
        (
            r
            for r in reversed(v["executions"])
            if r["document"]["label"] == "Target tests" and r["document"]["source_revision"] == v["candidate_revision"]
        ),
        None,
    )
    if not target:
        raise ValueError("This revision has no saved target test run. Choose a run with completed target checks.")
    info, doc = selected(workspace, v, baseline)
    report = receipt(workspace, target)
    plan = report["request"]["capture_plan"]
    if (
        plan["platform"] != wire.PLATFORMS[v["root"]["document"]["target"]]
        or plan["checks"] != v["plan"]["checks"]
        or plan["runner"]["config"] != v["plan"]["configuration"]
    ):
        raise ValueError("The saved target uses different checks, build settings or platform. Reopen the matching run.")
    from mission_control_next.baseline_creation.observations import summarize

    stored_plan = journal.get(workspace, target["parent_id"], "journey-execution-plan")["document"]
    summary = summarize(stored_plan["request"], report, protocol=worker.protocol(stored_plan["binding"]))
    comparison = compare_target(doc["observations"], report, summary)
    result = dict(
        journey_id=identifier,
        baseline=baseline,
        baseline_sha256=info["sha256"],
        target_record=target["id"],
        target_report_sha256=report["record_sha256"],
        target_run=str(target["document"]["run"]["id"]),
        candidate_revision=v["candidate_revision"],
        **comparison,
    )
    entry = journal.append(
        workspace,
        v["root"]["revision_id"],
        "journey-file-comparison",
        result,
        parent=identifier,
        key="journey-file-comparison:" + identity(result),
    )[0]
    return dict(result, record=entry["id"])
