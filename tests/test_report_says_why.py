"""The second report format: a report says what stopped each run, in the words the check itself used.

On 6 December 2026 we read the report of the first real check that went on without tests one machine lacks
and finished with an accepted difference (span-lite, Linux x64 to Windows x64). The check had finished. Its
report said, under "Why", three times:

    Original baseline on Linux x86-64 did not pass. Every step ran. What it printed, or which tests it
    listed, is not the same.

and under "What ran" that the last run "did not pass": the run whose one difference, the .exe on test
programs, a person had accepted. The limits ended with "nothing here shows the two behave the same", after
every test had passed on both machines and printed the same.

A report of the second format says what the check itself said at each stop, what the person chose then,
that the accepted run differs only as accepted, and which tests were left out. A check keeps the format it
started with, so a report of the first format is as it was (test_answer_first_report runs every whole check
under both).

The runs are played by the stand-in GitHub; nothing is built and nobody is asked.
"""

import importlib.util
import io
import json
import re
import shutil
import unittest
import zipfile
from unittest.mock import patch

import standin_github as github
import test_helper_v30 as v30
import test_tests_the_original_lacks as lacks
from saved_runs_compare import report_paragraphs

from mission_control_next.reports import answer_first, journey_report
from mission_control_next.workflow.guided import journey

TESTS = lacks.TESTS
LINUX, WINDOWS = "Linux x86-64", "Windows x64"
STOPPED = (
    "Original baseline on Linux x86-64 did not pass. The plan names t05, and CTest on the original has no test "
    "of that name. The 4 it has all passed."
)
GENERAL = "Every step ran. What it printed, or which tests it listed, is not the same."


