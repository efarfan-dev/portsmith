"""A test's output that CTest kept only in part is not compared, and is never called different.

A real check of tinyxml2 from Linux to Windows passed on both machines and was still reported as
different. CTest keeps only the first 1,024 bytes of what a passing test prints, and writes
"[This part of the test output was removed since it exceeds the threshold of 1024 bytes.]" in
place of the rest. Portsmith did not recognise that sentence, compared the two kept parts, and
they were not the same.

Whether each test passed is still compared. What it printed is listed as kept only in part.
A result saved before this change reads exactly as it did.

The remote runs are played by the stand-in GitHub (standin_github.py); nothing is built.
"""

import importlib.util
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON

from mission_control_next import application as app
from mission_control_next.reports import journey_report, outcomes
from mission_control_next.workflow.guided import journey, journey_execution

REMOVED = "[This part of the test output was removed since it exceeds the threshold of 1024 bytes.]\n"


def junit(printed):
    """CTest's result file for two passing tests, each with what it printed."""
    cases = "".join(
        '<testcase name="%s" classname="%s" status="run"><system-out>%s</system-out></testcase>' % (name, name, text)
        for name, text in printed.items()
    )
    return '<testsuite name="s" tests="%d" failures="0" errors="0" disabled="0" skipped="0">%s</testsuite>' % (
        len(printed),
        cases,
    )


def stage(printed):
    return [dict(name="existing_ctest_suite", phase="check", exit_code=0, ctest_junit=junit(printed))]


class WhatCountsAsCompared(unittest.TestCase):
    def read(self, linux, windows, names=("a", "b")):
        partly = set()
        left = outcomes.case_outputs(stage(linux), outcomes.OUTPUT_RULES, partly)
        right = outcomes.case_outputs(stage(windows), outcomes.OUTPUT_RULES, partly)
        return outcomes.compare_outputs(left, right, list(names), partly)

    def test_output_cut_off_on_both_machines_is_not_compared_and_not_different(self):
        proof = self.read({"a": "one\n" + REMOVED, "b": "same\n"}, {"a": "two\n" + REMOVED, "b": "same\n"})
        self.assertEqual(proof, {"complete": True, "different": [], "missing": [], "not_kept": ["a"]})

    def test_output_cut_off_on_one_machine_only_is_not_compared_either(self):
        proof = self.read({"a": "one\n", "b": "same\n"}, {"a": "one\n" + REMOVED, "b": "same\n"})
        self.assertEqual((proof["different"], proof["not_kept"]), ([], ["a"]))

    def test_whole_outputs_that_differ_are_still_different(self):
        proof = self.read({"a": "one\n", "b": "same\n"}, {"a": "two\n", "b": "same\n"})
        self.assertEqual(proof, {"complete": True, "different": ["a"], "missing": []})

    def test_whole_outputs_that_agree_say_nothing_about_parts(self):
        proof = self.read({"a": "one\n", "b": "same\n"}, {"a": "one\n", "b": "same\n"})
        self.assertEqual(proof, {"complete": True, "different": [], "missing": []})

    def test_an_output_that_is_absent_is_still_missing_not_kept_in_part(self):
        proof = self.read({"a": "one\n"}, {"a": "one\n", "b": "x\n"})
        self.assertEqual((proof["complete"], proof["missing"]), (False, ["b"]))
        self.assertNotIn("not_kept", proof)

    def test_a_result_made_before_this_change_is_read_as_it_was_made(self):
        """Without the rules, the sentence is not looked for: the two kept parts are compared, as they were."""
        linux, windows = stage({"a": "one\n" + REMOVED}), stage({"a": "two\n" + REMOVED})
        proof = outcomes.compare_outputs(outcomes.case_outputs(linux), outcomes.case_outputs(windows), ["a"])
        self.assertEqual(proof, {"complete": True, "different": ["a"], "missing": []})

    def test_the_outcome_line_says_how_many_were_kept_only_in_part(self):
        def line(not_kept):
            proof = {"complete": True, "different": [], "missing": []}
            if not_kept:
                proof["not_kept"] = not_kept
            return journey_report.outcome(
                {"state": {"test_result": {"matched": True, "passed": True, "output_comparison": proof}}}
            )

        self.assertEqual(line([]), "Recorded baseline and target checks matched")
        self.assertEqual(
            line(["a"]),
            "Recorded baseline and target checks matched · what 1 test printed was kept only in part and not compared",
        )
        self.assertIn("what 3 tests printed", line(["a", "b", "c"]))


