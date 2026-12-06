"""Build helper v24: each check of the original is run a second time, after all of them.

Some of what a test prints changes from one run to the next on the same machine: a measured time, a random
seed, an address. Compared with the target, it looks like a difference between the two machines. On 3 and 4
December SPSCQueue printed "5 ns/iter", "7 ns/iter" and "7 ns/iter" on Linux x64, and "9 ns/iter", "12 ns/iter"
and "9 ns/iter" on ARM64, and each check could only say that numbers differed. With a second run of the
original, what changes by itself is known from the original alone.

The second run decides nothing else. Whether a check passed is its first run, and a second run that fails,
or is stopped, does not fail the original or stop the run.

v23 is archived as it was written. A request made for v23, or for any helper before it, has no second runs.

No compiler or build tool is started: the helper's own code writes every results package, and stand-in steps
leave the files a real build would.
"""

import importlib.util
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from xml.sax.saxutils import escape

import standin_github as github
from test_helper_v19 import PLATFORM, library, suite
from test_helper_v20 import built
from test_helper_v23 import produced
import test_line_endings as line_endings
from test_remote_build import TEST_NAMES, a_request, by_name, released
from test_switches_and_packages import packed

from mission_control_next import application
from mission_control_next.baseline_creation import observations
from mission_control_next.github import wire, worker
from mission_control_next.reports import outcomes
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey

V24 = "native-tests-run-twice-v24"
V23 = "native-whole-test-output-v23"
# v24 as it was installed on the build repository on 4 December 2026. It was archived when v25 was written.
INSTALLED_V24 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "ea0b91b0397c59141e081356074a283298ff9aa85c31f2ab87f0fd62f9e7ca2d",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "c5847f27b5a37d10809f959db1060373b7ead51c9f5eec6ab613168c2a8a1d70",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}
NAMES = ["t01", "t02", "t03"]
ARM64 = dict(os="linux", cpu="arm64")


class TheRelease(unittest.TestCase):
    def test_v24_and_v23_are_archives_and_v24_is_kept_exactly_as_it_was_installed(self):
        """When this was written v24 was the newest helper. v25 came after it, so v24 is an archive too."""
        self.assertIn(V24, worker.ARCHIVES)
        self.assertIn(V23, worker.ARCHIVES)
        self.assertEqual(released(V23).WORKER_RELEASE, V23)
        self.assertEqual(released(V24).WORKER_RELEASE, V24)
        files = worker.bundle("owner/repo", release=V24)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V24)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v24 = released(V23).LIMITS, released(V24).LIMITS
        self.assertEqual({k: v for k, v in with_v24.items() if k in before}, before, "no limit of v23 changed")
        self.assertEqual({k: v for k, v in with_v24.items() if k not in before}, dict(original_test_runs=2))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v24}, with_v24, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v23 is still known")
        self.assertIn(with_v24, wire.EARLIER_LIMITS, "and one made for v24")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)