def with_exe(linux, windows=TESTS):
    """Each machine has these tests of the project, and CTest lists each test's own program: with .exe at
    its end on Windows, as a real one does."""
    inner = lacks.machines(linux, windows)

    def played(argv, step, plan):
        on_windows = plan["platform"]["os"] == "windows"
        have = windows if on_windows else linux
        if step["phase"] == "inventory":
            wanted = argv[argv.index("-R") + 1] if "-R" in argv else None
            names = [name for name in have if wanted is None or re.fullmatch(wanted, name)]
            folder = plan["runner"]["workspace"] + "/build/tests/"
            listed = [dict(name=name, command=[folder + name + (".exe" if on_windows else "")]) for name in names]
            return github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": listed}).encode())
        outcome = inner(argv, step, plan)
        if getattr(outcome, "junit", None):
            # Every test prints the same on both machines, so what they print is compared and found the same.
            outcome.junit = outcome.junit.replace('status="run">', 'status="run"><system-out>ok\n</system-out>')
        if step["phase"] == "build" and step["name"].endswith("build"):
            outcome.executables = [plan["runner"]["config"]["build"]["executable"], *("tests/" + n for n in have)]
        return outcome

    return played


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AsSpanLite(unittest.TestCase):
    """The original lacks a test, a person goes on without it, and the Windows run differs only in the .exe,
    which the person accepted when approving it."""

    setUp = lacks.GoingOnWithoutThem.setUp
    status = lacks.GoingOnWithoutThem.status
    decide = lacks.GoingOnWithoutThem.decide
    settle = lacks.GoingOnWithoutThem.settle
    records = lacks.GoingOnWithoutThem.records

    def on_to_the_target(self, accept):
        """Go on without the tests just found missing, and take the check to the end of its next target run."""
        self.decide("baseline_without_missing_tests")
        self.settle()
        self.decide("keep_after_analysis")
        self.decide("test", options={"accept_if_only": list(accept)} if accept else None)
        return self.settle()

    def finished(self, script=None, accept=("program_suffix",)):
        self.settle(script or with_exe(TESTS[:-1]))
        return self.on_to_the_target(accept)

    def root(self):
        return journey.journal.get(self.workspace, self.run_id, "journey")

    def text(self, value, root=None):
        root = root or self.root()
        return report_paragraphs(lambda: journey_report._generate(self.workspace, root, value, download_kind="pdf")[1])

    def section(self, text, title):
        """The paragraphs under one heading, up to the next heading the report has."""
        headings = ("Why", answer_first.ON_THE_WAY, "What changed", "What ran", "Each check", "What this does not show")
        rest = text[text.index(title) + 1 :]
        stop = next((at for at, line in enumerate(rest) if line in headings), len(rest))
        return rest[:stop]

    def test_the_check_is_one_of_the_second_format_and_ended_accepted(self):
        value = self.finished()
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertEqual(self.root()["document"]["report"], "answer-first-v3")
        self.assertEqual(
            value["recorded_outcome"]["heading"], "Only the .exe on test programs differs on Windows x64 · accepted"
        )
        self.assertEqual(journey_report.generator(self.root(), value), "journey-report-v13-says-the-choice")

    def test_the_stop_is_told_in_the_checks_own_words_with_what_the_person_chose(self):
        text = self.text(self.finished())
        told = self.section(text, answer_first.ON_THE_WAY)
        self.assertEqual(told, [STOPPED, "A person then chose to go on without t05."])
        self.assertNotIn("Why", text)
        self.assertFalse([line for line in text if GENERAL in line], "the general sentence says nothing here")

    def test_the_accepted_run_is_not_told_as_a_failure(self):
        text = self.text(self.finished())
        self.assertFalse([line for line in text if line.startswith("Target tests on Windows x64 did not pass")])
        ran = self.section(text, "What ran")
        self.assertEqual(len(ran), 3)
        self.assertRegex(
            ran[0], r"^1\. Original baseline on Linux x86-64: stopped, 4 checks: this machine has no test named t05\."
        )
        self.assertRegex(ran[1], r"^2\. Original baseline on Linux x86-64: passed, 4 checks\.")
        self.assertRegex(
            ran[2],
            r"^3\. Target tests on Windows x64: every test passed, 4 checks; only the \.exe on test programs differs, "
            r"accepted\. GitHub run \d+\.$",
        )

    def test_the_first_paragraph_says_it_once_and_without_our_own_name_for_the_tests(self):
        value = self.finished()
        detail = value["recorded_outcome"]["detail"]
        self.assertIn("existing_ctest_suite", detail, "the outcome a page shows is as it was")
        self.assertEqual(detail.count("only in"), 2)
        first = self.text(value)[3]
        self.assertTrue(
            first.startswith("The ZIP contains the original source. Only the .exe on the project's own test")
        )
        self.assertNotIn("existing_ctest_suite", first)
        self.assertIn("test programs differs; every test passed on both and printed the same.", first)
        self.assertNotIn("The target differs from the original only in that", first)
        self.assertIn(
            "said before the run that a difference only in the .exe on the project's own test programs is accepted.",
            first,
        )
        self.assertIn("1 of the project's tests is not among the checks, at the person's choice: t05.", first)

    def test_a_test_left_out_is_in_the_table_and_said_not_to_be_compared(self):
        text = self.text(self.finished())
        rows = [" ".join(line.split()) for line in self.section(text, "Each check")]
        self.assertEqual(rows[0], "Check Linux x86-64 Windows x64 What it printed")
        self.assertEqual(rows[1:5], [name + " Passed Passed printed the same" for name in TESTS[:-1]])
        self.assertEqual(rows[5], "t05 left out left out not compared: left out at a person's choice")
        self.assertEqual(len(rows), 6)

    def test_the_limits_do_not_say_the_two_were_found_different(self):
        text = self.text(self.finished())
        limits = self.section(text, "What this does not show")
        self.assertIn(answer_first.ONLY_AS_ACCEPTED, limits)
        self.assertNotIn(answer_first.COMPARED, limits)
        self.assertFalse([line for line in limits if "is not the same" in line])

    def test_the_zip_carries_the_same_for_a_tool_to_read(self):
        value = self.finished()
        doc, raw = journey_report.read(self.workspace, value["state"]["downloads"]["zip"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            report = json.loads(archive.read("mission-control/assessment.json"))["report"]
        self.assertEqual(report["format"], "answer-first-v3")
        self.assertEqual(report["left_out"], ["t05"])
        first, last = (run["record"] for run in (report["runs"][0], report["runs"][-1]))
        self.assertEqual(sorted(report["stopped"]), sorted([first, last]))
        self.assertEqual(
            report["stopped"][first],
            dict(
                words="The plan names t05, and CTest on the original has no test of that name. The 4 it has all passed.",
                lacks=["t05"],
                went_on=["t05"],
                accepted=None,
            ),
        )
        self.assertEqual(report["stopped"][last]["accepted"], "only the .exe on test programs differs")
        self.assertEqual(report["stopped"][last]["went_on"], [])
        self.assertEqual([run["passed"] for run in report["runs"]], [False, True, False], "what ran is as recorded")

    def test_as_span_lite_both_stops_are_told_each_with_what_the_person_chose(self):
        """Each system lacks a test the other has. The check stops at the original, then at the target, and
        finishes with the tests both have and the .exe accepted: five runs, as span-lite's real check."""
        on_linux = [name for name in TESTS if name != "t05"]
        on_windows = [name for name in TESTS if name != "t02"]
        value = self.finished(with_exe(on_linux, on_windows))
        self.assertEqual(value["state"]["stage"], "attention", "the target lacks a test too")
        value = self.on_to_the_target(("program_suffix",))
        self.assertEqual(value["state"]["stage"], "complete")
        text = self.text(value)
        self.assertEqual(
            self.section(text, answer_first.ON_THE_WAY),
            [
                STOPPED,
                "A person then chose to go on without t05.",
                "Target tests on Windows x64 did not pass. The plan names t02, and CTest on the target has no test "
                "of that name. The 3 it has all passed.",
                "A person then chose to go on without t02.",
            ],
        )
        ran = [re.sub(r" GitHub run \d+\.$", "", line) for line in self.section(text, "What ran")]
        self.assertEqual(
            ran,
            [
                "1. Original baseline on Linux x86-64: stopped, 4 checks: this machine has no test named t05.",
                "2. Original baseline on Linux x86-64: passed, 4 checks.",
                "3. Target tests on Windows x64: stopped, 3 checks: this machine has no test named t02.",
                "4. Original baseline on Linux x86-64: passed, 3 checks.",
                "5. Target tests on Windows x64: every test passed, 3 checks; only the .exe on test programs differs, "
                "accepted.",
            ],
        )
        rows = [" ".join(line.split()) for line in self.section(text, "Each check")]
        self.assertEqual(rows[1:4], [name + " Passed Passed printed the same" for name in ("t01", "t03", "t04")])
        self.assertEqual(
            rows[4:],
            [name + " left out left out not compared: left out at a person's choice" for name in ("t05", "t02")],
        )
        self.assertNotIn("Why", text)
        self.assertFalse([line for line in text if GENERAL in line])

    # ---- what must not be said ----

    def test_a_check_that_stops_and_is_not_gone_on_with_says_why_and_no_choice(self):
        value = self.settle(with_exe(TESTS[:-1]))
        self.assertEqual(value["state"]["stage"], "attention")
        text = self.text(value)
        self.assertEqual(self.section(text, "Why"), [STOPPED])
        self.assertNotIn(answer_first.ON_THE_WAY, text)
        self.assertFalse([line for line in text if "chose to go on" in line])
        ran = self.section(text, "What ran")
        self.assertRegex(
            ran[0],
            r"^1\. Original baseline on Linux x86-64: stopped, 4 checks: this machine has no test named t05\. GitHub run \d+\.$",
        )

    def test_a_difference_nobody_accepted_is_still_a_run_that_did_not_pass(self):
        value = self.finished(accept=())
        self.assertEqual(value["state"]["stage"], "attention")
        text = self.text(value)
        why = self.section(text, "Why")
        self.assertEqual(why[0], STOPPED)
        self.assertEqual(why[1], "A person then chose to go on without t05.")
        self.assertTrue(
            why[2].startswith("Target tests on Windows x64 did not pass. Every test passed on the target and printed")
        )
        self.assertIn("started by a different command", why[2])
        ran = self.section(text, "What ran")
        self.assertRegex(ran[2], r"^3\. Target tests on Windows x64: did not pass, 4 checks\.")
        limits = self.section(text, "What this does not show")
        self.assertIn(answer_first.COMPARED, limits)
        self.assertNotIn(answer_first.ONLY_AS_ACCEPTED, limits)

    def test_a_test_that_failed_is_not_said_to_be_one_the_machine_lacks(self):
        def script(argv, step, plan):
            return lacks.machines(TESTS, TESTS, failing=("t02",))(argv, step, plan)

        value = self.settle(script)
        self.assertEqual(value["state"]["stage"], "attention")
        text = self.text(value)
        why = self.section(text, "Why")
        self.assertTrue(
            why[0].startswith(
                "Original baseline on Linux x86-64 did not pass. 1 of 5 tests failed on the original: t02."
            )
        )
        self.assertFalse([line for line in text if "chose to go on" in line or "has no test named" in line])
        self.assertRegex(
            self.section(text, "What ran")[0], r"^1\. Original baseline on Linux x86-64: did not pass, 5 checks\."
        )

    def test_the_same_check_under_the_first_format_reads_as_it_did(self):
        """The check of this class, as a check started before today: the report it had, word for word."""
        value = self.finished()
        before = dict(self.root(), document=dict(self.root()["document"], report="answer-first-v1"))
        self.assertEqual(journey_report.generator(before, value), "journey-report-v11-answer-first")
        text = self.text(value, before)
        self.assertEqual(
            self.section(text, "Why"),
            [
                "Original baseline on Linux x86-64 did not pass. " + GENERAL,
                "Target tests on Windows x64 did not pass. " + GENERAL,
            ],
        )
        ran = self.section(text, "What ran")
        self.assertRegex(ran[0], r"^1\. Original baseline on Linux x86-64: did not pass, 4 checks\.")
        self.assertRegex(ran[2], r"^3\. Target tests on Windows x64: did not pass, 4 checks\.")
        self.assertIn("existing_ctest_suite", text[3])
        self.assertIn("The target differs from the original only in that, in existing_ctest_suite.", text[3])
        self.assertEqual(len(self.section(text, "Each check")), 5, "no row for the test left out")
        self.assertIn(answer_first.COMPARED, self.section(text, "What this does not show"))
        self.assertNotIn(answer_first.ON_THE_WAY, text)


NO_VALGRIND = (
    "Original baseline on Linux x86-64 did not pass. 2 of 5 tests did not run on the original: t04, t05. CTest "
    "could not find the program “valgrind”."
)
HEADING = "The following tests FAILED:"


def as_ctest_says_it(argv, step, plan):
    """Two tests need valgrind, as xml.c's do, and CTest ends its output as a real one does: with a heading
    and the tests under it."""
    outcome = v30.under_valgrind()(argv, step, plan)
    if outcome.exit_code == 8:
        outcome.stdout += (HEADING + "\n\t  4 - t04 (Not Run)\n\t  5 - t05 (Not Run)\n").encode()
    return outcome


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AsXmlC(unittest.TestCase):
    """The first real report of this format (xml.c with valgrind, 6 December 2026) said what stopped the
    original, quoted one line that says nothing, and did not say what the person chose then."""

    TARGET = "linux-arm64"
    setUp = lacks.GoingOnWithoutThem.setUp
    status = lacks.GoingOnWithoutThem.status
    decide = lacks.GoingOnWithoutThem.decide
    settle = lacks.GoingOnWithoutThem.settle
    records = lacks.GoingOnWithoutThem.records
    to_the_end = lacks.GoingOnWithoutThem.to_the_end
    root = AsSpanLite.root
    text = AsSpanLite.text
    section = AsSpanLite.section

    def finished(self, choice):
        self.settle(as_ctest_says_it)
        self.decide(choice)
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        return done

    def test_having_valgrind_installed_is_told_after_the_stop(self):
        text = self.text(self.finished("baseline_with_valgrind"))
        told = self.section(text, answer_first.ON_THE_WAY)
        self.assertEqual(told[0], NO_VALGRIND)
        self.assertEqual(told[-1], "A person then chose to have valgrind installed on the build machines.")
        self.assertFalse([line for line in text if "chose to go on without" in line])

    def test_ctests_heading_is_not_quoted_alone(self):
        text = self.text(self.finished("baseline_with_valgrind"))
        self.assertFalse([line for line in text if line.strip() == HEADING])
        self.assertEqual(len(self.section(text, answer_first.ON_THE_WAY)), 2, "the stop and the choice")

    def test_going_on_without_them_is_told_after_the_stop(self):
        text = self.text(self.finished("baseline_without_missing_tests"))
        told = self.section(text, answer_first.ON_THE_WAY)
        self.assertEqual(told, [NO_VALGRIND, "A person then chose to go on without t04 and t05."])
        rows = [" ".join(line.split()) for line in self.section(text, "Each check")]
        self.assertEqual(
            rows[-2:],
            [name + " left out left out not compared: left out at a person's choice" for name in ("t04", "t05")],
        )

    def test_the_list_of_runs_says_which_program_the_machine_lacks(self):
        ran = self.section(self.text(self.finished("baseline_with_valgrind")), "What ran")
        self.assertRegex(
            ran[0],
            r"^1\. Original baseline on Linux x86-64: stopped, \d checks: this machine has no program “valgrind” to "
            r"start t04 and t05 with\. GitHub run \d+\.$",
        )
        self.assertRegex(ran[1], r"^2\. Original baseline on Linux x86-64: passed, 5 checks\.")

    def test_the_zip_says_the_same_for_a_tool(self):
        value = self.finished("baseline_with_valgrind")
        doc, raw = journey_report.read(self.workspace, value["state"]["downloads"]["zip"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            report = json.loads(archive.read("mission-control/assessment.json"))["report"]
        first = report["stopped"][report["runs"][0]["record"]]
        self.assertEqual(first["no_program"], dict(program="valgrind", tests=["t04", "t05"], installed=True))
        self.assertEqual((first["lacks"], first["went_on"], first["accepted"]), ([], [], None))

    def test_a_check_that_only_stopped_names_the_program_and_no_choice(self):
        value = self.settle(as_ctest_says_it)
        self.assertEqual(value["state"]["stage"], "attention")
        text = self.text(value)
        self.assertEqual(self.section(text, "Why"), [NO_VALGRIND])
        self.assertFalse([line for line in text if "A person then chose" in line])

    def test_under_the_second_format_the_same_check_reads_as_xml_cs_real_report_does(self):
        """The one real report of the second format is kept as it was made: the stop in the check's own
        words, CTest's heading quoted under it, and no line for the choice."""
        value = self.finished("baseline_with_valgrind")
        before = dict(self.root(), document=dict(self.root()["document"], report="answer-first-v2"))
        self.assertEqual(journey_report.generator(before, value), "journey-report-v12-says-why")
        text = self.text(value, before)
        self.assertEqual(self.section(text, answer_first.ON_THE_WAY), [NO_VALGRIND, HEADING.replace(" ", "\xa0")])
        self.assertFalse([line for line in text if "A person then chose" in line])
        ran = self.section(text, "What ran")
        self.assertRegex(ran[0], r"^1\. Original baseline on Linux x86-64: did not pass, \d checks\.")
        doc, raw = journey_report.read(self.workspace, value["state"]["downloads"]["zip"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            report = json.loads(archive.read("mission-control/assessment.json"))["report"]
        self.assertIn("no_program", report["stopped"][report["runs"][0]["record"]], "the check itself is of the third")
        # The same check's records, told for a tool as a check of the second format: the stop in the check's
        # own words, and nothing of the program.
        planned = journey_report._planned_checks(self.workspace, value)
        first = report["runs"][0]["record"]
        told = answer_first.summary(value, before, planned, {})["stopped"][first]
        self.assertEqual(sorted(told), ["accepted", "lacks", "went_on", "words"])
        self.assertIn("CTest could not find the program “valgrind”.", told["words"])
        now = answer_first.summary(value, self.root(), planned, {})["stopped"][first]
        self.assertEqual(now["no_program"]["program"], "valgrind", "with the same records, the third format tells it")

    def test_under_the_first_format_the_same_check_reads_as_it_did(self):
        value = self.finished("baseline_with_valgrind")
        before = dict(self.root(), document=dict(self.root()["document"], report="answer-first-v1"))
        text = self.text(value, before)
        self.assertIn(HEADING.replace(" ", "\xa0"), text, "the line it quoted is still quoted")
        self.assertFalse([line for line in text if "A person then chose" in line])
        self.assertRegex(
            self.section(text, "What ran")[0], r"^1\. Original baseline on Linux x86-64: did not pass, \d checks\."
        )


class ThePieces(unittest.TestCase):
    def test_the_first_paragraph_of_another_kind_keeps_every_sentence(self):
        plain = answer_first.plain_lead
        other = "The ZIP contains the original source. 6/6 target checks passed. The target differs from the original only in that, in x."
        self.assertEqual(plain(other), other, "only a paragraph that begins with the one difference says it twice")
        named = "The ZIP contains the original source. 2 of 6 checks in existing_ctest_suite failed."
        self.assertEqual(
            plain(named), "The ZIP contains the original source. 2 of 6 checks in the project's own tests failed."
        )
        self.assertEqual(plain("Only numbers differ in existing_ctest_suite; x."), "Only numbers differ; x.")
        self.assertEqual(
            plain("It differs in existing_ctest_suite_2."),
            "It differs in existing_ctest_suite_2.",
            "another name is left alone",
        )
        twice = (
            "The ZIP contains the original source. Only its line endings (\\r\\n against \\n) differ in hello; every "
            "check passed. A said before the run that a difference only in its line endings is accepted. The target "
            "differs from the original only in that, in hello. More."
        )
        self.assertEqual(plain(twice).count("only in"), 1)
        self.assertTrue(plain(twice).endswith("is accepted. More."))

    def test_what_a_request_to_a_model_came_back_as(self):
        """As Mustache's real report: three requests, each said only to have had a "response received"."""
        attempt = dict(
            number=1, requested_model="model-a", reported_model="model-a", state="response received", reason=None
        )
        asked = "Repair attempt 1: model-a was asked; the provider reported model-a"
        words = answer_first.attempt_words
        self.assertEqual(words(attempt, "patch"), asked + "; it proposed a change.")
        self.assertEqual(
            words(attempt, "needs_information"), asked + "; it asked a question instead of proposing a change."
        )
        self.assertEqual(words(attempt, "no_change"), asked + "; it said that no change is needed.")
        self.assertEqual(
            words(attempt, None), asked + "; response received.", "an answer with no record of what it was"
        )
        self.assertEqual(words(dict(attempt, state="awaiting collection"), None), asked + "; awaiting collection.")
        refused = dict(
            attempt,
            reason="The model's answer was not in the form Portsmith requires, so nothing from it was used. "
            "You can request a new proposal. (Detail: Edit path is read-only, absent or duplicated.)",
        )
        self.assertEqual(
            words(refused, None),
            asked + ". The model's answer was not in the form Portsmith requires, so nothing from it was used. "
            "(Detail: Edit path is read-only, absent or duplicated.)",
        )
        self.assertEqual(words(refused, "patch"), words(refused, None), "a reason comes before what the answer was")
        lost = dict(
            attempt, state="no returned patch", reason="The provider did not answer in time.", reported_model=None
        )
        self.assertEqual(
            words(lost, None),
            "Repair attempt 1: model-a was asked; the provider reported no model name. The provider did not answer in time.",
        )
        unnamed = dict(attempt, requested_model=None, number=3)
        self.assertTrue(words(unnamed, "patch").startswith("Repair attempt 3: an unnamed model was asked; "))

    def test_a_report_of_the_first_format_keeps_its_words_for_a_request_whatever_it_is_given(self):
        attempt = dict(
            number=1,
            request_id="q",
            requested_model="model-a",
            reported_model="model-a",
            state="response received",
            reason="The model's answer was not in the form Portsmith requires, so nothing from it was used.",
        )
        value = dict(executions=[], candidate_revision="r", plan={}, proposal=None, attempts=[attempt], state={})
        as_it_was = "Repair attempt 1: model-a was asked; the provider reported model-a; response received."

        def written(report):
            lines = []
            root = dict(document=dict(report=report, target="linux-arm64"), revision_id="r")
            answer_first.write(
                lambda text, *style: lines.append(text),
                dict(heading="h", code="c"),
                value,
                root,
                {},
                "title",
                lambda text: text,
                planned={},
                answers={"q": "patch"},
            )
            return [line for line in lines if line.startswith("Repair attempt")]

        self.assertEqual(written("answer-first-v1"), [as_it_was])
        self.assertEqual(
            written("answer-first-v2"),
            [as_it_was.replace("; response received.", ". " + attempt["reason"])],
        )

    def test_installed_is_said_only_when_that_program_was_installed_for_those_tests(self):
        from mission_control_next.workflow.guided import why_stopped

        doc = dict(label="Original baseline", passed=False, stages=[], source_revision="r")
        runs = [dict(id="one", document=doc)]

        def told(had):
            value = dict(executions=runs, candidate_revision="r", tools_installed=had)
            with (
                patch.object(why_stopped, "tests_whose_program_is_missing", return_value=(["a", "b"], "valgrind")),
                patch.object(why_stopped, "of_the_original", return_value="words"),
            ):
                return answer_first.stops(value, {"one": []}, None, True)["one"]["no_program"]

        asked = dict(program="valgrind", tests=["a", "b"])
        self.assertEqual(told(dict(tools=["valgrind"], tests=["a", "b"])), dict(asked, installed=True))
        self.assertEqual(told(dict(tools=["valgrind"], tests=["a", "b", "c"])), dict(asked, installed=True))
        for had in (
            None,
            {},
            dict(tools=["gdb"], tests=["a", "b"]),
            dict(tools=["valgrind"], tests=["a"]),
            dict(tools=[]),
        ):
            with self.subTest(had=had):
                self.assertEqual(told(had), dict(asked, installed=False))

    def test_names_are_joined_as_a_person_writes_them(self):
        self.assertEqual(answer_first._named(["a"]), "a")
        self.assertEqual(answer_first._named(["a", "b"]), "a and b")
        self.assertEqual(answer_first._named(["a", "b", "c"]), "a, b and c")

    def test_a_run_without_its_plan_keeps_the_general_cause(self):
        doc = dict(label="Original baseline", passed=False, stages=[], source_revision="r")
        value = dict(executions=[dict(id="one", document=doc)], candidate_revision="r")
        self.assertEqual(
            answer_first.stops(value, None), dict(one=dict(words=None, lacks=[], went_on=[], accepted=None))
        )
        self.assertEqual(answer_first.stops(dict(value, executions=[]), {}), {})

    def test_only_the_latest_target_run_of_the_final_source_can_be_the_accepted_one(self):
        def run(identifier, label, passed, revision="r"):
            return dict(id=identifier, document=dict(label=label, passed=passed, source_revision=revision))

        shown = dict(accepted_difference=dict(kind="line_endings"))
        runs = [run("a", "Target tests", False), run("b", "Original baseline", False), run("c", "Target tests", False)]
        value = dict(executions=runs, candidate_revision="r")
        self.assertEqual(answer_first.accepted_run(value, shown), "c")
        self.assertIsNone(answer_first.accepted_run(value, {}), "nothing was accepted")
        self.assertIsNone(answer_first.accepted_run(value, None))
        after = dict(value, executions=[*runs, run("d", "Original baseline", False)])
        self.assertEqual(answer_first.accepted_run(after, shown), "c", "an original run is never the accepted one")
        passed = dict(value, executions=[*runs, run("d", "Target tests", True)])
        self.assertIsNone(answer_first.accepted_run(passed, shown), "a run that passed needed no acceptance")
        other = dict(value, executions=[run("a", "Target tests", False, "earlier")])
        self.assertIsNone(answer_first.accepted_run(other, shown), "a run of another source")

    def test_the_formats(self):
        first, second, third = (dict(document=dict(report="answer-first-v%d" % n)) for n in (1, 2, 3))
        formats = (answer_first.FIRST_FORMAT, answer_first.SECOND_FORMAT, answer_first.FORMAT)
        self.assertEqual(formats, ("answer-first-v1", "answer-first-v2", "answer-first-v3"))
        self.assertEqual([answer_first.says_why(r) for r in (first, second, third)], [False, True, True])
        self.assertEqual([answer_first.says_the_choice(r) for r in (first, second, third)], [False, False, True])
        self.assertEqual(answer_first.generator_version(third), "journey-report-v13-says-the-choice")
        self.assertTrue(answer_first.applies(first) and answer_first.applies(second))
        self.assertEqual((answer_first.says_why(first), answer_first.says_why(second)), (False, True))
        self.assertEqual(answer_first.generator_version(first), "journey-report-v11-answer-first")
        self.assertEqual(answer_first.generator_version(second), "journey-report-v12-says-why")
        for other in (dict(document={}), dict(document=dict(report="another")), dict(document=dict(report=None))):
            self.assertFalse(answer_first.applies(other))
            self.assertFalse(answer_first.says_why(other))
        reviewed = dict(document=dict(report="answer-first-v2", translation_review="t"))
        self.assertFalse(answer_first.applies(reviewed) or answer_first.says_why(reviewed))

    def test_a_new_check_is_started_with_the_second_format(self):
        self.assertEqual(answer_first.FORMAT, "answer-first-v3")


if __name__ == "__main__":
    unittest.main()
