"""A check that stops says why, from the run's own records.

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64. Eight checks stopped, and six
of them gave no reason: "The target failed", "Original baseline did not pass", "GitHub finished without a
final worker receipt". Each reason was in the run's records, and each had to be dug out by hand:

- optional-lite and span-lite: the plan named a test their projects add only on Windows;
- xml.c: two tests need valgrind, and the Linux machine has none;
- magic_enum: our own step after the build stopped at a file the project never compiles;
- cxxopts: every test passed and printed the same, and one test is started by the CMake our helper installs;
- tinyxml2: the build helper itself stopped with an error.

These self-tests play each of those on the stand-in machines and hold the message to it. They also try to
get the words where they do not belong: over a reason Portsmith already gave, on a run that passed, on a
check saved before this, and as a way to pass something that failed.

The whole checks use the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import json
import shutil
import unittest
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_build_folder as folder
import test_sanitizer_choice as original_run
from test_missing_library import case

from mission_control_next.workflow.guided import why_stopped

TEST_NAMES = original_run.TEST_NAMES
REVIEW = "Review the recorded evidence before continuing."
LIBRARY_TESTS = ["t%02d" % n for n in range(1, 6)]
NEED_VALGRIND = TEST_NAMES[2:4]
OUR_CMAKE = ("/home/runner/work/_temp/portsmith-cmake/bin/cmake", "D:/a/_temp/portsmith-cmake/bin/cmake.exe")
MUST_NOT_COMPILE = "C:\\mission-control-project\\source\\test\\must_not_compile.cpp"
HELPER_ERROR = (
    "UnicodeDecodeError: 'charmap' codec can't decode byte 0x81 in position 6706: character maps to <undefined>"
)
TRACEBACK = (
    "2026-12-05T19:17:44.2629429Z Traceback (most recent call last):\n"
    '2026-12-05T19:17:44.2630808Z   File "D:\\a\\x\\tools\\ci\\project_execution.py", line 814, in <module>\n'
    "2026-12-05T19:17:44.2646752Z     stage['ctest_junit'] = receipt.read_text() if receipt.exists() else None\n"
    "2026-12-05T19:17:44.2647454Z                            ^^^^^^^^^^^^^^^^^^^\n"
    "2026-12-05T19:17:44.2745479Z " + HELPER_ERROR + "\n"
    "2026-12-05T19:17:44.3919060Z ##[error]Process completed with exit code 1.\n"
)


def on_windows(plan):
    return plan["platform"]["os"] == "windows"


def two_tests_need_valgrind(argv, step, plan):
    """As xml.c: CTest cannot find valgrind, and does not run the two tests that need it."""
    outcome = accept.PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        for name in NEED_VALGRIND:
            passed = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
            assert passed in outcome.junit
            outcome.junit = outcome.junit.replace(passed, case(name, "Not Run", status="notrun"))
        outcome.stdout = b"Could not find executable valgrind\nLooked in the following places:\nvalgrind\n"
        outcome.exit_code = 8
    return outcome


def one_fails_and_two_need_valgrind(argv, step, plan):
    outcome = two_tests_need_valgrind(argv, step, plan)
    if getattr(outcome, "junit", None):
        name = TEST_NAMES[0]
        passed = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
        outcome.junit = outcome.junit.replace(passed, case(name, "Failed"))
    return outcome


def our_step_stops_on_the_target(argv, step, plan):
    """As magic_enum: the project builds, and the LLVM step then meets a file that must not compile."""
    if step["phase"] == "analysis" and on_windows(plan):
        went = dict(
            argv=["clang-cl", "--", "C:\\mission-control-project\\source\\src\\a.cpp"], exit_code=0, reason=None
        )
        stopped = dict(argv=["clang-cl", "/W4", "--", MUST_NOT_COMPILE], exit_code=1, reason=None)
        printed = json.dumps(went, indent=1) + "\n" + json.dumps(stopped, indent=1) + "\n"
        return github.Outcome(exit_code=1, stdout=printed.encode())
    return accept.PASSING(argv, step, plan)


def one_test_is_started_by_our_cmake(argv, step, plan):
    """As cxxopts: every test passes and prints the same. Five are the project's own programs, with .exe on
    Windows; the last is started by the CMake the build helper installed, in a folder of its own."""
    if step["phase"] == "inventory":
        root = plan["runner"]["workspace"]
        suffix = ".exe" if on_windows(plan) else ""
        tests = [dict(name=name, command=[root + "/build/tests/" + name + suffix]) for name in TEST_NAMES[:-1]]
        tests.append(
            dict(name=TEST_NAMES[-1], command=[OUR_CMAKE[on_windows(plan)], "-P", root + "/source/check.cmake"])
        )
        return github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": tests}).encode())
    outcome = folder.prints_the_same(argv, step, plan)
    if step["phase"] == "build" and step["name"].endswith("build"):
        outcome.executables = [plan["runner"]["config"]["build"]["executable"], *("tests/" + n for n in TEST_NAMES)]
    return outcome


def sanitizer_stops_the_target(argv, step, plan):
    script = original_run.stopped_by_the_sanitizer(TEST_NAMES) if on_windows(plan) else accept.PASSING
    return script(argv, step, plan)


def nine_fail_on_the_target(names):
    def script(argv, step, plan):
        return github.tests(names, failing=names[:9] if on_windows(plan) else ())(argv, step, plan)

    return script


NEEDS = (
    unittest.skipUnless(shutil.which("clang"), "needs the clang compiler"),
    unittest.skipUnless(
        importlib.util.find_spec("reportlab"),
        "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
    ),
)


def whole_check(cls):
    for need in NEEDS:
        cls = need(cls)
    return cls


@whole_check
class TheOriginalRun(unittest.TestCase):
    """From Linux x64, to the message a person reads when the original run does not pass."""

    setUp = original_run.SanitizerChoice.setUp
    status = original_run.SanitizerChoice.status
    decide = original_run.SanitizerChoice.decide
    settle = original_run.SanitizerChoice.settle
    records = original_run.SanitizerChoice.records

    def said(self, script):
        value = self.settle(script)
        self.assertEqual((value["state"]["stage"], value["completed"]), ("attention", False))
        self.assertIs(value["executions"][-1]["document"]["passed"], False, "it did not pass, whatever is said")
        return value["state"]["message"]

    def test_tests_that_did_not_run_are_named_and_so_is_the_program_ctest_could_not_find(self):
        self.assertEqual(
            self.said(two_tests_need_valgrind),
            "Original baseline did not pass. 2 of 6 tests did not run on the original: %s. CTest could not find "
            "the program “valgrind”. %s" % (", ".join(NEED_VALGRIND), REVIEW),
        )

    def test_tests_that_failed_are_named_beside_those_that_did_not_run(self):
        self.assertEqual(
            self.said(one_fails_and_two_need_valgrind),
            "Original baseline did not pass. 2 of 6 tests did not run on the original: %s. CTest could not find "
            "the program “valgrind”. 1 of 6 tests failed on the original: %s. %s"
            % (", ".join(NEED_VALGRIND), TEST_NAMES[0], REVIEW),
        )

    def test_a_step_that_stops_after_the_build_is_named(self):
        def the_list_of_tests_cannot_be_made(argv, step, plan):
            if step["phase"] == "inventory":
                return github.Outcome(exit_code=3, stderr=b"CMake Error: could not load the test file\n")
            return accept.PASSING(argv, step, plan)

        self.assertEqual(
            self.said(the_list_of_tests_cannot_be_made),
            "Original baseline did not pass. The project built. Then the step “existing_ctest_suite-inventory” "
            "stopped (exit 3), and the tests were not run. " + REVIEW,
        )

    def test_the_sanitizers_report_is_still_what_is_said_when_it_stopped_the_run(self):
        said = self.said(original_run.stopped_by_the_sanitizer(TEST_NAMES))
        self.assertTrue(said.startswith("The sanitizer stopped the original tests: "), said)
        self.assertNotIn("tests failed on the original", said)

    def test_a_build_that_fails_says_its_first_error(self):
        """Until 6 December 2026 this said a build that fails is worded as it was. It quotes the compiler now
        (test_a_failed_build_says_why)."""
        self.assertEqual(
            self.said(github.tests(TEST_NAMES, build_fails=True)),
            "Original baseline did not pass. The project did not build on the original. The first error: "
            "“delta.cpp:6:5: error: stand-in build failure”. " + REVIEW,
        )

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        with patch.object(why_stopped, "of_the_original", return_value=None):
            before = self.settle(two_tests_need_valgrind)
        self.assertEqual(before["state"]["message"], "Original baseline did not pass. " + REVIEW)
        self.assertEqual(self.status()["state"], before["state"], "opened now, it says what it said")

    def test_naming_the_reason_opens_no_way_past_it(self):
        self.said(two_tests_need_valgrind)
        value = self.status()
        self.assertFalse(original_run.NEW_STATUS_KEYS & set(value))
        for decision in ("test", "keep_after_analysis", "baseline_without_sanitizer", "accept_difference"):
            with self.subTest(decision), self.assertRaises(ValueError):
                self.decide(decision)
        self.assertEqual(len(self.client.requests), 1, "and nothing was sent again")


@whole_check
class TheTargetRun(unittest.TestCase):
    """From Linux x64 with the stand-in machines, to the message a person reads when the target run fails."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    OUR_STEP = (
        "The project built. The step after the build, which compiles each file again to keep its LLVM for "
        "Portsmith's analysis, then stopped at must_not_compile.cpp (exit 1), and the tests were not run. That "
        "step is Portsmith's own; it is not part of the project's build."
    )
    OUR_CMAKE = (
        "Every test passed on the target and printed the same as on the original, but the two machines do not "
        "list the same tests. 6 of 6 tests are started by a different command; 5 of those differ only in the "
        ".exe that Windows adds; %s by “%s” on the original and “%s” on the target." % (TEST_NAMES[-1], *OUR_CMAKE)
    )

    def stopped(self, value):
        self.assertEqual((value["state"]["stage"], value["completed"]), ("attention", False))
        self.assertIs(self.target(value)["document"]["passed"], False, "it did not pass, whatever is said")
        self.assertNotIn("acceptable_difference", value, "and naming the reason offers nothing")
        self.assertNotIn("accepted_difference", value)
        return value["state"]["message"]

    def test_our_own_step_after_the_build_is_named_and_so_is_the_file_it_stopped_at(self):
        value = self.start("windows-x64", our_step_stops_on_the_target)
        self.assertEqual(self.stopped(value), self.OUR_STEP + accept.CONNECT_OR_KEEP)
        self.assertNotIn("microsoft_compiler", value, "this is not the flood of warnings Microsoft's compiler avoids")

    def test_a_test_started_by_the_cmake_we_installed_is_named(self):
        value = self.start("windows-x64", one_test_is_started_by_our_cmake)
        self.assertEqual(self.stopped(value), self.OUR_CMAKE + accept.CONNECT_OR_KEEP)

    def test_the_first_message_a_reviewer_gets_says_it_too(self):
        value = self.start("windows-x64", one_test_is_started_by_our_cmake, review=True)
        self.assertEqual(self.stopped(value), self.OUR_CMAKE + accept.REVIEW)

    def test_a_model_that_is_asked_is_told_nothing_new_and_the_reason_is_in_the_message_before(self):
        model = accept.StandInModel(accept.no_change)
        value = self.start("windows-x64", our_step_stops_on_the_target, model=model)
        said = [event["document"]["message"] for event in value["events"]]
        self.assertIn(self.OUR_STEP + " Preparing a new proposal; no additional change is applied automatically.", said)

    def test_more_than_eight_failed_tests_are_counted_not_all_listed(self):
        names = TEST_NAMES + ["extra_%d" % n for n in range(6)]
        with patch.object(accept, "TEST_NAMES", names):
            value = self.start("windows-x64", nine_fail_on_the_target(TEST_NAMES))
        said = self.stopped(value)
        self.assertTrue(said.startswith("6 of 6 tests failed on the target: " + ", ".join(TEST_NAMES) + "."), said)

    def test_a_reason_portsmith_already_gave_is_not_replaced(self):
        for script, begins in (
            (
                accept.hello_program("hello\n", "hello\r\n"),
                "The target's output differed from the original only in line endings",
            ),
            (sanitizer_stops_the_target, "The sanitizer stopped the target tests: "),
            (folder.a_wrong_answer_too, "The target's output differed from the original only in numbers it printed"),
            (
                folder.with_exe(folder.prints_the_same),
                "Every test passed on the target and printed the same as on the original; the list",
            ),
        ):
            with self.subTest(begins):
                self.setUp()
                value = self.start("windows-x64", script, input_check="line endings" in begins)
                self.assertTrue(value["state"]["message"].startswith(begins), value["state"]["message"])
                self.assertNotIn("stopped_because", json.dumps(value["events"]))

    def test_a_run_that_printed_something_different_is_worded_as_it_was(self):
        value = self.start("windows-x64", accept.hello_program("hello\n", "goodbye\n"), input_check=True)
        self.assertEqual(value["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)

    def test_a_run_that_matched_has_no_reason(self):
        value = self.start("windows-x64", folder.names_its_source)
        self.assertNotEqual(value["state"]["stage"], "attention")
        self.assertNotIn("stopped_because", json.dumps(value["events"]))
        self.assertIsNone(why_stopped.of_the_target(self.target(value)["document"], value["plan"]["checks"]))

    def test_the_state_that_stops_the_check_keeps_the_reason_and_only_that_state(self):
        value = self.start("windows-x64", one_test_is_started_by_our_cmake)
        kept = [
            event["document"]["stopped_because"] for event in value["events"] if "stopped_because" in event["document"]
        ]
        self.assertEqual(kept, [self.OUR_CMAKE])

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        with patch.object(why_stopped, "of_the_target", return_value=None):
            before = self.start("windows-x64", one_test_is_started_by_our_cmake)
        self.assertEqual(before["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)
        self.assertEqual(self.status()["state"], before["state"], "opened now, it says what it said")
        self.assertNotIn("stopped_because", json.dumps(self.status()["events"]))

    def test_a_helper_that_stopped_with_an_error_of_its_own_is_quoted(self):
        real = github.produce

        def helper_dies(request, run, script, artifacts):
            archive, printed = real(request, run, script, artifacts)
            return archive, printed + TRACEBACK if on_windows(request["capture_plan"]) else printed

        with (
            patch.object(github, "produce", helper_dies),
            patch.object(github, "StandInGitHub", NoResultsFromTheTarget),
        ):
            with self.assertRaises(ValueError) as stopped:
                self.start("windows-x64", accept.PASSING)
        self.assertEqual(
            str(stopped.exception),
            "GitHub finished without a final worker receipt. Portsmith's build helper stopped with an error of its "
            "own: “%s”. That is a fault in the helper, not in the project. Inspect the retained run logs or review "
            "an updated worker." % HELPER_ERROR,
        )

    def test_a_run_without_results_and_without_such_an_error_is_worded_as_it_was(self):
        with patch.object(github, "StandInGitHub", NoResultsFromTheTarget):
            with self.assertRaises(ValueError) as stopped:
                self.start("windows-x64", accept.PASSING)
        self.assertEqual(
            str(stopped.exception),
            "GitHub finished without a final worker receipt. Inspect the retained run logs or review an updated worker.",
        )


@whole_check
class APlanThatNamesItsTests(unittest.TestCase):
    """A library checked through its own tests, each named in the plan, as optional-lite's were."""

    setUp = accept.AcceptingADifference.setUp
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def begin(self, script):
        from test_helper_v19 import library, packed

        self.client = github.StandInGitHub(self.workspace, self.binding, script)
        project = accept.application.import_submission(
            "library.zip", packed(library(len(LIBRARY_TESTS) + 1)), "Library", self.workspace, draft=True
        )
        value = accept.application.start_journey(
            project["project"]["id"], "linux-x64", "windows-x64", "", "codex", None, None, self.workspace
        )
        self.run_id = value["root"]["id"]
        # A plan that leaves one of the project's tests out names the ones it keeps.
        value = self.decide("baseline_delete", id="ctest:t06")
        self.assertEqual(value["plan"]["checks"][0]["command"], ["{ctest}", *LIBRARY_TESTS], "the plan names each test")
        self.decide("baseline_capture", inspect_only=True)

    def all_but_the_last(self, where):
        """The project adds its last test on one system only. Every test a machine has passes."""

        def script(argv, step, plan):
            names = LIBRARY_TESTS[:-1] if on_windows(plan) == (where == "windows") else LIBRARY_TESTS
            return github.tests(names)(argv, step, plan)

        return script

    def test_a_planned_test_the_original_does_not_have_is_named(self):
        self.begin(self.all_but_the_last("linux"))
        with self.assertRaises(ValueError) as stopped:
            self.advance()
        self.assertEqual(
            str(stopped.exception),
            "Original baseline did not pass. The plan names t05, and CTest on the original has no test of that "
            "name. The 4 it has all passed. " + REVIEW + " You can go on without it; the result will say so.",
        )
        self.assertIs(self.status()["executions"][-1]["document"]["passed"], False)

    def test_a_planned_test_the_target_does_not_have_is_named(self):
        self.begin(self.all_but_the_last("windows"))
        self.advance()
        self.decide("keep_after_analysis")
        self.decide("test")
        value = self.advance()
        self.assertEqual(
            value["state"]["message"],
            "The plan names t05, and CTest on the target has no test of that name. The 4 it has all passed."
            " You can go on without it: the original is then tested again without it, and the result will say so."
            " Or connect a provider for a repair proposal, or keep this source.",
        )
        self.assertIs(self.target(value)["document"]["passed"], False)
        self.assertNotIn("acceptable_difference", value)

    def test_a_library_whose_machines_have_every_planned_test_goes_on(self):
        self.begin(github.tests(LIBRARY_TESTS))
        value = self.advance()
        self.assertNotIn("did not pass", value["state"]["message"])
        self.assertIs(value["executions"][-1]["document"]["passed"], True)


class NoResultsFromTheTarget(github.StandInGitHub):
    """A stand-in GitHub whose second run, the target's, leaves no results package at all."""

    def __init__(self, *given):
        super().__init__(*given)
        self.spoil = lambda archive: archive if self.dispatches == 1 else None


class WhatTheRecordsSay(unittest.TestCase):
    """Each reader on small records, and what it must not take for its case."""

    def suite(self, statuses, listed=None, stdout="", wanted=None):
        names = list(statuses)
        cases = "".join(
            '<testcase name="%s" status="%s">%s</testcase>'
            % (name, "run" if status != "not run" else "notrun", '<failure message="x"/>' if status == "failed" else "")
            for name, status in statuses.items()
        )
        step = dict(
            name="suite",
            phase="check",
            state="passed",
            exit_code=0,
            stdout=stdout,
            ctest_junit="<testsuite>%s</testsuite>" % cases,
        )
        result = dict(stages=[step], suites=dict(suite=dict(names=listed if listed is not None else names)))
        return result, [dict(name="suite", command=["{ctest}", *(wanted if wanted is not None else names)])]

    def test_a_planned_test_is_missing_only_when_the_plan_has_every_test_ctest_lists(self):
        result, checks = self.suite(dict(a="passed", b="passed"), wanted=["a", "b", "c"])
        self.assertEqual(
            why_stopped.planned_tests_not_listed(result, checks, "on the original"),
            "The plan names c, and CTest on the original has no test of that name. The 2 it has all passed.",
        )
        result, checks = self.suite(dict(a="passed", b="failed"), wanted=["a", "b", "c", "d"])
        self.assertEqual(
            why_stopped.planned_tests_not_listed(result, checks, "on the target"),
            "The plan names c, d, and CTest on the target has no test of that name. The 2 it has did not all pass.",
        )
        for wanted in (["a", "b"], [], ["a", "c"]):
            with self.subTest(wanted):
                result, checks = self.suite(dict(a="passed", b="passed"), wanted=wanted)
                self.assertIsNone(why_stopped.planned_tests_not_listed(result, checks, "x"))
        self.assertIsNone(why_stopped.planned_tests_not_listed(dict(stages=[], suites={}), checks, "x"))
        self.assertIsNone(why_stopped.planned_tests_not_listed(None, None, "x"))

    def test_tests_are_named_only_when_ctests_results_cover_the_tests_it_listed(self):
        result, checks = self.suite(dict(a="passed", b="failed", c="not run"))
        self.assertEqual(
            why_stopped.tests_that_did_not_pass(result, checks, "on the target"),
            "1 of 3 tests did not run on the target: c. 1 of 3 tests failed on the target: b.",
        )
        result, checks = self.suite(dict(a="passed", b="passed"))
        self.assertIsNone(why_stopped.tests_that_did_not_pass(result, checks, "x"), "nothing failed")
        result, checks = self.suite(dict(a="passed", b="failed"), listed=["a", "b", "c"])
        self.assertIsNone(why_stopped.tests_that_did_not_pass(result, checks, "x"), "the results miss a test")
        result, checks = self.suite(dict(a="failed"))
        result["stages"][0]["ctest_junit"] = "<testsuite><testcase"
        self.assertIsNone(why_stopped.tests_that_did_not_pass(result, checks, "x"), "the results cannot be read")
        result["stages"][0]["ctest_junit"] = None
        self.assertIsNone(why_stopped.tests_that_did_not_pass(result, checks, "x"))

    def test_more_than_eight_names_are_cut_and_counted(self):
        result, checks = self.suite({"t%02d" % n: "failed" for n in range(11)})
        self.assertEqual(
            why_stopped.tests_that_did_not_pass(result, checks, "on the target"),
            "11 of 11 tests failed on the target: t00, t01, t02, t03, t04, t05, t06, t07 and 3 more.",
        )

    def steps(self, *steps):
        return dict(stages=[dict(dict(state="passed", exit_code=0, reason=None, stdout=""), **step) for step in steps])

    def test_only_a_step_that_is_neither_the_build_nor_a_check_and_only_after_a_build_that_passed(self):
        build = dict(name="build", phase="build")
        stopped = dict(state="failed", exit_code=3)
        said = "The project built. Then the step “%s” stopped (exit 3), and the tests were not run."
        self.assertEqual(
            why_stopped.step_after_the_build(
                self.steps(build, dict(stopped, name="suite-inventory", phase="inventory"))
            ),
            said % "suite-inventory",
        )
        self.assertEqual(
            why_stopped.step_after_the_build(self.steps(build, dict(stopped, name="llvm-evidence", phase="analysis"))),
            said % "llvm-evidence",
            "with no record of the file, the step is still named",
        )
        for steps in (
            (dict(build, state="failed", exit_code=2),),
            (build, dict(stopped, name="install", phase="build")),
            (build, dict(stopped, name="suite", phase="check")),
            (build, dict(stopped, name="suite-again", phase="repeat")),
            (build,),
            (dict(stopped, name="suite-inventory", phase="inventory"),),
            # A step stopped for time or for what it printed has its own words elsewhere.
            (build, dict(stopped, name="llvm-evidence", phase="analysis", reason="CLI_OUTPUT_LIMIT")),
        ):
            with self.subTest(steps):
                self.assertIsNone(why_stopped.step_after_the_build(self.steps(*steps)))

    def listed(self, original, target, **output):
        row = dict(
            name="suite",
            matched=False,
            fields={"inventory": False, "passed": True},
            expected=dict(passed=True, inventory=original),
            actual=dict(passed=True, inventory=target),
        )
        proof = dict(dict(complete=True, different=[], missing=[]), **output)
        return dict(comparison=dict(checks=[row]), output_comparison=proof)

    def test_the_two_lists_are_described_by_what_differs_in_them(self):
        both = "Every test passed on the target and printed the same as on the original, but the two machines do not list the same tests. "
        a, b = dict(name="a", command=["/x/a"]), dict(name="b", command=["/x/b", "--fast"])
        self.assertEqual(
            why_stopped.tests_listed_differently(self.listed([a, b], [a, dict(b, command=["/x/b", "--slow"])])),
            both
            + "1 of 2 tests are started by a different command; b by “--fast” on the original and “--slow” on the target.",
        )
        self.assertEqual(
            why_stopped.tests_listed_differently(self.listed([a], [a, b])), both + "b is listed on the target only."
        )
        self.assertEqual(
            why_stopped.tests_listed_differently(self.listed([a, b], [])),
            both + "a, b are listed on the original only.",
        )
        self.assertEqual(
            why_stopped.tests_listed_differently(
                self.listed([a], [dict(a, properties=[dict(name="TIMEOUT", value="5")])])
            ),
            both + "They give the same tests different properties.",
        )

    def test_the_lists_are_not_blamed_when_anything_else_differs(self):
        a, other = dict(name="a", command=["/x/a"]), dict(name="a", command=["/y/a"])
        self.assertIsNotNone(why_stopped.tests_listed_differently(self.listed([a], [other])))
        for name, changed in (
            ("something printed differs", self.listed([a], [other], different=["a"])),
            ("an output is missing", self.listed([a], [other], missing=["a"])),
            ("the outputs were not all compared", self.listed([a], [other], complete=False)),
        ):
            with self.subTest(name):
                self.assertIsNone(why_stopped.tests_listed_differently(changed))
        failed = self.listed([a], [other])
        failed["comparison"]["checks"][0]["actual"]["passed"] = False
        self.assertIsNone(why_stopped.tests_listed_differently(failed), "a test failed")
        fields = self.listed([a], [other])
        fields["comparison"]["checks"][0]["fields"] = {"inventory": False, "passed": False}
        self.assertIsNone(why_stopped.tests_listed_differently(fields))
        self.assertIsNone(why_stopped.tests_listed_differently(dict(comparison=dict(checks=[]))))
        self.assertIsNone(why_stopped.tests_listed_differently(None))

    def test_only_the_helpers_own_python_error_is_quoted_and_only_its_last_line(self):
        self.assertIn("“" + HELPER_ERROR + "”", why_stopped.helper_error(TRACEBACK.encode()))
        as_gh_prints = "".join(
            "capture\tRun python tools/ci/project_execution.py run\t" + line + "\n" for line in TRACEBACK.splitlines()
        )
        self.assertIn("“" + HELPER_ERROR + "”", why_stopped.helper_error(as_gh_prints.encode()))
        self.assertEqual(why_stopped.helper_error(b"2026-12-05T19:17:44Z error: something failed\n"), "")
        self.assertEqual(why_stopped.helper_error(b"Traceback (most recent call last):\n  File x\n"), "")
        self.assertEqual(
            why_stopped.helper_error(b"a line\nValueError: with no traceback before it\n"), "", "not Python stopping"
        )
        self.assertEqual(why_stopped.helper_error(b""), "")
        two = (
            TRACEBACK
            + "2026-12-05T19:18:00.0000000Z Traceback (most recent call last):\n2026-12-05T19:18:00.1Z ValueError: the later one\n"
        )
        self.assertIn("“ValueError: the later one”", why_stopped.helper_error(two.encode()))
        long = "Traceback (most recent call last):\nValueError: " + "x" * 900 + "\n"
        self.assertLess(len(why_stopped.helper_error(long.encode())), 500)
        self.assertNotIn(
            "\x1b", why_stopped.helper_error(b"Traceback (most recent call last):\nValueError: \x1b[31mred\n")
        )


if __name__ == "__main__":
    unittest.main()