class TheSecondRuns(unittest.TestCase):
    def setUp(self):
        self.files = library(3)
        self.config, self.checks = built(self.files), suite(NAMES)

    def request(self, rules=wire):
        return a_request(rules, self.files, self.config, self.checks, PLATFORM)

    def test_each_check_is_run_again_after_all_of_them(self):
        steps = wire.approved_steps(self.request())
        once = [s for s in steps if s["phase"] != "repeat"]
        again = [s for s in steps if s["phase"] == "repeat"]
        self.assertEqual(steps, once + again, "the second runs come last, so a first run is as it always was")
        first = [s for s in once if s["phase"] == "check"]
        self.assertEqual([s["name"] for s in again], [s["name"] + "-again" for s in first])
        self.assertTrue(again)
        for one, two in zip(first, again):
            self.assertEqual(two["stdin"], one["stdin"])
            self.assertEqual(two["argv"][:-1], one["argv"][:-1], "the same command")
            self.assertTrue(one["argv"][-1].endswith("/project-tests-junit.xml"))
            self.assertTrue(two["argv"][-1].endswith("/project-tests-again-junit.xml"), "its own record file")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.approved_steps(self.request()), steps, "both sides agree")

    def test_without_them_the_commands_are_v23s(self):
        request = self.request()
        older = self.request(released(V23))
        once = [s for s in wire.approved_steps(request) if s["phase"] != "repeat"]
        self.assertEqual(once, released(V23).approved_steps(older))

    def test_a_program_run_with_input_is_run_again_with_the_same_input(self):
        checks = [
            dict(name="adds", command=["{program}", "--sum"], inputs=dict(stdin="2 3\n"), behavior="Adds two numbers.")
        ]
        steps = wire.steps(self.files, self.config, checks, PLATFORM, "original", twice=True)
        first, second = by_name(steps)["adds"], by_name(steps)["adds-again"]
        self.assertEqual(first, second, "a program has no record file: the whole command is the same")
        self.assertEqual([s["stdin"] for s in steps if s["name"].startswith("adds")], ["2 3\n", "2 3\n"])

    def test_only_the_original_is_run_twice(self):
        for phase in ("target-check", "target-analysis", "target-build"):
            with self.subTest(phase):
                steps = wire.steps(self.files, self.config, self.checks, ARM64, phase, twice=True)
                self.assertFalse([s for s in steps if s["phase"] == "repeat"])

    def test_a_plan_shows_the_commands_it_always_did(self):
        """Nothing says a v24 helper will run it, so no plan, saved or new, reads differently."""
        commands = wire.steps(self.files, self.config, self.checks, PLATFORM, "original")
        self.assertFalse([s for s in commands if s["phase"] == "repeat"])
        self.assertEqual(commands, released(V23).steps(self.files, self.config, self.checks, PLATFORM, "original"))

    def test_a_request_made_for_v23_is_read_as_before(self):
        older = released(V23)
        request = self.request(older)
        self.assertEqual(request["capture_plan"]["runner"]["limits"], older.LIMITS)
        self.assertEqual(wire.validate(request), self.files)
        self.assertEqual(wire.approved_steps(request), older.approved_steps(request))
        self.assertFalse([s for s in wire.approved_steps(request) if s["phase"] == "repeat"])
        # The helper reads it the same way: it checks an original made by v23 when a target is run on v24.
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.approved_steps(request), older.approved_steps(request))

    def test_v24_does_not_run_a_request_made_for_v23(self):
        with self.assertRaises(ValueError) as refused:
            github.produce(self.request(released(V23)), 46000000501, github.tests(NAMES), {})
        self.assertIn("earlier build helper", str(refused.exception))

    def test_a_check_named_like_another_checks_second_run_is_refused(self):
        def check(name):
            return dict(name=name, command=["{program}"], inputs=dict(stdin=""), behavior="Runs the program.")

        with self.assertRaisesRegex(ValueError, "second run of another check"):
            wire.steps(self.files, self.config, [check("adds"), check("adds-again")], PLATFORM, "original", twice=True)
        wire.steps(self.files, self.config, [check("adds"), check("adds-again")], PLATFORM, "original")


