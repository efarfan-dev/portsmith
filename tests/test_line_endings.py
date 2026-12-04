"""When the only difference between two outputs is how their lines end, the run says exactly that.

A real check of a program that prints "hello", from Linux to Windows, found "hello\\n" on Linux and
"hello\\r\\n" on Windows: Windows adds a carriage return to every line a program prints in text
mode. Portsmith compares outputs exactly and reports the check as different. That stays the
verdict. What changes is that the run now says why, for the check concerned, instead of an
unexplained "different".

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
from mission_control_next.workflow.records import journal
from mission_control_next.workflow.guided import journey, journey_execution


def program_row(expected, actual):
    """One compared program check, as the comparison records it."""
    fields = {k: actual[k] == expected[k] for k in ("stdout", "stderr", "exit_code")}
    return dict(
        name="input_1",
        matched=all(fields.values()),
        fields=fields,
        expected=expected,
        actual=dict(actual, reason=None, child_reaped=True),
    )


def output(stdout, stderr="", exit_code=0):
    return dict(stdout=stdout, stderr=stderr, exit_code=exit_code)


class OnlyLineEndings(unittest.TestCase):
    """Which compared checks differ in their line endings and in nothing else."""

    def check(self, expected, actual, different=("input_1",)):
        target = dict(
            comparison=dict(checks=[program_row(expected, actual)], matched=False),
            output_comparison=dict(different=list(different), missing=[], complete=True),
        )
        return journey.line_ending_checks(target)

    def test_hello_from_linux_and_from_windows(self):
        self.assertEqual(self.check(output("hello\n"), output("hello\r\n")), ["input_1"])

    def test_every_line_and_the_error_output_too(self):
        self.assertEqual(
            self.check(output("a\nb\n", "warn\n"), output("a\r\nb\r\n", "warn\r\n")),
            ["input_1"],
        )

    def test_any_other_difference_is_not_only_line_endings(self):
        self.assertEqual(self.check(output("hello\n"), output("hullo\r\n")), [], "different text")
        self.assertEqual(self.check(output("hello\n"), output("hello\r\n", exit_code=1)), [], "different exit")
        self.assertEqual(self.check(output("hello\n"), output("hello\n\n")), [], "an extra line")
        self.assertEqual(self.check(output("hello\n"), output("hello\r\r\n")), [], "a stray carriage return")
        self.assertEqual(self.check(output("hello\n"), output("hello\n")), [], "no difference at all")
        self.assertEqual(self.check(output("hello\r\n"), output("hello\n")), ["input_1"], "the other way round")

    def test_a_run_without_a_comparison_has_nothing_to_explain(self):
        self.assertEqual(journey.line_ending_checks(dict(comparison=None, output_comparison=None)), [])


def hello_program(original, target):
    """CTest passes on both machines; the program checks print `original` on Linux, `target` on Windows."""
    plain = github.tests(TEST_NAMES)

    def script(argv, step, plan):
        if step["phase"] == "check" and step["name"].startswith("input_"):
            text = target if plan["platform"]["os"] == "windows" else original
            return github.Outcome(stdout=text.encode())
        return plain(argv, step, plan)

    return script


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 install/mission_control.py test`",
)
class LineEndingsInARun(unittest.TestCase):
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
        # One input check that runs the program itself, the kind of check a "hello" program has.
        self.decide("baseline_generate", options={})
        self.decide("baseline_capture", options={"inspect_only": True})

    def status(self):
        return journey.status(self.workspace, self.run_id)

    def decide(self, decision, options=None):
        value = self.status()
        return journey.decide(
            self.workspace, self.run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
        )

    def settle(self, script=None):
        if script:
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

    def to_the_target(self, original, target):
        script = hello_program(original, target)
        value = self.settle(script)
        self.assertEqual(value["state"]["resume_stage"], "provider_selection", "the baseline passed")
        self.decide("keep_after_analysis")
        self.decide("test")
        return self.settle(script)

    def target_record(self, value):
        return next(r for r in reversed(value["executions"]) if r["document"]["label"] == "Target tests")

    def test_hello_from_linux_to_windows_is_said_to_differ_only_in_line_endings(self):
        value = self.to_the_target("hello\n", "hello\r\n")
        target = self.target_record(value)
        self.assertFalse(target["document"]["passed"], "the exact comparison still decides the result")
        self.assertEqual(value["line_endings"], {target["id"]: ["input_1"]})
        self.assertEqual(
            value["state"]["message"],
            "The target's output differed from the original only in line endings (\\r\\n against \\n), "
            "in input_1. Accept this difference if it is the one you expect. Connect a provider for a repair "
            "proposal or keep this source.",
        )

    def test_a_real_difference_is_not_called_a_line_ending(self):
        value = self.to_the_target("hello\n", "hullo\r\n")
        self.assertNotIn("line_endings", value)
        self.assertEqual(
            value["state"]["message"],
            "The target failed. Connect a provider for a repair proposal or keep this source.",
        )

    def test_the_same_output_on_both_machines_is_unchanged(self):
        value = self.to_the_target("hello\n", "hello\n")
        self.assertTrue(self.target_record(value)["document"]["passed"])
        self.assertNotIn("line_endings", value)
        root = journal.get(self.workspace, self.run_id, "journey")
        for record in journey.history(self.workspace, root):
            self.assertNotIn("line_endings", record["document"])

    def test_the_report_explains_the_difference_once_the_check_is_finished(self):
        value = self.to_the_target("hello\n", "hello\r\n")
        self.decide("download_available")
        value = self.settle()
        self.assertIn(value["state"]["stage"], ("complete", "packaging"))
        self.assertIn(
            "Only the line endings differ (\\r\\n against \\n) in input_1", value["recorded_outcome"]["detail"]
        )
        self.assertIn("input_1", value["recorded_outcome"]["detail"])


if __name__ == "__main__":
    unittest.main()