def chatty_tests(linux, windows):
    """CTest passes on both machines; each test's printed output is `linux` or `windows`."""
    plain = github.tests(TEST_NAMES)

    def script(argv, step, plan):
        outcome = plain(argv, step, plan)
        if getattr(outcome, "junit", None):
            text = windows if plan["platform"]["os"] == "windows" else linux
            outcome.junit = outcome.junit.replace('status="run">', 'status="run"><system-out>%s</system-out>' % text)
        return outcome

    return script


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 install/mission_control.py test`",
)
class AChattyTestInARun(unittest.TestCase):
    def setUp(self):
        one = patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        )
        one.start()
        self.addCleanup(one.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        binding = github.connect(self.workspace)
        project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", self.workspace, draft=True)
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "windows-x64", "", "codex", None, None, self.workspace
        )
        self.run_id = started["root"]["id"]
        self.client = github.StandInGitHub(self.workspace, binding, github.tests(TEST_NAMES))
        self.decide("baseline_capture", options={"inspect_only": True})

    def status(self):
        return journey.status(self.workspace, self.run_id)

    def decide(self, decision, options=None):
        value = self.status()
        return journey.decide(
            self.workspace, self.run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
        )

    def settle(self, script):
        self.client.script = script
        real = journey_execution.run

        def remote(workspace, root, value, token):
            return real(workspace, root, value, token=token, github=self.client)

        with patch.object(journey_execution, "run", remote):
            journey.schedule(self.workspace, self.run_id)
            deadline = time.monotonic() + 240
            while self.status()["active"]:
                self.assertLess(time.monotonic(), deadline, "the run did not settle")
                time.sleep(0.1)
        return self.status()

    def to_the_target(self, linux, windows):
        script = chatty_tests(linux, windows)
        value = self.settle(script)
        self.assertEqual(value["state"]["resume_stage"], "provider_selection", "the baseline passed")
        self.decide("keep_after_analysis")
        self.decide("test")
        value = self.settle(script)
        return value, next(r for r in reversed(value["executions"]) if r["document"]["label"] == "Target tests")

    def test_tests_that_pass_on_both_but_were_cut_off_differently_still_match(self):
        value, target = self.to_the_target(
            "first kilobyte on Linux\n" + REMOVED, "first kilobyte on Windows\n" + REMOVED
        )
        document = target["document"]
        self.assertTrue(document["passed"])
        self.assertTrue(document["matched"])
        self.assertEqual(document["output_comparison"]["not_kept"], TEST_NAMES)
        self.assertEqual(document["output_comparison"]["different"], [])
        self.assertEqual(document["output_comparison"]["rules"], outcomes.OUTPUT_RULES)
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertEqual(
            value["state"]["outcome"],
            "Recorded baseline and target checks matched · what %d tests printed was kept only in part and not compared"
            % len(TEST_NAMES),
        )

    def test_whole_outputs_that_differ_still_fail_the_run(self):
        value, target = self.to_the_target("computed 255\n", "computed -1\n")
        self.assertFalse(target["document"]["passed"])
        self.assertEqual(target["document"]["output_comparison"]["different"], TEST_NAMES)
        self.assertNotIn("not_kept", target["document"]["output_comparison"])
        self.assertEqual(value["state"]["stage"], "attention")

    def test_whole_outputs_that_agree_finish_as_before(self):
        value, target = self.to_the_target("same on both\n", "same on both\n")
        self.assertTrue(target["document"]["matched"])
        self.assertNotIn("not_kept", target["document"]["output_comparison"])
        self.assertEqual(value["state"]["outcome"], "Recorded baseline and target checks matched")


if __name__ == "__main__":
    unittest.main()
