"""What magic_enum's build files showed about reading CMake, on 3 December.

Its plan named a source file as a test (test_global_names.cpp) and its run stopped looking for a program
of that name. Four things were read wrong, each fixed here and read as text only, with nothing run:

* a quoted argument holding a list ("${test_sources}") was split into several, which moved every later
  argument of a helper function along one;
* what a compiler probe found (check_cxx_compiler_flag(... MAGIC_ENUM_HAS_CPP20_FLAG)) was turned on as if it
  were one of the project's switches;
* two tests built only with the Ninja generator were planned on Linux, where the build helper uses Makefiles;
* a test in a folder that only another test builds, as a project of its own, was planned as a check.
"""

import tempfile
import unittest
from pathlib import Path

from test_make_and_packaging import KIT
from test_switches_and_packages import packed

from mission_control_next import application as app
from mission_control_next.baseline_creation import cmake_reading, planner, real_projects
from mission_control_next.project_analysis.inspection import Quoted, cmake_tokens


def cases(files):
    """The tests a check started from these files would compare, by name. Nothing is built or run."""
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        app.initialize(workspace)
        view = app.import_submission("kit.zip", packed(files), "kit", workspace, draft=True)
        value = app.start_journey(view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace)
        return [c["name"] for c in value["plan"]["baseline_cases"]], value["plan"].get("notes", [])


def plan(files, target="linux-arm64"):
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        view = app.import_submission("kit.zip", packed(files), workspace=workspace)
        return planner.proposal(workspace, view["project"]["id"], platform="linux-x64", target=target)


HELPER = """cmake_minimum_required(VERSION 3.20)
project(kit CXX)
enable_testing()
function(make_test sources target flag)
  add_executable(${target} ${sources})
  add_test(NAME ${target} COMMAND ${target})
endfunction()
set(extra helper.cpp)
set(test_sources "test.cpp;${extra}")
make_test("${test_sources}" kit-test-cpp17 c++17)
"""


def read(text, systems=("linux",), **more):
    return cmake_reading.read({"CMakeLists.txt": text.encode(), **more}, set(systems))


class AQuotedList(unittest.TestCase):
    def test_is_one_argument_to_a_helper_function(self):
        reading = read(HELPER)
        self.assertEqual([cmake_reading.test_name(t["arguments"]) for t in reading.tests], ["kit-test-cpp17"])
        self.assertEqual(reading.executables["kit-test-cpp17"]["sources"], ["test.cpp", "helper.cpp"])

    def test_unquoted_it_is_still_several(self):
        reading = read(HELPER.replace('make_test("${test_sources}"', "make_test(${test_sources}"))
        self.assertEqual([cmake_reading.test_name(t["arguments"]) for t in reading.tests], ["helper.cpp"])

    def test_the_tokens_say_which_were_quoted_only_when_asked(self):
        tokens = cmake_tokens('"a;b" c "d"', quoted=True)
        self.assertEqual(tokens, ["a;b", "c", "d"])
        self.assertEqual([isinstance(t, Quoted) for t in tokens], [True, False, True])
        self.assertFalse(any(isinstance(t, Quoted) for t in cmake_tokens('"a;b" c')))

    def test_a_quoted_list_is_one_turn_of_a_loop(self):
        # As in CMake: one turn for the quoted list, and the name quoted too so it stays one argument.
        text = 'project(kit CXX)\nset(L "a;b")\nforeach(x "${L}")\n  add_test(NAME "t-${x}" COMMAND p)\nendforeach()\n'
        self.assertEqual([t["arguments"][1] for t in read(text).tests], ["t-a;b"])
        text = text.replace('foreach(x "${L}")', "foreach(x ${L})")
        self.assertEqual([t["arguments"][1] for t in read(text).tests], ["t-a", "t-b"])


PROBED = """cmake_minimum_required(VERSION 3.20)
project(kit C)
include(CheckCCompilerFlag)
enable_testing()
add_library(kit kit.c)
set(STANDARDS 11 17)
foreach(S IN LISTS STANDARDS)
  check_c_compiler_flag(-std=c${S} KIT_HAS_C${S}_FLAG)
endforeach()
if(KIT_HAS_C17_FLAG)
  add_executable(kit-test test.c)
  target_link_libraries(kit-test kit)
  add_test(NAME basics COMMAND kit-test)
endif()
"""


class WhatAProbeFound(unittest.TestCase):
    def test_is_not_turned_on(self):
        reading = read(PROBED)
        self.assertIn("KIT_HAS_C17_FLAG", reading.probed)
        self.assertEqual(cmake_reading.switches(reading, ["KIT_HAS_C17_FLAG"]), ([], ["KIT_HAS_C17_FLAG"]))

    def test_a_switch_of_the_same_kind_is_still_turned_on(self):
        reading = read(PROBED.replace("if(KIT_HAS_C17_FLAG)", "if(KIT_TESTS)"))
        self.assertEqual(cmake_reading.switches(reading, ["KIT_TESTS"]), (["KIT_TESTS=ON"], []))

    def test_the_plan_does_not_set_it(self):
        proposal, _ = plan({"CMakeLists.txt": PROBED.encode(), **KIT})
        self.assertNotIn("KIT_HAS_C17_FLAG=ON", proposal["configuration"]["build"].get("options") or [])


