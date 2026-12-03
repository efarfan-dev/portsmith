"""Tests fmt's plan chose that a build machine never builds, and the questions that decide them.

On 2 and 3 December fmt's baseline counted as failed because three planned tests were never built:
cuda-test (`if (CMAKE_CUDA_COMPILER)` sets CUDA_FOUND, and the test needs CUDA_FOUND), and two module tests
behind FMT_MODULE, whose default follows FMT_USE_MODULES, set ON only for C++20 or a recent AppleClang.
Planning read CUDA_FOUND and FMT_USE_MODULES as always set. Reading such defaults as unsettled first set
aside optional-lite's, span-lite's, cxxopts's and argparse's tests too, because they ask "is this the
top project?" to decide theirs; those questions are now answered. Everything is read as text only.
"""

import unittest

from test_make_and_packaging import KIT
from test_quoted_and_probed import plan

from mission_control_next.baseline_creation import cmake_reading, real_projects

FMT_LIKE = """cmake_minimum_required(VERSION 3.20)
if (NOT DEFINED KIT_MASTER_PROJECT)
  set(KIT_MASTER_PROJECT OFF)
  if (NOT DEFINED PROJECT_NAME)
    set(KIT_MASTER_PROJECT ON)
  endif ()
endif ()
project(kit C CXX)
set(KIT_USE_MODULES OFF)
if (CMAKE_CXX_COMPILER_ID STREQUAL "AppleClang" AND CMAKE_CXX_COMPILER_VERSION VERSION_GREATER_EQUAL 21)
  set(KIT_USE_MODULES ON)
endif ()
option(KIT_TEST "Generate the test target." ${KIT_MASTER_PROJECT})
option(KIT_MODULE "Build a module library." ${KIT_USE_MODULES})
option(KIT_CUDA_TEST "Generate the cuda-test target." OFF)
add_library(kit kit.c)
if (KIT_TEST)
  enable_testing()
  add_executable(kit-test test.c)
  target_link_libraries(kit-test kit)
  add_test(NAME basics COMMAND kit-test)
  if (KIT_MODULE)
    add_test(NAME module-test COMMAND kit-test)
  endif ()
  if (KIT_CUDA_TEST)
    if (${CMAKE_VERSION} VERSION_LESS 3.15)
      find_package(CUDA 9.0)
    else ()
      include(CheckLanguage)
      check_language(CUDA)
      if (CMAKE_CUDA_COMPILER)
        set(CUDA_FOUND TRUE)
      endif ()
    endif ()
    if (CUDA_FOUND)
      add_test(NAME cuda-test COMMAND kit-test)
    endif ()
  endif ()
endif ()
"""


def read(text, **more):
    return cmake_reading.read({"CMakeLists.txt": text.encode(), **more}, {"linux"})


class FmtsTests(unittest.TestCase):
    def test_only_the_tests_a_build_machine_builds_are_planned(self):
        proposal, _ = plan({"CMakeLists.txt": FMT_LIKE.encode(), **KIT})
        self.assertIn("cuda-test", proposal["tests_elsewhere"])
        self.assertIn("module-test", proposal["tests_elsewhere"])
        self.assertNotIn("basics", proposal["tests_elsewhere"])
        options = proposal["configuration"]["build"].get("options") or []
        self.assertNotIn("KIT_CUDA_TEST=ON", options, "turned on for a test that is set aside")
        self.assertNotIn("KIT_TEST=ON", options, "already on: this is the top project")
        notes = "\n".join(proposal["notes"])
        self.assertIn("a package Portsmith does not fetch is found (cuda-test)", notes)
        self.assertIn("turns on or off by itself", notes)
        self.assertIn("(module-test)", notes)

    def test_a_default_set_plainly_is_settled(self):
        reading = read(FMT_LIKE.replace("set(KIT_USE_MODULES ON)\n", ""))
        self.assertNotIn("KIT_MODULE", reading.unsettled)
        self.assertNotIn("KIT_TEST", reading.unsettled, "settled by the top-project question")
        self.assertIn("KIT_MODULE", read(FMT_LIKE).unsettled)


