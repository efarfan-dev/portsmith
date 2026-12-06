"""A check may go on without a test its plan names and the original machine does not have.

optional-lite and span-lite build one more test where the compiler is Microsoft's or reads as it does:
test-cpplatest. A plan for a Windows target names it. The original, on Linux, has no such test. On
5 December 2026 each of those checks stopped at its original run:

    Original baseline did not pass. The plan names test-cpplatest, and CTest on the original has no test of
    that name. The 4 it has all passed.

and could go no further, although nothing was wrong with the four tests Linux has.

A person may now go on without such a test. The plan then names the tests both machines can have, the
original is run again, and the result says which tests were left out and who chose that.

These self-tests hold the offer to that case and try to get it made for more: a test that failed, a test
the plan lacks, every test missing, a check that stopped before the offer existed, a run that is no longer
the latest. They also try to finish a check without its result saying what was left out.

The runs are played by the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
import test_sanitizer_choice as original_run
from test_helper_v19 import library, packed
from test_whole_check import PERSON

from mission_control_next import application as app
from mission_control_next.workflow.guided import journey, why_stopped
from mission_control_next.workflow.records import journal

TESTS = ["t%02d" % n for n in range(1, 6)]
STOPPED = (
    "Original baseline did not pass. The plan names {tests}, and CTest on the original has no test of that "
    "name. The {count} it has all passed. Review the recorded evidence before continuing."
)
CHOICE = " You can go on without {them}; the result will say so."
LEFT_OUT = (
    "1 of the project's tests is not among the checks, at the person's choice: t05. The original (Linux x86-64) "
    "has no test of that name, so there was nothing to compare, and it was not run on the target either."
)


def machines(linux, windows=TESTS, failing=(), unplanned=()):
    """Each machine has these tests of the project. CTest lists and runs those of them that the plan names,
    as the real one does when it is given the names; `unplanned` are listed whatever the plan names."""

    def script(argv, step, plan):
        have = windows if plan["platform"]["os"] == "windows" else linux
        wanted = argv[argv.index("-R") + 1] if "-R" in argv else None
        names = [name for name in have if wanted is None or re.fullmatch(wanted, name) or name in unplanned]
        return github.tests(names, failing)(argv, step, plan)

    return script


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class GoingOnWithoutThem(unittest.TestCase):
    """A library checked through its own tests from Linux x64 to Windows x64, each test named in the plan."""

    status = original_run.SanitizerChoice.status
    decide = original_run.SanitizerChoice.decide
    settle = original_run.SanitizerChoice.settle
    records = original_run.SanitizerChoice.records

    def setUp(self):
        binding = patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        )
        binding.start()
        self.addCleanup(binding.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        connected = github.connect(self.workspace)
        project = app.import_submission(
            "library.zip", packed(library(len(TESTS) + 1)), "Library", self.workspace, draft=True
        )
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "windows-x64", "", "codex", None, None, self.workspace
        )
        self.run_id = started["root"]["id"]
        self.client = github.StandInGitHub(self.workspace, connected, machines(TESTS))
        # A plan that leaves one of the project's tests out names the ones it keeps.
        value = self.decide("baseline_delete", options={"id": "ctest:t06"})
        self.assertEqual(value["plan"]["checks"][0]["command"], ["{ctest}", *TESTS])
        self.decide("baseline_capture", options={"inspect_only": True})

    def named(self, value=None):
        return (value or self.status())["plan"]["checks"][0]["command"][1:]

    def sent(self):
        """(phase, the tests named) of every run sent to the stand-in GitHub, in order."""
        return [
            (request["phase"], request["capture_plan"]["checks"][0]["command"][1:])
            for _, request in sorted(self.client.requests.items())
        ]

    def original(self, value):
        return next(r for r in reversed(value["executions"]) if r["document"]["label"] == "Original baseline")

    def to_the_end(self):
        self.settle()
        self.decide("keep_after_analysis")
        self.decide("test")
        return self.settle()

    # ---- the offer ----

    def test_the_check_stops_says_why_and_offers_to_go_on(self):
        value = self.settle(machines(TESTS[:-1]))
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "baseline_running"))
        self.assertEqual(value["state"]["message"], STOPPED.format(tests="t05", count=4) + CHOICE.format(them="it"))
        self.assertEqual(value["tests_not_there"], dict(record=self.original(value)["id"], tests=["t05"]))
        self.assertNotIn("tests_left_out", value)
        self.assertEqual(self.named(value), TESTS, "the plan is as it was until a person chooses")

    def test_going_on_names_the_other_tests_and_runs_the_original_again(self):
        self.settle(machines(TESTS[:-1]))
        value = self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(value), TESTS[:-1])
        self.assertIn(LEFT_OUT, value["plan"]["notes"])
        self.assertEqual(value["state"]["stage"], "baseline_running", "the original is run again, by that one choice")
        self.assertNotIn("tests_not_there", value)
        self.assertEqual(value["tests_left_out"]["tests"], ["t05"])
        self.assertEqual(value["tests_left_out"]["actor"], PERSON)
        value = self.settle()
        self.assertTrue(self.original(value)["document"]["passed"])
        self.assertEqual(self.sent(), [("original", TESTS), ("original", TESTS[:-1])])
        chosen = self.records("journey-decision")
        kept = next(r["document"] for r in chosen if r["document"]["decision"] == "baseline_without_missing_tests")
        self.assertEqual(kept["tests_not_there"]["tests"], ["t05"])
        self.assertEqual(kept["actor"], PERSON)

    def test_the_check_finishes_and_its_result_says_what_was_left_out(self):
        self.settle(machines(TESTS[:-1]))
        self.decide("baseline_without_missing_tests")
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(self.sent()[-1], ("target-check", TESTS[:-1]), "the test was not run on the target either")
        outcome = done["recorded_outcome"]
        self.assertIn(LEFT_OUT, outcome["detail"])
        self.assertEqual(outcome["tests_left_out"], dict(tests=["t05"], chosen_by=PERSON))
        self.assertEqual(self.status()["recorded_outcome"], outcome, "read again, it says the same")
        target = next(r for r in reversed(done["executions"]) if r["document"]["label"] == "Target tests")
        self.assertEqual(target["document"]["suites"]["existing_ctest_suite"]["names"], TESTS[:-1])

    def test_two_tests_are_left_out_together(self):
        value = self.settle(machines(TESTS[:-2]))
        self.assertEqual(
            value["state"]["message"], STOPPED.format(tests="t04, t05", count=3) + CHOICE.format(them="them")
        )
        self.assertEqual(value["tests_not_there"]["tests"], ["t04", "t05"])
        value = self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(value), TESTS[:-2])
        self.assertIn(
            "2 of the project's tests are not among the checks, at the person's choice: t04, t05. The original "
            "(Linux x86-64) has no test of that name, so there was nothing to compare, and they were not run on the "
            "target either.",
            value["plan"]["notes"],
        )

    # ---- and nothing wider ----

    def test_no_offer_when_a_test_the_original_has_failed(self):
        value = self.settle(machines(TESTS[:-1], failing=["t02"]))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("tests_not_there", value)
        self.assertNotIn("You can go on", value["state"]["message"])
        with self.assertRaisesRegex(ValueError, "Only tests the plan names and the original does not have"):
            self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(), TESTS)

    def test_no_offer_when_the_original_has_a_test_the_plan_lacks(self):
        value = self.settle(machines([*TESTS[:-1], "t99"], unplanned=["t99"]))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("tests_not_there", value)
        self.assertNotIn("You can go on", value["state"]["message"])

    def test_no_offer_when_the_original_has_none_of_the_planned_tests(self):
        value = self.settle(machines([]))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("tests_not_there", value)
        self.assertNotIn("You can go on", value["state"]["message"])

    def test_no_offer_when_the_original_passed_or_the_build_failed(self):
        value = self.settle()
        self.assertNotIn("tests_not_there", value)
        with self.assertRaisesRegex(ValueError, "does not match the current decision|Only tests the plan names"):
            self.decide("baseline_without_missing_tests")

    def test_a_test_only_the_target_lacks_is_not_offered(self):
        """That is a difference between the machines, which is what a check is for."""
        self.client.script = machines(TESTS, TESTS[:-1])
        value = self.to_the_end()
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertIn("CTest on the target has no test of that name", value["state"]["message"])
        self.assertNotIn("tests_not_there", value)
        with self.assertRaisesRegex(ValueError, "Only tests the plan names and the original does not have"):
            self.decide("baseline_without_missing_tests")

    def test_it_takes_no_reason_and_no_options(self):
        self.settle(machines(TESTS[:-1]))
        value = self.status()
        for more in (dict(feedback="because"), dict(options={"tests": ["t01"]}), dict(options={"id": "ctest:t01"})):
            with self.subTest(more), self.assertRaisesRegex(ValueError, "Only tests the plan names"):
                journey.decide(
                    self.workspace,
                    self.run_id,
                    value["decision_hash"],
                    "baseline_without_missing_tests",
                    PERSON,
                    defer=True,
                    **more,
                )
        self.assertEqual(self.named(), TESTS)

    def test_a_check_that_stopped_before_this_reads_as_it_did_and_is_offered_nothing(self):
        """The offer is made where the state that stopped the check recorded it, and nowhere else."""
        with patch.object(journey, "_tests_the_original_lacks", return_value={}):
            value = self.settle(machines(TESTS[:-1]))
        self.assertEqual(value["state"]["message"], STOPPED.format(tests="t05", count=4))
        self.assertNotIn("tests_not_there", value)
        self.assertNotIn("tests_not_there", value["state"])
        with self.assertRaisesRegex(ValueError, "Only tests the plan names"):
            self.decide("baseline_without_missing_tests")

    def test_only_the_state_that_stopped_the_check_keeps_the_offer(self):
        self.settle(machines(TESTS[:-1]))
        root = journal.get(self.workspace, self.run_id, "journey")
        states = [r["document"] for r in journey.history(self.workspace, root) if r["kind"] == "journey-state"]
        keeping = [s for s in states if "tests_not_there" in s]
        self.assertEqual(len(keeping), 1)
        self.assertEqual(keeping[0]["stage"], "attention")


class WhatMayBeLeftOut(unittest.TestCase):
    """The pieces by themselves, with records made by hand."""

    PLAN = dict(own_tests_only=True, checks=[dict(name="existing_ctest_suite", command=["{ctest}", *TESTS])])
    ROOT = {"id": "run", "document": {}}

    def stopped(self, **state):
        return dict(
            dict(stage="attention", resume_stage="baseline_running", tests_not_there=dict(record="r1", tests=["t05"])),
            **state,
        )

    def runs(self, passed=False, identifier="r1", label="Original baseline"):
        return [dict(id=identifier, document=dict(label=label, passed=passed))]

    def offer(self, state=None, runs=None, plan=None, root=None):
        return journey._tests_not_there_offer(
            root or self.ROOT,
            self.stopped() if state is None else state,
            self.runs() if runs is None else runs,
            plan or self.PLAN,
        )

    def test_the_offer_as_recorded(self):
        self.assertEqual(self.offer(), dict(record="r1", tests=["t05"]))

    def test_no_offer_once_anything_about_it_no_longer_holds(self):
        fewer = dict(self.PLAN, checks=[dict(name="existing_ctest_suite", command=["{ctest}", *TESTS[:-1]])])
        only = dict(self.PLAN, checks=[dict(name="existing_ctest_suite", command=["{ctest}", "t05"])])
        for label, given in {
            "the check is not waiting": dict(state=self.stopped(stage="baseline")),
            "it waits at another step": dict(state=self.stopped(resume_stage="testing")),
            "the state recorded nothing": dict(state=dict(stage="attention", resume_stage="baseline_running")),
            "what it recorded is not a record": dict(state=self.stopped(tests_not_there=["t05"])),
            "its tests are not a list": dict(state=self.stopped(tests_not_there=dict(record="r1", tests="t05"))),
            "it names no test": dict(state=self.stopped(tests_not_there=dict(record="r1", tests=[]))),
            "a later original run": dict(runs=[*self.runs(), *self.runs(identifier="r2")]),
            "the original passed since": dict(runs=self.runs(passed=True)),
            "no original run": dict(runs=self.runs(label="Target tests")),
            "the plan no longer names the test": dict(plan=fewer),
            "the plan would have no test left": dict(plan=only),
            "a check shared with a model comparison": dict(root={"id": "run", "document": {"comparison_parent": "p"}}),
        }.items():
            with self.subTest(label):
                self.assertIsNone(self.offer(**given))

    def result(self, statuses, listed=None, **more):
        """A failed original run as the app keeps it: the tests CTest listed, and how each ended."""
        listed = list(statuses) if listed is None else listed
        cases = "".join(
            '<testcase name="%s" status="%s">%s</testcase>'
            % (name, "run" if status != "not run" else "notrun", "<failure/>" if status == "failed" else "")
            for name, status in statuses.items()
        )
        junit = '<testsuite tests="%d">%s</testsuite>' % (len(statuses), cases)
        return dict(
            dict(
                passed=False,
                plan_id="plan",
                suites={"existing_ctest_suite": dict(names=listed)},
                stages=[dict(name="existing_ctest_suite", phase="check", ctest_junit=junit, stdout="")],
            ),
            **more,
        )

    def lacking(self, result, plan=None, root=None):
        saved = [{"id": "r1", "document": {"plan_id": "plan"}}]
        with patch.object(journey, "_saved", return_value=saved):
            return journey._tests_the_original_lacks(Path("."), root or self.ROOT, result, plan or self.PLAN)

    def test_what_a_stopped_state_records(self):
        passed = {name: "passed" for name in TESTS[:-1]}
        self.assertEqual(why_stopped.tests_the_machine_lacks(self.result(passed), self.PLAN["checks"]), ["t05"])
        self.assertEqual(self.lacking(self.result(passed)), dict(tests_not_there=dict(record="r1", tests=["t05"])))

    def test_it_records_nothing_for_any_other_failed_run(self):
        passed = {name: "passed" for name in TESTS[:-1]}
        for label, given in {
            "a test failed": dict(result=self.result(dict(passed, t02="failed"))),
            "a test did not run": dict(result=self.result(dict(passed, t02="not run"))),
            "the results do not cover the tests listed": dict(result=self.result(passed, listed=TESTS[:-2])),
            "a test the plan lacks is listed": dict(result=self.result(dict(passed, t99="passed"))),
            "every planned test is there": dict(result=self.result({name: "passed" for name in TESTS})),
            "no test is listed": dict(result=self.result({})),
            "the run passed": dict(result=self.result(passed, passed=True)),
            "the run's results could not be kept": dict(result=self.result(passed, evidence_failure={"message": "x"})),
            "other tests ran than the reviewed ones": dict(result=self.result(passed, membership_error="x")),
            "a plan that is not a library's own tests": dict(
                result=self.result(passed), plan=dict(self.PLAN, own_tests_only=False)
            ),
            "a check shared with a model comparison": dict(
                result=self.result(passed), root={"id": "run", "document": {"comparison_parent": "p"}}
            ),
            "only one test is planned and it is missing": dict(
                result=self.result({"t01": "passed"}),
                plan=dict(self.PLAN, checks=[dict(name="existing_ctest_suite", command=["{ctest}", "t05"])]),
            ),
        }.items():
            with self.subTest(label):
                self.assertEqual(self.lacking(**given), {})

    def test_the_sanitizers_report_comes_first(self):
        passed = {name: "passed" for name in TESTS[:-1]}
        with patch.object(journey, "sanitizer_stopped", return_value="The sanitizer stopped the original tests"):
            self.assertEqual(self.lacking(self.result(passed)), {})

    def test_the_words_for_one_test_and_for_more(self):
        self.assertEqual(journey.tests_left_out_words(["t05"], "linux-x64"), LEFT_OUT)
        self.assertIn("2 of the project's tests are not among", journey.tests_left_out_words(["a", "b"], "linux-arm64"))
        self.assertIn("they were not run on the target either", journey.tests_left_out_words(["a", "b"], "linux-arm64"))
        self.assertIn("(Linux ARM64)", journey.tests_left_out_words(["a", "b"], "linux-arm64"))


if __name__ == "__main__":
    unittest.main()
