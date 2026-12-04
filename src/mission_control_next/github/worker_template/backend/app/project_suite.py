"""Exact existing bounded CTest suite reader for the shared producer."""
import xml.etree.ElementTree as ET
from .worker_data import Refused

def suite_result(raw, expected_names, limit=262144):
    """Read named CTest results without depending on human summary wording.

    `limit` is the most the record may hold: 256 KiB up to helper v22, and what v23 keeps since.
    """
    if len(raw.encode()) > limit or "<!DOCTYPE" in raw or "<!ENTITY" in raw:
        raise Refused("Unexpected CTest XML content")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise Refused("Malformed CTest JUnit evidence") from error
    cases = root.findall("testcase")
    names = [case.get("name") for case in cases]
    if (
        root.tag != "testsuite"
        or root.get("tests") != str(len(expected_names))
        or not names
        or len(set(names)) != len(names)
        or set(names) != set(expected_names)
        or len(names) != len(expected_names)
    ):
        raise Refused("CTest results differ from the discovered test inventory")
    passed = (
        root.get("failures") == "0"
        and root.get("errors", "0") == "0"
        and root.get("disabled", "0") == "0"
        and all(
            c.get("status") == "run"
            and c.find("failure") is None
            and c.find("error") is None
            and c.find("skipped") is None
            for c in cases
        )
    )
    return dict(passed=passed, count=len(cases), names=list(expected_names))
