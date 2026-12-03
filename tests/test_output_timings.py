"""Check which parts of nested CMake output affect current and saved results."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
from test_output_kept_in_part import REMOVED
from test_remote_build import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON

from mission_control_next import application
from mission_control_next.reports import outcomes
from mission_control_next.workflow.guided import journey, journey_execution
from mission_control_next.workflow.records import journal

V2 = "output-kept-in-part-is-not-compared-v2"
V3 = "cmake-elapsed-times-v3"
ORIGINAL = "-- Configuring done (0.3s)\n-- Generating done (0.1s)\nconfigure result: accepted\n"
TARGET = "-- Configuring done (0.2s)\n-- Generating done (0.2s)\nconfigure result: accepted\n"


def stop_unexpected(*args, **kwargs):
    raise AssertionError("The timing fixture uses only in-process stand-ins.")


def capture(workspace):
    """Save a check with nested CMake timings changing on the ARM target."""
    application.initialize(workspace)
    binding = github.connect(workspace)
    passing = github.tests(TEST_NAMES)

    def script(argv, step, plan):
        outcome = passing(argv, step, plan)
        if getattr(outcome, "junit", None):
            text = TARGET if plan["platform"]["cpu"] == "arm64" else ORIGINAL
            outcome.junit = outcome.junit.replace(
                'status="run">', 'status="run"><system-out>' + escape(text) + "</system-out>"
            )
        return outcome

    client = github.StandInGitHub(workspace, binding, script)
    project = application.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "CMake timings", workspace, draft=True)
    value = application.start_journey(
        project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace
    )
    run_id = value["id"]

    def decide(value, decision, **options):
        return journey.decide(workspace, run_id, value["decision_hash"], decision, PERSON, options=options, defer=True)

    def remote(workspace, root, value, token):
        return journey_execution.run(workspace, root, value, token=token, github=client)

    with (
        patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)),
        patch("mission_control_next.llvm_clang.local_analysis.analyze", return_value={"findings": [], "stages": []}),
        patch("mission_control_next.github.jobs.GitHub.api", side_effect=stop_unexpected),
        patch("mission_control_next.workflow.repairs.repair_delivery.launch", side_effect=stop_unexpected),
        patch.object(journey, "schedule", side_effect=stop_unexpected),
    ):
        decide(value, "baseline_capture", inspect_only=True)
        value = journey.advance(workspace, run_id, remote=remote)
        value = decide(value, "keep_after_analysis")
        decide(value, "test", review_failure=True)
        return journey.advance(workspace, run_id, remote=remote)


def comparison(before, after, *, errors=("", ""), codes=(0, 0), rules=V3):
    left = {"test": (before, errors[0], codes[0])}
    right = {"test": (after, errors[1], codes[1])}
    return outcomes.compare_outputs(left, right, ["test"], rules=rules)


class CMakeTimingOutput(unittest.TestCase):
    def test_configuring_elapsed_seconds_are_ignored(self):
        original = "-- Configuring done (0.3s)\nunchanged\n"
        target = "-- Configuring done (0.2s)\nunchanged\n"
        self.assertEqual(comparison(original, target), dict(complete=True, different=[], missing=[], rules=V3))

    def test_generating_elapsed_seconds_are_ignored(self):
        original = "Generating done (2s)\r\n"
        target = "Generating done (0.2s)\r\n"
        self.assertEqual(comparison("", "", errors=(original, target))["different"], [])

    def test_a_real_change_on_the_timing_line_still_counts(self):
        pairs = (
            ("-- Configuring done (0.3s)", "-- Generating done (0.2s)"),
            ("-- Configuring done (0.3s)", "Configuring done (0.2s)"),
            ("Configuring done (0.3s): 22 probes", "Configuring done (0.2s): 23 probes"),
            ("Configuring done (0.3s)", "Configuring done (0.2s) "),
            ("Configuring done (0.3s)\r\n", "Configuring done (0.2s)\n"),
            ("Configuring done (0.3s)", "Configuring done (0.2ms)"),
            ("printed: Generating done (0.3s)", "printed: Generating done (0.2s)"),
            ("Build finished (0.3s)", "Build finished (0.2s)"),
            ("Configuring done (0.3s)", "Configuring done ({elapsed}s)"),
        )
        for left, right in pairs:
            with self.subTest(left=left, right=right):
                self.assertEqual(comparison(left, right)["different"], ["test"])
        self.assertEqual(comparison(ORIGINAL, TARGET, codes=(0, 1))["different"], ["test"])

    def test_v2_retains_its_truncation_rule_and_compares_elapsed_time(self):
        truncated = (
            '<testsuite><testcase name="short" status="run"><system-out>'
            + escape(REMOVED)
            + "</system-out></testcase></testsuite>"
        )
        partly = set()
        stages = [dict(phase="check", ctest_junit=truncated)]
        self.assertEqual(outcomes.case_outputs(stages, V2, partly), {})
        self.assertEqual(partly, {"short"})
        self.assertEqual(comparison(ORIGINAL, TARGET, rules=V2)["different"], ["test"])
        self.assertEqual(comparison(ORIGINAL, TARGET, rules=None)["different"], ["test"])

    def test_new_result_names_its_rule_set_and_retains_the_observed_output(self):
        with TemporaryDirectory() as folder:
            status = capture(Path(folder))
        self.assertEqual(status["state"]["stage"], "complete")
        result = status["state"]["test_result"]
        self.assertTrue(result["matched"])
        # New results are made under the current rules; v4 sets CMake's times aside as v3 does.
        proof = dict(complete=True, different=[], missing=[], rules=outcomes.OUTPUT_RULES)
        self.assertEqual(result["output_comparison"], proof)
        self.assertEqual(status["recorded_outcome"]["output_comparison"], proof)
        self.assertIn(TARGET, result["stages"][-1]["ctest_junit"])

    def test_saved_v2_result_reopens_with_its_original_difference(self):
        with TemporaryDirectory() as folder:
            workspace = Path(folder)
            with patch.object(outcomes, "OUTPUT_RULES", V2):
                saved = capture(workspace)
            reopened = journey.status(workspace, saved["id"])
            old_target = next(r for r in saved["executions"] if r["document"]["label"] == "Target tests")
            self.assertEqual(journal.get(workspace, old_target["id"]), old_target)
            self.assertIn(old_target, reopened["executions"])
            original_outcome = outcomes.describe(
                reopened["root"]["document"],
                "linux-x64",
                reopened["candidate_revision"],
                [r["document"] for r in reopened["executions"]],
                None,
                None,
                False,
            )
        self.assertEqual(saved["state"]["stage"], "attention")
        self.assertFalse(old_target["document"]["passed"])
        proof = dict(complete=True, different=TEST_NAMES, missing=[], rules=V2)
        self.assertEqual(old_target["document"]["output_comparison"], proof)
        self.assertEqual(original_outcome["output_comparison"], proof)
        self.assertEqual(original_outcome["heading"], TEST_NAMES[0] + " differed on Linux ARM64")