class WhatASecondRunDecides(unittest.TestCase):
    """Through the helper's own code: the second run is recorded, and decides nothing."""

    def setUp(self):
        self.files = library(3)
        self.request = a_request(wire, self.files, built(self.files), suite(NAMES), PLATFORM)

    def run_with(self, second, run_id):
        """A run whose first runs all pass; `second(outcome)` changes what each second run gives."""
        passing = github.tests(NAMES)
        seen = []

        def script(argv, step, plan):
            outcome = passing(argv, step, plan)
            seen.append(step["name"])
            return second(outcome) if step["phase"] == "repeat" else outcome

        report, returned = produced(self.request, run_id, script)
        return report, returned, seen

    def stage(self, report, name):
        return next(s for s in report["response"]["stages"] if s["name"] == name)

    def test_both_runs_are_recorded_and_both_sides_accept_the_result(self):
        report, returned, seen = self.run_with(lambda outcome: outcome, 46000000502)
        self.assertEqual(seen[-2:], ["project-tests", "project-tests-again"])
        first, again = self.stage(report, "project-tests"), self.stage(report, "project-tests-again")
        self.assertEqual((first["phase"], again["phase"]), ("check", "repeat"))
        self.assertTrue(first["ctest_junit"] and again["ctest_junit"], "each run has its own record")
        self.assertTrue(wire.verify_response(self.request, report, returned))
        summary = observations.summarize(self.request, report)
        self.assertTrue(summary["frozen"])
        self.assertEqual([o["name"] for o in summary["observations"]], ["project-tests"], "one result for each check")
        self.assertEqual(summary["suites"]["project-tests"]["count"], 3)

    def test_a_second_run_that_fails_does_not_fail_the_original(self):
        def fails(outcome):
            outcome.exit_code = 8
            outcome.junit = outcome.junit.replace(
                '<testcase name="t02" classname="t02" status="run">',
                '<testcase name="t02" classname="t02" status="fail"><failure message="Failed"/>',
            )
            return outcome

        report, returned, _ = self.run_with(fails, 46000000503)
        again = self.stage(report, "project-tests-again")
        self.assertEqual((again["exit_code"], again["state"]), (8, "failed"), "what happened is recorded")
        self.assertTrue(wire.verify_response(self.request, report, returned))
        summary = observations.summarize(self.request, report)
        self.assertTrue(summary["frozen"], "the first run of every check passed")
        self.assertEqual(summary["outcome"], "baseline_captured")

    def test_a_first_run_that_fails_still_fails_it(self):
        failing = github.tests(NAMES, failing=["t02"])
        report, returned = produced(self.request, 46000000504, failing)
        self.assertTrue(wire.verify_response(self.request, report, returned))
        summary = observations.summarize(self.request, report)
        self.assertFalse(summary["frozen"])
        self.assertEqual(summary["outcome"], "test_failure")

    def test_a_second_run_whose_process_was_not_cleaned_up_still_counts(self):
        report, _, _ = self.run_with(lambda outcome: outcome, 46000000505)
        stages = [dict(s, child_reaped=False) if s["phase"] == "repeat" else s for s in report["response"]["stages"]]
        changed = dict(report, response=dict(report["response"], stages=stages))
        self.assertFalse(observations.summarize(self.request, changed)["frozen"])


# (name, the original's first run, its second run, the target, whether the target differs only by itself)
CASES = (
    ("a measured time", "took 5 ns/iter\nsum 19\n", "took 7 ns/iter\nsum 19\n", "took 9 ns/iter\nsum 19\n", True),
    ("an answer beside a time", "took 5 ns, sum 19\n", "took 7 ns, sum 19\n", "took 9 ns, sum 275\n", False),
    ("the same twice on the original", "sum 19\n", "sum 19\n", "sum 275\n", False),
    ("the same number twice by chance", "t=5\n", "t=5\n", "t=9\n", False),
    ("a line more", "a\nt=1\n", "a\nt=2\n", "a\nt=3\nb\n", False),
    ("a line ending", "t=1\n", "t=2\n", "t=3\r\n", False),
    ("an address", "at 0x7ffd12ab\n", "at 0x7ffe98cd\n", "at 0xffff1234\n", True),
    ("a date and time", "2026-12-04 01:02:03 ok\n", "2026-12-04 01:02:09 ok\n", "2026-12-04 01:07:44 ok\n", True),
    ("two fields", "5 ns, 12 ms, ok\n", "6 ns, 14 ms, ok\n", "9 ns, 30 ms, ok\n", True),
    ("a word between two fields", "5 ns, 12 ms, ok\n", "6 ns, 14 ms, ok\n", "9 us, 30 ms, ok\n", False),
    ("another shape the second time", "took 1 min 3 s to run\n", "took 59 s to run\n", "took 2 min 1 s to run\n", True),
    (
        "another shape, another ending",
        "took 1 min 3 s to run\n",
        "took 59 s to run\n",
        "took 2 min 1 s to fail\n",
        False,
    ),
    ("another shape, another start", "took 1 min 3 s\n", "took 59 s\n", "needed 2 min 1 s\n", False),
    ("a second line that is stable", "t=5\nok\n", "t=6\nok\n", "t=9\nfailed\n", False),
)