class TheQuestions(unittest.TestCase):
    def known(self, text, condition, scope=()):
        reading = read(text)
        return reading.known(condition, list(scope))

    def test_no_build_machine_has_a_cuda_compiler(self):
        self.assertIs(self.known("project(kit C)\n", "CMAKE_CUDA_COMPILER"), False)
        self.assertIs(self.known("project(kit C)\n", "NOT CMAKE_CUDA_COMPILER"), True)

    def test_defined(self):
        top = "project(kit C)\nset(PLAIN 1)\noption(SWITCH x OFF)\nif(A)\n  set(MAYBE 1)\nendif()\n"
        self.assertIs(self.known(top, "DEFINED PLAIN"), True)
        self.assertIs(self.known(top, "DEFINED SWITCH"), True)
        self.assertIs(self.known(top, "DEFINED NEVER_SET"), False)
        self.assertIsNone(self.known(top, "DEFINED MAYBE"))
        self.assertIsNone(self.known(top, "DEFINED CMAKE_TOOLCHAIN_FILE"), "CMake's own names stay unknown")
        partial = top + "FetchContent_MakeAvailable(other)\n"
        self.assertIsNone(self.known(partial, "DEFINED NEVER_SET"), "a reading that could not follow everything")

    def test_defined_before_and_after_project(self):
        text = "if (NOT DEFINED PROJECT_NAME)\n  set(TOP ON)\nendif ()\nproject(kit C)\n"
        text += "if (DEFINED PROJECT_NAME)\n  set(AFTER ON)\nendif ()\n"
        reading = read(text)
        self.assertEqual((reading.variables.get("TOP"), reading.variables.get("AFTER")), ("ON", "ON"))
        self.assertEqual(reading.variable_conditions.get("TOP"), frozenset(), "set as surely as anything plain")

    def test_is_this_the_top_project(self):
        # Asked while the top folder is read, as a project asks it: the branch that runs decides the value.
        for condition in (
            "CMAKE_PROJECT_NAME STREQUAL PROJECT_NAME",
            "PROJECT_NAME STREQUAL CMAKE_PROJECT_NAME",
            "CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR",
            "CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR",
        ):
            with self.subTest(condition=condition):
                text = "project(kit C)\nif (%s)\n  set(TOP TRUE)\nelse ()\n  set(TOP FALSE)\nendif ()\n" % condition
                reading = read(text)
                self.assertEqual(reading.variables["TOP"], "TRUE")
                self.assertEqual(reading.variable_conditions["TOP"], frozenset())
        other = read("project(kit C)\nif (CMAKE_PROJECT_NAME STREQUAL OTHER)\n  set(TOP TRUE)\nendif ()\n")
        self.assertNotEqual(other.variable_conditions["TOP"], frozenset())

    def test_not_in_a_folder_that_says_project_again(self):
        text = "project(kit C)\nadd_subdirectory(sub)\n"
        sub = b"project(sub C)\nif (CMAKE_PROJECT_NAME STREQUAL PROJECT_NAME)\n  add_test(NAME inner COMMAND x)\nendif ()\n"
        reading = read(text, **{"sub/CMakeLists.txt": sub})
        self.assertEqual([t["conditions"] for t in reading.tests], [["CMAKE_PROJECT_NAME STREQUAL PROJECT_NAME"]])


class AFoundPackage(unittest.TestCase):
    def never_or_maybe(self, text, outside):
        reading = read(text)
        named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
        return real_projects._never_or_maybe(reading, named, outside)

    def test_not_fetched_means_not_found(self):
        text = "project(kit C)\nfind_package(Foo)\nif (Foo_FOUND)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never_or_maybe(text, {"Foo"}), (["a"], []))
        upper = text.replace("Foo_FOUND", "FOO_FOUND")
        self.assertEqual(self.never_or_maybe(upper, {"Foo"}), (["a"], []))

    def test_a_package_that_is_fetched_or_found_by_the_build_files_is_not_this(self):
        text = "project(kit C)\nfind_package(Foo)\nif (Foo_FOUND)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never_or_maybe(text, set()), ([], []))
        found = text.replace("find_package(Foo)\n", "set(Foo_FOUND TRUE)\n")
        self.assertEqual(self.never_or_maybe(found, {"Foo"}), ([], []))
        # Set by the build files under a condition planning cannot settle: it may be found, so it may be built.
        maybe = text.replace("find_package(Foo)\n", "if (HAVE_IT)\n  set(Foo_FOUND TRUE)\nendif ()\n")
        self.assertEqual(self.never_or_maybe(maybe, {"Foo"}), ([], []))

    def test_only_a_plain_and_chain_is_read(self):
        text = "project(kit C)\nif (Foo_FOUND OR B)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never_or_maybe(text, {"Foo"}), ([], []))
        # (Foo_FOUND AND B) OR C, as CMake reads it, holds with C alone.
        text = "project(kit C)\nif (Foo_FOUND AND B OR C)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never_or_maybe(text, {"Foo"}), ([], []))
        text = "project(kit C)\nif (B AND Foo_FOUND)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never_or_maybe(text, {"Foo"}), (["a"], []))


if __name__ == "__main__":
    unittest.main()
