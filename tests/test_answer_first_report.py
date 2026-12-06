"""A check's report says the answer first, then why, what changed, what ran and each check by name.

We read three saved reports the way a user would. termcolor's said "Tests failed" when only the line endings
differed, and mio's never showed the one line that changed. A check started now gets a report that tells
those things, from its saved records alone. A check started before keeps the report it had, word for word:
these self-tests hold both.

The remote runs are played by the stand-in GitHub (standin_github.py) and the model by a stand-in object.
"""

import importlib.util
import json
import shutil
import tempfile
import unittest
import zipfile
import io
from pathlib import Path
from unittest.mock import patch

import standin_github as github
from saved_runs_compare import report_paragraphs
from test_line_endings import hello_program
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, the_real_fix

from mission_control_next import application
from mission_control_next.reports import answer_first, journey_report
from mission_control_next.workflow.guided import journey, journey_execution

PASSING = github.tests(TEST_NAMES)
NBSP = "\u00a0"


def stage(name, phase, *, exit_code=0, stdout="", stderr="", reason=None):
    return dict(name=name, phase=phase, exit_code=exit_code, stdout=stdout, stderr=stderr, reason=reason)


class WhatIsQuoted(unittest.TestCase):
    def test_what_cannot_be_seen_is_written_out(self):
        self.assertEqual(answer_first.seen("hello\r\n"), "hello\\r\\n")
        self.assertEqual(answer_first.seen("a\tb "), "a\\tb\\x20")
        self.assertEqual(
            answer_first.seen("C:\\temp\n"), "C:\\\\temp\\n", "a real backslash is not taken for an escape"
        )
        self.assertEqual(len(answer_first.seen("x" * 500)), answer_first.LINE)

    def test_code_keeps_its_columns(self):
        self.assertEqual(answer_first.columns("    return delta;"), NBSP * 4 + "return" + NBSP + "delta;")
        self.assertEqual(answer_first.columns(""), NBSP, "an empty line of a change is still a line")

    def test_the_first_line_that_differs(self):
        first = answer_first.first_difference
        self.assertEqual(first("hello\n", "hello\r\n"), (1, "hello\\n", "hello\\r\\n"))
        self.assertEqual(first("a\nb\nc\n", "a\nB\nc\n"), (2, "b\\n", "B\\n"))
        self.assertEqual(first("a\n", "a\nmore\n"), (2, "(nothing more)", "more\\n"))
        self.assertEqual(first("a\nmore\n", "a\n"), (2, "more\\n", "(nothing more)"))
        self.assertIsNone(first("same\n", "same\n"))
        self.assertIsNone(first(None, "x"))


class WhyARunDidNotPass(unittest.TestCase):
    def test_a_run_that_passed_has_no_cause(self):
        self.assertIsNone(answer_first.cause(dict(passed=True, stages=[stage("build", "build", exit_code=1)])))
        self.assertIsNone(answer_first.cause(None))

    def test_the_sanitizer_is_named_before_any_step(self):
        message = "mmap.ipp:273:31: runtime error: load of value 72, which is not a valid value for type 'bool'"
        result = dict(
            passed=False, sanitizers=dict(report=dict(message=message)), stages=[stage("t", "check", exit_code=1)]
        )
        why = answer_first.cause(result)
        self.assertEqual((why["kind"], why["lines"]), ("sanitizer", [message]))

    def test_a_build_that_stopped_quotes_its_error_lines_and_no_others(self):
        text = "compiling a.c\nmustache.hpp:52:42: error: implicit conversion changes signedness\n1 error generated.\n"
        why = answer_first.cause(dict(passed=False, stages=[stage("build", "build", exit_code=1, stderr=text)]))
        self.assertEqual(why["kind"], "build")
        self.assertIn("did not build", why["words"])
        self.assertEqual(
            why["lines"], ["mustache.hpp:52:42: error: implicit conversion changes signedness", "1 error generated."]
        )

    def test_a_step_that_was_stopped_says_what_stopped_it(self):
        why = answer_first.cause(dict(passed=False, stages=[stage("build", "build", reason="CLI_OUTPUT_LIMIT")]))
        self.assertEqual(why["kind"], "stopped")
        self.assertIn("CLI_OUTPUT_LIMIT", why["words"])

    def test_evidence_that_could_not_be_kept_is_the_cause(self):
        why = answer_first.cause(
            dict(passed=False, evidence_failure=dict(message="The run kept too little."), stages=[])
        )
        self.assertEqual((why["kind"], why["words"]), ("evidence", "The run kept too little."))

    def test_every_step_ran_means_the_outputs_differ(self):
        why = answer_first.cause(dict(passed=False, stages=[stage("build", "build"), stage("input_1", "check")]))
        self.assertEqual(why["kind"], "differs")

    def test_no_more_lines_than_the_limit(self):
        text = "\n".join("f.c:%d: error: x" % n for n in range(100))
        why = answer_first.cause(dict(passed=False, stages=[stage("build", "build", exit_code=1, stderr=text)]))
        self.assertEqual(len(why["lines"]), answer_first.ERROR_LINES)