class TheRule(unittest.TestCase):
    """`set_aside(first, again, target)`: the target differs only where the original differs from itself."""

    def test_each_kind_of_output(self):
        for name, first, again, target, by_itself in CASES:
            with self.subTest(name):
                lines = wire.set_aside(first, again, target)
                self.assertEqual(bool(lines), by_itself)
                if not by_itself:
                    self.assertIsNone(lines, "a difference of another kind is never an empty list")

    def test_the_same_output_is_no_difference(self):
        self.assertEqual(wire.set_aside("t=5\n", "t=6\n", "t=5\n"), [])
        self.assertEqual(wire.set_aside("t=5\n", None, "t=5\n"), [])
        self.assertIsNone(wire.set_aside("t=5\n", None, "t=9\n"), "no second run proves nothing")

    def test_the_lines_that_show_it_are_given_three_at_most_and_cut(self):
        first = "".join("t=%d %s\n" % (n, "x" * 300) for n in range(5))
        again = first.replace("t=", "t=1")
        target = first.replace("t=", "t=2")
        lines = wire.set_aside(first, again, target)
        self.assertEqual(len(lines), wire.SET_ASIDE_LINES)
        self.assertEqual([len(part) for part in lines[0]], [160, 160, 160])
        self.assertEqual([part[:5] for part in lines[0]], ["t=0 x", "t=10 ", "t=20 "])

    def test_the_helper_and_the_app_decide_the_same(self):
        """The rule is written twice, in the helper and in the app. On the cases above and on 3,000 made-up
        outputs both give the same answer."""
        made_up = random.Random(24)
        words = ["t=5", "t=7", "t=9", "ok", "sum 19", "sum 275", " ", ", ", "0x7f", "ns", "\n", "\r\n", "1:02", "-"]

        def text():
            return "".join(made_up.choice(words) for _ in range(made_up.randint(0, 9)))

        triples = [(first, again, target) for _, first, again, target, _ in CASES]
        for _ in range(3000):
            first = text()
            triples.append((first, made_up.choice([first, text()]), made_up.choice([first, text()])))
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for triple in triples:
                self.assertEqual(module.ci.set_aside(*triple), wire.set_aside(*triple), triple)
        allowed = sum(1 for triple in triples if wire.set_aside(*triple))
        self.assertGreater(allowed, 20, "the made-up outputs reach both answers")
        self.assertGreater(sum(1 for triple in triples if wire.set_aside(*triple) is None), 20)


def junit(texts):
    cases = "".join(
        '<testcase name="%s" classname="%s" status="run"><system-out>%s</system-out></testcase>' % (n, n, escape(t))
        for n, t in texts.items()
    )
    return '<?xml version="1.0"?>\n<testsuite name="s" tests="%d" failures="0">%s</testsuite>\n' % (len(texts), cases)


