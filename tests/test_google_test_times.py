"""The times Google Test prints for each test are not compared, and nothing else is let through with them.

On 4 December 2026 fmt was checked from Linux x64 to Linux ARM64 with everything its 23 tests printed compared
for the first time. 12 tests differed, and every line shown was one of Google Test's own, such as
"[       OK ] chrono_test.format_tm (65 ms)" against "(35 ms)". The original had printed the same time on both
of its runs, so its second run proved nothing, and a check that had matched before now stopped.

Under comparison rules v6 the number in such a line is left out, for a test that CTest ran. These self-tests
try to get more left out than that: another number in the line, a test's name, a count of tests, a line more,
a line that only looks like one of Google Test's, a program that CTest did not run. They also hold a result
made under the earlier rules to what it said.

The whole checks use the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import shutil
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
import test_accept_difference as accept
from test_helper_v24 import junit
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.reports import journey_report, outcomes

V5 = "what-changes-by-itself-is-set-aside-v5"
V6 = "google-test-times-are-not-compared-v6"

# What one of fmt's tests printed on each machine in the real run, shortened. Only the times differ.
THERE = (
    "[==========] Running 2 tests from 1 test suite.\n"
    "[----------] 2 tests from chrono_test\n"
    "[ RUN      ] chrono_test.format_tm\n"
    "[       OK ] chrono_test.format_tm ({a} ms)\n"
    "[ RUN      ] chrono_test.weekday\n"
    "[       OK ] chrono_test.weekday (0 ms)\n"
    "[----------] 2 tests from chrono_test ({b} ms total)\n"
    "\n"
    "[==========] 2 tests from 1 test suite ran. ({b} ms total)\n"
    "[  PASSED  ] 2 tests.\n"
)
X64, ARM64 = THERE.format(a=65, b=68), THERE.format(a=35, b=37)


def compared(pairs, *, rules=V6, by_ctest=None, again=None, codes=(0, 0), errors=("", "")):
    """The comparison of what each check printed on the original and on the target, as the app makes it."""
    left = {name: (before, errors[0], codes[0]) for name, (before, _) in pairs.items()}
    right = {name: (after, errors[1], codes[1]) for name, (_, after) in pairs.items()}
    second = {name: (text, errors[0], codes[0]) for name, text in (again or {}).items()} or None
    return outcomes.compare_outputs(
        left, right, list(pairs), rules=rules, again=second, by_ctest=set(pairs) if by_ctest is None else by_ctest
    )


class OnlyGoogleTestsTimes(unittest.TestCase):
    def test_times_alone_are_not_a_difference_and_the_check_is_listed(self):
        proof = compared({"chrono-test": (X64, ARM64), "same": (X64, X64)})
        self.assertEqual(proof["different"], [])
        self.assertEqual(proof["test_times"], ["chrono-test"], "only the check whose times differed is listed")
        self.assertTrue(proof["complete"])
        self.assertEqual(proof["rules"], V6)
        self.assertNotIn("numbers_only", proof)

    def test_each_kind_of_line_and_each_ending(self):
        for before, after in (
            ("[       OK ] a.b (1 ms)\n", "[       OK ] a.b (22 ms)\n"),
            ("[  FAILED  ] a.b (1 ms)\n", "[  FAILED  ] a.b (0 ms)\n"),
            ("[  SKIPPED ] a.b (1 ms)\n", "[  SKIPPED ] a.b (0 ms)\n"),
            ("[----------] 1 test from a (1 ms total)\n", "[----------] 1 test from a (9 ms total)\n"),
            (
                "[==========] 7 tests from 2 suites ran. (1 ms total)\n",
                "[==========] 7 tests from 2 suites ran. (1234 ms total)\n",
            ),
            ("[       OK ] a.b (1 ms)\r\n", "[       OK ] a.b (2 ms)\r\n"),
            ("[       OK ] a.b (1 ms)", "[       OK ] a.b (2 ms)"),
            ("[       OK ] a.b (x) (1 ms)\n", "[       OK ] a.b (x) (2 ms)\n"),
        ):
            with self.subTest(before):
                proof = compared({"t": (before, after)})
                self.assertEqual((proof["different"], proof.get("test_times")), ([], ["t"]))

    def test_anything_else_in_such_a_line_is_still_a_difference(self):
        ok = "[       OK ] a.b (1 ms)\n"
        for before, after in (
            (ok, "[       OK ] a.c (2 ms)\n"),  # another test
            (ok, "[  FAILED  ] a.b (2 ms)\n"),  # another result
            (ok, "[       OK ] a.b (2 s)\n"),  # another unit
            (ok, "[       OK ] a.b (2 ms total)\n"),  # a suite's ending on a test's line
            (ok, "[       OK ] a.b (2 ms)\r\n"),  # another line ending
            (ok, "[       OK ] a.b (2 ms) \n"),  # something after the time
            (ok, "[       OK ] a.b  (2 ms)\n"),  # another space
            (ok, "[       OK ] a.b ( ms)\n"),  # no number at all
            (ok, "[       OK ] a.b (-2 ms)\n"),
            (ok, "[       OK ] a.b (2.5 ms)\n"),
            ("[       OK ] a.b[3] (1 ms)\n", "[       OK ] a.b[4] (1 ms)\n"),  # another number, same time
            ("[       OK ] a.b[3] (1 ms)\n", "[       OK ] a.b[4] (2 ms)\n"),  # another number, another time
            ("[----------] 7 tests from a (1 ms total)\n", "[----------] 8 tests from a (2 ms total)\n"),
            ("[----------] 7 tests from a (1 ms total)\n", "[----------] 7 tests from b (2 ms total)\n"),
            ("[----------] 7 tests from a (1 ms total)\n", "[----------] 7 tests from a (2 ms)\n"),
            (
                "[==========] 7 tests from 1 suite ran. (1 ms total)\n",
                "[==========] 6 tests from 1 suite ran. (2 ms total)\n",
            ),
            ("[  PASSED  ] 7 tests.\n", "[  PASSED  ] 6 tests.\n"),
        ):
            with self.subTest(after):
                proof = compared({"t": (before, after)})
                self.assertEqual(proof["different"], ["t"])
                self.assertNotIn("test_times", proof)

    def test_a_line_that_only_looks_like_one_is_compared_whole(self):
        for before, after in (
            ("took (1 ms)\n", "took (2 ms)\n"),
            ("[ OK ] a.b (1 ms)\n", "[ OK ] a.b (2 ms)\n"),  # not Google Test's spacing
            ("  [       OK ] a.b (1 ms)\n", "  [       OK ] a.b (2 ms)\n"),  # not at the start of the line
            ("[ RUN      ] a.b (1 ms)\n", "[ RUN      ] a.b (2 ms)\n"),  # a line Google Test never times
            ("[----------] 7 tests from a (1 ms)\n", "[----------] 7 tests from a (2 ms)\n"),  # a suite ends "total"
            ("[       OK ] a.b (1 ms total)\n", "[       OK ] a.b (2 ms total)\n"),  # and a test does not
            ("[  PASSED  ] 1 test (1 ms).\n", "[  PASSED  ] 1 test (2 ms).\n"),
            ("answer: 1 ms\n", "answer: 2 ms\n"),
        ):
            with self.subTest(before):
                proof = compared({"t": (before, after)})
                self.assertEqual(proof["different"], ["t"])
                self.assertEqual(proof["numbers_only"]["t"], [[before.strip("\n"), after.strip("\n")]])

    def test_another_line_that_differs_is_shown_as_it_was_printed(self):
        """The times are left out; the answer beside them is not, and the lines shown are the real ones."""
        wrong = ARM64.replace("[  PASSED  ] 2 tests.\n", "sum 20\n[  PASSED  ] 2 tests.\n")
        right = X64.replace("[  PASSED  ] 2 tests.\n", "sum 19\n[  PASSED  ] 2 tests.\n")
        proof = compared({"t": (right, wrong)})
        self.assertEqual(proof["different"], ["t"])
        self.assertEqual(proof["numbers_only"]["t"], [["sum 19", "sum 20"]], "not a line of Google Test's")
        self.assertEqual(proof["test_times"], ["t"], "its times were still left out, and it says so")

    def test_a_line_more_or_less_is_a_difference(self):
        for after in (ARM64 + "extra\n", ARM64.replace("[ RUN      ] chrono_test.weekday\n", "")):
            proof = compared({"t": (X64, after)})
            self.assertEqual(proof["different"], ["t"])
            self.assertNotIn("test_times", proof, "with another number of lines nothing is left out")

    def test_how_the_check_ended_is_still_compared(self):
        self.assertEqual(compared({"t": (X64, ARM64)}, codes=(0, 1))["different"], ["t"])

    def test_what_went_to_the_error_stream_is_read_the_same_way(self):
        proof = compared({"t": ("ok\n", "ok\n")}, errors=(X64, ARM64))
        self.assertEqual((proof["different"], proof["test_times"]), ([], ["t"]))
        proof = compared({"t": ("ok\n", "ok\n")}, errors=(X64, ARM64 + "warning\n"))
        self.assertEqual(proof["different"], ["t"])

    def test_a_program_that_ctest_did_not_run_is_compared_whole(self):
        """The build helper compares such a program's output too, and it has no rule for these lines."""
        proof = compared({"program": (X64, ARM64)}, by_ctest=set())
        self.assertEqual(proof["different"], ["program"])
        self.assertNotIn("test_times", proof)
        mixed = compared({"program": (X64, ARM64), "test": (X64, ARM64)}, by_ctest={"test"})
        self.assertEqual((mixed["different"], mixed["test_times"]), (["program"], ["test"]))

    def test_output_that_is_not_text_is_left_alone(self):
        left, right = {"t": (None, "", 0)}, {"t": (None, "", 0)}
        self.assertEqual(outcomes.compare_outputs(left, right, ["t"], rules=V6, by_ctest={"t"})["different"], [])
        self.assertEqual(outcomes._times_as(None, X64), X64)
        self.assertIsNone(outcomes._times_as(X64, None))


