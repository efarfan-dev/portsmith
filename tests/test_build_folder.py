"""The name of the folder the build helper works in is not compared, and nothing else is let through with it.

On 4 December 2026 cJSON was checked from Linux x64 to Windows x64 with build helper v26, and all 22 of its
tests ran and passed on Windows for the first time. The check still stopped. 21 tests counted as different,
and the only difference in what they printed was the name of their own source file: it begins
"/tmp/mission-control-project/source/" on Linux and "C:\\mission-control-project\\source\\" on Windows. Those
folders are ours. The project did not choose them, and a person who builds it somewhere else gets another.

Under comparison rules v7 how that folder is named in a line is not compared, nor is "\\" for "/" in the
file name that follows it on Windows, for a test that CTest ran. These self-tests try to get more left out
than that: another file, another line number, an .exe, another folder that only looks like ours, a folder
on one machine only, a word a program prints where the folder would be, a line more, a program that CTest
did not run. They also hold a result made under the earlier rules to what it said.

The whole checks use the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
import test_accept_difference as accept
import test_google_test_times as times
from test_helper_v24 import junit
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.reports import journey_report, outcomes
from mission_control_next.web_api.public_data import external
from mission_control_next.workflow.guided import journey, journey_execution

V6 = "google-test-times-are-not-compared-v6"
V7 = "our-build-folder-is-one-place-v7"

LINUX, WINDOWS, MAC = (
    "/tmp/mission-control-project",
    "C:/mission-control-project",
    "/private/tmp/mission-control-project",
)
# What one of cJSON's tests printed on each machine in the real run, shortened.
ON_LINUX = (
    "/tmp/mission-control-project/source/tests/parse_examples.c:283:file_test1_should_be_parsed_and_printed:PASS\n"
    "/tmp/mission-control-project/source/tests/parse_examples.c:288:file_test6_should_not_be_parsed:PASS\n"
    "\n"
    "-----------------------\n"
    "2 Tests 0 Failures 0 Ignored \n"
    "OK\n"
)
ON_WINDOWS = ON_LINUX.replace(
    "/tmp/mission-control-project/source/tests/", "C:\\mission-control-project\\source\\tests\\"
)
ONE = "/tmp/mission-control-project/source/a.c:7:name:PASS\n"


def compared(pairs, *, rules=V7, folders=(LINUX, WINDOWS), by_ctest=None, again=None, codes=(0, 0), errors=("", "")):
    """The comparison of what each check printed on the original and on the target, as the app makes it."""
    left = {name: (before, errors[0], codes[0]) for name, (before, _) in pairs.items()}
    right = {name: (after, errors[1], codes[1]) for name, (_, after) in pairs.items()}
    second = {name: (text, errors[0], codes[0]) for name, text in (again or {}).items()} or None
    return outcomes.compare_outputs(
        left,
        right,
        list(pairs),
        rules=rules,
        again=second,
        by_ctest=set(pairs) if by_ctest is None else by_ctest,
        folders=folders,
    )


class OnlyTheFoldersName(unittest.TestCase):
    def test_the_folder_alone_is_not_a_difference_and_the_check_is_listed(self):
        self.assertNotEqual(ON_LINUX, ON_WINDOWS)
        proof = compared({"parse_examples": (ON_LINUX, ON_WINDOWS), "same": ("ok\n", "ok\n")})
        self.assertEqual(proof["different"], [])
        self.assertEqual(proof["source_folder"], ["parse_examples"], "only the check that named the folder is listed")
        self.assertEqual(proof["folders"], [LINUX, WINDOWS], "kept, so the result reads again as it was made")
        self.assertTrue(proof["complete"])
        self.assertEqual(proof["rules"], V7)
        self.assertNotIn("numbers_only", proof)
        self.assertNotIn("test_times", proof)

    def test_each_way_windows_may_write_it_and_each_place_in_a_line(self):
        for before, after in (
            (ONE, "C:\\mission-control-project\\source\\a.c:7:name:PASS\n"),
            (ONE, "C:/mission-control-project/source/a.c:7:name:PASS\n"),
            (ONE, "C:/mission-control-project\\source/a.c:7:name:PASS\n"),
            (ONE, "c:\\mission-control-project\\source\\a.c:7:name:PASS\n"),
            ("in /tmp/mission-control-project/source/a.c", "in C:\\mission-control-project\\source\\a.c"),
            (
                "at -I/tmp/mission-control-project/source/include done\n",
                "at -IC:\\mission-control-project\\source\\include done\n",
            ),  # fmt: skip
            (
                "/tmp/mission-control-project/source/a.c includes /tmp/mission-control-project/source/a.h\n",
                "C:\\mission-control-project\\source\\a.c includes C:/mission-control-project/source/a.h\n",
            ),
            ("cwd /tmp/mission-control-project\n", "cwd C:\\mission-control-project\n"),
            ("cwd /tmp/mission-control-project/\n", "cwd C:\\mission-control-project\\\n"),
            ('"/tmp/mission-control-project/build/x.txt"\n', '"C:\\mission-control-project\\build\\x.txt"\n'),
            ("/tmp/mission-control-project/source/a.c:7\r\n", "C:\\mission-control-project\\source\\a.c:7\r\n"),
        ):
            with self.subTest(after):
                proof = compared({"t": (before, after)})
                self.assertEqual((proof["different"], proof.get("source_folder")), ([], ["t"]))

    def test_anything_else_in_such_a_line_is_still_a_difference(self):
        for before, after in (
            (ONE, "C:\\mission-control-project\\source\\b.c:7:name:PASS\n"),  # another file
            (ONE, "C:\\mission-control-project\\source\\a.c:8:name:PASS\n"),  # another line of it
            (ONE, "C:\\mission-control-project\\source\\a.c:7:name:FAIL\n"),  # another result
            (ONE, "C:\\mission-control-project\\source\\A.c:7:name:PASS\n"),  # another letter case in the name
            (ONE, "C:\\mission-control-project\\sources\\a.c:7:name:PASS\n"),  # another folder inside ours
            (ONE, "C:\\mission-control-project\\a.c:7:name:PASS\n"),
            (ONE, "C:\\mission-control-project\\source\\a.c\\:7:name:PASS\n"),  # a slash more
            # The name ends at the colon. A slash after it follows no folder of ours and is compared as printed.
            (
                "/tmp/mission-control-project/source/a.c:7:tests/x\n",
                "C:\\mission-control-project\\source\\a.c:7:tests\\x\n",
            ),
            (ONE, "C:\\mission-control-project\\source\\a.c:7:name:PASS\r\n"),  # another line ending
            (ONE, " C:\\mission-control-project\\source\\a.c:7:name:PASS\n"),  # something before it
            (
                "/tmp/mission-control-project/build/tests/unit\n",
                "C:\\mission-control-project\\build\\tests\\unit.exe\n",
            ),
            ("cwd /tmp/mission-control-project\n", "cwd C:\\mission-control-project\\\n"),  # a slash at its end
            (ONE + ONE, "C:\\mission-control-project\\source\\a.c:7:name:PASS\n" + ONE.replace(":7:", ":9:")),
        ):
            with self.subTest(after):
                proof = compared({"t": (before, after)})
                self.assertEqual(proof["different"], ["t"])

    def test_a_folder_that_only_looks_like_ours_is_compared_as_it_was_printed(self):
        for before, after in (
            (ONE, "D:\\mission-control-project\\source\\a.c:7:name:PASS\n"),  # another drive
            (ONE, "C:\\Mission-Control-Project\\source\\a.c:7:name:PASS\n"),  # not as the request names it
            (ONE, "C:\\mission-control-project2\\source\\a.c:7:name:PASS\n"),  # a longer name
            (ONE, "C:\\mission-control-project.old\\source\\a.c:7:name:PASS\n"),
            (ONE, "C:\\mission-control-project-b\\source\\a.c:7:name:PASS\n"),
            (ONE, "C:\\mission-control\\source\\a.c:7:name:PASS\n"),  # a shorter one
            (ONE, "C:mission-control-project\\source\\a.c:7:name:PASS\n"),  # no slash after the drive
            (ONE, "\\mission-control-project\\source\\a.c:7:name:PASS\n"),  # no drive
            (ONE, "source\\a.c:7:name:PASS\n"),  # no folder at all
            ("/home/someone/source/a.c:7:name:PASS\n", "C:\\mission-control-project\\source\\a.c:7:name:PASS\n"),
            ("/tmp/mission-control-project2/source/a.c\n", "C:\\mission-control-project\\source\\a.c\n"),
            ("/tmp/mission-control-project2/source/a.c\n", "C:\\mission-control-project2\\source\\a.c\n"),
            ("/var/mission-control-project/source/a.c\n", "C:\\mission-control-project\\source\\a.c\n"),
            ("tests/a.c:7\n", "tests\\a.c:7\n"),  # a slash that follows no folder of ours
        ):
            with self.subTest(after):
                proof = compared({"t": (before, after)})
                self.assertEqual(proof["different"], ["t"])
                self.assertNotIn("source_folder", proof)
                self.assertNotIn("folders", proof)

    def test_the_folder_on_one_machine_only_is_a_difference(self):
        for before, after in (
            (ONE, "a.c:7:name:PASS\n"),
            ("a.c:7:name:PASS\n", "C:\\mission-control-project\\source\\a.c:7:name:PASS\n"),
            (
                ONE + "more\n",
                "C:\\mission-control-project\\source\\a.c:7:name:PASS\nC:\\mission-control-project\\more\n",
            ),
            ("/tmp/mission-control-project/a /tmp/mission-control-project/a\n", "C:\\mission-control-project\\a a\n"),
        ):
            with self.subTest(after):
                self.assertEqual(compared({"t": (before, after)})["different"], ["t"])

    def test_a_word_a_program_prints_is_never_taken_for_the_folder(self):
        """Nothing is written in the folder's place, so a program that prints such a word is compared whole."""
        for word in ("{workspace}", "{folder}", "<folder>", ""):
            with self.subTest(word):
                proof = compared({"t": (word + "/source/a.c:7\n", "C:\\mission-control-project\\source\\a.c:7\n")})
                self.assertEqual(proof["different"], ["t"])
                proof = compared({"t": ("/tmp/mission-control-project/source/a.c:7\n", word + "\\source\\a.c:7\n")})
                self.assertEqual(proof["different"], ["t"])

    def test_on_the_other_systems_a_backslash_is_part_of_a_name(self):
        """Only Windows reads "\\" as "/". A Linux file may really be named with one."""
        proof = compared(
            {"t": ("/tmp/mission-control-project/source\\a.c\n", "C:\\mission-control-project\\source\\a.c\n")}
        )
        self.assertEqual(proof["different"], ["t"])
        both_posix = compared(
            {"t": ("/tmp/mission-control-project/source/a.c\n", "/private/tmp/mission-control-project/source\\a.c\n")},
            folders=(LINUX, MAC),
        )
        self.assertEqual(both_posix["different"], ["t"])

    def test_the_name_ends_at_a_character_no_windows_file_name_can_hold(self):
        """What follows such a character follows no folder of ours: a slash there is compared as it was printed."""
        for end in ':*?"<>|':
            with self.subTest(end):
                before = "/tmp/mission-control-project/source/a.c%sb/c\n" % end
                after = "C:\\mission-control-project\\source\\a.c%sb\\c\n" % end
                self.assertEqual(compared({"t": (before, after)})["different"], ["t"])
                same = compared({"t": (before, after.replace("b\\c", "b/c"))})
                self.assertEqual((same["different"], same["source_folder"]), ([], ["t"]))

    def test_a_name_with_a_space_in_it_ends_at_the_space(self):
        """Said, not hidden: what follows the space is compared as it was printed, so such a line still differs."""
        proof = compared(
            {
                "t": (
                    "/tmp/mission-control-project/source/my file/a.c\n",
                    "C:\\mission-control-project\\source\\my file\\a.c\n",
                )
            }
        )
        self.assertEqual(proof["different"], ["t"])
        same_after = compared(
            {
                "t": (
                    "/tmp/mission-control-project/source/my file.c\n",
                    "C:\\mission-control-project\\source\\my file.c\n",
                )
            }
        )
        self.assertEqual((same_after["different"], same_after["source_folder"]), ([], ["t"]))

    def test_another_line_that_differs_is_shown_as_it_was_printed(self):
        """The folder is read past; the answer beside it is not, and the lines shown are the real ones."""
        proof = compared({"t": (ON_LINUX + "sum 19\n", ON_WINDOWS + "sum 20\n")})
        self.assertEqual(proof["different"], ["t"])
        self.assertEqual(proof["numbers_only"]["t"], [["sum 19", "sum 20"]], "not a line that names the folder")
        self.assertEqual(proof["source_folder"], ["t"], "its folder was still read past, and it says so")

    def test_a_line_more_or_less_is_a_difference(self):
        for after in (ON_WINDOWS + "extra\n", ON_WINDOWS.replace("OK\n", "")):
            proof = compared({"t": (ON_LINUX, after)})
            self.assertEqual(proof["different"], ["t"])
            self.assertNotIn("source_folder", proof, "with another number of lines nothing is read past")

    def test_how_the_check_ended_is_still_compared(self):
        self.assertEqual(compared({"t": (ON_LINUX, ON_WINDOWS)}, codes=(0, 1))["different"], ["t"])

    def test_what_went_to_the_error_stream_is_read_the_same_way(self):
        proof = compared({"t": ("ok\n", "ok\n")}, errors=(ON_LINUX, ON_WINDOWS))
        self.assertEqual((proof["different"], proof["source_folder"]), ([], ["t"]))
        proof = compared({"t": ("ok\n", "ok\n")}, errors=(ON_LINUX, ON_WINDOWS + "warning\n"))
        self.assertEqual(proof["different"], ["t"])

    def test_a_program_that_ctest_did_not_run_is_compared_whole(self):
        """The build helper compares such a program's output too, and it has no rule for this folder."""
        proof = compared({"program": (ON_LINUX, ON_WINDOWS)}, by_ctest=set())
        self.assertEqual(proof["different"], ["program"])
        self.assertNotIn("source_folder", proof)
        mixed = compared({"program": (ON_LINUX, ON_WINDOWS), "test": (ON_LINUX, ON_WINDOWS)}, by_ctest={"test"})
        self.assertEqual((mixed["different"], mixed["source_folder"]), (["program"], ["test"]))

    def test_output_that_is_not_text_is_left_alone(self):
        left, right = {"t": (None, "", 0)}, {"t": (None, "", 0)}
        proof = outcomes.compare_outputs(left, right, ["t"], rules=V7, by_ctest={"t"}, folders=(LINUX, WINDOWS))
        self.assertEqual(proof["different"], [])
        found = tuple(outcomes._folder_pattern(folder) for folder in (LINUX, WINDOWS))
        self.assertEqual(outcomes._folder_as(None, ON_WINDOWS, found), ON_WINDOWS)
        self.assertIsNone(outcomes._folder_as(ON_LINUX, None, found))


