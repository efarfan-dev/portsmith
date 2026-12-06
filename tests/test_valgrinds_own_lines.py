"""Comparison rules v9: valgrind's own lines are not compared, but for its count of errors.

On 6 December 2026 build helper v30 installed valgrind on both machines of a real check for the first time:
xml.c, from Linux x64 to Linux ARM64. All six tests ran and passed on both, two of them under valgrind. The
check stopped all the same. A test run under valgrind prints valgrind's own report beside what the program
prints, and that report names the machine: the process, the kernel, the processor, the folders its libraries
are in. The two machines printed 121 and 74 such lines, and one line of the program's own, which was the same.

Under v9, for a test that CTest ran, valgrind's own lines are set aside. One of them is still compared: its
count of errors, which must be the same on both machines. What the program itself prints is compared as it
always was.

These self-tests hold v9 to that and try to get more past it: a program's own line that differs, counts that
differ, a report with no count, a report on one machine only, a line that only looks like valgrind's, a test
CTest did not run, and a result made under the rules before.
"""

import importlib.util
import json
import shutil
import subprocess
import unittest
from xml.sax.saxutils import escape

import test_accept_difference as accept
import test_build_folder as folder
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.reports import outcomes
from mission_control_next.web_api.public_data import external

V9, V8 = "valgrinds-own-lines-are-not-compared-v9", "a-kept-byte-is-not-a-number-v8"
ERRORS = "ERROR SUMMARY: 0 errors from 0 contexts (suppressed: 0 from 0)"


def on_x64(program="parsed 3 documents\n", errors=ERRORS, pid=2737):
    """What a test under valgrind printed on Linux x64, as xml.c's did (shortened)."""
    return (
        "=={p}== Memcheck, a memory error detector\n"
        "=={p}== Using Valgrind-3.22.0-bd4db67b1d-20231031 and LibVEX; rerun with -h for copyright info\n"
        "=={p}== Command: /tmp/mission-control-project/build/test/xml-test-c\n"
        "=={p}== \n"
        "--{p}-- Contents of /proc/version:\n"
        "--{p}--   Linux version 7.0.0-1020-azure (buildd@lcy02-amd64-058) (x86_64-linux-gnu-gcc-13)\n"
        "--{p}-- Arch and hwcaps: AMD64, LittleEndian, amd64-cx16-lzcnt-rdtscp-sse3-ssse3-avx-avx2\n"
        "--{p}-- Page sizes: currently 4096, max supported 4096\n"
        "--{p}-- Reading syms from /usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2\n"
        "--{p}-- Reading syms from /usr/libexec/valgrind/memcheck-amd64-linux\n"
        "--{p}-- REDIR: 0x4028b00 (ld-linux-x86-64.so.2:strlen) redirected to 0x580bb0e2\n"
        "{program}"
        "=={p}== \n"
        "=={p}== HEAP SUMMARY:\n"
        "=={p}==     in use at exit: 0 bytes in 0 blocks\n"
        "=={p}==   total heap usage: 41 allocs, 41 frees, 9,312 bytes allocated\n"
        "=={p}== \n"
        "=={p}== All heap blocks were freed -- no leaks are possible\n"
        "=={p}== \n"
        "=={p}== {errors}\n"
    ).format(p=pid, program=program, errors=errors)


def on_arm(program="parsed 3 documents\n", errors=ERRORS, pid=2858):
    """The same test on Linux ARM64: fewer lines, another process, kernel, processor and folders."""
    return (
        "=={p}== Memcheck, a memory error detector\n"
        "=={p}== Using Valgrind-3.22.0-bd4db67b1d-20231031 and LibVEX; rerun with -h for copyright info\n"
        "=={p}== Command: /tmp/mission-control-project/build/test/xml-test-c\n"
        "=={p}== \n"
        "--{p}-- Contents of /proc/version:\n"
        "--{p}--   Linux version 7.0.0-1020-azure (buildd@bos03-arm64-004) (aarch64-linux-gnu-gcc-13)\n"
        "--{p}-- Arch and hwcaps: ARM64, LittleEndian, v8-fhm-dpbcvadp-sm3-sm4-sha3-rdm-i8mm-atomics\n"
        "--{p}-- Page sizes: currently 4096, max supported 65536\n"
        "--{p}-- Reading syms from /usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1\n"
        "{program}"
        "=={p}== \n"
        "=={p}== HEAP SUMMARY:\n"
        "=={p}==     in use at exit: 0 bytes in 0 blocks\n"
        "=={p}==   total heap usage: 41 allocs, 41 frees, 9,480 bytes allocated\n"
        "=={p}== \n"
        "=={p}== {errors}\n"
    ).format(p=pid, program=program, errors=errors)


