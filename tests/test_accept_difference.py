"""A person may accept a target run's difference when it is one harmless, named kind, and nothing wider.

Of the 21 real-library target runs that did not pass by 2 December, 10 differed from the original only in
line endings, in the .exe on a test program, or in a printed time. Each run said so, and each could only
fail. Now a person can accept such a difference. These self-tests try to get more accepted than that:
a real difference, a difference accepted as another kind, another run's difference, numbers with no reason
given. They also hold the result to what happened: the run did not match, and the result never says it did.

The remote runs are played by the stand-in GitHub (standin_github.py) and the model by a stand-in object;
nothing is built and nobody is asked.

A check that stopped before a difference could be accepted must read as it did. After this was merged, six
saved checks of ours showed the offer, and their saved messages had never mentioned it. The last group of
self-tests here makes a check the way it was saved before, and the way the first checks of 4 December 2026
were saved, and holds each to what its own saved state says.
"""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
from test_line_endings import hello_program
from test_numbers_only import QUEUE, stop_unexpected
from test_program_suffix import LINUX, WINDOWS, run, suite
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, answer

from mission_control_next import application
from mission_control_next.reports import journey_report
from mission_control_next.workflow.guided import journey, journey_execution

ENDINGS = "its line endings (\\r\\n against \\n)"
CONNECT_OR_KEEP = " Connect a provider for a repair proposal or keep this source."
REVIEW = " Review the recorded failure before requesting another proposal."
REFUSED = "every difference is one of these"


class InWordsOnly(dict):
    """What the first checks of 4 December 2026 saved: the offer was in the message, and nowhere else."""

    def __bool__(self):
        return True


PASSING = github.tests(TEST_NAMES)


def times(argv, step, plan):
    """Every test passes on both machines; each prints a measured time, which is not the same on ARM64."""
    outcome = PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        text = QUEUE[1] if plan["platform"]["cpu"] == "arm64" else QUEUE[0]
        outcome.junit = outcome.junit.replace(
            'status="run">', 'status="run"><system-out>' + escape(text) + "</system-out>"
        )
    return outcome


