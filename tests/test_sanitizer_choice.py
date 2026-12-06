"""When the sanitizer stops the baseline, the person is told so and may build again without it.

A real baseline of pugixml was stopped by the undefined-behaviour sanitizer, inside the library's
own test allocator, and Portsmith could only say "Original baseline did not pass". These self-tests
play that run with the stand-in GitHub (standin_github.py): Portsmith's own GitHub code and the real
worker are used unchanged, only the call that would reach api.github.com and the one that would
start a program are replaced. Nothing is built and no model is asked.

The run is driven the way the app drives it, through journey.schedule, so that a stopped run is
recorded exactly as it is in the app.
"""

import importlib.util
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
from test_whole_check import EXAMPLE, PERSON

from mission_control_next import application as app
from mission_control_next.baseline_creation import observations
from mission_control_next.reports.outcomes import describe
from mission_control_next.workflow.records import journal
from mission_control_next.workflow.guided import journey, journey_execution

SOURCE = Path(__file__).resolve().parents[1] / "examples/thermal-drift-cpp/CMakeLists.txt"
TEST_NAMES = re.findall(r"add_test\(NAME ([a-z_0-9]+)", SOURCE.read_text())
# What the sanitizer printed in the real pugixml run, moved to a file of this example.
UBSAN = (
    "src/delta.cpp:6:28: runtime error: constructor call on misaligned address 0x7f2b1c3ff9f8 for type "
    "'Reading', which requires 8 byte alignment\n"
    "0x7f2b1c3ff9f8: note: pointer points here\n"
    "SUMMARY: UndefinedBehaviorSanitizer: undefined-behavior src/delta.cpp:6:28 in \n"
)
FIRST_MESSAGE = UBSAN.splitlines()[0]
NEW_STATUS_KEYS = {"sanitizer_stop", "sanitizer_off"}


def stopped_by_the_sanitizer(names):
    """CTest runs, one test is stopped by the sanitizer, and CTest prints what it said."""
    plain = github.tests(names, failing=names[:1])

    def script(argv, step, plan):
        outcome = plain(argv, step, plan)
        if "--output-junit" in argv:
            outcome.stdout = UBSAN.encode() + outcome.stdout
        return outcome

    return script