class WhichFolders(unittest.TestCase):
    def test_a_folder_we_do_not_know_is_not_read_past(self):
        """An original from a capture kit ran in a folder of its owner's; a first helper's request names none."""
        for folders in (
            None,
            (None, WINDOWS),
            (LINUX, None),
            (LINUX, ""),
            (LINUX, "/"),
            (LINUX, 5),
            (LINUX, ["C:/mission-control-project"]),
            (LINUX,),
            (LINUX, WINDOWS, WINDOWS),
            "ab",
            {LINUX: WINDOWS},
        ):
            with self.subTest(repr(folders)):
                proof = compared({"t": (ON_LINUX, ON_WINDOWS)}, folders=folders)
                self.assertEqual(proof["different"], ["t"])
                self.assertNotIn("source_folder", proof)
                self.assertNotIn("folders", proof)

    def test_the_folders_are_the_ones_given_and_no_others(self):
        other = compared({"t": (ON_LINUX, ON_WINDOWS)}, folders=(LINUX, "D:/mission-control-project"))
        self.assertEqual(other["different"], ["t"])
        swapped = compared({"t": (ON_LINUX, ON_WINDOWS)}, folders=(WINDOWS, LINUX))
        self.assertEqual(swapped["different"], ["t"], "each machine's output is read with its own folder")
        back = compared({"t": (ON_WINDOWS, ON_LINUX)}, folders=(WINDOWS, LINUX))
        self.assertEqual((back["different"], back["source_folder"]), ([], ["t"]), "from Windows to Linux too")

    def test_a_mac_and_a_linux_machine(self):
        on_mac = ON_LINUX.replace("/tmp/", "/private/tmp/")
        proof = compared({"t": (ON_LINUX, on_mac)}, folders=(LINUX, MAC))
        self.assertEqual((proof["different"], proof["source_folder"]), ([], ["t"]))
        back = compared({"t": (on_mac, ON_LINUX)}, folders=(MAC, LINUX))
        self.assertEqual((back["different"], back["source_folder"]), ([], ["t"]))
        windows = compared({"t": (on_mac, ON_WINDOWS)}, folders=(MAC, WINDOWS))
        self.assertEqual((windows["different"], windows["source_folder"]), ([], ["t"]))
        for longer in ("2", ".old", "-b", "_b"):
            with self.subTest(longer):
                pair = (
                    "/tmp/mission-control-project%s/a.c\n" % longer,
                    "/private/tmp/mission-control-project%s/a.c\n" % longer,
                )
                proof = compared({"t": pair}, folders=(LINUX, MAC))
                self.assertEqual(proof["different"], ["t"], "another folder, on both machines")
                self.assertNotIn("source_folder", proof)

    def test_the_same_folder_on_both_machines_changes_nothing(self):
        """Linux x64 to Linux ARM64: the folder has one name, and what differs beside it is a difference."""
        same = compared({"t": (ON_LINUX, ON_LINUX)}, folders=(LINUX, LINUX))
        self.assertEqual(same["different"], [])
        self.assertNotIn("source_folder", same)
        proof = compared({"t": (ONE, ONE.replace(":7:", ":8:"))}, folders=(LINUX, LINUX))
        self.assertEqual(proof["different"], ["t"])
        self.assertNotIn("source_folder", proof)

    def test_two_windows_machines(self):
        """Windows x64 to Windows ARM64: one folder, which a program may write in more than one way."""
        proof = compared(
            {"t": ("C:\\mission-control-project\\source\\a.c:7\n", "c:/mission-control-project/source/a.c:7\n")},
            folders=(WINDOWS, WINDOWS),
        )
        self.assertEqual((proof["different"], proof["source_folder"]), ([], ["t"]))
        for longer in ("2", ".old", "-b", "_b"):
            with self.subTest(longer):
                pair = (
                    "C:\\mission-control-project%s\\source\\a.c:7\n" % longer,
                    "c:/mission-control-project%s/source/a.c:7\n" % longer,
                )
                proof = compared({"t": pair}, folders=(WINDOWS, WINDOWS))
                self.assertEqual(proof["different"], ["t"], "another folder: compared as it was printed")
                self.assertNotIn("source_folder", proof)

    def test_the_folder_a_run_worked_in_is_read_from_its_request(self):
        report = dict(request=dict(capture_plan=dict(runner=dict(workspace=WINDOWS))))
        self.assertEqual(journey_execution._helper_folder(report), WINDOWS)
        for nothing in (
            None,
            {},
            dict(request=None),
            dict(request={}),
            dict(request=dict(capture_plan=None)),
            dict(request=dict(capture_plan=dict(runner={}))),
            dict(request=dict(capture_plan=dict(runner=dict(workspace=None)))),
            dict(request=dict(capture_plan=dict(runner=dict(workspace=["C:/x"])))),
        ):
            with self.subTest(repr(nothing)):
                self.assertIsNone(journey_execution._helper_folder(nothing))

    def test_an_original_from_a_capture_kit_ran_in_a_folder_we_do_not_know(self):
        def report(folder):
            return dict(request=dict(capture_plan=dict(runner=dict(workspace=folder))))

        ours = journey_execution._helper_folders({}, report(LINUX), report(WINDOWS))
        self.assertEqual(ours, (LINUX, WINDOWS))
        self.assertEqual(journey_execution._helper_folders({}, None, report(WINDOWS)), (None, WINDOWS))
        kit = dict(imported_baseline=dict(record="capture"))
        self.assertIsNone(journey_execution._helper_folders(kit, report(LINUX), report(WINDOWS)))
        self.assertIsNone(journey_execution._helper_folders(kit, None, report(WINDOWS)))


