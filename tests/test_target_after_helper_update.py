"""a target run that left no results can go again once the build helper is updated, and not before.

7 Dec 2026: cargs' fixed source went to Windows and the helper stopped with an error of its own. v32
fixed the helper, but the check said "review an updated worker" and offered no way to. the only way
on was a whole new check.

these self-tests play that on the stand-in machines, then try to get a second target run without a
new helper, from another connection, from a run that did leave results, and from a check that stopped
some other way.

the whole checks use the stand-in GitHub (standin_github.py); nothing's built, nobody's asked.
"""

import unittest
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_why_a_check_stopped as stopped

from mission_control_next.storage import settings
from mission_control_next.web_api.public_data import safe_message
from mission_control_next.workflow.guided import journey, journey_execution
from mission_control_next.workflow.records import journal

REFUSED = journey.TARGET_NEEDS_UPDATED_HELPER


@stopped.whole_check
class AfterTheHelperIsUpdated(unittest.TestCase):
    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def helper_dies_on_the_target(self):
        """the target's run leaves no results and its log has the helper's error, and the check stops the
        way the app stops it.
        """
        real = github.produce

        def helper_dies(request, run, script, artifacts):
            archive, printed = real(request, run, script, artifacts)
            return archive, printed + stopped.TRACEBACK if stopped.on_windows(request["capture_plan"]) else printed

        with (
            patch.object(github, "produce", helper_dies),
            patch.object(github, "StandInGitHub", stopped.NoResultsFromTheTarget),
        ):
            with self.assertRaises(ValueError) as error:
                self.start("windows-x64", accept.PASSING)
        return self.stop_like_the_app(error.exception)

    def stop_like_the_app(self, error):
        # what journey.schedule writes when advance raises.
        saved = self.status()
        journey._event(
            self.workspace,
            journal.get(self.workspace, self.run_id, "journey"),
            "attention",
            safe_message(error, self.workspace),
            no_retry=True,
            candidate_revision=saved["candidate_revision"],
            resume_stage=saved["state"]["stage"],
            changed=saved["state"].get("changed", False),
        )
        return self.status()

    def update_helper(self, **changed):
        # the same files under a new commit: the app tells helpers apart by the whole saved worker.
        self.binding["worker"] = dict(self.binding["worker"], commit="f" * 40)
        self.binding.update(changed)
        settings.save(self.workspace, dict(settings.load(self.workspace), github=self.binding))

    def refused(self, decision, words=REFUSED, **options):
        with self.assertRaises(ValueError) as error:
            self.decide(decision, **options)
        self.assertEqual(str(error.exception), words)

    def test_the_stopped_check_offers_nothing_while_the_helper_is_the_same(self):
        value = self.helper_dies_on_the_target()
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "testing"))
        self.assertIn("review an updated worker", value["state"]["message"])
        self.assertIs(value["execution_scope"]["updated_target"], False)
        self.refused("review_updated_target")
        self.refused("test", "This action does not match the current decision.")

    def test_after_the_update_the_target_runs_again_with_the_new_helper(self):
        self.helper_dies_on_the_target()
        first = journal.records(self.workspace, self.status()["root"]["revision_id"])
        first_plan = next(r for r in reversed(first) if r["kind"] == "journey-execution-plan")
        self.update_helper()
        value = self.status()
        self.assertIs(value["execution_scope"]["updated_target"], True)
        self.refused("review_updated_target", anything="else")
        value = self.decide("review_updated_target")
        self.assertEqual(value["state"]["stage"], "tests")
        self.assertEqual(value["state"]["message"], journey.TARGET_WITH_UPDATED_HELPER)
        self.assertNotIn("updated_target", value["execution_scope"], "the offer goes once it's taken")
        # the same build repo (it keeps the original's results), now with the new helper, which works.
        self.client.commit, self.client.spoil = self.binding["worker"]["commit"], None
        self.decide("test")
        value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertIs(self.target(value)["document"]["passed"], True)
        plans = [
            r
            for r in journal.records(self.workspace, value["root"]["revision_id"])
            if r["kind"] == "journey-execution-plan"
        ]
        self.assertEqual(plans[-1]["document"]["binding"]["worker"]["commit"], "f" * 40, "sent with the new helper")
        self.assertNotEqual(plans[-1]["id"], first_plan["id"])
        self.assertEqual(len(value["failures"]), 1, "the run that left nothing is still on record")

    def test_another_connection_is_not_an_update(self):
        self.helper_dies_on_the_target()
        self.update_helper(id="another-connection")
        self.assertIs(self.status()["execution_scope"]["updated_target"], False)
        self.refused("review_updated_target")

    def test_a_target_that_left_results_is_not_offered_this(self):
        value = self.start("windows-x64", accept.PASSING)
        self.update_helper()
        self.assertNotIn("updated_target", self.status()["execution_scope"])
        self.assertEqual(value["state"]["stage"], "complete")
        self.refused("review_updated_target", "This action does not match the current decision.")

    def test_a_target_that_github_never_started_is_not_offered_this(self):
        with patch.object(github, "StandInGitHub", stopped.NoResultsFromTheTarget):
            with self.assertRaises(ValueError) as error:
                self.start("windows-x64", accept.PASSING)
        # the same records, but the check said something else: a new check, not this.
        value = self.stop_like_the_app(ValueError("GitHub did not start this build, so nothing was built or tested."))
        self.update_helper()
        self.assertNotIn("updated_target", self.status()["execution_scope"])
        self.assertIn("review an updated worker", str(error.exception), "the records are the same either way")
        self.refused("review_updated_target")
        self.assertEqual(value["state"]["stage"], "attention")

    def test_the_words_alone_are_not_enough(self):
        # the same message, but the run's records hold no "left no results".
        words = (
            "GitHub finished without a final worker receipt. Inspect the retained run logs or review an updated worker."
        )
        with (
            patch.object(github, "StandInGitHub", stopped.NoResultsFromTheTarget),
            patch.object(journey_execution, "_record_missing_results", side_effect=ValueError(words)),
        ):
            with self.assertRaises(ValueError) as error:
                self.start("windows-x64", accept.PASSING)
        value = self.stop_like_the_app(error.exception)
        self.assertEqual(value["state"]["message"], words)
        self.update_helper()
        self.assertNotIn("updated_target", self.status()["execution_scope"])
        self.refused("review_updated_target")

    def test_a_run_of_other_source_is_not_this_ones(self):
        value = self.helper_dies_on_the_target()
        # the check now stands on another revision than the run that left nothing.
        journey._event(
            self.workspace,
            journal.get(self.workspace, self.run_id, "journey"),
            "attention",
            value["state"]["message"],
            no_retry=True,
            candidate_revision="another-revision",
            resume_stage="testing",
        )
        self.update_helper()
        self.assertNotIn("updated_target", self.status()["execution_scope"])
        self.refused("review_updated_target")


if __name__ == "__main__":
    unittest.main()
