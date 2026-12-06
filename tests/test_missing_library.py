"""A Windows run whose tests could not start for a library Windows did not find says so.

On 4 December 2026 cJSON was checked from Linux x64 to Windows x64 and built with Microsoft's compiler. 19 of
its 22 tests passed. Three ended with exit code 0xC0000135, which is Windows saying that a library (.dll) the
program needs was not found: they use a library of cJSON's own that the build had put in another folder. The
run said only "The target failed".

The verdict is the same: the check stops. The run now says why. These self-tests hold the words to that one
case, and try to get them said of anything else: another exit code, a test that failed for a real reason
beside it, a build that failed, another system.

The whole checks use the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import StandInModel

from mission_control_next.reports import outcomes
from mission_control_next.workflow.guided import journey

V25 = "native-microsoft-compiler-v25"
# What CTest wrote for one of the three, in the real run.
NOT_FOUND = "Exit code 0xc0000135\n"


def case(name, failure=None, *, status=None, error=None):
    inner = ""
    if failure is not None:
        inner += '<failure message="%s"/>' % failure.replace("\n", "&#10;")
    if error is not None:
        inner += '<error message="%s"/>' % error
    status = status or ("fail" if failure is not None or error is not None else "run")
    return '<testcase name="%s" classname="%s" status="%s">%s<system-out></system-out></testcase>' % (
        name,
        name,
        status,
        inner,
    )


def suite(*cases, exit_code=8):
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="s">%s</testsuite>\n' % "".join(cases)
    return dict(name="existing_ctest_suite", phase="check", state="failed", exit_code=exit_code, ctest_junit=xml)


BUILT = [
    dict(name="configure", phase="build", state="passed", exit_code=0),
    dict(name="build", phase="build", state="passed", exit_code=0),
]


def run(*stages):
    return dict(stages=[*BUILT, *stages], plan_id="plan")


CJSON = run(
    suite(case("parse_number"), case("print_value"), case("json_patch_tests", NOT_FOUND), case("old_utils", NOT_FOUND))
)


class WhichRunsCouldNotStart(unittest.TestCase):
    def test_the_real_shape(self):
        self.assertEqual(outcomes.could_not_start(CJSON), dict(checks=["json_patch_tests", "old_utils"], others=2))

    def test_however_ctest_spells_the_code(self):
        for message in ("Exit code 0xC0000135", "exit code 0xc0000135\r\n", "Exit code 0xc0000135  "):
            with self.subTest(message):
                self.assertEqual(outcomes.could_not_start(run(suite(case("a", message))))["checks"], ["a"])

    def test_any_other_failure_is_not_this(self):
        other = {
            "another exit code": "Exit code 0xc0000005\n",
            "a failed assertion": "Failed",
            "the code among other words": "Exit code 0xc0000135 after 3 tests\n",
            "the code after other words": "Segfault. Exit code 0xc0000135\n",
            "no message": "",
        }
        for label, message in other.items():
            with self.subTest(label):
                self.assertEqual(outcomes.could_not_start(run(suite(case("a", message)))), {})

    def test_one_real_failure_beside_them_and_the_run_failed_for_more_than_this(self):
        mixed = run(suite(case("a", NOT_FOUND), case("b", "Failed"), case("c")))
        self.assertEqual(outcomes.could_not_start(mixed), {})
        errored = run(suite(case("a", NOT_FOUND, error="timeout")))
        self.assertEqual(outcomes.could_not_start(errored), {})
        said_failed_only = run(suite(case("a", NOT_FOUND), case("b", status="fail")))
        self.assertEqual(outcomes.could_not_start(said_failed_only), {})
        two_reasons = '<testcase name="a" status="fail"><failure message="Exit code 0xc0000135"/><failure message="Failed"/></testcase>'
        self.assertEqual(outcomes.could_not_start(run(suite(two_reasons))), {})

    def test_a_run_that_did_not_build_or_did_not_fail_is_not_this(self):
        failed_build = dict(name="build", phase="build", state="failed", exit_code=1)
        self.assertEqual(outcomes.could_not_start(dict(stages=[BUILT[0], failed_build, CJSON["stages"][-1]])), {})
        cut_off = dict(name="build", phase="build", state="failed", exit_code=0, reason="CLI_OUTPUT_LIMIT")
        self.assertEqual(outcomes.could_not_start(dict(stages=[BUILT[0], cut_off, CJSON["stages"][-1]])), {})
        self.assertEqual(outcomes.could_not_start(run(suite(case("a"), case("b"), exit_code=0))), {})
        self.assertEqual(outcomes.could_not_start(run()), {})
        self.assertEqual(outcomes.could_not_start({}), {})
        self.assertEqual(outcomes.could_not_start(None), {})

    def test_a_record_that_cannot_be_read_is_not_this(self):
        unreadable = dict(suite(case("a", NOT_FOUND)), ctest_junit="<testsuite><testcase")
        self.assertEqual(outcomes.could_not_start(run(unreadable)), {})
        # Nor beside a program that could not start: what the unread tests did is not known.
        program = dict(name="program", phase="check", state="failed", exit_code=0xC0000135, stdout="", stderr="")
        self.assertEqual(outcomes.could_not_start(run(program))["checks"], ["program"])
        self.assertEqual(outcomes.could_not_start(run(unreadable, program)), {})
        with_entity = dict(suite(case("a", NOT_FOUND)))
        declared = '<?xml version="1.0" encoding="UTF-8"?>\n'
        self.assertTrue(with_entity["ctest_junit"].startswith(declared))
        with_entity["ctest_junit"] = (
            declared + '<!DOCTYPE testsuite [<!ENTITY e "x">]>\n' + with_entity["ctest_junit"][len(declared) :]
        )
        from xml.etree import ElementTree

        self.assertEqual(len(ElementTree.fromstring(with_entity["ctest_junit"]).findall("testcase")), 1, "it parses")
        self.assertEqual(outcomes.could_not_start(run(with_entity)), {}, "and is not read all the same")

    def test_a_program_run_by_itself(self):
        def program(code, **more):
            return dict(name="program", phase="check", state="failed", exit_code=code, stdout="", stderr="", **more)

        for code in (0xC0000135, 0xC0000135 - 2**32):
            with self.subTest(code):
                self.assertEqual(outcomes.could_not_start(run(program(code))), dict(checks=["program"], others=0))
        for code in (1, 0xC0000005, -1):
            with self.subTest(code):
                self.assertEqual(outcomes.could_not_start(run(program(code))), {})
        self.assertEqual(outcomes.could_not_start(run(program(0xC0000135), program(0, reason="CLI_TIMEOUT"))), {})
        ok = dict(name="other", phase="check", state="passed", exit_code=0, stdout="", stderr="")
        self.assertEqual(outcomes.could_not_start(run(program(0xC0000135), ok))["others"], 1)


class TheWords(unittest.TestCase):
    def test_one_and_several_and_many(self):
        one = journey.missing_library_words(dict(checks=["a"], others=0))
        self.assertEqual(
            one,
            "1 check could not start on the target: a. Windows did not find a library (.dll) that it needs "
            "(exit code 0xC0000135). This is about where the build puts the project's own libraries, not about "
            "what the code does.",
        )
        three = journey.missing_library_words(dict(checks=["a", "b", "c"], others=19))
        self.assertTrue(three.startswith("3 checks could not start on the target: a, b, c. Windows did not find"))
        self.assertIn("that they need (exit code 0xC0000135). The other 19 ran. This is about", three)
        five = journey.missing_library_words(dict(checks=list("abcde"), others=1))
        self.assertTrue(five.startswith("5 checks could not start on the target: a, b, c and 2 more. "), five)

    def test_the_run_says_why_and_keeps_which_checks(self):
        record = [{"id": "result", "document": {"plan_id": "plan"}}]
        windows = {"id": "run", "document": {"target": "windows-x64"}}
        with patch.object(journey, "_saved", return_value=record):
            words, marked = journey._target_failure_words(Path("."), windows, CJSON)
            self.assertTrue(words.startswith("2 checks could not start on the target: json_patch_tests, old_utils."))
            self.assertEqual(
                marked,
                {"missing_library": {"record": "result", "checks": ["json_patch_tests", "old_utils"], "others": 2}},
            )
            for other in ("linux-x64", "linux-arm64", "macos-arm64"):
                with self.subTest(other):
                    there = {"id": "run", "document": {"target": other}}
                    self.assertEqual(journey._target_failure_words(Path("."), there, CJSON), (None, {}))
            mixed = run(suite(case("a", NOT_FOUND), case("b", "Failed")))
            self.assertEqual(journey._target_failure_words(Path("."), windows, mixed), (None, {}))

    def test_a_run_waiting_for_a_model_says_why(self):
        target = dict(CJSON, label="Target tests", passed=False, source_revision="r")
        mark = {"record": "result", "checks": ["json_patch_tests", "old_utils"], "others": 2}
        value = dict(
            state=dict(previous_downloads=["report"], missing_library=mark),
            executions=[{"document": target}],
            candidate_revision="r",
        )
        with patch.object(journey, "_event") as event:
            journey._pause_for_a_model_choice(Path("."), {"id": "run"}, value)
        message = event.call_args.args[3]
        self.assertTrue(message.startswith("2 checks could not start on the target: json_patch_tests, old_utils."))
        self.assertTrue(message.endswith(accept.CONNECT_OR_KEEP))
        # A state saved before this has no such record, and says what it said.
        value["state"].pop("missing_library")
        with patch.object(journey, "_event") as event:
            journey._pause_for_a_model_choice(Path("."), {"id": "run"}, value)
        self.assertEqual(event.call_args.args[3], "The target failed." + accept.CONNECT_OR_KEEP)


LOST = TEST_NAMES[:2]
PASSING = github.tests(TEST_NAMES)


def on_the_target(plan):
    """Every check here starts from Linux x64; any other machine is its target."""
    return plan["platform"] != github.wire.PLATFORMS["linux-x64"]


def two_tests_cannot_start_on_windows(argv, step, plan):
    """Every test passes on the original. On the target two test programs end as cJSON's three did."""
    outcome = PASSING(argv, step, plan)
    if getattr(outcome, "junit", None) and on_the_target(plan):
        for name in LOST:
            passed = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
            assert passed in outcome.junit
            outcome.junit = outcome.junit.replace(passed, case(name, NOT_FOUND))
        outcome.exit_code = 8
    return outcome