class BesideTheOtherRules(unittest.TestCase):
    """v7 keeps what v5 and v6 do, in the same check and in the same line."""

    def test_google_tests_times_beside_the_folder(self):
        proof = compared({"t": (ON_LINUX + times.X64, ON_WINDOWS + times.ARM64)})
        self.assertEqual(proof["different"], [])
        self.assertEqual((proof["source_folder"], proof["test_times"]), (["t"], ["t"]))

    def test_a_line_that_holds_both(self):
        """A test named for a file it was given, as Google Test names one with a parameter."""
        before = '[       OK ] Files/Parse.Works/"/tmp/mission-control-project/source/data/a.json" (3 ms)\n'
        after = '[       OK ] Files/Parse.Works/"C:\\mission-control-project\\source\\data\\a.json" (14 ms)\n'
        proof = compared({"t": (before, after)})
        self.assertEqual(proof["different"], [])
        self.assertEqual((proof["source_folder"], proof["test_times"]), (["t"], ["t"]))
        other = compared({"t": (before, after.replace("a.json", "b.json"))})
        self.assertEqual(other["different"], ["t"], "another file is still another file")

    def test_a_changing_line_beside_the_folder_is_still_set_aside(self):
        proof = compared({"t": ("seed 11\n" + ON_LINUX, "seed 13\n" + ON_WINDOWS)}, again={"t": "seed 12\n" + ON_LINUX})
        self.assertEqual(proof["different"], [])
        self.assertEqual(proof["changes_by_itself"], {"t": [["seed 11", "seed 12", "seed 13"]]})
        self.assertEqual(proof["source_folder"], ["t"])

    def test_a_second_run_that_differs_elsewhere_proves_nothing_as_before(self):
        proof = compared({"t": ("sum 19\n" + ON_LINUX, "sum 20\n" + ON_WINDOWS)}, again={"t": "sum 19\n" + ON_LINUX})
        self.assertEqual(proof["different"], ["t"])
        self.assertEqual(proof["numbers_only"]["t"], [["sum 19", "sum 20"]])


