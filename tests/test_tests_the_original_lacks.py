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
            project["project"]["id"],
            "linux-x64",
            getattr(self, "TARGET", "windows-x64"),
            "",
            "codex",
            None,
            None,
            self.workspace,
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


ON_TARGET = "The plan names {tests}, and CTest on the target has no test of that name. The {count} it has all passed."
TARGET_CHOICE = (
    " You can go on without {them}: the original is then tested again without {them}, and the result will say so."
    " Or connect a provider for a repair proposal, or keep this source."
)
NOT_ON_WINDOWS = (
    "1 of the project's tests is not among the checks, at the person's choice: {test}. The target (Windows x64) has "
    "no test of that name, so there was nothing to compare, and the original was tested again without it."
)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class TheTargetLacksATest(unittest.TestCase):
    """As optional-lite on real machines (6 December 2026): Windows has no test-cpp11, and Linux has no
    test-cpplatest. Each system has a test the other lacks, by the project's own build files."""

    status = GoingOnWithoutThem.status
    decide = GoingOnWithoutThem.decide
    settle = GoingOnWithoutThem.settle
    records = GoingOnWithoutThem.records
    setUp = GoingOnWithoutThem.setUp
    named = GoingOnWithoutThem.named
    sent = GoingOnWithoutThem.sent
    original = GoingOnWithoutThem.original
    to_the_end = GoingOnWithoutThem.to_the_end

    def target(self, value):
        return next(r for r in reversed(value["executions"]) if r["document"]["label"] == "Target tests")

    def test_the_check_stops_at_the_target_says_why_and_offers_to_go_on(self):
        self.client.script = machines(TESTS, TESTS[:-1])
        value = self.to_the_end()
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "provider_selection"))
        self.assertEqual(
            value["state"]["message"], ON_TARGET.format(tests="t05", count=4) + TARGET_CHOICE.format(them="it")
        )
        self.assertEqual(value["tests_not_there"], dict(record=self.target(value)["id"], tests=["t05"], where="target"))
        self.assertNotIn("acceptable_difference", value)
        self.assertEqual(self.named(value), TESTS, "the plan is as it was until a person chooses")

    def test_going_on_tests_the_original_again_and_then_the_target_and_the_result_says_so(self):
        self.client.script = machines(TESTS, TESTS[:-1])
        self.to_the_end()
        value = self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(value), TESTS[:-1])
        self.assertIn(NOT_ON_WINDOWS.format(test="t05"), value["plan"]["notes"])
        self.assertEqual(value["state"]["stage"], "baseline_running", "the original is tested again first")
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(
            self.sent(),
            [("original", TESTS), ("target-check", TESTS), ("original", TESTS[:-1]), ("target-check", TESTS[:-1])],
        )
        outcome = done["recorded_outcome"]
        self.assertIn(NOT_ON_WINDOWS.format(test="t05"), outcome["detail"])
        self.assertEqual(outcome["tests_left_out"], dict(tests=["t05"], chosen_by=PERSON))
        self.assertEqual(done["tests_left_out"]["choices"], [dict(tests=["t05"], where="target")])
        self.assertEqual(self.target(done)["document"]["suites"]["existing_ctest_suite"]["names"], TESTS[:-1])
        self.assertEqual(self.original(done)["document"]["suites"]["existing_ctest_suite"]["names"], TESTS[:-1])

    def test_as_optional_lite_each_system_lacks_a_test_and_the_check_finishes_with_those_both_have(self):
        on_linux = [name for name in TESTS if name != "t05"]
        on_windows = [name for name in TESTS if name != "t02"]
        value = self.settle(machines(on_linux, on_windows))
        self.assertEqual(value["tests_not_there"]["tests"], ["t05"])
        self.decide("baseline_without_missing_tests")
        value = self.to_the_end()
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual(value["tests_not_there"], dict(record=self.target(value)["id"], tests=["t02"], where="target"))
        self.decide("baseline_without_missing_tests")
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        both = ["t01", "t03", "t04"]
        self.assertEqual(self.named(done), both)
        self.assertEqual([names for _, names in self.sent()], [TESTS, on_linux, on_linux, both, both])
        self.assertIn(LEFT_OUT, done["recorded_outcome"]["detail"])
        self.assertIn(NOT_ON_WINDOWS.format(test="t02"), done["recorded_outcome"]["detail"])
        self.assertEqual(done["recorded_outcome"]["tests_left_out"]["tests"], ["t05", "t02"])
        self.assertEqual(done["tests_left_out"]["choices"], [dict(tests=["t05"]), dict(tests=["t02"], where="target")])

    def test_two_people_who_each_left_a_test_out_are_both_named(self):
        """As span-lite on real machines: one person pressed the button in the page, another answered the
        second stop. The result named only the second."""
        on_linux = [name for name in TESTS if name != "t05"]
        on_windows = [name for name in TESTS if name != "t02"]
        self.settle(machines(on_linux, on_windows))
        value = self.status()
        journey.decide(
            self.workspace, self.run_id, value["decision_hash"], "baseline_without_missing_tests", "Ada", defer=True
        )
        self.to_the_end()
        self.decide("baseline_without_missing_tests")
        done = self.to_the_end()
        self.assertEqual(
            done["recorded_outcome"]["tests_left_out"], dict(tests=["t05", "t02"], chosen_by="Ada and " + PERSON)
        )
        again = self.status()
        self.assertEqual(again["tests_left_out"]["actor"], "Ada and " + PERSON)

    def test_a_bare_record_of_a_run_is_read_without_complaint(self):
        """Some self-tests, and perhaps a caller one day, hand over a run that names no check at all."""
        self.assertEqual(journey._tests_the_target_lacks(Path("."), {"id": "run"}, dict(passed=False), None), {})

    def test_no_offer_at_the_target_for_anything_else(self):
        for label, script in {
            "a test the target has failed": machines(TESTS, TESTS[:-1], failing=["t02"]),
            "the target lists a test the plan lacks": machines(TESTS, [*TESTS[:-1], "t99"], unplanned=["t99"]),
            "every test is there and one fails": machines(TESTS, TESTS, failing=["t03"]),
        }.items():
            with self.subTest(label):
                self.setUp()
                self.client.script = script
                # A test that fails on both machines stops the check at its original run: fail on Windows only.
                self.client.script = only_on_windows(script)
                value = self.to_the_end()
                self.assertEqual(value["state"]["stage"], "attention")
                self.assertNotIn("tests_not_there", value)
                self.assertNotIn("You can go on", value["state"]["message"])
                with self.assertRaisesRegex(ValueError, "Only tests the plan names"):
                    self.decide("baseline_without_missing_tests")

    def test_a_check_that_stopped_at_its_target_before_this_reads_as_it_did(self):
        self.client.script = machines(TESTS, TESTS[:-1])
        with patch.object(journey, "_tests_the_target_lacks", return_value={}):
            value = self.to_the_end()
        self.assertEqual(
            value["state"]["message"],
            ON_TARGET.format(tests="t05", count=4) + " Connect a provider for a repair proposal or keep this source.",
        )
        self.assertNotIn("tests_not_there", value)
        with self.assertRaisesRegex(ValueError, "Only tests the plan names"):
            self.decide("baseline_without_missing_tests")


