"""The run history says when a finished check's difference was accepted, and by whom.

A check's place in the run history is written once, when it finishes, from its runs alone. The runs do not
know what a person decided. So on 5 December 2026 the first real check to finish with an accepted difference
(cJSON, Linux x64 to Windows x64) stood in the run history as "22/22 target checks passed on Windows x64",
and its target line read "Passed". Nothing there said the run differed and a person accepted that.

Now a check that finishes this way keeps, in its last state, what its result says of the acceptance, and the
run history takes it from there. These self-tests hold the run history to the result, word for word, and try
to get more out of it than happened: a match, an acceptance for a check that had none, other words for a
check that was saved before this.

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
import test_accepted_before_the_run as ahead
import test_build_folder as folder

from mission_control_next.storage import library
from mission_control_next.workflow.guided import journey

PERSON = accept.PERSON
ENDINGS = journey.ACCEPTABLE["line_endings"]
ROWS_CODE = Path(library.__file__).parents[1] / "frontend" / "projects" / "library-rows.js"
HEADING = "Only line endings differ on Windows x64 · accepted"
AFTER = PERSON + " accepted that the target differs from the original only in " + ENDINGS + ", in input_1."
BEFORE = (
    PERSON + " said before the run that a difference only in " + ENDINGS + " is accepted. "
    "The target differs from the original only in that, in input_1."
)
# Every key a finished check's last state had before this, and has now when nothing was accepted.
LAST_STATE = {
    "journey_id",
    "stage",
    "message",
    "candidate_revision",
    "changed",
    "outcome",
    "verified",
    "test_result",
    "downloads",
    "collected_after_cancel",
    "previous_state",
}

# The page's code makes its lines with the browser's `document`. Node has none, so a small one stands in for
# it here: an element keeps its tag, its text and its class, and nothing else.
PAGE = r"""
import {readFileSync} from 'node:fs';
globalThis.document = {createElement: tag => ({tag, textContent: '', className: ''})};
const page = await import(process.argv[1]);
const row = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  lines: page.outcomeLines(row), note: page.acceptedNote(row),
  top: page.resultHeading(row).map(one => [one.tag, one.textContent, one.className]),
}));
"""


def page(row):
    """What the Run history page makes of one finished check: its two lines, and the top of its own page."""
    done = subprocess.run(
        ["node", "--input-type=module", "-e", PAGE, ROWS_CODE.as_uri()],
        input=json.dumps(row),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode:
        raise AssertionError("the page's code failed: " + done.stderr[-800:])
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class WhatTheRunHistoryKeeps(unittest.TestCase):
    """From Linux x64 with the stand-in machines, to the check's place in the run history."""

    setUp = accept.AcceptingADifference.setUp
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    take = accept.AcceptingADifference.accept
    start = accept.AcceptingADifference.start
    stopped = accept.AcceptingADifference.hello
    begin = ahead.SaidWhenTheRunWasApproved.begin
    ticked = ahead.SaidWhenTheRunWasApproved.hello
    finish = ahead.SaidWhenTheRunWasApproved.finish

    def entry(self):
        """The check's own page in the run history."""
        return library.result(self.workspace, self.run_id)

    def listed(self):
        """The check's row in the list of finished checks."""
        return next(row for row in library.inventory(self.workspace)["history"] if row["id"] == self.run_id)

    def last_state(self):
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        return journey._saved(self.workspace, root, "journey-state")[-1]

    def accepted_after(self):
        return self.take(self.stopped())

    def matched(self):
        """A check whose target printed what the original printed, with line endings ticked all the same."""
        return self.finish(self.begin(folder.names_its_source, ahead=["line_endings"]))

    def as_saved_before_this(self, finish):
        """Finish a check the way it finished before the run history kept an acceptance."""
        with patch.object(journey, "_kept_for_run_history", return_value={}):
            return finish()

    # ---- it says what the result says ----

    def test_a_difference_accepted_after_the_run_is_named_and_so_is_who_accepted_it(self):
        done = self.accepted_after()
        self.assertEqual(done["state"]["stage"], "complete")
        entry = self.entry()
        self.assertEqual(entry["recorded_outcome"]["heading"], HEADING)
        self.assertEqual(entry["recorded_outcome"]["heading"], done["recorded_outcome"]["heading"])
        self.assertEqual(entry["outcome"], HEADING)
        self.assertEqual(
            entry["recorded_outcome"]["accepted_difference"],
            dict(
                kind="line_endings",
                checks=["input_1"],
                chosen_by=PERSON,
                short="Only line endings differ",
                said=AFTER,
            ),
        )
        self.assertIn(AFTER, done["recorded_outcome"]["detail"], "the same sentence the result has")
        self.assertEqual(self.listed()["recorded_outcome"], entry["recorded_outcome"])

    def test_one_accepted_before_the_run_says_it_was_said_before(self):
        done = self.finish(self.ticked(ahead=["line_endings"]))
        self.assertEqual(done["state"]["stage"], "complete")
        kept = self.entry()["recorded_outcome"]
        self.assertEqual(kept["heading"], HEADING)
        self.assertEqual(
            kept["accepted_difference"],
            dict(
                kind="line_endings",
                checks=["input_1"],
                chosen_by=PERSON,
                before_the_run=True,
                short="Only line endings differ",
                said=BEFORE,
            ),
        )
        self.assertIn(BEFORE, done["recorded_outcome"]["detail"])

    def test_the_exe_and_numbers_are_named_as_what_they_are_and_a_reason_is_kept(self):
        self.finish(self.begin(ahead.ONLY_THE_EXE, ahead=["program_suffix"]))
        kept = self.entry()["recorded_outcome"]
        self.assertEqual(kept["heading"], "Only the .exe on test programs differs on Windows x64 · accepted")
        self.assertEqual(kept["accepted_difference"]["short"], "Only the .exe on test programs differs")
        self.assertEqual(kept["accepted_difference"]["kind"], "program_suffix")
        self.setUp()
        done = self.take(self.start("linux-arm64", accept.times), "Each test prints how long it took.")
        kept = self.entry()["recorded_outcome"]
        self.assertEqual(kept["heading"], "Only printed numbers differ on Linux ARM64 · accepted")
        self.assertEqual(kept["accepted_difference"]["short"], "Only printed numbers differ")
        self.assertTrue(
            kept["accepted_difference"]["said"].endswith(" Their reason: Each test prints how long it took.")
        )
        self.assertIn(kept["accepted_difference"]["said"], done["recorded_outcome"]["detail"])

    def test_what_is_kept_is_what_the_result_shows_and_no_more(self):
        done = self.accepted_after()
        shown = done["recorded_outcome"]["accepted_difference"]
        kept = self.last_state()["document"]["difference_accepted"]
        self.assertEqual({key: kept[key] for key in shown}, shown)
        self.assertEqual(sorted(set(kept) - set(shown)), ["said", "short"])
        self.assertEqual(kept["short"] + " on Windows x64 · accepted", done["recorded_outcome"]["heading"])
        self.assertEqual(set(self.last_state()["document"]) - LAST_STATE, {"difference_accepted"})

    # ---- and never more than happened ----

    def test_an_accepted_run_is_not_said_to_have_matched(self):
        done = self.accepted_after()
        entry = self.entry()
        self.assertIs(entry["matched"], False)
        self.assertIs(entry["recorded_outcome"]["matched"], False)
        self.assertEqual(entry["recorded_outcome"]["output_comparison"]["different"], ["input_1"])
        for key in ("matched", "target_status", "original_passed", "original_count", "output_comparison"):
            with self.subTest(key):
                self.assertEqual(entry["recorded_outcome"][key], done["recorded_outcome"][key])
        self.assertNotIn("matched", entry["recorded_outcome"]["heading"].lower())

    def test_a_check_that_matched_has_nothing_accepted(self):
        done = self.matched()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(set(self.last_state()["document"]), LAST_STATE, "its last state is what it always was")
        entry = self.entry()
        self.assertNotIn("accepted_difference", entry["recorded_outcome"])
        self.assertIs(entry["recorded_outcome"]["matched"], True)
        self.assertEqual(entry["recorded_outcome"]["heading"], done["recorded_outcome"]["heading"])
        self.assertNotIn("accepted", json.dumps(entry))

    def test_only_a_finished_check_is_in_the_run_history(self):
        self.stopped()
        self.assertEqual(self.status()["state"]["stage"], "attention")
        self.assertEqual([row for row in library.inventory(self.workspace)["history"] if row["id"] == self.run_id], [])

    def test_the_run_history_takes_it_only_from_the_state_that_finished_the_check(self):
        """A state on the way that names an acceptance does not put one into the run history."""
        self.accepted_after()
        state = self.last_state()
        before = self.entry()
        with library._write(self.workspace) as con:
            for name, wrong in (("stage", "packaging"), ("stage", "attention")):
                doc = dict(state["document"], **{name: wrong})
                con.execute("DELETE FROM run_history WHERE journey_id=?", (self.run_id,))
                with patch.object(library.json, "loads", side_effect=[{"project_id": "x"}, doc]):
                    library.retain_result(con, self.run_id, state["id"])
                self.assertIsNone(
                    con.execute("SELECT 1 FROM run_history WHERE journey_id=?", (self.run_id,)).fetchone(), wrong
                )
            library.retain_result(con, self.run_id, state["id"])
        self.assertEqual(self.entry(), before)

    # ---- a check saved before this reads as it did ----

    def test_a_check_finished_before_this_reads_as_it_did(self):
        done = self.as_saved_before_this(self.accepted_after)
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(set(self.last_state()["document"]), LAST_STATE)
        entry = self.entry()
        self.assertEqual(entry["recorded_outcome"]["heading"], "input_1 differed on Windows x64")
        self.assertNotIn("accepted_difference", entry["recorded_outcome"])
        self.assertEqual(entry["outcome"], HEADING, "its outcome already named the acceptance, and still does")
        # Its own result, in the workbench, says what it always said.
        self.assertEqual(self.status()["recorded_outcome"]["heading"], HEADING)
        self.assertIn(AFTER, self.status()["recorded_outcome"]["detail"])

    def test_writing_the_run_history_again_changes_neither_kind_of_entry(self):
        for finish, name in (
            (self.accepted_after, "now"),
            (lambda: self.as_saved_before_this(self.accepted_after), "before"),
        ):
            with self.subTest(name):
                self.setUp()
                finish()
                before = self.entry()
                with library._write(self.workspace) as con:
                    library.retain_result(con, self.run_id, self.last_state()["id"], rebuild=True)
                self.assertEqual(self.entry(), before)

    # ---- the page ----

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_names_the_difference_and_who_accepted_it(self):
        self.accepted_after()
        for row, where in ((self.entry(), "its own page"), (self.listed(), "the list")):
            with self.subTest(where):
                shown = page(row)
                self.assertEqual(shown["lines"]["target"], "Only line endings differ · accepted")
                self.assertEqual(shown["lines"]["original"], "7/7 passed")
                self.assertEqual(shown["note"], AFTER)
                self.assertEqual(shown["top"][0], ["h2", HEADING, ""])
                self.assertEqual(shown["top"][2], ["p", AFTER, "accepted-note"])
                self.assertEqual(len(shown["top"]), 3)

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_shows_a_check_finished_before_this_as_it_did(self):
        self.as_saved_before_this(self.accepted_after)
        shown = page(self.entry())
        self.assertEqual(shown["lines"], dict(original="7/7 passed", target="Output differed · input_1"))
        self.assertEqual(shown["note"], "")
        self.assertEqual([one[:2] for one in shown["top"]][0], ["h2", "input_1 differed on Windows x64"])
        self.assertEqual(len(shown["top"]), 2)

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_says_nothing_of_acceptance_for_a_check_that_matched(self):
        self.matched()
        for row, target in ((self.entry(), "Matched"), (self.listed(), "6 matched")):
            with self.subTest(target):
                shown = page(row)
                self.assertEqual(shown["lines"]["target"], target)
                self.assertEqual((shown["note"], len(shown["top"])), ("", 2))
                self.assertNotIn("accepted", json.dumps(shown))

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_does_not_make_up_words_for_a_record_that_has_none(self):
        """A match is said before an acceptance, and a record without the words is not given any."""
        self.accepted_after()
        entry = self.entry()
        bare = json.loads(json.dumps(entry))
        del (
            bare["recorded_outcome"]["accepted_difference"]["short"],
            bare["recorded_outcome"]["accepted_difference"]["said"],
        )
        shown = page(bare)
        self.assertEqual(shown["lines"]["target"], "Output differed · input_1")
        self.assertEqual((shown["note"], len(shown["top"])), ("", 2))
        both = json.loads(json.dumps(entry))
        both["recorded_outcome"]["matched"] = True
        both["target_count"] = 1
        self.assertEqual(page(both)["lines"]["target"], "1 matched")


if __name__ == "__main__":
    unittest.main()