class WhatIsSetAside(unittest.TestCase):
    """The app's comparison under its newest rules, from the stages of a run."""

    V5 = "what-changes-by-itself-is-set-aside-v5"
    FIRST, AGAIN, THERE = "took 5 ns/iter\nsum 19\n", "took 7 ns/iter\nsum 19\n", "took 9 ns/iter\nsum 19\n"

    def original(self, first, again):
        return [
            dict(name="tests", phase="check", ctest_junit=junit(first)),
            dict(name="tests-again", phase="repeat", ctest_junit=junit(again)),
        ]

    def compared(self, first, again, there, rules=None):
        rules = rules or self.V5
        stages = self.original(first, again)
        left = outcomes.case_outputs(stages, rules)
        right = outcomes.case_outputs([dict(name="tests", phase="check", ctest_junit=junit(there))], rules)
        second = outcomes.second_outputs(stages, rules)
        return outcomes.compare_outputs(left, right, sorted(first), rules=rules, again=second)

    def test_new_results_are_made_under_rules_that_set_aside_what_v5_does(self):
        """This said new results are made under v5. They are made under v6 now, which leaves out one thing more
        (the times Google Test prints), and under v7 after that (the name of the build helper's folder). Every
        self-test here runs under v5 by name and under the newest rules, and must read the same: none of their
        outputs has such a line or names that folder. Nor does any hold a byte kept as its number, which v8
        does not take for a number."""
        self.assertEqual(outcomes.OUTPUT_RULES, "valgrinds-own-lines-are-not-compared-v9")
        cases = (
            ({"queue": self.FIRST}, {"queue": self.AGAIN}, {"queue": self.THERE}),
            ({"queue": self.FIRST}, {"queue": self.FIRST}, {"queue": self.THERE}),
            ({"queue": self.FIRST}, {"queue": self.AGAIN}, {"queue": "took 9 ns/iter\nsum 20\n"}),
        )
        for first, again, there in cases:
            now = self.compared(first, again, there, rules=outcomes.OUTPUT_RULES)
            self.assertEqual(now, self.compared(first, again, there) | {"rules": outcomes.OUTPUT_RULES})

    def test_a_second_run_is_read_as_the_first_is_and_is_not_one_of_the_checks(self):
        stages = self.original({"queue": self.FIRST}, {"queue": self.AGAIN})
        self.assertEqual(outcomes.case_outputs(stages, self.V5), {"queue": (self.FIRST, "", 0)})
        self.assertEqual(outcomes.second_outputs(stages, self.V5), {"queue": (self.AGAIN, "", 0)})

    def test_a_check_that_differs_only_by_itself_is_listed_and_not_counted_as_different(self):
        proof = self.compared(
            {"queue": self.FIRST, "plain": "ok\n"},
            {"queue": self.AGAIN, "plain": "ok\n"},
            {"queue": self.THERE, "plain": "ok\n"},
        )
        self.assertEqual((proof["different"], proof["missing"], proof["complete"]), ([], [], True))
        self.assertEqual(
            proof["changes_by_itself"], {"queue": [["took 5 ns/iter", "took 7 ns/iter", "took 9 ns/iter"]]}
        )
        self.assertNotIn("numbers_only", proof)

    def test_any_other_difference_is_counted_as_before(self):
        wrong = "took 9 ns/iter\nsum 275\n"
        proof = self.compared({"queue": self.FIRST}, {"queue": self.AGAIN}, {"queue": wrong})
        self.assertEqual(proof["different"], ["queue"])
        self.assertNotIn("changes_by_itself", proof)
        same_twice = self.compared({"queue": self.FIRST}, {"queue": self.FIRST}, {"queue": self.THERE})
        self.assertEqual(same_twice["different"], ["queue"])
        self.assertEqual(same_twice["numbers_only"], {"queue": [["took 5 ns/iter", "took 9 ns/iter"]]})

    def test_a_result_made_under_earlier_rules_reads_as_it_did(self):
        """A saved result names the rules it was made under. Under v4 a second run changes nothing."""
        v4 = "numbers-only-differences-shown-v4"
        proof = self.compared({"queue": self.FIRST}, {"queue": self.AGAIN}, {"queue": self.THERE}, rules=v4)
        self.assertEqual(proof["different"], ["queue"])
        self.assertNotIn("changes_by_itself", proof)

    def test_a_second_run_that_ended_differently_proves_nothing(self):
        stages = self.original({"queue": self.FIRST}, {"queue": self.AGAIN})
        stages[1]["ctest_junit"] = stages[1]["ctest_junit"].replace(
            "</testcase>", '<failure message="Failed"/></testcase>'
        )
        left = outcomes.case_outputs(stages, self.V5)
        right = outcomes.case_outputs(
            [dict(name="tests", phase="check", ctest_junit=junit({"queue": self.THERE}))], self.V5
        )
        second = outcomes.second_outputs(stages, self.V5)
        self.assertEqual(second["queue"][2], 1)
        proof = outcomes.compare_outputs(left, right, ["queue"], rules=self.V5, again=second)
        self.assertEqual(proof["different"], ["queue"])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheck(unittest.TestCase):
    """From Linux x64 to Windows x64, each run through the helper's own code. Six of the project's tests and one
    program run with input each print a line that holds a time."""

    # A check started as test_line_endings starts one. The class is not imported by name: its own self-tests
    # would then be run a second time from this file.
    setUp = line_endings.LineEndingsInARun.setUp
    status = line_endings.LineEndingsInARun.status
    decide = line_endings.LineEndingsInARun.decide
    settle = line_endings.LineEndingsInARun.settle

    def printing(self, first, again, there, second_exit=0):
        """`second_exit` is how each second run on the original ends; every other run ends with 0."""
        plain = github.tests(TEST_NAMES)

        def script(argv, step, plan):
            windows = plan["platform"]["os"] == "windows"
            text = there if windows else again if step["phase"] == "repeat" else first
            code = second_exit if step["phase"] == "repeat" else 0
            if step["name"].startswith("input_"):
                return github.Outcome(stdout=text.encode(), exit_code=code)
            outcome = plain(argv, step, plan)
            if code and getattr(outcome, "junit", None):
                outcome.exit_code = code
            if getattr(outcome, "junit", None):
                for name in TEST_NAMES:
                    mark = 'name="%s" classname="%s" status="run">' % (name, name)
                    self.assertIn(mark, outcome.junit)
                    outcome.junit = outcome.junit.replace(mark, mark + "<system-out>" + escape(text) + "</system-out>")
            return outcome

        return script

    def to_the_target(self, first, again, there, second_exit=0):
        script = self.printing(first, again, there, second_exit)
        value = self.settle(script)
        self.assertEqual(value["state"]["resume_stage"], "provider_selection", "the original passed")
        self.decide("keep_after_analysis")
        self.decide("test", options={"review_failure": True})
        value = self.settle(script)
        runs = {r["document"]["label"]: r["document"] for r in value["executions"]}
        return value, runs["Original baseline"], runs["Target tests"]

    def test_a_time_that_changes_by_itself_is_set_aside_and_the_check_matches(self):
        value, original, target = self.to_the_target(
            "took 5 ns/iter\nsum 19\n", "took 7 ns/iter\nsum 19\n", "took 9 ns/iter\nsum 19\n"
        )
        self.assertEqual(
            [s["name"] for s in original["stages"] if s["phase"] == "repeat"],
            ["existing_ctest_suite-again", "input_1-again"],
        )
        self.assertTrue(target["passed"])
        self.assertTrue(target["matched"])
        proof = target["output_comparison"]
        self.assertEqual((proof["different"], proof["missing"]), ([], []))
        self.assertEqual(set(proof["changes_by_itself"]), {*TEST_NAMES, "input_1"})
        self.assertEqual(
            proof["changes_by_itself"]["input_1"], [["took 5 ns/iter", "took 7 ns/iter", "took 9 ns/iter"]]
        )
        # The helper compared the program's output on GitHub's machine and set the same line aside.
        row = next(r for r in target["comparison"]["checks"] if r["name"] == "input_1")
        self.assertTrue(row["matched"])
        self.assertEqual(row["changes_by_itself"], {"stdout": [["took 5 ns/iter", "took 7 ns/iter", "took 9 ns/iter"]]})
        self.assertIn("on its own second run is set aside", target["comparison"]["policy"])
        self.assertEqual(value["state"]["stage"], "complete")
        said = value["recorded_outcome"]
        self.assertTrue(said["matched"])
        self.assertEqual(said["heading"], "All 7 checks matched on Windows x64")
        self.assertIn("changes from one run to the next on Linux x86-64 itself", said["detail"])
        self.assertIn("(“took 5 ns/iter”, then “took 7 ns/iter”; Windows x64 printed “took 9 ns/iter”)", said["detail"])
        self.assertIn("and 6 more printed", said["detail"])
        from mission_control_next.reports import journey_report

        before_packaging = dict(value, state=dict(value["state"], stage="packaging", test_result=target))
        self.assertEqual(
            journey_report.outcome(before_packaging),
            "Recorded baseline and target checks matched · "
            "part of what 7 checks printed changes by itself and was not compared",
        )

    def test_a_wrong_answer_beside_the_time_still_fails_the_check(self):
        value, _, target = self.to_the_target(
            "took 5 ns/iter\nsum 19\n", "took 7 ns/iter\nsum 19\n", "took 9 ns/iter\nsum 275\n"
        )
        self.assertFalse(target["passed"])
        self.assertEqual(set(target["output_comparison"]["different"]), {*TEST_NAMES, "input_1"})
        self.assertNotIn("changes_by_itself", target["output_comparison"])
        row = next(r for r in target["comparison"]["checks"] if r["name"] == "input_1")
        self.assertFalse(row["matched"])
        self.assertNotIn("changes_by_itself", row)
        self.assertEqual(value["state"]["stage"], "attention")

    def test_second_runs_that_fail_stop_nothing_and_prove_nothing_for_a_program(self):
        """Both second runs end with an error. Each is still run and recorded, the original still passes, and
        the target is still run. A program whose second run ended differently is compared exactly."""
        value, original, target = self.to_the_target(
            "took 5 ns/iter\n", "took 7 ns/iter\n", "took 9 ns/iter\n", second_exit=3
        )
        again = [(s["name"], s["exit_code"]) for s in original["stages"] if s["phase"] == "repeat"]
        self.assertEqual(again, [("existing_ctest_suite-again", 3), ("input_1-again", 3)], "neither stopped the run")
        self.assertTrue(original["passed"])
        row = next(r for r in target["comparison"]["checks"] if r["name"] == "input_1")
        self.assertFalse(row["matched"], "the helper set nothing aside")
        self.assertNotIn("changes_by_itself", row)
        self.assertIn("input_1", target["output_comparison"]["different"])
        self.assertFalse(target["passed"])

    def test_a_time_the_original_printed_the_same_twice_is_still_a_difference(self):
        """Nothing shows it changes by itself, so it is said as before: only numbers differ, and the run fails."""
        value, _, target = self.to_the_target("took 5 ns/iter\n", "took 5 ns/iter\n", "took 9 ns/iter\n")
        self.assertFalse(target["passed"])
        self.assertEqual(set(target["output_comparison"]["numbers_only"]), {*TEST_NAMES, "input_1"})
        self.assertIn("only in numbers it printed", value["state"]["message"])


