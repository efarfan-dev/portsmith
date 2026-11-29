"""Side-by-side comparison reuses tool evidence and keeps branch requests separate."""

import unittest
from unittest.mock import patch

from test_clang_analysis import AnalysisFixture

from mission_control_next.web_api import actions as api_actions
from mission_control_next import application as app
from mission_control_next.storage import settings, workflow_scope
from mission_control_next.workflow.workspace import comparison
from mission_control_next.workflow.records import journal


class OlderPageComparison(unittest.TestCase):
    def setUp(self):
        self.fixture = AnalysisFixture(self.addCleanup)
        self.workspace = self.fixture.workspace
        self.project = self.fixture.project
        app.configure_project(self.project, "linux-x64", "linux-arm64", workspace=self.workspace)
        self.claude = {"active": True, "id": "stand-in-claude", "model": "claude-stand-in"}
        settings.save(self.workspace, dict(settings.load(self.workspace), claude=self.claude))
        no_model = patch.object(comparison.claude, "_open", side_effect=AssertionError("no live provider request"))
        no_model.start()
        self.addCleanup(no_model.stop)

    def prepare(self):
        return comparison.prepare(self.workspace, self.project)

    def complete_shared_evidence(self):
        baseline = self.fixture.run_on_stand_in(self.fixture.baseline)
        analysis = self.fixture.run_on_stand_in(self.fixture.prepare())
        return baseline, analysis

    def create(self, review_hash):
        with patch.object(comparison.claude, "binding", return_value=self.claude):
            return comparison.create(self.workspace, self.project, review_hash, "Reviewer")

    def test_comparison_needs_both_the_frozen_original_and_completed_target_analysis(self):
        self.assertEqual(self.prepare().get("state"), "Shared original baseline required")
        self.fixture.run_on_stand_in(self.fixture.baseline)
        missing = self.prepare()
        self.assertFalse(missing["ready"])
        self.assertFalse(missing["model_requested"])
        self.assertEqual(missing["state"], "Shared target analysis required")
        analysis = self.fixture.prepare()
        self.assertEqual(self.prepare().get("state"), "Shared target analysis required")
        self.fixture.run_on_stand_in(analysis)
        ready = self.prepare()
        self.assertTrue(ready["ready"])
        self.assertFalse(ready["model_requested"])
        self.assertEqual(ready["context"]["conditions"]["analysis_plan"], analysis["id"])
        self.assertEqual(comparison.sessions(self.workspace, self.project), [])

    def test_stale_approval_and_changed_model_cannot_create_comparison_branches(self):
        self.complete_shared_evidence()
        before = self.prepare()
        with self.assertRaisesRegex(ValueError, "Review the exact original source"):
            self.create("0" * 64)
        changed = dict(self.claude, model="claude-different-stand-in")
        with patch.object(comparison.claude, "binding", return_value=changed):
            with self.assertRaisesRegex(ValueError, "Claude model changed"):
                comparison.create(self.workspace, self.project, before["review_sha256"], "Reviewer")
        self.assertEqual(comparison.sessions(self.workspace, self.project), [])
        self.assertEqual(self.fixture.client.dispatches, 2)

    def test_shared_evidence_remains_readable_but_branches_cannot_submit_it_again(self):
        baseline, analysis = self.complete_shared_evidence()
        prepared = self.prepare()
        result = self.create(prepared["review_sha256"])
        session = result["session"]["id"]
        self.assertEqual(self.create(prepared["review_sha256"])["session"]["id"], session)
        self.assertFalse(result["session"]["document"]["execution_authorized"])
        self.assertFalse(result["session"]["document"]["models_requested"])

        for provider in ("codex", "claude"):
            with self.subTest(provider=provider):
                plan_id = baseline["plan"]["id"]
                args = {"comparison": session, "branch": provider}
                evidence = api_actions.call(self.workspace, "evidence", dict(args, plan_id=plan_id))
                self.assertIn("comparison.json", [row["path"] for row in evidence])
                self.assertEqual(result["branches"][provider]["analysis"]["result"]["id"], analysis["result"]["id"])
                with self.assertRaisesRegex(ValueError, "shared evidence; its review/job must not be repeated"):
                    api_actions.call(
                        self.workspace,
                        "execute-baseline",
                        dict(
                            args,
                            plan_id=plan_id,
                            approved_hash=baseline["plan"]["document"]["review_sha256"],
                            actor="Reviewer",
                        ),
                    )
        self.assertEqual(len(comparison.sessions(self.workspace, self.project)), 1)
        self.assertEqual(self.fixture.client.dispatches, 2)

    def test_initial_provider_context_can_change_model_but_not_material_source_scope(self):
        self.complete_shared_evidence()
        session = self.create(self.prepare()["review_sha256"])["session"]["id"]
        context = {
            "revision_id": self.fixture.revision,
            "prompt_version": "stand-in",
            "model": "stand-in-codex",
            "client": "stand-in-cli",
            "source_files": {"src/main.cpp": "int main() { return 0; }"},
        }
        with workflow_scope.use(comparison.scope(self.workspace, session, "codex")):
            peer = journal.append(self.workspace, self.fixture.revision, "repair-request", {"context": context})[0]
        with workflow_scope.use(comparison.scope(self.workspace, session, "claude")):
            with self.assertRaises(ValueError):
                journal.get(self.workspace, peer["id"])
            counterpart = dict(context, model="stand-in-claude", client="stand-in-api")
            comparison.check_initial_context(self.workspace, {"context": counterpart})
            different_scope = dict(counterpart, source_files={})
            with self.assertRaisesRegex(ValueError, "Initial provider contexts differ"):
                comparison.check_initial_context(self.workspace, {"context": different_scope})
