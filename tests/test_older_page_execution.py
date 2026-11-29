"""Exact approvals and evidence recovery at the older project page's execution boundary."""

import unittest
from unittest.mock import patch

from test_clang_analysis import AnalysisFixture

from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.runs import execution
from mission_control_next.workflow.records import journal


class ReviewedExecution(unittest.TestCase):
    def setUp(self):
        self.fixture = AnalysisFixture(self.addCleanup)
        self.workspace = self.fixture.workspace
        self.plan = self.fixture.baseline
        self.plan_id = self.plan["id"]
        self.review_hash = self.plan["document"]["review_sha256"]
        self.remote = self.fixture.client

    def test_wrong_review_hash_or_missing_actor_cannot_create_a_claim(self):
        bad_approvals = (("0" * 64, "Reviewer"), (self.review_hash, " "))
        for approve, actor in bad_approvals:
            with self.subTest(approve=approve, actor=actor):
                with self.assertRaisesRegex(ValueError, "exact review_sha256"):
                    execution.execute(self.workspace, self.plan_id, approve, actor=actor, github=self.remote)
                state = execution.reopen(self.workspace, self.plan_id)
                self.assertIsNone(state["decision"])
                self.assertIsNone(state["claim"])
        self.assertEqual(self.remote.dispatches, 0)
        approved = self.fixture.run_on_stand_in(self.plan)
        self.assertTrue(approved["evidence_verified"])
        for approve, actor in bad_approvals:
            with self.subTest(approve=approve, actor=actor, already_completed=True):
                with self.assertRaisesRegex(ValueError, "exact review_sha256"):
                    execution.execute(self.workspace, self.plan_id, approve, actor=actor, github=self.remote)
        self.assertEqual(execution.reopen(self.workspace, self.plan_id)["result"], approved["result"])
        self.assertEqual(self.remote.dispatches, 1)

    def test_lost_dispatch_acknowledgment_is_recovered_without_submitting_again(self):
        dispatch = self.remote.dispatch

        def lose_acknowledgment(request):
            dispatch(request)
            raise OSError("stand-in lost the dispatch acknowledgment")

        with patch.object(self.remote, "dispatch", side_effect=lose_acknowledgment) as send:
            with patch("mission_control_next.github.jobs.GitHub", return_value=self.remote):
                blocked = execution.start(self.workspace, self.plan_id, self.review_hash, actor="Reviewer", wait=False)
            self.assertEqual(blocked["state"], "Recovery required; inspect the saved problem and resume this plan")
            self.assertIn("lost the dispatch acknowledgment", blocked["last_error"]["message"])
            self.assertIsNotNone(blocked["claim"])
            self.assertIsNone(blocked["result"])

            recovered = execution.monitor(self.workspace, self.plan_id, timeout_seconds=0, github=self.remote)
            self.assertEqual(recovered["claim"], blocked["claim"])
            self.assertTrue(recovered["evidence_verified"])
            self.assertTrue(recovered["result"]["document"]["frozen"])
            self.assertNotIn("last_error", recovered)
            send.assert_called_once()
        history = journal.records(self.workspace, self.plan["revision_id"])
        errors = [row["id"] for row in history if row["kind"] == "error"]
        self.assertEqual(len(errors), 1)
        self.assertEqual([row["document"]["error_record"] for row in history if row["kind"] == "recovery"], errors)
        self.assertEqual(self.remote.dispatches, 1)

    def test_a_claim_with_an_observed_run_refuses_a_different_run_before_lookup(self):
        dispatch = self.remote.dispatch

        def leave_running(request):
            dispatch(request)
            for run in self.remote.runs.values():
                run.update(status="in_progress", conclusion=None)

        with patch.object(self.remote, "dispatch", side_effect=leave_running):
            waiting = self.fixture.run_on_stand_in(self.plan)
        run_id = waiting["run"]["id"]
        self.assertIsNone(waiting["result"])
        with patch.object(self.remote, "observe", side_effect=AssertionError("must refuse before lookup")) as observe:
            with self.assertRaisesRegex(ValueError, "claim already identifies a different run"):
                execution.reconcile(self.workspace, self.plan_id, github=self.remote, run_id=run_id + 1)
            observe.assert_not_called()
        self.assertEqual(execution.reopen(self.workspace, self.plan_id)["run"]["id"], run_id)
        self.assertEqual(self.remote.dispatches, 1)

    def test_successful_run_without_a_receipt_preserves_only_infrastructure_logs(self):
        self.remote.spoil = lambda archive: None
        saved = self.fixture.run_on_stand_in(self.plan)
        result = saved["result"]["document"]
        self.assertEqual(result["run"]["conclusion"], "success")
        self.assertFalse(result["frozen"])
        self.assertIsNone(result["evidence"])
        self.assertEqual(result["summary"]["outcome"], "worker_infrastructure_failure")
        self.assertIn("Unknown", result["summary"]["source_outcome"])
        self.assertNotIn("evidence_verified", saved)
        files = execution.evidence_files(self.workspace, self.plan_id)
        self.assertEqual(set(files), {"github.log"})
        self.assertEqual(sha256(files["github.log"]), result["logs_sha256"])
        with self.assertRaisesRegex(ValueError, "absent from this exact saved result"):
            execution.read_evidence(self.workspace, self.plan_id, "comparison.json")
