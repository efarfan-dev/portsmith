"""A build that fails says its first error.

On 6 December 2026 we checked xml.c from Linux x64 to Windows x64. Its tests include <alloca.h>, which Windows
does not have, and the Windows build stopped there:

    C:\\mission-control-project\\source\\test\\test-xml-c.c(23,10): fatal error: 'alloca.h' file not found

That is exactly what a check is for. The check said only "The target failed", and the line was in a log.

These self-tests hold that the first error is quoted, as each compiler writes one, and try to get something
else quoted: a warning, a note, a line of the project's own that only has the word in it, an error from a
build that was stopped for time, and a run whose build passed.

The whole checks are played by the stand-in GitHub (standin_github.py); nothing is built and nobody is asked.
"""

import importlib.util
import shutil
import unittest
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_sanitizer_choice as original_run

from mission_control_next.workflow.guided import why_stopped

TEST_NAMES = original_run.TEST_NAMES
# What xml.c's Windows build printed on 6 December 2026, shortened.
XML_C = (
    "[3/10] C:\\PROGRA~1\\LLVM\\bin\\clang-cl.exe /nologo -c -- C:\\mission-control-project\\source\\test\\example.c\n"
    "C:\\mission-control-project\\source\\test\\example.c(30,14): warning: unused parameter 'argc' [-Wunused-parameter]\n"
    "   30 | int main(int argc, char** argv) {\n"
    "4 warnings generated.\n"
    "FAILED: [code=1] test/CMakeFiles/xml-test-c.dir/test-xml-c.c.obj \n"
    "clang-cl: warning: unknown argument ignored in clang-cl: '-std=c11' [-Wunknown-argument]\n"
    "C:\\mission-control-project\\source\\test\\test-xml-c.c(23,10): fatal error: 'alloca.h' file not found\n"
    "   23 | #include <alloca.h>\n"
    "      |          ^~~~~~~~~~\n"
    "1 error generated.\n"
    "ninja: build stopped: subcommand failed.\n"
)
ALLOCA = "C:\\mission-control-project\\source\\test\\test-xml-c.c(23,10): fatal error: 'alloca.h' file not found"


def run(*stages):
    return dict(passed=False, stages=list(stages))


def step(name="build", stdout="", stderr="", *, state="failed", phase="build", reason=None, code=1):
    return dict(name=name, phase=phase, state=state, exit_code=code, reason=reason, stdout=stdout, stderr=stderr)