def compared(pairs, rules=V9, by_ctest=None, **more):
    """`pairs` is {name: (what the original printed, what the target printed)}."""
    left = {name: (a, "", 0) for name, (a, b) in pairs.items()}
    right = {name: (b, "", 0) for name, (a, b) in pairs.items()}
    by_ctest = set(pairs) if by_ctest is None else by_ctest
    return outcomes.compare_outputs(left, right, sorted(pairs), rules=rules, by_ctest=by_ctest, **more)


class TheRules(unittest.TestCase):
    def test_new_results_are_made_under_v9(self):
        self.assertEqual(outcomes.OUTPUT_RULES, V9)

    def test_as_xml_c_the_two_machines_match_and_the_result_says_what_was_set_aside(self):
        proof = compared({"memcheck": (on_x64(), on_arm())})
        self.assertEqual(proof, dict(complete=True, different=[], missing=[], valgrind_lines=["memcheck"], rules=V9))

    def test_under_the_rules_before_it_was_a_difference(self):
        proof = compared({"memcheck": (on_x64(), on_arm())}, rules=V8)
        self.assertEqual(proof["different"], ["memcheck"])
        self.assertNotIn("valgrind_lines", proof)

    def test_only_for_a_test_ctest_ran(self):
        proof = compared({"memcheck": (on_x64(), on_arm())}, by_ctest=set())
        self.assertEqual(proof["different"], ["memcheck"])
        self.assertNotIn("valgrind_lines", proof)

    def test_a_test_that_prints_the_same_is_not_listed(self):
        proof = compared({"memcheck": (on_x64(), on_x64()), "plain": ("ok\n", "ok\n")})
        self.assertEqual(proof, dict(complete=True, different=[], missing=[], rules=V9))

    def test_what_the_program_itself_prints_is_still_compared(self):
        proof = compared({"memcheck": (on_x64("parsed 3 documents\n"), on_arm("parsed 2 documents\n"))})
        self.assertEqual(proof["different"], ["memcheck"])
        # And the line that is shown is the program's, not valgrind's first line with another process in it.
        self.assertEqual(proof["numbers_only"], {"memcheck": [["parsed 3 documents", "parsed 2 documents"]]})
        self.assertEqual(proof["valgrind_lines"], ["memcheck"], "valgrind's lines were set aside to find it")
        before = compared({"memcheck": (on_x64("parsed 3 documents\n"), on_arm("parsed 2 documents\n"))}, rules=V8)
        self.assertNotIn("numbers_only", before, "under v8 every line differed, by its process number first")

    def test_another_count_of_errors_is_a_difference(self):
        found = "ERROR SUMMARY: 2 errors from 1 contexts (suppressed: 0 from 0)"
        for a, b in ((on_x64(), on_arm(errors=found)), (on_x64(errors=found), on_arm())):
            proof = compared({"memcheck": (a, b)})
            self.assertEqual(proof["different"], ["memcheck"])
            self.assertNotIn("valgrind_lines", proof)
        both = compared({"memcheck": (on_x64(errors=found), on_arm(errors=found))})
        self.assertEqual((both["different"], both["valgrind_lines"]), ([], ["memcheck"]), "the same count on both")

    def test_a_report_that_does_not_say_its_count_is_not_set_aside(self):
        def cut(text):
            return "".join(line for line in text.splitlines(keepends=True) if "ERROR SUMMARY" not in line)

        for a, b in ((cut(on_x64()), cut(on_arm())), (on_x64(), cut(on_arm())), (cut(on_x64()), on_arm())):
            proof = compared({"memcheck": (a, b)})
            self.assertEqual(proof["different"], ["memcheck"])
            self.assertNotIn("valgrind_lines", proof)

    def test_a_report_on_one_machine_only_is_a_difference(self):
        for a, b in ((on_x64(), "parsed 3 documents\n"), ("parsed 3 documents\n", on_arm())):
            proof = compared({"memcheck": (a, b)})
            self.assertEqual(proof["different"], ["memcheck"])
            self.assertNotIn("valgrind_lines", proof)

    def test_another_number_of_the_programs_own_lines_is_a_difference(self):
        proof = compared({"memcheck": (on_x64("one\n"), on_arm("one\ntwo\n"))})
        self.assertEqual(proof["different"], ["memcheck"])
        self.assertNotIn("valgrind_lines", proof)

    def test_a_line_that_only_looks_like_valgrinds_is_the_programs_own(self):
        for mine in (
            "== 12 == done\n",
            "==twelve== done\n",
            " ==12== done\n",
            "==12==done\n",
            "--12- done\n",
            "=12= x\n",
        ):
            with self.subTest(mine):
                own, theirs, _ = outcomes._apart_from_valgrind(mine)
                self.assertEqual((own, theirs), ([mine], 0))
                other = mine.replace("12", "13").replace("twelve", "thirteen")
                proof = compared({"memcheck": (on_x64(mine), on_arm(other))})
                self.assertEqual(proof["different"], ["memcheck"], "the program printed something else")

    def test_which_lines_are_valgrinds(self):
        text = "==7== a\n--7-- b\n==7==\n--7--\nmine\n==7== ERROR SUMMARY: 1 errors from 1 contexts\r\n==8==  \n"
        own, theirs, errors = outcomes._apart_from_valgrind(text)
        self.assertEqual((own, theirs), (["mine\n"], 6))
        self.assertEqual(errors, ["ERROR SUMMARY: 1 errors from 1 contexts"])
        self.assertEqual(outcomes._apart_from_valgrind(""), ([], 0, []))

    def test_a_report_on_the_other_stream_is_set_aside_as_well(self):
        """CTest gives what a test printed as one text. A check that runs a program itself keeps the two
        streams apart, and valgrind writes to the second."""
        left = {"memcheck": ("parsed 3 documents\n", on_x64(""), 0)}
        right = {"memcheck": ("parsed 3 documents\n", on_arm(""), 0)}
        proof = outcomes.compare_outputs(left, right, ["memcheck"], rules=V9, by_ctest={"memcheck"})
        self.assertEqual((proof["different"], proof["valgrind_lines"]), ([], ["memcheck"]))
        other = {"memcheck": ("parsed 2 documents\n", on_arm(""), 0)}
        proof = outcomes.compare_outputs(left, other, ["memcheck"], rules=V9, by_ctest={"memcheck"})
        self.assertEqual(proof["different"], ["memcheck"], "the first stream is the program's, and differs")

    def test_two_counts_in_one_report_are_both_compared(self):
        """A test that runs two programs under valgrind prints two reports."""
        twice_a, twice_b = on_x64() + on_x64(pid=2740), on_arm() + on_arm(pid=2861)
        self.assertEqual(compared({"memcheck": (twice_a, twice_b)})["valgrind_lines"], ["memcheck"])
        found = "ERROR SUMMARY: 1 errors from 1 contexts (suppressed: 0 from 0)"
        second = compared({"memcheck": (twice_a, on_arm() + on_arm(errors=found, pid=2861))})
        self.assertEqual(second["different"], ["memcheck"], "the second program's count differs")
        once = compared({"memcheck": (twice_a, on_arm())})
        self.assertEqual(once["different"], ["memcheck"], "one report against two")

    def test_with_google_tests_times_and_the_build_folder_in_the_programs_own_lines(self):
        """The rules before are applied after it, to lines that are back in step."""
        a = on_x64("[       OK ] a.b (12 ms)\nread /tmp/mission-control-project/source/t.c\n")
        b = on_arm("[       OK ] a.b (31 ms)\nread /tmp/mission-control-project/source/t.c\n")
        proof = compared({"memcheck": (a, b)}, folders=["/tmp/mission-control-project"] * 2)
        self.assertEqual(proof["different"], [])
        self.assertEqual((proof["valgrind_lines"], proof["test_times"]), (["memcheck"], ["memcheck"]))

    def test_with_no_such_line_v9_is_v8_word_for_word(self):
        cases = (
            {"queue": ("5 ns/iter\n", "9 ns/iter\n")},
            {"a": ("x\n", "x\n"), "b": ("x\n", "y\n")},
            {"bytes": ("caf\\x81\n", "caf\\x82\n")},
            {"times": ("[       OK ] a.b (1 ms)\n", "[       OK ] a.b (9 ms)\n")},
            {"dashes": ("-- Configuring done (0.1s)\n", "-- Configuring done (0.4s)\n")},
        )
        for pairs in cases:
            with self.subTest(sorted(pairs)):
                self.assertEqual(compared(pairs), compared(pairs, rules=V8) | {"rules": V9})

    def test_the_result_says_so_in_words(self):
        said = outcomes._said_of_valgrind
        self.assertEqual(said({}), "")
        self.assertEqual(said(dict(valgrind_lines=[])), "")
        one = said(dict(valgrind_lines=["xml-test-c-valgrind"]))
        self.assertEqual(
            one,
            "xml-test-c-valgrind ran under valgrind, whose own report names the machine it ran on. That report was "
            "not compared, but for its count of errors, which is the same on both. ",
        )
        self.assertTrue(said(dict(valgrind_lines=["a", "b", "c"])).startswith("a and 2 more ran under valgrind, "))