class WhatDiffersAndEachCheck(unittest.TestCase):
    def results(self, original, target, **proof):
        left = dict(passed=True, stages=[stage("input_1", "check", stdout=original)])
        right = dict(
            passed=False,
            stages=[stage("input_1", "check", stdout=target)],
            output_comparison=dict(dict(different=["input_1"], missing=[], complete=True), **proof),
        )
        return left, right

    def test_the_line_that_differs_is_quoted_from_both_machines(self):
        rows = answer_first.differences(*self.results("total 19\n", "total 275\n"))
        self.assertEqual(
            rows, [dict(name="input_1", stream="output", line=1, original="total 19\\n", target="total 275\\n")]
        )

    def test_a_check_that_is_not_on_both_machines_is_not_quoted(self):
        left, right = self.results("a\n", "b\n")
        right["stages"] = []
        self.assertEqual(answer_first.differences(left, right), [])

    def test_each_check_says_how_it_ended_and_whether_it_printed_the_same(self):
        left, right = self.results("a\n", "b\n")
        self.assertEqual(
            answer_first.check_rows(left, right),
            [dict(name="input_1", original="Passed", target="Passed", printed="printed something different")],
        )
        right["output_comparison"] = dict(different=[], missing=[], complete=True, not_kept=["input_1"])
        self.assertEqual(
            answer_first.check_rows(left, right)[0]["printed"], "output too long to keep whole, not compared"
        )
        right["output_comparison"] = dict(different=[], missing=[], complete=True)
        self.assertEqual(answer_first.check_rows(left, right)[0]["printed"], "printed the same")
        self.assertEqual(answer_first.check_rows(left, None)[0]["target"], "not run")


