"""Freeze actual original-platform observations and complete test inventories."""

from typing import Any

from mission_control_next.github import wire


def summarize(request: Any, report: Any, *, protocol: Any = None) -> dict[str, Any]:
    import xml.etree.ElementTree as ET

    stages = report["response"]["stages"]
    expected = (protocol or wire).approved_steps(request)
    checks = {c["name"]: c for c in request["capture_plan"]["checks"]}
    program_is_test = bool(request["capture_plan"].get("existing_test_sources")) or any(
        n.startswith("mc_generated/") for n in request["capture_plan"]["runner"]["config"]["build"]["sources"]
    )
    # CLI outputs/exit codes are observations, including deliberate invalid inputs.
    # Existing suites and harnesses are tests whose nonzero status remains failure.
    failed = [
        s
        for s in stages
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
                or len(observed["ctest_junit"].encode()) > 262144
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
    successful = complete and not failed and suite_ok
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
    return {
        "outcome": outcome,
        "frozen": successful,
        "observations": observations,
        "suites": suites,
        "dependencies": report["dependencies"],
        "environment": report["environment"],
        "sanitizers": {
            "configured": request["capture_plan"]["runner"]["config"]["sanitizers"],
            "state": (
                "Completed without reported diagnostics"
                if successful and request["capture_plan"]["runner"]["config"]["sanitizers"]
                else (
                    "Not enabled"
                    if not request["capture_plan"]["runner"]["config"]["sanitizers"]
                    else "Failed or incomplete"
                )
            ),
        },
        "stages": stages,
        "cleanup_confirmed": report["response"].get("cleanup_confirmed"),
        "expected_stage_count": len(expected),
        "captured_stage_count": len(stages),
    }