NINJA = """cmake_minimum_required(VERSION 3.20)
project(kit C)
enable_testing()
add_library(kit kit.c)
add_executable(kit-test test.c)
target_link_libraries(kit-test kit)
add_test(NAME basics COMMAND kit-test)
if(KIT_MODULES AND CMAKE_GENERATOR STREQUAL Ninja)
  add_test(NAME module-test COMMAND kit-test)
endif()
"""


class ATestForOneGenerator(unittest.TestCase):
    def test_the_generator_each_system_uses(self):
        ninja = ["KIT_MODULES AND CMAKE_GENERATOR STREQUAL Ninja"]
        self.assertFalse(real_projects.generator_built(ninja, "linux"))
        self.assertTrue(real_projects.generator_built(ninja, "windows"))
        self.assertTrue(real_projects.generator_built(["NOT CMAKE_GENERATOR STREQUAL Ninja"], "linux"))
        self.assertFalse(real_projects.generator_built(["NOT CMAKE_GENERATOR STREQUAL Ninja"], "windows"))
        self.assertFalse(real_projects.generator_built(["${CMAKE_GENERATOR} MATCHES Visual"], "windows"))
        self.assertTrue(real_projects.generator_built(["CMAKE_GENERATOR MATCHES Ninja|Makefiles"], "linux"))

    def test_anything_it_cannot_decide_counts_as_built(self):
        for conditions in (
            ["A OR CMAKE_GENERATOR STREQUAL Ninja"],
            ["NOT (A AND CMAKE_GENERATOR STREQUAL Ninja)"],
            ["CMAKE_GENERATOR STREQUAL ${G}"],
            ["KIT_MODULES"],
        ):
            with self.subTest(conditions=conditions):
                self.assertTrue(real_projects.generator_built(conditions, "linux"))
        self.assertTrue(real_projects.generator_built(["CMAKE_GENERATOR STREQUAL Ninja"], None))

    def test_one_machine_without_it_is_enough_to_set_it_aside(self):
        for target in ("linux-arm64", "windows-x64"):
            with self.subTest(target=target):
                proposal, _ = plan({"CMakeLists.txt": NINJA.encode(), **KIT}, target=target)
                self.assertIn("module-test", proposal["tests_elsewhere"])
                self.assertNotIn("basics", proposal["tests_elsewhere"])
                notes = [n for n in proposal["notes"] if "CMake generator" in n]
                self.assertEqual(len(notes), 1)
                self.assertIn("(module-test)", notes[0])


SEPARATE = """cmake_minimum_required(VERSION 3.20)
project(kit C)
enable_testing()
add_library(kit kit.c)
add_executable(kit-test test.c)
target_link_libraries(kit-test kit)
add_test(NAME basics COMMAND kit-test)
foreach(i RANGE 3)
  message(STATUS ${i})
endforeach()
add_test(NAME consumer COMMAND ${CMAKE_CTEST_COMMAND}
  --build-and-test "${CMAKE_CURRENT_SOURCE_DIR}/consumer" "${CMAKE_CURRENT_BINARY_DIR}/consumer"
  --build-generator ${CMAKE_GENERATOR})
"""
CONSUMER = (
    b"project(consumer C)\nenable_testing()\nadd_executable(use use.c)\nadd_test(NAME consumer_test COMMAND use)\n"
)


class AFolderAnotherTestBuildsAlone(unittest.TestCase):
    def files(self, build=SEPARATE):
        return {"CMakeLists.txt": build.encode(), "consumer/CMakeLists.txt": CONSUMER, "consumer/use.c": b"", **KIT}

    def test_its_tests_are_not_checks_even_when_the_reading_is_partial(self):
        files = self.files()
        reading = cmake_reading.read(files, {"linux"})
        self.assertTrue(reading.partial, "foreach(RANGE) is not followed, so the reading is partial")
        self.assertEqual(real_projects._separate_projects(reading), {"consumer"})
        names, notes = cases(files)
        self.assertIn("basics", names)
        self.assertNotIn("consumer_test", names)
        self.assertTrue([n for n in notes if "never reads" in n and "consumer/CMakeLists.txt" in n])

    def test_a_folder_the_project_also_reads_is_not_one(self):
        build = SEPARATE + "add_subdirectory(consumer)\n"
        reading = cmake_reading.read(self.files(build), {"linux"})
        self.assertEqual(real_projects._separate_projects(reading), set())

    def test_a_folder_named_by_a_variable_it_cannot_fill_is_not_one(self):
        build = SEPARATE.replace('"${CMAKE_CURRENT_SOURCE_DIR}/consumer"', '"${WHERE}/consumer"')
        reading = cmake_reading.read(self.files(build), {"linux"})
        self.assertEqual(real_projects._separate_projects(reading), set())

    def test_without_a_build_file_there_is_no_folder(self):
        files = self.files()
        del files["consumer/CMakeLists.txt"]
        self.assertEqual(real_projects._separate_projects(cmake_reading.read(files, {"linux"})), set())


if __name__ == "__main__":
    unittest.main()
