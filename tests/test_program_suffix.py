"""When a Windows target differs from the original only in '.exe' on the project's test programs, the run says so.

libyaml's three tests passed on Windows on 2 December 2026, and printed what they printed on Linux, and
the run failed: CTest listed {workspace}/build/test-reader.exe where Linux listed .../test-reader. The
exact comparison stays the verdict, as it does for line endings; the run now says why.
"""

import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.workflow.guided import journey


def entry(name, program):
    return {
        "command": [program],
        "name": name,
        "properties": [{"name": "WORKING_DIRECTORY", "value": "{workspace}/build/tests"}],
    }


LINUX = [entry("version", "{program}"), entry("reader", "{workspace}/build/test-reader")]
WINDOWS = [entry("version", "{program}"), entry("reader", "{workspace}/build/test-reader.exe")]


def suite(expected, actual, *, names=None, passed=(True, True), fields=None):
    return dict(
        name="existing_ctest_suite",
        matched=False,
        fields=fields or {"inventory": False, "passed": True},
        expected=dict(inventory=expected, names=names or ["version", "reader"], passed=passed[0]),
        actual=dict(inventory=actual, names=["version", "reader"], passed=passed[1]),
    )


def run(*checks, different=(), missing=()):
    return dict(
        comparison=dict(checks=list(checks), matched=False),
        output_comparison=dict(different=list(different), missing=list(missing), complete=True),
        plan_id="plan",
    )


class OnlyTheSuffix(unittest.TestCase):
    def test_libyaml_on_windows(self):
        self.assertEqual(journey.program_suffix_checks(run(suite(LINUX, WINDOWS))), ["existing_ctest_suite"])
        self.assertEqual(journey.program_suffix_checks(run(suite(WINDOWS, LINUX))), ["existing_ctest_suite"])

    def test_anything_else_is_not_only_the_suffix(self):
        other = [entry("version", "{program}"), entry("reader", "{workspace}/build/other-reader.exe")]
        moved = [dict(WINDOWS[0]), dict(WINDOWS[1], properties=[])]
        cases = {
            "another program": suite(LINUX, other),
            "another property": suite(LINUX, moved),
            "a test failed": suite(LINUX, WINDOWS, passed=(True, False)),
            "other tests": suite(LINUX, WINDOWS, names=["version"]),
            "the results differ too": suite(LINUX, WINDOWS, fields={"inventory": False, "passed": False}),
            "nothing differs": suite(LINUX, LINUX),
            "an .exe in an argument": suite(
                [dict(entry("x", "{program}"), command=["{program}", "a"])],
                [dict(entry("x", "{program}"), command=["{program}", "a.exe"])],
            ),
        }
        for label, check in cases.items():
            with self.subTest(label):
                self.assertEqual(journey.program_suffix_checks(run(check)), [])

    def test_a_run_says_so_only_when_the_suffix_is_all_that_differs(self):
        record = [{"id": "result", "document": {"plan_id": "plan"}}]
        with patch.object(journey, "_saved", return_value=record):
            self.assertEqual(
                journey._only_program_suffix(Path("."), {"id": "run"}, run(suite(LINUX, WINDOWS))),
                {"record": "result", "checks": ["existing_ctest_suite"]},
            )
            for label, result in {
                "a test printed something else": run(suite(LINUX, WINDOWS), different=["reader"]),
                "a test's output is missing": run(suite(LINUX, WINDOWS), missing=["reader"]),
                "another check differs": run(suite(LINUX, WINDOWS), dict(suite(LINUX, LINUX), name="other")),
            }.items():
                with self.subTest(label):
                    self.assertIsNone(journey._only_program_suffix(Path("."), {"id": "run"}, result))
            words, marked = journey._target_failure_words(Path("."), {"id": "run"}, run(suite(LINUX, WINDOWS)))
            self.assertIn("differs only in the .exe that Windows adds", words)
            self.assertEqual(marked, {"program_suffix": {"record": "result", "checks": ["existing_ctest_suite"]}})


if __name__ == "__main__":
    unittest.main()