class EarlierResultsReadAsTheyDid(unittest.TestCase):
    def test_new_results_are_made_under_rules_that_read_past_the_folder_as_v7_does(self):
        """This said new results are made under v7. v8 is v7 with one thing more (test_helper_v28: a byte kept
        as its number is not a number). For these lines it says what v7 says."""
        self.assertEqual(outcomes.OUTPUT_RULES, "valgrinds-own-lines-are-not-compared-v9")
        for pairs in ({"t": (ON_LINUX, ON_WINDOWS)}, {"t": (ONE, ONE.replace(":7:", ":8:"))}, {"t": (ONE, ONE)}):
            with self.subTest(list(pairs)):
                now = compared(pairs, rules=outcomes.OUTPUT_RULES, by_ctest={"t"})
                self.assertEqual(now, compared(pairs, by_ctest={"t"}) | {"rules": outcomes.OUTPUT_RULES})

    def test_a_result_made_under_an_earlier_rule_still_calls_the_folder_a_difference(self):
        for rules in (None, "output-kept-in-part-is-not-compared-v2", "cmake-elapsed-times-v3",
                      "numbers-only-differences-shown-v4", "what-changes-by-itself-is-set-aside-v5", V6):  # fmt: skip
            with self.subTest(rules):
                proof = compared({"t": (ON_LINUX, ON_WINDOWS)}, rules=rules)
                self.assertEqual(proof["different"], ["t"])
                self.assertNotIn("source_folder", proof)
                self.assertNotIn("folders", proof)

    def test_with_no_folder_of_ours_in_it_v7_is_v6_word_for_word(self):
        cases = (
            {"chrono": (times.X64, times.ARM64)},
            {"queue": ("5 ns/iter\n", "9 ns/iter\n")},
            {"cmake": ("-- Configuring done (0.3s)\nsame\n", "-- Configuring done (0.2s)\nsame\n")},
            {"a": ("x\n", "x\n"), "b": ("x\n", "y\n")},
            {"endings": ("x\n", "x\r\n")},
            {"paths": ("tests/a.c:7\n", "tests\\a.c:7\n")},
        )
        for pairs in cases:
            with self.subTest(list(pairs)):
                again = {name: before for name, (before, _) in pairs.items()}
                before = compared(pairs, again=again, rules=V6)
                self.assertEqual(compared(pairs, again=again), before | {"rules": V7})
                self.assertEqual(compared(pairs, again=again, folders=None), before | {"rules": V7})

    def test_from_the_records_of_a_run(self):
        """Read as the app reads a saved run: the tests CTest ran are found in the target's own record."""
        original = [
            dict(name="suite", phase="check", ctest_junit=junit({"parse": ON_LINUX, "print": "ok\n"})),
            dict(name="suite-again", phase="repeat", ctest_junit=junit({"parse": ON_LINUX, "print": "ok\n"})),
            dict(name="program", phase="check", stdout=ON_LINUX, stderr="", exit_code=0),
        ]
        target = [
            dict(name="suite", phase="check", ctest_junit=junit({"parse": ON_WINDOWS, "print": "ok\n"})),
            dict(name="program", phase="check", stdout=ON_WINDOWS, stderr="", exit_code=0),
        ]
        names = ["parse", "print", "program"]
        for rules, different, named in ((V7, ["program"], ["parse"]), (V6, ["parse", "program"], None)):
            by_ctest: set = set()
            left = outcomes.case_outputs(original, rules)
            right = outcomes.case_outputs(target, rules, None, by_ctest)
            proof = outcomes.compare_outputs(
                left,
                right,
                names,
                rules=rules,
                again=outcomes.second_outputs(original, rules),
                by_ctest=by_ctest,
                folders=(LINUX, WINDOWS),
            )
            self.assertEqual((proof["different"], proof.get("source_folder")), (different, named))

    def test_the_words_of_a_result(self):
        self.assertEqual(outcomes._said_of_folder({}), "")
        self.assertEqual(outcomes._said_of_folder(dict(source_folder=[])), "")
        self.assertEqual(
            outcomes._said_of_folder(dict(source_folder=["parse"])),
            "parse printed the name of the folder the build ran in, which is a different folder on each machine. "
            "That name was not compared. ",
        )
        self.assertIn("parse and 2 more printed", outcomes._said_of_folder(dict(source_folder=["parse", "a", "b"])))

    def test_the_line_in_a_report(self):
        def line(**proof):
            tested = dict(matched=True, passed=True, output_comparison=proof)
            return journey_report.outcome(dict(state=dict(stage="packaging", test_result=tested)))

        matched = "Recorded baseline and target checks matched"
        self.assertEqual(line(), matched)
        self.assertEqual(
            line(source_folder=["a"]), matched + " · the name of the build folder was not compared in 1 check"
        )
        self.assertEqual(
            line(source_folder=["a", "b"], test_times=["b", "c"]),
            matched + " · the times Google Test prints and the name of the build folder were not compared in 3 checks",
        )
        self.assertEqual(
            line(test_times=["b", "c"]), matched + " · the times Google Test prints were not compared in 2 checks"
        )


