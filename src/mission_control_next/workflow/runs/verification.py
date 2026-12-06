"""Recompute the published worker comparison from authenticated frozen evidence."""

from typing import Any
import xml.etree.ElementTree as ET

import mission_control_next.github.wire as wire
from mission_control_next.storage.project_store import IntegrityError


# v28: the CMake the build helper installs is one place, whatever its folder is called on a machine.
CMAKE_ONE_PLACE = " The CMake the build helper installs is one place in a test's command."
# v29: /tmp is a link to /private/tmp on every Mac, and CMake and CTest name the helper's folder by the link.
MAC_FOLDER = " On a Mac the build helper's folder is one folder by either of its names."


def _suite(
    report: dict, name: str, portable_paths: bool = False, one_place: bool = False, both_names: bool = False
) -> Any:
    stages = {s["name"]: s for s in report["response"]["stages"]}
    check, listing = stages.get(name), stages.get(name + "-inventory")
    if not check or not listing or listing.get("reason") or listing["exit_code"] or not check.get("ctest_junit"):
        return None
    tests = wire.decode(listing["stdout"])["tests"]
    names = [t["name"] for t in tests]
    wire.require(names and len(names) == len(set(names)), "Original/target CTest inventory is empty or ambiguous.")
    raw = check["ctest_junit"]
    wire.require(
        len(raw.encode()) <= wire.JUNIT_BYTES and "<!DOCTYPE" not in raw and "<!ENTITY" not in raw,
        "Unexpected CTest XML content.",
    )
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise IntegrityError("Malformed CTest JUnit evidence.") from error
    cases = root.findall("testcase")
    actual = [c.get("name") for c in cases]
    wire.require(
        root.tag == "testsuite"
        and root.get("tests") == str(len(names))
        and actual
        and len(set(actual)) == len(actual)
        and set(actual) == set(names)
        and len(actual) == len(names),
        "CTest results differ from the discovered test inventory.",
    )
    passed = (
        root.get("failures") == "0"
        and root.get("errors", "0") == "0"
        and root.get("disabled", "0") == "0"
        and all(
            c.get("status") == "run" and all(c.find(k) is None for k in ("failure", "error", "skipped")) for c in cases
        )
    )
    workspace = report["request"]["capture_plan"]["runner"]["workspace"]
    cmake = wire.helper_cmake_place(report) if one_place else None
    short = wire.mac_short_folder(report) if both_names else None

    def relative(value: Any) -> Any:
        if isinstance(value, str):
            tool = wire.helper_tool(value, cmake)
            if tool:
                return tool
            value = wire.by_its_full_name(value, workspace, short)
            if portable_paths:
                prefix = workspace.replace("/", "\\")
                if value.startswith(prefix):
                    value = value.replace("\\", "/")
                build = report["request"]["capture_plan"]["runner"]["config"]["build"]
                program = (
                    workspace
                    + "/build/"
                    + wire.executable_name(build["executable"], report["request"]["capture_plan"]["platform"])
                )
                if value == program:
                    return "{program}"
            return value.replace(workspace, "{workspace}")
        if isinstance(value, list):
            return [relative(v) for v in value]
        if isinstance(value, dict):
            return {k: relative(v) for k, v in value.items()}
        return value

    return dict(
        names=names,
        inventory=relative([{k: t.get(k) for k in ("name", "command", "properties")} for t in tests]),
        passed=passed and check["exit_code"] == 0 and not check.get("reason"),
    )


def _set_aside_in(fields: dict, old: dict, second: Any, current: Any) -> dict:
    """For a program's check: mark as the same each stream that differs from the original's only where the
    original's own second run does, and give those lines. `fields` is changed in place."""
    by_itself: dict = {}
    usable = (
        second
        and not second.get("reason")
        and second.get("child_reaped") is True
        and second["exit_code"] == old["exit_code"]
        and fields["exit_code"]
    )
    if usable:
        for k in ("stdout", "stderr"):
            lines = None if fields[k] else wire.set_aside(old[k], second[k], current[k])
            if lines:
                fields[k] = True
                by_itself[k] = lines
    return by_itself


def _as_written(old: dict, current: Any, k: str) -> bool:
    """False when a side printed bytes that are not UTF-8 and the two sides did not print the same bytes.

    Since helper v28 such a byte is kept as its number, `\\x81`. A program could print those four characters
    themselves, so text that reads the same is then held to the fingerprints of what was printed. Output that
    is UTF-8 reads back to exactly its bytes, and nothing changes for it.
    """
    if k == "exit_code" or not current:
        return True

    def lossy(stage: dict) -> bool:
        # A record with no fingerprint of its own is taken at its word, as it always was.
        kept = stage.get(k + "_sha256")
        return isinstance(kept, str) and wire.sha(str(stage[k]).encode("utf-8", "surrogatepass")) != kept

    return not (lossy(old) or lossy(current)) or old.get(k + "_sha256") == current.get(k + "_sha256")