def no_change(context):
    return answer(context, [], decision="no_change")


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AcceptingADifference(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)
        self.binding = github.connect(self.workspace)
        for one in (
            patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(self.binding, None)),
            patch(
                "mission_control_next.llvm_clang.local_analysis.analyze", return_value={"findings": [], "stages": []}
            ),
            patch("mission_control_next.github.jobs.GitHub.api", side_effect=stop_unexpected),
            patch("mission_control_next.workflow.repairs.repair_delivery.launch", side_effect=stop_unexpected),
            patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
            patch.object(journey, "schedule", side_effect=stop_unexpected),
        ):
            one.start()
            self.addCleanup(one.stop)
        self.model = None

    def start(self, target, script, *, input_check=False, model=None, review=False):
        """A check up to its target run: `script` plays the build machines, `model` the AI when one is used.
        With `review`, the person asked to look at a failed run before anything else is done."""
        self.model = model
        self.client = github.StandInGitHub(self.workspace, self.binding, script)
        project = application.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Accept", self.workspace, draft=True
        )
        value = application.start_journey(
            project["project"]["id"], "linux-x64", target, "", "codex", None, None, self.workspace
        )
        self.run_id = value["root"]["id"]
        if input_check:
            # One check that runs the program itself, the kind a "hello" program has.
            self.decide("baseline_generate")
        self.decide("baseline_capture", **({} if model else {"inspect_only": True}))
        value = self.advance()
        if model:
            self.assertEqual(value["state"]["stage"], "tests", "the model proposed no change")
        else:
            self.decide("keep_after_analysis")
        self.decide("test", **({"review_failure": True} if review else {}))
        return self.advance()

    def status(self):
        return journey.status(self.workspace, self.run_id)

    def decide(self, decision, feedback="", **options):
        value = self.status()
        return journey.decide(
            self.workspace,
            self.run_id,
            value["decision_hash"],
            decision,
            PERSON,
            feedback,
            options=options or None,
            defer=True,
        )

    def advance(self):
        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=self.client)

        return journey.advance(self.workspace, self.run_id, remote=remote, provider=self.model)

    def target(self, value):
        return next(r for r in reversed(value["executions"]) if r["document"]["label"] == "Target tests")

    def accept(self, value, feedback="", **changed):
        offered = value["acceptable_difference"]
        self.decide(
            "accept_difference", feedback, **dict(dict(kind=offered["kind"], record=offered["record"]), **changed)
        )
        return self.advance()

    def hello(self, original="hello\n", target="hello\r\n", **more):
        return self.start("windows-x64", hello_program(original, target), input_check=True, **more)

    # ---- line endings ----

    def test_line_endings_are_offered_and_accepting_them_finishes_the_check(self):
        value = self.hello()
        target = self.target(value)
        self.assertEqual(
            value["acceptable_difference"],
            dict(kind="line_endings", record=target["id"], checks=["input_1"], what=ENDINGS),
        )

        done = self.accept(value)
        self.assertEqual(done["state"]["stage"], "complete")
        heading = "Only line endings differ on Windows x64 · accepted"
        self.assertEqual(done["state"]["outcome"], heading)
        self.assertEqual(done["recorded_outcome"]["heading"], heading)
        self.assertIn(
            PERSON + " accepted that the target differs from the original only in " + ENDINGS + ", in input_1.",
            done["recorded_outcome"]["detail"],
        )
        self.assertTrue(
            done["recorded_outcome"]["detail"].startswith("The ZIP contains the original source."),
            "an accepted difference does not begin with the start of each machine's output",
        )
        self.assertEqual(done["accepted_difference"]["actor"], PERSON)
        self.assertEqual(done["accepted_difference"]["record"], target["id"])
        self.assertNotIn("acceptable_difference", done, "nothing is left to accept")

    def test_an_accepted_run_is_never_said_to_have_matched(self):
        """The exact comparison is what happened. Accepting a difference adds a person's decision beside it."""
        done = self.accept(self.hello())
        target = self.target(done)["document"]
        self.assertFalse(target["passed"])
        self.assertFalse(target["matched"])
        self.assertFalse(done["recorded_outcome"]["matched"])
        self.assertFalse(done["state"]["verified"])
        self.assertEqual(done["recorded_outcome"]["accepted_difference"]["chosen_by"], PERSON)
        self.assertNotIn(
            "matched the original", journey_report.outcome(dict(done, state=dict(done["state"], stage="x")))
        )

    def test_the_report_and_its_files_say_who_accepted_what(self):
        done = self.accept(self.hello(), "Windows writes text files this way.")
        self.assertIn("Their reason: Windows writes text files this way.", done["recorded_outcome"]["detail"])
        document, raw = journey_report.read(self.workspace, done["state"]["downloads"]["pdf"])
        self.assertTrue(raw.startswith(b"%PDF"))
        self.assertEqual(document["outcome"], "Only line endings differ on Windows x64 · accepted")

    def test_with_no_model_chosen_the_message_names_the_choice_to_accept(self):
        """The first real run of this (termcolor) offered the difference while its message named two other choices."""
        value = self.hello()
        self.assertTrue(value["acceptable_difference"])
        self.assertTrue(value["state"]["message"].endswith(journey.ACCEPT_OR_CONNECT), value["state"]["message"])
        real = self.hello(target="hullo\r\n")
        self.assertNotIn("acceptable_difference", real)
        self.assertTrue(
            real["state"]["message"].endswith(" Connect a provider for a repair proposal or keep this source."),
            real["state"]["message"],
        )

    def test_a_real_difference_cannot_be_accepted(self):
        value = self.hello(target="hullo\r\n")
        self.assertNotIn("acceptable_difference", value)
        record = self.target(value)["id"]
        for kind in journey.ACCEPTABLE:
            with self.subTest(kind), self.assertRaisesRegex(ValueError, "every difference is one of these"):
                self.decide("accept_difference", "It is fine.", kind=kind, record=record)
        self.assertNotIn("accepted_difference", self.status())

    def test_a_difference_is_accepted_only_as_what_it_is_and_only_for_its_own_run(self):
        value = self.hello()
        offered = value["acceptable_difference"]
        refused = "every difference is one of these"
        for options in (
            dict(kind="numbers", record=offered["record"]),
            dict(kind="program_suffix", record=offered["record"]),
            dict(kind="line_endings", record="another-run"),
            dict(kind="line_endings"),
            dict(kind="line_endings", record=offered["record"], checks=["input_1", "input_2"]),
            {},
        ):
            with self.subTest(options), self.assertRaisesRegex(ValueError, refused):
                self.decide("accept_difference", **options)
        self.assertEqual(self.status()["state"]["stage"], "attention", "nothing was accepted")

    def test_a_run_that_passed_offers_nothing(self):
        value = self.hello(target="hello\n")
        self.assertTrue(self.target(value)["document"]["passed"])
        self.assertNotIn("acceptable_difference", value)
        self.assertNotIn("accepted_difference", value)

    def test_nothing_is_offered_in_a_check_shared_with_a_model_comparison(self):
        value = self.hello()
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        shared = dict(root, document=dict(root["document"], comparison_parent="first-run"))
        offered = journey._acceptable_difference(
            self.workspace, shared, value["state"], value["executions"], value["candidate_revision"]
        )
        self.assertIsNone(offered)
        self.assertIsNotNone(
            journey._acceptable_difference(
                self.workspace, root, value["state"], value["executions"], value["candidate_revision"]
            )
        )

    # ---- where a model would be asked next ----

    def test_a_model_is_not_asked_to_repair_a_difference_a_person_may_accept(self):
        model = StandInModel(no_change)
        value = self.hello(model=model)
        self.assertEqual(len(model.requests), 1, "asked once, before the target run, and not again after it")
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertTrue(value["state"]["message"].endswith(journey.ACCEPT_DIFFERENCE))
        self.assertIn("only in line endings", value["state"]["message"])
        done = self.accept(value)
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(len(model.requests), 1)

    def test_a_real_failure_still_goes_to_the_model(self):
        model = StandInModel(no_change)
        value = self.hello(target="hullo\r\n", model=model)
        self.assertEqual(len(model.requests), 2, "the failed target run was sent for a repair, as before")
        self.assertNotIn("acceptable_difference", value)

    # ---- a check that stopped before a difference could be accepted ----

    def refuses(self, value):
        """Nothing is offered, and asking for it anyway is refused and changes nothing."""
        self.assertNotIn("acceptable_difference", value)
        self.assertNotIn("acceptable_difference", self.status())
        with self.assertRaisesRegex(ValueError, REFUSED):
            self.decide("accept_difference", kind="line_endings", record=self.target(value)["id"])
        after = self.status()
        self.assertEqual(after["state"], value["state"])
        self.assertNotIn("accepted_difference", after)

    def test_a_check_saved_before_this_reads_as_it_did(self):
        """Before, such a check said that only line endings differed and named two choices. It still does."""
        with patch.object(journey, "_offer", return_value={}):
            older = self.hello()
        self.assertEqual(
            older["state"]["message"],
            "The target's output differed from the original only in line endings (\\r\\n against \\n), in input_1."
            + CONNECT_OR_KEEP,
        )
        self.assertNotIn("difference_offered", older["state"])
        self.refuses(older)
        # The same check made now is offered its difference, so this self-test can fail.
        self.assertTrue(self.hello()["acceptable_difference"])

    def test_a_reviewed_failure_saved_before_this_reads_as_it_did(self):
        with patch.object(journey, "_offer", return_value={}):
            older = self.hello(review=True)
        self.assertTrue(older["state"]["message"].endswith(REVIEW), older["state"]["message"])
        self.assertEqual(older["state"]["resume_stage"], "provider_selection")
        self.refuses(older)

    def test_a_reviewed_failure_made_now_is_offered_though_its_message_does_not_say_so(self):
        """Here only the state's own record says the offer was made. The words are about the review."""
        value = self.hello(review=True)
        self.assertTrue(value["state"]["message"].endswith(REVIEW), value["state"]["message"])
        self.assertIs(value["state"]["difference_offered"], True)
        self.assertEqual(value["acceptable_difference"]["kind"], "line_endings")
        self.assertEqual(self.accept(value)["state"]["stage"], "complete")

    def test_the_state_that_stops_a_check_records_the_offer(self):
        self.assertIs(self.hello()["state"]["difference_offered"], True)
        self.assertIs(self.hello(model=StandInModel(no_change))["state"]["difference_offered"], True)
        for real in (self.hello(target="hullo\r\n"), self.hello(target="hullo\r\n", review=True)):
            self.assertEqual(real["state"]["stage"], "attention")
            self.assertNotIn("difference_offered", real["state"])
            self.assertNotIn("acceptable_difference", real)

    def test_a_record_of_the_offer_does_not_make_a_real_difference_acceptable(self):
        """The record says an offer was made. What may be accepted is still worked out from the run itself."""
        with patch.object(journey, "_offer", return_value=dict(difference_offered=True)):
            value = self.hello(target="hullo\r\n")
        self.assertIs(value["state"]["difference_offered"], True)
        self.refuses(value)

    def test_the_first_checks_that_offered_in_their_message_alone_keep_the_offer(self):
        """Checks made on 4 December 2026, before the state recorded the offer."""
        with patch.object(journey, "_offer", return_value=InWordsOnly()):
            no_model = self.hello()
        self.assertTrue(no_model["state"]["message"].endswith(journey.OFFERED_IN_WORDS[1]))
        self.assertNotIn("difference_offered", no_model["state"])
        self.assertEqual(self.accept(no_model)["state"]["stage"], "complete")

        with patch.object(journey, "_offer", return_value={}):
            with_model = self.hello(model=StandInModel(no_change))
        self.assertTrue(with_model["state"]["message"].endswith(journey.OFFERED_IN_WORDS[0]))
        self.assertNotIn("difference_offered", with_model["state"])
        self.assertEqual(self.accept(with_model)["state"]["stage"], "complete")

    # ---- numbers ----

    def test_numbers_need_a_reason_because_a_wrong_answer_can_be_a_number_too(self):
        value = self.start("linux-arm64", times)
        offered = value["acceptable_difference"]
        self.assertEqual(offered["kind"], "numbers")
        self.assertEqual(sorted(offered["checks"]), sorted(TEST_NAMES))
        for empty in ("", "   "):
            with self.subTest(empty), self.assertRaisesRegex(ValueError, "Say why these numbers may differ"):
                self.decide("accept_difference", empty, kind="numbers", record=offered["record"])
        done = self.accept(value, "Each test prints how long it took.")
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(done["state"]["outcome"], "Only printed numbers differ on Linux ARM64 · accepted")
        self.assertIn("Their reason: Each test prints how long it took.", done["recorded_outcome"]["detail"])
        self.assertFalse(done["recorded_outcome"]["matched"])