class WithTheOriginalsSecondRun(unittest.TestCase):
    """v6 keeps what v5 does: what the original prints differently on its own second run is set aside."""

    FIRST = "seed 11\n" + X64
    AGAIN = "seed 12\n" + THERE.format(a=64, b=70)
    TARGET = "seed 13\n" + ARM64

    def test_a_changing_line_beside_the_times_is_still_set_aside(self):
        proof = compared({"t": (self.FIRST, self.TARGET)}, again={"t": self.AGAIN})
        self.assertEqual(proof["different"], [])
        self.assertEqual(proof["changes_by_itself"], {"t": [["seed 11", "seed 12", "seed 13"]]})
        self.assertEqual(proof["test_times"], ["t"])

    def test_under_v5_a_time_the_original_printed_the_same_twice_is_a_difference(self):
        """What the real fmt run met: the seed changed on the second run, the times did not."""
        again = "seed 12\n" + X64
        proof = compared({"t": (self.FIRST, self.TARGET)}, again={"t": again}, rules=V5)
        self.assertEqual(proof["different"], ["t"])
        self.assertNotIn("test_times", proof)
        self.assertEqual(compared({"t": (self.FIRST, self.TARGET)}, again={"t": again})["different"], [])

    def test_a_second_run_that_differs_elsewhere_proves_nothing_as_before(self):
        proof = compared({"t": ("sum 19\n" + X64, "sum 20\n" + ARM64)}, again={"t": "sum 19\n" + X64})
        self.assertEqual(proof["different"], ["t"])
        self.assertEqual(proof["numbers_only"]["t"], [["sum 19", "sum 20"]])