def said(plan, name):
    """What a test prints on each machine: the full name of its own source file with its result, as cJSON's do."""
    folder = plan["runner"]["workspace"]
    if plan["platform"]["os"] == "windows":
        return folder.replace("/", "\\") + "\\source\\tests\\%s.c:283:it_parses:PASS\nOK\n" % name
    return folder + "/source/tests/%s.c:283:it_parses:PASS\nOK\n" % name


def names_its_source(argv, step, plan):
    """Every test passes on both machines and names its own source file."""
    outcome = PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        for name in TEST_NAMES:
            outcome.junit = outcome.junit.replace(
                'name="%s" classname="%s" status="run">' % (name, name),
                'name="%s" classname="%s" status="run"><system-out>%s</system-out>'
                % (name, name, escape(said(plan, name))),
            )
    return outcome


def a_wrong_answer_too(argv, step, plan):
    outcome = names_its_source(argv, step, plan)
    if getattr(outcome, "junit", None):
        outcome.junit = outcome.junit.replace(
            "OK\n", "sum 20\nOK\n" if plan["platform"]["os"] == "windows" else "sum 19\nOK\n"
        )
    return outcome


def with_exe(script):
    """`script`, with each test's own program listed by CTest, so with .exe at its end on Windows."""

    def played(argv, step, plan):
        if step["phase"] == "inventory":
            windows = plan["platform"]["os"] == "windows"
            folder = plan["runner"]["workspace"] + "/build/tests/"
            tests = [dict(name=name, command=[folder + name + (".exe" if windows else "")]) for name in TEST_NAMES]
            return github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": tests}).encode())
        outcome = script(argv, step, plan)
        if step["phase"] == "build" and step["name"].endswith("build"):
            # The build leaves each test's own program where CTest lists it.
            outcome.executables = [
                plan["runner"]["config"]["build"]["executable"],
                *("tests/" + name for name in TEST_NAMES),
            ]
        return outcome

    return played