def a_real_failure_too(argv, step, plan):
    outcome = two_tests_cannot_start_on_windows(argv, step, plan)
    if getattr(outcome, "junit", None) and on_the_target(plan):
        name = TEST_NAMES[2]
        passed = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
        outcome.junit = outcome.junit.replace(passed, case(name, "Failed"))
    return outcome


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheck(unittest.TestCase):
    """From Linux x64 with the stand-in machines, to the message a person reads when the check stops."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    SAID = "2 checks could not start on the target: %s, %s. Windows did not find a library (.dll)" % tuple(LOST)

    def test_the_check_stops_and_says_why(self):
        value = self.start("windows-x64", two_tests_cannot_start_on_windows)
        state = value["state"]
        self.assertEqual(state["stage"], "attention")
        self.assertTrue(state["message"].startswith(self.SAID), state["message"])
        self.assertIn("The other %d ran." % (len(TEST_NAMES) - 2), state["message"])
        # Since helper v26 the check also offers to run them with the build's library folders on their path.
        self.assertTrue(state["message"].endswith(journey.LIBRARIES_OR_CONNECT), state["message"])
        self.assertFalse(self.target(value)["document"]["passed"], "the verdict is the same")
        self.assertNotIn("acceptable_difference", value, "there is nothing here for a person to accept")

    def test_a_person_who_reviews_the_failure_reads_the_same(self):
        value = self.start("windows-x64", two_tests_cannot_start_on_windows, review=True)
        self.assertTrue(value["state"]["message"].startswith(self.SAID), value["state"]["message"])
        self.assertTrue(value["state"]["message"].endswith(accept.REVIEW))
        self.assertEqual(value["state"]["missing_library"]["checks"], LOST)

    def test_with_a_model_chosen_and_a_helper_before_v26_the_model_is_still_asked(self):
        """Where the build puts a library is something a change to the project can put right. This said the
        model is always asked. With helper v26 the check waits for the person first, who can ask for the checks
        to be run with the build's own libraries on their path; that is held in test_helper_v26."""
        from test_remote_build import released

        model = StandInModel(accept.no_change)
        with patch.object(journey, "connected_limits", return_value=dict(released(V25).LIMITS)):
            value = self.start("windows-x64", two_tests_cannot_start_on_windows, model=model)
        self.assertEqual(len(model.requests), 2, "asked before the target run, and again after it failed")
        self.assertNotIn("build_libraries", value["state"])

    def test_with_a_helper_before_v26_the_check_stops_as_it_did(self):
        from test_remote_build import released

        with patch.object(journey, "connected_limits", return_value=dict(released(V25).LIMITS)):
            value = self.start("windows-x64", two_tests_cannot_start_on_windows)
        self.assertTrue(value["state"]["message"].startswith(self.SAID), value["state"]["message"])
        self.assertTrue(value["state"]["message"].endswith(accept.CONNECT_OR_KEEP), value["state"]["message"])
        self.assertNotIn("build_libraries", value)

    # Until 5 December 2026 the next two said only "The target failed." A failed run now names the tests
    # that failed (why_stopped.py); what these hold is that it is still not called a missing library.
    def test_a_real_failure_beside_them_is_not_called_a_missing_library(self):
        value = self.start("windows-x64", a_real_failure_too)
        failed = "3 of 6 tests failed on the target: %s." % ", ".join([*LOST, TEST_NAMES[2]])
        self.assertEqual(value["state"]["message"], failed + accept.CONNECT_OR_KEEP)
        self.assertNotIn("build_libraries", value)

    def test_on_another_system_that_exit_code_means_nothing_of_the_kind(self):
        value = self.start("linux-arm64", two_tests_cannot_start_on_windows)
        failed = "2 of 6 tests failed on the target: %s." % ", ".join(LOST)
        self.assertEqual(value["state"]["message"], failed + accept.CONNECT_OR_KEEP)
        self.assertNotIn("build_libraries", value)

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        from mission_control_next.workflow.guided import why_stopped

        # As it was saved then: nothing named a missing library, and nothing named the failed tests.
        with (
            patch.object(journey, "_could_not_start", return_value=None),
            patch.object(why_stopped, "of_the_target", return_value=None),
        ):
            older = self.start("windows-x64", two_tests_cannot_start_on_windows)
        self.assertEqual(older["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)
        self.assertEqual(self.status()["state"], older["state"], "opened now, it says what it said")


if __name__ == "__main__":
    unittest.main()