def only_on_windows(script):
    """`script` for the target, and a machine with every test passing for the original."""
    passing = machines(TESTS)

    def played(argv, step, plan):
        return (script if plan["platform"]["os"] == "windows" else passing)(argv, step, plan)

    return played


NOT_STARTED = (
    '<testcase name="%s" classname="%s" status="notrun"><skipped message="Unable to find executable"/>'
    "<system-out>Unable to find executable: %s</system-out></testcase>"
)
NEEDS_VALGRIND = (
    "Original baseline did not pass. 2 of 5 tests did not run on the original: t04, t05. CTest could not find the "
    "program “valgrind”. Review the recorded evidence before continuing."
)
WITHOUT_VALGRIND = (
    "2 of the project's tests are not among the checks, at the person's choice: t04, t05. They need the program "
    "valgrind, which the original (Linux x86-64) does not have, so they could not run there, and they were not run "
    "on the target either."
)


def needs(programs, failing=()):
    """As xml.c on our machines: every machine has every test, and CTest on Linux cannot start the tests named
    in `programs`, because it finds no such program (each test's own). Written the way CTest writes it."""
    every = machines(TESTS, failing=failing)

    def script(argv, step, plan):
        outcome = every(argv, step, plan)
        if getattr(outcome, "junit", None) and plan["platform"]["os"] != "windows":
            for name, program in programs.items():
                ran = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
                if ran in outcome.junit:
                    outcome.junit = outcome.junit.replace(ran, NOT_STARTED % (name, name, program))
                    outcome.stdout = (
                        b"Could not find executable " + program.encode() + b"\nLooked in the following places:\n"
                    )
                    outcome.exit_code = 8
        return outcome

    return script


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class TestsThatNeedAProgramTheOriginalLacks(unittest.TestCase):
    """As xml.c: two of the project's tests are started with valgrind, which the build machines do not have."""

    status = GoingOnWithoutThem.status
    decide = GoingOnWithoutThem.decide
    settle = GoingOnWithoutThem.settle
    records = GoingOnWithoutThem.records
    setUp = GoingOnWithoutThem.setUp
    named = GoingOnWithoutThem.named
    sent = GoingOnWithoutThem.sent
    original = GoingOnWithoutThem.original
    to_the_end = GoingOnWithoutThem.to_the_end
    VALGRIND = {"t04": "valgrind", "t05": "valgrind"}

    def test_the_check_stops_says_why_and_offers_to_go_on(self):
        value = self.settle(needs(self.VALGRIND))
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "baseline_running"))
        self.assertEqual(value["state"]["message"], NEEDS_VALGRIND + CHOICE.format(them="them"))
        self.assertEqual(
            value["tests_not_there"], dict(record=self.original(value)["id"], tests=["t04", "t05"], program="valgrind")
        )

    def test_going_on_leaves_them_out_and_the_result_says_which_program_they_needed(self):
        self.settle(needs(self.VALGRIND))
        value = self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(value), TESTS[:3])
        self.assertIn(WITHOUT_VALGRIND, value["plan"]["notes"])
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(self.sent(), [("original", TESTS), ("original", TESTS[:3]), ("target-check", TESTS[:3])])
        outcome = done["recorded_outcome"]
        self.assertIn(WITHOUT_VALGRIND, outcome["detail"])
        self.assertEqual(outcome["tests_left_out"], dict(tests=["t04", "t05"], chosen_by=PERSON))
        self.assertEqual(done["tests_left_out"]["choices"], [dict(tests=["t04", "t05"], program="valgrind")])

    def test_one_test_is_worded_as_one(self):
        value = self.settle(needs({"t05": "valgrind"}))
        self.assertTrue(value["state"]["message"].endswith(CHOICE.format(them="it")))
        value = self.decide("baseline_without_missing_tests")
        self.assertIn(
            "1 of the project's tests is not among the checks, at the person's choice: t05. It needs the program "
            "valgrind, which the original (Linux x86-64) does not have, so it could not run there, and it was not run "
            "on the target either.",
            value["plan"]["notes"],
        )

    def test_no_offer_for_anything_else_that_did_not_run(self):
        for label, script in {
            "another test failed": needs(self.VALGRIND, failing=["t02"]),
            "two programs are missing": needs({"t04": "valgrind", "t05": "gdb"}),
            "a program by its full name": needs({"t05": "/tmp/mission-control-project/build/tests/t05"}),
            "a program in a folder": needs({"t05": "tools/checker"}),
            "every test needs it": needs({name: "valgrind" for name in TESTS}),
        }.items():
            with self.subTest(label):
                self.setUp()
                value = self.settle(script)
                self.assertEqual(value["state"]["stage"], "attention")
                self.assertNotIn("tests_not_there", value)
                self.assertNotIn("You can go on", value["state"]["message"])
                with self.assertRaisesRegex(ValueError, "Only tests the plan names"):
                    self.decide("baseline_without_missing_tests")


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

    def started(self, statuses, programs, **more):
        """A failed original run in which CTest could not start the tests in `programs`."""
        result = self.result(statuses, **more)
        junit = result["stages"][0]["ctest_junit"]
        for name, program in programs.items():
            plain = '<testcase name="%s" status="notrun"></testcase>' % name
            assert plain in junit, junit
            junit = junit.replace(plain, NOT_STARTED % (name, name, program))
        result["stages"][0]["ctest_junit"] = junit
        return result

    def test_tests_whose_program_is_missing(self):
        statuses = dict({name: "passed" for name in TESTS[:-2]}, t04="not run", t05="not run")
        valgrind = {"t04": "valgrind", "t05": "valgrind"}
        result = self.started(statuses, valgrind)
        self.assertEqual(
            why_stopped.tests_whose_program_is_missing(result, self.PLAN["checks"]), (["t04", "t05"], "valgrind")
        )
        self.assertEqual(
            self.lacking(result), dict(tests_not_there=dict(record="r1", tests=["t04", "t05"], program="valgrind"))
        )
        whole_suite = dict(self.PLAN, checks=[dict(name="existing_ctest_suite", command=["{ctest}"])])
        self.assertEqual(
            why_stopped.tests_whose_program_is_missing(result, whole_suite["checks"]),
            (["t04", "t05"], "valgrind"),
            "a plan that runs the whole suite names no test, and is read the same",
        )

    def test_nothing_for_any_other_test_that_did_not_run(self):
        statuses = dict({name: "passed" for name in TESTS[:-2]}, t04="not run", t05="not run")
        valgrind = {"t04": "valgrind", "t05": "valgrind"}
        junit = self.started(statuses, valgrind)["stages"][0]["ctest_junit"]

        def altered(old, new):
            result = self.started(statuses, valgrind)
            assert old in junit
            result["stages"][0]["ctest_junit"] = junit.replace(old, new)
            return result

        for label, given in {
            "one of them gives no reason": dict(result=self.started(statuses, {"t04": "valgrind"})),
            "they need different programs": dict(result=self.started(statuses, {"t04": "valgrind", "t05": "gdb"})),
            "a full name": dict(
                result=self.started(statuses, {"t04": "/usr/bin/valgrind", "t05": "/usr/bin/valgrind"})
            ),
            "a name with a folder": dict(result=self.started(statuses, {"t04": "bin/valgrind", "t05": "bin/valgrind"})),
            "one of the project's own programs": dict(result=self.started(statuses, valgrind), own=["valgrind"]),
            "another reason for not running": dict(
                result=altered('message="Unable to find executable"', 'message="Disabled"')
            ),
            "CTest's words say something else": dict(
                result=altered("Unable to find executable: valgrind", "valgrind was not found")
            ),
            "more words than the program": dict(
                result=altered("Unable to find executable: valgrind", "Unable to find executable: valgrind now")
            ),
            "another test failed": dict(result=self.started(dict(statuses, t02="failed"), valgrind)),
            "a planned test is not listed": dict(
                result=self.started({k: v for k, v in statuses.items() if k != "t01"}, valgrind)
            ),
            "a test the plan lacks is listed": dict(result=self.started(dict(statuses, t99="passed"), valgrind)),
            "every test needs it": dict(
                result=self.started({n: "not run" for n in TESTS}, {n: "valgrind" for n in TESTS})
            ),
            "nothing failed to run": dict(result=self.result({name: "passed" for name in TESTS})),
            "the one test that did not run gives no reason": dict(
                result=self.result(dict({name: "passed" for name in TESTS[:-1]}, t05="not run"))
            ),
            "the results do not cover the tests listed": dict(
                result=self.started({k: v for k, v in statuses.items() if k != "t03"}, valgrind, listed=TESTS)
            ),
        }.items():
            with self.subTest(label):
                own = given.get("own", ())
                self.assertEqual(
                    why_stopped.tests_whose_program_is_missing(given["result"], self.PLAN["checks"], own), ([], None)
                )

    def test_a_program_the_project_builds_is_not_one_the_machine_lacks(self):
        statuses = dict({name: "passed" for name in TESTS[:-1]}, t05="not run")
        result = self.started(statuses, {"t05": "library-tests"})
        plan = dict(self.PLAN, test_programs=["library-tests"])
        self.assertEqual(self.lacking(result, plan=plan), {})
        plan = dict(self.PLAN, configuration=dict(build=dict(executable="library-tests")))
        self.assertEqual(self.lacking(result, plan=plan), {})
        self.assertNotEqual(self.lacking(result), {}, "and by any other name it is")

    # ---- at the target ----

    def at_target(self, **state):
        recorded = dict(record="t1", tests=["t05"], where="target")
        return dict(dict(stage="attention", resume_stage="provider_selection", tests_not_there=recorded), **state)

    def target_runs(self, passed=False, identifier="t1"):
        return [*self.runs(passed=True), dict(id=identifier, document=dict(label="Target tests", passed=passed))]

    def test_the_offer_at_the_target_as_recorded(self):
        offer = self.offer(state=self.at_target(), runs=self.target_runs())
        self.assertEqual(offer, dict(record="t1", tests=["t05"], where="target"))

    def test_no_offer_at_the_target_once_it_no_longer_holds(self):
        original_mark = dict(record="r1", tests=["t05"])
        for label, given in {
            "it waits at the original's step": dict(state=self.at_target(resume_stage="baseline_running")),
            "an original's mark at the target's step": dict(
                state=self.at_target(tests_not_there=original_mark), runs=[*self.runs(), *self.target_runs()[1:]]
            ),
            "a later target run": dict(runs=[*self.target_runs(), *self.target_runs(identifier="t2")[1:]]),
            "the target passed since": dict(runs=self.target_runs(passed=True)),
            "no target run": dict(runs=self.runs(passed=True)),
            "the check is not waiting": dict(state=self.at_target(stage="tests")),
        }.items():
            with self.subTest(label):
                given = dict(dict(state=self.at_target(), runs=self.target_runs()), **given)
                self.assertIsNone(self.offer(**given))
        # And a target's mark is not an offer at the original's step either.
        self.assertIsNone(
            self.offer(state=self.stopped(tests_not_there=dict(record="r1", tests=["t05"], where="target")))
        )

    def test_what_the_state_a_person_meets_carries(self):
        recorded = dict(record="t1", tests=["t05"], where="target")
        value = dict(state=dict(tests_not_there=recorded))
        self.assertEqual(journey._tests_not_on_target_carried(value, {"zip": "x"}, None), recorded)
        self.assertIsNot(journey._tests_not_on_target_carried(value, {"zip": "x"}, None), recorded)
        for label, given in {
            "no failed run": (value, None, None),
            "another offer is made there": (value, {"zip": "x"}, {"acceptable_difference": 1}),
            "the mark is the original's": (
                dict(state=dict(tests_not_there=dict(record="r1", tests=["t05"]))),
                {"zip": "x"},
                None,
            ),
            "the mark is not a record": (dict(state=dict(tests_not_there=["t05"])), {"zip": "x"}, None),
            "no mark": (dict(state={}), {"zip": "x"}, None),
        }.items():
            with self.subTest(label):
                self.assertIsNone(journey._tests_not_on_target_carried(*given))

    def lacking_on_target(self, result, plan=None, root=None):
        saved = [{"id": "t1", "document": {"plan_id": "plan"}}]
        with patch.object(journey, "_saved", return_value=saved):
            return journey._tests_the_target_lacks(Path("."), root or self.ROOT, result, plan or self.PLAN)

    def test_what_a_state_stopped_at_the_target_records(self):
        passed = {name: "passed" for name in TESTS[:-1]}
        self.assertEqual(
            self.lacking_on_target(self.result(passed)),
            dict(tests_not_there=dict(record="t1", tests=["t05"], where="target")),
        )
        for label, given in {
            "a test failed": dict(result=self.result(dict(passed, t02="failed"))),
            "a test the plan lacks is listed": dict(result=self.result(dict(passed, t99="passed"))),
            "every planned test is there": dict(result=self.result({name: "passed" for name in TESTS})),
            "the run passed": dict(result=self.result(passed, passed=True)),
            "the run's results could not be kept": dict(result=self.result(passed, evidence_failure={"message": "x"})),
            "other tests ran than the reviewed ones": dict(result=self.result(passed, membership_error="x")),
            "a plan that is not a library's own tests": dict(
                result=self.result(passed), plan=dict(self.PLAN, own_tests_only=False)
            ),
            "a check shared with a model comparison": dict(
                result=self.result(passed), root={"id": "run", "document": {"comparison_parent": "p"}}
            ),
        }.items():
            with self.subTest(label):
                self.assertEqual(self.lacking_on_target(**given), {})
        with patch.object(journey, "sanitizer_stopped", return_value="The sanitizer stopped the target tests"):
            self.assertEqual(self.lacking_on_target(self.result(passed)), {}, "the sanitizer's report comes first")

    def test_the_words_at_the_target(self):
        self.assertEqual(
            journey.tests_left_out_words(["t02"], "linux-x64", None, "windows-x64"), NOT_ON_WINDOWS.format(test="t02")
        )
        several = journey.tests_left_out_words(["a", "b"], "linux-x64", None, "macos-arm64")
        self.assertIn("2 of the project's tests are not among the checks", several)
        self.assertIn("The target (macOS Apple silicon) has no test of that name", several)
        self.assertIn("the original was tested again without them.", several)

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
