"""target build and verification have to keep the original evidence and the exact program."""

from copy import deepcopy
import unittest

import standin_github as github
from test_clang_analysis import AnalysisFixture
from test_remote_build import TEST_NAMES

from mission_control_next.github import wire
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.runs import execution, target


class RetainedTargetBuild(unittest.TestCase):
    def setUp(self):
        self.fixture = AnalysisFixture(self.addCleanup)
        self.workspace = self.fixture.workspace
        self.fixture.run_on_stand_in(self.fixture.baseline)
        self.analysis = self.fixture.prepare()

    def prepare_build(self):
        return target.prepare_build(self.workspace, self.fixture.project, analysis_plan=self.analysis["id"])

    def test_completed_compiler_failure_cannot_prepare_a_build_of_the_same_source(self):
        self.fixture.client.script = github.tests(TEST_NAMES, build_fails=True)
        saved = self.fixture.run_on_stand_in(self.analysis)["analysis"]
        self.assertTrue(saved["completed"])
        self.assertFalse(saved["compilation"]["succeeded"])
        with self.assertRaisesRegex(ValueError, "Review/accept the actual"):
            self.prepare_build()
        self.assertEqual(target.project_targets(self.workspace, self.fixture.revision), [])
        self.assertEqual(self.fixture.client.dispatches, 2)

    def test_verification_requires_a_completed_build_receipt_instead_of_analysis_or_a_plan(self):
        self.fixture.run_on_stand_in(self.analysis)
        build = self.prepare_build()
        for prior, message in (
            (self.analysis, "target-analysis artifacts cannot be used for verification"),
            (build, "successful authenticated target build and retained executable"),
        ):
            with self.subTest(kind=prior["kind"]), self.assertRaisesRegex(ValueError, message):
                target.prepare_verification(self.workspace, prior["id"])
        self.assertEqual(
            [saved["plan"]["id"] for saved in target.project_targets(self.workspace, self.fixture.revision)],
            [build["id"]],
        )
        self.assertEqual(self.fixture.client.dispatches, 2)

    def test_successful_processes_cannot_substitute_for_a_nonempty_executable_and_cleanup(self):
        self.fixture.run_on_stand_in(self.analysis)
        build = self.prepare_build()
        saved = self.fixture.run_on_stand_in(build)["build"]
        self.assertTrue(saved["succeeded"])
        files = execution.evidence_files(self.workspace, build["id"])
        report = wire.decode(files["comparison.json"])
        member = saved["executable"]["member"]
        self.assertTrue(files[member])
        for case in ("missing binary", "empty binary", "cleanup unconfirmed"):
            with self.subTest(case=case):
                evidence = dict(files)
                receipt = deepcopy(report)
                if case == "missing binary":
                    del evidence[member]
                elif case == "empty binary":
                    evidence[member] = b""
                else:
                    receipt["response"]["cleanup_confirmed"] = False
                projected = target.summarize_build(build["document"], receipt, evidence)
                self.assertFalse(projected["succeeded"])
                self.assertFalse(projected["verified"])
                self.assertFalse(projected["frozen"])

    def test_authenticated_verification_plan_cannot_name_different_retained_build_evidence(self):
        self.fixture.run_on_stand_in(self.analysis)
        build = self.prepare_build()
        self.fixture.run_on_stand_in(build)
        verify = target.prepare_verification(self.workspace, build["id"])
        _, retained = target.validate_binding(self.workspace, verify)
        self.assertEqual(retained["plan"]["id"], build["id"])

        for field in ("report_sha256", "artifact_sha256", "plan_sha256"):
            with self.subTest(field=field):
                changed = deepcopy(verify)
                request = changed["document"]["request"]
                reference = dict(request["build"], **{field: "0" * 64})
                changed["document"]["request"] = wire.request(
                    request["capture_plan"],
                    request["source_revision"],
                    "target-verify",
                    repository=request["repository"],
                    build=reference,
                )
                with self.assertRaisesRegex(IntegrityError, "Retained binary reference differs"):
                    target.validate_binding(self.workspace, changed)
        self.assertEqual(self.fixture.client.dispatches, 3)