class SanitizerReport(unittest.TestCase):
    """Reading the sanitizer's own words out of a stopped run."""

    def stage(self, **values):
        return dict(dict(name="existing_ctest_suite", exit_code=8, stdout="", stderr=""), **values)

    def test_the_first_runtime_error_is_quoted_with_its_file_and_line(self):
        report = observations.sanitizer_report([self.stage(stdout="1/4 Test #1: minus_one\n" + UBSAN)], ["undefined"])
        self.assertEqual(report["message"], FIRST_MESSAGE)
        self.assertEqual((report["file"], report["line"], report["column"]), ("src/delta.cpp", 6, 28))
        self.assertEqual(report["check"], "existing_ctest_suite")

    def test_the_summary_line_alone_is_enough(self):
        report = observations.sanitizer_report([self.stage(stderr=UBSAN.splitlines()[-1])], ["undefined"])
        self.assertTrue(report["message"].startswith("SUMMARY: UndefinedBehaviorSanitizer"))
        self.assertEqual((report["file"], report["line"]), ("src/delta.cpp", 6))

    def test_the_words_kept_by_ctest_in_its_junit_record_are_read(self):
        junit = '<testsuite><testcase name="a"><system-out>%s</system-out></testcase></testsuite>' % (
            UBSAN.replace("'", "&apos;")
        )
        report = observations.sanitizer_report([self.stage(ctest_junit=junit)], ["undefined"])
        self.assertEqual(report["message"], FIRST_MESSAGE)

    def test_nothing_is_named_without_a_sanitizer_a_failure_or_its_words(self):
        self.assertIsNone(observations.sanitizer_report([self.stage(stdout=UBSAN)], []), "built without it")
        self.assertIsNone(observations.sanitizer_report([self.stage(exit_code=0, stdout=UBSAN)], ["undefined"]))
        ordinary = self.stage(stdout="minus_one: expected -1, got 255\n1 tests failed out of 4\n")
        self.assertIsNone(observations.sanitizer_report([ordinary], ["undefined"]), "an ordinary test failure")


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 install/mission_control.py test`",
)
class SanitizerChoice(unittest.TestCase):
    def setUp(self):
        for one in (
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
        ):
            one.start()
            self.addCleanup(one.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        binding = github.connect(self.workspace)
        project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", self.workspace, draft=True)
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        self.run_id = started["root"]["id"]
        self.client = github.StandInGitHub(self.workspace, binding, github.tests(TEST_NAMES))
        # No model in these checks: the original run is approved for local inspection only.
        self.decide("baseline_capture", options={"inspect_only": True})

    def status(self):
        return journey.status(self.workspace, self.run_id)

    def decide(self, decision, options=None):
        value = self.status()
        return journey.decide(
            self.workspace, self.run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
        )

    def settle(self, script=None):
        """Let the app carry the run as far as it goes on its own, as journey.schedule does in the app."""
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
        self.assertEqual(self.records("repair-request"), [], "no model is asked in these checks")
        return self.status()

    def requested_sanitizers(self):
        """(phase, sanitizers) of every run sent to the stand-in GitHub, in order."""
        return [
            (request["phase"], request["capture_plan"]["runner"]["config"]["sanitizers"])
            for _, request in sorted(self.client.requests.items())
        ]

    def records(self, kind):
        root = journal.get(self.workspace, self.run_id, "journey")
        return [r for r in journey.history(self.workspace, root) if r["kind"] == kind]

    # ----- the sanitizer is named, and the choice is offered -----

    def test_a_sanitizer_stop_is_named_in_plain_words_with_its_file_and_line(self):
        value = self.settle(stopped_by_the_sanitizer(TEST_NAMES))
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "baseline_running"))
        self.assertIn("The sanitizer stopped the original tests: " + FIRST_MESSAGE, value["state"]["message"])
        self.assertIn("not an ordinary test failure", value["state"]["message"])
        self.assertNotIn("did not pass", value["state"]["message"])
        stop = value["sanitizer_stop"]
        self.assertEqual(
            (stop["file"], stop["line"], stop["column"], stop["message"]), ("src/delta.cpp", 6, 28, FIRST_MESSAGE)
        )
        # The report is kept in the saved result itself, not only worked out when the page asks.
        saved = value["executions"][-1]["document"]
        self.assertEqual(saved["sanitizers"]["report"]["message"], FIRST_MESSAGE)
        # Offered, never taken on the person's behalf: one run, no new decision.
        self.assertEqual(self.requested_sanitizers(), [("original", ["undefined"])])
        self.assertNotIn(
            "baseline_without_sanitizer", [r["document"]["decision"] for r in self.records("journey-decision")]
        )

    def test_an_ordinary_test_failure_is_not_offered_the_choice(self):
        value = self.settle(github.tests(TEST_NAMES, failing=TEST_NAMES[:1]))
        # Since 5 December 2026 an ordinary failure names the tests that failed (why_stopped.py).
        self.assertEqual(
            value["state"]["message"],
            "Original baseline did not pass. 1 of 6 tests failed on the original: %s. "
            "Review the recorded evidence before continuing." % TEST_NAMES[0],
        )
        self.assertFalse(NEW_STATUS_KEYS & set(value), "nothing about the sanitizer is added to an ordinary failure")
        self.assertNotIn("report", value["executions"][-1]["document"]["sanitizers"])
        with self.assertRaises(ValueError):
            self.decide("baseline_without_sanitizer")
        self.assertEqual(len(self.client.requests), 1, "and nothing was sent again")

    # ----- taking the choice -----

    def test_skipping_the_sanitizer_builds_both_machines_without_it_and_says_so(self):
        self.settle(stopped_by_the_sanitizer(TEST_NAMES))
        taken = self.decide("baseline_without_sanitizer")
        # The one click approves the new original run, as an original run is approved.
        self.assertEqual(taken["state"]["stage"], "baseline_running")
        decisions = [r["document"] for r in self.records("journey-decision")]
        self.assertEqual(
            [d["decision"] for d in decisions], ["baseline_capture", "baseline_without_sanitizer", "baseline_capture"]
        )
        chosen = decisions[1]
        self.assertEqual(chosen["actor"], PERSON)
        self.assertEqual(chosen["sanitizer_report"]["message"], FIRST_MESSAGE)
        self.assertTrue(decisions[2]["execution_binding"], "approved with today's GitHub selection")

        value = self.settle(github.tests(TEST_NAMES))
        self.assertEqual(value["state"]["resume_stage"], "provider_selection", "the baseline passed this time")
        self.decide("keep_after_analysis")
        self.decide("test")
        value = self.settle()
        self.assertEqual(value["state"]["stage"], "complete")

        # Both machines built the same way: with the sanitizer the first time, then without it on both.
        self.assertEqual(
            self.requested_sanitizers(),
            [("original", ["undefined"]), ("original", []), ("target-check", [])],
        )
        # The notes under Run history → Baseline say so, at whose choice, and what the sanitizer said.
        note = value["plan"]["notes"][-1]
        self.assertIn("without the sanitizer", note)
        self.assertIn("at the person's choice", note)
        self.assertIn(FIRST_MESSAGE, note)
        self.assertEqual(value["plan"]["configuration"]["sanitizers"], [])
        # And the result a report is made from says the same.
        outcome = value["recorded_outcome"]
        self.assertEqual(outcome["sanitizer"], dict(enabled=False, chosen_by=PERSON))
        self.assertIn("without the sanitizer", outcome["detail"])
        self.assertIn(FIRST_MESSAGE, outcome["detail"])
        self.assertEqual(value["sanitizer_off"]["report"]["message"], FIRST_MESSAGE)
        self.assertEqual(value["executions"][-1]["document"]["sanitizers"]["configured"], [])
        self.assertEqual(value["executions"][-1]["document"]["sanitizers"]["state"], "Not enabled")
        self.assertNotIn("sanitizer_stop", value)

    def test_the_choice_cannot_be_made_twice_or_once_the_sanitizer_is_off(self):
        self.settle(stopped_by_the_sanitizer(TEST_NAMES))
        self.decide("baseline_without_sanitizer")
        with self.assertRaises(ValueError):
            self.decide("baseline_without_sanitizer")

    def test_a_sanitizer_stop_on_the_target_is_named_but_offers_no_way_round_it(self):
        value = self.settle(github.tests(TEST_NAMES))
        self.decide("keep_after_analysis")
        self.decide("test")
        value = self.settle(stopped_by_the_sanitizer(TEST_NAMES))
        self.assertIn("The sanitizer stopped the target tests: " + FIRST_MESSAGE, value["state"]["message"])
        self.assertNotIn("sanitizer_stop", value, "on the target it is a finding about the target, not skipped")
        with self.assertRaises(ValueError):
            self.decide("baseline_without_sanitizer")

    # ----- runs that never met the choice read as before -----

    def test_a_run_that_never_met_the_sanitizer_is_unchanged(self):
        value = self.settle(github.tests(TEST_NAMES))
        self.decide("keep_after_analysis")
        self.decide("test")
        value = self.settle()
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertFalse(NEW_STATUS_KEYS & set(value))
        for record in value["executions"]:
            self.assertEqual(set(record["document"]["sanitizers"]), {"configured", "state"})
        self.assertEqual(len(self.records("journey-plan")), 1, "the plan was never saved again")
        self.assertNotIn("sanitizer", " ".join(value["plan"].get("notes", [])))
        # The recorded outcome is exactly what the report module makes of the saved results.
        root = value["root"]["document"]
        self.assertEqual(
            value["recorded_outcome"],
            describe(
                root,
                value["plan"]["original"],
                value["candidate_revision"],
                [r["document"] for r in value["executions"]],
                None,
                value["target_decision"],
                False,
            ),
        )
        known = {
            "I inspected the source. Choose how to use its baseline plan.",
            "Original run approved. Requesting the linux-x64 runner.",
            "Original baseline recorded. Analyzing the source.",
        }
        said = {e["document"]["message"] for e in value["events"]}
        self.assertTrue(known <= said)
        self.assertFalse([m for m in said if "anitizer" in m])

    def test_a_run_saved_before_this_change_opens_and_reads_as_it_did(self):
        """A baseline the sanitizer stopped, saved by the earlier version: no report in its result."""
        from mission_control_next.workflow.guided import why_stopped

        # As the earlier version saved it: no report in the result, and no word of which tests failed.
        with (
            patch.object(observations, "sanitizer_report", lambda stages, configured: None),
            patch.object(why_stopped, "of_the_original", return_value=None),
        ):
            before = self.settle(stopped_by_the_sanitizer(TEST_NAMES))
        self.assertNotIn("report", before["executions"][-1]["document"]["sanitizers"])
        value = self.status()
        self.assertEqual(
            value["state"]["message"], "Original baseline did not pass. Review the recorded evidence before continuing."
        )
        self.assertFalse(NEW_STATUS_KEYS & set(value), "it is not offered a choice it was never shown")
        with self.assertRaises(ValueError):
            self.decide("baseline_without_sanitizer")


if __name__ == "__main__":
    unittest.main()
