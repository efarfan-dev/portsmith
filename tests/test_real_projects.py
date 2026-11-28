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
from mission_control_next.baseline_creation import cmake_reading, real_projects
from mission_control_next.github import wire
from mission_control_next.workflow import journey, journey_execution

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
        cls.account = patch("mission_control_next.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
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

    def baseline(self, writes):
        """Build the library on the original platform; the configure step leaves `writes` behind."""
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

    def test_a_build_that_changes_a_submitted_file_is_stopped(self):
        with self.assertRaises(ValueError) as stopped:
            self.baseline({"source/src/tally.c": b"int tally_sum(void) { return 42; }\n"})
        self.assertIn("Source changed before an approved command", str(stopped.exception))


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
        account = patch("mission_control_next.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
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


if __name__ == "__main__":
    unittest.main()
