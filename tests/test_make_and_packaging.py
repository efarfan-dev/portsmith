"""A Makefile's own rules, read for the program and the files it needs; and tests that build another project.

picohttpparser's Makefile builds its test program with `$(CC) -o $@ ...`, which names no program in the
text, and needs picotest/picotest.c from a git submodule that GitHub's Download ZIP leaves out. fmt has
five tests that each configure and build a separate CMake project (ctest --build-and-test); on
2 December four of them failed on GitHub before anything was compared. Everything here is read as text:
no Makefile or build is run.
"""

import tempfile
import unittest
from pathlib import Path

from test_switches_and_packages import packed

from mission_control_next import application as app
from mission_control_next.baseline_creation import planner, real_projects

MAKEFILE = """CC?=gcc
PROVE?=prove
CFLAGS=-Wall
X := not a rule
all:

test: test-bin
\tenv $(PROVE) -v ./test-bin

test-bin: parser.c vendor/check.c test.c
\t$(CC) $(CFLAGS) -o $@ $^

%.o: %.c
\t$(CC) -c -o $@ $<

clean:
\trm -f test-bin

.PHONY: test
"""
SOURCES = {
    "parser.c": b"int parse(const char *s) { return s[0]; }\n",
    "test.c": b"int parse(const char *);\nint main(void) { return parse(\"a\") == 'a' ? 0 : 1; }\n",
    "vendor/check.c": b"int check(void) { return 0; }\n",
}


def plan(files, **more):
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        view = app.import_submission("kit.zip", packed(files), workspace=workspace)
        return planner.proposal(workspace, view["project"]["id"], platform="linux-x64", target="linux-arm64", **more)


def said(proposal):
    """The sentences a plan's notes show its reviewer (a plan with none has no notes at all)."""
    return proposal.get("notes", [])


class TheRulesOfAMakefile(unittest.TestCase):
    def test_rules_their_prerequisites_and_recipes(self):
        rules = planner.make_rules(MAKEFILE)
        self.assertEqual(set(rules), {"all", "test", "test-bin", "clean", ".PHONY"})
        self.assertEqual(rules["test-bin"]["needs"], ["parser.c", "vendor/check.c", "test.c"])
        self.assertEqual(rules["test-bin"]["recipe"], ["$(CC) $(CFLAGS) -o $@ $^"])
        self.assertEqual(rules["all"], {"needs": [], "recipe": []})

    def test_assignments_and_patterns_are_not_rules(self):
        rules = planner.make_rules("A ::= b\nB := c\nC ?= d\nD = e:f\n%.o: %.c\n\tcc -o $@ $<\nE: x ; echo\n")
        self.assertEqual(rules, {})

    def test_the_program_is_followed_from_the_test_target(self):
        rules = planner.make_rules(MAKEFILE)
        self.assertEqual(planner._make_program(rules, ["test", "all"]), "test-bin")

    def test_two_programs_or_none_is_not_one(self):
        two = MAKEFILE + "\nbench: bench-bin\nbench-bin: parser.c\n\t$(CC) -o $@ parser.c\n"
        rules = planner.make_rules(two.replace("test: test-bin", "test: test-bin bench-bin"))
        self.assertEqual(planner._make_program(rules, ["test"]), "")
        self.assertEqual(planner._make_program(planner.make_rules("test:\n\t./run\n"), ["test"]), "")

    def test_a_file_the_program_needs_that_was_not_uploaded_is_named(self):
        rules = planner.make_rules(MAKEFILE)
        self.assertEqual(planner.make_files_missing(SOURCES, rules, "test-bin"), [])
        without = {name: raw for name, raw in SOURCES.items() if name != "vendor/check.c"}
        self.assertEqual(planner.make_files_missing(without, rules, "test-bin"), ["vendor/check.c"])
        # A target that is another rule, or a name made of a variable, is not a file to upload.
        self.assertEqual(planner.make_files_missing({}, planner.make_rules("p: lib $(OBJ)\nlib:\n"), "p"), [])
        # A file another rule makes, such as a generated header, is not one to upload either.
        made = planner.make_rules("p: gen.h main.c\ngen.h:\n\tpython3 gen.py > gen.h\n")
        self.assertEqual(planner.make_files_missing({"main.c": b""}, made, "p"), [])


class AMakeProject(unittest.TestCase):
    def test_a_program_built_with_dollar_at_is_planned_through_the_bridge(self):
        proposal, _ = plan({"Makefile": MAKEFILE.encode(), **SOURCES})
        self.assertEqual(proposal["missing_configuration"], [])
        self.assertIn("make-source/test-bin", proposal["generated_files"]["CMakeLists.txt"])

    def test_a_missing_submodule_file_is_said_plainly(self):
        files = {"Makefile": MAKEFILE.encode(), **{n: r for n, r in SOURCES.items() if n != "vendor/check.c"}}
        proposal, _ = plan(files)
        said = [reason for reason in proposal["missing_configuration"] if "vendor/check.c" in reason]
        self.assertEqual(len(said), 1)
        self.assertIn("git submodule", said[0])

    def test_a_program_chosen_by_a_person_is_kept(self):
        proposal, _ = plan({"Makefile": MAKEFILE.encode(), **SOURCES}, options={"make": {"executable": "test-bin"}})
        self.assertEqual(proposal["missing_configuration"], [])


