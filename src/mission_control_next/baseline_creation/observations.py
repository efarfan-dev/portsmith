"""freeze what really happened on the original platform, with the full test list."""

import re
from typing import Any

from mission_control_next.github import wire

# what the UB sanitizer prints when it stops a program: a "runtime error:" line, usually with file,
# line and column, then a "SUMMARY:" line. before this we only said the baseline didn't pass.
LOCATION = r"(?P<file>(?:[A-Za-z]:[\\/])?[^\s:]+):(?P<line>\d+):(?P<column>\d+)"
RUNTIME_ERROR = re.compile(r"(?:" + LOCATION + r": )?runtime error: \S[^\n]*")
SANITIZER_SUMMARY = re.compile(r"SUMMARY: \w*Sanitizer: \S+(?: " + LOCATION + r")?[^\n]*")


def _texts(stage: Any) -> list[str]:
    """everything a stage printed: its own output and the test output CTest kept in JUnit."""
    texts = [stage.get("stderr") or "", stage.get("stdout") or ""]
    junit = stage.get("ctest_junit") or ""
    if junit and "<!" not in junit and len(junit.encode()) <= wire.JUNIT_BYTES:
        import xml.etree.ElementTree as ET

        try:
            texts.extend(
                node.text or "" for node in ET.fromstring(junit).iter() if node.tag in ("system-out", "system-err")
            )
        except ET.ParseError:
            pass
    return texts


def sanitizer_report(stages: Any, configured: Any) -> Any:
    """the sanitizer's own first message from a run it stopped, with file and line, or None.

    only a sanitizer build and only a failed step: "runtime error:" in a run without a sanitizer
    is the program talking, not the sanitizer.
    """
    if not configured:
        return None
    failed = [s for s in stages if s.get("reason") or s.get("exit_code") or "runtime error:" in (s.get("stderr") or "")]
    for pattern in (RUNTIME_ERROR, SANITIZER_SUMMARY):
        for stage in failed:
            for text in _texts(stage):
                found = pattern.search(text)
                if not found:
                    continue
                report = dict(check=stage["name"], message=found.group(0).strip()[:400])
                if found.group("file"):
                    report.update(
                        file=found.group("file").strip(),
                        line=int(found.group("line")),
                        column=int(found.group("column")),
                    )
                return report
    return None


# a Microsoft-compiler run (v25) had no sanitizer, whatever the plan asks of Clang.
NO_SANITIZER_WITH_MSVC = "Not available with Microsoft's compiler"


def _sanitizers(runner: Any, successful: bool) -> dict:
    """which sanitizers a run had and how they ended. runs from before v25 read the same."""
    asked = runner["config"]["sanitizers"]
    # requests for the first helpers name no toolchain at all.
    if (runner.get("toolchain") or {}).get("driver") == "cl":
        return {"configured": [], "state": NO_SANITIZER_WITH_MSVC if asked else "Not enabled"}
    state = (
        "Completed without reported diagnostics"
        if successful and asked
        else ("Not enabled" if not asked else "Failed or incomplete")
    )
    return {"configured": asked, "state": state}


def summarize(request: Any, report: Any, *, protocol: Any = None) -> dict[str, Any]:
    """what the baseline run saw, against its approved build and check steps."""
    import xml.etree.ElementTree as ET

    stages = report["response"]["stages"]
    expected = (protocol or wire).approved_steps(request)
    checks = {c["name"]: c for c in request["capture_plan"]["checks"]}
    program_is_test = bool(request["capture_plan"].get("existing_test_sources")) or any(
        n.startswith("mc_generated/") for n in request["capture_plan"]["runner"]["config"]["build"]["sources"]
    )
    # CLI output and exit codes are observations, even deliberately bad inputs.
    # existing suites and harnesses are tests: nonzero status is still a failure.
    # a second run (v24) decides nothing; only that its process was cleaned up counts.
    counted = [s for s in stages if s["phase"] != "repeat" or not s["child_reaped"]]
    failed = [
        s
        for s in counted
        if s.get("reason")
        or not s["child_reaped"]
        or s["exit_code"] < 0
        or (
            s["exit_code"]
            and (s["phase"] != "check" or checks[s["name"]]["command"][0] != "{program}" or program_is_test)
        )
        or (request["capture_plan"]["runner"]["config"]["sanitizers"] and "runtime error:" in s["stderr"])
    ]
    observations = [
        {k: s[k] for k in ("name", "argv", "stdin", "stdout", "stderr", "exit_code", "state", "reason")}
        for s in stages
        if s["phase"] == "check"
    ]
    suites, suite_ok = {}, True
    for check in request["capture_plan"]["checks"]:
        if check["command"][0] != "{ctest}":
            continue
        inventory: Any = next((s for s in stages if s["name"] == check["name"] + "-inventory"), None)
        observed: Any = next((s for s in stages if s["name"] == check["name"]), None)
        names, junit_names, passed = [], [], False
        try:
            names = [t["name"] for t in wire.decode(inventory["stdout"])["tests"]]
            if (
                "<!DOCTYPE" in observed["ctest_junit"]
                or "<!ENTITY" in observed["ctest_junit"]
                or len(observed["ctest_junit"].encode()) > wire.JUNIT_BYTES
            ):
                raise ValueError("Unexpected CTest XML content.")
            junit = ET.fromstring(observed["ctest_junit"])
            cases = list(junit.iter("testcase"))
            junit_names = [c.attrib["name"] for c in cases]
            passed = (
                bool(names)
                and len(names) == len(set(names))
                and sorted(names) == sorted(junit_names)
                and junit.tag == "testsuite"
                and junit.get("tests") == str(len(names))
                and all(junit.get(k, "0") == "0" for k in ("failures", "errors", "disabled"))
                and all(
                    c.attrib.get("status") == "run"
                    and not any(c.find(k) is not None for k in ("failure", "error", "skipped"))
                    for c in cases
                )
                and observed["exit_code"] == 0
                and not observed.get("reason")
            )
        except (ValueError, TypeError, KeyError, AttributeError, ET.ParseError):
            passed = False
        if check["command"][1:]:
            passed = passed and set(names) == set(check["command"][1:])
        suite_ok = suite_ok and passed
        suites[check["name"]] = {"names": names, "count": len(names), "junit_names": junit_names, "passed": passed}
    complete = len(stages) == len(expected) and report["response"].get("cleanup_confirmed") is True
    evidence_failure = report["response"].get("evidence_failure")
    successful = complete and not failed and suite_ok and evidence_failure is None
    failure_phase: Any = failed[0]["phase"] if failed else None
    outcome = (
        "baseline_captured"
        if successful
        else {
            "dependency": "dependency_setup_failure",
            "build": "source_build_failure",
            "check": "test_failure",
            "inventory": "test_inventory_failure",
        }.get(failure_phase, "test_or_cleanup_failure")
    )
    summary = {
        "outcome": outcome,
        "frozen": successful,
        "observations": observations,
        "suites": suites,
        "dependencies": report["dependencies"],
        "environment": report["environment"],
        "sanitizers": _sanitizers(request["capture_plan"]["runner"], successful),
        "stages": stages,
        "cleanup_confirmed": report["response"].get("cleanup_confirmed"),
        "expected_stage_count": len(expected),
        "captured_stage_count": len(stages),
    }
    if evidence_failure is not None:
        summary.update(outcome="worker_evidence_failure", evidence_failure=evidence_failure)
    # named only when the sanitizer stopped the run, so other runs read as before.
    report = None if successful else sanitizer_report(stages, summary["sanitizers"]["configured"])
    if report:
        summary["sanitizers"]["report"] = report
    return summary
