"""A library from a real repository, planned and built like the examples.

Real repositories differ from the bundled examples in ways that used to stop Portsmith at the
first step. They carry hidden and settings files (`.github/`, `.gitignore`) and data that is
not text (a logo, a binary test input). A library
has no program of its own, only a test program. Its tests are declared through its own helper
functions and are built only when its own switch is on. And its build may write a generated
header into the source folder.

The project used here is written for these tests and follows that shape. Nothing is built on
this computer: plans are read, and the remote build is played by the stand-in for GitHub with the
real worker (see standin_github.py). Whether a real runner builds a real library is a separate
question that only a real remote run answers.
"""

import base64
import io
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Event
from unittest.mock import patch

import standin_github as github
from test_whole_check import PERSON, STAND_IN_ACCOUNT, StandInModel

from mission_control_next import application as app
from mission_control_next.baseline_creation import cmake_reading, planner, real_projects
from mission_control_next.github import wire
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.guided import journey, journey_execution
from mission_control_next.workflow.runs import execution

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"
TESTS = ["sum_small", "sum_empty", "sum_negative", "sum_wraps", "mean_small", "mean_empty"]
ROOT = """cmake_minimum_required(VERSION 3.16)
project(tally VERSION 1.0 LANGUAGES C)
list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(CTest)
include(TestList)
set(TEST_PROGRAM "tallytest")
set(TEST_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/test")
add_library(tally "include/tally.h" "src/tally.c")
target_include_directories(tally PUBLIC include)
if(ENABLE_TESTS)
  enable_testing()
  start_test_list(DEFAULT ${TEST_PROGRAM})
  declare_test(DEFAULT sum small)
  declare_test(DEFAULT sum empty)
  declare_test(DEFAULT sum negative)
  declare_test(DEFAULT sum wraps)
  declare_test(DEFAULT mean small)
  declare_test(DEFAULT mean empty)
  write_test_list(DEFAULT "${TEST_DIRECTORY}/tests.h")
  add_executable(${TEST_PROGRAM} "${TEST_DIRECTORY}/main.c" "${TEST_DIRECTORY}/sum_test.c")
  target_link_libraries(${TEST_PROGRAM} PRIVATE tally)
endif()
"""
HELPERS = """function(start_test_list list_name target)
  set("TEST_LIST_TARGET_${list_name}" ${target} PARENT_SCOPE)
endfunction()

function(write_test_list list_name file)
  file(WRITE ${file} "#define UNIT_TESTS(XX) \\\\\\n")
  file(APPEND ${file} ${TEST_LIST_CONTENT_${list_name}})
endfunction()

function(declare_test list_name unit_name test_name)
  set(TEST_LIST_CONTENT_${list_name} "${TEST_LIST_CONTENT_${list_name}}  XX(${unit_name},${test_name}) \\\\\\n" PARENT_SCOPE)
  add_test(NAME "${unit_name}_${test_name}" COMMAND ${TEST_LIST_TARGET_${list_name}} ${unit_name} ${test_name})
endfunction()
"""
LIBRARY = {
    "CMakeLists.txt": ROOT.encode(),
    "cmake/TestList.cmake": HELPERS.encode(),
    "include/tally.h": b"#pragma once\nint tally_sum(const signed char *values, int count);\n",
    "src/tally.c": b'#include "tally.h"\nint tally_sum(const signed char *v, int n) { int s = 0; while (n--) s += *v++; return s; }\n',
    "test/main.c": b'#include "tests.h"\n#include "tally.h"\nint main(int argc, char **argv) { (void)argc; (void)argv; return 0; }\n',
    "test/sum_test.c": b'#include "tally.h"\nint sum_small(void) { signed char v[2] = {1, 2}; return tally_sum(v, 2) == 3 ? 0 : 1; }\n',
    "README.md": b"# tally\nA small library that adds numbers.\n",
    ".gitignore": b"build/\n",
    ".github/workflows/build.yml": b"name: build\non: push\njobs: {}\n",
    ".clang-format": b"BasedOnStyle: LLVM\n",
    "logo.png": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00",
}