class TheFirstParagraph(unittest.TestCase):
    """The first real report (termcolor, 4 December 2026) began with the start of what each machine printed:
    two dumps that read the same, cut in the middle of a word, half a page long."""

    NAMES = ("Linux x86-64", "Windows x64")
    REST = "The ZIP contains the original source. Only the line endings differ."

    def test_it_does_not_begin_with_what_each_machine_printed(self):
        dump = "Linux x86-64 returned #b58900\n#d33682\n\nNo. 123. Windows x64 returned #b58900\n#d33682\n\nNo. 12. "
        self.assertEqual(answer_first.lead(dump + self.REST, self.NAMES), self.REST)
        longest = "Linux x86-64 returned %s. Windows x64 returned %s. " % ("a" * 140, "b" * 140)
        self.assertEqual(answer_first.lead(longest + self.REST, self.NAMES), self.REST)

    def test_every_other_first_paragraph_is_kept_word_for_word(self):
        for kept in (
            self.REST,
            "Only numbers differ. Linux x86-64 printed “5 ns/iter”; Windows x64 printed “9 ns/iter”. " + self.REST,
            "Linux x86-64 returned 19. Windows x64 returned 275.",
            "",
        ):
            self.assertEqual(answer_first.lead(kept, self.NAMES), kept)

    def test_words_far_into_the_paragraph_are_not_taken_for_its_start(self):
        """Only the two starts are left out: at most 140 characters from each machine."""
        reason = "Linux x86-64 returned x. Windows x64 returned y. " + "Their reason: " + "z" * 400 + " " + self.REST
        self.assertEqual(answer_first.lead(reason, self.NAMES), reason)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class TheReportOfAWholeCheck(unittest.TestCase):
    """Whole checks under the newest report format. The class after this one runs every one of them again
    under the first format, whose reports must stay as they were."""

    STARTED_WITH = answer_first.FORMAT
    # How a failed test is told: since the second format, in the words the check itself used.
    SAYS_FAILED = "1 of 6 tests failed on the target: minus_one."
    # And a failed build: its first error, as the check itself says it.
    SAYS_BUILD = (
        "The project did not build on the target. The first error: “delta.cpp:6:5: error: stand-in build failure”."
    )

    # And what a request to a model came back as.
    SAYS_ANSWER = "; it proposed a change."

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)
        self.binding = github.connect(self.workspace)
        for one in (
            patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(self.binding, None)),
            patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
            patch.object(journey, "schedule", side_effect=lambda *a, **k: None),
        ):
            one.start()
            self.addCleanup(one.stop)
        self.model = None

    def check(self, target, script, steps, *, input_check=False, model=None, name="Report"):
        """A check taken through `steps`, each a decision followed by whatever work it starts."""
        self.model = model
        self.client = github.StandInGitHub(self.workspace, self.binding, script)
        project = application.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), name, self.workspace, draft=True)
        self.project = project["project"]["id"]
        # A check keeps the format it was started with: the one of the day it began.
        with patch.object(answer_first, "FORMAT", self.STARTED_WITH):
            value = application.start_journey(
                self.project, "linux-x64", target, "", "codex", None, None, self.workspace
            )
        self.run_id = value["root"]["id"]
        if input_check:
            self.decide("baseline_generate")
        self.decide("baseline_capture", inspect_only=True)
        value = self.advance()
        for step in steps:
            self.decide(step)
            value = self.advance()
        return value

    def decide(self, decision, **options):
        value = journey.status(self.workspace, self.run_id)
        return journey.decide(
            self.workspace, self.run_id, value["decision_hash"], decision, PERSON, options=options or None, defer=True
        )

    def advance(self):
        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=self.client)

        return journey.advance(self.workspace, self.run_id, remote=remote, provider=self.model)

    def paragraphs(self, value, root=None):
        root = root or journey.journal.get(self.workspace, self.run_id, "journey")
        return report_paragraphs(lambda: journey_report._generate(self.workspace, root, value, download_kind="pdf")[1])

    def repaired(self):
        """The target fails one test, a model's change is accepted, and the target then passes."""
        builds = []

        def script(argv, step, plan):
            if plan["platform"]["cpu"] == "arm64":
                if step["phase"] == "build" and step["name"] == "build":
                    builds.append(1)
                if len(builds) <= 1:
                    return github.tests(TEST_NAMES, failing=("minus_one",))(argv, step, plan)
            return PASSING(argv, step, plan)

        steps = ("keep_after_analysis", "test", "authorize_provider", "apply", "test")
        return self.check("linux-arm64", script, steps, model=StandInModel(the_real_fix))

    # ---- what the report tells ----

    def test_a_difference_in_line_endings_is_shown_and_not_called_a_failed_test(self):
        steps = ("keep_after_analysis", "test", "download_available")
        value = self.check("windows-x64", hello_program("hello\n", "hello\r\n"), steps, input_check=True)
        text = self.paragraphs(value)
        self.assertEqual(text[0], "Portsmith · Report")
        self.assertEqual(text[1], "input_1 differed on Windows x64", "the answer comes first")
        self.assertEqual(text[2], "From Linux x86-64 to Windows x64.")
        self.assertNotIn("Tests failed", text)
        at = text.index("Why")
        self.assertIn("input_1 differs at line 1 of its output:", text[at:])
        self.assertIn(("Linux x86-64  hello\\n").replace(" ", NBSP), text)
        self.assertIn(("Windows x64   hello\\r\\n").replace(" ", NBSP), text)
        self.assertIn("Nothing. The source is as it was uploaded.", text)
        self.assertTrue(text[3].startswith("The ZIP contains the original source."), text[3])
        self.assertFalse([line for line in text if " returned hello" in line], "no start of each machine's output")

    def test_the_runs_are_listed_in_order_and_a_run_that_happened_is_not_said_to_be_skipped(self):
        steps = ("keep_after_analysis", "test", "download_available")
        value = self.check("windows-x64", hello_program("total 19\n", "total 275\n"), steps, input_check=True)
        text = self.paragraphs(value)
        ran = text[text.index("What ran") + 1 :][:2]
        self.assertRegex(ran[0], r"^1\. Original baseline on Linux x86-64: passed, 7 checks\. GitHub run \d+\.$")
        self.assertRegex(ran[1], r"^2\. Target tests on Windows x64: did not pass, 7 checks\. GitHub run \d+\.$")
        self.assertNotIn(answer_first._SKIPPED, text)
        self.assertFalse([line for line in text if "Connect a provider" in line], "the page's prompt is not a limit")
        self.assertIn(answer_first.LIMITS_HEADING, text)
        self.assertNotIn("Material limitations", text)
        self.assertGreater(text.index(answer_first.LIMITS_HEADING), text.index("Each check"), "limits come last")

    def test_a_target_that_was_compared_is_not_said_to_have_no_comparison(self):
        steps = ("keep_after_analysis", "test", "download_available")
        value = self.check("windows-x64", hello_program("total 19\n", "total 275\n"), steps, input_check=True)
        text = self.paragraphs(value)
        self.assertIn(answer_first.COMPARED, text)
        self.assertNotIn(answer_first._NOT_ESTABLISHED, text)
        self.assertGreater(text.index(answer_first.COMPARED), text.index(answer_first.LIMITS_HEADING))

    def test_a_target_that_never_ran_keeps_the_sentence_it_had(self):
        value = self.check("windows-x64", PASSING, ("keep_after_analysis", "skip_tests"), name="Not run")
        text = self.paragraphs(value)
        self.assertIn(answer_first._NOT_ESTABLISHED, text)
        self.assertNotIn(answer_first.COMPARED, text)

    def test_each_check_is_named_with_how_it_ended_on_both_machines(self):
        steps = ("keep_after_analysis", "test", "download_available")
        value = self.check("windows-x64", hello_program("a\n", "b\n"), steps, input_check=True)
        text = self.paragraphs(value)
        rows = text[text.index("Each check") + 1 :][: len(TEST_NAMES) + 2]
        self.assertTrue(rows[0].startswith("Check"))
        named = {row.split(NBSP)[0] for row in rows[1:]}
        self.assertEqual(named, {*TEST_NAMES, "input_1"})
        self.assertTrue(
            next(row for row in rows if row.startswith("input_1")).endswith("something different".replace(" ", NBSP))
        )

    def test_a_repaired_check_tells_what_failed_shows_the_change_and_marks_the_run_that_used_it(self):
        value = self.repaired()
        self.assertEqual(value["state"]["stage"], "complete")
        text = self.paragraphs(value)
        self.assertEqual(text[1], "6/6 target checks passed on Linux ARM64")
        self.assertIn("What went wrong before the change", text)
        self.assertNotIn("Why", text)
        failed = next(line for line in text if line.startswith("Target tests on Linux ARM64 did not pass."))
        self.assertIn(self.SAYS_FAILED, failed)
        self.assertIn("-    const char delta = static_cast<char>(wire_byte);".replace(" ", NBSP), text)
        self.assertIn("+    const signed char delta = static_cast<signed char>(wire_byte);".replace(" ", NBSP), text)
        ran = text[text.index("What ran") + 1 :][:3]
        self.assertFalse(ran[1].endswith("With the accepted change."))
        self.assertTrue(ran[2].endswith("passed, 6 checks. GitHub run 46000000003. With the accepted change."))
        self.assertIn("Found by reading the code, before any build", text)
        asked = [line for line in text if line.startswith("Repair attempt 1: ")]
        self.assertEqual(len(asked), 1)
        # What an answer was is read from its own record for a report of the second format, and not at all
        # for one of the first.
        with patch.object(journey_report, "_answers", wraps=journey_report._answers) as read:
            self.paragraphs(value)
        self.assertEqual(read.call_count, 0 if self.STARTED_WITH == answer_first.FIRST_FORMAT else 1)
        self.assertIn(" was asked; the provider reported ", asked[0])
        self.assertTrue(asked[0].endswith(self.SAYS_ANSWER), asked[0])

    def test_a_failed_build_quotes_the_error(self):
        def script(argv, step, plan):
            fails = plan["platform"]["cpu"] == "arm64"
            return (github.tests(TEST_NAMES, build_fails=True) if fails else PASSING)(argv, step, plan)

        value = self.check("linux-arm64", script, ("keep_after_analysis", "test", "download_available"))
        text = self.paragraphs(value)
        self.assertEqual(text[1], "Build failed on Linux ARM64")
        why = next(line for line in text if line.startswith("Target tests on Linux ARM64 did not pass."))
        self.assertIn(self.SAYS_BUILD, why)
        # The lines the build printed are still quoted under it, in both formats.
        self.assertIn("delta.cpp:6:5: error: stand-in build failure".replace(" ", NBSP), text[text.index(why) + 1])

    def test_the_zip_carries_the_same_for_a_tool_to_read(self):
        value = self.repaired()
        doc, raw = journey_report.read(self.workspace, value["state"]["downloads"]["zip"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            report = json.loads(archive.read("mission-control/assessment.json"))["report"]
        self.assertEqual(report["format"], self.STARTED_WITH)
        self.assertEqual([run["passed"] for run in report["runs"]], [True, False, True])
        self.assertEqual([run["changed"] for run in report["runs"]], [False, False, True])
        self.assertEqual(report["not_passed"][0]["cause"]["kind"], "check")
        self.assertEqual({row["name"] for row in report["checks"]}, set(TEST_NAMES))

    # ---- a check started before keeps the report it had ----

    def test_a_check_started_before_keeps_its_report_and_its_version(self):
        value = self.check(
            "windows-x64", hello_program("hello\n", "hello\n"), ("keep_after_analysis", "test"), input_check=True
        )
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        self.assertEqual(root["document"]["report"], self.STARTED_WITH)
        versions = {
            "answer-first-v1": "journey-report-v11-answer-first",
            "answer-first-v2": "journey-report-v12-says-why",
            "answer-first-v3": "journey-report-v13-says-the-choice",
        }
        self.assertEqual(journey_report.generator(root, value), versions[self.STARTED_WITH])

        before = dict(root, document={k: v for k, v in root["document"].items() if k != "report"})
        self.assertEqual(journey_report.generator(before, value), journey_report.GENERATOR_VERSION)
        old = self.paragraphs(value, before)
        for words in ("Accepted changes", "What ran and what was skipped", "Material limitations"):
            self.assertIn(words, old)
        for words in ("What changed", "What ran", "Each check", answer_first.LIMITS_HEADING):
            self.assertNotIn(words, old)
        self.assertIn("Original source retained unchanged. No source edit was applied.", old)

    def test_a_check_that_reviews_a_translation_keeps_its_report(self):
        root = dict(document=dict(report=answer_first.FORMAT, translation_review="review-1"))
        self.assertFalse(answer_first.applies(root))
        self.assertEqual(journey_report.generator(root), "journey-report-v9-translation-output")

    def test_starting_the_same_check_again_opens_the_one_already_there(self):
        """The format is kept with a check, and must not make an identical check look like a new one."""
        project = application.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Same", self.workspace, draft=True)
        start = lambda: application.start_journey(  # noqa: E731
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        with (
            patch.object(answer_first, "FORMAT", "an-earlier-format"),
            patch("mission_control_next.reports.answer_first.FORMAT", "an-earlier-format"),
        ):
            first = start()["root"]
        self.assertEqual(first["document"]["report"], "an-earlier-format")
        again = start()["root"]
        self.assertEqual(again["id"], first["id"])
        self.assertEqual(len(journey.roots(self.workspace, project["project"]["id"])), 1)


class TheReportOfACheckOfTheSecondFormat(TheReportOfAWholeCheck):
    """Every whole check above, started under the second format. In these checks it says what the third
    does: the two differ only for a run that stopped for want of a program (test_report_says_why)."""

    STARTED_WITH = answer_first.SECOND_FORMAT

    def test_it_is_the_second_format(self):
        self.repaired()
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        self.assertEqual(root["document"]["report"], "answer-first-v2")
        self.assertTrue(answer_first.says_why(root))
        self.assertFalse(answer_first.says_the_choice(root))


class TheReportOfACheckOfTheFirstFormat(TheReportOfAWholeCheck):
    """Every whole check above, started under the first format. Its report says what it said: nothing of the
    second format reaches it."""

    STARTED_WITH = answer_first.FIRST_FORMAT
    SAYS_FAILED = "Failed: minus_one."
    SAYS_BUILD = "It did not build: the step “build” ended with exit status"
    SAYS_ANSWER = "; response received."

    def test_it_is_the_first_format_and_is_not_said_to_say_why(self):
        self.repaired()
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        self.assertEqual(root["document"]["report"], "answer-first-v1")
        self.assertTrue(answer_first.applies(root))
        self.assertFalse(answer_first.says_why(root))

    def test_a_failed_test_is_told_in_the_words_it_had(self):
        value = self.repaired()
        text = self.paragraphs(value)
        failed = next(line for line in text if line.startswith("Target tests on Linux ARM64 did not pass."))
        self.assertRegex(failed, r"The step “\S+” ended with exit status \d+\. Failed: minus_one\.$")
        doc, raw = journey_report.read(self.workspace, value["state"]["downloads"]["zip"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            report = json.loads(archive.read("mission-control/assessment.json"))["report"]
        self.assertEqual(sorted(report), ["checks", "differences", "format", "not_passed", "runs"])


if __name__ == "__main__":
    unittest.main()