def compare(request: dict, report: dict, original: dict) -> dict:
    """Compare recorded target checks with the approved original behavior."""
    wire.require(
        request["phase"] in ("target-verify", "target-check"),
        "Behavior comparison belongs to target verification only.",
    )
    expected = {s["name"]: s for s in original["response"]["stages"] if s["phase"] == "check"}
    actual = {s["name"]: s for s in report["response"]["stages"] if s["phase"] == "check"}
    checks = request["capture_plan"]["checks"]
    wire.require(set(expected) == {c["name"] for c in checks}, "Frozen input membership changed.")
    # v24: the original ran each check twice. What it printed differently by itself is set aside, and listed.
    twice = "original_test_runs" in request["capture_plan"]["runner"]["limits"]
    again = wire.second_runs(original) if twice else {}
    one_place = "helper_cmake_places" in request["capture_plan"]["runner"]["limits"]
    both_names = "mac_folder_names" in request["capture_plan"]["runner"]["limits"]
    rows = []
    for check in checks:
        old, current = expected[check["name"]], actual.get(check["name"])
        wire.require(old["stdin"] == check["inputs"]["stdin"], "Frozen stdin changed.")
        if check["command"][0] == "{ctest}":
            portable = request["phase"] == "target-check"
            left = _suite(original, check["name"], portable, one_place, both_names)
            right = _suite(report, check["name"], portable, one_place, both_names)
            fields = dict(
                inventory=bool(
                    left and right and left["names"] == right["names"] and left["inventory"] == right["inventory"]
                ),
                passed=bool(left and right and left["passed"] and right["passed"]),
            )
            rows.append(
                dict(name=check["name"], matched=all(fields.values()), fields=fields, expected=left, actual=right)
            )
        else:
            wire.require(old["argv"][1:] == check["command"][1:], "Frozen arguments changed.")
            fields = {
                k: bool(
                    current
                    and not current.get("reason")
                    and current.get("child_reaped") is True
                    and current[k] == old[k]
                    and _as_written(old, current, k)
                )
                for k in ("stdout", "stderr", "exit_code")
            }
            by_itself = _set_aside_in(fields, old, again.get(check["name"]), current)
            row = dict(
                name=check["name"],
                matched=all(fields.values()),
                fields=fields,
                inputs=dict(argv=check["command"][1:], stdin=check["inputs"]["stdin"]),
                expected={k: old[k] for k in ("stdout", "stderr", "exit_code")},
                actual=(
                    {k: current.get(k) for k in ("stdout", "stderr", "exit_code", "reason", "child_reaped")}
                    if current
                    else None
                ),
            )
            if by_itself:
                row["changes_by_itself"] = by_itself
            rows.append(row)
    return dict(
        baseline=request["capture_plan"]["baseline_reference"],
        policy="Exact CLI stdout/stderr/exit; existing CTest inventory and structured pass results; no timing comparison."
        + (
            " Native program path/.exe suffix normalized in CTest inventory."
            if request["phase"] == "target-check"
            else ""
        )
        + (" What the original printed differently on its own second run is set aside." if twice else "")
        + (CMAKE_ONE_PLACE if one_place else "")
        + (MAC_FOLDER if both_names else ""),
        checks=rows,
        matched=bool(rows) and all(r["matched"] for r in rows),
    )


def summarize(plan: Any, report: Any, baseline: Any, build: Any, files: Any, build_files: Any) -> Any:
    """Present target evidence and its original-baseline comparison for review."""
    from mission_control_next.baseline_creation.observations import summarize as original_observations

    result = original_observations(plan["request"], report)
    comparison = compare(plan["request"], report, baseline)
    if report.get("comparison") != comparison:
        raise IntegrityError("Worker comparison differs from recomputed frozen observations/inventory.")
    config = plan["configuration"]
    binaries = [
        "retained/build/" + wire.executable_name(config["build"]["executable"], plan["platform"]),
        *[
            "retained/build/" + wire.executable_name("harness-" + h["name"], plan["platform"])
            for h in config.get("test_harnesses", [])
        ],
    ]
    binary_hashes = {}
    for name in binaries:
        if not build_files.get(name) or files.get(name) != build_files[name]:
            raise IntegrityError("Verification retained executable differs from its authenticated successful build.")
        binary_hashes[name] = wire.sha(files[name])
    result.update(
        frozen=False,
        comparison=comparison,
        verified=result["frozen"] and comparison["matched"],
        build_run_id=build["result"]["document"]["run"]["id"],
        build_plan_id=build["plan"]["id"],
        retained_binary_sha256=binary_hashes,
        project_id=plan["project_id"],
        revision_id=plan["revision_id"],
        source_tree_sha256=plan["source_tree_sha256"],
        scope="Only the complete frozen inputs/suite on the recorded target, flags and sanitizer configuration; no universal portability claim.",
    )
    result["outcome"] = "frozen_checks_matched" if result["verified"] else "behavior_or_sanitizer_verification_failed"
    result["next_action"] = (
        "Export this exact verified source revision and evidence."
        if result["verified"]
        else "Inspect actual check differences/sanitizer logs; preserve the baseline and request a reviewed change."
    )
    return result
