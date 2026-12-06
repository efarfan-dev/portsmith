"""A person who approves a target run may accept, then, a difference in line endings or in the .exe on test
programs, and nothing wider.

On 5 December 2026 cJSON was the first real check to finish on Windows after a person chose Microsoft's
compiler and the build's libraries. It took a third choice after the run: the .exe on its test programs, which
every Windows run of it will have. Line endings are the same story for a program checked by what it prints.
A person who knows this about Windows can now say so when they approve the run. If that is then the run's
only difference, the check goes on to its downloads, and the result says what differed and who accepted it
before the run.

These self-tests try to get more accepted than that: a real difference beside it, another kind than the one
named, numbers, a kind named for another run or by another decision, a check shared with a model comparison,
an approval that named nothing. They also hold a run that was accepted this way to never being called a match.

The whole checks use the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import test_accept_difference as accept
import test_build_folder as folder

from mission_control_next.reports import journey_report
from mission_control_next.workflow.guided import journey

PERSON = accept.PERSON
ENDINGS, SUFFIX = journey.ACCEPTABLE["line_endings"], journey.ACCEPTABLE["program_suffix"]
ONLY_THE_EXE = folder.with_exe(folder.prints_the_same)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class SaidWhenTheRunWasApproved(unittest.TestCase):
    """From Linux x64 to Windows x64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    take = accept.AcceptingADifference.accept

    def begin(self, script, *, ahead=None, input_check=False, model=None, review=False):
        """A check through its target run. `ahead` is what the person accepts as they approve that run."""
        self.model = model
        self.client = accept.github.StandInGitHub(self.workspace, self.binding, script)
        project = accept.application.import_submission(
            accept.EXAMPLE.name, accept.EXAMPLE.read_bytes(), "Ahead", self.workspace, draft=True
        )
        value = accept.application.start_journey(
            project["project"]["id"], "linux-x64", "windows-x64", "", "codex", None, None, self.workspace
        )
        self.run_id = value["root"]["id"]
        if input_check:
            self.decide("baseline_generate")
        self.decide("baseline_capture", **({} if model else {"inspect_only": True}))
        value = self.advance()
        if not model:
            self.decide("keep_after_analysis")
        options = dict(review_failure=True) if review else {}
        if ahead is not None:
            options["accept_if_only"] = ahead
        self.approval = self.decide("test", **options)
        return self.advance()

    def hello(self, target="hello\r\n", **more):
        return self.begin(accept.hello_program("hello\n", target), input_check=True, **more)

    def finish(self, value):
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        return value

    def stages(self, value):
        return [event["document"]["stage"] for event in value["events"]]

    def decisions(self):
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        return journey._saved(self.workspace, root, "journey-decision")

    # ---- it finishes, and says so ----

    def test_line_endings_accepted_before_the_run_do_not_stop_the_check(self):
        done = self.finish(self.hello(ahead=["line_endings"]))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertNotIn("attention", self.stages(done)[self.stages(done).index("testing") :], "it never waited")
        heading = "Only line endings differ on Windows x64 · accepted"
        self.assertEqual((done["state"]["outcome"], done["recorded_outcome"]["heading"]), (heading, heading))
        said = (
            PERSON + " said before the run that a difference only in " + ENDINGS + " is accepted. "
            "The target differs from the original only in that, in input_1."
        )
        self.assertIn(said, done["recorded_outcome"]["detail"])
        self.assertNotIn(" accepted that the target differs", done["recorded_outcome"]["detail"])
        target = self.target(done)
        accepted = done["accepted_difference"]
        self.assertEqual(
            (accepted["kind"], accepted["record"], accepted["checks"], accepted["actor"], accepted["reason"]),
            ("line_endings", target["id"], ["input_1"], PERSON, ""),
        )
        self.assertIs(accepted["before_the_run"], True)
        approval = next(r for r in self.decisions() if r["id"] == accepted["decision"])
        self.assertEqual(
            (approval["document"]["decision"], approval["document"]["accept_if_only"]), ("test", ["line_endings"])
        )
        self.assertNotIn("acceptable_difference", done, "nothing is left to accept")

    def test_the_checks_view_says_why_each_check_counts_as_different(self):
        """A run that stops a check records which checks differ only this way. One that does not stop must too:
        the first real run of this (argh, 5 December 2026) showed its check as "Different" and no more."""
        done = self.finish(self.hello(ahead=["line_endings"]))
        self.assertEqual(done["line_endings"], {self.target(done)["id"]: ["input_1"]})
        self.assertNotIn("program_suffix", done)
        suffix = self.finish(self.begin(ONLY_THE_EXE, ahead=["program_suffix"]))
        self.assertEqual(suffix["program_suffix"], {self.target(suffix)["id"]: ["existing_ctest_suite"]})
        self.assertNotIn("line_endings", suffix)

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_and_the_page_shows_it(self):
        done = self.finish(self.hello(ahead=["line_endings"]))
        row = folder.rows(done)["input_1"]
        self.assertEqual((row["status"], row["words"]), ("different", "Line endings differ"))
        suffix = self.finish(self.begin(ONLY_THE_EXE, ahead=["program_suffix"]))
        for name, row in folder.rows(suffix).items():
            with self.subTest(name):
                self.assertEqual((row["status"], row["words"]), ("different", "Only the .exe differs"))

    def test_a_run_accepted_this_way_is_never_said_to_have_matched(self):
        done = self.finish(self.hello(ahead=["line_endings"]))
        target = self.target(done)["document"]
        self.assertFalse(target["passed"])
        self.assertFalse(target["matched"])
        self.assertFalse(done["recorded_outcome"]["matched"])
        self.assertFalse(done["state"]["verified"])
        self.assertEqual(
            done["recorded_outcome"]["accepted_difference"],
            dict(kind="line_endings", checks=["input_1"], chosen_by=PERSON, before_the_run=True),
        )
        self.assertNotIn(
            "matched the original", journey_report.outcome(dict(done, state=dict(done["state"], stage="x")))
        )

    def test_the_report_and_its_files_say_it_was_accepted_before_the_run(self):
        done = self.finish(self.hello(ahead=["line_endings"]))
        document, raw = journey_report.read(self.workspace, done["state"]["downloads"]["pdf"])
        self.assertTrue(raw.startswith(b"%PDF"))
        self.assertEqual(document["outcome"], "Only line endings differ on Windows x64 · accepted")
        again = self.status()
        self.assertEqual(again["accepted_difference"], done["accepted_difference"], "read again, it says the same")
        self.assertEqual(again["recorded_outcome"], done["recorded_outcome"])

    def test_the_exe_on_test_programs_accepted_before_the_run(self):
        done = self.finish(self.begin(ONLY_THE_EXE, ahead=["program_suffix"]))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(done["state"]["outcome"], "Only the .exe on test programs differs on Windows x64 · accepted")
        self.assertIn(
            PERSON + " said before the run that a difference only in " + SUFFIX + " is accepted.",
            done["recorded_outcome"]["detail"],
        )
        self.assertFalse(done["recorded_outcome"]["matched"])

    def test_both_may_be_named_and_the_one_the_run_has_is_accepted(self):
        for named in (["line_endings", "program_suffix"], ["program_suffix", "line_endings"]):
            with self.subTest(named):
                done = self.finish(self.begin(ONLY_THE_EXE, ahead=named))
                self.assertEqual(done["accepted_difference"]["kind"], "program_suffix")
                saved = [r["document"] for r in self.decisions()]
                self.assertEqual(
                    [d["accept_if_only"] for d in saved if d["decision"] == "test"],
                    [["line_endings", "program_suffix"]],
                    "kept in one order, whatever order they were named in",
                )

    def test_a_model_is_not_asked_about_it_and_a_review_is_not_waited_for(self):
        model = accept.StandInModel(accept.no_change)
        done = self.finish(self.hello(ahead=["line_endings"], model=model, review=True))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(len(model.requests), 1, "asked once, before the target run, and not again after it")
        self.assertIs(done["accepted_difference"]["before_the_run"], True)

    # ---- and nothing wider ----

    def test_a_real_difference_still_stops_the_check(self):
        value = self.hello(target="hullo\r\n", ahead=["line_endings", "program_suffix"])
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("accepted_difference", value)
        self.assertNotIn("acceptable_difference", value)
        self.assertTrue(value["state"]["message"].startswith("The target failed."), value["state"]["message"])

    def test_another_kind_than_the_one_named_stops_and_is_offered_as_before(self):
        value = self.hello(ahead=["program_suffix"])
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual(value["acceptable_difference"]["kind"], "line_endings")
        self.assertNotIn("accepted_difference", value)
        done = self.finish(self.take(value))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertNotIn("before_the_run", done["accepted_difference"], "this one was accepted after the run")
        self.assertIn(PERSON + " accepted that the target differs", done["recorded_outcome"]["detail"])
        self.assertNotIn("said before the run", done["recorded_outcome"]["detail"])

    def test_an_approval_that_names_nothing_is_as_it_always_was(self):
        value = self.hello()
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual(value["acceptable_difference"]["kind"], "line_endings")
        saved = [r["document"] for r in self.decisions()]
        self.assertTrue(all("accept_if_only" not in d for d in saved))

    def test_a_run_with_no_difference_has_nothing_accepted(self):
        done = self.finish(self.hello(target="hello\n", ahead=["line_endings", "program_suffix"]))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertTrue(self.target(done)["document"]["passed"])
        self.assertNotIn("accepted_difference", done)
        self.assertNotIn("accepted_difference", done["recorded_outcome"])
        self.assertNotIn("accepted", done["recorded_outcome"]["heading"])
        self.assertNotIn("said before the run", done["recorded_outcome"]["detail"])

    def refuses(self, **options):
        self.begin_to_the_approval()
        before = self.status()
        with self.assertRaisesRegex(ValueError, "Before a run, only these can be accepted"):
            self.decide("test", **options)
        after = self.status()
        self.assertEqual(after["state"]["stage"], "tests", "nothing was approved")
        self.assertEqual(after["decision_hash"], before["decision_hash"])

    def begin_to_the_approval(self):
        self.model = None
        self.client = accept.github.StandInGitHub(
            self.workspace, self.binding, accept.hello_program("hello\n", "hello\r\n")
        )
        project = accept.application.import_submission(
            accept.EXAMPLE.name, accept.EXAMPLE.read_bytes(), "Ahead", self.workspace, draft=True
        )
        value = accept.application.start_journey(
            project["project"]["id"], "linux-x64", "windows-x64", "", "codex", None, None, self.workspace
        )
        self.run_id = value["root"]["id"]
        self.decide("baseline_generate")
        self.decide("baseline_capture", inspect_only=True)
        self.advance()
        self.decide("keep_after_analysis")
        self.assertEqual(self.status()["state"]["stage"], "tests")

    def test_only_the_two_kinds_and_each_named_once(self):
        for named in (
            ["numbers"],
            ["line_endings", "numbers"],
            ["anything"],
            [],
            ["line_endings", "line_endings"],
            "line_endings",
            {"line_endings": True},
            None,
            True,
            [["line_endings"]],
            [None],
        ):
            with self.subTest(repr(named)):
                self.refuses(accept_if_only=named)

    def test_only_with_the_approval_of_a_target_run(self):
        self.begin_to_the_approval()
        with self.assertRaisesRegex(ValueError, "Before a run, only these can be accepted"):
            self.decide("skip_tests", accept_if_only=["line_endings"])
        self.assertEqual(self.status()["state"]["stage"], "tests")