def prints_the_same(argv, step, plan):
    """Every test passes and prints the same on both machines."""
    outcome = PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        outcome.junit = outcome.junit.replace('status="run">', 'status="run"><system-out>ok\n</system-out>')
    return outcome


# As cJSON on Windows: the tests name their source, and CTest lists each test's own program with .exe.
with_exe_on_its_test_programs = with_exe(names_its_source)
PASSING = github.tests(TEST_NAMES)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheck(unittest.TestCase):
    """From Linux x64 to Windows x64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    take = accept.AcceptingADifference.accept

    def test_a_check_that_differs_only_in_that_folder_matches_and_says_what_was_read_past(self):
        value = self.start("windows-x64", names_its_source)
        target = self.target(value)["document"]
        self.assertTrue(target["passed"])
        self.assertTrue(target["matched"])
        proof = target["output_comparison"]
        self.assertEqual(proof["rules"], outcomes.OUTPUT_RULES)
        self.assertEqual(proof["different"], [])
        self.assertEqual(sorted(proof["source_folder"]), sorted(TEST_NAMES))
        self.assertEqual(proof["folders"], [LINUX, WINDOWS], "the two folders the stand-in machines really used")
        self.assertNotIn("acceptable_difference", value, "nothing is left for a person to accept")
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        outcome = value["recorded_outcome"]
        self.assertTrue(outcome["matched"])
        self.assertEqual(outcome["heading"], "All %d checks matched on Windows x64" % len(TEST_NAMES))
        said_so = (
            "%s and %d more printed the name of the folder the build ran in, which is a different folder on each "
            "machine. That name was not compared." % (proof["source_folder"][0], len(TEST_NAMES) - 1)
        )
        self.assertIn(said_so, outcome["detail"])
        self.assertEqual(outcome["output_comparison"], proof, "read again from its records, it says what it said")
        self.assertEqual(
            journey_report.outcome(value),
            "Recorded baseline and target checks matched · the name of the build folder was not compared in %d checks"
            % len(TEST_NAMES),
        )

    def test_a_wrong_answer_beside_the_folder_still_stops_the_check(self):
        value = self.start("windows-x64", a_wrong_answer_too)
        target = self.target(value)["document"]
        self.assertFalse(target["passed"])
        proof = target["output_comparison"]
        self.assertEqual(sorted(proof["different"]), sorted(TEST_NAMES))
        self.assertEqual(proof["numbers_only"][proof["different"][0]], [["sum 19", "sum 20"]])
        self.assertEqual(value["state"]["stage"], "attention")

    def test_the_same_check_under_the_rules_before_stopped_on_the_folder(self):
        """So the first self-test here can fail: this is what the real cJSON run did."""
        with patch.object(outcomes, "OUTPUT_RULES", V6):
            value = self.start("windows-x64", names_its_source)
        target = self.target(value)["document"]
        self.assertFalse(target["passed"])
        self.assertEqual(target["output_comparison"]["rules"], V6)
        self.assertEqual(sorted(target["output_comparison"]["different"]), sorted(TEST_NAMES))
        self.assertNotIn("folders", target["output_comparison"])
        # Read again now, it says what it said: the rules it was made under are saved with it.
        again = self.target(self.status())["document"]["output_comparison"]
        self.assertEqual(again, target["output_comparison"])
        self.assertNotIn("acceptable_difference", self.status())

    def test_what_cjson_met_after_that_is_one_thing_a_person_may_accept(self):
        """The folder is read past. What is left is the .exe on the test programs, which a person may accept."""
        value = self.start("windows-x64", with_exe_on_its_test_programs)
        target = self.target(value)
        self.assertFalse(target["document"]["passed"], "the list of tests differs, and that is still the verdict")
        self.assertEqual(target["document"]["output_comparison"]["different"], [])
        self.assertEqual(sorted(target["document"]["output_comparison"]["source_folder"]), sorted(TEST_NAMES))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertIn("differs only in the .exe that Windows adds", value["state"]["message"])
        offered = value["acceptable_difference"]
        self.assertEqual((offered["kind"], offered["record"]), ("program_suffix", target["id"]))
        value = self.take(value)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        outcome = value["recorded_outcome"]
        self.assertFalse(outcome["matched"], "an accepted run is never said to have matched")
        self.assertEqual(outcome["heading"], "Only the .exe on test programs differs on Windows x64 · accepted")
        self.assertIn("printed the name of the folder the build ran in", outcome["detail"])
        self.assertIn(journey.ACCEPTABLE["program_suffix"], outcome["detail"])

    def test_under_the_rules_before_nothing_could_be_accepted_there(self):
        """Two kinds of difference at once: what the real cJSON run stopped on."""
        with patch.object(outcomes, "OUTPUT_RULES", V6):
            value = self.start("windows-x64", with_exe_on_its_test_programs)
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("acceptable_difference", value)
        self.assertTrue(value["state"]["message"].startswith("The target failed."))


CHECKS_VIEW = Path(outcomes.__file__).parents[1] / "frontend" / "workbench" / "check-tracks.js"
ROWS = r"""
import {readFileSync} from 'node:fs';
// The page reads a run's test results with the browser's own XML reader. Node has none, so a small one
// stands in for it here: it reads the test cases of one results file, and nothing else.
const plain = text => text.replace(/&(lt|gt|quot|apos|amp|#x?[0-9a-fA-F]+);/g, (_, name) => name[0] === '#'
  ? String.fromCodePoint(name[1] === 'x' ? parseInt(name.slice(2), 16) : Number(name.slice(1)))
  : {lt: '<', gt: '>', quot: '"', apos: "'", amp: '&'}[name]);
class Case {
  constructor(attributes, body) { this.attributes = attributes; this.body = body; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  querySelector(names) {
    for (const name of names.split(',')) {
      const found = new RegExp('<' + name + '(?:\\s[^>]*)?(?:/>|>([\\s\\S]*?)</' + name + '>)').exec(this.body);
      if (found) return {textContent: plain(found[1] || '')};
    }
    return null;
  }
}
globalThis.DOMParser = class {
  parseFromString(text) {
    const cases = [];
    for (const found of text.matchAll(/<testcase\b([^>]*?)(?:\/>|>([\s\S]*?)<\/testcase>)/g)) {
      const attributes = {};
      for (const one of found[1].matchAll(/([\w:-]+)="([^"]*)"/g)) attributes[one[1]] = plain(one[2]);
      cases.push(new Case(attributes, found[2] || ''));
    }
    return {querySelectorAll: () => cases};
  }
};
const page = await import(process.argv[1]);
const rows = page.checkPairs(JSON.parse(readFileSync(0, 'utf8')));
console.log(JSON.stringify(rows.map(row => ({
  name: row.name, status: row.status, words: page.comparisonWords(row),
  folder: row.sourceFolder ? page.sourceFolderNote(row) : null, suffix: Boolean(row.programSuffix),
  original: row.original, target: row.target,
}))));
"""


def rows(value):
    """What the Checks view makes of a check: each row's state, the words beside its name, and its notes.

    The page's own code is run by node on what the page is sent. Nothing is drawn."""
    sent = json.dumps(external(value))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", ROWS, CHECKS_VIEW.as_uri()],
        input=sent,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode:
        raise AssertionError("the page's code failed: " + done.stderr[-800:])
    return {row["name"]: row for row in json.loads(done.stdout)}


@unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class WhatThePageSays(unittest.TestCase):
    """The Checks view, for the same whole checks: each check says why it reads as it does."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    take = accept.AcceptingADifference.accept

    FOLDER = "This check printed the name of the folder the build ran in."

    def test_a_check_that_named_the_folder_and_matched_says_it_was_not_compared(self):
        value = self.start("windows-x64", names_its_source)
        shown = rows(value)
        self.assertEqual(sorted(shown), sorted(TEST_NAMES))
        for name, row in shown.items():
            with self.subTest(name):
                self.assertEqual((row["status"], row["words"]), ("matched", "Matched · folder name not compared"))
                self.assertTrue(row["folder"].startswith(self.FOLDER))
                self.assertTrue(
                    row["folder"].endswith("Everything else this check printed was compared, and is the same.")
                )
                self.assertFalse(row["suffix"])

    def test_a_wrong_answer_beside_the_folder_is_different_and_the_folder_is_not_why(self):
        shown = rows(self.start("windows-x64", a_wrong_answer_too))
        for name, row in shown.items():
            with self.subTest(name):
                self.assertEqual((row["status"], row["words"]), ("different", None), "the page says only Different")
                self.assertTrue(row["folder"].endswith("It is not why this check counts as different."))

    def test_what_cjson_met_says_the_exe_is_all_that_differs_before_and_after_it_is_accepted(self):
        value = self.start("windows-x64", with_exe_on_its_test_programs)
        for when in ("offered", "accepted"):
            shown = rows(value)
            for name, row in shown.items():
                with self.subTest(when + " " + name):
                    self.assertEqual((row["status"], row["words"]), ("different", "Only the .exe differs"))
                    self.assertTrue(row["suffix"])
                    self.assertTrue(row["folder"].endswith("It is not why this check counts as different."))
            if when == "offered":
                value = self.take(value)
                while value["state"]["stage"] not in ("complete", "attention"):
                    value = self.advance()
                self.assertEqual(value["state"]["stage"], "complete")

    def test_a_check_that_did_not_record_why_says_only_that_it_is_different(self):
        """Under the rules before, the run had two kinds of difference and recorded neither as the only one."""
        with patch.object(outcomes, "OUTPUT_RULES", V6):
            value = self.start("windows-x64", with_exe_on_its_test_programs)
        for name, row in rows(value).items():
            with self.subTest(name):
                self.assertEqual(
                    (row["status"], row["words"], row["folder"], row["suffix"]), ("different", None, None, False)
                )

    def test_a_check_with_nothing_to_say_is_matched_and_no_more(self):
        for name, row in rows(self.start("windows-x64", prints_the_same)).items():
            with self.subTest(name):
                self.assertEqual(
                    (row["status"], row["words"], row["folder"], row["suffix"]), ("matched", None, None, False)
                )

    def test_a_check_saved_before_the_exe_was_recorded_reads_as_it_did(self):
        """The run itself records that the .exe is all that differs. A check saved before runs did has no such
        record, and the page says of it what it always said."""
        value = self.start("windows-x64", with_exe(prints_the_same))
        self.assertIn("program_suffix", value)
        for name, row in rows(value).items():
            with self.subTest(name):
                self.assertEqual(
                    (row["status"], row["words"], row["folder"]), ("different", "Only the .exe differs", None)
                )
        older = {key: item for key, item in value.items() if key != "program_suffix"}
        for name, row in rows(older).items():
            with self.subTest("older " + name):
                self.assertEqual((row["status"], row["words"], row["suffix"]), ("different", None, False))
        another = dict(value, program_suffix={"another-run": ["existing_ctest_suite"]})
        for name, row in rows(another).items():
            with self.subTest("another run's record " + name):
                self.assertEqual((row["status"], row["words"], row["suffix"]), ("different", None, False))

    def test_a_check_whose_output_was_not_recorded_is_not_called_matched(self):
        """As it was: whether each test passed was compared, what it printed could not be."""
        for name, row in rows(self.start("windows-x64", PASSING)).items():
            with self.subTest(name):
                self.assertEqual((row["status"], row["words"], row["folder"]), ("open", None, None))
                self.assertEqual((row["original"], row["target"]), ("Passed", "Passed"))

    def test_google_tests_times_are_marked_as_they_were(self):
        for name, row in rows(self.start("linux-arm64", times.google_test)).items():
            with self.subTest(name):
                self.assertEqual(
                    (row["status"], row["words"], row["folder"]), ("matched", "Matched · times not compared", None)
                )


if __name__ == "__main__":
    unittest.main()