class TheFirstError(unittest.TestCase):
    def said(self, *stages, where="on the target"):
        return why_stopped.build_that_failed(run(*stages), where)

    def test_xml_c_on_windows(self):
        self.assertEqual(
            self.said(step("configure", state="passed", code=0), step(stdout=XML_C)),
            "The project did not build on the target. The first error: “" + ALLOCA + "”.",
        )

    def test_an_error_as_each_tool_writes_one(self):
        for label, line in {
            "Clang or GCC": "src/a.c:3:5: error: unknown type name 'foo'",
            "Clang, fatal": "src/a.c:1:10: fatal error: 'missing.h' file not found",
            "clang-cl": "C:\\p\\a.c(3,5): error: use of undeclared identifier 'x'",
            "a warning made an error": "a.c:3:5: error: unused variable 'x' [-Werror,-Wunused-variable]",
            "Microsoft's compiler": "C:\\p\\a.c(3): error C2065: 'x': undeclared identifier",
            "Microsoft's compiler, fatal": "C:\\p\\a.c(1): fatal error C1083: Cannot open include file: 'alloca.h'",
            "Microsoft's linker": "a.obj : error LNK2019: unresolved external symbol foo referenced in function main",
            "Microsoft's linker, fatal": "LINK : fatal error LNK1104: cannot open file 'x.lib'",
            "LLVM's linker": "ld.lld: error: undefined symbol: foo",
            "the compiler driver": "clang: error: linker command failed with exit code 1 (use -v to see invocation)",
        }.items():
            with self.subTest(label):
                printed = "[1/2] building\nsomething before\n" + line + "\nsomething after: error: later\n"
                self.assertEqual(
                    self.said(step(stdout=printed)),
                    "The project did not build on the target. The first error: “" + line + "”.",
                )
                self.assertEqual(
                    self.said(step(stderr=printed), where="on the original"),
                    "The project did not build on the original. The first error: “" + line + "”.",
                )

    def test_a_line_that_only_has_the_word_in_it_is_not_one(self):
        for label, line in {
            "a warning": "a.c:3:5: warning: unused variable 'error'",
            "a warning about an error": "a.c:3:5: warning: this is not an error: it is advice",
            "a note": "a.c:3:5: note: in expansion of macro 'error: fatal'",
            "a note that speaks of an error": "a.c:3:5: note: this candidate gave error: no match",
            "the count of errors": "1 error generated.",
            "a file called error": "[2/9] Building C object CMakeFiles/x.dir/error.c.o",
            "a word in what the project prints": "checking for error codes... yes",
            "errors, plural": "0 errors: all good",
            "no space after": "error:",
            "ninja's own line": "ninja: build stopped: subcommand failed.",
        }.items():
            with self.subTest(label):
                self.assertIsNone(self.said(step(stdout="building\n" + line + "\n")))

    def test_only_a_build_step_that_failed_by_itself(self):
        error = "a.c:3:5: error: unknown type name 'foo'\n"
        for label, stages in {
            "the build passed": [step(stdout=error, state="passed", code=0)],
            "the build was stopped for time": [step(stdout=error, reason="TIMEOUT")],
            "the build printed more than a log holds": [step(stdout=error, reason="CLI_OUTPUT_LIMIT")],
            "a check failed, not the build": [step("existing_ctest_suite", stdout=error, phase="check")],
            "a step of ours after the build": [step("llvm-evidence", stdout=error, phase="analysis")],
            "fetching libraries failed": [step("dependencies", stdout=error, phase="dependency")],
            "no step at all": [],
        }.items():
            with self.subTest(label):
                self.assertIsNone(self.said(*stages))
        self.assertIsNone(why_stopped.build_that_failed(None, "on the target"))
        self.assertIsNone(why_stopped.build_that_failed({}, "on the target"))

    def test_the_first_build_step_that_failed_is_the_one(self):
        first = step(stdout="a.c:1:1: error: first\n")
        later = step("harness-build", stdout="b.c:1:1: error: later\n")
        self.assertIn("a.c:1:1: error: first", self.said(first, later))
        stopped = step(stdout="a.c:1:1: error: first\n", reason="TIMEOUT")
        self.assertIsNone(self.said(stopped, later), "a build stopped for time is not explained by a later step")

    def test_cmake_that_could_not_set_the_project_up(self):
        printed = (
            "-- The C compiler identification is Clang 18.1.3\n"
            "CMake Error at CMakeLists.txt:12 (find_package):\n"
            '  Could not find a package configuration file provided by "Foo" with any\n'
            "  of the following names:\n"
            "\n"
            "    FooConfig.cmake\n"
            "-- Configuring incomplete, errors occurred!\n"
        )
        self.assertEqual(
            self.said(step("configure", stderr=printed)),
            "CMake could not set the project up on the target. Its first error: “CMake Error at CMakeLists.txt:12 "
            '(find_package): Could not find a package configuration file provided by "Foo" with any of the '
            "following names:”.",
        )
        self.assertIsNone(self.said(step("configure", stderr="-- Configuring incomplete, errors occurred!\n")))
        self.assertIsNone(self.said(step("configure", stderr="a.c:1:1: error: not CMake's\n")))
        self.assertIsNone(self.said(step("configure", stderr=printed, reason="TIMEOUT")))

    def test_a_long_line_is_cut_and_nothing_unprintable_is_kept(self):
        long = "a.c:1:1: error: " + "x" * 600
        said = self.said(step(stdout=long + "\n"))
        quoted = said[said.index("“") + 1 : said.index("”")]
        self.assertEqual(len(quoted), why_stopped.MOST_ERROR)
        self.assertTrue(quoted.endswith("…"))
        odd = self.said(step(stdout="a.c:1:1:\terror: two\x1b[0m   spaces\x00 here\n"))
        self.assertIn("“a.c:1:1: error: two [0m spaces here”", odd)

    def test_it_comes_before_every_other_reason(self):
        failed = run(step(stdout="a.c:1:1: error: first\n"))
        self.assertTrue(why_stopped.of_the_target(failed, []).startswith("The project did not build on the target."))
        self.assertTrue(
            why_stopped.of_the_original(failed, []).startswith("The project did not build on the original.")
        )


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class InAWholeCheck(unittest.TestCase):
    """From Linux x64 to Windows x64 with the stand-in machines, to the message a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def fails_on_windows(self, printed=None):
        printed = XML_C.encode() if printed is None else printed
        passing = github.tests(TEST_NAMES)

        def script(argv, step, plan):
            if plan["platform"]["os"] == "windows" and step["phase"] == "build" and step["name"].endswith("build"):
                return github.Outcome(exit_code=1, stdout=printed)
            return passing(argv, step, plan)

        return script

    def test_the_target_that_does_not_build_says_its_first_error(self):
        value = self.start("windows-x64", self.fails_on_windows())
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual(
            value["state"]["message"],
            "The project did not build on the target. The first error: “" + ALLOCA + "”." + accept.CONNECT_OR_KEEP,
        )
        self.assertIs(self.target(value)["document"]["passed"], False)
        self.assertNotIn("acceptable_difference", value)
        self.assertNotIn("tests_not_there", value)

    def test_a_build_that_prints_no_error_we_know_is_worded_as_it_was(self):
        value = self.start("windows-x64", self.fails_on_windows(b"ninja: build stopped: subcommand failed.\n"))
        self.assertEqual(value["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        with patch.object(why_stopped, "build_that_failed", return_value=None):
            before = self.start("windows-x64", self.fails_on_windows())
        self.assertEqual(before["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)
        self.assertEqual(self.status()["state"]["message"], "The target failed." + accept.CONNECT_OR_KEEP)

    def test_the_words_are_only_words(self):
        value = self.start("windows-x64", self.fails_on_windows())
        with patch.object(why_stopped, "build_that_failed", return_value=None):
            self.setUp()
            plain = self.start("windows-x64", self.fails_on_windows())
        for key in ("stage", "resume_stage", "verified"):
            self.assertEqual(value["state"].get(key), plain["state"].get(key))
        self.assertEqual(self.target(plain)["document"]["passed"], False)


if __name__ == "__main__":
    unittest.main()