class WhichApprovalCounts(unittest.TestCase):
    """The pieces, with records made by hand: which approval is read, and for which check."""

    RESULT = dict(authenticated=True, plan_id="plan")
    FOUND = dict(kind="line_endings", record="run-2", checks=["input_1"])

    def approval(self, ident, kinds=None, **more):
        document = dict(decision="test", source_revision="revision", actor="Ada", **more)
        if kinds is not None:
            document["accept_if_only"] = kinds
        return dict(id=ident, kind="journey-decision", document=document)

    def accepted(self, approval, *, root=None, result=None, found=FOUND):
        with patch.object(journey, "harmless_difference", return_value=found):
            return journey._accepted_before_the_run(
                Path("."), root or dict(document={}), self.RESULT if result is None else result, approval
            )

    def test_the_kind_the_run_has_must_be_one_the_approval_named(self):
        self.assertEqual(
            self.accepted(self.approval("a", ["line_endings"])),
            dict(kind="line_endings", record="run-2", checks=["input_1"], said_before="a"),
        )
        self.assertIsNone(self.accepted(self.approval("a", ["program_suffix"])))
        self.assertIsNone(self.accepted(self.approval("a", [])))
        self.assertIsNone(self.accepted(self.approval("a")))
        self.assertIsNone(self.accepted(None))

    def test_a_run_with_any_other_difference_is_not_accepted(self):
        self.assertIsNone(self.accepted(self.approval("a", ["line_endings"]), found=None))

    def test_numbers_are_not_accepted_even_if_a_record_names_them(self):
        """The decision refuses to save such an approval. A record that has it anyway accepts nothing."""
        numbers = dict(kind="numbers", record="run-2", checks=["bench"])
        self.assertIsNone(self.accepted(self.approval("a", ["numbers"]), found=numbers))

    def test_a_run_whose_results_are_not_confirmed_is_not_accepted(self):
        for result in (dict(plan_id="plan"), dict(authenticated=False, plan_id="plan"), {}):
            with self.subTest(result):
                with patch.object(journey, "harmless_difference", return_value=self.FOUND):
                    got = journey._accepted_before_the_run(
                        Path("."), dict(document={}), result, self.approval("a", ["line_endings"])
                    )
                self.assertIsNone(got)

    def test_not_in_a_check_shared_with_a_model_comparison(self):
        shared = dict(document=dict(comparison_parent="first-run"))
        self.assertIsNone(self.accepted(self.approval("a", ["line_endings"]), root=shared))
        with self.assertRaisesRegex(ValueError, "not in a check shared with a model comparison"):
            journey._kinds_accepted_ahead("test", shared, dict(accept_if_only=["line_endings"]))
        self.assertEqual(
            journey._kinds_accepted_ahead("test", dict(document={}), dict(accept_if_only=["line_endings"])),
            ["line_endings"],
        )

    def test_nothing_named_is_nothing_accepted_for_any_decision(self):
        for options in (None, {}, dict(review_failure=True), "accept_if_only"):
            for decision in ("test", "skip_tests", "accept_difference"):
                self.assertEqual(journey._kinds_accepted_ahead(decision, dict(document={}), options), [])

    def finished(self, approvals, candidate="revision"):
        """Whether a run that did not match went on to its downloads, and the state that took it there."""
        events = []
        marks = dict(line_endings=dict(record="run-2", checks=["input_1"]), program_suffix="not this run's kind")
        with (
            patch.object(journey, "_saved", return_value=approvals),
            patch.object(journey, "harmless_difference", return_value=self.FOUND),
            patch.object(journey, "_event", side_effect=lambda *a, **k: events.append((a[2:], k))),
            patch.object(journey, "_target_failure_words", return_value=("words", marks)),
        ):
            went_on = journey._finished_as_accepted_before(
                Path("."), dict(id="check", document={}), dict(candidate_revision=candidate, state={}), self.RESULT
            )
        return went_on, events

    def test_the_latest_approval_of_this_source_is_the_one_that_counts(self):
        went_on, events = self.finished([self.approval("old"), self.approval("new", ["line_endings"])])
        self.assertTrue(went_on)
        (stage, message), kept = events[0]
        self.assertEqual((stage, message), ("packaging", journey.ACCEPTED_BEFORE_MESSAGE))
        self.assertEqual(kept["accepted_difference"]["said_before"], "new")
        self.assertIs(kept["test_result"], self.RESULT)
        self.assertEqual(kept["line_endings"], dict(record="run-2", checks=["input_1"]), "what the Checks view reads")
        self.assertNotIn("program_suffix", kept, "only the record of the kind that was accepted")

        earlier_only, events = self.finished([self.approval("old", ["line_endings"]), self.approval("new")])
        self.assertFalse(earlier_only, "what an earlier approval accepted does not carry over to a later run")
        self.assertEqual(events, [])

    def test_an_approval_of_other_source_does_not_count(self):
        other = self.approval("a", ["line_endings"], **{})
        other["document"]["source_revision"] = "before-the-repair"
        self.assertEqual(self.finished([other]), (False, []))

    def test_another_decision_that_names_kinds_does_not_count(self):
        skip = dict(self.approval("a", ["line_endings"]))
        skip["document"] = dict(skip["document"], decision="skip_tests")
        self.assertEqual(self.finished([skip]), (False, []))

    def shown(self, records):
        value: dict = dict(candidate_revision="revision")
        journey._add_difference_a_person_accepts(
            value, Path("."), dict(id="check", document={}), dict(stage="complete"), [], records
        )
        return value.get("accepted_difference")

    def state(self, **accepted):
        return dict(id="s", kind="journey-state", document=dict(stage="packaging", accepted_difference=accepted))

    def test_what_a_check_shows_comes_from_the_approval_itself(self):
        ahead = dict(kind="line_endings", record="run-2", checks=["input_1"], said_before="a")
        shown = self.shown([self.approval("a", ["line_endings"]), self.state(**ahead)])
        self.assertEqual(
            shown,
            dict(kind="line_endings", record="run-2", checks=["input_1"], decision="a", actor="Ada", reason="", before_the_run=True),  # fmt: skip
        )
        # A state that points at an approval which did not name that kind, or at none, shows nothing accepted.
        self.assertIsNone(self.shown([self.approval("a", ["program_suffix"]), self.state(**ahead)]))
        self.assertIsNone(self.shown([self.approval("a"), self.state(**ahead)]))
        self.assertIsNone(self.shown([self.state(**ahead)]))
        self.assertIsNone(
            self.shown([dict(self.approval("a", ["line_endings"]), kind="journey-state"), self.state(**ahead)])
        )

    def test_an_acceptance_made_after_a_run_reads_as_it_did(self):
        after = dict(
            id="d",
            kind="journey-decision",
            document=dict(
                decision="accept_difference",
                actor="Ada",
                feedback="why",
                accepted_difference=dict(kind="numbers", record="run-1", checks=["bench"]),
            ),
        )
        packaging = self.state(kind="numbers", record="run-1", checks=["bench"])
        self.assertEqual(
            self.shown([after, packaging]),
            dict(kind="numbers", record="run-1", checks=["bench"], decision="d", actor="Ada", reason="why"),
        )

    def test_the_latest_of_the_two_is_the_one_shown(self):
        ahead = dict(kind="line_endings", record="run-2", checks=["input_1"], said_before="a")
        after = dict(
            id="d",
            kind="journey-decision",
            document=dict(
                decision="accept_difference",
                actor="Bo",
                accepted_difference=dict(kind="program_suffix", record="run-3", checks=["suite"]),
            ),
        )
        first_ahead = self.shown([self.approval("a", ["line_endings"]), self.state(**ahead), after])
        self.assertEqual((first_ahead["actor"], first_ahead["kind"]), ("Bo", "program_suffix"))
        self.assertNotIn("before_the_run", first_ahead)
        last_ahead = self.shown([after, self.approval("a", ["line_endings"]), self.state(**ahead)])
        self.assertEqual((last_ahead["actor"], last_ahead["kind"]), ("Ada", "line_endings"))