class EarlierResultsReadAsTheyDid(unittest.TestCase):
    def test_new_results_are_made_under_rules_that_leave_the_times_out_as_v6_does(self):
        """v7 is v6 with one thing more (test_build_folder), and v8 is v7 with one more (test_helper_v28). For
        these lines the newest rules say what v6 says."""
        self.assertEqual(outcomes.OUTPUT_RULES, "valgrinds-own-lines-are-not-compared-v9")
        for pairs in ({"chrono-test": (X64, ARM64)}, {"t": ("sum 19\n" + X64, "sum 20\n" + ARM64)}, {"t": (X64, X64)}):
            with self.subTest(list(pairs)):
                now = compared(pairs, rules=outcomes.OUTPUT_RULES)
                self.assertEqual(now, compared(pairs) | {"rules": outcomes.OUTPUT_RULES})

    def test_a_result_made_under_an_earlier_rule_still_calls_the_times_a_difference(self):
        for rules in (None, "output-kept-in-part-is-not-compared-v2", "cmake-elapsed-times-v3",
                      "numbers-only-differences-shown-v4", V5):  # fmt: skip
            with self.subTest(rules):
                proof = compared({"t": (X64, ARM64)}, rules=rules)
                self.assertEqual(proof["different"], ["t"])
                self.assertNotIn("test_times", proof)

    def test_with_no_line_of_google_tests_v6_is_v5_word_for_word(self):
        cases = (
            {"queue": ("5 ns/iter\n", "9 ns/iter\n")},
            {"cmake": ("-- Configuring done (0.3s)\nsame\n", "-- Configuring done (0.2s)\nsame\n")},
            {"a": ("x\n", "x\n"), "b": ("x\n", "y\n")},
            {"endings": ("x\n", "x\r\n")},
        )
        for pairs in cases:
            with self.subTest(list(pairs)):
                again = {name: before for name, (before, _) in pairs.items()}
                self.assertEqual(compared(pairs, again=again), compared(pairs, again=again, rules=V5) | {"rules": V6})

    def test_from_the_records_of_a_run(self):
        """Read as the app reads a saved run: the tests CTest ran are found in the target's own record."""
        original = [
            dict(name="suite", phase="check", ctest_junit=junit({"chrono-test": X64, "os-test": "ok\n"})),
            dict(name="suite-again", phase="repeat", ctest_junit=junit({"chrono-test": X64, "os-test": "ok\n"})),
            dict(name="program", phase="check", stdout=X64, stderr="", exit_code=0),
        ]
        target = [
            dict(name="suite", phase="check", ctest_junit=junit({"chrono-test": ARM64, "os-test": "ok\n"})),
            dict(name="program", phase="check", stdout=ARM64, stderr="", exit_code=0),
        ]
        names = ["chrono-test", "os-test", "program"]
        for rules, different, timed in ((V6, ["program"], ["chrono-test"]), (V5, ["chrono-test", "program"], None)):
            by_ctest: set = set()
            left = outcomes.case_outputs(original, rules)
            right = outcomes.case_outputs(target, rules, None, by_ctest)
            self.assertEqual(by_ctest, {"chrono-test", "os-test"})
            proof = outcomes.compare_outputs(
                left, right, names, rules=rules, again=outcomes.second_outputs(original, rules), by_ctest=by_ctest
            )
            self.assertEqual((proof["different"], proof.get("test_times")), (different, timed))