class WhoHasToUpdate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)

    def connect(self, release=None):
        binding = github.connect(self.workspace)
        if release:
            files = worker.bundle(github.REPOSITORY["full_name"], release=release)
            binding["worker"]["files"] = {name: sha256(raw) for name, raw in files.items()}
            settings.save(self.workspace, dict(settings.load(self.workspace), github=binding))

    def start(self):
        view = application.import_submission("library.zip", packed(library(30)), "Library", self.workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )

    def second_runs(self, value):
        return [s["name"] for s in value["execution_scope"]["commands"] if s["phase"] == "repeat"]

    def test_nobody_has_to_update_from_v23_or_v22(self):
        for release in (None, V23, "native-results-that-fit-v22"):
            with self.subTest(release or V24):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])

    def test_a_check_is_sent_to_a_v23_or_v22_helper_with_that_helpers_own_commands(self):
        from unittest.mock import patch

        from test_whole_check import PERSON
        from mission_control_next.workflow.guided import journey_execution

        for release in (V23, "native-results-that-fit-v22"):
            with self.subTest(release), tempfile.TemporaryDirectory() as folder:
                self.workspace = Path(folder)
                application.initialize(self.workspace)
                self.connect(release)
                binding = settings.load(self.workspace)["github"]
                value = self.start()
                with patch(
                    "mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)
                ):
                    journey.decide(
                        self.workspace,
                        value["id"],
                        value["decision_hash"],
                        "baseline_capture",
                        PERSON,
                        options={"inspect_only": True},
                        defer=True,
                    )
                    value = journey.status(self.workspace, value["id"])
                    root = journey.journal.get(self.workspace, value["id"], "journey")
                    plan = journey_execution.prepare(self.workspace, root, value)["document"]
                self.assertEqual(plan["limits"], released(release).LIMITS)
                self.assertFalse([s for s in plan["commands"] if s["phase"] == "repeat"])

    def test_the_second_runs_are_shown_only_when_the_connected_helper_will_do_them(self):
        self.connect()
        with_v24 = self.start()
        self.assertEqual(self.second_runs(with_v24), ["existing_ctest_suite-again"])
        self.assertFalse(
            [s for s in with_v24["plan"]["commands"] if s["phase"] == "repeat"], "the saved plan is as it was"
        )

        self.connect(V23)
        with_v23 = journey.status(self.workspace, with_v24["id"])
        self.assertEqual(self.second_runs(with_v23), [])
        kept = by_name(with_v23["execution_scope"]["commands"])["existing_ctest_suite"]
        self.assertIn("--test-output-size-passed", kept, "v23 keeps what a passing test prints, as before")

    def test_with_no_helper_connected_the_commands_are_the_plans_own(self):
        value = self.start()
        self.assertEqual(value["execution_scope"]["commands"], value["plan"]["commands"])


if __name__ == "__main__":
    unittest.main()
