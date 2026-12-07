"""saved review and execution records have to keep their original scope and one-use claims."""

from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import standin_github as github
from test_clang_analysis import AnalysisFixture

from mission_control_next.web_api import server as api
from mission_control_next import application as app
from mission_control_next.baseline_creation import planner
from mission_control_next.ai.shared import runtime
from mission_control_next.storage import build_cache
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.records import journal
from mission_control_next.ai.shared import model_operations
from mission_control_next.workflow.repairs import revisions


class SavedArtifacts(unittest.TestCase):
    def test_a_valid_cached_archive_is_not_a_hit_for_a_different_key(self):
        fixture = AnalysisFixture(self.addCleanup)
        archive = BytesIO()
        with ZipFile(archive, "w") as bundle:
            bundle.writestr(
                "CMakeLists.txt",
                "cmake_minimum_required(VERSION 3.20)\nproject(demo C)\nadd_executable(demo main.c)\n"
                "enable_testing()\nadd_test(NAME runs COMMAND demo)\n",
            )
            bundle.writestr("main.c", "int main(void) { return 0; }\n")
        project = app.import_submission("demo.zip", archive.getvalue(), workspace=fixture.workspace)["project"]["id"]
        plan = planner.prepare(fixture.workspace, project, platform="linux-x64")
        fixture.client.script = github.tests(["runs"])
        fixture.run_on_stand_in(plan)
        cache = build_cache.store_build(fixture.workspace, plan["id"])
        key = cache["document"]["cache_key"]
        hit = build_cache.lookup(fixture.workspace, cache["id"], expected_key=key)
        self.assertTrue(hit["hit"])
        self.assertFalse(hit["fresh_build"])
        self.assertFalse(hit["fresh_behavior_check"])

        with patch.object(build_cache, "read", wraps=build_cache.read) as read:
            miss = build_cache.lookup(fixture.workspace, cache["id"], expected_key="0" * 64)
            self.assertFalse(miss["hit"])
            read.assert_not_called()
        self.assertEqual(fixture.client.dispatches, 1)

    def test_reopening_rejects_a_substituted_review_even_when_the_candidate_bytes_match(self):
        review = {"id": "accepted-review", "document": {"decision": "accept"}}
        proposal = {
            "id": "accepted-proposal",
            "sha256": "proposal-digest",
            "document": {
                "candidate_tree_sha256": "candidate-tree",
                "response": {"edits": [{"path": "main.c", "content": "reviewed bytes"}]},
            },
        }
        record = {
            "document": {
                "request_id": "saved-request",
                "review_id": review["id"],
                "proposal_id": proposal["id"],
                "proposal_sha256": proposal["sha256"],
                "base_revision": "original",
                "project_id": "saved-project",
            }
        }
        view = {"revision": {"parent_id": "original", "tree_sha256": "candidate-tree"}}

        def load(workspace, project, revision):
            if revision == "accepted":
                return view, {"main.c": b"reviewed bytes"}, b""
            return {}, {"main.c": b"original bytes"}, b""

        with patch.object(revisions.project_store, "_load", side_effect=load):
            with patch.object(revisions, "promotion", return_value=record):
                with patch.object(
                    revisions.repair_service, "reopen", return_value={"proposal": proposal, "review": review}
                ):
                    valid = revisions.reopen(None, "saved-project", "accepted")
                    self.assertFalse(valid["verified"])
                    review["id"] = "other-accepted-review"
                    with self.assertRaisesRegex(IntegrityError, "exact proposal/review/base"):
                        revisions.reopen(None, "saved-project", "accepted")


class OneUseModelRecords(unittest.TestCase):
    def test_cancel_signals_the_active_attempt_and_refuses_to_invoke_again(self):
        fixture = AnalysisFixture(self.addCleanup)
        document = {
            "context": {"revision_id": fixture.revision, "model": "stand-in-model"},
            "codex_connection": {"provider": "codex"},
        }
        record = journal.append(fixture.workspace, fixture.revision, "explanation-request", document)[0]
        with self.assertRaisesRegex(RuntimeError, "stand-in stopped"):
            with runtime.attempt(fixture.workspace, document) as (token, _):
                canceled = runtime.cancel(fixture.workspace, record["id"])
                self.assertTrue(canceled["canceled"])
                self.assertTrue(token.is_set())
                raise RuntimeError("stand-in stopped")

        with self.assertRaisesRegex(ValueError, "canceled before invocation"):
            with runtime.attempt(fixture.workspace, document):
                self.fail("a canceled saved request reached its provider callback")
        self.assertEqual(
            sum(row["kind"] == "provider-attempt" for row in journal.records(fixture.workspace, fixture.revision)),
            1,
        )

    def test_repeating_a_completed_operation_uses_its_saved_outcome_instead_of_starting_a_thread(self):
        fixture = AnalysisFixture(self.addCleanup)
        args = {"project": fixture.project, "revision": fixture.revision}

        def run_immediately(*, target, **unused):
            return SimpleNamespace(start=target)

        with patch.object(api, "call", return_value={"result": "stand-in response"}) as call:
            with patch.object(model_operations, "Thread", side_effect=run_immediately) as thread:
                first = model_operations.schedule(fixture.workspace, "request-explanation", args, "Reviewer")
                reopened = model_operations.schedule(fixture.workspace, "request-explanation", args, "Reviewer")
            self.assertIsNotNone(first["outcome"])
            self.assertEqual(reopened["outcome"], first["outcome"])
            self.assertFalse(reopened["active"])
            call.assert_called_once_with(fixture.workspace, "request-explanation", args)
            thread.assert_called_once()