AHEAD = Path(journey.__file__).parents[2] / "frontend" / "workbench" / "accept-ahead.js"
ASK = """
import {readFileSync} from 'node:fs';
const page = await import(process.argv[1]);
const asked = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  kinds: asked.checks.map(([value, profiles]) => page.aheadKinds(value, profiles).map(([kind]) => kind)),
  options: asked.approvals.map(([review, accepted]) => page.targetRunOptions(review, accepted) ?? null),
  words: page.AHEAD_KINDS,
}));
"""


def asked(checks=(), approvals=()):
    """What the approval dialog's own code says, run by node. Nothing is drawn."""
    done = subprocess.run(
        ["node", "--input-type=module", "-e", ASK, AHEAD.as_uri()],
        input=json.dumps(dict(checks=list(checks), approvals=list(approvals))),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode:
        raise AssertionError("the page's code failed: " + done.stderr[-800:])
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
class TheApprovalDialog(unittest.TestCase):
    PROFILES = {
        "linux-x64": dict(os="linux", cpu="x86_64"),
        "linux-arm64": dict(os="linux", cpu="arm64"),
        "macos-arm64": dict(os="macos", cpu="arm64"),
        "windows-x64": dict(os="windows", cpu="x86_64"),
    }

    def check(self, original, target, **root):
        return [dict(plan=dict(original=original), root=dict(document=dict(target=target, **root))), self.PROFILES]

    def test_the_choice_is_shown_where_one_machine_is_windows(self):
        both = ["line_endings", "program_suffix"]
        got = asked(
            checks=[
                self.check("linux-x64", "windows-x64"),
                self.check("windows-x64", "linux-x64"),
                self.check("linux-x64", "linux-arm64"),
                self.check("linux-x64", "macos-arm64"),
                self.check("linux-x64", "windows-x64", comparison_parent="first-run"),
                self.check("linux-x64", "somewhere-else"),
                [{}, self.PROFILES],
                [dict(plan=dict(original="windows-x64"), root=dict(document=dict(target="linux-x64"))), None],
            ]
        )
        self.assertEqual(got["kinds"], [both, both, [], [], [], [], [], []])

    def test_the_kinds_and_their_words_are_the_apps_own(self):
        got = asked()
        self.assertEqual([kind for kind, _ in got["words"]], list(journey.ACCEPTED_AHEAD))
        for kind, words in got["words"]:
            self.assertEqual(words[0].lower() + words[1:], journey.ACCEPTABLE[kind])

    def test_what_is_sent_with_the_approval(self):
        got = asked(
            approvals=[
                [False, []],
                [True, []],
                [False, ["line_endings"]],
                [False, ["program_suffix", "line_endings"]],
                [True, ["program_suffix"]],
                [False, ["numbers", "anything"]],
                [False, None],
            ]
        )
        self.assertEqual(
            got["options"],
            [
                None,
                dict(review_failure=True),
                dict(accept_if_only=["line_endings"]),
                dict(accept_if_only=["line_endings", "program_suffix"]),
                dict(review_failure=True, accept_if_only=["program_suffix"]),
                None,
                None,
            ],
        )

    def test_what_the_dialog_sends_is_what_the_app_takes(self):
        got = asked(approvals=[[False, ["line_endings", "program_suffix"]], [True, ["program_suffix"]]])
        for options in got["options"]:
            kinds = journey._kinds_accepted_ahead("test", dict(document={}), options)
            self.assertEqual(kinds, options["accept_if_only"])


if __name__ == "__main__":
    unittest.main()