def google_test(argv, step, plan):
    """Every test passes on both machines and prints as Google Test does; the times are other ones on ARM64."""
    outcome = PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        text = ARM64 if plan["platform"]["cpu"] == "arm64" else X64
        outcome.junit = outcome.junit.replace(
            'status="run">', 'status="run"><system-out>' + escape(text) + "</system-out>"
        )
    return outcome


def a_wrong_answer_too(argv, step, plan):
    outcome = google_test(argv, step, plan)
    if getattr(outcome, "junit", None) and plan["platform"]["cpu"] == "arm64":
        outcome.junit = outcome.junit.replace("[  PASSED  ] 2 tests.", "sum 20\n[  PASSED  ] 2 tests.")
    elif getattr(outcome, "junit", None):
        outcome.junit = outcome.junit.replace("[  PASSED  ] 2 tests.", "sum 19\n[  PASSED  ] 2 tests.")
    return outcome


PASSING = github.tests(TEST_NAMES)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheck(unittest.TestCase):
    """From Linux x64 to Linux ARM64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def test_a_check_that_differs_only_in_those_times_matches_and_says_what_was_left_out(self):
        value = self.start("linux-arm64", google_test)
        target = self.target(value)["document"]
        self.assertTrue(target["passed"])
        self.assertTrue(target["matched"])
        proof = target["output_comparison"]
        self.assertEqual(proof["rules"], outcomes.OUTPUT_RULES)
        self.assertEqual(proof["different"], [])
        self.assertEqual(sorted(proof["test_times"]), sorted(TEST_NAMES))
        self.assertNotIn("acceptable_difference", value, "nothing is left for a person to accept")
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        outcome = value["recorded_outcome"]
        self.assertTrue(outcome["matched"])
        self.assertEqual(outcome["heading"], "All %d checks matched on Linux ARM64" % len(TEST_NAMES))
        said = (
            "Google Test prints how long each test took. Those times differed in %s and %d more and were not compared."
            % (
                proof["test_times"][0],
                len(TEST_NAMES) - 1,
            )
        )
        self.assertIn(said, outcome["detail"])
        self.assertEqual(
            journey_report.outcome(value),
            "Recorded baseline and target checks matched · the times Google Test prints were not compared in %d checks"
            % len(TEST_NAMES),
        )

    def test_a_wrong_answer_beside_the_times_still_stops_the_check(self):
        value = self.start("linux-arm64", a_wrong_answer_too)
        target = self.target(value)["document"]
        self.assertFalse(target["passed"])
        proof = target["output_comparison"]
        self.assertEqual(sorted(proof["different"]), sorted(TEST_NAMES))
        self.assertEqual(proof["numbers_only"][proof["different"][0]], [["sum 19", "sum 20"]])
        self.assertEqual(value["state"]["stage"], "attention")

    def test_the_same_check_under_the_rules_before_stopped_on_the_times(self):
        """So the first self-test here can fail: this is what the real fmt run did."""
        with patch.object(outcomes, "OUTPUT_RULES", V5):
            value = self.start("linux-arm64", google_test)
        target = self.target(value)["document"]
        self.assertFalse(target["passed"])
        self.assertEqual(target["output_comparison"]["rules"], V5)
        self.assertEqual(sorted(target["output_comparison"]["different"]), sorted(TEST_NAMES))
        # Read again now, it says what it said: the rules it was made under are saved with it.
        again = self.target(self.status())["document"]["output_comparison"]
        self.assertEqual(again, target["output_comparison"])


if __name__ == "__main__":
    unittest.main()
