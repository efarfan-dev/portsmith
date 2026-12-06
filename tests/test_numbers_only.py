"""A target whose output differs from the original's only in numbers it printed: the run names the lines.

On 3 December SPSCQueue printed "5 ns/iter" on Linux x64 and "9 ns/iter" on ARM64, and frozen printed
"Randomness seeded to: 2295212100" and then "... 993165613". Everything else they printed was the same, and
each run said only "The target failed". Under the v4 output rules a result also names those lines. The
verdict does not change: the outputs differ, and a wrong answer can be a number too.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
from test_remote_build import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON

from mission_control_next import application
from mission_control_next.reports import outcomes
from mission_control_next.workflow.guided import journey, journey_execution

V3 = "cmake-elapsed-times-v3"
V4 = "numbers-only-differences-shown-v4"
V5 = "what-changes-by-itself-is-set-aside-v5"
QUEUE = ("SPSCQueue test\n5 ns/iter\nok\n", "SPSCQueue test\n9 ns/iter\nok\n")
SEED = ("Randomness seeded to: 2295212100\nall passed\n", "Randomness seeded to: 993165613\nall passed\n")


def shown(before, after, *, codes=(0, 0), errors=("", "")):
    return outcomes.numbers_only((before, errors[0], codes[0]), (after, errors[1], codes[1]))


def comparison(pairs, rules=V4):
    left = {name: (before, "", 0) for name, (before, _) in pairs.items()}
    right = {name: (after, "", 0) for name, (_, after) in pairs.items()}
    return outcomes.compare_outputs(left, right, list(pairs), rules=rules)


class OnlyNumbersDiffer(unittest.TestCase):
    def test_a_time_and_a_seed_are_named_line_by_line(self):
        self.assertEqual(shown(*QUEUE), [["5 ns/iter", "9 ns/iter"]])
        self.assertEqual(shown(*SEED), [["Randomness seeded to: 2295212100", "Randomness seeded to: 993165613"]])
        self.assertEqual(shown("", "", errors=("took 0.25 s\r\n", "took 1.5 s\r\n")), [["took 0.25 s", "took 1.5 s"]])

    def test_anything_else_that_differs_is_not_only_numbers(self):
        for before, after in (
            ("5 ns/iter\n", "5 us/iter\n"),
            ("5 ns/iter\n", "5  ns/iter\n"),
            ("5 ns/iter\n", "5 ns/iter\nextra\n"),
            ("result 5\n", "result -5\n"),
            ("1\n2\n", "2\n1\nx\n"),
            ("5 ns/iter\n", "5 ns/iter\r\n"),
            ("value 5\n", "value five\n"),
        ):
            with self.subTest(before=before, after=after):
                self.assertEqual(shown(before, after), [])

    def test_a_different_exit_status_or_no_difference_is_not_named(self):
        self.assertEqual(shown(*QUEUE, codes=(0, 1)), [])
        self.assertEqual(shown(QUEUE[0], QUEUE[0]), [])
        self.assertEqual(outcomes.numbers_only(("1\n", None, 0), ("2\n", "", 0)), [])

    def test_at_most_three_lines_each_cut_short(self):
        before = "".join("step %d took 1 ms\n" % n for n in range(6))
        after = "".join("step %d took 2 ms\n" % n for n in range(6))
        self.assertEqual(len(shown(before, after)), outcomes.NUMBER_LINES)
        long = shown("x" * 300 + " 1\n", "x" * 300 + " 2\n")
        self.assertEqual([len(line) for line in long[0]], [160, 160])

    def test_stdout_and_stderr_must_each_differ_only_in_numbers(self):
        self.assertEqual(shown("1\n", "2\n", errors=("warning\n", "error\n")), [])
        self.assertEqual(shown("1\n", "2\n", errors=("3\n", "4\n")), [["1", "2"], ["3", "4"]])


class TheComparison(unittest.TestCase):
    def test_the_verdict_is_the_same_and_the_lines_are_added(self):
        proof = comparison({"queue": QUEUE, "frozen": SEED})
        self.assertEqual(proof["different"], ["queue", "frozen"])
        self.assertFalse(proof["missing"])
        self.assertEqual(proof["numbers_only"]["queue"], [["5 ns/iter", "9 ns/iter"]])
        self.assertEqual(proof["rules"], V4)

    def test_only_checks_that_differ_only_in_numbers_are_named(self):
        proof = comparison({"queue": QUEUE, "word": ("ok\n", "fail\n"), "same": ("x\n", "x\n")})
        self.assertEqual(proof["different"], ["queue", "word"])
        self.assertEqual(set(proof["numbers_only"]), {"queue"})

    def test_no_key_when_nothing_differs_only_in_numbers(self):
        self.assertNotIn("numbers_only", comparison({"word": ("ok\n", "fail\n")}))
        self.assertNotIn("numbers_only", comparison({"same": ("x\n", "x\n")}))

    def test_a_result_made_under_earlier_rules_reads_as_it_did(self):
        for rules in (V3, "output-kept-in-part-is-not-compared-v2", None):
            with self.subTest(rules=rules):
                proof = comparison({"queue": QUEUE}, rules=rules)
                self.assertNotIn("numbers_only", proof)
                self.assertEqual(proof["different"], ["queue"])

    def test_v4_still_sets_cmake_times_aside_as_v3_does(self):
        before = "-- Configuring done (0.3s)\nunchanged\n"
        after = "-- Configuring done (0.2s)\nunchanged\n"
        self.assertEqual(
            comparison({"cmake": (before, after)}), comparison({"cmake": (before, after)}, rules=V3) | {"rules": V4}
        )
        self.assertEqual(comparison({"cmake": (before, after)})["different"], [])

    def test_new_results_are_made_under_rules_that_name_the_lines_as_v4_does(self):
        """Up to helper v23 this said new results are made under v4. v5 came with helper v24: it also sets aside
        what the original prints differently on its own second run. With no second run it is v4 word for word.
        v6 came after the first real run of fmt with v24: it also leaves out the times Google Test prints, for a
        test CTest ran. v7 came after the first real run of cJSON with helper v26: it also reads past the name of
        the build helper's folder. v8 came with helper v28: the two digits of a byte kept as its number are not a
        number. None of these outputs has such a line, names that folder or holds such a byte, so they read under
        the newest rules as under v5, as held below."""
        self.assertEqual(outcomes.OUTPUT_RULES, "valgrinds-own-lines-are-not-compared-v9")
        for pairs in ({"queue": QUEUE, "frozen": SEED}, {"queue": QUEUE, "other": ("ok\n", "fail\n")}):
            self.assertEqual(comparison(pairs, rules=V5), comparison(pairs) | {"rules": V5})
            now = comparison(pairs, rules=outcomes.OUTPUT_RULES)
            self.assertEqual(now, comparison(pairs, rules=V5) | {"rules": outcomes.OUTPUT_RULES})


def failed(proof, unmatched=()):
    checks = [dict(name=name, matched=name not in unmatched) for name in ("queue", "frozen")]
    return dict(passed=False, output_comparison=proof, comparison=dict(matched=not unmatched, checks=checks))


class TheWords(unittest.TestCase):
    def test_every_difference_only_in_numbers_is_said_with_a_line(self):
        said = journey.numbers_only_words(failed(comparison({"queue": QUEUE, "frozen": SEED})))
        self.assertIn("only in numbers it printed, in queue, frozen", said)
        self.assertIn("“5 ns/iter” against “9 ns/iter”", said)
        self.assertIn("a wrong answer can be a number too", said)

    def test_any_other_difference_keeps_the_words_it_had(self):
        cases = {
            "another output differs": failed(comparison({"queue": QUEUE, "frozen": ("ok\n", "fail\n")})),
            "a check is missing": failed(dict(comparison({"queue": QUEUE}), missing=["frozen"])),
            "a check did not match": failed(comparison({"queue": QUEUE}), unmatched=("frozen",)),
            "made under v3": failed(comparison({"queue": QUEUE}, rules=V3)),
            "nothing differs": failed(comparison({"queue": ("x\n", "x\n")})),
            "no result": None,
        }
        for case, result in cases.items():
            with self.subTest(case=case):
                self.assertIsNone(journey.numbers_only_words(result))

    def test_a_check_that_differed_only_in_numbers_may_also_be_unmatched(self):
        said = journey.numbers_only_words(failed(comparison({"queue": QUEUE}), unmatched=("queue",)))
        self.assertIsNotNone(said)


class TheOutcome(unittest.TestCase):
    def outcome(self, rules):
        junit = '<testsuite><testcase name="queue" status="run"><system-out>%s</system-out></testcase></testsuite>'
        stages = lambda text: [dict(name="ctest", phase="check", exit_code=0, ctest_junit=junit % escape(text))]
        root = dict(target="linux-arm64", revision_id="r1")
        original = dict(label="Original baseline", authenticated=True, source_revision="r1", stages=stages(QUEUE[0]))
        target = dict(
            label="Target tests",
            authenticated=True,
            source_revision="r1",
            stages=stages(QUEUE[1]),
            output_comparison=dict(rules=rules),
            suites=dict(s=dict(names=["queue"])),
        )
        with patch.object(outcomes, "check_statuses", return_value=[dict(name="queue", status="Passed")]):
            return outcomes.describe(root, "linux-x64", "r1", [original, target], None, None, False)

    def test_a_v4_result_shows_the_lines_that_differ(self):
        said = self.outcome(V4)
        self.assertEqual(said["heading"], "queue differed on Linux ARM64")
        self.assertTrue(
            said["detail"].startswith(
                "Only numbers differ. Linux x86-64 printed “5 ns/iter”; Linux ARM64 printed “9 ns/iter”."
            )
        )

    def test_a_v3_result_shows_the_start_of_each_output_as_before(self):
        said = self.outcome(V3)
        self.assertEqual(said["heading"], "queue differed on Linux ARM64")
        self.assertTrue(said["detail"].startswith("Linux x86-64 returned SPSCQueue test"))
        self.assertNotIn("numbers_only", said["output_comparison"])


def stop_unexpected(*args, **kwargs):
    raise AssertionError("This check uses only in-process stand-ins.")


class AWholeCheck(unittest.TestCase):
    def run_check(self, **test_options):
        with TemporaryDirectory() as folder:
            workspace = Path(folder)
            application.initialize(workspace)
            binding = github.connect(workspace)
            passing = github.tests(TEST_NAMES)

            def script(argv, step, plan):
                outcome = passing(argv, step, plan)
                if getattr(outcome, "junit", None):
                    text = QUEUE[1] if plan["platform"]["cpu"] == "arm64" else QUEUE[0]
                    outcome.junit = outcome.junit.replace(
                        'status="run">', 'status="run"><system-out>' + escape(text) + "</system-out>"
                    )
                return outcome

            client = github.StandInGitHub(workspace, binding, script)
            project = application.import_submission(
                EXAMPLE.name, EXAMPLE.read_bytes(), "Numbers", workspace, draft=True
            )
            value = application.start_journey(
                project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace
            )
            run_id = value["id"]

            def decide(value, decision, **options):
                return journey.decide(
                    workspace, run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
                )

            def remote(workspace, root, value, token):
                return journey_execution.run(workspace, root, value, token=token, github=client)

            with (
                patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)),
                patch(
                    "mission_control_next.llvm_clang.local_analysis.analyze",
                    return_value={"findings": [], "stages": []},
                ),
                patch("mission_control_next.github.jobs.GitHub.api", side_effect=stop_unexpected),
                patch("mission_control_next.workflow.repairs.repair_delivery.launch", side_effect=stop_unexpected),
                patch.object(journey, "schedule", side_effect=stop_unexpected),
            ):
                decide(value, "baseline_capture", inspect_only=True)
                value = journey.advance(workspace, run_id, remote=remote)
                value = decide(value, "keep_after_analysis")
                decide(value, "test", **test_options)
                return journey.advance(workspace, run_id, remote=remote)

    def test_the_run_names_the_lines_and_still_fails(self):
        status = self.run_check(review_failure=True)
        self.assertEqual(status["state"]["stage"], "attention")
        target = next(r["document"] for r in status["executions"] if r["document"]["label"] == "Target tests")
        self.assertFalse(target["passed"])
        # This named v5 when v5 was the newest. A new result names the newest rules, whichever they are.
        self.assertEqual(target["output_comparison"]["rules"], outcomes.OUTPUT_RULES)
        self.assertEqual(set(target["output_comparison"]["numbers_only"]), set(TEST_NAMES))
        message = status["state"]["message"]
        self.assertIn("only in numbers it printed", message)
        self.assertIn("“5 ns/iter” against “9 ns/iter”", message)
        self.assertIn("Review the recorded failure", message)

    def test_a_run_waiting_for_a_model_names_the_lines(self):
        # How the real checks of 3 December ran: no model chosen, so the run stops and asks for one.
        status = self.run_check()
        self.assertEqual(status["state"]["stage"], "attention")
        message = status["state"]["message"]
        self.assertIn("only in numbers it printed", message)
        self.assertIn("“5 ns/iter” against “9 ns/iter”", message)
        self.assertIn("Connect a provider", message)


if __name__ == "__main__":
    unittest.main()