# The page's own code for the rows of the Checks view, run by node as test_build_folder runs it, with the
# note about valgrind's report beside each row that has one.
ROWS = folder.ROWS.replace(
    "suffix: Boolean(row.programSuffix),",
    "suffix: Boolean(row.programSuffix), valgrind: row.valgrindLines ? page.valgrindLinesNote(row) : null,",
)


def rows(value):
    done = subprocess.run(
        ["node", "--input-type=module", "-e", ROWS, folder.CHECKS_VIEW.as_uri()],
        input=json.dumps(external(value)),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode:
        raise AssertionError("the page's code failed: " + done.stderr[-800:])
    return {row["name"]: row for row in json.loads(done.stdout)}


def under_valgrind(counts=None, program=None):
    """Every test passes on both machines and prints valgrind's report with it, as each machine writes it.
    `counts` and `program` give, by processor, another count of errors or another line of the program's own."""

    def played(argv, step, plan):
        outcome = folder.PASSING(argv, step, plan)
        if getattr(outcome, "junit", None):
            cpu = plan["platform"]["cpu"]
            given = {}
            if counts and cpu in counts:
                given["errors"] = counts[cpu]
            if program and cpu in program:
                given["program"] = program[cpu]
            text = (on_arm if cpu == "arm64" else on_x64)(**given)
            for name in TEST_NAMES:
                outcome.junit = outcome.junit.replace(
                    'name="%s" classname="%s" status="run">' % (name, name),
                    'name="%s" classname="%s" status="run"><system-out>%s</system-out>' % (name, name, escape(text)),
                )
        return outcome

    return played


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheckWithTestsUnderValgrind(unittest.TestCase):
    """From Linux x64 to Linux ARM64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def check(self, script):
        value = self.start("linux-arm64", script)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        return value

    def test_as_xml_c_the_check_finishes_and_says_what_was_not_compared(self):
        done = self.check(under_valgrind())
        self.assertEqual(done["state"]["stage"], "complete")
        target = self.target(done)["document"]
        self.assertTrue(target["passed"] and target["matched"])
        proof = target["output_comparison"]
        self.assertEqual((proof["rules"], proof["different"]), (V9, []))
        self.assertEqual(sorted(proof["valgrind_lines"]), sorted(TEST_NAMES))
        detail = done["recorded_outcome"]["detail"]
        self.assertIn("ran under valgrind, whose own report names the machine it ran on.", detail)
        self.assertIn("but for its count of errors, which is the same on both.", detail)

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_says_it_beside_each_such_check(self):
        self.assertIn("valgrind: row.valgrindLines", ROWS, "the row's note is asked of the page")
        shown = rows(self.check(under_valgrind()))
        self.assertEqual(sorted(shown), sorted(TEST_NAMES))
        for row in shown.values():
            self.assertEqual((row["status"], row["words"]), ("matched", "Matched · valgrind's report not compared"))
            self.assertIn("ran under valgrind", row["valgrind"])
            self.assertTrue(
                row["valgrind"].endswith("Everything the program itself printed was compared, and is the same.")
            )

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_the_page_does_not_call_a_differing_check_matched(self):
        shown = rows(self.check(under_valgrind(program={"arm64": "parsed 2 documents\n"})))
        for row in shown.values():
            self.assertEqual((row["status"], row["words"]), ("different", None))
            self.assertTrue(row["valgrind"].endswith("It is not why this check counts as different."))
        found = "ERROR SUMMARY: 3 errors from 2 contexts (suppressed: 0 from 0)"
        self.setUp()
        counted = rows(self.check(under_valgrind(counts={"arm64": found})))
        for row in counted.values():
            self.assertEqual((row["status"], row["words"], row["valgrind"]), ("different", None, None))

    def test_errors_valgrind_found_on_one_machine_only_stop_the_check(self):
        found = "ERROR SUMMARY: 3 errors from 2 contexts (suppressed: 0 from 0)"
        value = self.check(under_valgrind(counts={"arm64": found}))
        self.assertEqual(value["state"]["stage"], "attention")
        target = self.target(value)["document"]
        self.assertFalse(target["matched"])
        self.assertEqual(sorted(target["output_comparison"]["different"]), sorted(TEST_NAMES))
        self.assertNotIn("valgrind_lines", target["output_comparison"])

    def test_another_line_of_the_programs_own_stops_the_check(self):
        value = self.check(under_valgrind(program={"arm64": "parsed 2 documents\n"}))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertFalse(self.target(value)["document"]["matched"])

    def test_a_result_made_under_the_rules_before_reads_as_it_was_made(self):
        from unittest.mock import patch

        with patch.object(outcomes, "OUTPUT_RULES", V8):
            value = self.check(under_valgrind())
        self.assertEqual(value["state"]["stage"], "attention", "under v8 the check stopped, as the real one did")
        again = self.status()
        proof = self.target(again)["document"]["output_comparison"]
        self.assertEqual(proof["rules"], V8)
        self.assertEqual(sorted(proof["different"]), sorted(TEST_NAMES))
        self.assertNotIn("valgrind_lines", proof)
        self.assertEqual(again["state"]["stage"], "attention")
        self.assertNotIn("ran under valgrind", again["state"]["message"])


if __name__ == "__main__":
    unittest.main()