class WhichDifferencesAreHarmless(unittest.TestCase):
    """harmless_difference, on results made by hand: the run's record is found among saved ones."""

    def found(self, result):
        saved = [dict(id="run-1", document=dict(plan_id="plan-1"))]
        with patch.object(journey, "_saved", return_value=saved):
            return journey.harmless_difference(Path("."), dict(id="root"), dict(result, plan_id="plan-1"))

    def test_the_exe_on_a_test_program_is_one(self):
        result = dict(run(suite(LINUX, WINDOWS)), passed=False)
        self.assertEqual(
            self.found(result), dict(kind="program_suffix", record="run-1", checks=["existing_ctest_suite"])
        )

    def test_a_run_that_passed_or_did_not_finish_is_not(self):
        suffix = run(suite(LINUX, WINDOWS))
        self.assertIsNone(self.found(dict(suffix, passed=True)))
        self.assertIsNone(self.found(dict(suffix, passed=False, evidence_failure=dict(message="kept too little"))))
        stopped = dict(suffix, passed=False, sanitizers=dict(report=dict(message="runtime error: load of value 72")))
        self.assertIsNone(self.found(stopped), "the sanitizer stopped it: that is not a harmless difference")
        self.assertIsNone(journey.harmless_difference(Path("."), dict(id="root"), None))

    def test_two_kinds_in_one_run_are_not_one_kind(self):
        """A run with the .exe in one suite and a different output in another is not only either."""
        mixed = dict(run(suite(LINUX, WINDOWS), different=["other"]), passed=False)
        self.assertIsNone(self.found(mixed))

    def test_the_words_that_offered_are_kept_as_they_were_saved(self):
        """Saved checks end with exactly these. Changing them here would take the offer from those checks."""
        self.assertEqual(
            journey.OFFERED_IN_WORDS,
            (
                " Accept this difference if it is the one you expect, or ask for a change.",
                " Accept this difference if it is the one you expect."
                " Connect a provider for a repair proposal or keep this source.",
            ),
        )

    def test_only_a_state_that_offered_counts(self):
        offered = journey._offered_when_it_stopped
        self.assertTrue(offered(dict(message="x", difference_offered=True)))
        for words in journey.OFFERED_IN_WORDS:
            self.assertTrue(offered(dict(message="The target differed." + words)))
            self.assertFalse(offered(dict(message=words + " More.")), "the offer ends the message")
        for state in (
            dict(message="The target failed. Connect a provider for a repair proposal or keep this source."),
            dict(message="Only line endings differed.", difference_offered="yes"),
            dict(message="Only line endings differed.", difference_offered=False),
            dict(),
        ):
            self.assertFalse(offered(state), state)

    def test_every_kind_has_words(self):
        self.assertEqual(set(journey.ACCEPTABLE), {"line_endings", "program_suffix", "numbers"})
        self.assertEqual(set(journey.ACCEPTED_SHORT), set(journey.ACCEPTABLE))


if __name__ == "__main__":
    unittest.main()