def archive(files, folder="tally-main"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as packed:
        for name, raw in files.items():
            packed.writestr(folder + "/" + name, raw)
    return buffer.getvalue()


def text_files(files):
    return {name: raw for name, raw in files.items() if not real_projects.stays_behind(name)}


class ReadingBuildFiles(unittest.TestCase):
    """The build files are read the way a person reads them. Nothing in them is run."""

    def test_tests_declared_through_helper_functions_are_found_by_name(self):
        reading = cmake_reading.read(text_files(LIBRARY))
        self.assertEqual([cmake_reading.test_name(t["arguments"]) for t in reading.tests], TESTS)
        first = reading.tests[0]
        # The place a person would open is the line that declares the test, not the helper.
        self.assertEqual((first["path"], first["line"]), ("CMakeLists.txt", 13))
        self.assertEqual(first["arguments"], ["NAME", "sum_small", "COMMAND", "tallytest", "sum", "small"])

    def test_the_test_program_and_the_switch_it_needs_are_found(self):
        reading = cmake_reading.read(text_files(LIBRARY))
        self.assertEqual({cmake_reading.test_program(t["arguments"]) for t in reading.tests}, {"tallytest"})
        self.assertEqual(reading.executables["tallytest"]["conditions"], ["ENABLE_TESTS"])
        self.assertEqual(cmake_reading.switches(reading, ["ENABLE_TESTS"]), (["ENABLE_TESTS=ON"], []))

    def test_a_switch_is_only_proposed_when_it_is_needed_and_can_work(self):
        def switches(build_file, conditions):
            return cmake_reading.switches(cmake_reading.read({"CMakeLists.txt": build_file.encode()}), conditions)

        self.assertEqual(switches("include(CTest)\n", ["BUILD_TESTING"]), ([], []), "CTest turns it on already")
        self.assertEqual(switches('option(WITH_TESTS "tests" ON)\n', ["WITH_TESTS"]), ([], []), "on by default")
        self.assertEqual(switches('option(WITH_TESTS "tests" OFF)\n', ["WITH_TESTS"]), (["WITH_TESTS=ON"], []))
        hard = "WITH_TESTS AND NOT WIN32"
        self.assertEqual(switches("project(x)\n", [hard, "CMAKE_CROSSCOMPILING"]), ([], [hard, "CMAKE_CROSSCOMPILING"]))

    def test_what_the_machine_is_or_what_a_probe_found_is_never_turned_on(self):
        """`if(WIN32)` is not a switch. Two real libraries had Portsmith tell a Linux build it was Windows."""
        reading = cmake_reading.read({"CMakeLists.txt": b"project(x)\n"})
        asked = ["WIN32", "MSVC", "APPLE", "UNIX", "HAVE_OFF64_T", "GCOV_EXECUTABLE", "ZLIB_FOUND", "ENABLE_TESTS"]
        self.assertEqual(cmake_reading.switches(reading, asked), (["ENABLE_TESTS=ON"], asked[:-1]))

    def test_loops_and_folders_are_followed(self):
        files = {
            "CMakeLists.txt": b"project(p C)\nenable_testing()\nadd_subdirectory(tests)\n",
            "tests/CMakeLists.txt": b"set(CASES alpha beta)\nadd_executable(unit unit.c)\n"
            b"foreach(case IN LISTS CASES)\n  add_test(NAME unit_${case} COMMAND unit ${case})\nendforeach()\n"
            b"foreach(n one two)\n  add_test(${n} unit ${n})\nendforeach()\n",
        }
        reading = cmake_reading.read(files)
        names = [cmake_reading.test_name(t["arguments"]) for t in reading.tests]
        self.assertEqual(names, ["unit_alpha", "unit_beta", "one", "two"])
        self.assertEqual(reading.executables["unit"]["folder"], "tests", "where its program will be in the build")

    def test_the_folder_a_build_file_sits_in_is_followed(self):
        """`add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/test")` is how xml.c reaches its tests. CMake fills
        that name with the folder of the file being read; so does the reader, for each file in turn."""
        files = {
            "CMakeLists.txt": b"project(kit C)\nenable_testing()\nadd_subdirectory(first)\n"
            b'add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/second")\ninclude("${CMAKE_CURRENT_LIST_DIR}/extra/more.cmake")\n',
            "first/CMakeLists.txt": b'add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/deep")\n',
            "first/deep/CMakeLists.txt": b'add_executable("${PROJECT_NAME}-deep" d.c)\nadd_test(NAME deep COMMAND "${PROJECT_NAME}-deep")\n',
            "second/CMakeLists.txt": b"add_executable(two t.c)\nadd_test(NAME two COMMAND two)\n",
            "extra/more.cmake": b"add_executable(three t.c)\nadd_test(NAME three COMMAND three)\n",
        }
        reading = cmake_reading.read(files)
        self.assertEqual([cmake_reading.test_name(t["arguments"]) for t in reading.tests], ["deep", "two", "three"])
        folders = {name: built["folder"] for name, built in reading.executables.items()}
        # "second" is found from the top folder, not from "first", which was read just before it.
        self.assertEqual(folders, {"kit-deep": "first/deep", "two": "second", "three": ""})

    def test_a_folder_above_the_project_is_never_followed(self):
        outside = {
            "CMakeLists.txt": b'add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/../elsewhere")\n'
            b'add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/sub/../../elsewhere")\n'
            b'include("${CMAKE_CURRENT_LIST_DIR}/../elsewhere/x.cmake")\n',
            "elsewhere/CMakeLists.txt": b"add_test(NAME stray COMMAND stray)\n",
            "elsewhere/x.cmake": b"add_test(NAME stray2 COMMAND stray)\n",
        }
        self.assertEqual(cmake_reading.read(outside).tests, [])
        self.assertIsNone(cmake_reading.from_the_top(cmake_reading.HERE + "/.."))
        self.assertIsNone(cmake_reading.from_the_top("/elsewhere"), "any other full path is not the project's")
        self.assertIsNone(cmake_reading.from_the_top(cmake_reading.HERE + "x"))
        self.assertEqual(cmake_reading.from_the_top(cmake_reading.HERE + "/a/./b/../c"), "a/c")

    def test_a_hostile_build_file_cannot_make_reading_run_away(self):
        endless = b"function(again)\n  again()\nendfunction()\nagain()\n"
        growing = b"set(X a)\n" + b'set(X "${X}${X}${X}${X}")\n' * 40 + b"add_test(NAME t COMMAND ${X})\n"
        for build_file in (endless, growing):
            reading = cmake_reading.read({"CMakeLists.txt": build_file})
            self.assertTrue(all(len(value) <= cmake_reading.VALUE for value in reading.variables.values()))
        # Twenty thousand commands, each filling in the longest value there can be: reading stops
        # after a bounded amount of work, in well under the time a person would notice.
        import time

        heavy = b"set(X " + b"a" * 60000 + b")\n" + b'set(Y "${X}${X}")\n' * 20000
        started = time.monotonic()
        cmake_reading.read({"CMakeLists.txt": heavy})
        self.assertLess(time.monotonic() - started, 5)

    def test_a_name_that_cannot_be_read_is_left_unknown(self):
        reading = cmake_reading.read({"CMakeLists.txt": b"add_test(NAME ${UNKNOWN}_case COMMAND prog)\n"})
        self.assertIsNone(cmake_reading.test_name(reading.tests[0]["arguments"]))


class PlanningALibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.workspace = Path(cls.folder.name)
        app.initialize(cls.workspace)
        cls.account = patch(
            "mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)
        )
        cls.account.start()
        project = app.import_submission("tally.zip", archive(LIBRARY), "Tally", cls.workspace, draft=True)
        cls.started = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, cls.workspace
        )
        cls.plan = cls.started["plan"]

    @classmethod
    def tearDownClass(cls):
        cls.account.stop()
        cls.folder.cleanup()

    def test_the_plan_is_complete_with_nothing_left_for_a_person_to_configure(self):
        self.assertEqual(self.plan["missing_configuration"], [])
        self.assertTrue(self.plan["commands"], "the exact commands for the original platform are listed")

    def test_files_a_build_does_not_read_are_left_out_and_listed(self):
        left = {row["path"]: row["reason"] for row in self.plan["left_out"]}
        self.assertEqual(
            left,
            {
                ".clang-format": "hidden or settings file",
                ".github/workflows/build.yml": "hidden or settings file",
                ".gitignore": "hidden or settings file",
            },
        )
        self.assertFalse(set(left) & set(self.plan["source_mapping"]), "none of them is sent to the build machine")
        self.assertIn("README.md", self.plan["source_mapping"], "ordinary text files still travel")
        self.assertIn("logo.png", self.plan["source_mapping"], "and so does data that is not text: a test may read it")
        self.assertTrue(any(note.startswith("Left out of the build") for note in self.plan["warnings"]))

    def test_the_test_program_is_what_gets_built_and_run(self):
        build = self.plan["configuration"]["build"]
        self.assertEqual((build["target"], build["executable"]), ("tallytest", "tallytest"))
        self.assertTrue(any("its test program, tallytest" in note for note in self.plan["warnings"]))

    def test_the_projects_own_switch_is_turned_on_and_said(self):
        self.assertEqual(self.plan["configuration"]["build"]["options"], ["ENABLE_TESTS=ON"])
        configure = next(step for step in self.plan["commands"] if step["name"] == "configure")
        self.assertIn("-DENABLE_TESTS=ON", configure["argv"])
        self.assertTrue(any("switch ENABLE_TESTS" in note for note in self.plan["warnings"]))

    def test_the_runs_log_says_each_decision_to_the_person(self):
        said = [event["document"]["message"] for event in self.started["events"]]
        self.assertEqual(said[-1], "I inspected the source. Choose how to use its baseline plan.")
        self.assertEqual(said[:-1], self.plan["notes"])
        self.assertEqual(len(self.plan["notes"]), 4, "left out, tests read, test program, switch")

    def test_its_tests_become_the_checks_by_name(self):
        self.assertEqual([case["name"] for case in self.plan["baseline_cases"]], TESTS)
        check = next(step for step in self.plan["commands"] if step["phase"] == "check")
        self.assertIn("^(" + "|".join(TESTS) + ")$", check["argv"])

    def test_a_librarys_checks_are_its_own_tests_and_nothing_made_up(self):
        from mission_control_next.baseline_creation import guided_checks

        self.assertTrue(self.plan["own_tests_only"])
        self.assertTrue(all(case["id"].startswith("ctest:") for case in self.plan["baseline_cases"]))
        # One test can be taken out and put back; a made-up input check is never added.
        fewer = guided_checks.prepare(self.plan, {}, "baseline_delete", "ctest:sum_wraps")
        self.assertEqual([case["name"] for case in fewer["baseline_cases"]], [n for n in TESTS if n != "sum_wraps"])
        again = guided_checks.prepare(fewer, {}, "baseline_generate")
        self.assertEqual([case["name"] for case in again["baseline_cases"]], TESTS)
        with self.assertRaises(ValueError) as full:
            guided_checks.prepare(again, {}, "baseline_generate")
        self.assertIn("already a check", str(full.exception))

    def test_a_library_with_one_test_program_and_one_test_gets_that_one_check(self):
        """One test program registered as one test is common. It is not padded with made-up input checks."""
        build = (
            b"cmake_minimum_required(VERSION 3.15)\nproject(parse CXX)\ninclude(CTest)\n"
            b'option(parse_BUILD_TESTING "Build tests" "${BUILD_TESTING}")\n'
            b"add_library(parse parse.cpp parse.h)\n"
            b"if (parse_BUILD_TESTING)\n    add_executable(runall runall.cpp)\n"
            b"    target_link_libraries(runall PRIVATE parse)\n"
            b'    add_test(NAME runall COMMAND runall WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")\nendif ()\n'
        )
        files = {
            "CMakeLists.txt": build,
            "parse.h": b"int parse(const char *text);\n",
            "parse.cpp": b'#include "parse.h"\nint parse(const char *text) { return text ? 1 : 0; }\n',
            "runall.cpp": b'#include "parse.h"\nint main() { return parse("x") ? 0 : 1; }\n',
            "resources/input.bin": b"\x00\xff\xfe not text",
        }
        project = app.import_submission("parse.zip", archive(files, "parse-main"), "Parse", self.workspace, draft=True)
        plan = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        self.assertEqual(plan["missing_configuration"], [])
        self.assertTrue(plan["own_tests_only"])
        self.assertEqual([case["name"] for case in plan["baseline_cases"]], ["runall"])
        self.assertEqual(plan["configuration"]["build"]["options"], ["parse_BUILD_TESTING=ON"])
        self.assertIn("resources/input.bin", plan["source_mapping"], "the test's binary input travels with it")

    def test_a_library_whose_programs_are_all_named_through_variables_is_checked_through_its_test_program(self):
        """Two programs, a demo and a test runner, neither written out by name. The tests say which one they run."""
        build = (
            b"cmake_minimum_required(VERSION 3.16)\nproject(shape C)\nenable_testing()\n"
            b"add_library(shape shape.c)\nset(DEMO shapedemo)\nadd_executable(${DEMO} demo.c)\n"
            b"set(RUNNER shapetests)\nadd_executable(${RUNNER} shape_test.c)\n"
            + b"".join(b"add_test(NAME %s COMMAND ${RUNNER} %s)\n" % (n, n) for n in (b"area", b"edge", b"zero"))
        )
        files = {
            "CMakeLists.txt": build,
            "shape.c": b"int area(int w, int h) { return w * h; }\n",
            "demo.c": b"int area(int, int);\nint main(void) { return area(2, 3) == 6 ? 0 : 1; }\n",
            "shape_test.c": b"int area(int, int);\nint main(int n, char **v) { (void)n; (void)v; return area(0, 3); }\n",
        }
        project = app.import_submission("shape.zip", archive(files, "shape-main"), "Shape", self.workspace, draft=True)
        plan = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        self.assertEqual(plan["missing_configuration"], [])
        build_settings = plan["configuration"]["build"]
        self.assertEqual((build_settings["target"], build_settings["executable"]), ("shapetests", "shapetests"))

    def several(self, tests, name="kit", folder="test", original="linux-x64", target="windows-x64"):
        """A library in the shape of xml.c: its tests sit in a folder reached through the file's own folder."""
        files = {
            "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.16)\nproject(kit C)\nadd_library(kit kit.c)\n"
            b'enable_testing()\nadd_subdirectory("${CMAKE_CURRENT_LIST_DIR}/' + folder.encode() + b'")\n',
            folder + "/CMakeLists.txt": tests,
            "kit.c": b"int kit(int n) { return n + 1; }\n",
            folder + "/one.c": b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n",
            folder + "/two.c": b"int kit(int);\nint main(void) { return kit(1) == 2 ? 0 : 1; }\n",
            folder + "/run.sh": b"#!/bin/sh\nexit 0\n",
        }
        project = app.import_submission(name + ".zip", archive(files, name + "-main"), name, self.workspace, draft=True)
        return app.start_journey(project["project"]["id"], original, target, "", "codex", None, None, self.workspace)[
            "plan"
        ]

    def test_a_library_whose_tests_run_through_several_programs_is_planned(self):
        """xml.c has four test programs and mio has up to four. Before, each needed a person to pick one."""
        plan = self.several(
            b'add_executable("${PROJECT_NAME}-one" one.c)\ntarget_link_libraries("${PROJECT_NAME}-one" PRIVATE kit)\n'
            b'add_test(NAME "${PROJECT_NAME}-one" COMMAND "${PROJECT_NAME}-one")\n'
            b"add_executable(kit-two two.c)\ntarget_link_libraries(kit-two PRIVATE kit)\n"
            b"add_test(NAME kit-two COMMAND kit-two)\nadd_test(NAME kit-two-again COMMAND checker --quiet kit-two)\n"
        )
        self.assertEqual(plan["missing_configuration"], [])
        build = plan["configuration"]["build"]
        self.assertEqual((build["target"], build["executable"]), ("kit-one", "test/kit-one"))
        said = [note for note in plan["notes"] if "test programs" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("2 test programs (kit-one, kit-two)", said[0])
        self.assertIn("kit-one is the one kept for analysis", said[0])
        # The third test runs kit-two through another tool, as xml.c runs two of its programs under valgrind.
        self.assertTrue(plan["own_tests_only"], "a test program is checked through its tests, not with made-up inputs")
        self.assertEqual(plan["test_programs"], ["kit-one", "kit-two"])
        self.assertEqual(
            sorted(case["name"] for case in plan["baseline_cases"]), ["kit-one", "kit-two", "kit-two-again"]
        )
        whole = [step["argv"] for step in plan["commands"] if step["name"] == "build"]
        self.assertIn("all", whole[0], "every program is built, not only the one kept")

    def test_the_program_kept_is_the_one_built_under_the_fewest_conditions(self):
        """mio builds three of its test programs on Windows only. The one kept has to exist on both machines."""
        plan = self.several(
            b"if(WIN32)\n  add_executable(kit-windows two.c)\n  target_link_libraries(kit-windows PRIVATE kit)\n"
            b"  add_test(NAME kit-windows COMMAND kit-windows)\nendif()\n"
            b"add_executable(kit-everywhere one.c)\ntarget_link_libraries(kit-everywhere PRIVATE kit)\n"
            b"add_test(NAME kit-everywhere COMMAND kit-everywhere)\n",
            "fewest",
            original="windows-x64",
            target="windows-arm64",
        )
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["configuration"]["build"]["target"], "kit-everywhere")
        self.assertIn("(kit-everywhere, kit-windows)", " ".join(plan["notes"]))

    WINDOWS_ONLY = (
        b"if(WIN32)\n  add_executable(kit-windows two.c)\n  target_link_libraries(kit-windows PRIVATE kit)\n"
        b"  add_test(NAME kit-windows COMMAND kit-windows)\nelse()\n"
        b"  add_test(NAME kit-not-windows COMMAND kit-everywhere quiet)\nendif()\n"
        b"add_executable(kit-everywhere one.c)\ntarget_link_libraries(kit-everywhere PRIVATE kit)\n"
        b"add_test(NAME kit-everywhere COMMAND kit-everywhere)\n"
    )

    def test_a_test_built_only_for_another_system_is_not_a_check_here(self):
        """mio has one test on Linux and four on Windows. On a real Linux machine its one test passed, and the
        run stopped because the plan had listed all four as checks."""
        plan = self.several(self.WINDOWS_ONLY, "elsewhere")  # checked from Linux against Windows
        self.assertEqual(plan["missing_configuration"], [])
        # kit-windows does not exist here; kit-not-windows exists here and not on the Windows target.
        self.assertEqual(sorted(case["name"] for case in plan["baseline_cases"]), ["kit-everywhere"])
        self.assertEqual(plan["tests_elsewhere"], ["kit-windows", "kit-not-windows"])
        said = [note for note in plan["notes"] if "another system" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("1 test is built only for another system (kit-windows)", said[0])
        # The tests both machines have are named, so the other machine runs these and not its extra one.
        self.assertEqual(plan["checks"][0]["command"], ["{ctest}", "kit-everywhere"])
        self.assertNotIn("test_programs", plan, "one program is left, so it is the test program as before")

    def test_without_a_target_only_this_system_decides(self):
        """A plan asked for with no target named, as the older pages ask: nothing is left out for a machine unknown."""
        files = {"CMakeLists.txt": b"project(kit C)\nenable_testing()\n" + self.WINDOWS_ONLY}
        kept = real_projects.library_tests(files, [], [], None, "linux")
        self.assertEqual(kept["elsewhere"], ["kit-windows"])
        both = real_projects.library_tests(files, [], [], None, "linux", "windows")
        self.assertEqual(both["elsewhere"], ["kit-windows", "kit-not-windows"])
        same = real_projects.library_tests(files, [], [], None, "linux", "linux")
        self.assertEqual(same["elsewhere"], ["kit-windows"])

    def test_a_test_the_target_does_not_build_is_not_a_check_either(self):
        """The other way round: checked from Windows against Linux, the Windows-only test exists on the original
        and the target has nothing to compare it with. Left in, it stopped the comparison."""
        plan = self.several(self.WINDOWS_ONLY, "elsewhere2", original="windows-x64", target="linux-x64")
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(sorted(case["name"] for case in plan["baseline_cases"]), ["kit-everywhere"])
        self.assertEqual(plan["tests_elsewhere"], ["kit-not-windows", "kit-windows"])
        notes = " ".join(plan["notes"])
        self.assertIn("1 test is built only for another system (kit-not-windows)", notes)
        self.assertIn("1 test is built for this system and not for the one being checked against (kit-windows)", notes)
        self.assertEqual(plan["checks"][0]["command"], ["{ctest}", "kit-everywhere"])

    def test_between_two_machines_of_one_system_every_test_of_that_system_is_a_check(self):
        plan = self.several(self.WINDOWS_ONLY, "elsewhere3", original="windows-x64", target="windows-arm64")
        self.assertEqual(sorted(case["name"] for case in plan["baseline_cases"]), ["kit-everywhere", "kit-windows"])
        self.assertEqual(plan["tests_elsewhere"], ["kit-not-windows"])
        self.assertNotIn("checked against", " ".join(plan["notes"]))

    def test_only_cmakes_own_names_for_the_system_decide_where_a_test_is_built(self):
        built = real_projects.built_for
        self.assertFalse(built(["WIN32"], "linux"))
        self.assertTrue(built(["WIN32"], "windows"))
        self.assertFalse(built(["not (WIN32)"], "windows"))
        self.assertFalse(built(["NOT WIN32"], "windows"))
        self.assertTrue(built(["not (WIN32)"], "macos"))
        self.assertTrue(built(["UNIX"], "macos"))
        self.assertFalse(built(["UNIX"], "windows"))
        self.assertFalse(built(["APPLE"], "linux"))
        self.assertFalse(built(["BUILD_TESTING", "LINUX"], "macos"), "any one condition that fails is enough")
        # Not decided, so the test counts as built: a compiler, a mixed condition, the project's own switch.
        for undecided in (["MSVC"], ["WIN32 AND USE_ICU"], ["NOT WIN32 OR FORCE"], ["mio.tests"], ["not (HAVE_X)"]):
            self.assertTrue(built(undecided, "linux"), undecided)
            self.assertTrue(built(undecided, "windows"), undecided)
        self.assertTrue(built(["WIN32"], None), "with no system named, nothing is left out")

    def test_several_programs_are_test_programs_wherever_their_sources_sit(self):
        """Nothing in these names says "test"; that every program is run by a test is what makes each one."""
        plan = self.several(
            b"add_executable(kit-one one.c)\ntarget_link_libraries(kit-one PRIVATE kit)\n"
            b"add_test(NAME first COMMAND kit-one)\n"
            b"add_executable(kit-two two.c)\ntarget_link_libraries(kit-two PRIVATE kit)\n"
            b"add_test(NAME second COMMAND kit-two)\n",
            "plain",
            "extra",
        )
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["existing_test_files"], [], "the fixture must not lean on a folder called test")
        self.assertTrue(plan["own_tests_only"])
        self.assertEqual(sorted(case["name"] for case in plan["baseline_cases"]), ["first", "second"])

    def test_a_test_that_needs_a_tool_the_build_machine_may_not_have_is_said(self):
        """xml.c runs two tests under valgrind. On a real build machine they failed the baseline; nothing said why
        until the build files were read by hand."""
        plan = self.several(
            b"add_executable(kit-one one.c)\ntarget_link_libraries(kit-one PRIVATE kit)\n"
            b"add_test(NAME kit-one COMMAND kit-one)\n"
            b"add_test(NAME kit-one-checked COMMAND valgrind --quiet $<TARGET_FILE:kit-one>)\n"
            b"add_test(NAME kit-one-again COMMAND valgrind --leak-check=full kit-one)\n"
            b'add_test(NAME script COMMAND "${CMAKE_CURRENT_LIST_DIR}/run.sh")\n'
            b"add_test(NAME unknown COMMAND ${SOME_TOOL} kit-one)\n",
            "tool",
        )
        said = [note for note in plan["notes"] if "do not show being built" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("2 tests run a program the build files do not show being built (valgrind)", said[0])
        self.assertIn("kit-one-checked, kit-one-again", said[0])
        # A script in the project and a name that could not be read are not named as missing tools.
        self.assertNotIn("run.sh", said[0])
        self.assertNotIn("SOME_TOOL", said[0])

    def test_tests_that_run_only_what_the_project_builds_get_no_such_note(self):
        self.assertFalse(any("do not show being built" in note for note in self.plan["notes"]))

    def test_a_test_that_runs_something_the_project_does_not_build_names_no_program(self):
        """One built program and one script: that is one test program, said as it always was."""
        plan = self.several(
            b"add_executable(kit-one one.c)\ntarget_link_libraries(kit-one PRIVATE kit)\n"
            b"add_test(NAME kit-one COMMAND kit-one)\n"
            b'add_test(NAME script COMMAND "${CMAKE_CURRENT_LIST_DIR}/run.sh")\n',
            "script",
        )
        self.assertNotIn("test programs", " ".join(plan.get("notes", [])))
        self.assertNotEqual(plan["configuration"]["build"]["target"], "run.sh")

    def test_source_in_an_older_encoding_is_said_in_the_plan_and_on_each_file(self):
        """Two real Chinese projects and three Portuguese and Spanish ones were refused for being saved as GBK or
        Windows-1252. They are converted at upload, and that is never silent."""
        comment = "/* 初始化链表：返回头节点的指针，如果内存不够就返回空指针。 */\n"
        files = {
            "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.16)\nproject(list C)\nenable_testing()\n"
            b"add_executable(list main.c list.c)\nadd_test(NAME runs COMMAND list)\n",
            "list.c": (comment + "int length(void) { return 0; }\n").encode("gb18030"),
            "main.c": (
                comment
                + '#include <stdio.h>\nint length(void);\nint main(void) { puts("链表的长度"); return length(); }\n'
            ).encode("gb18030"),
        }
        project = app.import_submission("list.zip", archive(files, "list-main"), "List", self.workspace, draft=True)
        rows = {row["path"].split("/", 1)[1]: row for row in project["inspection"]["files"]}
        self.assertEqual(rows["list.c"]["converted_from"], "gb18030")
        self.assertEqual(
            (rows["list.c"]["prints_converted_text"], rows["main.c"]["prints_converted_text"]), (False, True)
        )
        self.assertNotIn("converted_from", rows["CMakeLists.txt"])
        self.assertEqual(rows["list.c"]["encoding"], "utf-8", "what is kept is UTF-8")
        kept = [line for line in project["inspection"]["limitations"] if "retained" in line]
        self.assertEqual(len(kept), 1)
        self.assertIn("2 source files that arrived in an older encoding are kept as UTF-8 copies", kept[0])
        plan = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        said = [note for note in plan["notes"] if "UTF-8" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("2 source files were saved as GBK (Simplified Chinese), not UTF-8", said[0])
        self.assertIn("In 1 of them that text is also inside quotes", said[0])
        self.assertIn(said[0], plan["warnings"], "it is shown with the plan's other notes")

    def test_a_project_in_utf8_says_what_it_always_said(self):
        raw = (EXAMPLES / "shopping-total.zip").read_bytes()
        project = app.import_submission("shopping-total.zip", raw, "Shopping", self.workspace, draft=True)
        self.assertIn(
            "All accepted file bytes and the original upload are retained unchanged.",
            project["inspection"]["limitations"],
        )
        self.assertFalse(any("converted_from" in row for row in project["inspection"]["files"]))

    def test_an_example_is_planned_exactly_as_before(self):
        raw = (EXAMPLES / "thermal-drift-cpp.zip").read_bytes()
        project = app.import_submission("thermal-drift-cpp.zip", raw, "Thermal Drift", self.workspace, draft=True)
        plan = app.start_journey(
            project["project"]["id"], "windows-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        self.assertNotIn("left_out", plan)
        self.assertNotIn("own_tests_only", plan, "its checks run the project's program, not a test runner")
        self.assertNotIn("options", plan["configuration"]["build"])
        self.assertEqual(plan["configuration"]["build"]["target"], "thermal_drift")
        self.assertEqual(len(plan["warnings"]), 1, "no new notes for a project that needs none")

    def test_a_program_that_has_its_own_library_keeps_its_input_checks(self):
        """A project that builds a library and a program, with tests that run the program: the
        program is the product, not a test runner, so the checks that feed it other inputs stay."""
        files = {
            "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.16)\nproject(adder C)\nenable_testing()\n"
            b"add_library(sum sum.c)\nadd_executable(adder main.c)\ntarget_link_libraries(adder PRIVATE sum)\n"
            b"add_test(NAME two_and_three COMMAND adder 2 3)\nadd_test(NAME nothing COMMAND adder 0 0)\n",
            "sum.c": b"int sum(int a, int b) { return a + b; }\n",
            "main.c": b"#include <stdlib.h>\nint sum(int, int);\n"
            b"int main(int n, char **v) { return n > 2 ? sum(atoi(v[1]), atoi(v[2])) == 0 : 1; }\n",
        }
        project = app.import_submission("adder.zip", archive(files, "adder-main"), "Adder", self.workspace, draft=True)
        plan = app.start_journey(
            project["project"]["id"], "windows-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        self.assertNotIn("own_tests_only", plan)
        self.assertNotIn("test_program", plan)
        kinds = [case["id"].split(":")[0] for case in plan["baseline_cases"]]
        self.assertEqual(kinds, ["ctest", "ctest", "input", "input", "input"])
        for example in ("shopping-total.zip", "thermal-drift-cpp.zip"):
            raw = (EXAMPLES / example).read_bytes()
            saved = app.import_submission(example, raw, example, self.workspace, draft=True)["project"]["id"]
            shipped = app.start_journey(saved, "windows-x64", "linux-arm64", "", "codex", None, None, self.workspace)
            self.assertNotIn("own_tests_only", shipped["plan"], example)

    def test_a_source_file_with_an_unusable_name_is_never_dropped_quietly(self):
        odd = dict(LIBRARY, **{"src/extra (copy).c": b"int extra;\n"})
        project = app.import_submission("odd.zip", archive(odd, "odd-main"), "Odd", self.workspace, draft=True)
        plan = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )["plan"]
        self.assertNotIn("src/extra (copy).c", [row["path"] for row in plan.get("left_out", [])])
        self.assertTrue(plan["missing_configuration"], "the build rules refuse it by name instead")


class WhatAModelIsShownOfAFailedBuild(unittest.TestCase):
    """A long build log is cut to the part that says what went wrong, not to its first lines."""

    def test_the_error_lines_and_the_end_of_a_long_log_are_kept(self):
        commands = "".join("[%d/400] clang -c file_%d.c -o file_%d.o\n" % (i, i, i) for i in range(400))
        error = "test/guess_test.c:18:3: error: 'strcpy' is deprecated\n   18 |   strcpy(buffer, path);\n"
        log = (
            commands[:9000]
            + error
            + commands[9000:]
            + "5 errors generated.\nninja: build stopped: subcommand failed.\n"
        )
        shown = journey._excerpt(log, 4096)
        self.assertLessEqual(len(shown), 4096)
        self.assertIn("error: 'strcpy' is deprecated", shown)
        self.assertIn("strcpy(buffer, path);", shown, "with the line of source the compiler points at")
        self.assertTrue(shown.endswith("ninja: build stopped: subcommand failed.\n"))

    def test_a_short_log_is_shown_whole(self):
        self.assertEqual(journey._excerpt("one line\n", 4096), "one line\n")


class WhatMustBeText(unittest.TestCase):
    """Code and build files are read as text and must be text. Data is sent as it is."""

    FILES = {"CMakeLists.txt": b"project(p C)\nadd_executable(p main.c)\n", "main.c": b"int main(void){return 0;}\n"}

    def test_a_data_file_that_is_not_text_is_accepted(self):
        wire.source_files(dict(self.FILES, **{"data/input.bin": b"\x00\xff\xfe", "data/latin.xml": b"<a>\xe9</a>"}))

    def test_a_source_or_build_file_that_is_not_text_is_refused(self):
        for name in ("src/extra.c", "include/extra.hpp", "cmake/Extra.cmake", "sub/CMakeLists.txt", "vcpkg.json"):
            for raw in (b"\xff\xfe", b"int x;\x00"):
                with self.assertRaises(ValueError, msg=name):
                    wire.source_files(dict(self.FILES, **{name: raw}))


class WhatCountsAsALibraryTheProjectNeeds(unittest.TestCase):
    """Only a package the build itself asks for, from outside the project, needs a package manager."""

    BUILD = b"cmake_minimum_required(VERSION 3.16)\nproject(tally C)\nadd_library(tally src/tally.c)\n"

    def asked_for(self, **extra):
        files = dict({"CMakeLists.txt": self.BUILD, "src/tally.c": b"int tally;\n"}, **extra)
        return [p["name"] for p in wire.dependency_metadata(files)["external_packages"]]

    def test_a_readme_that_shows_how_to_use_the_library_is_not_a_request(self):
        self.assertEqual(self.asked_for(**{"README.md": b"Use it:\n\n    find_package(fmt REQUIRED)\n"}), [])

    def test_an_example_inside_the_project_that_asks_for_the_project_itself_is_not_a_request(self):
        example = b"project(example C)\nfind_package(tally REQUIRED)\n"
        self.assertEqual(self.asked_for(**{"contrib/example/CMakeLists.txt": example}), [])

    def test_a_package_the_build_asks_for_still_counts(self):
        build = self.BUILD + b"find_package(ZLIB REQUIRED)\nfind_package(Threads)\n"
        self.assertEqual(self.asked_for(**{"CMakeLists.txt": build}), ["ZLIB"])


class SwitchesAreNotCommandOptions(unittest.TestCase):
    def config(self, options, system="cmake"):
        files = {
            "CMakeLists.txt": b"project(p C)\nadd_executable(p main.c)\n",
            "main.c": b"int main(void){return 0;}\n",
        }
        config = wire.inspect(files)["config"]
        config["build"].update(system=system, options=options)
        return files, config

    def test_a_projects_own_on_off_switch_is_accepted(self):
        files, config = self.config(["ENABLE_TESTS=ON", "WITH_DEMO=OFF"])
        wire.configuration(files, config)
        configure = wire.steps(files, config, [check()], wire.PLATFORMS["linux-x64"], "original")[0]
        self.assertEqual(configure["argv"][-2:], ["-DENABLE_TESTS=ON", "-DWITH_DEMO=OFF"])

    def test_anything_else_is_refused(self):
        refused = (
            ["CMAKE_C_COMPILER=ON"],  # a build tool setting, not the project's
            ["ENABLE_TESTS=1; rm -rf /"],
            ["ENABLE_TESTS=/tmp/x"],
            ["-DX=ON"],
            ["A=ON", "A=ON"],
            [],
            ["X=ON"] * 17,
            "ENABLE_TESTS=ON",
        )
        for options in refused:
            files, config = self.config(options)
            with self.assertRaises(ValueError, msg=repr(options)):
                wire.configuration(files, config)
        files, config = self.config(["ENABLE_TESTS=ON"], system="direct")
        with self.assertRaises(ValueError):
            wire.configuration(files, config)


def check():
    return dict(name="runs", command=["{program}"], inputs={"stdin": ""}, behavior="Run the program.")


class BuildingALibrary(unittest.TestCase):
    """The remote build of the library, with GitHub played by the stand-in and the real worker."""

    def setUp(self):
        account = patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        )
        account.start()
        self.addCleanup(account.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        self.binding = github.connect(self.workspace)

    def baseline(self, writes, links=None):
        """Build the library on the original platform; the configure step leaves `writes` and `links` behind."""
        project = app.import_submission("tally.zip", archive(LIBRARY), "Tally", self.workspace, draft=True)
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        run_id = started["root"]["id"]
        journey.decide(
            self.workspace,
            run_id,
            started["decision_hash"],
            "baseline_capture",
            PERSON,
            options={"inspect_only": True},
            defer=True,
        )
        passing = github.tests(TESTS)

        def script(argv, step, plan):
            outcome = passing(argv, step, plan)
            if step["name"] == "configure":
                outcome.writes = writes
                outcome.links = links or {}
            return outcome

        client = github.StandInGitHub(self.workspace, self.binding, script)

        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        value = journey.advance(self.workspace, run_id, provider=StandInModel(None), token=Event(), remote=remote)
        return value, client

    def test_a_header_the_build_writes_beside_its_source_is_accepted_and_recorded(self):
        value, client = self.baseline({"source/test/tests.h": b"#define UNIT_TESTS(XX)\n"})
        rows = [row.get("document", row) for row in value["executions"]]
        self.assertEqual(
            [(row["label"], row["passed"], row.get("test_count")) for row in rows], [("Original baseline", True, 6)]
        )
        request = client.requests[min(client.requests)]
        configure = next(s for s in wire.approved_steps(request) if s["name"] == "configure")
        self.assertIn("-DENABLE_TESTS=ON", configure["argv"])
        sent = request["capture_plan"]["runner"]["source_files"]
        self.assertNotIn(".gitignore", sent)
        self.assertEqual(base64.b64decode(sent["logo.png"]), LIBRARY["logo.png"], "data travels as the bytes it is")

    def test_links_a_build_makes_in_its_build_folder_are_left_out_and_named(self):
        """A shared library is built as libtally.so.1 with libtally.so pointing at it.

        A real library (tinyxml2 as it was in 2019) does exactly this, and the worker used to stop
        without a result. A link is never followed and never kept; the run says which were left out.
        """
        value, client = self.baseline(
            {"source/test/tests.h": b"#define UNIT_TESTS(XX)\n", "build/libtally.so.1": b"the library\n"},
            links={"build/libtally.so": "libtally.so.1", "build/elsewhere": "/etc"},
        )
        rows = [row.get("document", row) for row in value["executions"]]
        self.assertEqual([(row["label"], row["passed"]) for row in rows], [("Original baseline", True)])
        with zipfile.ZipFile(io.BytesIO(client.artifacts[min(client.artifacts)])) as kept:
            names = set(kept.namelist())
            listed = kept.read("retained/links-left-out.txt").decode().splitlines()
        self.assertEqual(listed, ["build/elsewhere -> /etc", "build/libtally.so -> libtally.so.1"])
        self.assertIn("retained/build/libtally.so.1", names)
        self.assertNotIn("retained/build/libtally.so", names)
        self.assertFalse([name for name in names if name.startswith("retained/build/elsewhere")], "never followed")

    def test_a_link_in_the_source_folder_is_still_refused(self):
        with self.assertRaises(ValueError) as stopped:
            self.baseline({"source/test/tests.h": b"\n"}, links={"source/src/alias.c": "tally.c"})
        self.assertIn("Symbolic links are not admitted", str(stopped.exception))

    def test_a_build_that_changes_a_submitted_file_is_stopped(self):
        with self.assertRaises(ValueError) as stopped:
            self.baseline({"source/src/tally.c": b"int tally_sum(void) { return 42; }\n"})
        self.assertIn("Source changed before an approved command", str(stopped.exception))


class APlanSavedOnItsOwnLeavesHiddenFilesBehindToo(unittest.TestCase):
    """A plan made outside a guided check, as "Recheck on the original" makes one.

    Such a plan is reopened by a check that every saved file is accounted for. It used to demand
    that every file be sent, so for a library with a `.gitignore` the plan failed its own check
    the moment it was saved, and the finished check it belonged to could no longer be opened.
    That is what happened to mio after "Recheck on Linux x86-64" was pressed.
    """

    def setUp(self):
        account = patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        )
        account.start()
        self.addCleanup(account.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        github.connect(self.workspace)

    def saved_plan(self, files):
        project = app.import_submission("tally.zip", archive(files), "Tally", self.workspace, draft=True)
        return planner.prepare(self.workspace, project["project"]["id"], platform="linux-x64")

    def test_a_plan_for_a_library_with_hidden_files_opens_again(self):
        plan = self.saved_plan(LIBRARY)
        self.assertIn(".gitignore", [row["path"] for row in plan["document"]["left_out"]])
        self.assertNotIn(".gitignore", plan["document"]["source_mapping"])
        opened = execution.reopen(self.workspace, plan["id"])
        self.assertEqual(opened["plan"]["id"], plan["id"])

    def test_a_plan_for_a_library_with_no_hidden_files_opens_as_it_always_did(self):
        plain = {name: raw for name, raw in LIBRARY.items() if not name.startswith(".")}
        plan = self.saved_plan(plain)
        self.assertNotIn("left_out", plan["document"])
        self.assertEqual(execution.reopen(self.workspace, plan["id"])["plan"]["id"], plan["id"])

    def test_a_plan_that_does_not_account_for_a_saved_file_is_refused_when_it_is_opened(self):
        plan = self.saved_plan(LIBRARY)
        with patch.object(execution, "_not_accounted_for", return_value={"tally-main/src/tally.c"}):
            with self.assertRaises(IntegrityError) as refused:
                execution.reopen(self.workspace, plan["id"])
        self.assertIn("omitted original project files", str(refused.exception))


class WhichSavedFilesAPlanMustAccountFor(unittest.TestCase):
    """The rule itself, tried from every side: only what the plan lists and the rule leaves behind may be missing."""

    SAVED = ["lib/src/a.c", "lib/README.md", "lib/.gitignore", "lib/.github/workflows/ci.yml"]

    def missing(self, sent, left_out=None, root="lib", saved=None):
        value = {"source_mapping": {path.split("/", 1)[-1]: path for path in sent}, "build_root": root}
        if left_out is not None:
            value["left_out"] = [{"path": path, "reason": "hidden or settings file"} for path in left_out]
        return execution._not_accounted_for(value, dict.fromkeys(self.SAVED if saved is None else saved, b""))

    def test_hidden_files_the_plan_lists_may_stay_behind(self):
        self.assertEqual(
            self.missing(["lib/src/a.c", "lib/README.md"], [".gitignore", ".github/workflows/ci.yml"]), set()
        )

    def test_a_hidden_file_the_plan_does_not_list_is_missed(self):
        self.assertEqual(
            self.missing(["lib/src/a.c", "lib/README.md"], [".gitignore"]), {"lib/.github/workflows/ci.yml"}
        )

    def test_a_plan_with_no_list_must_send_everything_as_before(self):
        self.assertEqual(
            self.missing(["lib/src/a.c", "lib/README.md"]), {"lib/.gitignore", "lib/.github/workflows/ci.yml"}
        )
        self.assertEqual(self.missing(self.SAVED), set())

    def test_a_saved_plan_that_names_no_build_root_is_read_as_before(self):
        """Analysis plans and older plans have no build root and no list. 27 of our own saved ones do."""
        value = {"source_mapping": {"a.c": "a.c"}}
        self.assertEqual(execution._not_accounted_for(value, {"a.c": b""}), set())
        self.assertEqual(execution._not_accounted_for(value, {"a.c": b"", ".gitignore": b""}), {".gitignore"})

    def test_listing_a_source_file_does_not_let_a_plan_drop_it(self):
        dropped = self.missing(["lib/README.md"], ["src/a.c", ".gitignore", ".github/workflows/ci.yml"])
        self.assertEqual(dropped, {"lib/src/a.c"})

    def test_a_file_the_plan_sends_that_was_never_saved_is_named(self):
        sent = ["lib/src/a.c", "lib/README.md", "lib/src/extra.c"]
        self.assertEqual(self.missing(sent, [".gitignore", ".github/workflows/ci.yml"]), {"lib/src/extra.c"})

    def test_the_list_is_read_from_the_build_root_the_plan_names(self):
        saved = ["a.c", ".gitignore"]
        self.assertEqual(self.missing(["a.c"], [".gitignore"], root=".", saved=saved), set())
        # The same list under another root names another file, so it accounts for nothing here.
        self.assertEqual(self.missing(["a.c"], [".gitignore"], root="lib", saved=saved), {".gitignore"})


def a_fix_for_the_library(context):
    """A stand-in model's answer: one edit to the library's source file."""
    from test_whole_check import answer
    from mission_control_next.storage.identities import sha256

    path = next(name for name in context["source_files"] if name.endswith("src/tally.c"))
    original = context["source_files"][path]
    edit = {
        "path": path,
        "source_sha256": sha256(original.encode()),
        "content": original.replace("int s = 0;", "long s = 0;"),
        "reason": "Add in a wider type.",
        "finding_ids": (
            [context["target_analysis"]["findings"][0]["id"]] if context["target_analysis"]["findings"] else []
        ),
    }
    return answer(context, [edit])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class AskingAModelAboutALibrary(unittest.TestCase):
    """A real repository holds files a model cannot read (a logo) and files it need not (the docs)."""

    FILES = LIBRARY

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        project = app.import_submission("tally.zip", archive(self.FILES), "Tally", self.workspace, draft=True)
        self.project = project["project"]["id"]
        run = app.start_journey(self.project, "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        self.model = StandInModel(a_fix_for_the_library)
        self.value = journey.advance(self.workspace, self.run_id, provider=self.model, token=Event())

    def test_the_model_is_sent_the_files_a_build_reads_and_told_which_were_not(self):
        context = self.model.requests[0]["context"]
        sent = {name.split("/", 1)[1] for name in context["source_files"]}
        self.assertEqual(
            sent,
            {
                "CMakeLists.txt",
                "cmake/TestList.cmake",
                "include/tally.h",
                "src/tally.c",
                "test/main.c",
                "test/sum_test.c",
            },
        )
        scope = context["source_scope"]
        not_sent = {name.split("/", 1)[1] for name in scope["not_sent"]}
        self.assertEqual(
            not_sent, {".clang-format", ".github/workflows/build.yml", ".gitignore", "README.md", "logo.png"}
        )
        self.assertTrue(set(context["editable_paths"]) <= set(context["source_files"]))
        self.assertIn("Only the files a build reads are supplied", context["instructions"])
        # The lists that describe the project are cut to the files that were sent, and the plan
        # no longer carries a second copy of the inspection.
        self.assertEqual({row["path"] for row in context["inspection"]["files"]}, set(context["source_files"]))
        self.assertNotIn("inspection", context["original_baseline"]["accepted_plan"])
        self.assertIn("baseline_cases", context["original_baseline"]["accepted_plan"])

    def test_an_accepted_fix_keeps_every_file_the_model_never_saw(self):
        self.assertEqual(self.value["state"]["stage"], "changes")
        accepted = journey.decide(self.workspace, self.run_id, self.value["decision_hash"], "apply", PERSON, defer=True)
        from mission_control_next.storage import project_store

        _, before, _ = project_store._load(self.workspace, self.project, self.value["candidate_revision"])
        _, after, _ = project_store._load(self.workspace, self.project, accepted["candidate_revision"])
        changed = {name for name in before if before[name] != after.get(name)}
        self.assertEqual({name.split("/", 1)[1] for name in changed}, {"src/tally.c"})
        self.assertEqual(set(before), set(after), "the logo, the docs and the hidden files are all still there")

    def test_the_saved_request_opens_again_later(self):
        again = journey.status(self.workspace, self.run_id)
        self.assertEqual(again["proposal"]["diff"], self.value["proposal"]["diff"])


class AskingAModelAboutALargeProject(AskingAModelAboutALibrary):
    """All text, but more than a model is sent whole: the manual stays behind, the source goes."""

    FILES = dict(
        {name: raw for name, raw in LIBRARY.items() if name != "logo.png" and not name.startswith(".")},
        **{"docs/manual.md": b"# Manual\n" + b"A line of the manual.\n" * 7000},
    )

    def test_the_model_is_sent_the_files_a_build_reads_and_told_which_were_not(self):
        context = self.model.requests[0]["context"]
        self.assertGreater(sum(len(raw) for raw in self.FILES.values()), journey.WHOLE_PROJECT_BYTES)
        self.assertEqual(
            {n.split("/", 1)[1] for n in context["source_scope"]["not_sent"]}, {"README.md", "docs/manual.md"}
        )
        self.assertLess(len(wire.encode(context)), 196608)


DEFINITION = "if(WIN32)\n  add_compile_definitions(_CRT_SECURE_NO_WARNINGS)\nendif()\n"


def project_files(workspace, project, revision):
    from mission_control_next.storage import project_store

    return project_store._load(workspace, project, revision)[1]


def a_definition_for_windows(context, block=DEFINITION):
    """A stand-in model's answer: the one line the target system's own headers need."""
    from test_whole_check import answer
    from mission_control_next.storage.identities import sha256

    path = next(name for name in context["source_files"] if name.endswith("CMakeLists.txt"))
    original = context["source_files"][path]
    edit = {
        "path": path,
        "source_sha256": sha256(original.encode()),
        "content": original + block,
        "reason": "Windows' own headers mark strcpy deprecated unless this is defined; the project builds with warnings as errors.",
        "finding_ids": (
            [context["target_analysis"]["findings"][0]["id"]] if context["target_analysis"]["findings"] else []
        ),
    }
    return answer(context, [edit])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class AModelAddsADefinitionForTheTargetSystem(unittest.TestCase):
    """From Linux to Windows a repair may add one kind of line to a build file, and you review it.

    A real library would not build on Windows until `_CRT_SECURE_NO_WARNINGS` was defined. The
    model said so and could only ask. The misuse cases are in test_build_file_rules.py; this is the
    whole path, from the request to the change waiting in Review.
    """

    def ask(self, respond, original="linux-x64", target="windows-x64"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        project = app.import_submission("tally.zip", archive(LIBRARY), "Tally", self.workspace, draft=True)
        self.project = project["project"]["id"]
        run = app.start_journey(self.project, original, target, "", "codex", None, None, self.workspace)
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        self.model = StandInModel(respond)
        return journey.advance(self.workspace, self.run_id, provider=self.model, token=Event())

    def test_the_request_offers_it_for_the_target_system_only(self):
        self.ask(a_definition_for_windows)
        context = self.model.requests[0]["context"]
        build_file = next(name for name in context["source_files"] if name.endswith("CMakeLists.txt"))
        self.assertEqual(
            context["target_definitions"],
            {
                "system": "windows",
                "conditions": ["WIN32", 'CMAKE_SYSTEM_NAME STREQUAL "Windows"'],
                "files": [build_file],
            },
        )
        self.assertIn(build_file, context["editable_paths"])
        self.assertEqual(context["prompt_version"], "guided-repair-v3")
        self.assertIn("for the target system alone", context["instructions"])

    def test_the_change_waits_in_review_as_an_ordinary_diff(self):
        value = self.ask(a_definition_for_windows)
        self.assertEqual(value["state"]["stage"], "changes")
        self.assertIn("+  add_compile_definitions(_CRT_SECURE_NO_WARNINGS)", value["proposal"]["diff"])
        accepted = journey.decide(self.workspace, self.run_id, value["decision_hash"], "apply", PERSON, defer=True)
        from mission_control_next.storage import project_store

        _, before, _ = project_store._load(self.workspace, self.project, value["candidate_revision"])
        _, after, _ = project_store._load(self.workspace, self.project, accepted["candidate_revision"])
        changed = {name.split("/", 1)[1] for name in before if before[name] != after.get(name)}
        self.assertEqual(changed, {"CMakeLists.txt"})
        self.assertTrue(after["tally-main/CMakeLists.txt"].decode().endswith(DEFINITION))
        again = journey.status(self.workspace, self.run_id)
        self.assertEqual(again["proposal"]["diff"], value["proposal"]["diff"], "the saved request opens again")

    def refused(self, block, why, target="windows-x64"):
        with self.assertRaisesRegex(ValueError, why):
            self.ask(lambda context: a_definition_for_windows(context, block), target=target)
        value = journey.status(self.workspace, self.run_id)
        self.assertIsNone(value["proposal"])
        self.assertIn("was not in the form Portsmith requires", value["attempts"][-1]["reason"])
        build_file = project_files(self.workspace, self.project, value["candidate_revision"])[
            "tally-main/CMakeLists.txt"
        ]
        self.assertEqual(build_file, ROOT.encode(), "the build file is exactly as uploaded")

    def test_a_name_the_projects_own_code_mentions_never_reaches_review(self):
        self.refused(DEFINITION.replace("_CRT_SECURE_NO_WARNINGS", "tally_sum"), "never mentions: tally_sum")

    def test_more_than_four_names_never_reach_review(self):
        self.refused(DEFINITION.replace("_CRT_SECURE_NO_WARNINGS", "A1 B2 C3 D4 E5"), "at most four")

    def test_a_definition_for_every_system_never_reaches_review(self):
        self.refused(
            "add_compile_definitions(_CRT_SECURE_NO_WARNINGS)\n",
            "Only a target-system compiler definition may be added",
        )

    def test_nothing_else_may_change_in_that_build_file(self):
        """This build file sets no processor options, so not even one of those may be added with it."""
        only = "Only a target-system compiler definition may be added"
        self.refused(DEFINITION + "target_compile_options(tally PRIVATE -m32)\n", only)
        self.refused("# tidy up\n" + DEFINITION, only)
        self.refused(DEFINITION + "set(ENABLE_TESTS OFF)\n", only)

    def test_between_two_machines_of_one_system_it_is_not_offered(self):
        """The same line would change the original build too, so the build file stays read-only."""
        self.refused(DEFINITION, "read-only", target="linux-arm64")
        context = self.model.requests[0]["context"]
        self.assertNotIn("target_definitions", context)
        self.assertEqual(context["prompt_version"], "guided-repair-v2")
        self.assertFalse([name for name in context["editable_paths"] if name.endswith("CMakeLists.txt")])


class AProjectTooLargeToSendEvenAsTheFilesABuildReads(AskingAModelAboutALibrary):
    """It used to stop there with nothing to press. Now the model gets the files the failure names."""

    # src/tally.c carries a real finding for linux-arm64: tally_scale's result depends on whether
    # plain char is signed (a byte of 200 is -56 on x86 and 200 on ARM Linux). Until 2026-11-28 this
    # test leaned on false findings instead ("'tally.h' file not found", for a header in include/),
    # which the analysis no longer reports.
    FILES = dict(
        LIBRARY,
        **{
            "src/tally.c": LIBRARY["src/tally.c"] + b"int tally_scale(char c) { return c / 4; }\n",
            **{
                "include/unused_%02d.h" % n: b"#pragma once\n" + b"/* a long header nothing includes */\n" * 300
                for n in range(36)
            },
        },
    )

    def test_the_model_is_sent_the_files_a_build_reads_and_told_which_were_not(self):
        context = self.model.requests[0]["context"]
        self.assertGreater(
            sum(len(raw) for name, raw in self.FILES.items() if name.endswith((".h", ".c", ".txt", ".cmake"))),
            journey.SCOPED_REQUEST_BYTES,
            "as the files a build reads, this project does not fit a request",
        )
        sent = {name.split("/", 1)[1] for name in context["source_files"]}
        self.assertEqual(
            sent,
            {"CMakeLists.txt", "cmake/TestList.cmake", "include/tally.h", "src/tally.c"},
            "the build files, the file the finding points at (src/tally.c), and the header it includes",
        )
        self.assertIn(
            "tally_scale",
            " ".join(
                f["message"]
                for f in context["target_analysis"]["findings"]
                if f.get("path", "").endswith("src/tally.c")
            ),
        )
        scope = context["source_scope"]
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")
        self.assertEqual(scope["sent"], 4)
        self.assertEqual(len([name for name in scope["not_sent"] if "/include/unused_" in name]), 36)
        self.assertIn("ask for that file by its listed name", context["instructions"])
        self.assertNotIn("Only the files a build reads are supplied", context["instructions"])
        self.assertTrue(set(context["editable_paths"]) <= set(context["source_files"]))
        self.assertLess(len(wire.encode(context)), journey.SCOPED_REQUEST_BYTES)


class WhichFilesAFailureNames(unittest.TestCase):
    """The choice itself, on a small made-up project: what is kept, and when nothing can be cut."""

    TEXTS = {
        "p/CMakeLists.txt": "project(p C)\n",
        "p/src/a.c": '#include "a.h"\n',
        "p/src/data.c": '#include "b.h"\n',
        "p/include/a.h": '#include "base.h"\n',
        "p/include/base.h": "\n",
        "p/include/b.h": "\n",
    }
    VIEW = {
        "inspection": {
            "files": [
                {"path": name, "roles": ["build_file"] if name.endswith(".txt") else ["source"]} for name in TEXTS
            ],
            "includes": [
                {"path": "p/src/a.c", "form": "quoted", "requested": "a.h", "resolved": None},
                {"path": "p/include/a.h", "form": "quoted", "requested": "base.h", "resolved": "p/include/base.h"},
                {"path": "p/src/data.c", "form": "system", "requested": "b.h", "resolved": None},
                {"path": "p/src/a.c", "form": "system", "requested": "string.h", "resolved": None},
            ],
        }
    }
    SCOPE = {"policy": "files-a-build-reads-v1", "sent": 6, "not_sent": ["p/README.md"], "total": 7}

    def choose(self, output=None, findings=()):
        failed = output and {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": output}]}}
        return journey._files_the_failure_names(self.VIEW, self.TEXTS, self.SCOPE, list(findings), failed)

    def test_the_files_a_failed_build_prints_are_kept_with_their_headers_and_the_build_files(self):
        for output in (
            "/home/runner/work/x/src/a.c:3:1: error: use of undeclared identifier",
            "D:\\a\\x\\src\\a.c(3,1): error: 'strcpy' is deprecated",
        ):
            with self.subTest(output):
                sent, scope = self.choose(output)
                self.assertEqual(set(sent), {"p/CMakeLists.txt", "p/src/a.c", "p/include/a.h", "p/include/base.h"})
                self.assertEqual(scope["not_sent"], ["p/README.md", "p/include/b.h", "p/src/data.c"])
                self.assertEqual((scope["policy"], scope["sent"], scope["total"]), ("files-the-failure-names-v1", 4, 7))

    def test_only_the_files_on_error_lines_count_when_there_are_any(self):
        """A build prints every file it compiles; the failure is in the ones its errors name."""
        sent, _ = self.choose(
            "[1/3] Building C object src/a.c.o\n[2/3] Building C object src/data.c.o\n"
            "FAILED: CMakeFiles/p.dir/src/data.c.o\nsrc/data.c:9:3: error: 'strcpy' is deprecated\n"
        )
        self.assertEqual(set(sent), {"p/CMakeLists.txt", "p/src/data.c", "p/include/b.h"})

    def test_a_name_is_matched_whole(self):
        """`src/a.c` is not named by a line about `src/data.c`, nor `a.c` by `data.c`."""
        sent, _ = self.choose("src/data.c:1:1: error: x")
        self.assertEqual(set(sent), {"p/CMakeLists.txt", "p/src/data.c", "p/include/b.h"})

    def test_what_the_build_printed_comes_before_what_inspection_guessed(self):
        sent, _ = self.choose("src/a.c:3:1: error: x", findings=[{"path": "p/src/data.c"}])
        self.assertNotIn("p/src/data.c", sent)

    def test_with_no_failed_build_the_files_a_finding_points_at_are_kept(self):
        sent, _ = self.choose(findings=[{"path": "p/src/data.c"}, {"id": "task-1"}, {"path": "p/gone.c"}])
        self.assertEqual(set(sent), {"p/CMakeLists.txt", "p/src/data.c", "p/include/b.h"})

    def test_when_nothing_names_a_file_nothing_is_sent(self):
        self.assertIsNone(self.choose("ninja: build stopped: subcommand failed."))
        self.assertIsNone(self.choose())

    def test_when_everything_is_named_there_is_nothing_to_leave_out(self):
        self.assertIsNone(self.choose("src/a.c:1: error: x\nsrc/data.c:1: error: y"))


if __name__ == "__main__":
    unittest.main()