BUILD = """cmake_minimum_required(VERSION 3.20)
project(kit C)
add_library(kit kit.c)
enable_testing()
add_executable(kit-test test.c)
target_link_libraries(kit-test kit)
add_test(NAME basics COMMAND kit-test)
add_test(NAME find-package-test COMMAND ${CMAKE_CTEST_COMMAND}
  --build-and-test "${CMAKE_CURRENT_SOURCE_DIR}/find" "${CMAKE_CURRENT_BINARY_DIR}/find"
  --build-generator ${CMAKE_GENERATOR})
"""
KIT = {"kit.c": b"int kit(int n) { return n + 1; }\n", "test.c": b"int kit(int);\nint main(void) { return 0; }\n"}


class TestsThatBuildAnotherProject(unittest.TestCase):
    def test_they_are_not_checks_and_the_plan_says_why(self):
        proposal, _ = plan({"CMakeLists.txt": BUILD.encode(), "find/CMakeLists.txt": b"project(find C)\n", **KIT})
        self.assertIn("find-package-test", proposal["tests_elsewhere"])
        self.assertNotIn("basics", proposal["tests_elsewhere"])
        notes = [note for note in said(proposal) if "separate CMake project" in note]
        self.assertEqual(len(notes), 1)
        self.assertIn("find-package-test", notes[0])

    def test_a_test_only_named_like_it_stays(self):
        build = BUILD.replace(
            'COMMAND ${CMAKE_CTEST_COMMAND}\n  --build-and-test "${CMAKE_CURRENT_SOURCE_DIR}/find" '
            '"${CMAKE_CURRENT_BINARY_DIR}/find"\n  --build-generator ${CMAKE_GENERATOR})',
            "COMMAND kit-test --build-and-test-name)",
        )
        self.assertNotEqual(build, BUILD)
        proposal, _ = plan({"CMakeLists.txt": build.encode(), **KIT})
        self.assertFalse([note for note in said(proposal) if "separate CMake project" in note])
        self.assertNotIn("find-package-test", proposal.get("tests_elsewhere", []))


FUZZ = """cmake_minimum_required(VERSION 3.20)
project(kit C)
add_library(kit kit.c)
enable_testing()
add_executable(kit-test test.c)
target_link_libraries(kit-test kit)
add_test(NAME basics COMMAND kit-test)
add_executable(fuzzer fuzz.c)
target_link_libraries(fuzzer kit)
add_test(test_fuzzer ${CMAKE_CURRENT_BINARY_DIR}/fuzzer -dict=fuzzer.dict -max_total_time=300 corpus)
"""


class TestsThatFuzz(unittest.TestCase):
    """yyjson's test_fuzzer, on 3 December the one test its plan could name: libFuzzer made up inputs for
    up to 300 seconds and the check ran out of time. Such a test is never the same twice."""

    def plan(self, build):
        files = {"CMakeLists.txt": build.encode(), "fuzz.c": b"int LLVMFuzzerTestOneInput(void) { return 0; }\n", **KIT}
        return plan(files)[0]

    def test_a_fuzzer_told_to_make_up_inputs_is_not_a_check(self):
        proposal = self.plan(FUZZ)
        self.assertIn("test_fuzzer", proposal["tests_elsewhere"])
        self.assertNotIn("basics", proposal["tests_elsewhere"])
        notes = [note for note in said(proposal) if "fuzzer" in note]
        self.assertEqual(len(notes), 1)
        self.assertIn("(test_fuzzer)", notes[0])

    def test_each_libfuzzer_option_counts_and_nothing_else_does(self):
        for argument in ("-runs=100000", "-dict=x.dict", "-max_total_time=10", "-fork=2", "-jobs=4", "-workers=2"):
            with self.subTest(argument=argument):
                self.assertTrue(real_projects.fuzzes(["fuzzer", argument]))
        for arguments in (
            ["fuzzer", "corpus/crash-1"],
            ["kit-test", "--runs", "3"],
            ["kit-test", "-max_total_time"],
            [],
        ):
            with self.subTest(arguments=arguments):
                self.assertFalse(real_projects.fuzzes(arguments))

    def test_a_fuzzer_run_on_fixed_inputs_stays_a_check(self):
        proposal = self.plan(FUZZ.replace("-dict=fuzzer.dict -max_total_time=300 corpus", "corpus/crash-1"))
        self.assertNotIn("test_fuzzer", proposal.get("tests_elsewhere", []))
        self.assertFalse([note for note in said(proposal) if "makes up its own inputs" in note])


if __name__ == "__main__":
    unittest.main()
